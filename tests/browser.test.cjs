const {test,before,after}=require('node:test');
const assert=require('node:assert/strict');
const http=require('node:http');
const fs=require('node:fs');
const path=require('node:path');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'..');
const mime={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.webp':'image/webp','.png':'image/png','.jpg':'image/jpeg','.xml':'application/xml','.txt':'text/plain','.woff2':'font/woff2'};
const csp="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'none'";
let browser,server,origin;
before(async()=>{
  if(process.env.FOTOKOT_TEST_URL){
    origin=new URL(process.env.FOTOKOT_TEST_URL).origin;
  }else{
  server=http.createServer((req,res)=>{
    const url=new URL(req.url,'http://localhost');
    const file=path.resolve(root,'.'+(url.pathname==='/'?'/index.html':url.pathname));
    if(!file.startsWith(root+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile()){res.writeHead(404);res.end();return;}
    res.writeHead(200,{'Content-Type':mime[path.extname(file)]||'application/octet-stream',...(path.extname(file)==='.html'?{'Content-Security-Policy':csp}:{})});
    fs.createReadStream(file).pipe(res);
  });
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  origin='http://127.0.0.1:'+server.address().port;
  }
  browser=await chromium.launch({headless:true});
});
after(async()=>{if(browser)await browser.close();if(server)await new Promise(resolve=>server.close(resolve));});
async function withPage(width,height,fn){
  const context=await browser.newContext({viewport:{width,height},reducedMotion:'reduce',isMobile:width<=600,hasTouch:width<=600,deviceScaleFactor:1});
  const page=await context.newPage();
  const errors=[];
  await page.addInitScript(()=>{window.__cspViolations=[];document.addEventListener('securitypolicyviolation',event=>window.__cspViolations.push({directive:event.effectiveDirective,blocked:event.blockedURI,disposition:event.disposition}));});
  page.on('pageerror',error=>errors.push(error.message));
  page.on('console',msg=>{if(/violates the following Content Security Policy|violates.*Content Security Policy directive|Refused to.*Content Security Policy/i.test(msg.text()))errors.push(msg.text());});
  page.on('response',response=>{if(response.url().startsWith(origin+'/')&&response.status()>=400)errors.push(response.status()+' '+response.url());});
  await page.route('**/*',route=>(route.request().url().startsWith(origin+'/')||/^(blob:|data:)/.test(route.request().url()))?route.continue():route.abort());
  try{await fn(page);assert.deepEqual(await page.evaluate(()=>window.__cspViolations||[]),[],'CSP violations');assert.deepEqual(errors,[]);}catch(error){
    fs.mkdirSync(path.join(root,'test-results'),{recursive:true});
    await page.screenshot({path:path.join(root,'test-results',new URL(origin).hostname+'-'+width+'-'+Date.now()+'.png'),fullPage:false,timeout:5000}).catch(()=>{});
    throw error;
  }finally{await context.close();}
}
async function visible(page,selector){await page.locator(selector).waitFor({state:'visible'});}
async function fit(page,selector){
  const box=await page.locator(selector).boundingBox();
  const viewport=page.viewportSize();
  assert.ok(box&&box.x>=-2&&box.x+box.width<=viewport.width+2,selector+' exceeds viewport: '+JSON.stringify(box));
}
async function openCart(page){
  const selector=await page.locator('#cartButton').isVisible()?'#cartButton':'#dockCart';
  await page.locator(selector).click();await visible(page,'#cartDialog');
}
async function amount(page,selector,expected){
  const value=(await page.locator(selector).innerText()).replace(/\s/g,'');
  assert.ok(value.includes(String(expected)+'₽'),selector+' expected '+expected+' but got '+value);
}
for(const [width,height] of [[320,720],[390,844],[768,1024],[1440,900]]){
  test('responsive storefront '+width+'px: navigation, calculator, cart and persistence',async()=>{
    await withPage(width,height,async page=>{
      await page.goto(origin+'/',{waitUntil:'load'});
      await visible(page,'#heroOrder');await fit(page,'#heroOrder');
      if(await page.locator('link[href="assets/fonts/inter-v21.css"]').count()){
        const loaded=await page.evaluate(async()=>{
          const faces=await document.fonts.load('400 16px Inter','ФотоКот ABC');
          await document.fonts.ready;
          return faces.length>=2&&faces.every(face=>face.status==='loaded');
        });
        assert.ok(loaded,'local Cyrillic and Latin Inter fonts did not load');
      }
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),'page has horizontal overflow');
      assert.ok(await page.locator('#heroImage').evaluate(img=>img.complete&&img.naturalWidth>0),'hero failed to load');
      const perf=await page.evaluate(()=>({
        hero:document.getElementById('heroImage').currentSrc,
        resources:performance.getEntriesByType('resource').map(r=>({name:new URL(r.name).pathname,bytes:r.encodedBodySize})),
        domReady:Math.round(performance.getEntriesByType('navigation')[0].domContentLoadedEventEnd)
      }));
      console.log('PERF '+width+'px '+JSON.stringify({hero:perf.hero,requests:perf.resources.length,encodedBytes:perf.resources.reduce((n,r)=>n+r.bytes,0),domReadyMs:perf.domReady}));
      if(!process.env.FOTOKOT_TEST_URL&&width<=760){
        assert.ok(perf.hero.endsWith('/fotokot-hero-mobile-family-test-dec2.webp'),'mobile hero not selected');
        assert.ok(!perf.resources.some(r=>/\/image-01(?:-850)?\.webp$/.test(r.name)),'unnecessary desktop hero request on mobile');
      }
      if(await page.locator('#menuButton').isVisible()){
        await page.locator('#menuButton').click();
        assert.equal(await page.locator('#menuButton').getAttribute('aria-expanded'),'true');
        await page.locator('#mobileNav a[href="#catalog"]').click();
        assert.equal(await page.locator('#menuButton').getAttribute('aria-expanded'),'false');
      }
      await page.locator('#sizeOrder').click();await visible(page,'#orderDialog');await fit(page,'#orderDialog');
      await page.locator('#orderProduct').selectOption('photo');
      await page.locator('#orderSize').selectOption('40×60');
      await page.locator('#qty').fill('0');assert.ok(await page.locator('#addCart').isDisabled());
      await page.locator('#qty').fill('2');
      await page.locator('#packaging').selectOption('yes');
      await page.locator('#orderComment').fill('private-test-note');
      await amount(page,'#estimate',5170);
      await page.locator('#addCart').click();await visible(page,'#cartDialog');await fit(page,'#cartDialog');
      await amount(page,'.cart-total',5170);
      assert.equal(await page.locator('.cartline').count(),1);
      await page.locator('.cartline').getByRole('button',{name:'Удалить',exact:true}).click();
      assert.equal(await page.locator('.cartline').count(),0);
      await page.locator('#undoRemove').click();await amount(page,'.cart-total',5170);
      assert.ok(!(await page.evaluate(()=>localStorage.getItem('fotokot-cart-v2'))).includes('private-test-note'));
      await page.reload({waitUntil:'load'});await openCart(page);await amount(page,'.cart-total',5170);
      page.once('dialog',dialog=>dialog.accept());
      await page.locator('#clearLocalCart').click();
      assert.equal(await page.locator('.cartline').count(),0);
      assert.equal(await page.evaluate(()=>localStorage.getItem('fotokot-cart-v2')),null);
    });
  });
}
test('product deep link opens selected calculator and rejects unavailable dimensions',async()=>{
  await withPage(390,844,async page=>{
    await page.goto(origin+'/index.html?order=photo&size='+encodeURIComponent('60×80'),{waitUntil:'load'});
    await visible(page,'#orderDialog');
    assert.equal(await page.locator('#orderSize').inputValue(),'60×80');
    await page.locator('#orderSize').selectOption('custom');
    await page.locator('#customWidth').fill('100');
    await page.locator('#customHeight').fill('120');
    assert.ok(await page.locator('#addCart').isDisabled());
    await page.locator('#customWidth').fill('42');await page.locator('#customHeight').fill('42');
    assert.ok(await page.locator('#addCart').isEnabled());
    assert.match(await page.locator('#estimate').innerText(),/По согласованию/);
  });
});

