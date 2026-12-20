"""Retail-only catalog import. Blank cells preserve existing values."""
import base64,csv,io,re,zipfile,os,json
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from urllib.parse import quote
HEADERS=['Артикул','Бренд','Название','Категория','Тип','Описание','Остаток','Себестоимость','Наценка наличные %','Наличные вручную','За наличные','Наценка Авито %','Авито вручную','Авито Доставка','Наценка защита %','Защита вручную','С полной защитой','Фото 1','Фото 2','Фото 3','Активен']
def read_upload(data):
 try: b=base64.b64decode(data['file'],validate=True)
 except Exception:raise ValueError('Некорректный файл')
 if len(b)>1400000:raise ValueError('Файл больше 1,4 МБ')
 if str(data.get('name','')).lower().endswith('.xlsx'):
  from openpyxl import load_workbook
  with zipfile.ZipFile(io.BytesIO(b)) as z:
   if sum(i.file_size for i in z.infolist())>30000000:raise ValueError('Слишком большой XLSX')
  w=load_workbook(io.BytesIO(b),read_only=True,data_only=True)
  try:
   if 'Розница' not in w.sheetnames:raise ValueError('Нужен лист Розница')
   return list(w['Розница'].iter_rows(max_row=10008,max_col=40,values_only=True))
  finally:w.close()
 try:
  t=b.decode('utf-8-sig'); dialect=csv.Sniffer().sniff(t[:8192],delimiters=';,\t')
  return list(csv.reader(io.StringIO(t),dialect))
 except Exception:raise ValueError('Используйте XLSX или CSV UTF-8')
def google_rows():
 from google.oauth2.service_account import Credentials
 from google.auth.transport.requests import AuthorizedSession
 sid=os.getenv('RETAIL_GOOGLE_SHEET_ID',''); raw=os.getenv('RETAIL_GOOGLE_SERVICE_ACCOUNT_JSON','')
 if not re.fullmatch(r'[A-Za-z0-9_-]+',sid) or not raw:raise ValueError('Настройте отдельную таблицу и сервисный аккаунт Google')
 try:
  cred=Credentials.from_service_account_info(json.loads(raw),scopes=['https://www.googleapis.com/auth/spreadsheets.readonly'])
  with AuthorizedSession(cred) as session:
   r=session.get('https://sheets.googleapis.com/v4/spreadsheets/'+sid+'/values/'+quote("'Розница'!A1:AN10008",safe=''),params={'valueRenderOption':'UNFORMATTED_VALUE'},timeout=20);r.raise_for_status()
   return r.json().get('values',[])
 except Exception:raise ValueError('Не удалось прочитать Google Sheets. Проверьте доступ сервисного аккаунта и лист Розница.')
def empty(v):return v is None or v==''
def number(v,percent=False):
 if empty(v):return None
 try:
  s=str(v).strip().replace(' ','').replace(',','.')
  n=Decimal(s[:-1])/100 if s.endswith('%') else Decimal(s)
  if not n.is_finite() or n<0 or n>(10 if percent else 1000000000):raise ValueError()
  if not percent and n!=n.to_integral_value():raise ValueError()
  return n if percent else int(n)
 except (ValueError,InvalidOperation):raise ValueError('Некорректная цена, процент или остаток')
def calc(base,pct):
 return int((Decimal(base)*(1+pct)).quantize(Decimal(1),rounding=ROUND_HALF_UP)) if base is not None and pct is not None else None
def records(raw):
 header=next((i for i,r in enumerate(raw[:10]) if 'Артикул' in r and 'Название' in r),None)
 if header is None:raise ValueError('Не найден заголовок Артикул / Название')
 if len(raw)-header>10001:raise ValueError('Слишком много строк')
 cols={str(v).strip():i for i,v in enumerate(raw[header]) if v}
 seen=set()
 for line,r in enumerate(raw[header+1:],header+2):
  def val(k):
   ix=cols.get(k,-1);return r[ix] if 0<=ix<len(r) else None
  if all(empty(v) for v in r):continue
  sku=str(val('Артикул') or '').strip();name=str(val('Название') or '').strip()
  if not sku or not name or sku in seen:raise ValueError(f'Строка {line}: нужен уникальный артикул и название')
  seen.add(sku)
  cost=number(val('Себестоимость'))
  cash=number(val('Наличные вручную'));cash=cash if cash is not None else calc(cost,number(val('Наценка наличные %'),True))
  if cash is None:cash=number(val('За наличные'))
  avito=number(val('Авито вручную'));avito=avito if avito is not None else calc(cash,number(val('Наценка Авито %'),True))
  safe=number(val('Защита вручную'));safe=safe if safe is not None else calc(cash,number(val('Наценка защита %'),True))
  d={'sku':sku,'name':name,'cost':cost,'cash':cash,'avito':avito if avito is not None else number(val('Авито Доставка')),'safe':safe if safe is not None else number(val('С полной защитой')),'stock':number(val('Остаток'))}
  for label,k in [('Бренд','brand'),('Категория','category'),('Тип','type'),('Описание','description')]:
   if not empty(val(label)):d[k]=str(val(label)).strip()
  if not empty(val('Активен')):
   a=number(val('Активен'))
   if a not in (0,1):raise ValueError(f'Строка {line}: Активен только 0 или 1')
   d['active']=bool(a)
  photos=[str(val('Фото '+str(i))).strip() for i in range(1,4) if not empty(val('Фото '+str(i)))]
  if photos:d['photos']=photos
  yield {k:v for k,v in d.items() if v is not None}
