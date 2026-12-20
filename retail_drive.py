"""Read-only shared Google Drive gallery. Retail-only persistent index."""
import os, re, json, time, secrets, threading, unicodedata, io, hashlib
from collections import Counter, OrderedDict
ROOT=os.getenv('RETAIL_GOOGLE_DRIVE_PHOTO_FOLDER','').strip()
FOLDER='application/vnd.google-apps.folder'
MIMES={'image/jpeg','image/png','image/webp'}
MAX=8*1024*1024
SKU=re.compile(r'^([a-z0-9]+(?:[-_][a-z0-9]+)*)\s+[—–-]\s+(.+)$',re.I)
ID=re.compile(r'[A-Za-z0-9_-]+')
TOKEN=re.compile(r'[a-f0-9]{48}')
CACHE=OrderedDict(); LOCK=threading.Lock(); SLOTS=threading.BoundedSemaphore(2)
def configured():
 return bool(ID.fullmatch(ROOT) and (os.getenv('GOOGLE_SERVICE_ACCOUNT_JSON') or os.getenv('RETAIL_GOOGLE_SERVICE_ACCOUNT_JSON')))
def automatic():return os.getenv('RETAIL_DRIVE_AUTO_SYNC','1')!='0'
def init(c):
 c.execute("CREATE TABLE IF NOT EXISTS ta_drive_media(sku TEXT NOT NULL,product_name TEXT NOT NULL,brand TEXT NOT NULL,position INTEGER NOT NULL,token TEXT NOT NULL UNIQUE,file_id TEXT NOT NULL,version TEXT NOT NULL,size BIGINT NOT NULL,PRIMARY KEY(sku,position))")
 c.execute("CREATE TABLE IF NOT EXISTS ta_drive_state(id INTEGER PRIMARY KEY,state TEXT NOT NULL,started BIGINT NOT NULL DEFAULT 0,finished BIGINT NOT NULL DEFAULT 0,lease TEXT NOT NULL DEFAULT '',report TEXT NOT NULL DEFAULT '{}')")
 c.execute("INSERT INTO ta_drive_state(id,state) VALUES(1,'idle') ON CONFLICT(id) DO NOTHING")
def key(name,brand=''):
 def norm(x):
  x=unicodedata.normalize('NFKC',str(x)).casefold().strip()
  x=re.sub(r'plus\b','+',x)
  return re.sub(r'[\s_\-]+','',x).replace(',','.')
 n,b=norm(name),norm(brand)
 return b+n if b and not n.startswith(b) else n
class Drive:
 def __init__(self):
  import google.oauth2.service_account
  from google.auth.transport.requests import AuthorizedSession
  info=json.loads(os.getenv('RETAIL_GOOGLE_SERVICE_ACCOUNT_JSON') or os.environ['GOOGLE_SERVICE_ACCOUNT_JSON'])
  creds=google.oauth2.service_account.Credentials.from_service_account_info(info,scopes=['https://www.googleapis.com/auth/drive.readonly'])
  self.session=AuthorizedSession(creds)
  self.deadline=time.monotonic()+240
 def children(self,parent):
  if not ID.fullmatch(parent):raise ValueError('invalid id')
  found=[];page=None
  while True:
   if time.monotonic()>self.deadline:raise TimeoutError()
   params={'q':"'"+parent+"' in parents and trashed=false",'pageSize':100,'fields':'nextPageToken,files(id,name,mimeType,size,version,md5Checksum,modifiedTime)','supportsAllDrives':'true','includeItemsFromAllDrives':'true'}
   if page:params['pageToken']=page
   with self.session.get('https://www.googleapis.com/drive/v3/files',params=params,timeout=15) as r:
    r.raise_for_status(); d=r.json()
   found.extend(d['files']);page=d.get('nextPageToken')
   if len(found)>1500:raise ValueError('folder limit')
   if not page:return found
 def download(self,file_id,version):
  if not ID.fullmatch(file_id):raise ValueError()
  base='https://www.googleapis.com/drive/v3/files/'+file_id
  with self.session.get(base,params={'fields':'version,md5Checksum,modifiedTime,trashed,mimeType,size','supportsAllDrives':'true'},timeout=12) as r:
   r.raise_for_status();meta=r.json()
  if meta.get('trashed') or meta.get('mimeType') not in MIMES or str(meta.get('version') or meta.get('md5Checksum') or meta.get('modifiedTime') or '')!=version:raise ValueError('file changed')
  with self.session.get(base,params={'alt':'media','supportsAllDrives':'true'},stream=True,timeout=15) as r:
   r.raise_for_status();out=bytearray()
   for chunk in r.iter_content(65536):
    out.extend(chunk)
    if len(out)>MAX:raise ValueError('image too large')
   return bytes(out)
 def close(self):self.session.close()
