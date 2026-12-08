/* Shared calculations; no dependency on DOM or storage. */
const assemblyFee=faces=>1000+(faces-1)*200;
const money=n=>n.toLocaleString('ru-RU',{maximumFractionDigits:2})+' ₽';
const modularRows=modularVariants.flatMap(v=>v.rows);
const modularFind=key=>modularRows.find(r=>r[0]===key||r[1]===key);
function packPrice(s){let a=s.split('×').map(Number);if(a.length!==2||a.some(n=>!Number.isFinite(n)||n<=0)||Math.max(...a)>80||Math.min(...a)>60)return null;if(s==='30×40'||s==='40×30')return 190;if(s==='60×80'||s==='80×60')return 350;return 290}
function discountRows(rows){const groups={};rows.forEach(x=>{if(x.id==='photo'&&x.base!==null&&!x.custom)groups[x.size]=(groups[x.size]||0)+x.qty});const remaining={};Object.entries(groups).forEach(([k,q])=>remaining[k]=Math.floor(q/2)*2);return rows.map(x=>{const base=x.base??null,packCost=x.packCost??0;if(base===null)return {...x,discount:0,total:null};let high=0;if(x.id==='photo'&&!x.custom){high=Math.min(x.qty,remaining[x.size]||0);remaining[x.size]-=high}const discount=x.id==='photo'&&!x.custom?Math.round(base*(high*.1+(x.qty-high)*.05)*100)/100:0;return {...x,discount,total:Math.round((base*x.qty+packCost*x.qty-discount)*100)/100}})}
function totals(rows){const priced=discountRows(rows);return priced.reduce((a,x)=>{if(x.base===null){a.pending+=1;a.knownPackaging+=(x.packCost||0)*x.qty}else a.goods+=x.base*x.qty;a.packaging+=(x.packCost||0)*x.qty;a.discount+=x.discount;a.total+=x.total===null?(x.packCost||0)*x.qty:x.total;return a},{goods:0,packaging:0,knownPackaging:0,discount:0,total:0,pending:0})}function localDate(){const d=new Date();return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0')}
function catalogPrice(p){if(p.id==='modular')return 'от '+money(Math.min(...modularRows.map(r=>r[2])));const values=Object.values(p.prices);return values.length?'от '+money(Math.min(...values)+(p.id==='assembly'?assemblyFee(1):0)):p.fromlabel}

/* Local cart persistence: restore from the current catalogue, never trust saved prices. */
function validCartDate(value){
  if(typeof value!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(value))return false;
  const date=new Date(value+'T00:00:00Z');
  return Number.isFinite(date.getTime())&&date.toISOString().slice(0,10)===value;
}
function restoreCart(saved){
  if(!Array.isArray(saved))return [];
  return saved.slice(0,100).flatMap(x=>{
if(!x||typeof x.id!=='string'||typeof x.size!=='string'||!Number.isInteger(x.qty)||x.qty<1||x.qty>20)return [];
const p=products.find(p=>p.id===x.id);if(!p)return [];
const mod=p.id==='modular'?modularFind(x.modularCode||x.size):null;if(p.id==='modular'&&!mod)return [];
const custom=!mod&&x.custom===true,w=Number(x.customWidth),h=Number(x.customHeight);
if(custom&&(!Number.isInteger(w)||!Number.isInteger(h)||w<1||h<1||w>300||h>300||(w===100&&h===120)||(w===120&&h===100)))return [];
const size=mod?mod[1]:custom?w+'×'+h:x.size;if(!mod&&!custom&&!Object.prototype.hasOwnProperty.call(p.prices,size)&&!(size==='Уточнить'&&!Object.keys(p.prices).length))return [];
const faces=p.id==='assembly'?Math.min(30,Math.max(1,Math.trunc(Number(x.faces)||1))):null;
let base=custom?null:mod?mod[2]:p.prices[size]??null;if(base!==null&&faces)base+=assemblyFee(faces);
const packCost=!mod&&x.pack===true?packPrice(size):null,pack=packCost!==null;
return [{id:p.id,name:p.name,size,modularCode:mod?.[0]||null,modules:mod?.[3]||null,qty:x.qty,faces,pack,ribbon:pack&&['Красная','Розовая','Синяя','Золотая','Фиолетовая','Джутовый жгут'].includes(x.ribbon)?x.ribbon:pack?'Синяя':null,base,packCost:pack?packCost:0,custom,customWidth:custom?w:null,customHeight:custom?h:null,receive:['Уточним позже','Самовывоз в Липецке','Курьер Яндекса','Отправка через Яндекс','Отправка через Ozon'].includes(x.receive)?x.receive:'Уточним позже',date:validCartDate(x.date)?x.date:''}]
});
}
function cartDraft(rows){
  return rows.map(({id,size,modularCode,qty,faces,pack,ribbon,custom,customWidth,customHeight,receive,date})=>({id,size,modularCode,qty,faces,pack,ribbon,custom,customWidth,customHeight,receive,date}));
}
