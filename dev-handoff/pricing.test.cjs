/* Run with node dev-handoff/pricing.test.cjs from the repository root. */
const fs=require('node:fs'),assert=require('node:assert/strict'),vm=require('node:vm');
const context=vm.createContext({console});
vm.runInContext(fs.readFileSync('js/catalog-data.js','utf8')+'\n'+fs.readFileSync('js/pricing.js','utf8')+`
const results=[];
function check(name,actual,expected){results.push({name,actual,expected})}
const item=(size,qty,base=products.find(p=>p.id==='photo').prices[size])=>({id:'photo',size,qty,base,packCost:0});
check('single 40×60',totals([item('40×60',1)]).total,2422.5);
check('pair same format',totals([item('40×60',2)]).total,4590);
check('pair split rows',totals([item('40×60',1),item('40×60',1)]).total,4590);
check('mixed sizes',totals([item('40×60',1),item('50×70',1)]).total,5453);
check('three same format',totals([item('40×60',3)]).total,7012.5);
check('unknown price pending',totals([{id:'photo',size:'45×61',qty:1,base:null,custom:true}]).pending,1);
check('pack price',packPrice('30×40'),190);
check('oversize packaging',packPrice('80×100'),null);
check('cart restores catalogue price',restoreCart([{id:'photo',size:'40×60',qty:1,base:1}])[0].base,2550);
check('invalid cart quantity',restoreCart([{id:'photo',size:'40×60',qty:21}]).length,0);
check('invalid date',validCartDate('2026-02-30'),false);
check('cart draft omits photo and contacts',Object.keys(cartDraft([{id:'photo',file:'secret',phone:'secret'}])[0]).some(k=>['file','phone'].includes(k)),false);
globalThis.results=results;`,context);
for(const c of context.results){assert.equal(c.actual,c.expected,c.name);console.log('PASS',c.name)}
