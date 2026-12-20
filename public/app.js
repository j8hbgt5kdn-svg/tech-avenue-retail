'use strict';
const $=s=>document.querySelector(s), A=$('#app'), D=$('#modal'), T=window.Telegram?.WebApp;
T?.ready();T?.expand();
const modes={cash:'За наличные',avito:'Авито Доставка',safe:'С полной защитой'}, states={new:'Новая',accepted:'Принят',assembling:'Собирается',shipping:'Передан в ТК',delivered:'Доставлен',cancelled:'Отменён'};
const specs=['Мощность','Скорость','Напряжение','Ёмкость аккумулятора','Размер колёс'];
const storeCodes=['MT01','CT02','XP03','TP04','HT05','OF06','DIRECT'];
const initial=new URLSearchParams(location.search).get('store')||T?.initDataUnsafe?.start_param||localStorage.getItem('ta_store')||'DIRECT';
let store=storeCodes.includes(initial)?initial:'DIRECT', data=null,page='catalog',cat='',search='',revision=0,mode='cash', demoAdmin=false, adminData=null;
localStorage.setItem('ta_store',store);
let favorites=new Set(),cart={};try{const f=JSON.parse(localStorage.getItem('ta_fav')||'[]');if(Array.isArray(f))favorites=new Set(f)}catch{}try{const c=JSON.parse(localStorage.getItem('ta_cart_'+store)||'{}');if(c&&typeof c==='object'&&!Array.isArray(c))cart=c}catch{}
const rub=x=>x==null?'По запросу':Number(x).toLocaleString('ru-RU')+' ₽';
const el=(tag,cls,content)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(content!==undefined)n.textContent=content;return n};
// Small original line icons. Labels and existing handlers remain unchanged.
const iconPaths={catalog:'<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',favorite:'<path d="M20.8 5.8a5.2 5.2 0 0 0-7.4 0L12 7.2l-1.4-1.4a5.2 5.2 0 0 0-7.4 7.3L12 22l8.8-8.9a5.2 5.2 0 0 0 0-7.3Z"/>',basket:'<path d="M3 4h2l2.5 12h11l2-8H6"/><circle cx="9" cy="20" r="1.2"/><circle cx="18" cy="20" r="1.2"/>',profile:'<circle cx="12" cy="8" r="4"/><path d="M4 21v-2a8 8 0 0 1 16 0v2"/>',report:'<path d="M3 20h18M6 17V9m6 8V4m6 13v-6"/>',orders:'<rect x="4" y="5" width="16" height="16" rx="3"/><path d="M8 5V3h8v2M8 11h8m-8 5h6"/>',stores:'<path d="M3 9h18l-2-5H5L3 9Zm1 0v11h16V9M9 20v-6h6v6"/>',products:'<path d="m3 7 9-4 9 4v10l-9 4-9-4V7Zm0 0 9 4 9-4m-9 4v10"/>',drive:'<path d="M6 17a4 4 0 0 1-.2-8 6.3 6.3 0 0 1 12 1 3.5 3.5 0 0 1 .2 7H6Z"/><path d="M12 10v7m-3-3 3 3 3-3"/>',audience:'<circle cx="9" cy="8" r="3"/><path d="M2 20v-2a7 7 0 0 1 14 0v2M17 5a3 3 0 0 1 0 6m5 9v-2a5 5 0 0 0-3-5"/>'};
function uiIcon(k){const n=document.createElementNS('http://www.w3.org/2000/svg','svg');n.setAttribute('viewBox','0 0 24 24');n.setAttribute('fill','none');n.setAttribute('stroke-width','1.65');n.setAttribute('stroke-linecap','round');n.setAttribute('stroke-linejoin','round');n.setAttribute('class','ui-icon');n.setAttribute('aria-hidden','true');n.innerHTML=iconPaths[k]||iconPaths.catalog;return n}
document.querySelectorAll('nav button').forEach(b=>{const old=b.querySelector('span');if(old)old.replaceWith(uiIcon(b.dataset.page))});
$('#admin').prepend(uiIcon('catalog'));
const designDefaults={theme:'light',opacity:72,radius:20,blur:22,density:'comfortable',accent:'blue',banner_enabled:false,banner_title:'',banner_text:'',banner_motion:true};
let design={...designDefaults}, adminCache=null, adminCacheTime=0, adminEpoch=0, productIndex=[];
const mediaTheme=window.matchMedia?.('(prefers-color-scheme: dark)');
function applyDesign(d=design){
 const r=document.documentElement, dark=d.theme==='dark'||(d.theme==='auto'&&mediaTheme?.matches);
 r.dataset.theme=dark?'dark':'light';r.dataset.density=d.density;r.dataset.accent=d.accent;
 r.style.setProperty('--glass-opacity',String(d.opacity/100));r.style.setProperty('--design-radius',d.radius+'px');r.style.setProperty('--design-blur',d.blur+'px');
 const m=document.querySelector('meta[name=theme-color]');if(m)m.content=dark?'#171a20':'#f7f8fa';
}
let previewDesign=null;
mediaTheme?.addEventListener?.('change',()=>applyDesign(previewDesign||design));
function resetPreview(){previewDesign=null;applyDesign()}
function setCatalog(fresh){data=fresh;compareSet=new Set([...compareSet].filter(sku=>fresh.products.some(p=>p.sku===sku)));design={...designDefaults,...fresh.design};resetPreview();productIndex=fresh.products.map(p=>({p,key:(p.name+' '+p.sku+' '+(p.brand||'')).toLocaleLowerCase('ru').replaceAll('ё','е')}))}
function invalidateAdmin(){adminCache=null;adminCacheTime=0;adminEpoch++}
async function getAdminData(){
 if(adminCache&&Date.now()-adminCacheTime<15000)return adminCache;
 const epoch=adminEpoch, fresh=await api('admin/data');
 if(epoch===adminEpoch){adminCache=fresh;adminCacheTime=Date.now()}
 return fresh
}
function showBanner(){
 if(page!=='catalog')return;
 const hero=(title,body,p,end,motion)=>{
  const box=el('section','promo-banner business-banner'+(motion?' motion':'')),copy=el('div','banner-copy');
  copy.append(el('h2','',title));if(body)copy.append(el('p','',body));
  if(end){const clock=el('span','promo-clock');copy.append(clock);
   const tick=()=>{const t=Math.max(0,end-Math.floor(Date.now()/1000));clock.textContent=t?Math.floor(t/86400)+' д '+String(Math.floor(t%86400/3600)).padStart(2,'0')+':'+String(Math.floor(t%3600/60)).padStart(2,'0')+':'+String(t%60).padStart(2,'0'):'Акция завершена';return t};
   if(tick()){const timer=setInterval(()=>{if(!box.isConnected||!tick())clearInterval(timer)},1000)}
  }
  if(p){copy.append(button('Подробнее',()=>details(p),'banner-action'));if(p.photos?.length)box.append(image(p))}
  box.prepend(copy);A.append(box)
 };
 if(design.banner_enabled&&design.banner_title)hero(design.banner_title,design.banner_text,data.products.find(p=>p.sku===data.banner_sku),0,design.banner_motion);
 const promos=(data.promotions||[]).filter(p=>p.end>Date.now()/1000&&(!p.sku||data.products.some(x=>x.sku===p.sku&&x.stock>0&&Object.values(x.prices).some(Boolean)))).sort((a,b)=>b.percent-a.percent);
 if(promos.length){const p=promos[0];hero(p.title,'Скидка '+p.percent+'%'+(p.sku?' на выбранную модель':''),data.products.find(x=>x.sku===p.sku),p.end,false)}
}
function studio(){
 const draft={...design}, form=el('section','panel design-studio'), sample=el('div','studio-sample');
 const caption=el('p','muted','Оформление применяется к предварительному просмотру. Сохранение обновляет дизайн для всех покупателей.');
 form.append(el('h2','','Дизайн приложения'),caption);
 const controls=[];
 function update(){previewDesign={...draft};applyDesign(previewDesign);sample.replaceChildren(el('strong','','TECH AVENUE'),el('div','sample-title',draft.banner_enabled?draft.banner_title||'Заголовок баннера':'Предпросмотр'));if(draft.banner_enabled&&draft.banner_text)sample.append(el('p','',draft.banner_text));const g=el('div','admin-tabs');for(const [k,t] of [['catalog','Каталог'],['stores','Магазины'],['drive','Фото'],['profile','Профиль']]){const n=el('div','sample-tile');n.append(uiIcon(k),el('span','',t));g.append(n)}sample.append(g)}
 function choice(key,label,opts){const wrap=el('label','',label),n=selection(opts,draft[key]);n.onchange=()=>{draft[key]=n.value;update()};wrap.append(n);form.append(wrap);controls.push(()=>n.value=draft[key])}
 function range(key,label,min,max,unit){const l=el('label','range-label'),heading=el('div','row between'),out=el('b','',draft[key]+unit),n=el('input');n.type='range';n.min=min;n.max=max;n.step=1;n.value=draft[key];heading.append(el('span','',label),out);l.append(heading,n);n.oninput=()=>{draft[key]=Number(n.value);out.textContent=draft[key]+unit;update()};form.append(l);controls.push(()=>{n.value=draft[key];out.textContent=draft[key]+unit})}
 function check(key,label){const l=el('label','switch-row'),n=el('input');n.type='checkbox';n.checked=draft[key];n.onchange=()=>{draft[key]=n.checked;update()};l.append(el('span','',label),n);form.append(l);controls.push(()=>n.checked=draft[key])}
 function textfield(key,label,max){const [l,n]=input(label,draft[key]);n.maxLength=max;n.oninput=()=>{draft[key]=n.value;update()};form.append(l);controls.push(()=>n.value=draft[key])}
 choice('theme','Цветовая тема',{light:'Светлая',dark:'Тёмная',auto:'Как на устройстве'});choice('accent','Акцент',{blue:'Синий',graphite:'Графит',orange:'Оранжевый'});
 range('opacity','Непрозрачность стекла',35,95,'%');range('radius','Скругление',12,32,' px');range('blur','Размытие фона',0,32,' px');
 choice('density','Сетка каталога',{comfortable:'Стандартная',compact:'Компактная'});
 check('banner_enabled','Показывать баннер');textfield('banner_title','Заголовок баннера',70);textfield('banner_text','Текст баннера',160);check('banner_motion','Анимация баннера');
 const actions=el('div','studio-actions'),feedback=el('p','muted');feedback.setAttribute('role','status');
 actions.append(button('Сохранить дизайн',async()=>{const saved=await api('admin/design',draft);design={...designDefaults,...saved};previewDesign=null;applyDesign();data.design=design;feedback.textContent='Дизайн сохранён для всех покупателей';msg(feedback.textContent)},'primary'),button('По умолчанию',()=>{Object.assign(draft,designDefaults);controls.forEach(fn=>fn());update()}),button('Отменить правки',()=>{Object.assign(draft,design);controls.forEach(fn=>fn());update()}));
 form.append(sample,actions,feedback);A.append(form);update()
}
// Smart Catalog: numeric values only from explicit product specifications.
const filterDefaults={minPrice:'',maxPrice:'',minPower:'',maxPower:'',minBattery:'',maxBattery:'',brand:'',available:false,shop:''};
let smartFilters={...filterDefaults},sortMode='name',compareSet=new Set();
const num=x=>Number(String(x).replace(',','.'));
function specNumber(p,key){
 const raw=String(p.specs?.[key]||'').trim().toLowerCase().replace(/\s/g,'').replaceAll('ё','е');
 if(!raw)return null;
 const n='([0-9]+(?:[.,][0-9]+)?)';
 if(key==='Мощность'){
  const multi=raw.match(new RegExp('^([2-8])[xх×*]'+n+'(вт|w|квт|kw)?$'));
  if(multi)return Number(multi[1])*num(multi[2])*(/^(квт|kw)$/.test(multi[3]||'')?1000:1);
  const simple=raw.match(new RegExp('^'+n+'(вт|w|квт|kw)?$'));
  return simple?num(simple[1])*(/^(квт|kw)$/.test(simple[2]||'')?1000:1):null;
 }
 if(key==='Ёмкость аккумулятора'){
  const m=raw.match(new RegExp('^'+n+'(?:а[·⋅*.-]?ч|ah|ач)?$'));
  return m?num(m[1]):null;
 }
 return null
}
function catalogFacts(p){return {price:Number(p.prices?.cash)>0?Number(p.prices.cash):null,power:specNumber(p,'Мощность'),battery:specNumber(p,'Ёмкость аккумулятора')}}
function within(v,min,max){return (!min&&!max)||(v!==null&&(!min||v>=num(min))&&(!max||v<=num(max)))}
function filterItem(p,f,facts=catalogFacts(p)){return within(facts.price,f.minPrice,f.maxPrice)&&within(facts.power,f.minPower,f.maxPower)&&within(facts.battery,f.minBattery,f.maxBattery)&&(!f.brand||p.brand===f.brand)&&(!f.available||p.stock>0)&&(!f.shop||p.availability?.[f.shop]?.status==='available')}
function sortProducts(items,mode){
 const name=(a,b)=>a.name.localeCompare(b.name,'ru',{numeric:true});
 const facts=new Map(items.map(p=>[p.sku,catalogFacts(p)]));
 const cmp=(a,b,key,desc=false)=>{const x=facts.get(a.sku)[key],y=facts.get(b.sku)[key];return x===null?(y===null?name(a,b):1):y===null?-1:(desc?y-x:x-y)||name(a,b)};
 return items.sort((a,b)=>mode==='priceUp'?cmp(a,b,'price'):mode==='priceDown'?cmp(a,b,'price',true):mode==='power'?cmp(a,b,'power',true):mode==='battery'?cmp(a,b,'battery',true):mode==='stock'?(Number(b.stock>0)-Number(a.stock>0)||name(a,b)):name(a,b))
}
function selectedProducts(){return data.products.filter(p=>compareSet.has(p.sku))}
function syncCompare(){
 const selected=selectedProducts(),count=selected.length;
 document.querySelectorAll('[data-compare-sku]').forEach(n=>{const on=compareSet.has(n.dataset.compareSku);n.textContent=on?'✓ В сравнении':'Сравнить';n.setAttribute('aria-pressed',String(on))});
 const bar=document.querySelector('.compare-bar');if(bar){bar.hidden=!count;bar.querySelector('.compare-count').textContent='Выбрано '+count+' из 3';bar.querySelector('.compare-open').disabled=count<2}
}
function toggleCompare(p){if(compareSet.has(p.sku))compareSet.delete(p.sku);else{if(compareSet.size>=3)throw Error('Можно сравнить не более трёх моделей');compareSet.add(p.sku)}syncCompare()}
function compareButton(p){const b=button(compareSet.has(p.sku)?'✓ В сравнении':'Сравнить',()=>toggleCompare(p),'compare-toggle');b.dataset.compareSku=p.sku;b.setAttribute('aria-pressed',String(compareSet.has(p.sku)));return b}
function comparison(){
 const products=selectedProducts();if(products.length<2)throw Error('Выберите минимум две модели');
 const d=modal('Сравнение моделей'),wrap=el('div','compare-scroll'),table=el('table','compare-table'),head=el('tr');head.append(el('th','','Характеристика'));
 for(const p of products){const th=el('th');th.append(image(p),el('b','',p.name),button('Убрать',()=>{compareSet.delete(p.sku);syncCompare();if(compareSet.size<2)D.close();else comparison()}));head.append(th)}
 const h=el('thead');h.append(head);table.append(h);const body=el('tbody');
 for(const [label,fn] of [['Цена за наличные',p=>rub(p.prices?.cash)],['Авито Доставка',p=>rub(p.prices?.avito)],['Полная защита',p=>rub(p.prices?.safe)],['Наличие',p=>p.stock>0?'В наличии':'Нет в наличии'],['Бренд',p=>p.brand||'—'],['Категория',p=>p.category||'—'],...specs.map(k=>[k,p=>p.specs?.[k]||'—'])]){const tr=el('tr');tr.append(el('th','',label));for(const p of products)tr.append(el('td','',fn(p)));body.append(tr)}
 table.append(body);wrap.append(table);d.append(wrap)
}
function filtersDialog(onApply){
 const d=modal('Фильтры каталога'),f=el('div','form smart-filter-form'),draft={...smartFilters};
 const ranges=[['Цена, ₽','minPrice','maxPrice'],['Мощность, Вт','minPower','maxPower'],['Аккумулятор, А·ч','minBattery','maxBattery']];
 for(const [label,lo,hi] of ranges){const box=el('div','range-pair');box.append(el('h3','',label));const row=el('div','filter-pair');for(const [k,t] of [[lo,'От'],[hi,'До']]){const [l,n]=input(t,draft[k],'number');n.min=0;n.step='any';n.oninput=()=>draft[k]=n.value;row.append(l)}box.append(row);f.append(box)}
 const brandLabel=el('label','','Бренд'),brands=selection({'':'Все бренды',...Object.fromEntries([...new Set(data.products.map(p=>p.brand).filter(Boolean))].sort().map(b=>[b,b]))},draft.brand);brands.onchange=()=>draft.brand=brands.value;brandLabel.append(brands);f.append(brandLabel);
 const shopLabel=el('label','','Наличие в конкретном магазине'),shops=selection({'':'Все магазины',...Object.fromEntries((data.shops||[]).map(x=>[x.code,x.name]))},draft.shop);shops.onchange=()=>draft.shop=shops.value;shopLabel.append(shops);f.append(shopLabel);
 const l=el('label','switch-row'),check=el('input');check.type='checkbox';check.checked=draft.available;check.onchange=()=>draft.available=check.checked;l.append(el('span','','Только с общим наличием'),check);f.append(l);
 f.append(el('p','muted','Неизвестные значения исключаются только при включённом фильтре. Наличие магазина указывается отдельно.'));
 f.append(button('Применить',()=>{for(const [,lo,hi] of ranges){for(const k of [lo,hi])if(draft[k]!==''&&(!Number.isFinite(num(draft[k]))||num(draft[k])<0))throw Error('Введите неотрицательные значения');if(draft[lo]!==''&&draft[hi]!==''&&num(draft[lo])>num(draft[hi]))throw Error('Минимум должен быть не больше максимума')}smartFilters=draft;D.close();onApply()},'primary'),button('Сбросить',()=>{smartFilters={...filterDefaults};D.close();onApply()}));d.append(f)
}
const shopStatus={available:'В наличии',unavailable:'Нет в наличии',unknown:'Уточнить'};
function shopAvailability(p){const section=el('section','panel shop-availability');section.append(el('h3','','Наличие по магазинам'));for(const s of data.shops||[]){const info=p.availability?.[s.code],row=el('div','shop-status');row.append(el('span','',s.name),el('b',info?.status==='available'?'stock':'muted',shopStatus[info?.status||'unknown']));if(info?.updated)row.append(el('small','muted',new Date(info.updated*1000).toLocaleString('ru-RU')));section.append(row)}section.append(el('p','muted','Информация магазина справочная. Общий остаток и подтверждение заказа действуют отдельно.'));return section}
async function editAvailability(p){
 const d=modal('Наличие · '+p.name),f=el('div','form');d.append(f);
 const result=await api('admin/availability?sku='+encodeURIComponent(p.sku));if(!D.open||!f.isConnected)return;
 f.append(el('p','muted','Укажите фактическое наличие отдельно для каждого магазина. Общий остаток, цены и заказы не меняются.'));
 const fields={},existing=Object.fromEntries(result.items.map(x=>[x.store,x.status]));
 for(const s of result.shops){const l=el('label','',s.name),n=selection(shopStatus,existing[s.code]||'unknown');fields[s.code]=n;l.append(n);f.append(l)}
 f.append(button('Сохранить наличие',async()=>{await api('admin/availability',{sku:p.sku,statuses:Object.fromEntries(Object.entries(fields).map(([k,n])=>[k,n.value]))});setCatalog(await api('catalog'));await closeRefresh('products');msg('Наличие по магазинам сохранено')},'primary'))
}
function fullGallery(p,initial=0){
 const photos=p.photos?.length?p.photos:['/placeholder.webp'],v=el('dialog','full-gallery');v.setAttribute('aria-label','Фотографии '+p.name);let ix=initial;
 const header=el('div','gallery-head'),title=el('strong','',p.name),close=button('×',()=>v.close());close.setAttribute('aria-label','Закрыть фото');header.append(title,close);
 const img=el('img');img.alt=p.name;img.decoding='async';const controls=el('div','gallery-controls'),count=el('span'),prev=button('‹',()=>go(-1)),next=button('›',()=>go(1));prev.setAttribute('aria-label','Предыдущее фото');next.setAttribute('aria-label','Следующее фото');controls.append(prev,count,next);
 function draw(){img.onerror=()=>{img.onerror=null;img.src='/placeholder.webp'};img.src=photos[ix];count.textContent=(ix+1)+' / '+photos.length}
 function go(delta){ix=(ix+delta+photos.length)%photos.length;draw()}prev.disabled=next.disabled=photos.length<2;
 let x=0,y=0;img.ontouchstart=e=>{x=e.touches[0].clientX;y=e.touches[0].clientY};img.ontouchend=e=>{const dx=e.changedTouches[0].clientX-x,dy=e.changedTouches[0].clientY-y;if(Math.abs(dx)>45&&Math.abs(dx)>Math.abs(dy)*1.5)go(dx<0?1:-1)};
 v.onkeydown=e=>{if(e.key==='ArrowRight')go(1);if(e.key==='ArrowLeft')go(-1)};v.addEventListener('close',()=>v.remove(),{once:true});v.append(header,img,controls);document.body.append(v);draw();v.showModal()
}
function msg(v=''){$('#notice').textContent=v}
async function api(path,body){if(body!==undefined)invalidateAdmin();const u='/api/'+path+(path.includes('?')?'&':'?')+'store='+encodeURIComponent(store);const r=await fetch(u,{method:body===undefined?'GET':'POST',headers:{'Content-Type':'application/json','X-Telegram-Init-Data':T?.initData||'',...(demoAdmin?{'X-Demo-Admin':'1'}:{})},...(body===undefined?{}:{body:JSON.stringify(body)})});const j=await r.json();if(!r.ok)throw Error(j.error||'Ошибка сервера');return j}
function button(t,fn,cls=''){const b=el('button',cls,t);b.type='button';b.onclick=async()=>{if(b.disabled)return;b.disabled=true;msg();try{await fn()}catch(e){msg(e.message);if(D.open){let n=D.querySelector('.error');if(!n){n=el('p','error danger');D.append(n)}n.textContent=e.message}}finally{b.disabled=false}};return b}
function input(label,value='',type='text'){const l=el('label','',label),i=el('input');i.type=type;i.value=value??'';l.append(i);return [l,i]}
function selection(values,value){const s=el('select');for(const [v,t] of Object.entries(values)){const o=el('option','',t);o.value=v;s.append(o)}s.value=value;return s}
function image(p){const im=el('img');im.alt=p.name;im.loading='lazy';im.decoding='async';im.src=p.photos?.[0]||'/placeholder.webp';im.onerror=()=>{im.onerror=null;im.src='/placeholder.webp'};return im}
let cartQueue=Promise.resolve();
function syncReminderCart(){
 if(!data?.reminders?.feature||!data.reminders.enabled)return;
 const items=Object.entries(cart).map(([sku,x])=>({sku,qty:x.qty,mode:x.mode}));
 cartQueue=cartQueue.catch(()=>{}).then(()=>api('cart/save',{items})).catch(()=>{});
}
function save(sync=true){localStorage.setItem('ta_cart_'+store,JSON.stringify(cart));$('#count').textContent=Object.values(cart).reduce((a,b)=>a+b.qty,0)||'';if(sync)syncReminderCart()}
function modal(title){D.replaceChildren();let top=el('div','row between');top.append(el('h2','',title),button('×',()=>D.close()));D.append(top);if(!D.open)D.showModal();return D}
function specRows(p){const b=el('div');for(const k of specs){const r=el('div','spec');r.append(el('span','muted',k),el('b','',p.specs[k]||'—'));b.append(r)}return b}
function contactButtons(p){const b=el('div','contacts');for(const [ch,name] of [['max','MAX'],['whatsapp','WhatsApp'],['telegram','Telegram']]){const v=data.contacts[ch];if(!v)continue;const a=el('a','',name);a.href=v;a.target='_blank';a.rel='noopener noreferrer';a.onclick=()=>{api('contact',{channel:ch,sku:p?.sku||''}).catch(()=>{})};b.append(a)}if(data.contacts.phone){const a=el('a','tel',data.contacts.phone);a.href='tel:'+data.contacts.phone.replace(/[^+\d]/g,'');a.onclick=()=>api('contact',{channel:'phone',sku:p?.sku||''}).catch(()=>{});b.append(a)}return b}
function details(p){const d=modal(p.name), photo=el('div','photo'),im=image(p);photo.append(im);const images=p.photos||[];let ix=0;if(images.length>1){const ct=el('span','counter','1 / '+images.length),mv=(n)=>{ix=(ix+n+images.length)%images.length;im.src=images[ix];ct.textContent=(ix+1)+' / '+images.length};const prev=button('‹',()=>mv(-1),'prev'),next=button('›',()=>mv(1),'next');prev.setAttribute('aria-label','Предыдущее фото');next.setAttribute('aria-label','Следующее фото');photo.append(prev,next,ct);let x,y;im.ontouchstart=e=>{x=e.touches[0].clientX;y=e.touches[0].clientY};im.ontouchend=e=>{let dx=e.changedTouches[0].clientX-x,dy=e.changedTouches[0].clientY-y;if(Math.abs(dx)>45&&Math.abs(dx)>Math.abs(dy)*1.5)mv(dx<0?1:-1)}}im.onclick=()=>fullGallery(p,ix);d.append(photo,button('На весь экран',()=>fullGallery(p,ix),'wide'),compareButton(p));if(p.brand)d.append(el('p','muted',p.brand));if(p.description)d.append(el('p','description',p.description));d.append(specRows(p));if(data.shops?.length)d.append(shopAvailability(p));const pr=el('div','prices');let m='cash';for(const [k,t] of Object.entries(modes)){const l=el('label'),i=el('input');i.type='radio';i.name='price';i.value=k;i.checked=k===m;l.append(i,el('span','',t),el('b','',rub(p.prices[k])));i.onchange=()=>{m=k;update()};pr.append(l)}d.append(pr);const [l,q]=input('Количество',1,'number');q.min=1;q.max=1000;d.append(l);const protection=el('p','muted',data.contacts.protection||'Условия полной защиты уточняются у магазина.');const action=button('В корзину',()=>{let qty=Number(q.value);if(!Number.isInteger(qty)||qty<1||qty>1000)throw Error('Проверьте количество');if(!p.prices[m]||p.stock<qty){checkout([{sku:p.sku,name:p.name,qty,unit:null}],m,'quote');return}if(Object.values(cart).some(x=>x.mode!==m))throw Error('Выберите один способ покупки для корзины');const total=(cart[p.sku]?.qty||0)+qty;if(total>p.stock)throw Error('Недостаточно остатка');cart[p.sku]={qty:total,mode:m};save();d.close();msg('Добавлено в корзину')},'primary wide');function update(){action.textContent=p.prices[m]&&p.stock>=Number(q.value)?'В корзину · '+rub(p.prices[m]*Number(q.value)):'Запросить цену / наличие';protection.hidden=m!=='safe'}q.oninput=update;update();d.append(protection,action,contactButtons(p));if(p.avito_url){const a=el('a','avito-external','Объявление на Авито');a.href=p.avito_url;a.target='_blank';a.rel='noopener noreferrer';d.append(a)}const near=similar(p);if(near.length){d.append(el('h3','','Похожие товары'));const g=el('div','grid');for(const x of near){const b=button('',()=>details(x),'open');b.append(image(x),el('b','',x.name),el('span','',rub(x.prices.cash)));g.append(b)}d.append(g)}}
function similar(p){
 const base=catalogFacts(p), candidates=data.products.filter(x=>x.sku!==p.sku&&x.category===p.category&&(!p.type||!x.type||x.type===p.type));
 function score(x){const v=catalogFacts(x);let n=0;if(p.type&&x.type===p.type)n+=3;if(p.brand&&x.brand===p.brand)n+=2;for(const k of ['power','battery','price'])if(base[k]>0&&v[k]>0)n+=Math.max(0,2-2*Math.abs(v[k]/base[k]-1));if(x.stock>0)n+=.25;return n}
 return candidates.sort((a,b)=>score(b)-score(a)||a.name.localeCompare(b.name,'ru')).slice(0,4)
}
function card(p){const n=el('article','card'),o=button('',()=>details(p),'open');o.append(image(p),el('div','title',p.name),el('span','stock'+(p.stock?'':' no'),p.stock?'В наличии':'Нет в наличии'));n.append(o);const r=el('div','row between');r.append(el('div','cost',rub(p.prices.cash)),(()=>{const fav=button(favorites.has(p.sku)?'♥':'♡',()=>{favorites.has(p.sku)?favorites.delete(p.sku):favorites.add(p.sku);localStorage.setItem('ta_fav',JSON.stringify([...favorites]));fav.textContent=favorites.has(p.sku)?'♥':'♡';fav.setAttribute('aria-pressed',String(favorites.has(p.sku)));if(page==='favorite')catalog()},'fav');fav.setAttribute('aria-label','Избранное: '+p.name);fav.setAttribute('aria-pressed',String(favorites.has(p.sku)));return fav})());if(p.discount_percent&&p.base_prices?.cash&&p.prices.cash<p.base_prices.cash)n.append(el('div','sale-line','−'+p.discount_percent+'% · Было '+rub(p.base_prices.cash)));n.append(r,compareButton(p));return n}
function catalog(){
 A.replaceChildren();showBanner();if(page==='catalog')A.append(button('Подобрать технику',assistantDialog,'assistant-launch wide'));
 const i=el('input','search');i.placeholder='Поиск товаров';i.value=search;i.setAttribute('aria-label','Поиск товаров');
 const f=el('div','filters'),g=el('div','grid'),foot=el('div','catalog-footer'),tools=el('div','smart-tools');
 const sort=selection({name:'По названию',priceUp:'Сначала дешевле',priceDown:'Сначала дороже',power:'По мощности',battery:'По аккумулятору',stock:'Сначала в наличии'},sortMode);sort.setAttribute('aria-label','Сортировка');
 const filterButton=button('Фильтры',()=>filtersDialog(draw));
 const bar=el('div','compare-bar'),compareCount=el('span','compare-count'),compareOpen=button('Сравнить',comparison,'primary compare-open');
 bar.append(compareCount,compareOpen,button('Очистить',()=>{compareSet.clear();syncCompare()}));tools.append(filterButton,sort);A.append(i,f,tools,bar,g,foot);
 const cats=['',...new Set(data.products.map(p=>p.category))];const filterButtons=[];
 for(const k of cats){const b=button(k||'Все товары',()=>{cat=k;filterButtons.forEach(([v,n])=>{n.classList.toggle('selected',v===cat);n.setAttribute('aria-pressed',String(v===cat))});draw()},cat===k?'selected':'');b.setAttribute('aria-pressed',String(cat===k));filterButtons.push([k,b]);f.append(b)}
 let items=[],shown=0,timer;
 function appendPage(){const frag=document.createDocumentFragment(),end=Math.min(shown+24,items.length);for(;shown<end;shown++)frag.append(card(items[shown]));g.append(frag);foot.replaceChildren(el('p','muted','Показано '+shown+' из '+items.length));if(shown<items.length)foot.append(button('Показать ещё',appendPage,'wide'));syncCompare()}
 function draw(){if(!g.isConnected)return;g.replaceChildren();foot.replaceChildren();shown=0;const q=search.toLocaleLowerCase('ru').replaceAll('ё','е').trim();const active=Object.values(smartFilters).filter(Boolean).length;filterButton.textContent=active?'Фильтры · '+active:'Фильтры';items=sortProducts(productIndex.filter(({p,key})=>(page!=='favorite'||favorites.has(p.sku))&&(!cat||p.category===cat)&&q.split(/\s+/).every(t=>key.includes(t))&&filterItem(p,smartFilters)).map(x=>x.p),sortMode);if(!items.length){g.append(el('p','empty','Нет товаров по выбранным условиям'));syncCompare();return}appendPage()}
 sort.onchange=()=>{sortMode=sort.value;draw()};i.oninput=()=>{search=i.value;clearTimeout(timer);timer=setTimeout(draw,90)};draw()
}
function checkout(items,m,kind='order'){
 const d=modal(kind==='quote'?'Запрос цены / наличия':'Оформление заявки'), form=el('div','form'), lines=el('div'), notice=el('p','muted');
 const [nl,n]=input('Имя',T?.initDataUnsafe?.user?.first_name||''),[cl,c]=input('Телефон или Telegram',T?.initDataUnsafe?.user?.username?'@'+T.initDataUnsafe.user.username:''),[ml,cm]=input('Комментарий');
 const nonce=crypto.randomUUID().replaceAll('-','');let preview=null,code='';
 function draw(list){lines.replaceChildren();for(const x of list)lines.append(el('p','',x.name+' × '+x.qty+(x.unit?' · '+rub(x.unit*x.qty):'')))}
 draw(items);form.append(lines,el('p','muted',modes[m]+' · Без онлайн-оплаты. Менеджер подтвердит условия.'));
 const submit=button('Отправить заявку',async()=>{
  if(kind==='order'&&!preview)throw Error('Сначала подтвердите стоимость');
  const r=await api('order',{items:preview?.items||items,mode:m,kind,name:n.value,contact:c.value,comment:cm.value,nonce,promo:code,...(preview?{expected_total:preview.total}:{})});
  if(kind==='order'){cart={};save()}d.close();msg('Заявка '+r.id+' сохранена.');if(page==='basket')basket()
 },'primary');
 if(kind==='order'){
  const [l,promo]=input('Промокод (если есть)');promo.maxLength=32;submit.disabled=true;
  const calc=button('Рассчитать и подтвердить стоимость',async()=>{
   preview=null;submit.disabled=true;const wanted=promo.value.trim();notice.textContent='Расчёт…';
   const r=await api('checkout/preview',{items,mode:m,kind,promo:wanted});
   if(promo.value.trim()!==wanted||!form.isConnected)return;
   preview=r;code=wanted;draw(r.items);notice.textContent='Итого: '+rub(r.total)+(r.discount?' · Экономия '+rub(r.discount):'');submit.disabled=false
  });
  promo.oninput=()=>{preview=null;submit.disabled=true;notice.textContent='Нажмите «Рассчитать»'};
  form.append(l,calc,notice);
 }
 form.append(nl,cl,ml,submit);d.append(form)
}
function basket(){A.replaceChildren(el('h1','','Корзина'));let items=[],total=0,bad=false;for(const [sku,x] of Object.entries(cart)){const p=data.products.find(x=>x.sku===sku);const n=el('div','panel');if(!p){n.append(el('p','','Товар удалён'));bad=true}else{const unit=p.prices[x.mode];n.append(el('h3','',p.name),el('p','',modes[x.mode]+' · '+rub(unit)));const [l,q]=input('Количество',x.qty,'number');q.min=1;q.max=Math.max(1,p.stock);q.onchange=()=>{x.qty=Math.max(1,Math.min(p.stock,Math.floor(+q.value)||1));save();basket()};n.append(l);if(!unit||x.qty>p.stock)bad=true;items.push({sku,name:p.name,qty:x.qty,unit});total+=(unit||0)*x.qty}n.append(button('Удалить',()=>{delete cart[sku];save();basket()}));A.append(n)}if(!Object.keys(cart).length){A.append(el('p','empty','Корзина пока пуста'));return}A.append(el('h2','','Итого '+rub(total)));const b=button('Оформить заявку',()=>checkout(items,Object.values(cart)[0].mode),'primary wide');b.disabled=bad||!items.length;A.append(b);if(bad)A.append(el('p','danger','Проверьте остатки и цены.'))}
async function profile(){A.replaceChildren(el('h1','','Профиль'),el('h2','','Мои заказы'));const rev=revision, orders=await api('orders');if(rev!==revision)return;for(const o of orders){const n=el('section','panel');n.append(el('h3','','№ '+o.id),el('p','',states[o.status]||o.status),el('p','muted',modes[o.mode]+' · '+rub(o.total)));for(const i of JSON.parse(o.items))n.append(el('p','',i.name+' × '+i.qty));if(o.carrier||o.tracking)n.append(el('p','',o.carrier+' · '+o.tracking));if(o.track_url){const a=el('a','','Отследить отправление');a.href=o.track_url;a.target='_blank';a.rel='noopener noreferrer';n.append(a)}A.append(n)}if(!orders.length)A.append(el('p','empty','Заказов пока нет'));A.append(contactButtons());await loyaltyPanel(rev);if(rev!==revision)return;if(data.demo)A.append(button(demoAdmin?'Выйти из демо админки':'Демо: открыть админку',async()=>{demoAdmin=!demoAdmin;await boot();if(demoAdmin)admin()}))}
function renderPage(next){resetPreview();if(page==='admin')invalidateAdmin();page=next;revision++;document.querySelectorAll('nav button').forEach(b=>{const active=b.dataset.page===page;b.classList.toggle('active',active);if(active)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')});if(page==='basket')basket();else if(page==='profile')profile().catch(e=>msg(e.message));else catalog()}
async function boot(){invalidateAdmin();setCatalog(await api('catalog'));$('#shop').replaceChildren(el('span','',data.shop));if(data.demo){$('#shop').append(el('span','demo','Демонстрационные данные'));if(!demoAdmin)$('#shop').append(button('Демо админка',async()=>{demoAdmin=true;await boot();await admin()}))}$('#admin').hidden=data.role==='buyer';save(false);renderPage('catalog')}
$('#home').onclick=()=>renderPage('catalog');$('#admin').onclick=()=>admin().catch(e=>msg(e.message));document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>{cat='';search='';renderPage(b.dataset.page)});
function formField(f,label,v='',type='text'){const [l,i]=input(label,v,type);f.append(l);return i}
function area(f,label,v=''){const l=el('label','',label),i=el('textarea');i.value=v;l.append(i);f.append(l);return i}
function closeRefresh(tab){D.close();return admin(tab)}
async function admin(tab='report'){
 resetPreview();page='admin';document.querySelectorAll('nav button').forEach(b=>{b.classList.remove('active');b.removeAttribute('aria-current')});const rev=++revision;A.replaceChildren(el('h1','','Управление'),el('p','muted','Загрузка…'));
 const x=await getAdminData();if(rev!==revision)return;adminData=x;
 A.replaceChildren(el('h1','','Управление'));const tabs=el('div','admin-tabs');
 for(const [k,v] of Object.entries(x.role==='owner'?{report:'Отчёты',orders:'Заявки и заказы',stores:'Магазины',products:'Каталог и цены',drive:'Google Drive',audience:'Аудитория',design:'Дизайн',business:'Business Studio',enterprise:'Retail Enterprise',avito:'Авито API'}:{report:'Отчёты',orders:'Заявки и заказы'})){const pending=k==='orders'?x.orders.filter(o=>o.status==='new').length:0;const t=button(v+(pending?' · '+pending:''),()=>admin(k),tab===k?'primary':'');t.prepend(uiIcon(k));t.setAttribute('aria-pressed',String(tab===k));tabs.append(t)}
 A.append(tabs);
 if(tab==='enterprise'&&x.role==='owner'){await enterpriseStudio(x,rev)}else if(tab==='avito'&&x.role==='owner'){await avitoStudio(x,rev)}else if(tab==='business'&&x.role==='owner'){await businessStudio(x,rev)}else if(tab==='design'&&x.role==='owner'){const saved=await api('admin/design');if(rev!==revision)return;design={...designDefaults,...saved};data.design=design;resetPreview();studio()}else if(tab==='drive'){
  A.append(el('h2','','Общие фотографии'),el('p','muted','Одна папка с Мироптомом. Только чтение, до 3 фото каждой точно совпавшей модели. Розничные цены и остатки не меняются.'));
  const panel=el('section','panel'),details=el('div'),refresh=button('Обновить статус',()=>load()),start=button('Синхронизировать фото',async()=>{await api('admin/drive/sync',{});await load()},'primary');
  panel.append(details,start,refresh);A.append(panel);let timer;
  async function load(){clearTimeout(timer);const d=await api('admin/drive/status');if(rev!==revision)return;details.replaceChildren();const state={idle:'Не запускалась',queued:'В очереди',running:'Синхронизация',done:'Готово',error:'Ошибка'}[d.state]||d.state;
   details.append(el('h3','',state),el('p','muted','Подключение: '+(d.configured?'настроено':'не настроено')+' · Автообновление: '+(d.automatic?'каждый час при работающем сервере':'выключено')),el('p','','Фото в базе ссылок: '+d.photos));
   if(d.finished)details.append(el('p','muted','Последнее завершение: '+new Date(d.finished*1000).toLocaleString('ru-RU')));
   if(d.report.error)details.append(el('p','danger',d.report.error));
   if(d.report.matched!==undefined){details.append(el('p','','Найдено моделей: '+d.report.matched+' из '+d.report.products+' · Фото: '+d.report.photos),el('p','muted','Без совпадений: '+d.report.unmatched));for(const m of d.report.missing||[])details.append(el('p','muted',m))}
   const busy=['queued','running'].includes(d.state);start.disabled=!d.configured||busy;
   if(busy)timer=setTimeout(()=>{if(rev===revision)load().catch(e=>msg(e.message))},3500);
   else if(d.state==='done'){const fresh=await api('catalog');if(rev===revision)setCatalog(fresh)}
  }
  await load();
 }else if(tab==='audience'){
  const a=await api('admin/audience');if(rev!==revision)return;A.append(el('h2','','Пользователи Telegram: '+a.total),el('p','muted',a.channel?'Проверка подписки на настроенный канал — по кнопке.':'Канал пока не настроен. Подписка неизвестна.'));const q=el('input');q.placeholder='Имя, username или ID';const filter=selection({all:'Все',yes:'Подписаны',no:'Не подписаны',unknown:'Не проверены'},'all'),summary=el('p','muted'),l=el('div');A.append(summary,q,filter,l);function draw(){summary.textContent='Из показанных: подписаны '+a.users.filter(u=>u.status==='yes').length+' · не подписаны '+a.users.filter(u=>u.status==='no').length+' · неизвестно '+a.users.filter(u=>!u.status||u.status==='unknown').length;l.replaceChildren();for(const u of a.users.filter(u=>(filter.value==='all'||(u.status||'unknown')===filter.value)&&(u.name+' '+u.username+' '+u.tid).toLowerCase().includes(q.value.toLowerCase()))){const n=el('section','panel'),status=el('p','muted','Подписка: '+({yes:'подписан',no:'не подписан',unknown:'не удалось проверить'}[u.status]||'не проверена')+(u.checked?' · '+new Date(u.checked*1000).toLocaleString('ru-RU'):''));n.append(el('h3','',u.name||u.tid),el('p','muted',(u.username?'@'+u.username+' · ':'')+u.tid),el('p','','Последний вход: '+new Date(u.last_seen*1000).toLocaleString('ru-RU')),el('p','muted',a.visits.filter(v=>v.uid==='tg:'+u.tid).map(v=>x.stores.find(s=>s.code===v.store)?.name||v.store).join(' / ')),status);if(a.channel)n.append(button('Проверить подписку',async()=>{const r=await api('admin/audience/check',{tid:u.tid});u.status=r.status;u.checked=Math.floor(Date.now()/1000);draw()}));l.append(n)}}q.oninput=filter.onchange=draw;draw();
 }else if(tab==='report'){
  const total=k=>x.report.reduce((n,r)=>n+Number(r[k]||0),0),g=el('div','metrics');
  const metrics=[['Посетители по магазинам',total('visits')],['Переходы к контактам',total('clicks')],['Заявки',total('count')],['Выручка доставленных',rub(total('revenue'))]];
  if(x.role==='owner')metrics.push(['Расчётная маржа',rub(total('profit'))]);
  A.append(el('h2','','Последние 30 дней'));for(const [k,v] of metrics){const m=el('div','metric');m.append(el('small','',k),el('b','',v));g.append(m)}A.append(g);
  for(const s of x.report){const n=el('div','panel');n.append(el('h3','',s.name),el('p','',s.visits+' посетителей · '+s.clicks+' переходов · '+s.count+' заявок'),el('b','',rub(s.revenue)),el('p','muted','MAX: '+(s.channels?.max||0)+' · WhatsApp: '+(s.channels?.whatsapp||0)+' · Telegram: '+(s.channels?.telegram||0)));if(x.role==='owner')n.append(el('p','muted','Расчётная маржа: '+rub(s.profit)));A.append(n)}
  A.append(button('Скачать отчёт CSV',()=>{const cols=['name','visits','clicks','count','revenue',...(x.role==='owner'?['profit']:[])],labels=['Магазин','Посетители','Переходы','Заявки','Выручка',...(x.role==='owner'?['Маржа']:[])];const quote=v=>'"'+String(v??'').replace(/^[=+@-]/,"'$&").replaceAll('"','""')+'"';const content='\uFEFF'+[labels,...x.report.map(s=>cols.map(k=>s[k]))].map(r=>r.map(quote).join(';')).join('\r\n');const u=URL.createObjectURL(new Blob([content],{type:'text/csv;charset=utf-8'}));const a=el('a');a.href=u;a.download='tech-avenue-report.csv';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}));
 }else if(tab==='orders'){
  const filter=selection({'all':'Все магазины',...Object.fromEntries(x.stores.map(s=>[s.code,s.name]))},'all'), status=selection({all:'Все статусы',...states},'all'), list=el('div');
  A.append(el('h2','','Заявки и заказы'),filter,status,list);function draw(){list.replaceChildren();let n=0;for(const o of x.orders){if(filter.value!=='all'&&o.store!==filter.value||status.value!=='all'&&o.status!==status.value)continue;n++;let p=el('div','panel');p.append(el('span','badge',states[o.status]),el('h3','',o.name+' · '+o.id),el('p','muted',(x.stores.find(s=>s.code===o.store)?.name||o.store)+' · '+(o.kind==='quote'?'Запрос цены':'Заказ')+' · '+new Date(o.created*1000).toLocaleString('ru-RU')),el('p','',JSON.parse(o.items).map(i=>i.name+' × '+i.qty).join(', ')),el('b','',o.kind==='quote'?'По запросу':rub(o.total)),button('Открыть',()=>editOrder(o)));list.append(p)}if(!n)list.append(el('p','empty','Нет заявок'))}filter.onchange=status.onchange=draw;draw();
 }else if(tab==='stores'){
  A.append(el('h2','','Источники продаж'));
  for(const s of x.stores){const n=el('div','panel'),c=JSON.parse(s.contacts);n.append(el('h3','',s.name),el('p','muted',s.code+' · '+[c.max&&'MAX',c.whatsapp&&'WhatsApp',c.telegram&&'Telegram'].filter(Boolean).join(' / ')));const link=location.origin+'/?store='+s.code;n.append(el('p','line',link));const r=el('div','row');r.append(button('Копировать ссылку',async()=>{await navigator.clipboard.writeText(link);msg('Ссылка скопирована')}),button('Настроить',()=>editStore(s)),button('Цены магазина',()=>editOverride(s)));n.append(r);A.append(n)}
 }else if(tab==='products'){
  A.append(el('h2','','Товары'),button('Добавить товар',()=>editProduct()),button('Синхронизировать каталог',async()=>{const r=await api('admin/sync',{});await boot();await admin('products');msg('Обновлено: '+r.count)}));
  const sync=el('div','panel');sync.append(el('h3','','Розничный прайс'),el('p','muted','Отдельный XLSX/CSV. Пустые ячейки сохраняют существующие данные.'));const file=el('input');file.type='file';file.accept='.xlsx,.csv';sync.append(file,button('Импортировать файл',async()=>{const f=file.files[0];if(!f||f.size>1400000)throw Error('Выберите XLSX/CSV до 1,4 МБ');const bytes=new Uint8Array(await f.arrayBuffer());let b='';for(let i=0;i<bytes.length;i+=8192)b+=String.fromCharCode(...bytes.slice(i,i+8192));if(!confirm('Обновить розничный каталог по артикулам?'))return;const r=await api('admin/import',{name:f.name,file:btoa(b)});await admin('products');msg('Импортировано: '+r.count)}),button('Обновить из Google Sheets',async()=>{if(!confirm('Обновить розничный каталог из отдельной таблицы?'))return;const r=await api('admin/sheets',{});await admin('products');msg('Импортировано: '+r.count)}));A.append(sync);const q=el('input');q.placeholder='Название или артикул';const list=el('div');A.append(q,list);
  function draw(){list.replaceChildren();for(const p of x.products.filter(p=>(p.name+' '+p.sku+' '+(p.brand||'')).toLowerCase().includes(q.value.toLowerCase()))){const n=el('div','panel');n.append(el('h3','',p.name),el('p','muted',p.sku+' · '+p.category+' · Остаток: '+p.stock+(p.shared?' · Синхронизация':'')),el('p','',rub(p.cash||null)+(p.active?'':' · Скрыт')),button('Редактировать',()=>editProduct(p)),button('Наличие по магазинам',()=>editAvailability(p)));list.append(n)}}q.oninput=draw;draw();
 }
}
function assistantDialog(){
 const d=modal('Помощник по выбору'),f=el('div','form'),out=el('div','assistant-results');
 const categories={'':'Любая категория',...Object.fromEntries([...new Set(data.products.map(p=>p.category))].map(k=>[k,k]))},category=selection(categories,'');
 const l=el('label','','Категория');l.append(category);f.append(l);
 const budget=formField(f,'Бюджет, ₽ (0 — без ограничения)',0,'number');budget.min=0;
 const priority=selection({price:'Выгодная цена',power:'Мощность',battery:'Ёмкость аккумулятора'},'price'),pl=el('label','','Что важнее');pl.append(priority);f.append(pl);
 let ai=null;
 if(data.ai_available){const a=el('label','check-label');ai=el('input');ai.type='checkbox';a.append(ai,el('span','','Использовать ИИ для подбора. Только параметры и данные каталога передаются сервису ИИ.'));f.append(a)}
 f.append(button('Подобрать',async()=>{
  out.replaceChildren(el('p','muted','Подбираем варианты…'));
  const r=await api('assistant',{category:category.value,budget:Number(budget.value||0),priority:priority.value,use_ai:!!ai?.checked});
  if(!out.isConnected)return;out.replaceChildren(el('p','muted',r.engine==='ai'?'Подбор с ИИ по каталогу':'Подбор по данным каталога'));
  if(!r.skus.length){out.append(el('p','','Нет подходящих товаров. Измените бюджет или категорию.'));return}
  for(const sku of r.skus){const p=data.products.find(x=>x.sku===sku);if(!p)continue;const line=el('div','assistant-item');line.append(image(p));const copy=el('div');copy.append(el('b','',p.name),el('p','',rub(p.prices.cash)),el('p','muted',p.stock?'В наличии':'Наличие уточняется'),button('Открыть товар',()=>details(p)));line.append(copy);out.append(line)}
 },'primary'),out);d.append(f)
}
async function loyaltyPanel(rev){
 const [loyalty,reminders]=await Promise.all([api('loyalty'),api('reminders')]);if(rev!==revision)return;data.reminders=reminders;data.loyalty=loyalty;
 if(!loyalty.available){A.append(el('p','muted','Войдите через Telegram для персональных предложений.'));return}
 const p=el('section','panel form');p.append(el('h3','','Лояльность'));
 if(loyalty.enabled)p.append(el('b','',loyalty.tier),el('p','','Доставленные покупки: '+rub(loyalty.spent)),el('p','','Скидка уровня: '+loyalty.percent+'%'));
 if(loyalty.personal)p.append(el('p','','Персональная скидка: '+loyalty.personal+'% до '+new Date(loyalty.personal_expires*1000).toLocaleString('ru-RU')));
 if(!loyalty.enabled&&!loyalty.personal)p.append(el('p','muted','Программа пока не активна.'));
 if(reminders.feature||reminders.enabled){const label=el('label','check-label'),check=el('input');check.type='checkbox';check.checked=reminders.enabled;label.append(check,el('span','','Получать напоминание о незавершённой корзине в Telegram'));p.append(label,button('Сохранить выбор',async()=>{data.reminders=await api('reminders',{enabled:check.checked});if(data.reminders.enabled)syncReminderCart();msg('Выбор сохранён')}));}
 A.append(p)
}
async function enterpriseStudio(x,rev){
 const r=await api('admin/enterprise');if(rev!==revision)return;
 const wrap=el('section','enterprise-studio'),cfg=r.settings,f=el('div','panel form');A.append(wrap);wrap.append(el('h2','','Retail Enterprise'),f);
 f.append(el('h3','','Лояльность и автоматизация'));
 const switches={};for(const [k,t] of [['loyalty_enabled','Уровни лояльности'],['reminders_enabled','Напоминания (только с согласием покупателя)'],['ai_enabled','ИИ-подбор (требуется API-ключ)']]){const l=el('label','check-label'),i=el('input');i.type='checkbox';i.checked=cfg[k];l.append(i,el('span','',t));f.append(l);switches[k]=i}
 const numbers={};for(const [k,t] of [['silver_threshold','Silver — покупки от, ₽'],['silver_percent','Silver — скидка, %'],['gold_threshold','Gold — покупки от, ₽'],['gold_percent','Gold — скидка, %'],['reminder_hours','Напоминать через, часов']])numbers[k]=formField(f,t,cfg[k],'number');
 f.append(el('p','muted','Скидки до 15%, не суммируются с акциями. ИИ: '+(r.ai_configured?'ключ настроен':'ключ не настроен')+'. Покупателю требуется отдельно включить напоминания.'),
 button('Сохранить настройки',async()=>{const v={};for(const [k,i] of Object.entries(switches))v[k]=i.checked;for(const [k,i] of Object.entries(numbers))v[k]=Number(i.value);await api('admin/enterprise',v);setCatalog(await api('catalog'));await admin('enterprise');msg('Настройки сохранены')},'primary'));
 const offer=el('section','panel form');offer.append(el('h3','','Персональные предложения'));
 const tid=formField(offer,'Telegram ID из раздела «Аудитория»'),pct=formField(offer,'Скидка, % (0 — удалить)',5,'number'),end=formField(offer,'Срок, дней',7,'number');
 offer.append(button('Сохранить предложение',async()=>{const days=Number(end.value);if(!Number.isInteger(days)||days<1||days>365)throw Error('Срок: 1–365 дней');await api('admin/enterprise/offer',{tid:tid.value.trim(),percent:Number(pct.value),expires:Math.floor(Date.now()/1000)+days*86400});setCatalog(await api('catalog'));await admin('enterprise')},'primary'));
 for(const o of r.offers)offer.append(el('p','muted',o.uid.slice(3)+' · '+o.percent+'% до '+new Date(o.expires*1000).toLocaleDateString('ru-RU')));wrap.append(offer);
 const monitor=el('section','panel');monitor.append(el('h3','','Мониторинг'),el('p','','База: '+r.database+' · доступна'),el('p','','Google Drive: '+(r.drive.configured?'настроен':'не настроен')+' · '+r.drive.state),el('p','','Источник каталога: '+(r.source_configured?'настроен':'не настроен')),el('p','','Автоэкспорт: '+(r.backup_auto?'включён':'выключен')+' · Автоимпорт Sheets: '+(r.sheets_auto?'включён':'выключен')),el('p','','Напоминания: '+Object.entries(r.reminders).map(([k,v])=>k+': '+v).join(' · ')));
 for(const j of r.jobs)monitor.append(el('p','muted',j.name+' · '+j.state+' · '+new Date(j.updated*1000).toLocaleString('ru-RU')+' · '+j.detail));monitor.append(button('Обновить',()=>admin('enterprise')));wrap.append(monitor);
 const backup=el('section','panel');backup.append(el('h3','','Резервная выгрузка'),el('p','muted','JSON содержит конфиденциальные данные клиентов и заказов. Храните его в закрытом месте. Это логический экспорт RETAIL, не SQL-дамп и не автоматическое восстановление.'),button('Скачать резервную выгрузку',async()=>{if(!confirm('Скачать конфиденциальную резервную выгрузку RETAIL?'))return;const b=await api('admin/enterprise/backup');const u=URL.createObjectURL(new Blob([JSON.stringify(b)],{type:'application/json'})),a=el('a');a.href=u;a.download='tech-avenue-retail-backup-'+new Date().toISOString().slice(0,10)+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}));wrap.append(backup);
 const log=el('section','panel');log.append(el('h3','','Последние действия управления'));for(const a of r.audit)log.append(el('p','muted',new Date(a.created*1000).toLocaleString('ru-RU')+' · '+a.action+' · '+a.actor));wrap.append(log)
}
async function avitoStudio(x,rev){
 const r=await api('admin/enterprise');if(rev!==revision)return;
 const wrap=el('section','enterprise-studio'),select=selection(Object.fromEntries(x.stores.map(s=>[s.code,s.name])),x.stores[0].code),out=el('div');A.append(wrap);wrap.append(el('h2','','Авито API'),el('p','muted','Только чтение объявлений. Прайс и публикации Авито не изменяются.'),select,out);
 let seq=0;
 async function draw(){
  const n=++seq,shop=select.value,st=r.avito.find(a=>a.store===shop);out.replaceChildren(el('p','muted','Загрузка…'));
  const q=await api('admin/avito?shop='+encodeURIComponent(shop));if(n!==seq||rev!==revision)return;
  out.replaceChildren(el('p','',st?.configured?'API подключён к настройкам':'Для магазина нужны ключи в Render'),el('p','muted','Объявлений в снимке: '+q.items.length+(st?.job?' · '+st.job.state+' · '+new Date(st.job.updated*1000).toLocaleString('ru-RU'):'')));
  const sync=button('Обновить объявления',async()=>{await api('admin/avito/sync',{store:shop});await admin('avito')},'primary');sync.disabled=!st?.configured;out.append(sync);
  const known=Object.fromEntries(q.links.map(a=>[a.sku,a.id])),list=el('div','panel form'),sku=selection(Object.fromEntries(x.products.filter(p=>p.active).map(p=>[p.sku,p.name])),'');
  const ids={'':'Без привязки',...Object.fromEntries(q.items.map(a=>[a.id,a.title+' · '+a.id]))},id=selection(ids,'');sku.onchange=()=>{id.value=known[sku.value]||''};
  const a=el('label','','Модель RETAIL');a.append(sku);const b=el('label','','Объявление Авито');b.append(id);list.append(el('h3','','Привязка по артикулу'),a,b,button('Сохранить привязку',async()=>{await api('admin/avito/link',{store:shop,sku:sku.value,id:id.value});setCatalog(await api('catalog'));await draw()},'primary'));out.append(list);
  const search=el('input'),items=el('div');search.placeholder='Поиск объявлений';out.append(search,items);
  function filter(){items.replaceChildren();for(const a of q.items.filter(a=>(a.title+' '+a.id).toLowerCase().includes(search.value.toLowerCase())).slice(0,100)){const p=el('section','panel');p.append(el('h3','',a.title||a.id),el('p','muted',a.status+' · '+a.id+' · '+rub(a.price)));const link=q.links.find(l=>l.id===a.id);if(link){p.append(el('p','','SKU: '+link.sku+' · Прайс RETAIL: '+rub(q.retail_prices?.[link.sku])));const price=q.retail_prices?.[link.sku];if(Number.isFinite(price)&&Number.isFinite(a.price)&&price!==a.price)p.append(el('p','muted','Разница: '+rub(a.price-price)+' (Авито − RETAIL)'))}if(a.url){const l=el('a','','Открыть на Авито');l.href=a.url;l.target='_blank';l.rel='noopener noreferrer';p.append(l)}items.append(p)}}search.oninput=filter;filter()
 }
 select.onchange=()=>draw().catch(e=>msg(e.message));await draw()
}
async function businessStudio(x,rev){
 const wrap=el('section','business-studio');A.append(wrap);
 const days=selection({'7':'7 дней','30':'30 дней','90':'90 дней'},'30'), stats=el('div','business-stats');wrap.append(el('h2','','Business Studio'),days,stats);
 const initial=await api('admin/business?days=30');if(rev!==revision)return;
 let sequence=0;
 function report(r){stats.replaceChildren();const sums=k=>r.reduce((n,a)=>n+Number(a[k]),0),g=el('div','metrics');
  for(const [k,v] of [['Новые заявки',sums('pending')],['Выручка',rub(sums('revenue'))],['Расчётная прибыль',rub(sums('profit'))],['Скидки',rub(sums('discount'))]]){const a=el('div','metric');a.append(el('small','',k),el('b','',v));g.append(a)}
  stats.append(g,el('p','muted','Расчётная прибыль доставленных заказов = выручка − себестоимость − расходы. Период по дате создания заказа.'));
  for(const a of r){const panel=el('div','panel');panel.append(el('h3','',a.name),el('p','','Посетители: '+a.visits+' · Заказы: '+a.orders+' · Запросы: '+a.quotes),el('p','','Доставлено: '+a.delivered+' · Отменено: '+a.cancelled+' · Новые: '+a.pending),el('p','','Выручка: '+rub(a.revenue)+' · Прибыль: '+rub(a.profit)),el('p','muted','Средний чек: '+(a.delivered?rub(Math.round(a.revenue/a.delivered)):'—')+' · Маржа: '+(a.revenue?(100*a.profit/a.revenue).toFixed(1)+'%':'—')));stats.append(panel)}
 }
 report(initial.report);days.onchange=async()=>{const n=++sequence;try{const r=await api('admin/business?days='+days.value);if(n===sequence&&rev===revision)report(r.report)}catch(e){msg(e.message)}};
 const promo=el('section','panel');promo.append(el('h3','','Акции и промокоды'),button('Создать акцию',()=>editPromotion({},x),'primary'));
 for(const p of initial.promotions){const row=el('div','campaign-row');const status=!p.enabled?'Выключена':p.end<=Date.now()/1000?'Завершена':p.start>Date.now()/1000?'Запланирована':'Активна';
 row.append(el('b','',p.title+' · −'+p.percent+'%'),el('p','muted',status+' · '+(p.code?'Код: '+p.code:'Автоматическая')+' · '+new Date(p.end*1000).toLocaleString('ru-RU')),button('Редактировать',()=>editPromotion(p,x)),button('Удалить',async()=>{if(confirm('Удалить акцию?')){await api('admin/promotions',{delete:p.id});setCatalog(await api('catalog'));await admin('business')}}));promo.append(row)}
 wrap.append(promo,button('Массовое редактирование цен и остатков',()=>bulkDialog(x),'wide'));
 const panel=el('section','panel form');panel.append(el('h3','','Баннер и уведомления'));
 const sku=selection({'':'Без фото',...Object.fromEntries(x.products.filter(p=>p.active).map(p=>[p.sku,p.name]))},initial.settings.banner_sku);
 const label=el('label','','Фото товара в баннере «Дизайн»');label.append(sku);panel.append(label);
 const opts={};for(const [k,t] of [['notify_orders','Telegram: новые заказы'],['notify_quotes','Telegram: запросы цены']]){const l=el('label','check-label'),i=el('input');i.type='checkbox';i.checked=initial.settings[k];l.append(i,el('span','',t));panel.append(l);opts[k]=i}
 panel.append(el('p','muted',initial.telegram_configured?'Получатели берутся из текущих настроек магазинов и владельца.':'Telegram-уведомления требуют настроенного бота и получателей.'),button('Сохранить',async()=>{await api('admin/business',{banner_sku:sku.value,notify_orders:opts.notify_orders.checked,notify_quotes:opts.notify_quotes.checked});setCatalog(await api('catalog'));msg('Настройки сохранены')},'primary'));wrap.append(panel);
}
function editPromotion(p,x){
 const d=modal(p.id?'Редактировать акцию':'Новая акция'),f=el('div','form');
 const title=formField(f,'Название',p.title||''),code=formField(f,'Промокод (пусто = автоматическая акция)',p.code||''),percent=formField(f,'Скидка, %',p.percent||10,'number');percent.min=1;percent.max=90;
 const pick=(label,values,value)=>{const l=el('label','',label),s=selection(values,value);l.append(s);f.append(l);return s};
 const store=pick('Магазин',{'':'Все магазины',...Object.fromEntries(x.stores.map(s=>[s.code,s.name]))},p.store||''),sku=pick('Товар',{'':'Все товары',...Object.fromEntries(x.products.filter(p=>p.active).map(p=>[p.sku,p.name]))},p.sku||'');
 const local=t=>{const a=new Date(t*1000);return new Date(a.getTime()-a.getTimezoneOffset()*60000).toISOString().slice(0,16)};
 const now=Math.floor(Date.now()/1000),start=formField(f,'Начало (местное время)',local(p.start||now),'datetime-local'),end=formField(f,'Окончание (местное время)',local(p.end||now+86400),'datetime-local');
 const [l,enabled]=input('Акция включена','','checkbox');enabled.checked=p.enabled??true;f.append(l,el('p','muted','Скидки не суммируются. Применяется максимальная подходящая скидка.'));
 f.append(button('Сохранить акцию',async()=>{await api('admin/promotions',{id:p.id||'',title:title.value,code:code.value,percent:Number(percent.value),store:store.value,sku:sku.value,start:Math.floor(new Date(start.value).getTime()/1000),end:Math.floor(new Date(end.value).getTime()/1000),enabled:enabled.checked});setCatalog(await api('catalog'));await closeRefresh('business')},'primary'));d.append(f)
}
function bulkDialog(x){
 const d=modal('Массовое редактирование'),f=el('div','form'),search=el('input'),list=el('div','bulk-list'),chosen=new Set(),count=el('p','muted');
 search.placeholder='Найти товары';f.append(search,count,list);
 function draw(){list.replaceChildren();for(const p of x.products.filter(p=>(p.name+' '+p.sku+' '+p.category).toLowerCase().includes(search.value.toLowerCase()))){const l=el('label','check-label'),i=el('input');i.type='checkbox';i.checked=chosen.has(p.sku);i.onchange=()=>{i.checked?chosen.add(p.sku):chosen.delete(p.sku);count.textContent='Выбрано: '+chosen.size};l.append(i,el('span','',p.name+(p.shared?' · синхр. остаток':'')));list.append(l)}count.textContent='Выбрано: '+chosen.size}
 search.oninput=draw;draw();const fields={};for(const [k,t] of [['cash','Наличные, ₽'],['avito','Авито, ₽'],['safe','Полная защита, ₽'],['cost','Себестоимость, ₽'],['stock','Остаток']])fields[k]=formField(f,t,'','number');
 f.append(el('p','muted','Пустое поле не изменяется. Ноль для цены = запрос цены. Индивидуальные цены магазина сохраняются. Синхронизируемые остатки защищены.'),button('Применить к выбранным',async()=>{const values=Object.fromEntries(Object.entries(fields).filter(([k,i])=>i.value!=='').map(([k,i])=>[k,i.value]));if(!chosen.size||!Object.keys(values).length)throw Error('Выберите товары и заполните поля');if(!confirm('Обновить '+chosen.size+' товаров?'))return;const r=await api('admin/bulk',{skus:[...chosen],fields:values});setCatalog(await api('catalog'));await closeRefresh('business');msg('Обновлено: '+r.count)},'primary'));d.append(f)
}
function editStore(s){const d=modal(s.name),f=el('div','form'),c=JSON.parse(s.contacts), fields={};
 for(const [k,v] of Object.entries({max:'Ссылка MAX',whatsapp:'Ссылка WhatsApp',telegram:'Ссылка Telegram',phone:'Телефон',protection:'Условия полной защиты'}))fields[k]=k==='protection'?area(f,v,c[k]):formField(f,v,c[k]);
 const m=formField(f,'Telegram ID менеджеров через запятую',JSON.parse(s.managers||'[]').join(', ')),a=formField(f,'Авито: резервная наценка, %',s.avito_bp/100,'number'),b=formField(f,'Защита: резервная наценка, %',s.safe_bp/100,'number');a.step=b.step='0.01';
 f.append(button('Сохранить',async()=>{await api('admin/store',{code:s.code,contacts:Object.fromEntries(Object.entries(fields).map(([k,i])=>[k,i.value])),managers:m.value.split(',').map(s=>s.trim()).filter(Boolean),avito_bp:Math.round(Number(a.value)*100),safe_bp:Math.round(Number(b.value)*100)});await closeRefresh('stores')},'primary'));d.append(f)}
function editOverride(s){const d=modal('Цены · '+s.name),f=el('div','form'),sel=selection(Object.fromEntries(adminData.products.map(p=>[p.sku,p.name+' · '+p.sku])),adminData.products[0]?.sku||'');f.append(sel,el('p','muted','0 — использовать общую цену или настроенную наценку.'));const fields={};for(const [k,v] of Object.entries(modes))fields[k]=formField(f,v,0,'number');function fill(){const p=adminData.overrides.find(p=>p.sku===sel.value&&p.store===s.code);for(const k of Object.keys(modes))fields[k].value=p?.[k]||0}sel.onchange=fill;fill();f.append(button('Сохранить цены',async()=>{await api('admin/override',{store:s.code,sku:sel.value,...Object.fromEntries(Object.entries(fields).map(([k,i])=>[k,i.value||0]))});await closeRefresh('stores')},'primary'));d.append(f)}
function editProduct(p={}){const d=modal(p.sku?'Редактировать товар':'Новый товар'),f=el('div','form'),fields={};for(const [k,v] of Object.entries({sku:'Артикул',name:'Название',category:'Категория',stock:'Остаток',cost:'Себестоимость, ₽',...modes}))fields[k]=formField(f,v,p[k]??(['sku','name','category'].includes(k)?'':0),['sku','name','category'].includes(k)?'text':'number');fields.sku.disabled=!!p.sku;fields.brand=formField(f,'Бренд',p.brand||'');fields.description=area(f,'Описание',p.description||'');fields.type=selection({'':'Не выбран','Взрослый самокат':'Взрослый самокат','Детский самокат':'Детский самокат','Электроскутер':'Электроскутер','Электровелосипед':'Электровелосипед','Электропитбайк':'Электропитбайк','Электромопед':'Электромопед','Квадроцикл':'Квадроцикл','Другой':'Другой'},p.type||'');f.append(el('label','','Тип товара'),fields.type);
 const imgs=area(f,'HTTPS-ссылки на фото (каждая с новой строки)',JSON.parse(p.photos||'[]').join('\n')), sp=JSON.parse(p.specs||'{}'),sf={};for(const k of specs)sf[k]=formField(f,k,sp[k]||'');const active=selection({1:'Показывать в каталоге',0:'Скрыть'},String(p.active??1));f.append(active);
 if(p.shared){for(const k of ['name','category','stock'])fields[k].disabled=true;imgs.disabled=active.disabled=true;Object.values(sf).forEach(i=>i.disabled=true);f.append(el('p','muted','Общие данные обновляются из источника. Здесь меняются розничные цены, себестоимость, бренд, тип и описание.'))}
 f.append(button('Сохранить',async()=>{await api('admin/product',{...Object.fromEntries(Object.entries(fields).map(([k,i])=>[k,i.value])),photos:imgs.value.split('\n').map(s=>s.trim()).filter(Boolean),specs:Object.fromEntries(Object.entries(sf).map(([k,i])=>[k,i.value])),active:active.value==='1'});await closeRefresh('products')},'primary'));d.append(f)}
function editOrder(o){const d=modal('Заявка '+o.id),f=el('div','form');f.append(el('h3','',o.name),el('p','',o.contact),el('p','',o.comment),el('p','muted','Источник: '+o.store+' · Первый вход: '+o.first_store),el('p','',modes[o.mode]));for(const i of JSON.parse(o.items))f.append(el('p','',i.name+' × '+i.qty+' · '+rub(i.unit)));let st=selection(states,o.status);f.append(st);const c=formField(f,'Транспортная компания',o.carrier),t=formField(f,'Трек-номер',o.tracking),u=formField(f,'HTTPS-ссылка отслеживания',o.track_url),e=adminData.role==='owner'?formField(f,'Расходы, ₽',o.expense,'number'):null;
 f.append(button('Сохранить',async()=>{await api('admin/order',{id:o.id,status:st.value,carrier:c.value,tracking:t.value,track_url:u.value,...(e?{expense:e.value||0}:{})});await closeRefresh('orders')},'primary'));d.append(f)}
boot().catch(e=>{A.replaceChildren(el('p','danger',e.message),button('Повторить',()=>boot()))});
