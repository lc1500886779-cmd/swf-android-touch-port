const fs=require('fs');
(async()=>{
  const sleep=ms=>new Promise(r=>setTimeout(r,ms));
  const list=await (await fetch('http://127.0.0.1:9345/json')).json();
  const page=list.find(t=>t.type==='page');
  const ws=new WebSocket(page.webSocketDebuggerUrl);
  let seq=0; const pend=new Map(); const errs=[];
  await new Promise(r=>ws.onopen=r);
  ws.onmessage=e=>{const m=JSON.parse(e.data); if(m.id&&pend.has(m.id)){pend.get(m.id)(m);pend.delete(m.id);}
    else if(m.method==='Runtime.exceptionThrown') errs.push('[EXC] '+m.params.exceptionDetails.text);
    else if(m.method==='Runtime.consoleAPICalled'&&(m.params.type==='error'||m.params.type==='warning')) errs.push('['+m.params.type+'] '+m.params.args.map(a=>a.value??a.description??a.type).join(' ').slice(0,200));};
  const send=(method,params={})=>new Promise(r=>{const id=++seq;pend.set(id,r);ws.send(JSON.stringify({id,method,params}));});
  const click=async(x,y)=>{await send('Input.dispatchMouseEvent',{type:'mouseMoved',x,y,button:'none',buttons:0});await sleep(80);
    await send('Input.dispatchMouseEvent',{type:'mousePressed',x,y,button:'left',buttons:1,clickCount:1});await sleep(60);
    await send('Input.dispatchMouseEvent',{type:'mouseReleased',x,y,button:'left',buttons:0,clickCount:1});await sleep(200);};
  const shot=async n=>{const s=await send('Page.captureScreenshot',{format:'png'});fs.writeFileSync('work/'+n,Buffer.from(s.result.data,'base64'));console.log('saved',n);};
  await send('Runtime.enable');
  await click(612,510); await sleep(1500);
  await shot('_v30_map_open.png');
  await click(612,510); await sleep(1000);
  await shot('_v30_map_toggle2.png');
  console.log('errors',errs.length,errs.slice(0,8).join(' | '));
  ws.close(); process.exit(0);
})();
