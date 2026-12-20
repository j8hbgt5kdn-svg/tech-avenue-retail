"""Tech Avenue Retail - independent retail service. No writes to wholesale DB."""
import retail_import, retail_drive
import csv, io, json, os, re, secrets, time, hmac, hashlib, sqlite3, threading, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from contextlib import contextmanager
ROOT=Path(__file__).parent
STORES={'MT01':'MEGATECH','CT02':'Connected technology','XP03':'X-PRO','TP04':'TEXNO PRO','HT05':'HUNTERS','OF06':'Офлайн-магазин','DIRECT':'Прямой вход'}
MODES={'cash':'За наличные','avito':'Авито Доставка','safe':'С полной защитой'}
STATES={'new':'Новая','accepted':'Принят','assembling':'Собирается','shipping':'Передан в ТК','delivered':'Доставлен','cancelled':'Отменён'}
DEMO=os.getenv('DEMO')=='1'; DSN=os.getenv('RETAIL_DATABASE_URL',''); SOURCE=os.getenv('CATALOG_READONLY_URL',''); BOT=os.getenv('RETAIL_BOT_TOKEN',''); OWNER=set(filter(None,os.getenv('RETAIL_OWNER_IDS','').replace(' ','').split(',')))
SECRET=os.getenv('RETAIL_SESSION_SECRET','').encode() or (b'demo-local-only' if DEMO else b'')
LOCK=threading.RLock()
def js(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'))
class DB:
 def __init__(self,c):self.c=c
 def execute(self,q,args=()):return self.c.execute(q.replace('?','%s') if DSN else q,args)
@contextmanager
def db():
 if DSN:
  import psycopg
  from psycopg.rows import dict_row
  with psycopg.connect(DSN,row_factory=dict_row,connect_timeout=8) as c:yield DB(c)
 else:
  if not DEMO:raise RuntimeError('RETAIL_DATABASE_URL required')
  with LOCK:
   c=sqlite3.connect(os.getenv('DEMO_DB',str(ROOT/'demo.sqlite')),timeout=10);c.row_factory=sqlite3.Row
   try:
    with c:yield DB(c)
   finally:c.close()
def rows(c,q,a=()):return [dict(x) for x in c.execute(q,a)]
def one(c,q,a=()):
 r=c.execute(q,a).fetchone();return dict(r) if r else None
# Global retail appearance, independent of the wholesale database.
DESIGN_DEFAULT={'theme':'light','opacity':72,'radius':20,'blur':22,'density':'comfortable','accent':'blue','banner_enabled':False,'banner_title':'','banner_text':'','banner_motion':True}
def validate_design(d):
 if not isinstance(d,dict) or set(d)!=set(DESIGN_DEFAULT):raise ValueError('Неверные параметры оформления')
 out={}
 for k,options in {'theme':('light','dark','auto'),'density':('comfortable','compact'),'accent':('blue','graphite','orange')}.items():
  if d[k] not in options:raise ValueError('Недопустимый вариант оформления')
  out[k]=d[k]
 for k,lo,hi in [('opacity',35,95),('radius',12,32),('blur',0,32)]:
  v=d[k]
  if type(v) is not int or not lo<=v<=hi:raise ValueError('Параметр оформления вне диапазона')
  out[k]=v
 for k in ('banner_enabled','banner_motion'):
  if type(d[k]) is not bool:raise ValueError('Неверное значение переключателя')
  out[k]=d[k]
 for k,limit in [('banner_title',70),('banner_text',160)]:
  out[k]=txt(d[k],limit)
 if out['banner_enabled'] and not out['banner_title']:raise ValueError('Введите заголовок баннера')
 return out
def get_design(c):
 row=one(c,'SELECT payload FROM ta_design WHERE id=1')
 if row:
  try:return validate_design(json.loads(row['payload']))
  except (ValueError,TypeError,KeyError):pass
 return dict(DESIGN_DEFAULT)
def init():
 with db() as c:
  c.execute("CREATE TABLE IF NOT EXISTS ta_stores(code TEXT PRIMARY KEY,name TEXT NOT NULL,contacts TEXT NOT NULL DEFAULT '{}',managers TEXT NOT NULL DEFAULT '[]',avito_bp INTEGER NOT NULL DEFAULT 0,safe_bp INTEGER NOT NULL DEFAULT 0)")
  c.execute("CREATE TABLE IF NOT EXISTS ta_products(sku TEXT PRIMARY KEY,name TEXT NOT NULL,category TEXT NOT NULL,stock INTEGER NOT NULL DEFAULT 0,photos TEXT NOT NULL DEFAULT '[]',specs TEXT NOT NULL DEFAULT '{}',cost BIGINT NOT NULL DEFAULT 0,cash BIGINT NOT NULL DEFAULT 0,avito BIGINT NOT NULL DEFAULT 0,safe BIGINT NOT NULL DEFAULT 0,active INTEGER NOT NULL DEFAULT 1,shared INTEGER NOT NULL DEFAULT 0)")
  for col in ('brand','description','type'):
   exists=one(c,"SELECT column_name FROM information_schema.columns WHERE table_name='ta_products' AND table_schema=current_schema() AND column_name=?",(col,)) if DSN else any(r['name']==col for r in rows(c,'PRAGMA table_info(ta_products)'))
   if not exists:c.execute("ALTER TABLE ta_products ADD COLUMN "+col+" TEXT NOT NULL DEFAULT ''")
  c.execute("CREATE TABLE IF NOT EXISTS ta_audience(tid TEXT PRIMARY KEY,name TEXT NOT NULL,username TEXT NOT NULL,first_seen BIGINT NOT NULL,last_seen BIGINT NOT NULL)")
  c.execute("CREATE TABLE IF NOT EXISTS ta_membership(tid TEXT PRIMARY KEY,status TEXT NOT NULL,checked BIGINT NOT NULL)")
  c.execute("CREATE TABLE IF NOT EXISTS ta_prices(store TEXT NOT NULL,sku TEXT NOT NULL,cash BIGINT NOT NULL DEFAULT 0,avito BIGINT NOT NULL DEFAULT 0,safe BIGINT NOT NULL DEFAULT 0,PRIMARY KEY(store,sku))")
  c.execute("CREATE TABLE IF NOT EXISTS ta_visits(uid TEXT NOT NULL,store TEXT NOT NULL,first_seen BIGINT NOT NULL,last_seen BIGINT NOT NULL,PRIMARY KEY(uid,store))")
  c.execute("CREATE TABLE IF NOT EXISTS ta_orders(id TEXT PRIMARY KEY,uid TEXT NOT NULL,store TEXT NOT NULL,first_store TEXT NOT NULL,mode TEXT NOT NULL,items TEXT NOT NULL,total BIGINT NOT NULL,cost BIGINT NOT NULL,status TEXT NOT NULL,contact TEXT NOT NULL,name TEXT NOT NULL,comment TEXT NOT NULL,created BIGINT NOT NULL,carrier TEXT NOT NULL DEFAULT '',tracking TEXT NOT NULL DEFAULT '',track_url TEXT NOT NULL DEFAULT '',expense BIGINT NOT NULL DEFAULT 0,kind TEXT NOT NULL DEFAULT 'order',nonce TEXT NOT NULL,UNIQUE(uid,nonce))")
  c.execute("CREATE TABLE IF NOT EXISTS ta_events(id TEXT PRIMARY KEY,uid TEXT NOT NULL,store TEXT NOT NULL,channel TEXT NOT NULL,sku TEXT NOT NULL,created BIGINT NOT NULL)")
  c.execute("CREATE INDEX IF NOT EXISTS ta_orders_store_date ON ta_orders(store,created)")
  c.execute("CREATE TABLE IF NOT EXISTS ta_design(id INTEGER PRIMARY KEY,payload TEXT NOT NULL)")
  c.execute("CREATE TABLE IF NOT EXISTS ta_store_availability(sku TEXT NOT NULL,store TEXT NOT NULL,status TEXT NOT NULL,updated BIGINT NOT NULL,PRIMARY KEY(sku,store))")
  retail_drive.init(c)
  for k,v in STORES.items():c.execute('INSERT INTO ta_stores(code,name) VALUES(?,?) ON CONFLICT(code) DO NOTHING',(k,v))
  if DEMO and not one(c,'SELECT sku FROM ta_products LIMIT 1'):
   for sku,n,cat,stock,price,sp in [('F2MAX','KUGOO F2 MAX','Электросамокаты',12,49900,{'Мощность':'1000 Вт','Ёмкость аккумулятора':'20,8 А·ч'}),('F1PRO','KUGOO F1 PRO','Электросамокаты',8,39900,{'Мощность':'800 Вт','Скорость':'50 км/ч','Напряжение':'48 В','Ёмкость аккумулятора':'18 А·ч'}),('WISH04','KUGOO WISH 04 PRO','Электропитбайки',2,165000,{'Мощность':'5000 Вт','Напряжение':'72 В','Ёмкость аккумулятора':'36 А·ч'}),('F3STORM','KUGOO F3 STORM','Электросамокаты',0,0,{})]:
    c.execute('INSERT INTO ta_products(sku,name,category,stock,cash,avito,safe,specs) VALUES(?,?,?,?,?,?,?,?)',(sku,n,cat,stock,price,round(price*1.03),round(price*1.05),js(sp)))
def signed(value):return value+'.'+hmac.new(SECRET,value.encode(),hashlib.sha256).hexdigest()
def unsign(v):
 try:
  value,sig=v.rsplit('.',1)
  return value if hmac.compare_digest(signed(value),v) else None
 except: return None
def telegram(raw,now=None):
 if not raw:return None
 try:
  pairs=urllib.parse.parse_qsl(raw,keep_blank_values=True,strict_parsing=True)
  d=dict(pairs)
  if len(d)!=len(pairs):raise ValueError()
  digest=d.pop('hash');check='\n'.join(f'{k}={v}' for k,v in sorted(d.items()))
  key=hmac.digest(b'WebAppData',BOT.encode(),'sha256');expected=hmac.new(key,check.encode(),hashlib.sha256).hexdigest()
  if not BOT or not hmac.compare_digest(digest,expected) or not 0<=((now or time.time())-int(d['auth_date']))<=86400:raise ValueError()
  u=json.loads(d['user']);return str(int(u['id'])),str(u.get('first_name',''))[:100],d.get('start_param','')
 except:raise PermissionError('Откройте приложение заново через Telegram')
def amount(v,maximum=1000000000):
 if isinstance(v,bool) or not re.fullmatch(r'\d+',str(v)):raise ValueError('Укажите целое неотрицательное число')
 n=int(v)
 if n>maximum:raise ValueError('Значение слишком большое')
 return n
def txt(v,n=200):
 if not isinstance(v,str) or len(v)>n:raise ValueError('Проверьте текстовое поле')
 return v.strip()
def url(v,hosts=None):
 v=txt(v,1500)
 if not v:return ''
 p=urllib.parse.urlsplit(v)
 if p.scheme!='https' or not p.hostname or p.username or p.password or '\\' in v or any(ord(x)<33 for x in v) or (hosts and p.hostname.lower() not in hosts):raise ValueError('Недопустимая HTTPS-ссылка')
 return v
def contacts(data):
 return {'telegram':url(data.get('telegram',''),{'t.me'}),'whatsapp':url(data.get('whatsapp',''),{'wa.me','api.whatsapp.com'}),'max':url(data.get('max',''),{'max.ru','www.max.ru'}),'phone':txt(data.get('phone',''),40),'protection':txt(data.get('protection',''),1000)}
def price(p,s,o=None):
 out={}
 for m in MODES:
  v=(o or {}).get(m,0) or p[m]
  if not v and m!='cash' and ((o or {}).get('cash') or p['cash']):
   bp=s['avito_bp'] if m=='avito' else s['safe_bp']
   if bp:v=(((o or {}).get('cash') or p['cash'])*(10000+bp)+5000)//10000
  out[m]=v or None
 return out
def view_product(p,s,o=None):
 return {k:p[k] for k in ('sku','name','category','stock','brand','description','type')}|{'photos':json.loads(p['photos']),'specs':json.loads(p['specs']),'prices':price(p,s,o)}
def store_code(v):return v if v in STORES else 'DIRECT'
def save_product(c,d):
 sku=txt(d['sku'],100)
 if not sku:raise ValueError('Нужен артикул')
 name=txt(d['name'],200)
 if not name:raise ValueError('Нужно название')
 photos=[photo_url(x) for x in d.get('photos',[])][:5]
 specs={txt(k,60):txt(v,100) for k,v in d.get('specs',{}).items() if v}
 p=[sku,name,txt(d.get('category',''),100),amount(d.get('stock',0),1000000),js(photos),js(specs),amount(d.get('cost',0)),*[amount(d.get(m,0)) for m in MODES],int(bool(d.get('active',True)))]
 current=one(c,'SELECT * FROM ta_products WHERE sku=?',(sku,))
 meta=[txt(d.get(k,(current or {}).get(k,'')),n) for k,n in [('brand',100),('description',3000),('type',100)]]
 if current and current['shared']: # local prices and cost only for shared items
  c.execute('UPDATE ta_products SET cost=?,cash=?,avito=?,safe=?,brand=?,description=?,type=? WHERE sku=?',(p[6],p[7],p[8],p[9],*meta,sku));return
 c.execute('INSERT INTO ta_products(sku,name,category,stock,photos,specs,cost,cash,avito,safe,active) VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(sku) DO UPDATE SET name=excluded.name,category=excluded.category,stock=excluded.stock,photos=excluded.photos,specs=excluded.specs,cost=excluded.cost,cash=excluded.cash,avito=excluded.avito,safe=excluded.safe,active=excluded.active',p)
 c.execute('UPDATE ta_products SET brand=?,description=?,type=? WHERE sku=?',(*meta,sku))
def photo_url(v):
 v=url(v)
 m=re.fullmatch(r'https://drive.google.com/file/d/([A-Za-z0-9_-]+)/view(?:[?].*)?',v)
 return 'https://drive.google.com/thumbnail?id='+m[1]+'&sz=w1000' if m else v
def import_catalog(c,raw):
 items=list(retail_import.records(raw))
 if not items:raise ValueError('Нет товаров для импорта')
 for d in items:
  old=one(c,'SELECT * FROM ta_products WHERE sku=?',(d['sku'],))
  merged=dict(old or {'stock':0,'cost':0,'cash':0,'avito':0,'safe':0,'category':'','active':False,'brand':'','description':'','type':''})
  merged['photos']=json.loads(merged.get('photos','[]'));merged['specs']=json.loads(merged.get('specs','{}'))
  merged.update(d)
  if not merged['specs'] and merged['description']:
   for key,pattern in [('Мощность',r'Мощность(?: мотора)?: ([^;]+)'),('Скорость',r'Скорость: ([^;]+)'),('Напряжение',r'Напряжение: ([^;]+)'),('Ёмкость аккумулятора',r'АКБ: ([^;]+)'),('Размер колёс',r'Кол[её]са: ([^;]+)')]:
    m=re.search(pattern,merged['description'],re.I)
    if m:merged['specs'][key]=m[1].strip()
  save_product(c,merged)
 return len(items)
def membership(tid):
 channel=os.getenv('RETAIL_AUDIENCE_CHANNEL','')
 if not BOT or not channel or DEMO:return 'unknown'
 try:
  q=urllib.parse.urlencode({'chat_id':channel,'user_id':tid})
  with urllib.request.urlopen('https://api.telegram.org/bot'+BOT+'/getChatMember?'+q,timeout=4) as response:
   j=json.load(response)
  if not j.get('ok'):return 'unknown'
  r=j['result'];status=r['status']
  if status in ('creator','administrator','member') or (status=='restricted' and r.get('is_member')):return 'yes'
  if status in ('left','kicked') or status=='restricted':return 'no'
 except Exception:pass
 return 'unknown'
def sync_catalog():
 if not SOURCE:raise ValueError('Настройте CATALOG_READONLY_URL и представление tech_avenue_catalog')
 import psycopg
 from psycopg.rows import dict_row
 # Strict read-only connection to explicit public projection; prices/cost not retrieved.
 with psycopg.connect(SOURCE,row_factory=dict_row,connect_timeout=10,options='-c default_transaction_read_only=on -c statement_timeout=15000') as src:
  data=src.execute('SELECT sku,name,category,stock,photos,specs FROM tech_avenue_catalog LIMIT 10001').fetchall()
 if len(data)>10000:raise ValueError('Слишком много товаров')
 validated=[]
 for p in data:
  sku=txt(p['sku'],100)
  if not sku:raise ValueError('Пустой SKU в источнике')
  imgs=json.loads(p['photos']) if isinstance(p['photos'],str) else p['photos']
  sp=json.loads(p['specs']) if isinstance(p['specs'],str) else p['specs']
  validated.append((sku,txt(p['name'],200),txt(p['category'],100),amount(p['stock'],1000000),js([url(x) for x in imgs][:5]),js({txt(k,60):txt(v,100) for k,v in sp.items()})))
 if len({x[0] for x in validated})!=len(validated):raise ValueError('Дубли SKU')
 if not validated:raise ValueError('Источник пуст; каталог сохранён')
 with db() as c:
  c.execute('UPDATE ta_products SET active=0 WHERE shared=1')
  for p in validated:c.execute('INSERT INTO ta_products(sku,name,category,stock,photos,specs,shared) VALUES(?,?,?,?,?,?,1) ON CONFLICT(sku) DO UPDATE SET name=excluded.name,category=excluded.category,stock=excluded.stock,photos=excluded.photos,specs=excluded.specs,shared=1,active=1',p)
 return len(validated)
def notify(chat,message):
 if not BOT or not chat or DEMO:return False
 try:
  req=urllib.request.Request('https://api.telegram.org/bot'+BOT+'/sendMessage',data=js({'chat_id':chat,'text':message[:4000]}).encode(),headers={'Content-Type':'application/json'})
  return bool(json.load(urllib.request.urlopen(req,timeout=5)).get('ok'))
 except:return False
def create_order(c,uid,store,first,d):
 nonce=txt(d['nonce'],80)
 if not re.fullmatch(r'[A-Za-z0-9_-]{12,80}',nonce):raise ValueError('Некорректный номер запроса')
 prev=one(c,'SELECT id,total FROM ta_orders WHERE uid=? AND nonce=?',(uid,nonce))
 if prev:return prev,False
 if one(c,'SELECT COUNT(*) AS n FROM ta_orders WHERE uid=? AND created>?',(uid,int(time.time())-60))['n']>=8:raise ValueError('Слишком много запросов. Повторите через минуту.')
 s=one(c,'SELECT * FROM ta_stores WHERE code=?',(store,))
 mode=d.get('mode');kind=d.get('kind','order')
 if mode not in MODES or kind not in ('order','quote'):raise ValueError('Выберите способ покупки')
 contact=txt(d.get('contact',''),150);name=txt(d.get('name',''),100)
 if not contact or not name:raise ValueError('Укажите имя и контакт')
 raw=d.get('items',[])
 if not isinstance(raw,list) or not 1<=len(raw)<=30 or (kind=='quote' and len(raw)!=1):raise ValueError('Проверьте товары')
 items=[];total=cost=0;seen=set()
 for x in raw:
  sku=txt(x['sku'],100);q=amount(x['qty'],1000)
  if not q or sku in seen:raise ValueError('Проверьте количество')
  seen.add(sku);p=one(c,'SELECT * FROM ta_products WHERE sku=? AND active=1',(sku,))
  if not p:raise ValueError('Товар недоступен')
  v=price(p,s,one(c,'SELECT * FROM ta_prices WHERE store=? AND sku=?',(store,sku)))[mode]
  if kind=='order' and (not v or q>p['stock']):raise ValueError('Цена или остаток изменились. Обновите каталог.')
  if kind=='order' and amount(x.get('unit',0))!=v:raise ValueError('Цена изменилась. Подтвердите текущую цену.')
  items.append({'sku':sku,'name':p['name'],'qty':q,'unit':v if kind=='order' else None});total+=(v or 0)*q if kind=='order' else 0;cost+=p['cost']*q
 oid=secrets.token_hex(8)
 insert=c.execute('INSERT INTO ta_orders(id,uid,store,first_store,mode,items,total,cost,status,contact,name,comment,created,kind,nonce) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(uid,nonce) DO NOTHING',(oid,uid,store,first,mode,js(items),total,cost,'new',contact,name,txt(d.get('comment',''),500),int(time.time()),kind,nonce))
 if not insert.rowcount:return one(c,'SELECT id,total FROM ta_orders WHERE uid=? AND nonce=?',(uid,nonce)),False
 return {'id':oid,'total':total},True
def role(c,tid):
 if tid in OWNER or (DEMO and tid=='demo'):return 'owner',list(STORES)
 if not tid:return 'buyer',[]
 managed=[s['code'] for s in rows(c,'SELECT code,managers FROM ta_stores') if tid in json.loads(s['managers'])]
 return ('manager',managed) if managed else ('buyer',[])
class Handler(BaseHTTPRequestHandler):
 def reply(self,status,data,ctype='application/json; charset=utf-8',cache='no-store'):
  b=js(data).encode() if isinstance(data,(dict,list)) else data
  self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(b)));self.send_header('Cache-Control',cache);self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','strict-origin-when-cross-origin')
  if getattr(self,'cookie',None):self.send_header('Set-Cookie','ta_session='+self.cookie+'; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000'+('' if DEMO else '; Secure'))
  self.end_headers();self.wfile.write(b)
 def do_GET(self):self.run()
 def do_POST(self):self.run()
 def run(self):
  p=urllib.parse.urlsplit(self.path);q=dict(urllib.parse.parse_qsl(p.query));post=self.command=='POST'
  try:
   if p.path.startswith('/media/drive/') and not post:
    try:return self.reply(200,retail_drive.media(db,p.path.rsplit('/',1)[-1]),'image/webp')
    except FileNotFoundError:return self.reply(404,{'error':'Фото не найдено'})
    except Exception:return self.reply(503,{'error':'Фото временно недоступно'})
   if not p.path.startswith('/api/'): 
    f={'/':'index.html','/style.css':'style.css','/app.js':'app.js','/placeholder.webp':'placeholder.webp'}.get(p.path)
    if not f:return self.reply(404,{'error':'Не найдено'})
    return self.reply(200,(ROOT/'public'/f).read_bytes(),{'html':'text/html; charset=utf-8','css':'text/css','js':'application/javascript','webp':'image/webp'}[f.split('.')[-1]],'public, max-age=86400' if f in ('style.css','app.js') and q.get('v')=='140' else 'no-store')
   d={}
   if post:
    n=int(self.headers.get('Content-Length',0))
    if not 0<n<=2000000:raise ValueError('Размер запроса')
    d=json.loads(self.rfile.read(n))
    if not isinstance(d,dict):raise ValueError('Ожидается объект')
    if self.headers.get('Content-Type','').split(';')[0]!='application/json':raise ValueError('Неверный тип запроса')
   raw=self.headers.get('X-Telegram-Init-Data','');tg=telegram(raw)
   tid=tg[0] if tg else ('demo' if DEMO and self.headers.get('X-Demo-Admin')=='1' else '')
   cv=next((x.strip()[11:] for x in self.headers.get('Cookie','').split(';') if x.strip().startswith('ta_session=')),'')
   guest=unsign(cv)
   if not guest:guest=secrets.token_hex(20);self.cookie=signed(guest)
   uid='tg:'+tid if tid and tid!='demo' else 'web:'+guest
   store=store_code(q.get('store',d.get('store',tg[2] if tg else '')))
   path=p.path[5:]
   if path=='health':
    with db() as c:c.execute('SELECT 1')
    return self.reply(200,{'ok':True})
   if path=='admin/sync' and post:
    with db() as c:
     if role(c,tid)[0]!='owner':raise PermissionError('Нет доступа')
    return self.reply(200,{'count':sync_catalog()})
   if path=='admin/audience/check' and post:
    with db() as c:
     if role(c,tid)[0]!='owner':raise PermissionError('Нет доступа')
     target=txt(d['tid'],20)
     if not one(c,'SELECT tid FROM ta_audience WHERE tid=?',(target,)):raise ValueError('Неизвестный пользователь')
    status=membership(target)
    with db() as c:c.execute('INSERT INTO ta_membership(tid,status,checked) VALUES(?,?,?) ON CONFLICT(tid) DO UPDATE SET status=excluded.status,checked=excluded.checked',(target,status,int(time.time())))
    return self.reply(200,{'status':status})
   if path=='admin/sheets' and post:
    with db() as c:
     if role(c,tid)[0]!='owner':raise PermissionError('Нет доступа')
    rawrows=retail_import.google_rows()
    with db() as c:result={'count':import_catalog(c,rawrows)}
    return self.reply(200,result)
   with db() as c:
    r,allowed=role(c,tid)
    if path.startswith('admin/') and r=='buyer':raise PermissionError('Нет доступа')
    if path in ('admin/design','admin/availability') and r!='owner':raise PermissionError('Нет доступа')
    if path=='catalog' and not post:
     now=int(time.time());c.execute('INSERT INTO ta_visits(uid,store,first_seen,last_seen) VALUES(?,?,?,?) ON CONFLICT(uid,store) DO UPDATE SET last_seen=excluded.last_seen',(uid,store,now,now))
     if tg:
      u=json.loads(dict(urllib.parse.parse_qsl(raw))['user']);name=' '.join(str(u.get(k,'')) for k in ('first_name','last_name')).strip()[:200]
      c.execute('INSERT INTO ta_audience(tid,name,username,first_seen,last_seen) VALUES(?,?,?,?,?) ON CONFLICT(tid) DO UPDATE SET name=excluded.name,username=excluded.username,last_seen=excluded.last_seen',(tid,name,str(u.get('username',''))[:100],now,now))
     s=one(c,'SELECT * FROM ta_stores WHERE code=?',(store,));over={x['sku']:x for x in rows(c,'SELECT * FROM ta_prices WHERE store=?',(store,))}
     result={'store':store,'shop':s['name'],'contacts':json.loads(s['contacts']),'role':r,'demo':DEMO,'products':[view_product(x,s,over.get(x['sku'])) for x in rows(c,'SELECT * FROM ta_products WHERE active=1 ORDER BY name')]}
     retail_drive.overlay(c,result['products'])
     result['design']=get_design(c)
     result['shops']=[{'code':x['code'],'name':x['name']} for x in rows(c,"SELECT code,name FROM ta_stores WHERE code<>'DIRECT' ORDER BY code")]
     availability={}
     for a in rows(c,"SELECT a.sku,a.store,a.status,a.updated FROM ta_store_availability a JOIN ta_products p ON p.sku=a.sku JOIN ta_stores s ON s.code=a.store WHERE p.active=1 AND a.store<>'DIRECT'"):
      availability.setdefault(a['sku'],{})[a['store']]={'status':a['status'],'updated':a['updated']}
     for product in result['products']:product['availability']=availability.get(product['sku'],{})
    elif path=='admin/availability' and not post:
     sku=txt(q.get('sku',''),100)
     if not one(c,'SELECT sku FROM ta_products WHERE sku=?',(sku,)):raise ValueError('Нет товара')
     result={'items':rows(c,'SELECT store,status,updated FROM ta_store_availability WHERE sku=?',(sku,)),'shops':[{'code':x['code'],'name':x['name']} for x in rows(c,"SELECT code,name FROM ta_stores WHERE code<>'DIRECT' ORDER BY code")]}
    elif path=='admin/availability' and post:
     sku=txt(d['sku'],100);values=d.get('statuses')
     if not one(c,'SELECT sku FROM ta_products WHERE sku=?',(sku,)):raise ValueError('Нет товара')
     allowed_codes={x['code'] for x in rows(c,"SELECT code FROM ta_stores WHERE code<>'DIRECT'")}
     if not isinstance(values,dict) or not values or set(values)-allowed_codes or any(v not in ('available','unavailable','unknown') for v in values.values()):raise ValueError('Проверьте наличие по магазинам')
     for code,status in values.items():
      c.execute('INSERT INTO ta_store_availability(sku,store,status,updated) VALUES(?,?,?,?) ON CONFLICT(sku,store) DO UPDATE SET status=excluded.status,updated=excluded.updated',(sku,code,status,int(time.time())))
     result={'ok':True}

    elif path=='design' and not post:result=get_design(c)
    elif path=='admin/design' and not post and r=='owner':result=get_design(c)
    elif path=='admin/design' and post and r=='owner':
     result=validate_design(d)
     c.execute('INSERT INTO ta_design(id,payload) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(js(result),))
    elif path=='admin/drive/status' and not post and r=='owner':result=retail_drive.status(c)
    elif path=='admin/drive/sync' and post and r=='owner':result=retail_drive.queue(c)
    elif path=='orders' and not post:
     result=rows(c,'SELECT id,store,mode,items,total,status,created,carrier,tracking,track_url,kind FROM ta_orders WHERE uid=? ORDER BY created DESC LIMIT 100',(uid,))
    elif path=='order' and post:
     first=one(c,'SELECT store FROM ta_visits WHERE uid=? ORDER BY first_seen,store LIMIT 1',(uid,))
     result,new=create_order(c,uid,store,first['store'] if first else store,d)
     if new:
      order_notice=one(c,'SELECT items,name,contact FROM ta_orders WHERE id=?',(result['id'],))
      recipients=json.loads(one(c,'SELECT managers FROM ta_stores WHERE code=?',(store,))['managers'])
      recipients=list(dict.fromkeys(recipients+([os.getenv('RETAIL_MANAGER_CHAT_ID')] if os.getenv('RETAIL_MANAGER_CHAT_ID') else sorted(OWNER))))
    elif path=='contact' and post:
     channel=d.get('channel')
     if channel not in ('telegram','whatsapp','max','phone'):raise ValueError('Канал')
     if one(c,'SELECT COUNT(*) AS n FROM ta_events WHERE uid=? AND created>?',(uid,int(time.time())-60))['n']<30:c.execute('INSERT INTO ta_events(id,uid,store,channel,sku,created) VALUES(?,?,?,?,?,?)',(secrets.token_hex(12),uid,store,channel,txt(d.get('sku',''),100),int(time.time())))
     result={'ok':True}
    elif path=='admin/data' and not post:
     # Managers see only assigned stores; product costs not exposed to them.
     allshops=rows(c,'SELECT * FROM ta_stores ORDER BY code');shops=[x for x in allshops if x['code'] in allowed]
     orders=rows(c,'SELECT * FROM ta_orders WHERE store IN ('+','.join('?' for _ in allowed)+') ORDER BY created DESC LIMIT 1000',tuple(allowed)) if allowed else []
     report=[];period=int(time.time())-30*86400
     for s in shops:
      code=s['code'];n=one(c,'SELECT COUNT(*) AS n FROM ta_visits WHERE store=? AND last_seen>=?',(code,period))['n'];click=one(c,'SELECT COUNT(*) AS n FROM ta_events WHERE store=? AND created>=?',(code,period))['n']
      agg=one(c,"SELECT COUNT(*) AS count,COALESCE(SUM(CASE WHEN status='delivered' AND kind='order' THEN total ELSE 0 END),0) AS revenue,COALESCE(SUM(CASE WHEN status='delivered' AND kind='order' THEN total-cost-expense ELSE 0 END),0) AS profit FROM ta_orders WHERE store=? AND created>=?",(code,period))
      channels={x['channel']:x['n'] for x in rows(c,'SELECT channel,COUNT(*) AS n FROM ta_events WHERE store=? AND created>=? GROUP BY channel',(code,period))}
      report.append({'channels':channels,'store':code,'name':s['name'],'visits':n,'clicks':click,**{k:int(v) for k,v in agg.items()}})
     if r!='owner':
      for o in orders:o.pop('cost',None);o.pop('expense',None)
      for a in report:a.pop('profit',None)
      for s in shops:s.pop('managers',None)
     result={'stores':shops,'orders':orders,'report':report,'products':rows(c,'SELECT * FROM ta_products ORDER BY name') if r=='owner' else [],'overrides':rows(c,'SELECT * FROM ta_prices') if r=='owner' else [],'role':r}
    elif path=='admin/audience' and not post and r=='owner':
     result={'users':rows(c,'SELECT a.*,m.status,m.checked FROM ta_audience a LEFT JOIN ta_membership m ON a.tid=m.tid ORDER BY last_seen DESC LIMIT 2000'),'total':one(c,'SELECT COUNT(*) AS n FROM ta_audience')['n'],'channel':bool(os.getenv('RETAIL_AUDIENCE_CHANNEL')),'visits':rows(c,"SELECT uid,store FROM ta_visits WHERE uid LIKE 'tg:%'")}
    elif path=='admin/import' and post and r=='owner':
     result={'count':import_catalog(c,retail_import.read_upload(d))}
    elif path=='admin/store' and post and r=='owner':
     code=store_code(d['code']);cs=contacts(d['contacts']);mgr=d.get('managers',[])
     if not isinstance(mgr,list) or len(mgr)>30 or any(not re.fullmatch(r'\d{1,20}',str(x)) for x in mgr):raise ValueError('Укажите Telegram ID менеджеров')
     c.execute('UPDATE ta_stores SET contacts=?,managers=?,avito_bp=?,safe_bp=? WHERE code=?',(js(cs),js([str(x) for x in mgr]),amount(d.get('avito_bp',0),10000),amount(d.get('safe_bp',0),10000),code));result={'ok':True}
    elif path=='admin/product' and post and r=='owner':save_product(c,d);result={'ok':True}
    elif path=='admin/override' and post and r=='owner':
     code=store_code(d['store']);sku=txt(d['sku'],100)
     if not one(c,'SELECT sku FROM ta_products WHERE sku=?',(sku,)):raise ValueError('Нет товара')
     c.execute('INSERT INTO ta_prices(store,sku,cash,avito,safe) VALUES(?,?,?,?,?) ON CONFLICT(store,sku) DO UPDATE SET cash=excluded.cash,avito=excluded.avito,safe=excluded.safe',(code,sku,*[amount(d.get(m,0)) for m in MODES]));result={'ok':True}
    elif path=='admin/order' and post:
     o=one(c,'SELECT * FROM ta_orders WHERE id=?',(txt(d['id'],80),))
     if not o or o['store'] not in allowed:raise PermissionError('Нет доступа')
     st=d['status']
     if st not in STATES:raise ValueError('Статус')
     carrier=txt(d.get('carrier',o['carrier']),100);tracking=txt(d.get('tracking',o['tracking']),120);track_url=url(d.get('track_url',o['track_url']))
     if st=='shipping' and not all((carrier,tracking,track_url)):raise ValueError('Укажите ТК, трек и HTTPS-ссылку')
     expense=amount(d.get('expense',o['expense'])) if r=='owner' else o['expense']
     c.execute('UPDATE ta_orders SET status=?,carrier=?,tracking=?,track_url=?,expense=? WHERE id=?',(st,carrier,tracking,track_url,expense,o['id']));result={'ok':True}
    else:return self.reply(404,{'error':'Не найдено'})
   if path=='order' and new:
    items='\n'.join(f"{i['name']} × {i['qty']}" for i in json.loads(order_notice['items']))
    message=f"TECH AVENUE · {STORES[store]}\nЗаявка {result['id']}\n{order_notice['name']} · {order_notice['contact']}\n{items}\n{MODES[d['mode']]} · "+(f"{result['total']} ₽" if d.get('kind','order')=='order' else 'Запрос цены')
    def send_all():
     for chat in recipients:notify(chat,message)
    threading.Thread(target=send_all,daemon=True).start()
   self.reply(200,result)
  except PermissionError as e:self.reply(403,{'error':str(e)})
  except (ValueError,KeyError,TypeError) as e:self.reply(400,{'error':str(e) if isinstance(e,ValueError) else 'Проверьте данные'})
  except Exception as e:
   print('TA_ERROR',type(e).__name__,flush=True);self.reply(500,{'error':'Сервис временно недоступен'})
if __name__=='__main__':
 if not DEMO and (not DSN or len(SECRET)<32 or not BOT or not OWNER):raise SystemExit('Set RETAIL_DATABASE_URL, RETAIL_SESSION_SECRET (32+ chars), RETAIL_BOT_TOKEN, RETAIL_OWNER_IDS')
 init()
 if SOURCE and os.getenv('CATALOG_AUTO_SYNC')=='1':
  def worker():
   while True:
    try:sync_catalog()
    except Exception as e:print('TA_SYNC_ERROR',type(e).__name__,flush=True)
    time.sleep(900)
  threading.Thread(target=worker,daemon=True).start()
 threading.Thread(target=retail_drive.worker,args=(db,),daemon=True).start()
 ThreadingHTTPServer(('127.0.0.1' if DEMO else '0.0.0.0',int(os.getenv('PORT','8000'))),Handler).serve_forever()
