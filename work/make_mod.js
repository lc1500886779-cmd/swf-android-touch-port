const fs=require('fs'), vm=require('vm');
const b64=fs.readFileSync('work/user_b64.txt','utf8').trim();
const store=new Map([['localhost/arcuz2_cn.swf/Arcuz',b64]]);
const ls={get length(){return store.size},key:i=>[...store.keys()][i]||null,getItem:k=>store.has(k)?store.get(k):null,setItem:(k,v)=>store.set(k,String(v)),removeItem:k=>store.delete(k)};
const sb={localStorage:ls,atob:s=>Buffer.from(s,'base64').toString('latin1'),btoa:s=>Buffer.from(s,'latin1').toString('base64'),document:{readyState:'loading',addEventListener(){}}};
sb.window=sb; vm.createContext(sb); vm.runInContext(fs.readFileSync('site/trainer.js','utf8'),sb);
const T=sb.__trainer, e=T.scanEntries().entries[0];
const o=JSON.parse(JSON.stringify(e.obj));
o.money=500000; o.level=50; o.strength=200; o.stamine=99; o.totalPage='5';
const out=T.encodeSave(e.bytes,e.layout,o);
// 前缀对比（只到长度字段之前）
const pre1=Buffer.from(e.bytes.slice(0,e.layout.dataLenPos)), pre2=Buffer.from(out.slice(0,T.parseSolLayout(out).dataLenPos));
console.log('长度字段前前缀一致:', Buffer.compare(pre1,pre2)===0);
fs.writeFileSync('work/mod_save_b64.txt', Buffer.from(out).toString('base64'));
const back=T.decodePayload(out,T.parseSolLayout(out));
console.log('mod ok money',back.obj.money,'level',back.obj.level,'strength',back.obj.strength,'stamine',back.obj.stamine,'totalPage',JSON.stringify(back.obj.totalPage),'bytes',out.length,'b64',fs.statSync('work/mod_save_b64.txt').size);
