/* External contact links are enabled only when the owner explicitly launches the site. */
const siteMode=document.documentElement.dataset.siteMode==="live"?"live":"demo";
document.addEventListener("click",function(e){const a=e.target.closest("a[href]");if(siteMode==="demo" && a && /^(tel:|mailto:|https:\/\/(?:www\.)?vk\.(?:ru|com)\/)/i.test(a.getAttribute("href"))){e.preventDefault();alert("Это демонстрационная версия сайта. Внешние контакты отключены.");}},true);

;
/* canvas-count-script */

(()=>{
const block=document.getElementById('canvas-count'),value=document.getElementById('canvas-count-value');
if(!block||!value)return;
const target=Number(block.dataset.count),format=new Intl.NumberFormat('ru-RU'),motion=matchMedia('(prefers-reduced-motion: reduce)');const sr=block.querySelector('.trust-count-sr');if(sr)sr.textContent=format.format(target);
let played=false,frame=null,observer=null;
const render=n=>{value.textContent=format.format(n)};
function finish(){if(frame!==null)cancelAnimationFrame(frame);frame=null;render(target)}
function play(){
 if(played)return;played=true;if(observer)observer.disconnect();
 if(motion.matches||!window.requestAnimationFrame){finish();return}
 let start=null;render(0);
 function tick(now){if(start===null)start=now;const p=Math.min(1,(now-start)/2000);render(Math.round(target*(1-Math.pow(1-p,3))));if(p<1)frame=requestAnimationFrame(tick);else finish()}
 frame=requestAnimationFrame(tick)
}
if(motion.addEventListener)motion.addEventListener('change',e=>{if(e.matches){played=true;if(observer)observer.disconnect();finish()}});
if(motion.matches||!('IntersectionObserver' in window)){played=true;finish();return}
observer=new IntersectionObserver(entries=>{if(entries.some(e=>e.isIntersecting))play()},{threshold:0.35});observer.observe(block);
})();


;
/* quality-preview-script */

(()=>{const d=document.getElementById('qualityDialog'),preview=document.getElementById('qualityPreviewImage'),heading=document.getElementById('qualityDialogTitle');let trigger=null;
document.querySelectorAll('#quality .quality-photo').forEach(b=>b.addEventListener('click',()=>{const img=b.querySelector('img'),src=img.currentSrc||img.getAttribute('src');if(!src)return;trigger=b;heading.textContent=b.closest('article').querySelector('h3').textContent;preview.alt=img.alt;preview.src=src;d.showModal()}));
d.querySelector('[data-quality-close]').addEventListener('click',()=>d.close());d.addEventListener('close',()=>{preview.removeAttribute('src');if(trigger)trigger.focus()});
})();


;
/* reviews-carousel-script */