def scan(drive,root):
 entries=[]; visited=set(); count=0
 def inspect(folder,depth):
  nonlocal count
  if folder['id'] in visited:return
  visited.add(folder['id']);count+=1
  if count>1200:raise ValueError('scan limit')
  m=SKU.fullmatch(folder['name'].strip())
  children=drive.children(folder['id'])
  if m:
   files=[]
   for f in children:
    v=str(f.get('version') or f.get('md5Checksum') or f.get('modifiedTime') or '')
    if f.get('mimeType') in MIMES and ID.fullmatch(f.get('id','')) and 0<int(f.get('size') or 0)<=MAX and v:
     files.append(dict(f,version=v))
   files=sorted(files,key=lambda f:(f['name'].casefold(),f['id']))[:3]
   entries.append({'sku':m[1].upper(),'name':m[2],'files':files})
  elif depth<1:
   for f in children:
    if f.get('mimeType')==FOLDER:inspect(f,depth+1)
 for f in drive.children(root):
  if f.get('mimeType')==FOLDER:inspect(f,0)
 if not entries or not any(e['files'] for e in entries):raise ValueError('empty shared folder')
 return entries
def match(products,entries):
 pn=Counter(key(p['name'],p['brand']) for p in products)
 en=Counter(key(e['name']) for e in entries)
 byname={key(e['name']):e for e in entries if en[key(e['name'])]==1}
 result=[]
 for p in products:
  k=key(p['name'],p['brand'])
  exact=[e for e in entries if e['sku']==p['sku'].upper() and key(e['name'])==k]
  chosen=exact[0] if len(exact)==1 else byname.get(k) if not exact and pn[k]==1 else None
  if chosen and chosen['files']:result.append((p,chosen))
 return result
def apply(c,entries):
 products=[dict(x) for x in c.execute('SELECT sku,name,brand FROM ta_products WHERE active=1')]
 mapped=match(products,entries)
 if products and not mapped:raise ValueError('no matching models')
 old={(r['sku'],r['file_id'],r['version']):r['token'] for r in c.execute('SELECT sku,file_id,version,token FROM ta_drive_media')}
 c.execute('DELETE FROM ta_drive_media')
 for p,e in mapped:
  for i,f in enumerate(e['files']):
   token=old.get((p['sku'],f['id'],f['version'])) or secrets.token_hex(24)
   c.execute('INSERT INTO ta_drive_media(sku,product_name,brand,position,token,file_id,version,size) VALUES(?,?,?,?,?,?,?,?)',(p['sku'],p['name'],p['brand'],i,token,f['id'],f['version'],int(f['size'])))
 mapped_skus={p['sku'] for p,e in mapped}
 return {'products':len(products),'matched':len(mapped),'photos':sum(len(e['files']) for p,e in mapped),'unmatched':len(products)-len(mapped),'missing':[p['sku']+' — '+p['name'] for p in products if p['sku'] not in mapped_skus][:40]}
def status(c):
 d=dict(c.execute('SELECT * FROM ta_drive_state WHERE id=1').fetchone())
 return {'configured':configured(),'automatic':automatic(),'state':d['state'],'started':d['started'],'finished':d['finished'],'report':json.loads(d['report']),'photos':c.execute('SELECT COUNT(*) AS n FROM ta_drive_media').fetchone()['n']}
