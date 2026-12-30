(async()=>{
 const port=process.env.CDP_PORT||9338;
 const list=await (await fetch(`http://localhost:${port}/json`)).json();
 const page=list.find(t=>t.type==='page');
 const ws=new WebSocket(page.webSocketDebuggerUrl);
 let seq=0; const pend=new Map();
 await new Promise(r=>ws.onopen=r);
 ws.onmessage=e=>{const m=JSON.parse(e.data); if(m.id&&pend.has(m.id)){pend.get(m.id)(m.result);pend.delete(m.id);}};
 const send=(method,params={})=>new Promise(r=>{const id=++seq;pend.set(id,r);ws.send(JSON.stringify({id,method,params}));});
 const x=+process.argv[2], y=+process.argv[3];
 const sleep=ms=>new Promise(r=>setTimeout(r,ms));
 await send('Input.dispatchMouseEvent',{type:'mouseMoved',x,y,button:'none',buttons:0});
 await sleep(120);
 for(let i=1;i<=2;i++){
   await send('Input.dispatchMouseEvent',{type:'mousePressed',x,y,button:'left',buttons:1,clickCount:i});
   await sleep(60);
   await send('Input.dispatchMouseEvent',{type:'mouseReleased',x,y,button:'left',buttons:0,clickCount:i});
   await sleep(80);
 }
 console.log('dblclicked',x,y); ws.close();
})();
