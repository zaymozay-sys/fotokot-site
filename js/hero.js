
(()=>{
const slides=[{"label":"Семейные фото","eyebrow":"Фото на холсте на заказ","line1":"Любимые моменты","line2":"всегда рядом","desc":"Превращаем любимые фотографии в картины, которые делают дом уютнее, а подарки — особенными.","priceLabel":"Печать на холсте","price":"от 1 550 ₽","cta":"Заказать холст","product":"photo","src":null,"alt":"Семейный портрет на холсте в светлом интерьере — интерьерная визуализация"},{"label":"Для двоих","eyebrow":"Подарки для любимых","line1":"Картины,","line2":"наполненные любовью","desc":"Подарите близкому человеку картину с вашей любимой фотографией.","priceLabel":"Печать на холсте","price":"от 1 550 ₽","cta":"Заказать холст","product":"photo","src":"assets/image-50.webp","alt":"Романтичный холст в светлом интерьере — интерьерная визуализация"},{"label":"Свадьба","eyebrow":"Свадебные фотографии на холсте","line1":"Начало прекрасной","line2":"истории","desc":"Сохраните красоту и чувства свадебного дня в картине, которая станет частью вашего дома.","priceLabel":"Печать на холсте","price":"от 1 550 ₽","cta":"Заказать холст","product":"photo","src":"assets/image-47.webp","alt":"Элегантный интерьер с свадебным портретом — интерьерная визуализация"},{"label":"Семейная галерея","eyebrow":"Семейные фотографии на холсте","line1":"Семья —","line2":"ваше вдохновение","desc":"Создайте свою семейную галерею из нескольких холстов в едином стиле.","priceLabel":"Печать одного холста","price":"от 1 550 ₽","cta":"Выбрать холсты","product":"photo","src":"assets/image-48.webp","alt":"Семейный портрет над светлой консолью — интерьерная визуализация"},{"label":"Фотоколлаж","eyebrow":"Фотоколлаж на холсте","line1":"Целая история","line2":"в одной картине","desc":"Объединим любимые фотографии в коллаж, который будет напоминать о самых счастливых моментах.","priceLabel":"Фотоколлаж","price":"от 2 090 ₽","cta":"Заказать коллаж","product":"collage","src":"assets/image-49.webp","alt":"Уютный интерьер с фотоколлажем пары — интерьерная визуализация"},{"label":"Сборный портрет","eyebrow":"Сборный портрет на холсте","line1":"Собираем близких","line2":"на одной картине","desc":"Объединим родных людей с разных фотографий\nв единый портрет.","priceLabel":"","price":"","cta":"Заказать портрет","product":"assembly","src":"assets/hero-assembly-1500.webp","alt":"Четыре исходные фотографии и готовый сборный семейный портрет на холсте в интерьере"}];
const by=id=>document.getElementById(id),hero=by('heroSlider'),nav=document.querySelector('.hero-navigation'),tabs=[...nav.querySelectorAll('.hero-tab')];
slides.forEach(slide=>{if(slide.priceLabel)slide.price=catalogPrice(get(slide.product))});by('heroSlidePrice').textContent=slides[0].price;
slides[0].src=by('heroImage').getAttribute('src');const heroSizes='(max-width: 760px) 100vw, (max-width: 1340px) 94vw, 1250px';const mobileMedia='(max-width: 760px)',mobileSource=by('heroMobileSource');const mobileImages=[mobileSource.getAttribute('srcset'),"assets/fotokot-hero-mobile-slide-2-dec2.webp","assets/fotokot-hero-mobile-slide-3-dec2.webp","assets/fotokot-hero-mobile-slide-4-dec2.webp","assets/fotokot-hero-mobile-slide-5-dec2.webp","assets/fotokot-hero-mobile-slide-6-dec2.webp"];const getHeroSrcset=x=>x.product==='assembly'?'assets/hero-assembly-900.webp 900w, assets/hero-assembly-1500.webp 1500w':x.src.replace('.webp','-850.webp')+' 850w, '+x.src+' 1672w';by('heroTotal').textContent='/ '+String(slides.length).padStart(2,'0');
const motion=matchMedia('(prefers-reduced-motion: reduce)');
const delay=7000;
let index=0,timer=null,pending=null,paused=motion.matches,remaining=delay,startedAt=0,hover=false,focused=false,visible=true;const preload=n=>{if(document.hidden||navigator.connection?.saveData)return;const im=new Image();im.fetchPriority='low';im.decoding='async';const next=(n+slides.length)%slides.length,x=slides[next];if(matchMedia(mobileMedia).matches){im.src=mobileImages[next];return}im.sizes=heroSizes;im.srcset=getHeroSrcset(x);im.src=x.src};
function stopClock(){
  if(timer!==null){clearTimeout(timer);timer=null;remaining=Math.max(0,remaining-(performance.now()-startedAt))}
  nav.classList.remove('hero-running');
}
function resetClock(){
  stopClock();remaining=delay;
  nav.classList.remove('hero-progress-ready');void nav.offsetWidth;nav.classList.add('hero-progress-ready');
}
function schedule(){
  if(paused||hover||focused||!visible||document.hidden||pending!==null){stopClock();return}
  if(timer!==null)return;
  nav.classList.add('hero-running');startedAt=performance.now();
  timer=setTimeout(()=>{timer=null;remaining=0;show(index+1)},remaining);
}
function pauseUI(){by('heroPause').textContent=paused?'▶':'Ⅱ';by('heroPause').setAttribute('aria-pressed',String(paused));by('heroPause').setAttribute('aria-label',paused?'Включить автоматическое переключение':'Приостановить автоматическое переключение')}
function apply(n){
  pending=null;index=n;const x=slides[n];hero.classList.toggle('hero-mobile-first',n===0);hero.dataset.heroSlide=String(n);mobileSource.srcset=mobileImages[n];hero.classList.toggle('hero-assembly',x.product==='assembly');hero.classList.toggle('hero-family-gallery',x.label==='Семейная галерея');
  by('heroImage').sizes=heroSizes;by('heroImage').srcset=getHeroSrcset(x);by('heroImage').src=x.src;by('heroImage').alt=x.alt;by('heroEyebrow').textContent=x.eyebrow;by('heroLine1').textContent=x.line1;by('heroLine2').textContent=x.line2;by('heroDescription').textContent=x.desc;by('heroPriceLabel').textContent=x.priceLabel;by('heroSlidePrice').textContent=x.price;by('heroCta').textContent=x.cta;by('heroOrder').dataset.order=x.product;by('heroCurrent').textContent=String(n+1).padStart(2,'0');
  tabs.forEach((b,i)=>{b.classList.toggle('active',i===n);b.setAttribute('aria-pressed',String(i===n))});
  hero.classList.remove('switching');preload(n+1);resetClock();schedule();
}
function show(n){
  n=(n+slides.length)%slides.length;stopClock();
  clearTimeout(pending);pending=null;
  if(n===index){hero.classList.remove('switching');resetClock();schedule();return}
  if(motion.matches){apply(n);return}
  hero.classList.add('switching');pending=setTimeout(()=>apply(n),190);
}
by('heroNext').onclick=()=>show(index+1);by('heroPrev').onclick=()=>show(index-1);
by('heroPause').onclick=()=>{paused=!paused;pauseUI();schedule()};
tabs.forEach((b,i)=>b.onclick=()=>show(i));
for(const el of [hero,nav])el.addEventListener('keydown',e=>{if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();show(index+(e.key==='ArrowRight'?1:-1))}});

let touch=null;hero.addEventListener('touchstart',e=>{touch=[e.changedTouches[0].clientX,e.changedTouches[0].clientY]},{passive:true});hero.addEventListener('touchend',e=>{if(!touch)return;const dx=e.changedTouches[0].clientX-touch[0],dy=e.changedTouches[0].clientY-touch[1];if(Math.abs(dx)>55&&Math.abs(dx)>Math.abs(dy)*1.6)show(index+(dx<0?1:-1));touch=null},{passive:true});document.addEventListener('visibilitychange',schedule);if(motion.addEventListener)motion.addEventListener('change',e=>{if(e.matches){paused=true;pauseUI();schedule()}});for(const el of [hero,nav]){el.addEventListener('mouseenter',()=>{hover=true;stopClock()});el.addEventListener('mouseleave',()=>{hover=false;schedule()});el.addEventListener('focusin',()=>{focused=true;stopClock()});el.addEventListener('focusout',e=>{if(!hero.contains(e.relatedTarget)&&!nav.contains(e.relatedTarget)){focused=false;schedule()}})}if('IntersectionObserver'in window)new IntersectionObserver(e=>{visible=e[0].isIntersecting;schedule()},{threshold:.15}).observe(hero);preload(1);resetClock();pauseUI();schedule();
})();

