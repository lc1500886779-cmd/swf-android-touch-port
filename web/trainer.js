/* 悬浮修改器 trainer v12
   存档：Ruffle 把 SharedObject(.sol) 以 base64 存进 localStorage。
   真实存档（用户 2026-12-22 导出，2252B base64）结构：
     SOL = 00 BF | u32(总长-6) | "TCSO" | 头 | AMF0 对象 {
              playerName: 串, saveData: 串(AMF 类型 0x02, u16 字节长, UTF-8) }
     saveData = LZW(标准 256 起始，无特殊码) 压缩的
                JSON.stringify(myData) + "%%%" + 各位数字之和
     LZW 输出每个码字一个 charCode，码值 >127 时按 UTF-8 存入 AMF 串。 */
(function () {
  'use strict';

  var FIELDS = [
    { key: 'money',   label: '金币',     max: 999999999 },
    { key: 'exp',     label: '经验',     max: 999999999999 },
    { key: 'level',   label: '等级',     max: 9999 },
    /* 真实存档核对（Player 脚本）：升级 CP+=5、AP+=1；力量/敏捷/体力/幸运加点都扣 CP，
       技能之书加 AP → CP=角色属性点，AP=技能点。之前标签写反，已对调。 */
    { key: 'CP',      label: '角色属性点', max: 99999 },
    { key: 'AP',      label: '技能点',   max: 99999 },
    { key: 'strength',label: '力量',     max: 99999 },
    { key: 'agility', label: '敏捷',     max: 99999 },
    { key: 'stamine', label: '体力',     max: 99999 },
    { key: 'luck',    label: '幸运',     max: 99999 },
    { key: 'totalPage', label: '背包页数', max: 99 }
  ];
  var BALL_KEY = 'arcuz2.trainer.ball';
  var BAK_PREFIX = 'arcuz2.trainer.bak.';
  var BAK_KEEP = 3;

  var ball = null, panel = null, rows = {}, statusEl = null, diagEl = null, dumpEl = null, expWrap = null;
  var current = null;

  /* ================= 字节/编码工具 ================= */
  function bytesFromLatin1(v) {
    var out = new Uint8Array(v.length);
    for (var i = 0; i < v.length; i++) out[i] = v.charCodeAt(i) & 0xFF;
    return out;
  }
  function latin1FromBytes(b) {
    var s = '';
    for (var i = 0; i < b.length; i++) s += String.fromCharCode(b[i]);
    return s;
  }
  function b64ToBytes(b64) {
    var bin = atob(b64.replace(/\s+/g, ''));
    return bytesFromLatin1(bin);
  }
  function bytesToB64(b) { return btoa(latin1FromBytes(b)); }
  function utf8Decode(b, start, len) {
    var s = '', i = start, end = Math.min(start + len, b.length);
    try {
      while (i < end) {
        var c = b[i++];
        if (c < 0x80) s += String.fromCharCode(c);
        else if (c < 0xE0) s += String.fromCharCode(((c & 0x1F) << 6) | (b[i++] & 0x3F));
        else if (c < 0xF0) s += String.fromCharCode(((c & 0x0F) << 12) | ((b[i++] & 0x3F) << 6) | (b[i++] & 0x3F));
        else {
          var cp = ((c & 0x07) << 18) | ((b[i++] & 0x3F) << 12) | ((b[i++] & 0x3F) << 6) | (b[i++] & 0x3F);
          cp -= 0x10000;
          s += String.fromCharCode(0xD800 + (cp >> 10), 0xDC00 + (cp & 0x3FF));
        }
      }
    } catch (e) {
      s = '';
      for (var k = start; k < end; k++) s += String.fromCharCode(b[k]);
    }
    return s;
  }
  function utf8Encode(str) {
    var out = [];
    for (var i = 0; i < str.length; i++) {
      var c = str.charCodeAt(i);
      if (c < 0x80) out.push(c);
      else if (c < 0x800) out.push(0xC0 | (c >> 6), 0x80 | (c & 63));
      else if (c < 0xD800 || c >= 0xE000) out.push(0xE0 | (c >> 12), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63));
      else {
        var cp = 0x10000 + ((c - 0xD800) << 10) + (str.charCodeAt(++i) - 0xDC00);
        out.push(0xF0 | (cp >> 18), 0x80 | ((cp >> 12) & 63), 0x80 | ((cp >> 6) & 63), 0x80 | (cp & 63));
      }
    }
    return out;
  }
  function indexOfBytes(hay, needle, from) {
    var nl = needle.length, hl = hay.length;
    for (var i = from || 0; i + nl <= hl; i++) {
      var ok = true;
      for (var j = 0; j < nl; j++) { if (hay[i + j] !== needle[j]) { ok = false; break; } }
      if (ok) return i;
    }
    return -1;
  }
  function hexHead(b, n) {
    var out = '';
    for (var i = 0; i < Math.min(b.length, n); i++) out += (b[i] < 16 ? '0' : '') + b[i].toString(16);
    return out;
  }

  /* ================= LZW（标准 LZW：0..255 单字符，新码从 256；无特殊码） ================= */
  function lzwCompress(s) {
    var dict = {}, code = 256, w = '', out = [];
    for (var i = 0; i < 256; i++) dict[String.fromCharCode(i)] = i;
    for (var p = 0; p < s.length; p++) {
      var c = s.charAt(p), wc = w + c;
      if (dict[wc] !== undefined) { w = wc; }
      else {
        out.push(String.fromCharCode(dict[w]));
        dict[wc] = code++;
        w = c;
      }
    }
    if (w !== '') out.push(String.fromCharCode(dict[w]));
    return out.join('');
  }
  function lzwDecompress(s) {
    var dict = {}, code = 256, prev = null, out = '';
    for (var i = 0; i < 256; i++) dict[i] = String.fromCharCode(i);
    for (var p = 0; p < s.length; p++) {
      var c = s.charCodeAt(p), entry;
      if (dict[c] !== undefined) entry = dict[c];
      else if (prev !== null && c === code) entry = prev + prev.charAt(0);
      else throw new Error('LZW 码字越界 c=' + c + ' code=' + code + ' @' + p);
      out += entry;
      if (prev !== null) dict[code++] = prev + entry.charAt(0);
      prev = entry;
    }
    return out;
  }

  /* 校验和：对 JSON 文本每个字符取整数（数字字符为数值，其余为 0）求和，同游戏 ObjToString */
  function checksumOf(s) {
    var sum = 0;
    for (var i = 0; i < s.length; i++) {
      var c = s.charAt(i);
      var v = parseInt(c, 10);
      if (!isNaN(v)) sum += v;
    }
    return String(sum);
  }

  /* ================= SOL 结构定位 ================= */
  /* 找 AMF0 对象里的存档串属性：
     真实存档： 00 08 "saveData" 02 <u16 字节长> <UTF-8 串>
     兜底旧名： 00 04 "data"     02 <u16 字节长> ...
     只认属性名头 + 0x02 + 长度落在文件内的位置。 */
  function parseSolLayout(bytes) {
    var names = [
      [0x00, 0x08, 0x73, 0x61, 0x76, 0x65, 0x44, 0x61, 0x74, 0x61], // saveData
      [0x00, 0x04, 0x64, 0x61, 0x74, 0x61]                          // data
    ];
    for (var n = 0; n < names.length; n++) {
      var head = names[n], pat = head.concat([0x02]);
      var from = 0, idx;
      while ((idx = indexOfBytes(bytes, pat, from)) >= 0) {
        from = idx + 1;
        var lenPos = idx + head.length + 1;  // 0x02 之后
        var len = ((bytes[lenPos] << 8) | bytes[lenPos + 1]) & 0xFFFF;
        var start = lenPos + 2;
        if (len < 16 || start + len > bytes.length) continue;
        var t = indexOfBytes(bytes, [0x54, 0x43, 0x53, 0x4F], 0);
        return { tcso: t, totalLenFieldPos: t >= 4 ? t - 4 : -1,
                 dataTagPos: idx + head.length, dataLenPos: lenPos,
                 dataStart: start, dataLen: len };
      }
    }
    return null;
  }

  /* 解压出明文 JSON 并解析 */
  function decodePayload(bytes, layout) {
    var payload = bytes.subarray(layout.dataStart, layout.dataStart + layout.dataLen);
    var comp = utf8Decode(payload, 0, payload.length);
    var plain = lzwDecompress(comp);
    var k = plain.lastIndexOf('%%%');
    if (k < 0) throw new Error('解压结果缺 %%% 分隔：' + plain.slice(0, 40).replace(/\s/g, ' '));
    var json = plain.slice(0, k), chk = plain.slice(k + 3);
    var expect = checksumOf(json);
    if (chk !== expect) throw new Error('校验和不符：档内=' + chk + ' 计算=' + expect);
    var obj = JSON.parse(json);
    return { json: json, obj: obj };
  }

  /* 游戏自带的 JSON.stringify 会把非 ASCII 字符转成 \uXXXX（json.js 惯例）。
     压缩器的字典只认 0..255 的字符，所以字符串必须是纯 ASCII。 */
  function stringifyForGame(obj) {
    var t = JSON.stringify(obj);
    var out = '';
    for (var i = 0; i < t.length; i++) {
      var c = t.charCodeAt(i);
      if (c > 0x7E || c < 0x20) {
        var h = c.toString(16);
        while (h.length < 4) h = '0' + h;
        out += '\\u' + h;
      } else {
        out += t.charAt(i);
      }
    }
    return out;
  }

  /* 把修改后的对象重新编码成 SOL 字节 */
  function encodeSave(bytes, layout, obj) {
    var json = stringifyForGame(obj);
    var plain = json + '%%%' + checksumOf(json);
    var comp = lzwCompress(plain);
    var payload = utf8Encode(comp);
    if (payload.length > 65535) throw new Error('压缩后字符串过长 ' + payload.length);
    var prefix = bytes.subarray(0, layout.dataTagPos);   // 截止到 0x02(string 标记) 之前
    var suffix = bytes.subarray(layout.dataStart + layout.dataLen);
    var out = new Uint8Array(prefix.length + 3 + payload.length + suffix.length);
    var off = 0;
    out.set(prefix, off); off += prefix.length;
    out[off++] = 0x02;
    out[off++] = (payload.length >> 8) & 0xFF;
    out[off++] = payload.length & 0xFF;
    out.set(payload, off); off += payload.length;
    out.set(suffix, off);
    var t = indexOfBytes(out, [0x54, 0x43, 0x53, 0x4F], 0);
    if (t >= 4) {
      var dv = new DataView(out.buffer);
      /* 真实存档实测（Ruffle flash_lso 写出的 Arcuz.sol，49 字节）：u32 字段 = 43 = 总长 - 6，
         即 00 BF + u32 之后的字节数；v9 误写成 out.length，已改。 */
      dv.setUint32(t - 4, out.length - 6, false);
    }
    return out;
  }

  /* ================= 存档扫描 ================= */
  function decodeCandidates(v) {
    var out = [];
    if (typeof v !== 'string' || v.length < 24) return out;
    var head = v.slice(0, 200).replace(/\s+$/, '');
    if (/^[A-Za-z0-9+/]+={0,2}$/.test(head) && head.length > 12) {
      try { out.push({ bytes: b64ToBytes(v), enc: 'b64' }); } catch (e) {}
    }
    try { out.push({ bytes: bytesFromLatin1(v), enc: 'latin1' }); } catch (e) {}
    var m = v.match(/[A-Za-z0-9+/]{60,}={0,2}/g);
    if (m) {
      for (var i = 0; i < m.length && i < 4; i++) {
        try { out.push({ bytes: b64ToBytes(m[i]), enc: 'b64', jsonB64: m[i] }); } catch (e) {}
      }
    }
    return out;
  }

  function scanEntries() {
    var out = [], skipped = [];
    try {
      for (var i = 0; i < localStorage.length; i++) {
        var k = localStorage.key(i);
        if (!k || k.indexOf('arcuz2.trainer') === 0 || k.indexOf('arcuz2.pad') === 0) continue;
        var raw = localStorage.getItem(k) || '';
        var cands = decodeCandidates(raw);
        var got = false, note = '';
        for (var c = 0; c < cands.length && !got; c++) {
          var cd = cands[c];
          var layout = parseSolLayout(cd.bytes);
          if (!layout) { if (!note) note = '非 SOL 或找不到 data 字段(' + cd.enc + ')'; continue; }
          try {
            var dec = decodePayload(cd.bytes, layout);
            out.push({
              key: k, enc: cd.enc, jsonB64: cd.jsonB64, bytes: cd.bytes,
              layout: layout, obj: dec.obj, jsonLen: dec.json.length
            });
            got = true;
          } catch (e) {
            note = '解压失败：' + (e && e.message ? e.message : e);
          }
        }
        if (!got) skipped.push(k.slice(0, 24) + '(' + raw.length + 'B) ' + note);
      }
    } catch (e) {}
    return { entries: out, skipped: skipped };
  }

  /* ================= UI ================= */
  function ensureDom() {
    if (ball) return;
    ball = document.createElement('div');
    ball.id = 'trainer-ball';
    ball.textContent = '改';
    document.body.appendChild(ball);
    var saved = null;
    try { saved = JSON.parse(localStorage.getItem(BALL_KEY) || 'null'); } catch (e) {}
    if (saved && saved.x && saved.y) {
      ball.style.left = saved.x + 'px';
      ball.style.top = saved.y + 'px';
    } else {
      ball.style.right = '14px';
      ball.style.top = '42%';
    }

    panel = document.createElement('div');
    panel.id = 'trainer-panel';
    panel.innerHTML =
      '<div id="tr-head"><span>修改器</span><button id="tr-close">收起</button></div>' +
      '<div id="tr-status"></div>' +
      '<div id="tr-diag"></div>' +
      '<div id="tr-rows"></div>' +
      '<div id="tr-dump"></div>' +
      '<div id="tr-btns">' +
      '<button id="tr-read">读取</button>' +
      '<button id="tr-write">写入</button>' +
      '<button id="tr-restore">还原备份</button>' +
      '<button id="tr-export">导出存档</button>' +
      '</div>';
    document.body.appendChild(panel);
    statusEl = document.getElementById('tr-status');
    diagEl = document.getElementById('tr-diag');
    dumpEl = document.getElementById('tr-dump');
    dumpEl.style.cssText = 'max-height:118px;overflow:auto;font-size:11px;line-height:1.55;' +
      'white-space:pre-wrap;word-break:break-all;color:#8fa0b5;' +
      'border-top:1px solid rgba(255,255,255,.12);margin-top:6px;padding-top:5px;display:none;';
    var rowsBox = document.getElementById('tr-rows');
    FIELDS.forEach(function (f) {
      var row = document.createElement('div');
      row.className = 'tr-row';
      row.innerHTML =
        '<label>' + f.label + '</label>' +
        '<span class="tr-cur">-</span>' +
        '<input type="number" min="0" max="' + f.max + '" placeholder="新值" data-key="' + f.key + '">';
      rowsBox.appendChild(row);
      rows[f.key] = { cur: row.querySelector('.tr-cur'), input: row.querySelector('input'), def: f };
    });

    document.getElementById('tr-close').addEventListener('click', function () {
      panel.classList.remove('open');
    });
    document.getElementById('tr-read').addEventListener('click', doRead);
    document.getElementById('tr-write').addEventListener('click', doWrite);
    document.getElementById('tr-restore').addEventListener('click', doRestore);
    document.getElementById('tr-export').addEventListener('click', openExport);
    ball.addEventListener('click', function () {
      panel.classList.toggle('open');
      if (panel.classList.contains('open')) doRead();
    });

    var drag = null;
    ball.addEventListener('pointerdown', function (ev) {
      var r = ball.getBoundingClientRect();
      drag = { dx: ev.clientX - r.left, dy: ev.clientY - r.top, moved: false, sx: ev.clientX, sy: ev.clientY };
      ev.preventDefault();
    });
    document.addEventListener('pointermove', function (ev) {
      if (!drag) return;
      if (!drag.moved && Math.abs(ev.clientX - drag.sx) + Math.abs(ev.clientY - drag.sy) < 6) return;
      drag.moved = true;
      var x = Math.max(4, Math.min(window.innerWidth - 60, ev.clientX - drag.dx));
      var y = Math.max(4, Math.min(window.innerHeight - 60, ev.clientY - drag.dy));
      ball.style.right = 'auto';
      ball.style.left = x + 'px';
      ball.style.top = y + 'px';
    }, { passive: true });
    document.addEventListener('pointerup', function () {
      if (!drag) return;
      if (drag.moved) {
        try {
          localStorage.setItem(BALL_KEY, JSON.stringify({
            x: parseInt(ball.style.left, 10) || 4,
            y: parseInt(ball.style.top, 10) || 4
          }));
        } catch (e) {}
      } else {
        panel.classList.toggle('open');
        if (panel.classList.contains('open')) doRead();
      }
      drag = null;
    });

    /* ---- 导出存档弹层 ---- */
    expWrap = document.createElement('div');
    expWrap.id = 'tr-export-layer';
    expWrap.innerHTML =
      '<div class="trx-box">' +
      '<div class="trx-title">导出存档</div>' +
      '<div class="trx-info" id="trx-info"></div>' +
      '<textarea id="trx-text" readonly spellcheck="false"></textarea>' +
      '<div class="trx-btns">' +
      '<button id="trx-copy">复制全部</button>' +
      '<button id="trx-close" class="ghost">关闭</button>' +
      '</div>' +
      '<div class="trx-msg" id="trx-msg"></div>' +
      '</div>';
    document.body.appendChild(expWrap);
    document.getElementById('trx-close').addEventListener('click', function () {
      expWrap.classList.remove('show');
    });
    document.getElementById('trx-copy').addEventListener('click', function () {
      var ta = document.getElementById('trx-text');
      var msg = document.getElementById('trx-msg');
      copyText(ta.value, function (ok) {
        msg.textContent = ok
          ? '已复制到剪贴板。直接粘贴发给我就行。'
          : '自动复制没成功：请长按上面文本框 → 全选 → 复制。';
        msg.className = 'trx-msg ' + (ok ? 'ok' : 'bad');
      });
    });
  }

  /* ================= 导出存档 ================= */
  /* 导出内容 = 应用 WebView localStorage 的全量原始键值（去掉修改器自己的备份/球位置），
     不做任何解码，原样 base64；对方拿到后可直接用同套解码逻辑读。 */
  function buildExport() {
    var keysObj = {}, list = [];
    try {
      for (var i = 0; i < localStorage.length; i++) {
        var k = localStorage.key(i);
        if (!k) continue;
        if (k.indexOf(BAK_PREFIX) === 0) continue;
        if (k === BALL_KEY) continue;
        var raw = localStorage.getItem(k);
        if (raw === null) continue;
        keysObj[k] = raw;
        list.push(k + '（' + raw.length + ' 字符）');
      }
    } catch (e) {}
    var payload = {
      app: 'arcuz2', at: new Date().toISOString(),
      origin: (typeof location !== 'undefined' ? location.origin : ''),
      keys: keysObj
    };
    return {
      text: JSON.stringify(payload),
      pretty: JSON.stringify(payload, null, 1),
      list: list
    };
  }
  function openExport() {
    var r = buildExport();
    var info = document.getElementById('trx-info');
    info.innerHTML = '';
    var loc = document.createElement('div');
    loc.textContent = '存档位置：本应用私有目录的 WebView localStorage（com.arcuz2.mobile / app_webview/Local Storage，普通文件管理器看不到），共 ' +
      r.list.length + ' 个键：';
    info.appendChild(loc);
    var ul = document.createElement('div');
    ul.className = 'trx-keys';
    ul.textContent = r.list.join('\n');
    info.appendChild(ul);
    var ta = document.getElementById('trx-text');
    ta.value = r.pretty;
    document.getElementById('trx-msg').textContent = '';
    document.getElementById('trx-msg').className = 'trx-msg';
    expWrap.classList.add('show');
  }
  function copyText(text, cb) {
    function fallback() {
      var ta = document.getElementById('trx-text');
      var ok = false;
      try {
        ta.focus();
        ta.select();
        ta.setSelectionRange(0, ta.value.length);
        ok = document.execCommand('copy');
      } catch (e) { ok = false; }
      cb(!!ok);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { cb(true); }, fallback);
    } else fallback();
  }

  function setStatus(msg, bad) {
    statusEl.textContent = msg;
    statusEl.className = bad ? 'bad' : '';
  }
  function setDiag(x) { diagEl.textContent = Array.isArray(x) ? x.join('　') : String(x); }
  function setDump(text) {
    if (!dumpEl) return;
    dumpEl.textContent = text || '';
    dumpEl.style.display = text ? 'block' : 'none';
  }

  function valOf(obj, key) {
    if (!obj || obj[key] === undefined || obj[key] === null) return null;
    var v = Number(obj[key]);
    return isFinite(v) ? v : null;
  }

  function doRead(silent) {
    var res = scanEntries();
    var entries = res.entries;
    if (!entries.length) {
      var keys = [];
      try {
        for (var j = 0; j < localStorage.length; j++) {
          var k = localStorage.key(j);
          if (k && k.indexOf('arcuz2.') !== 0) keys.push(k.slice(0, 24));
        }
      } catch (e) {}
      if (silent !== true) setStatus('没读到存档。localStorage 共 ' + localStorage.length + ' 键，非面板键：' +
        (keys.length ? keys.join(' / ') : '（无）'), true);
      setDiag(res.skipped.length ? '未识别：' + res.skipped.join('；') : '没有可识别的值');
      var dl0 = [];
      if (res.skipped.length) { dl0.push('—— 未识别 ——'); res.skipped.forEach(function (x) { dl0.push(x); }); }
      setDump(dl0.join('\n'));
      current = null;
      return;
    }
    entries.sort(function (a, b) {
      var ma = valOf(a.obj, 'money') !== null ? 1 : 0, mb = valOf(b.obj, 'money') !== null ? 1 : 0;
      if (ma !== mb) return mb - ma;
      var pa = /\.swf\//.test(a.key) ? 1 : 0, pb = /\.swf\//.test(b.key) ? 1 : 0;
      return pb - pa;
    });
    current = entries[0];
    var miss = [], got = [];
    FIELDS.forEach(function (f) {
      var v = valOf(current.obj, f.key);
      if (v !== null) {
        var txt = String(Math.round(v * 100) / 100);
        rows[f.key].cur.textContent = txt;
        rows[f.key].input.placeholder = txt;
        got.push(f.label + '=' + txt);
      } else {
        rows[f.key].cur.textContent = '-';
        miss.push(f.label);
      }
    });
    if (silent !== true) setStatus('已读到：' + current.key + '（' + current.enc + '，' +
      got.length + '/' + FIELDS.length + ' 项' +
      (miss.length ? '；缺：' + miss.join('、') : '') + '）');
    setDiag('命中：' + got.join(' ') + (res.skipped.length ? '｜未识别：' + res.skipped.join('；') : ''));

    var dl = [];
    dl.push('—— 各键 ——');
    entries.forEach(function (e) {
      var ks = Object.keys(e.obj);
      dl.push(e.key + ' [' + e.enc + '] 字段 ' + ks.length + ': ' + ks.slice(0, 14).join(','));
    });
    if (res.skipped.length) {
      dl.push('—— 未识别 ——');
      res.skipped.forEach(function (x) { dl.push(x); });
    }
    dl.push('—— 选中存档字段（' + current.key + '）——');
    var obj = current.obj, names = Object.keys(obj);
    for (var n = 0; n < names.length && n < 80; n++) {
      var vv = obj[names[n]];
      if (typeof vv === 'object' && vv !== null) {
        dl.push(names[n] + ' = ' + (Array.isArray(vv) ? ('[数组 ' + vv.length + ']') : '{对象}'));
      } else {
        dl.push(names[n] + ' = ' + String(vv).slice(0, 40));
      }
    }
    setDump(dl.join('\n'));
  }

  function doWrite() {
    if (!current) { setStatus('先点读取', true); return; }
    var updates = [];
    for (var k in rows) {
      var r = rows[k];
      var raw = r.input.value.trim();
      if (raw === '') continue;
      var n = Number(raw);
      if (!isFinite(n) || n < 0 || n > r.def.max) {
        setStatus(r.def.label + ' 只能填 0 到 ' + r.def.max, true);
        return;
      }
      if (valOf(current.obj, r.def.key) === null) {
        setStatus(r.def.label + ' 不在存档字段里（看下方字段清单）', true);
        return;
      }
      updates.push({ field: r.def.key, value: n, label: r.def.label, old: r.cur.textContent });
    }
    if (!updates.length) { setStatus('没有填任何新值', true); return; }

    /* 先备份原始 localStorage 值 */
    var originalRaw;
    try {
      originalRaw = localStorage.getItem(current.key);
      var ts = new Date().toISOString().replace(/[:.]/g, '-');
      localStorage.setItem(BAK_PREFIX + ts, JSON.stringify({ key: current.key, raw: originalRaw }));
      var baks = listBackups();
      while (baks.length > BAK_KEEP) localStorage.removeItem(baks.shift());
    } catch (e) {}

    /* 在对象副本上改值 → 重新编码 */
    var newBytes;
    try {
      var obj2 = JSON.parse(JSON.stringify(current.obj));
      updates.forEach(function (u) {
        /* 保持字段原类型：如 totalPage 在真实存档里是字符串 "2"，写数字会变类型 */
        obj2[u.field] = (typeof current.obj[u.field] === 'string') ? String(u.value) : u.value;
      });
      newBytes = encodeSave(current.bytes, current.layout, obj2);
      /* 自检：重新解码，确认字段改对了、结构仍可读 */
      var chk = decodePayload(newBytes, parseSolLayout(newBytes));
      updates.forEach(function (u) {
        if (Math.round(Number(chk.obj[u.field]) * 100) / 100 !== Math.round(u.value * 100) / 100) {
          throw new Error('自检失败：' + u.field + ' 回读=' + chk.obj[u.field]);
        }
      });
    } catch (e) {
      setStatus('写入构造失败：' + (e && e.message ? e.message : e), true);
      return;
    }
    var newRaw;
    try {
      newRaw = current.enc === 'latin1' ? latin1FromBytes(newBytes) : bytesToB64(newBytes);
      localStorage.setItem(current.key, newRaw);
    } catch (e) {
      setStatus('写入失败：' + (e && e.message ? e.message : e), true);
      return;
    }
    var done = updates.map(function (u) { return u.label + ' ' + u.old + '→' + u.value; }).join('，');
    doRead(true);
    setStatus('已写入：' + done + '。回游戏读档生效');
  }

  function listBackups() {
    var out = [];
    try {
      for (var i = 0; i < localStorage.length; i++) {
        var k = localStorage.key(i);
        if (k && k.indexOf(BAK_PREFIX) === 0) out.push(k);
      }
    } catch (e) {}
    return out.sort();
  }
  function doRestore() {
    var baks = listBackups();
    if (!baks.length) { setStatus('没有备份', true); return; }
    var last = baks[baks.length - 1];
    var rec;
    try { rec = JSON.parse(localStorage.getItem(last)); } catch (e) {}
    if (!rec || !rec.raw || !rec.key) { setStatus('备份损坏', true); return; }
    try { localStorage.setItem(rec.key, rec.raw); } catch (e) {
      setStatus('还原失败：' + e.message, true); return;
    }
    localStorage.removeItem(last);
    doRead(true);
    setStatus('已还原最近一次修改前的存档');
  }

  window.__trainer = {
    scanEntries: scanEntries, FIELDS: FIELDS,
    lzwCompress: lzwCompress, lzwDecompress: lzwDecompress, checksumOf: checksumOf,
    parseSolLayout: parseSolLayout, decodePayload: decodePayload, encodeSave: encodeSave,
    bytesToB64: bytesToB64, b64ToBytes: b64ToBytes,
    buildExport: buildExport,
    open: function () { ensureDom(); panel.classList.add('open'); doRead(); }
  };

  function init() { ensureDom(); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
