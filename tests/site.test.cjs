const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const read = name => fs.readFileSync(path.join(root, name), 'utf8');
const html = read('index.html');
const scripts = [...html.matchAll(/<script\b[^>]*\bsrc="([^"]+)"[^>]*>/g)].map(([, src]) => src.split(/[?#]/, 1)[0]);
const context = vm.createContext({});
for (const name of ['js/catalog-data.js','js/pricing.js']) new vm.Script(read(name), {filename:name}).runInContext(context);
const run = expression => vm.runInContext(expression, context);
const data = JSON.parse(run('JSON.stringify({products,assets,modularRows})'));

test('HTML loads components in dependency order; scripts parse', () => {
  assert.deepEqual(scripts, ['js/catalog-data.js','js/pricing.js','js/storefront.js','js/hero.js','js/page-features.js','js/interactions.js']);
  for (const name of scripts) new vm.Script(read(name), {filename:name});
  assert.ok(fs.existsSync(path.join(root,'site.css')));
  assert.equal((html.match(/<style\b/g)||[]).length,0);
});
test('product catalogue, markup, gallery assets and links agree', () => {
  assert.equal(new Set(data.products.map(p=>p.id)).size, data.products.length);
  const cards=[...html.matchAll(/data-product="([^"]+)"/g)].map(m=>m[1]);
  assert.deepEqual(cards,data.products.map(p=>p.id));
  const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]);
  assert.equal(new Set(ids).size,ids.length,'duplicate DOM IDs');
  for(const m of html.matchAll(/href="#([^"]+)"/g)) assert.ok(ids.includes(m[1]),'Missing anchor '+m[1]);
  for(const p of data.products) {
    assert.ok(p.photos.length>0);
    for(const n of [p.img,...p.photos]) {
      assert.ok(data.assets[n], 'Missing asset mapping '+n);
      assert.ok(fs.existsSync(path.join(root,data.assets[n])), 'Missing asset '+data.assets[n]);
    }
    for(const value of Object.values(p.prices)) assert.ok(Number.isFinite(value)&&value>0);
  }
  for(const m of html.matchAll(/data-(?:gallery|order)="([^"]+)"/g)) assert.ok(cards.includes(m[1]),'Unknown product '+m[1]);
});
test('all standard formats and 1/2/3/4/20-item quantities', () => {
  let count=0;
  for(const p of data.products) {
    const sizes=p.id==='modular'?data.modularRows.map(r=>[r[1],r[2]]):Object.entries(p.prices);
    for(const [size,base] of sizes) for(const qty of [1,2,3,4,20]) {
      const actual=run('discountRows('+JSON.stringify([{id:p.id,size,qty,base,packCost:0,custom:false}])+')[0].total');
      const expected=p.id==='photo'?base*qty-base*(Math.floor(qty/2)*2*.1+(qty%2)*.05):base*qty;
      assert.ok(Math.abs(actual-expected)<.001,p.id+' '+size+' × '+qty);count++;
    }
  }
  assert.ok(count>=385);
});
test('packaging, mixed cart and custom prices', () => {
  assert.equal(run('assemblyFee(1)'),1000);
  assert.equal(run('assemblyFee(3)'),1400);
  assert.equal(run('packPrice("30×40")'),190);
  assert.equal(run('packPrice("40×60")'),290);
  assert.equal(run('packPrice("60×80")'),350);
  assert.equal(run('packPrice("100×100")'),null);
  const mixed=[{id:"photo",size:"40×60",qty:1,base:2550,packCost:290},{id:"photo",size:"40×60",qty:1,base:2550,packCost:0},{id:"photo",size:"50×70",qty:1,base:3190,packCost:0},{id:"photo",size:"42×42",qty:1,base:null,packCost:290,custom:true}];
  const result=JSON.parse(run('JSON.stringify(totals('+JSON.stringify(mixed)+'))'));
  assert.equal(result.total,8200.5);
  assert.equal(result.discount,669.5);
  assert.equal(result.pending,1);
  assert.equal(result.knownPackaging,290);
});
test('minimum catalogue prices match product data', () => {
  for(const p of data.products) {
    const min=p.id==='modular'?Math.min(...data.modularRows.map(r=>r[2])):Math.min(...Object.values(p.prices))+(p.id==='assembly'?1000:0);
    const result=run('catalogPrice(products.find(p=>p.id==='+JSON.stringify(p.id)+'))').replace(/\s/g,'');
    assert.equal(result,'от'+String(min)+'₽');
  }
});

test('SEO pages are generated from the current catalogue and remain noindex', () => {
  const build = require('../tools/build-product-pages.cjs');
  const model = run('({products,assets,modularVariants,assemblyFee})');
  const base = 'https://fotokotprint.ru/';
  const expected = build(model, html, base);
  const pages = Object.keys(expected).filter(name=>name.startsWith('products/'));
  assert.equal(pages.length,data.products.length);
  const titles=new Set(), canonicals=new Set();
  assert.match(html,/name="robots" content="noindex, nofollow"/);
  for(const [name,body] of Object.entries(expected)) assert.equal(read(name),body,'Regenerate pages after changing the catalogue: '+name);
  for(const name of pages){
    const body=read(name);
    assert.match(body,/name="robots" content="noindex, nofollow"/);
    assert.equal((body.match(/<h1>/g)||[]).length,1);
    const title=body.match(/<title>([^<]+)<\/title>/)[1], canonical=body.match(/rel="canonical" href="([^"]+)"/)[1];
    assert.equal(canonical,base+name);
    assert.ok(!titles.has(title));titles.add(title);assert.ok(!canonicals.has(canonical));canonicals.add(canonical);
    assert.ok(html.includes('href="'+name+'"'),'Missing homepage product link '+name);
    JSON.parse(body.match(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/)[1]);
    for(const m of body.matchAll(/(?:href|src)="([^"]+)"/g)){
      const href=m[1];if(/^https?:|^#/.test(href))continue;
      const relative=href.split(/[?#]/)[0];if(!relative)continue;
      assert.ok(fs.existsSync(path.resolve(root,path.dirname(name),relative)),'Missing linked file '+relative);
    }
  }
  assert.equal((read('sitemap.xml').match(/<loc>/g)||[]).length,pages.length+1);
});

test('prelaunch mode remains demo and feedback is explicit',()=>{assert.match(html,/<html lang="ru" data-site-mode="demo">/);assert.match(html,/id="feedbackCard"/);assert.doesNotMatch(html,/<form\b|formspree\.io/i);assert.match(html,/id="clearLocalCart"/);assert.match(read('js/page-features.js'),/siteMode==="demo"/);assert.match(read('js/storefront.js'),/localStorage.removeItem\('fotokot-cart-v2'\)/)});


test('production domain metadata and demo crawl policy agree', () => {
  const base = 'https://fotokotprint.ru/';
  assert.ok(html.includes('rel="canonical" href="'+base+'"'));
  assert.ok(html.includes('property="og:url" content="'+base+'"'));
  assert.doesNotMatch(html,/zaymozay-sys\.github\.io\/fotokot-site/);
  assert.equal(read('robots.txt').trim(),'User-agent: *\\nDisallow: /'.replace(/\\n/g,'\n'));
  for (const [,loc] of read('sitemap.xml').matchAll(/<loc>([^<]+)<\/loc>/g)) assert.ok(loc.startsWith(base));
});
