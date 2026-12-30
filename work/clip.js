const fs=require('fs');
(async()=>{
 const port=process.env.CDP_PORT||9338;
 const list=await (await fetch(`http://localhost:${port}/json`)).json();
 const page=list.find(t=>t.type==='page');
 const ws=new WebSocket(page.webSocketDebuggerUrl);
 let seq=0; const pend=new Map();
 await new Promise(r=>ws.onopen=r);
 ws.onmessage=e=>{const m=JSON.parse(e.data); if(m.id&&pend.has(m.id)){pend.get(m.id)(m.result);pend.delete(m.id);}};
 const send=(method,params={})=>new Promise(r=>{const id=++seq;pend.set(id,r);ws.send(JSON.stringify({id,method,params}));});
 const [x,y,w,h,sc,out]=process.argv.slice(2);
 const r=await send('Page.captureScreenshot',{format:'png',clip:{x:+x,y:+y,width:+w,height:+h,scale:+sc}});
 fs.writeFileSync(out,Buffer.from(r.data,'base64'));
 console.log('saved',out); ws.close();
})();