def queue(c):
 if not configured():raise ValueError('Настройте общую папку Google Drive и сервисный аккаунт')
 now=int(time.time())
 c.execute("UPDATE ta_drive_state SET state='queued',lease='' WHERE id=1 AND (state NOT IN ('running','queued') OR (state='running' AND started<?))",(now-600,))
 return status(c)
def once(db,drive_factory=Drive):
 now=int(time.time());lease=secrets.token_hex(20)
 with db() as c:
  claim=c.execute("UPDATE ta_drive_state SET state='running',started=?,lease=? WHERE id=1 AND (state='queued' OR (state='running' AND started<?) OR (state NOT IN ('queued','running') AND finished<? AND ?=1))",(now,lease,now-600,now-3600,int(automatic()))).rowcount
 if not claim:return
 try:
  driver=drive_factory()
  try:entries=scan(driver,ROOT)
  finally:driver.close()
  with db() as c:
   if not c.execute("UPDATE ta_drive_state SET state='running' WHERE id=1 AND lease=?",(lease,)).rowcount:return
   report=apply(c,entries)
   c.execute("UPDATE ta_drive_state SET state='done',finished=?,lease='',report=? WHERE id=1 AND lease=?",(int(time.time()),json.dumps(report,ensure_ascii=False),lease))
 except Exception as exc:
  print('TA_DRIVE_SYNC',type(exc).__name__,flush=True)
  with db() as c:
   c.execute("UPDATE ta_drive_state SET state='error',finished=?,lease='',report=? WHERE id=1 AND lease=?",(int(time.time()),json.dumps({'error':'Не удалось обновить фотографии. Проверьте доступ, структуру папок и совпадение моделей. Предыдущий каталог сохранён.'},ensure_ascii=False),lease))
def worker(db):
 while True:
  try:
   if configured():once(db)
  except Exception as exc:print('TA_DRIVE_WORKER',type(exc).__name__,flush=True)
  time.sleep(8)
def overlay(c,products):
 images={}
 for r in c.execute('SELECT m.sku,m.token FROM ta_drive_media m JOIN ta_products p ON p.sku=m.sku AND p.name=m.product_name AND p.brand=m.brand WHERE p.active=1 ORDER BY m.sku,m.position'):
  images.setdefault(r['sku'],[]).append('/media/drive/'+r['token'])
 for p in products:
  if p['sku'] in images:p['photos']=images[p['sku']]
def media(db,token):
 if not TOKEN.fullmatch(token):raise FileNotFoundError()
 with db() as c:
  r=c.execute('SELECT m.file_id,m.version FROM ta_drive_media m JOIN ta_products p ON p.sku=m.sku AND p.name=m.product_name AND p.brand=m.brand WHERE p.active=1 AND m.token=?',(token,)).fetchone()
 if not r:raise FileNotFoundError()
 with LOCK:
  if token in CACHE:CACHE.move_to_end(token);return CACHE[token]
 if not SLOTS.acquire(timeout=3):raise TimeoutError()
 try:
  from PIL import Image,ImageOps
  driver=Drive()
  try:raw=driver.download(r['file_id'],r['version'])
  finally:driver.close()
  with Image.open(io.BytesIO(raw)) as im:
   if im.width*im.height>12000000 or im.format not in ('JPEG','PNG','WEBP'):raise ValueError('invalid image')
   im=ImageOps.exif_transpose(im);im.thumbnail((1400,1400));im=im.convert('RGBA' if 'A' in im.getbands() else 'RGB')
   out=io.BytesIO();im.save(out,format='WEBP',quality=84); b=out.getvalue()
  with LOCK:
   CACHE[token]=b
   while sum(map(len,CACHE.values()))>16*1024*1024 or len(CACHE)>100:CACHE.popitem(last=False)
  return b
 finally:SLOTS.release()
