const fs=require('fs'), vm=require('vm');
const b64=fs.readFileSync('work/user_b64.txt','utf8').trim();
const store=new Map([['localhost/arcuz2_cn.swf/Arcuz',b64]]);
const ls={get length(){return store.size},key:i=>[...store.keys()][i]||null,getItem:k=>store.has(k)?store.get(k):null,setItem:(k,v)=>store.set(k,String(v)),removeItem:k=>store.delete(k)};
const sb={localStorage:ls,atob:s=>Buffer.from(s,'base64').toString('latin1'),btoa:s=>Buffer.from(s,'latin1').toString('base64'),document:{readyState:'loading',addEventListener(){}}};
sb.window=sb; vm.createContext(sb); vm.runInContext(fs.readFileSync('site/trainer.js','utf8'),sb);
const T=sb.__trainer;
const e=T.scanEntries().entries[0];
const o=JSON.parse(JSON.stringify(e.obj));
const inv=o.inventoryList, N=o.inventoryListN;
// 槽位 2 放一个神灯
inv[2]=["mE","mE",1,"c"]; N[2]=1;
const out=T.encodeSave(e.bytes,e.layout,o);
const back=T.decodePayload(out,T.parseSolLayout(out));
console.log('verify slot2=',JSON.stringify(back.obj.inventoryList[2]),'N2=',back.obj.inventoryListN[2],'money',back.obj.money,'level',back.obj.level);
fs.writeFileSync('work/lamp_b64.txt', Buffer.from(out).toString('base64'));
console.log('written lamp_b64', Buffer.from(out).toString('base64').length);