(()=>{const root=document.getElementById('reviews'),track=document.getElementById('reviewTrack'),cards=[...track.children],dots=document.getElementById('reviewDots'),position=document.getElementById('reviewPosition'),pause=document.getElementById('reviewPause'),motion=matchMedia('(prefers-reduced-motion: reduce)');let pages=[],current=0,timer=null,paused=motion.matches,hover=false,focused=false,visible=false,scrollTimer=null;
const count=()=>matchMedia('(max-width:600px)').matches?1:matchMedia('(max-width:1000px)').matches?2:3;
const pad=n=>String(n).padStart(2,'0');
function stop(){clearTimeout(timer);timer=null}
function schedule(){stop();if(!paused&&!hover&&!focused&&visible&&!document.hidden&&pages.length>1)timer=setTimeout(()=>go(current+1),9000)}
function sync(){if(!pages.length)return;const left=track.scrollLeft;current=pages.reduce((best,p,i)=>Math.abs(cards[p].offsetLeft-cards[0].offsetLeft-left)<Math.abs(cards[pages[best]].offsetLeft-cards[0].offsetLeft-left)?i:best,0);position.textContent=pad(pages[current]+1)+'–'+pad(Math.min(cards.length,pages[current]+count()))+' / '+pad(cards.length);[...dots.children].forEach((b,i)=>b.setAttribute('aria-current',String(i===current)))}
function go(i){if(!pages.length)return;current=(i+pages.length)%pages.length;track.scrollTo({left:cards[pages[current]].offsetLeft-cards[0].offsetLeft,behavior:motion.matches?'instant':'smooth'});schedule()}
function layout(){const n=count(),last=Math.max(0,cards.length-n);pages=[];for(let i=0;i<last;i+=n)pages.push(i);pages.push(last);dots.replaceChildren();pages.forEach((p,i)=>{const b=document.createElement('button');b.type='button';b.setAttribute('aria-label','Отзывы '+(p+1)+'–'+Math.min(p+n,cards.length));b.addEventListener('click',()=>go(i));dots.append(b)});sync();schedule()}
function pauseUI(){pause.textContent=paused?'▶':'Ⅱ';pause.setAttribute('aria-pressed',String(paused));pause.setAttribute('aria-label',paused?'Включить автоматическое переключение':'Приостановить автоматическое переключение')}
document.getElementById('reviewPrev').addEventListener('click',()=>go(current-1));document.getElementById('reviewNext').addEventListener('click',()=>go(current+1));pause.addEventListener('click',()=>{paused=!paused;pauseUI();schedule()});
track.addEventListener('scroll',()=>{clearTimeout(scrollTimer);scrollTimer=setTimeout(()=>{sync();schedule()},120)},{passive:true});root.addEventListener('mouseenter',()=>{hover=true;stop()});root.addEventListener('mouseleave',()=>{hover=false;schedule()});root.addEventListener('focusin',()=>{focused=true;stop()});root.addEventListener('focusout',e=>{if(!root.contains(e.relatedTarget)){focused=false;schedule()}});document.addEventListener('visibilitychange',schedule);let resizeFrame=0;window.addEventListener('resize',()=>{cancelAnimationFrame(resizeFrame);resizeFrame=requestAnimationFrame(layout)},{passive:true});if('IntersectionObserver'in window)new IntersectionObserver(e=>{visible=e[0].isIntersecting;schedule()},{threshold:.2}).observe(track);else visible=true;motion.addEventListener?.('change',e=>{if(e.matches){paused=true;pauseUI();stop()}});pauseUI();layout();
})();


;
/* packaging-gallery-script */

(()=>{const root=document.getElementById('packaging-section'),photoButtons=[...root.querySelectorAll('[data-pack-photo]')],colorButtons=[...root.querySelectorAll('[data-ribbon]')],photos={blue:document.getElementById('packBluePhoto'),gold:document.getElementById('packGoldPhoto'),jute:document.getElementById('packJutePhoto')},status=document.getElementById('packPhotoStatus');let ribbon='Синяя',active='blue';
function showPhoto(key){active=key;Object.entries(photos).forEach(([k,img])=>img.hidden=k!==key);photoButtons.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.packPhoto===key)));status.hidden=true;}
photoButtons.forEach(b=>b.addEventListener('click',()=>{const name={blue:'Синяя',gold:'Золотая',jute:'Джутовый жгут'}[b.dataset.packPhoto];colorButtons.find(x=>x.dataset.ribbon===name)?.click()}));
colorButtons.forEach(b=>b.addEventListener('click',()=>{ribbon=b.dataset.ribbon;colorButtons.forEach(x=>x.setAttribute('aria-pressed',String(x===b)));if(ribbon==='Синяя')showPhoto('blue');if(ribbon==='Золотая')showPhoto('gold');if(ribbon==='Джутовый жгут')showPhoto('jute')}));
document.getElementById('packOrder').addEventListener('click',()=>{order('photo');document.getElementById('packaging').value='yes';document.getElementById('ribbonColor').value=ribbon;calc()});
})();
