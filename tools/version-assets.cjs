const fs=require('node:fs');
const path=require('node:path');
const crypto=require('node:crypto');
const root=path.resolve(__dirname,'..');
// Git blob fingerprint (identical to the repository blob ID).
function version(file){
  const bytes=fs.readFileSync(path.join(root,file));
  return crypto.createHash('sha1').update('blob '+bytes.length+'\0').update(bytes).digest('hex').slice(0,16);
}
function updateHome(html){
  return html.replace(/((?:src|href)=")((?:js\/[^"?]+\.js|site\.css))(?:\?[^"]*)?"/g,(_,prefix,file)=>prefix+file+'?v='+version(file)+'"');
}
module.exports={version,updateHome};
if(require.main===module){
  const file=path.join(root,'index.html');
  const html=fs.readFileSync(file,'utf8');
  fs.writeFileSync(file,updateHome(html));
  console.log('Updated homepage cache keys');
}
