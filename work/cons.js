// 捕获页面 console 输出
const PORT=process.env.CDP_PORT||9340;
(async()=>{
 const list=await (await fetch(`http://localhost:${PORT}/json`)).json();
 const page=list.find(t=>t.type==='page');
 const ws=new WebSocket(page.webSocketDebuggerUrl);
 let seq=0; const pend=new Map();
 await new Promise(r=>ws.onopen=r);
 ws.onmessage=e=>{const m=JSON.parse(e.data);
   if(m.id&&pend.has(m.id)){pend.get(m.id)(m.result);pend.delete(m.id);}
   else if(m.method==='Runtime.consoleAPICalled'){
     const args=(m.params.args||[]).map(a=>a.value!==undefined?a.value:(a.description||a.type));
     console.log('[console.'+m.params.type+']',args.join(' '));
   } else if(m.method==='Runtime.exceptionThrown'){
     console.log('[exception]', m.params.exceptionDetails && (m.params.exceptionDetails.text+' '+(m.params.exceptionDetails.exception&&m.params.exceptionDetails.exception.description||'')));
   }
 };
 const send=(method,params={})=>new Promise(r=>{const id=++seq;pend.set(id,r);ws.send(JSON.stringify({id,method,params}));});
 await send('Runtime.enable');
 await send('Page.enable');
 await send('Page.reload');
 const ms=parseInt(process.argv[2]||'6000',10);
 setTimeout(()=>{ws.close();process.exit(0);}, ms);
})();
