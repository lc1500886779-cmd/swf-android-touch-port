// 用用户真机导出的存档做真实读写验证（不碰 DOM，只调 trainer.js 的纯函数）
const fs = require('fs'), vm = require('vm');
const store = new Map();
store.set('localhost/arcuz2_cn.swf/Arcuz', process.argv[2] || fs.readFileSync('work/user_b64.txt', 'utf8').trim());
store.set('arcuz2.pad.v3', '[{"id":"stick"}]');
const ls = { get length() { return store.size; }, key: i => [...store.keys()][i] || null,
  getItem: k => store.has(k) ? store.get(k) : null, setItem: (k, v) => store.set(k, String(v)),
  removeItem: k => store.delete(k) };
const sb = { localStorage: ls, atob: s => Buffer.from(s, 'base64').toString('latin1'),
  btoa: s => Buffer.from(s, 'latin1').toString('base64'), console,
  document: { readyState: 'loading', addEventListener() {} } };
sb.window = sb; vm.createContext(sb);
vm.runInContext(fs.readFileSync('site/trainer.js', 'utf8'), sb);
const T = sb.__trainer;

const scan = T.scanEntries();
console.log('scan entries =', scan.entries.length, 'skipped =', JSON.stringify(scan.skipped));
const e = scan.entries.find(x => /Arcuz$/.test(x.key));
if (!e) { console.log('FAIL: 找不到 Arcuz 档'); process.exit(1); }
console.log('enc =', e.enc, 'jsonLen =', e.jsonLen, '字段数 =', Object.keys(e.obj).length);
const show = k => console.log('   ', k, '=', JSON.stringify(e.obj[k]), '(' + typeof e.obj[k] + ')');
['money','level','exp','CP','AP','strength','agility','stamine','luck','totalPage','playerName','chapter','totalPlayTime'].forEach(show);
console.log('缺字段:', T.FIELDS.filter(f => e.obj[f.key] === undefined).map(f => f.label + ':' + f.key).join(',') || '无');

// 模拟写入：金币 500000 / 等级 50 / 力量 200 / 体力 99 / 背包页数 5
const obj2 = JSON.parse(JSON.stringify(e.obj));
const changes = { money: 500000, level: 50, strength: 200, stamine: 99, totalPage: 5 };
for (const k in changes) obj2[k] = typeof e.obj[k] === 'string' ? String(changes[k]) : changes[k];
const out = T.encodeSave(e.bytes, e.layout, obj2);
console.log('\n重编码: 原', e.bytes.length, 'B → 新', out.length, 'B');
const hdrLen = Buffer.from(out.buffer).readUInt32BE(2);
console.log('头 u32 =', hdrLen, '  文件长-6 =', out.length - 6, hdrLen === out.length - 6 ? 'OK' : 'FAIL');
const lay2 = T.parseSolLayout(out);
console.log('重定位 saveData: len =', lay2 && lay2.dataLen, ' start =', lay2 && lay2.dataStart);
const dec = T.decodePayload(out, lay2);
console.log('回读 字段数 =', Object.keys(dec.obj).length);
let bad = 0;
for (const k of Object.keys(dec.obj)) {
  const exp = k in changes ? (typeof e.obj[k] === 'string' ? String(changes[k]) : changes[k]) : e.obj[k];
  if (JSON.stringify(dec.obj[k]) !== JSON.stringify(exp)) { bad++; console.log('  MISMATCH', k, dec.obj[k], '!=', exp); }
}
console.log('其余字段逐项比对: 不一致', bad, '个');
console.log('类型检查 totalPage:', typeof dec.obj.totalPage, JSON.stringify(dec.obj.totalPage));
console.log('prefix 保留 playerName=亚伦:', Buffer.from(out.slice(0, lay2.dataStart)).includes(Buffer.from('e4ba9ae4bca6','hex')) ? 'OK' : 'FAIL');
console.log('尾部字节:', Buffer.from(out.slice(lay2.dataStart + lay2.dataLen)).toString('hex'), '(原档尾部:', Buffer.from(e.bytes.slice(e.layout.dataStart + e.layout.dataLen)).toString('hex') + ')');
// 与原档逐字节比较前缀
const pre = Buffer.from(e.bytes.slice(0, e.layout.dataStart));
console.log('payload 之前前缀完全一致:', Buffer.compare(pre, Buffer.from(out.slice(0, lay2.dataStart))) === 0 ? 'OK' : 'FAIL');
// 再读回 base64 是否还能被 scanEntries 认出（走完整 localStorage 写回路径）
const b64 = Buffer.from(out).toString('base64');
store.set(e.key, b64);
const scan2 = T.scanEntries();
console.log('\n写回 localStorage 后再次 scanEntries:', scan2.entries.length, 'entries, money =', scan2.entries[0] && scan2.entries[0].obj.money);
