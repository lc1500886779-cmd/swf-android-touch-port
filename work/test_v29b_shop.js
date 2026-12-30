const fs = require('fs');
(async () => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  let page = null;
  for (let i = 0; i < 40; i++) {
    try {
      const list = await (await fetch('http://127.0.0.1:9345/json')).json();
      page = list.find(t => t.type === 'page');
      if (page) break;
    } catch (e) {}
    await sleep(500);
  }
  if (!page) { console.log('NO PAGE'); process.exit(1); }
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let seq = 0; const pend = new Map(); const errs = [];
  await new Promise(r => ws.onopen = r);
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); }
    else if (m.method === 'Runtime.exceptionThrown') {
      errs.push('[EXC] ' + JSON.stringify(m.params.exceptionDetails).slice(0, 300));
    } else if (m.method === 'Runtime.consoleAPICalled' && (m.params.type === 'error' || m.params.type === 'warning')) {
      const t = m.params.args.map(a => a.value !== undefined ? a.value : (a.description || a.type)).join(' ');
      if (!/字体|font|Font/.test(t)) errs.push('[' + m.params.type + '] ' + t.slice(0, 300));
    }
  };
  const send = (method, params = {}) => new Promise(r => {
    const id = ++seq; pend.set(id, r); ws.send(JSON.stringify({ id, method, params }));
  });
  const ev = async expr => {
    const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true });
    return r.result && r.result.result ? r.result.result.value : null;
  };
  const click = async (x, y) => {
    await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none', buttons: 0 });
    await sleep(100);
    await send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', buttons: 1, clickCount: 1 });
    await sleep(90);
    await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', buttons: 0, clickCount: 1 });
    await sleep(250);
  };
  const shot = async name => {
    const s = await send('Page.captureScreenshot', { format: 'png' });
    fs.writeFileSync('work/' + name, Buffer.from(s.result.data, 'base64'));
    console.log('saved', name);
  };

  await send('Runtime.enable');
  await send('Page.enable');
  await send('Network.enable');
  await send('Network.setCacheDisabled', { cacheDisabled: true });
  await send('Emulation.setDeviceMetricsOverride', { width: 1000, height: 560, deviceScaleFactor: 1, mobile: false });

  await sleep(3000);
  const b64 = fs.readFileSync('work/user_b64_1224.txt', 'utf8').trim();
  await ev('localStorage.setItem("127.0.0.1/arcuz2_cn.swf/Arcuz",' + JSON.stringify(b64) + ');localStorage.setItem("localhost/arcuz2_cn.swf/Arcuz",' + JSON.stringify(b64) + ');1');
  await send('Page.reload');
  console.log('reloaded, waiting boot...');
  await sleep(12000);
  await click(287, 288); await sleep(900);
  await click(287, 288); await sleep(7000);
  await click(500, 300); await sleep(4000);
  await click(690, 509); await sleep(1000);
  await click(512, 186); await sleep(2500);
  await shot('_v29c_p0.png');

  // 点击「杂物」页签（屏幕约 367, 410）
  await click(397, 409); await sleep(1800);
  await shot('_v29c_p1.png');

  // 点击「装备」页签（屏幕约 299, 410）
  await click(309, 409); await sleep(1500);
  await shot('_v29c_back0.png');

  // 关闭商店（X 约 476, 428）
  await click(476, 428); await sleep(1500);
  await shot('_v29c_closed.png');

  console.log('ERRORS/WARNINGS(' + errs.length + '):');
  console.log(errs.slice(0, 20).join('\n'));
  ws.close(); process.exit(0);
})();