test('CSP, security headers and all nine product pages',async()=>{
  await withPage(390,844,async page=>{
    for(const name of ['','products/foto-na-holste.html','products/fotokollazh.html','products/holst-s-chasami.html','products/love-is.html','products/modulnye-kartiny.html','products/polaroid.html','products/restavratsiya-foto.html','products/sbornyy-portret.html','products/stilizovannyy-portret.html']){
      const response=await page.goto(origin+'/'+name,{waitUntil:'load'});
      assert.equal(response.status(),200,name);
      const headers=response.headers();
      const policy=headers['content-security-policy']||headers['content-security-policy-report-only'];
      assert.equal(policy,csp,name+' CSP mismatch');
      if(process.env.FOTOKOT_TEST_URL){
        assert.equal(headers['x-content-type-options'],'nosniff');
        assert.equal(headers['x-frame-options'],'DENY');
        assert.equal(headers['referrer-policy'],'strict-origin-when-cross-origin');
        assert.match(headers['strict-transport-security']||'',/max-age=\d+/);
        assert.match(headers['permissions-policy']||'',/camera=\(\)/);
      }
      assert.deepEqual(await page.evaluate(()=>window.__cspViolations||[]),[],name);
    }
  });
});
test('gallery, local photo preview and demo contact block under CSP',async()=>{
  await withPage(390,844,async page=>{
    await page.goto(origin+'/',{waitUntil:'load'});
    await page.locator('button[data-gallery="photo"]').first().click();
    await visible(page,'#galleryDialog');
    await page.waitForFunction(()=>{const img=document.querySelector('#galleryMain img');return img&&img.complete&&img.naturalWidth>0});
    await page.locator('#galleryNext').click();
    await page.waitForFunction(()=>{const img=document.querySelector('#galleryMain img');return img&&img.complete&&img.naturalWidth>0});
    await page.locator('#galleryZoom').click();await visible(page,'#galleryFull');
    await page.waitForFunction(()=>{const img=document.getElementById('galleryFullImage');return img.complete&&img.naturalWidth>0});
    await page.keyboard.press('Escape');await page.keyboard.press('Escape');
    await page.locator('#sizeOrder').click();await visible(page,'#orderDialog');
    await page.locator('#fileInput').setInputFiles(path.join(root,'assets/image-16.png'));
    await page.waitForFunction(()=>{const img=document.querySelector('#uploadPreview img');return img&&img.complete&&img.naturalWidth>0&&img.src.startsWith('blob:')});
    await page.keyboard.press('Escape');
    const dialog=page.waitForEvent('dialog');
    const click=page.locator('#feedbackCard a[href^="https://vk.ru/"]').click();
    const alert=await dialog;assert.match(alert.message(),/демонстрацион/);await alert.accept();await click;
  });
});
