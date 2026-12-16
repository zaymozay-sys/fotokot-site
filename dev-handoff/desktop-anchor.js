/* Measure actual sticky header height instead of hardcoding combined offsets. */
(() => {
  const header = document.querySelector('.header');
  if (!header) return;
  const update = () => document.documentElement.style.setProperty(
    '--fk-desktop-anchor-offset', Math.ceil(header.getBoundingClientRect().height + 12) + 'px'
  );
  update();
  if ('ResizeObserver' in window) new ResizeObserver(update).observe(header);
  else window.addEventListener('resize', update, {passive:true});
})();
