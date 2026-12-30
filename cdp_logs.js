const PORT = process.env.CDP_PORT || 9222;
const HOST = 'localhost';

async function main() {
  const r = await fetch(`http://${HOST}:${PORT}/json`);
  const list = await r.json();
  const page = list.filter(t => t.type === 'page')[0];
  if (!page) throw new Error('no page');

  const ws = new WebSocket(page.webSocketDebuggerUrl);
  const events = [];
  let seq = 0;
  const pending = new Map();

  await new Promise((res, rej) => {
    ws.onopen = res;
    ws.onerror = rej;
  });

  function send(method, params = {}) {
    return new Promise((ok, no) => {
      const id = ++seq;
      pending.set(id, { ok, no });
      ws.send(JSON.stringify({ id, method, params }));
    });
  }
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id).ok(m.result); pending.delete(m.id); }
    else events.push(m);
  };

  await send('Runtime.enable');
  await send('Log.enable');
  await send('Page.enable');
  await send('Page.reload', { ignoreCache: false });
  await new Promise(r => setTimeout(r, 18000));

  const keep = events.filter(e => ['Log.entryAdded', 'Runtime.consoleAPICalled', 'Runtime.exceptionThrown', 'Log.entryAdded'].includes(e.method));
  for (const e of keep) {
    if (e.method === 'Log.entryAdded') {
      console.log('[' + e.params.entry.level + ']', String(e.params.entry.text).slice(0, 300));
    } else if (e.method === 'Runtime.consoleAPICalled') {
      console.log('[' + e.params.type + ']', e.params.args.map(a => a.value !== undefined ? a.value : (a.description || a.type)).join(' ').slice(0, 300));
    } else {
      const d = e.params.exceptionDetails;
      console.log('[exception]', (d.exception && (d.exception.description || d.exception.value)) || d.text);
    }
  }
  if (!keep.length) console.log('(no console output captured)');
  ws.close();
}
main().catch(e => { console.error('ERR', e.message); process.exit(1); });
