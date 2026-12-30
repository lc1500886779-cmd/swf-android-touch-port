// 通过 Chrome DevTools Protocol 控制页面：不需要窗口在前台，截图和输入都可靠
const fs = require('fs');

const PORT = process.env.CDP_PORT || 9222;
const HOST = 'localhost';

async function getPage() {
  const r = await fetch(`http://${HOST}:${PORT}/json`);
  const list = await r.json();
  const page = list.filter(t => t.type === 'page')[0];
  if (!page) throw new Error('no page target');
  return page;
}

function connect(wsUrl) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(wsUrl);
    let seq = 0;
    const pending = new Map();
    const events = [];
    ws.onopen = () => resolve({
      send(method, params = {}) {
        return new Promise((ok, no) => {
          const id = ++seq;
          pending.set(id, { ok, no });
          ws.send(JSON.stringify({ id, method, params }));
        });
      },
      events,
      close() { ws.close(); },
    });
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.id && pending.has(m.id)) {
        const p = pending.get(m.id);
        pending.delete(m.id);
        if (m.error) p.no(new Error(JSON.stringify(m.error)));
        else p.ok(m.result);
      } else if (m.method) {
        events.push(m);
      }
    };
    ws.onerror = (e) => reject(new Error('ws error'));
  });
}

async function main() {
  const [cmd, ...args] = process.argv.slice(2);
  const page = await getPage();
  const c = await connect(page.webSocketDebuggerUrl);

  try {
    if (cmd === 'eval') {
      const r = await c.send('Runtime.evaluate', {
        expression: args.join(' '),
        returnByValue: true,
        awaitPromise: true,
      });
      console.log(JSON.stringify(r.result && r.result.value !== undefined ? r.result.value : r, null, 2));
    } else if (cmd === 'viewport') {
      const w = parseInt(args[0] || '844', 10);
      const h = parseInt(args[1] || '390', 10);
      const dsf = parseFloat(args[2] || '2');
      const mobile = (args[3] || '1') !== '0';
      await c.send('Emulation.setDeviceMetricsOverride', {
        width: w, height: h, deviceScaleFactor: dsf, mobile,
        screenOrientation: { type: w > h ? 'landscapePrimary' : 'portraitPrimary', angle: w > h ? 90 : 0 },
      });
      await c.send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
      console.log('viewport', w + 'x' + h, 'dsf', dsf, 'mobile', mobile);
    } else if (cmd === 'resetview') {
      await c.send('Emulation.clearDeviceMetricsOverride');
      await c.send('Emulation.setTouchEmulationEnabled', { enabled: false });
      console.log('viewport override cleared');
    } else if (cmd === 'touch') {
      // touch <x> <y> [ms] —— 模拟手指按下并保持
      const x = parseFloat(args[0]);
      const y = parseFloat(args[1]);
      const ms = parseInt(args[2] || '150', 10);
      await c.send('Input.dispatchTouchEvent', {
        type: 'touchStart',
        touchPoints: [{ x, y, id: 1, radiusX: 6, radiusY: 6, force: 1 }],
      });
      await new Promise(r => setTimeout(r, ms));
      await c.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
      console.log('touched', x, y, ms + 'ms');
    } else if (cmd === 'front') {
      // 页面在后台时 Ruffle 会停渲染，截图全黑、加载几乎不动。提到前台再测。
      await c.send('Page.bringToFront');
      console.log('brought to front');
    } else if (cmd === 'move') {
      const x = parseFloat(args[0]), y = parseFloat(args[1]);
      await c.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none', buttons: 0 });
      console.log('moved', x, y);
    } else if (cmd === 'shot') {
      const r = await c.send('Page.captureScreenshot', { format: 'png' });
      fs.writeFileSync(args[0], Buffer.from(r.data, 'base64'));
      console.log('saved', args[0]);
    } else if (cmd === 'click') {
      const x = parseFloat(args[0]);
      const y = parseFloat(args[1]);
      await c.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none', buttons: 0 });
      await new Promise(r => setTimeout(r, 120));
      await c.send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', buttons: 1, clickCount: 1 });
      await new Promise(r => setTimeout(r, 110));
      await c.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', buttons: 0, clickCount: 1 });
      console.log('clicked', x, y);
    } else if (cmd === 'drag') {
      const x1 = parseFloat(args[0]), y1 = parseFloat(args[1]);
      const x2 = parseFloat(args[2]), y2 = parseFloat(args[3]);
      const steps = parseInt(args[4] || '6', 10);
      await c.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: x1, y: y1, button: 'none', buttons: 0 });
      await new Promise(r => setTimeout(r, 80));
      await c.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: x1, y: y1, button: 'left', buttons: 1, clickCount: 1 });
      for (let i = 1; i <= steps; i++) {
        await c.send('Input.dispatchMouseEvent', {
          type: 'mouseMoved',
          x: x1 + (x2 - x1) * i / steps,
          y: y1 + (y2 - y1) * i / steps,
          button: 'left', buttons: 1,
        });
        await new Promise(r => setTimeout(r, 60));
      }
      await new Promise(r => setTimeout(r, 300));
      await c.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: x2, y: y2, button: 'left', buttons: 0, clickCount: 1 });
      console.log('dragged', x1, y1, '->', x2, y2);
    } else if (cmd === 'type') {
      await c.send('Input.insertText', { text: args.join(' ') });
      console.log('typed', args.join(' '));
    } else if (cmd === 'key') {
      const KEYS = {
        Enter: { key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, nativeVirtualKeyCode: 13, text: '\r' },
        Space: { key: ' ', code: 'Space', windowsVirtualKeyCode: 32, nativeVirtualKeyCode: 32, text: ' ' },
        KeyJ: { key: 'j', code: 'KeyJ', windowsVirtualKeyCode: 74, nativeVirtualKeyCode: 74, text: 'j' },
        KeyK: { key: 'k', code: 'KeyK', windowsVirtualKeyCode: 75, nativeVirtualKeyCode: 75, text: 'k' },
        Escape: { key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 },
        ArrowLeft: { key: 'ArrowLeft', code: 'ArrowLeft', windowsVirtualKeyCode: 37, nativeVirtualKeyCode: 37 },
        ArrowUp: { key: 'ArrowUp', code: 'ArrowUp', windowsVirtualKeyCode: 38, nativeVirtualKeyCode: 38 },
        ArrowRight: { key: 'ArrowRight', code: 'ArrowRight', windowsVirtualKeyCode: 39, nativeVirtualKeyCode: 39 },
        ArrowDown: { key: 'ArrowDown', code: 'ArrowDown', windowsVirtualKeyCode: 40, nativeVirtualKeyCode: 40 },
      };
      const k = KEYS[args[0]];
      if (!k) throw new Error('unknown key ' + args[0]);
      const holdMs = parseInt(args[1] || '80', 10);
      await c.send('Input.dispatchKeyEvent', { type: k.text ? 'keyDown' : 'rawKeyDown', ...k });
      await new Promise(r => setTimeout(r, holdMs));
      await c.send('Input.dispatchKeyEvent', {
        type: 'keyUp', key: k.key, code: k.code,
        windowsVirtualKeyCode: k.windowsVirtualKeyCode, nativeVirtualKeyCode: k.nativeVirtualKeyCode,
      });
      console.log('key', args[0], 'held', holdMs, 'ms');
    } else if (cmd === 'hold') {
      // hold <key> <ms>  —— 长按，用于移动
      const KEYS = {
        ArrowLeft: { key: 'ArrowLeft', code: 'ArrowLeft', windowsVirtualKeyCode: 37, nativeVirtualKeyCode: 37 },
        ArrowUp: { key: 'ArrowUp', code: 'ArrowUp', windowsVirtualKeyCode: 38, nativeVirtualKeyCode: 38 },
        ArrowRight: { key: 'ArrowRight', code: 'ArrowRight', windowsVirtualKeyCode: 39, nativeVirtualKeyCode: 39 },
        ArrowDown: { key: 'ArrowDown', code: 'ArrowDown', windowsVirtualKeyCode: 40, nativeVirtualKeyCode: 40 },
      };
      const k = KEYS[args[0]];
      if (!k) throw new Error('unknown key ' + args[0]);
      await c.send('Input.dispatchKeyEvent', { type: 'rawKeyDown', ...k });
      await new Promise(r => setTimeout(r, parseInt(args[1] || '600', 10)));
      await c.send('Input.dispatchKeyEvent', { type: 'keyUp', ...k });
      console.log('held', args[0]);
    } else {
      console.log('commands: eval <js> | shot <file> | click <x> <y> | type <text> | key Enter');
    }
  } finally {
    c.close();
  }
}

main().catch(e => { console.error('ERR', e.message); process.exit(1); });
