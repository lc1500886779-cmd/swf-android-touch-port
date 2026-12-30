const fs = require('fs');
(async () => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const list = await (await fetch('http://127.0.0.1:9345/json')).json();
  const page = list.find(t => t.type === 'page');
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let seq = 0; const pend = new Map();
  await new Promise(r => ws.onopen = r);
  ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); } };
  const send = (method, params = {}) => new Promise(r => { const id = ++seq; pend.set(id, r); ws.send(JSON.stringify({ id, method, params })); });
  const click = async (x, y) => {
    await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none', buttons: 0 }); await sleep(80);
    await send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', buttons: 1, clickCount: 1 }); await sleep(60);
    await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', buttons: 0, clickCount: 1 }); await sleep(150);
  };
  const move = async (x, y) => { await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none', buttons: 0 }); };
  const shot = async name => { const s = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync('work/' + name, Buffer.from(s.result.data, 'base64')); console.log('saved', name); };

  // 当前状态：左店已关、右背包开着。关掉右背包（X 约 516,428），再开菜单->装备商店
  await click(516, 428); await sleep(800);
  await click(690, 509); await sleep(900);
  await click(512, 186); await sleep(2000);
  await click(397, 409); await sleep(1500); // 杂物页
  await move(292, 68); await sleep(1200);   // 悬停第1格药水
  await shot('_v29c_hover.png');
  // 双击购买第1格药水
  await click(292, 68);
  await send('Input.dispatchMouseEvent', { type: 'mousePressed', x: 292, y: 68, button: 'left', buttons: 1, clickCount: 2 }); await sleep(60);
  await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: 292, y: 68, button: 'left', buttons: 0, clickCount: 2 }); await sleep(300);
  await move(560, 350); await sleep(800);
  await shot('_v29c_buy.png');
  ws.close(); process.exit(0);
})();
