"""RETAIL-only extensions. No wholesale writes; external services are opt-in."""
import os,json,time,re,secrets,threading,urllib.request,urllib.parse,urllib.error,gzip,tempfile
from pathlib import Path
from datetime import datetime,timezone

DEFAULT={'loyalty_enabled':False,'silver_threshold':50000,'silver_percent':2,'gold_threshold':150000,'gold_percent':5,'reminders_enabled':False,'reminder_hours':24,'ai_enabled':False}
STORES=('MT01','CT02','XP03','TP04','HT05','OF06','DIRECT')
def js(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def rows(c,q,a=()):return [dict(x) for x in c.execute(q,a)]
def one(c,q,a=()):
 r=c.execute(q,a).fetchone();return dict(r) if r else None
def integer(x,minv,maxv):
 if type(x) is not int or not minv<=x<=maxv:raise ValueError('Число вне допустимого диапазона')
 return x
def string(x,maxlen):
 if not isinstance(x,str) or len(x)>maxlen:raise ValueError('Некорректное текстовое поле')
 return x.strip()
def init(c):
 for sql in [
  'CREATE TABLE IF NOT EXISTS ta_enterprise(id INTEGER PRIMARY KEY,payload TEXT NOT NULL)',
  'CREATE TABLE IF NOT EXISTS ta_personal_offer(uid TEXT PRIMARY KEY,percent INTEGER NOT NULL,expires BIGINT NOT NULL)',
  'CREATE TABLE IF NOT EXISTS ta_reminder_consent(uid TEXT PRIMARY KEY,enabled INTEGER NOT NULL,updated BIGINT NOT NULL)',
  'CREATE TABLE IF NOT EXISTS ta_reminder_delivery(uid TEXT PRIMARY KEY,attempted BIGINT NOT NULL)',
  'CREATE TABLE IF NOT EXISTS ta_saved_cart(uid TEXT PRIMARY KEY,store TEXT NOT NULL,payload TEXT NOT NULL,updated BIGINT NOT NULL,attempted BIGINT NOT NULL DEFAULT 0,state TEXT NOT NULL DEFAULT \'pending\')',
  'CREATE TABLE IF NOT EXISTS ta_avito_listing(store TEXT NOT NULL,id TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(store,id))',
  'CREATE TABLE IF NOT EXISTS ta_avito_link(store TEXT NOT NULL,sku TEXT NOT NULL,id TEXT NOT NULL,PRIMARY KEY(store,sku))',
  'CREATE TABLE IF NOT EXISTS ta_job_status(name TEXT PRIMARY KEY,state TEXT NOT NULL,updated BIGINT NOT NULL,detail TEXT NOT NULL)',
  'CREATE TABLE IF NOT EXISTS ta_audit(id TEXT PRIMARY KEY,actor TEXT NOT NULL,action TEXT NOT NULL,created BIGINT NOT NULL)',
  'CREATE TABLE IF NOT EXISTS ta_ai_usage(day TEXT NOT NULL,uid TEXT NOT NULL,count INTEGER NOT NULL,PRIMARY KEY(day,uid))',
  'CREATE INDEX IF NOT EXISTS ta_orders_uid_status ON ta_orders(uid,status,kind)',
  'CREATE INDEX IF NOT EXISTS ta_saved_cart_due ON ta_saved_cart(state,updated)',
  'CREATE INDEX IF NOT EXISTS ta_audit_date ON ta_audit(created)',
  'CREATE INDEX IF NOT EXISTS ta_visits_store_last ON ta_visits(store,last_seen)',
  'CREATE INDEX IF NOT EXISTS ta_events_store_date ON ta_events(store,created)'
 ]:c.execute(sql)
def settings(c):
 r=one(c,'SELECT payload FROM ta_enterprise WHERE id=1')
 return DEFAULT| (json.loads(r['payload']) if r else {})
def save_settings(c,d):
 if set(d)!=set(DEFAULT):raise ValueError('Проверьте настройки')
 for k in ('loyalty_enabled','reminders_enabled','ai_enabled'):
  if type(d[k]) is not bool:raise ValueError('Проверьте переключатели')
 for k in ('silver_percent','gold_percent'):integer(d[k],0,15)
 for k in ('silver_threshold','gold_threshold'):integer(d[k],1,1000000000)
 integer(d['reminder_hours'],6,168)
 if d['gold_threshold']<=d['silver_threshold'] or d['gold_percent']<d['silver_percent']:raise ValueError('Проверьте уровни лояльности')
 c.execute('INSERT INTO ta_enterprise(id,payload) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(js(d),))
 # Turning off reminders revokes queued delivery; consent remains but customers must update cart.
 if not d['reminders_enabled']:c.execute('DELETE FROM ta_saved_cart')
 return d
def audit(c,actor,action):
 c.execute('INSERT INTO ta_audit(id,actor,action,created) VALUES(?,?,?,?)',(secrets.token_hex(12),actor,action,int(time.time())))
def loyalty(c,uid):
 cfg=settings(c)
 if not uid.startswith('tg:'):return {'available':False,'enabled':cfg['loyalty_enabled'],'spent':0,'tier':'Гость','percent':0,'personal':0}
 spend=int(one(c,"SELECT COALESCE(SUM(total),0) AS n FROM ta_orders WHERE uid=? AND status='delivered' AND kind='order'",(uid,))['n'])
 tier='Базовый';pct=0
 if cfg['loyalty_enabled']:
  if spend>=cfg['gold_threshold']:tier='Gold';pct=cfg['gold_percent']
  elif spend>=cfg['silver_threshold']:tier='Silver';pct=cfg['silver_percent']
 offer=one(c,'SELECT percent,expires FROM ta_personal_offer WHERE uid=? AND expires>?',(uid,int(time.time())))
 return {'available':True,'enabled':cfg['loyalty_enabled'],'spent':spend,'tier':tier,'percent':pct,'personal':offer['percent'] if offer else 0,'personal_expires':offer['expires'] if offer else 0,'silver_threshold':cfg['silver_threshold'],'gold_threshold':cfg['gold_threshold']}
def personal(c,d):
 tid=string(d['tid'],20)
 if not re.fullmatch(r'\d{1,20}',tid) or not one(c,'SELECT tid FROM ta_audience WHERE tid=?',(tid,)):raise ValueError('Покупатель не найден в аудитории')
 pct=integer(d['percent'],0,15);end=integer(d['expires'],0,4102444800)
 if not pct:c.execute('DELETE FROM ta_personal_offer WHERE uid=?',('tg:'+tid,))
 else:
  if end<=int(time.time()):raise ValueError('Укажите будущую дату окончания')
  c.execute('INSERT INTO ta_personal_offer(uid,percent,expires) VALUES(?,?,?) ON CONFLICT(uid) DO UPDATE SET percent=excluded.percent,expires=excluded.expires',('tg:'+tid,pct,end))
 return {'ok':True}
def consent(c,uid):
 r=one(c,'SELECT enabled FROM ta_reminder_consent WHERE uid=?',(uid,))
 return {'available':uid.startswith('tg:'),'enabled':bool(r and r['enabled']),'feature':settings(c)['reminders_enabled']}
def set_consent(c,uid,d):
 if not uid.startswith('tg:'):raise PermissionError('Войдите через Telegram')
 enabled=d.get('enabled')
 if type(enabled) is not bool:raise ValueError('Неверное согласие')
 if enabled and not settings(c)['reminders_enabled']:raise ValueError('Напоминания выключены магазином')
 c.execute('INSERT INTO ta_reminder_consent(uid,enabled,updated) VALUES(?,?,?) ON CONFLICT(uid) DO UPDATE SET enabled=excluded.enabled,updated=excluded.updated',(uid,int(enabled),int(time.time())))
 if not enabled:c.execute('DELETE FROM ta_saved_cart WHERE uid=?',(uid,))
 return consent(c,uid)
def save_cart(c,uid,store,d):
 if not uid.startswith('tg:') or not settings(c)['reminders_enabled'] or not consent(c,uid)['enabled']:return {'saved':False}
 items=d.get('items')
 if not isinstance(items,list) or len(items)>30:raise ValueError('Проверьте корзину')
 if not items:
  c.execute('DELETE FROM ta_saved_cart WHERE uid=?',(uid,));return {'saved':True}
 out=[];seen=set()
 for x in items:
  sku=string(x['sku'],100);q=integer(x['qty'],1,1000);mode=x['mode']
  if sku in seen or mode not in ('cash','avito','safe') or not one(c,'SELECT sku FROM ta_products WHERE sku=? AND active=1',(sku,)):raise ValueError('Некорректная корзина')
  seen.add(sku);out.append({'sku':sku,'qty':q,'mode':mode})
 payload=js(sorted(out,key=lambda a:a['sku']));now=int(time.time())
 old=one(c,'SELECT * FROM ta_saved_cart WHERE uid=?',(uid,))
 if old and old['payload']==payload and old['store']==store:return {'saved':True}
 if old:now=max(now,old['updated']+1)
 c.execute("INSERT INTO ta_saved_cart(uid,store,payload,updated,attempted,state) VALUES(?,?,?,?,0,'pending') ON CONFLICT(uid) DO UPDATE SET store=excluded.store,payload=excluded.payload,updated=excluded.updated,state='pending'",(uid,store,payload,now))
 return {'saved':True}
def clear_cart(c,uid):
 c.execute('DELETE FROM ta_saved_cart WHERE uid=?',(uid,))
def job(c,name,state,detail=''):
 c.execute('INSERT INTO ta_job_status(name,state,updated,detail) VALUES(?,?,?,?) ON CONFLICT(name) DO UPDATE SET state=excluded.state,updated=excluded.updated,detail=excluded.detail',(name,state,int(time.time()),str(detail)[:200]))
def reminders_once(db,notify,now=None):
 now=int(time.time()) if now is None else now
 with db() as c:
  cfg=settings(c)
  if not cfg['reminders_enabled']:return 0
  # Remove stale carts and limit to one attempt per 7 days, no retry after a failed send.
  c.execute('DELETE FROM ta_saved_cart WHERE updated<?',(now-30*86400,))
  due=rows(c,"SELECT t.* FROM ta_saved_cart t JOIN ta_reminder_consent s ON s.uid=t.uid WHERE s.enabled=1 AND t.state='pending' AND t.updated<=? AND (t.attempted=0 OR t.attempted<=?) ORDER BY t.updated LIMIT 20",(now-cfg['reminder_hours']*3600,now-7*86400))
 count=0
 for a in due:
  with db() as c:
   if not settings(c)['reminders_enabled'] or not consent(c,a['uid'])['enabled']:continue
   last=one(c,'SELECT attempted FROM ta_reminder_delivery WHERE uid=?',(a['uid'],))
   if last and last['attempted']>now-7*86400:continue
   if one(c,'SELECT id FROM ta_orders WHERE uid=? AND created>=? LIMIT 1',(a['uid'],a['updated'])):
    clear_cart(c,a['uid']);continue
   changed=c.execute("UPDATE ta_saved_cart SET attempted=?,state='attempted' WHERE uid=? AND updated=? AND state='pending'",(now,a['uid'],a['updated'])).rowcount
   if changed:c.execute('INSERT INTO ta_reminder_delivery(uid,attempted) VALUES(?,?) ON CONFLICT(uid) DO UPDATE SET attempted=excluded.attempted',(a['uid'],now))
  if not changed:continue
  # Re-check immediately before sending; no confidential cart contents in message.
  with db() as c:
   r=one(c,'SELECT state,updated FROM ta_saved_cart WHERE uid=?',(a['uid'],))
   if not r or r['updated']!=a['updated'] or r['state']!='attempted' or not consent(c,a['uid'])['enabled'] or not settings(c)['reminders_enabled']:continue
  ok=notify(a['uid'][3:],'TECH AVENUE RETAIL\nВы оставили товары в корзине. Если покупка ещё актуальна, откройте мини-приложение. Отключить напоминания можно в профиле.')
  with db() as c:c.execute("UPDATE ta_saved_cart SET state=? WHERE uid=? AND updated=? AND state='attempted'",('sent' if ok else 'failed',a['uid'],a['updated']))
  count+=1
 return count

def avito_credentials(store):
 if store not in STORES:raise ValueError('Неизвестный магазин')
 return os.getenv('RETAIL_AVITO_'+store+'_CLIENT_ID',''),os.getenv('RETAIL_AVITO_'+store+'_CLIENT_SECRET','')
def avito_configured(store):return all(avito_credentials(store))
def request_json(url,headers=None,data=None,timeout=12):
 req=urllib.request.Request(url,headers=headers or {},data=data)
 with urllib.request.urlopen(req,timeout=timeout) as r:
  return json.loads(r.read(4_000_001))
def avito_fetch(store,request=request_json):
 cid,secret=avito_credentials(store)
 if not cid or not secret:raise ValueError('Настройте ключи Авито для выбранного магазина')
 body=urllib.parse.urlencode({'grant_type':'client_credentials','client_id':cid,'client_secret':secret}).encode()
 token=request('https://api.avito.ru/token',{'Content-Type':'application/x-www-form-urlencoded'},body)['access_token']
 if not isinstance(token,str) or not token:raise ValueError('Авито не вернул токен')
 result={}
 for page in range(1,21):
  q=urllib.parse.urlencode({'page':page,'per_page':50})
  j=request('https://api.avito.ru/core/v1/items?'+q,{'Authorization':'Bearer '+token})
  raw=j.get('resources')
  if not isinstance(raw,list):raise ValueError('Неизвестный формат ответа Авито')
  for a in raw:
   key=str(a['id'])
   if not re.fullmatch(r'\d{1,30}',key):raise ValueError('Некорректный ID объявления')
   u=a.get('url','');p=urllib.parse.urlsplit(u) if isinstance(u,str) else None
   safe_url=u if p and p.scheme=='https' and p.hostname in ('avito.ru','www.avito.ru') and not p.username and not p.password and not any(ord(ch)<33 or ch=='\\' for ch in u) else ''
   val=a.get('price')
   result[key]={'id':key,'title':str(a.get('title',''))[:300],'status':str(a.get('status','unknown'))[:40],'price':val if type(val) is int and 0<=val<=1000000000 else None,'url':safe_url}
  if len(raw)<50:return list(result.values())
 raise ValueError('Лимит 1000 объявлений; прошлый снимок сохранён')
AVITO_LOCK=threading.Lock()
def avito_sync(db,store,fetch=avito_fetch):
 if not AVITO_LOCK.acquire(False):raise ValueError('Синхронизация уже выполняется')
 try:
  with db() as c:job(c,'avito:'+store,'running')
  try:
   items=fetch(store)
   with db() as c:
    c.execute('DELETE FROM ta_avito_listing WHERE store=?',(store,))
    for a in items:c.execute('INSERT INTO ta_avito_listing(store,id,payload) VALUES(?,?,?)',(store,a['id'],js(a)))
    job(c,'avito:'+store,'ok',str(len(items)))
   return {'count':len(items)}
  except Exception as e:
   with db() as c:job(c,'avito:'+store,'error','HTTP '+str(e.code) if isinstance(e,urllib.error.HTTPError) else type(e).__name__)
   raise ValueError('Не удалось получить объявления. Предыдущий снимок сохранён.') from None
 finally:AVITO_LOCK.release()
def avito_status(c):
 return [{'store':s,'configured':avito_configured(s),'count':one(c,'SELECT COUNT(*) AS n FROM ta_avito_listing WHERE store=?',(s,))['n'],'job':one(c,'SELECT state,updated,detail FROM ta_job_status WHERE name=?',('avito:'+s,))} for s in STORES]
def avito_list(c,store):
 if store not in STORES:raise ValueError('Неизвестный магазин')
 return {'items':[json.loads(r['payload']) for r in rows(c,'SELECT payload FROM ta_avito_listing WHERE store=? ORDER BY id',(store,))],'links':rows(c,'SELECT sku,id FROM ta_avito_link WHERE store=?',(store,))}
def avito_link(c,d):
 store=d['store'];sku=string(d['sku'],100);key=string(d['id'],30)
 if store not in STORES or not one(c,'SELECT sku FROM ta_products WHERE sku=?',(sku,)):raise ValueError('Проверьте магазин и модель')
 if not key:c.execute('DELETE FROM ta_avito_link WHERE store=? AND sku=?',(store,sku))
 else:
  if not one(c,'SELECT id FROM ta_avito_listing WHERE store=? AND id=?',(store,key)):raise ValueError('Объявление отсутствует в снимке')
  c.execute('INSERT INTO ta_avito_link(store,sku,id) VALUES(?,?,?) ON CONFLICT(store,sku) DO UPDATE SET id=excluded.id',(store,sku,key))
 return {'ok':True}
def avito_public(c,store):
 out={}
 for r in rows(c,'SELECT l.sku,a.payload FROM ta_avito_link l JOIN ta_avito_listing a ON a.store=l.store AND a.id=l.id WHERE l.store=?',(store,)):
  p=json.loads(r['payload'])
  if p['status']=='active' and p['url']:out[r['sku']]=p['url']
 return out

def ai_configured():return bool(os.getenv('RETAIL_OPENAI_API_KEY') and os.getenv('RETAIL_OPENAI_MODEL'))
def shortlist(products,category,budget,priority):
 out=[p for p in products if (not category or p['category']==category) and (not budget or p['prices']['cash'] and p['prices']['cash']<=budget)]
 def metric(p,key):
  v=p['specs'].get(key,'')
  m=re.fullmatch(r'\s*(\d+(?:[.,]\d+)?)\s*(?:Вт|W|А[·⋅ ]?ч|Ah|км/ч)?\s*',v,re.I)
  return float(m[1].replace(',','.')) if m else -1
 def score(p):
  cash=p['prices']['cash'];value=-cash if cash else -10**12
  if priority=='power':value=metric(p,'Мощность')
  elif priority=='battery':value=metric(p,'Ёмкость аккумулятора')
  return (bool(p['stock']),bool(cash),value)
 return sorted(out,key=score,reverse=True)[:8]
def ai_rank(candidates,priority,request=request_json):
 # Only public catalog fields + structured preference, no customer details.
 if not ai_configured():return None
 payload={'model':os.environ['RETAIL_OPENAI_MODEL'],'store':False,'max_output_tokens':300,'input':'Верни только JSON массив SKU (максимум 3) из этих товаров, наиболее подходящих для приоритета '+priority+'. Не выдумывай товары. '+js([{k:p[k] for k in ('sku','name','specs','prices','stock')} for p in candidates])}
 j=request('https://api.openai.com/v1/responses',{'Authorization':'Bearer '+os.environ['RETAIL_OPENAI_API_KEY'],'Content-Type':'application/json'},js(payload).encode())
 output=''.join(v.get('text','') for x in j.get('output',[]) for v in x.get('content',[]) if v.get('type')=='output_text')
 keys=json.loads(output);valid={p['sku'] for p in candidates}
 if not isinstance(keys,list) or not 1<=len(keys)<=3 or any(not isinstance(k,str) or k not in valid for k in keys) or len(set(keys))!=len(keys):return None
 return keys
def reserve_ai(c,uid):
 # Authenticated users only; per-user and hard global daily cap. Global counter atomically increments.
 day=datetime.now(timezone.utc).date().isoformat()
 for key,limit in [(uid,5),('global',100)]:
  c.execute('INSERT INTO ta_ai_usage(day,uid,count) VALUES(?,?,0) ON CONFLICT(day,uid) DO NOTHING',(day,key))
  if not c.execute('UPDATE ta_ai_usage SET count=count+1 WHERE day=? AND uid=? AND count<?',(day,key,limit)).rowcount:return False
 return True
def backup(c):
 names=('ta_stores','ta_products','ta_prices','ta_audience','ta_membership','ta_visits','ta_orders','ta_events','ta_design','ta_store_availability','ta_promotions','ta_business','ta_order_discount','ta_enterprise','ta_personal_offer','ta_reminder_consent','ta_reminder_delivery','ta_saved_cart','ta_avito_listing','ta_avito_link','ta_audit','ta_drive_media','ta_drive_state')
 # Logical snapshot, no tokens or environment. Excludes media cache bytes and transient jobs.
 return {'format':'tech-avenue-retail-logical-export-v1','created':int(time.time()),'tables':{name:rows(c,'SELECT * FROM '+name) for name in names}}
def backup_snapshot(db,postgres=False):
 with db() as c:
  if postgres:c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
  else:c.execute('BEGIN')
  return backup(c)
def backup_disk(db,postgres=False,folder=None):
 path=Path(folder or os.getenv('RETAIL_BACKUP_DIR',''))
 if not path.is_absolute() or not path.is_dir():raise ValueError('Укажите существующую закрытую папку на постоянном диске')
 payload=backup_snapshot(db,postgres);stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
 target=path/('tech-avenue-retail-'+stamp+'.json.gz')
 fd,tmp=tempfile.mkstemp(prefix='.retail-backup-',dir=path)
 try:
  with os.fdopen(fd,'wb') as f:
   with gzip.GzipFile(fileobj=f,mode='wb') as z:z.write(js(payload).encode())
   f.flush();os.fsync(f.fileno())
  os.replace(tmp,target)
 finally:
  if os.path.exists(tmp):os.unlink(tmp)
 for p in path.glob('tech-avenue-retail-*.json.gz'):
  if re.fullmatch(r'tech-avenue-retail-\d{8}T\d{6}Z\.json\.gz',p.name) and not p.is_symlink() and p.stat().st_mtime<time.time()-7*86400:p.unlink()
 return target.name
def overview(c):
 return {'settings':settings(c),'backup_auto':os.getenv('RETAIL_BACKUP_AUTO')=='1' and bool(os.getenv('RETAIL_BACKUP_DIR')),'sheets_auto':os.getenv('RETAIL_SHEETS_AUTO_SYNC')=='1','avito':avito_status(c),'ai_configured':ai_configured(),'jobs':rows(c,'SELECT * FROM ta_job_status ORDER BY name'),'audit':rows(c,'SELECT actor,action,created FROM ta_audit ORDER BY created DESC LIMIT 50'),'offers':rows(c,'SELECT uid,percent,expires FROM ta_personal_offer ORDER BY expires DESC LIMIT 200'),'reminders':{r['state']:r['n'] for r in rows(c,'SELECT state,COUNT(*) AS n FROM ta_saved_cart GROUP BY state')}}
def worker(db,notify,postgres=False,sheets_sync=None):
 while True:
  try:
   try:
    reminders_once(db,notify)
    with db() as c:job(c,'reminders','ok')
   except Exception:
    with db() as c:job(c,'reminders','error','worker')
   tasks=[]
   if os.getenv('RETAIL_BACKUP_AUTO')=='1' and os.getenv('RETAIL_BACKUP_DIR'):tasks.append(('backup',86400,lambda:backup_disk(db,postgres)))
   if os.getenv('RETAIL_SHEETS_AUTO_SYNC')=='1' and sheets_sync:tasks.append(('sheets',3600,sheets_sync))
   for name,interval,fn in tasks:
    with db() as c:r=one(c,'SELECT state,updated FROM ta_job_status WHERE name=?',(name,))
    if r and r['updated']>time.time()-(interval if r['state']=='ok' else 3600):continue
    try:
     detail=fn()
     with db() as c:job(c,name,'ok',str(detail))
    except Exception as e:
     with db() as c:job(c,name,'error',type(e).__name__)
   if os.getenv('RETAIL_AVITO_AUTO_SYNC')=='1':
    for s in STORES:
     if avito_configured(s):
      with db() as c:r=one(c,'SELECT updated FROM ta_job_status WHERE name=?',('avito:'+s,))
      if not r or r['updated']<int(time.time())-3600:
       try:avito_sync(db,s)
       except Exception:pass
  except Exception as e:print('TA_ENTERPRISE_WORKER',type(e).__name__,flush=True)
  time.sleep(60)
