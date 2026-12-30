/* Arcuz 2 手机按键层
 * 功能：自定义按键 / 拖动定位 / 绑定任意键 / 本地保存
 * 关键：Ruffle 只在「认为自己有焦点」时才接收键盘输入，
 *      所以第一次按键前先补一个 pointerdown。
 */
(function () {
  'use strict';

  var STORAGE_KEY = 'arcuz2.pad.v3';
  var BASE_SHORT_SIDE = 400; // 按键尺寸以此为基准缩放
  var player = null;

  /* ---------- 可绑定的键 ---------- */
  var KEYDEF = {
    ArrowUp:    { key: 'ArrowUp',    code: 'ArrowUp',    num: 38, label: '上' },
    ArrowDown:  { key: 'ArrowDown',  code: 'ArrowDown',  num: 40, label: '下' },
    ArrowLeft:  { key: 'ArrowLeft',  code: 'ArrowLeft',  num: 37, label: '左' },
    ArrowRight: { key: 'ArrowRight', code: 'ArrowRight', num: 39, label: '右' },
    Space:      { key: ' ',          code: 'Space',      num: 32, label: '空格' },
    Enter:      { key: 'Enter',      code: 'Enter',      num: 13, label: '回车' },
    Escape:     { key: 'Escape',     code: 'Escape',     num: 27, label: 'Esc' }
  };
  '0123456789'.split('').forEach(function (d) {
    KEYDEF['Digit' + d] = { key: d, code: 'Digit' + d, num: d.charCodeAt(0), label: d };
  });
  'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('').forEach(function (ch) {
    KEYDEF['Key' + ch] = { key: ch.toLowerCase(), code: 'Key' + ch, num: ch.charCodeAt(0), label: ch };
  });

  var KEY_ORDER = ['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Space', 'Enter', 'Escape']
    .concat('0123456789'.split('').map(function (d) { return 'Digit' + d; }))
    .concat('ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('').map(function (c) { return 'Key' + c; }));

  /* ---------- 默认布局 ----------
     游戏内提示：WASD 移动，空格对话/调查，J 攻击，K 跳跃。
     方向键同时发「方向键 + WASD」两份，无论游戏认哪套都能走。 */
  function defaultLayout() {
    return [
      { id: 'stick',   type: 'stick',                 x: 13,   y: 66, size: 132 },
      { id: 'a-atk',   codes: ['KeyJ'],               x: 84,   y: 58, size: 64, name: '攻击' },
      { id: 'a-jmp',   codes: ['KeyK'],               x: 95,   y: 73, size: 64, name: '跳跃' },
      { id: 'a-ok',    codes: ['Space'],              x: 77,   y: 79, size: 56, name: '对话' }
    ];
  }

  /* 十字键版本，设置里可以换回来 */
  function dpadLayout() {
    return [
      { id: 'd-up',    codes: ['ArrowUp', 'KeyW'],    x: 12,   y: 57, size: 58 },
      { id: 'd-left',  codes: ['ArrowLeft', 'KeyA'],  x: 7.6,  y: 67, size: 58 },
      { id: 'd-right', codes: ['ArrowRight', 'KeyD'], x: 16.4, y: 67, size: 58 },
      { id: 'd-down',  codes: ['ArrowDown', 'KeyS'],  x: 12,   y: 77, size: 58 },
      { id: 'a-atk',   codes: ['KeyJ'],               x: 84,   y: 58, size: 64, name: '攻击' },
      { id: 'a-jmp',   codes: ['KeyK'],               x: 95,   y: 73, size: 64, name: '跳跃' },
      { id: 'a-ok',    codes: ['Space'],              x: 77,   y: 79, size: 56, name: '对话' }
    ];
  }

  /* ---------- 完整布局 ----------
     游戏键位：摇杆/WASD 移动，J 攻击/确定，K 跳跃/取消，空格 对话/拾取，
     U I O L 技能，1 2 3 道具，C 角色，V 技能表，B 背包，N 任务，M 地图，逗号 菜单。
     方向默认摇杆；切换完整布局时保留当前「摇杆 / 十字键」的选择。 */
  function fullLayout() {
    return [
      { id: 'stick',   type: 'stick',                x: 13,   y: 66, size: 132 },

      { id: 'f-j',     codes: ['KeyJ'],               x: 84, y: 60, size: 64, name: '攻击' },
      { id: 'f-k',     codes: ['KeyK'],               x: 94, y: 76, size: 58, name: '跳跃' },
      { id: 'f-sp',    codes: ['Space'],              x: 77, y: 79, size: 52, name: '对话' },

      { id: 'f-u',     codes: ['KeyU'], x: 79, y: 37, size: 44, name: 'U' },
      { id: 'f-i',     codes: ['KeyI'], x: 88, y: 33, size: 44, name: 'I' },
      { id: 'f-o',     codes: ['KeyO'], x: 96, y: 38, size: 44, name: 'O' },
      { id: 'f-l',     codes: ['KeyL'], x: 96, y: 55, size: 44, name: 'L' },

      { id: 'f-1',     codes: ['Digit1'], x: 31, y: 9, size: 38, name: '1' },
      { id: 'f-b',     codes: ['KeyB'],   x: 39, y: 9, size: 38, name: '背包' },
      { id: 'f-c',     codes: ['KeyC'],   x: 47, y: 9, size: 38, name: '角色' },
      { id: 'f-v',     codes: ['KeyV'],   x: 55, y: 9, size: 38, name: '技能' },
      { id: 'f-n',     codes: ['KeyN'],   x: 63, y: 9, size: 38, name: '任务' },
      { id: 'f-m',     codes: ['KeyM'],   x: 71, y: 9, size: 38, name: '地图' }
    ];
  }

  function codesOf(cfg) {
    if (Array.isArray(cfg.codes) && cfg.codes.length) return cfg.codes;
    return cfg.code ? [cfg.code] : [];
  }

  /* ---------- 状态 ---------- */
  var layout = load();
  var editing = false;
  var held = {};        // code -> 按下计数（同一键可被多个按钮绑）
  var activePointers = {};  // pointerId -> 配置，用来兜底释放
  var edittingBtn = null;
  var scale = 1;

  /* ---------- 存档 ---------- */
  function load() {
    try {
      var raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return defaultLayout();
      var arr = JSON.parse(raw);
      if (!Array.isArray(arr) || !arr.length) return defaultLayout();
      return arr.filter(function (b) {
        return b && (b.type === 'stick' || codesOf(b).length);
      });
    } catch (e) {
      return defaultLayout();
    }
  }
  function save() {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(layout)); } catch (e) {}
  }

  /* ---------- 按键注入 ---------- */
  function getCanvas() {
    try {
      return player && player.shadowRoot ? player.shadowRoot.querySelector('canvas') : null;
    } catch (e) {
      return null;
    }
  }

  /* ---------- 舞台焦点 ----------
     Ruffle 不认 activeElement，它靠「有没有 pointerdown 落在舞台上」来判定是否接收键盘。
     虚拟按键在舞台外面，所以按完动作键，Ruffle 就认为你点了外面，键盘从此不响应 ——
     现象就是方向键突然失灵，点一下游戏画面才恢复。
     解法：每次按键前检查舞台焦点，丢了就补一次按下（坐标放左上角，避开游戏里可点的东西）。 */
  var stageFocused = false;

  document.addEventListener('pointerdown', function (ev) {
    if (!ev.isTrusted) return;  // 忽略我们自己补发的事件
    try {
      stageFocused = !!(player && player.contains(ev.target));
    } catch (e) {
      stageFocused = false;
    }
  }, true);

  function ensureFocus() {
    if (!player) return;

    var cv = getCanvas();
    if (cv && !cv.hasAttribute('tabindex')) cv.setAttribute('tabindex', '-1');
    if (!player.hasAttribute('tabindex')) player.setAttribute('tabindex', '-1');
    // DOM 焦点虽然 Ruffle 不看，但能顺手挡掉浏览器的一些默认行为
    try { if (cv) cv.focus({ preventScroll: true }); } catch (e) {}
    try { player.focus({ preventScroll: true }); } catch (e) {}

    if (stageFocused) return;
    stageFocused = true;

    // 合成事件要落在画布自身可见范围内（原来固定视口 2,2，画布居中时会落在画布外，
    // Ruffle 收不到），并且优先派给 shadowRoot 里的 canvas —— 它才是真正的监听目标。
    var r = cv ? cv.getBoundingClientRect() : null;
    var x = r && r.width ? r.left + 2 : 2;
    var y = r && r.height ? r.top + 2 : 2;
    var opts = {
      pointerId: 998, pointerType: 'touch', isPrimary: true,
      clientX: x, clientY: y, bubbles: true, cancelable: true, composed: true
    };
    function tap(target) {
      function fix(e) {
        try {
          Object.defineProperty(e, 'offsetX', { value: 2, configurable: true });
          Object.defineProperty(e, 'offsetY', { value: 2, configurable: true });
        } catch (err) {}
        return e;
      }
      try {
        target.dispatchEvent(fix(new PointerEvent('pointerdown', Object.assign({ buttons: 1 }, opts))));
        target.dispatchEvent(fix(new PointerEvent('pointerup', Object.assign({ buttons: 0 }, opts))));
      } catch (e) {}
    }
    if (cv) tap(cv);
    tap(player);
  }

  function fire(type, def) {
    var e;
    try {
      e = new KeyboardEvent(type, {
        key: def.key, code: def.code, bubbles: true, cancelable: true, composed: true
      });
    } catch (err) {
      e = document.createEvent('Event');
      e.initEvent(type, true, true);
    }
    try {
      Object.defineProperty(e, 'keyCode', { get: function () { return def.num; } });
      Object.defineProperty(e, 'which', { get: function () { return def.num; } });
    } catch (err) {}
    player.dispatchEvent(e);
  }

  function press(cfg) {
    if (!player) return;
    var codes = codesOf(cfg);
    if (!codes.length) return;
    ensureFocus();
    codes.forEach(function (code) {
      var def = KEYDEF[code];
      if (!def) return;
      if (!held[code]) {
        held[code] = 0;
        fire('keydown', def);
      }
      held[code]++;
    });
  }

  function release(cfg) {
    if (!player) return;
    codesOf(cfg).forEach(function (code) {
      var def = KEYDEF[code];
      if (!def) return;
      if (!held[code]) return;
      held[code]--;
      if (held[code] <= 0) {
        held[code] = 0;
        fire('keyup', def);
      }
    });
  }

  /* ---------- 摇杆 ----------
     摇杆只是输入方式的差别，输出仍然是那四个方向键。
     推到左上就同时压住「上」和「左」，游戏自己会走斜线。
     方向键同时发 Arrow 和 WASD 两套，游戏认哪套都行。 */
  var DIR_CODES = {
    ArrowUp:    ['ArrowUp', 'KeyW'],
    ArrowDown:  ['ArrowDown', 'KeyS'],
    ArrowLeft:  ['ArrowLeft', 'KeyA'],
    ArrowRight: ['ArrowRight', 'KeyD']
  };
  var DIR_CFG = {
    ArrowUp:    { codes: DIR_CODES.ArrowUp },
    ArrowDown:  { codes: DIR_CODES.ArrowDown },
    ArrowLeft:  { codes: DIR_CODES.ArrowLeft },
    ArrowRight: { codes: DIR_CODES.ArrowRight }
  };
  var stickActive = {};       // 当前被摇杆压住的方向
  var STICK_DEAD = 0.34;      // 死区：推得不够远不算方向

  function setStickDir(dirs) {
    Object.keys(stickActive).forEach(function (code) {
      if (dirs.indexOf(code) < 0) {
        delete stickActive[code];
        release(DIR_CFG[code]);
      }
    });
    dirs.forEach(function (code) {
      if (!stickActive[code]) {
        stickActive[code] = true;
        press(DIR_CFG[code]);
      }
    });
  }

  function applyVector(v) {
    if (!v) { setStickDir([]); return; }
    var dirs = [];
    if (v.x > STICK_DEAD) dirs.push('ArrowRight');
    else if (v.x < -STICK_DEAD) dirs.push('ArrowLeft');
    if (v.y > STICK_DEAD) dirs.push('ArrowDown');
    else if (v.y < -STICK_DEAD) dirs.push('ArrowUp');
    setStickDir(dirs);
  }

  function destroySticks() {
    setStickDir([]);
    Object.keys(activePointers).forEach(function (id) { delete activePointers[id]; });
  }

  function createStick(cfg) {
    var zone = document.createElement('div');
    zone.className = 'stick-zone';
    var px = Math.round((cfg.size || 132) * scale);
    zone.style.width = px + 'px';
    zone.style.height = px + 'px';
    zone.style.left = cfg.x + '%';
    zone.style.top = cfg.y + '%';

    var knob = document.createElement('div');
    knob.className = 'stick-knob';
    var knobPx = Math.round(px * 0.42);
    knob.style.width = knobPx + 'px';
    knob.style.height = knobPx + 'px';
    zone.appendChild(knob);
    layer.appendChild(zone);

    if (editing) {
      zone.classList.add('editing');
      zone.addEventListener('pointerdown', function (ev) {
        ev.preventDefault();
        ev.stopPropagation();
        startDrag(ev, zone, cfg);
      });
      return;
    }

    var activeId = null;

    function center() {
      var r = zone.getBoundingClientRect();
      return { x: r.left + r.width / 2, y: r.top + r.height / 2, rad: r.width / 2 };
    }

    function update(ev) {
      var c = center();
      var dx = (ev.clientX - c.x) / c.rad;
      var dy = (ev.clientY - c.y) / c.rad;
      var len = Math.sqrt(dx * dx + dy * dy);
      if (len > 1) { dx /= len; dy /= len; len = 1; }

      // 杆头跟着手指走，但不许超出底盘
      var travel = c.rad - knobPx / 2 - 2;
      knob.style.transform = 'translate(-50%, -50%) translate(' +
        Math.round(dx * travel) + 'px,' + Math.round(dy * travel) + 'px)';

      applyVector({ x: dx, y: dy });
    }

    function release(ev) {
      if (activeId === null || (ev && ev.pointerId !== activeId && ev.type !== 'lostpointercapture')) return;
      activeId = null;
      knob.style.transform = 'translate(-50%, -50%)';
      setStickDir([]);
    }

    zone.addEventListener('pointerdown', function (ev) {
      ev.preventDefault();
      ev.stopPropagation();
      if (activeId !== null) return;
      activeId = ev.pointerId;
      try { zone.setPointerCapture(ev.pointerId); } catch (e) {}
      update(ev);
    });

    zone.addEventListener('pointermove', function (ev) {
      if (activeId === null || ev.pointerId !== activeId) return;
      ev.preventDefault();
      update(ev);
    });

    zone.addEventListener('pointerup', release);
    zone.addEventListener('pointercancel', release);
    zone.addEventListener('lostpointercapture', release);
  }

  function releaseAll() {
    Object.keys(held).forEach(function (code) {
      if (held[code] > 0) {
        held[code] = 1;
        release({ codes: [code] });
      }
    });
    // 指针记录和按钮高亮也一起清，避免留下"看起来还按着"的残留
    Object.keys(activePointers).forEach(function (id) {
      var rec = activePointers[id];
      if (rec && rec.el) rec.el.classList.remove('down');
      delete activePointers[id];
    });
  }

  /* ---------- 渲染 ---------- */
  var layer, picker, pickerGrid;

  function computeScale() {
    scale = Math.min(window.innerWidth, window.innerHeight) / BASE_SHORT_SIDE;
    scale = Math.max(0.75, Math.min(2.2, scale));
  }

  function render() {
    computeScale();
    destroySticks();
    layer.innerHTML = '';
    layout.forEach(function (cfg) {
      if (cfg.type === 'stick') {
        createStick(cfg);
        return;
      }
      var el = document.createElement('div');
      el.className = 'vbtn';
      el.dataset.id = cfg.id;
      var px = Math.round(cfg.size * scale);
      el.style.width = px + 'px';
      el.style.height = px + 'px';
      el.style.left = cfg.x + '%';
      el.style.top = cfg.y + '%';
      el.style.fontSize = Math.round(14 * scale) + 'px';
      el.textContent = cfg.name || ((KEYDEF[codesOf(cfg)[0]] || {}).label || '?');
      bindBtn(el, cfg);
      layer.appendChild(el);
    });
  }

  function place(el, cfg) {
    el.style.left = cfg.x + '%';
    el.style.top = cfg.y + '%';
  }

  /* ---------- 按键交互 ---------- */
  function bindBtn(el, cfg) {
    el.addEventListener('pointerdown', function (ev) {
      ev.preventDefault();
      ev.stopPropagation();

      if (editing) {
        startDrag(ev, el, cfg);
        return;
      }

      // 同一个编号若还留着上次的按下记录（系统手势吞掉抬起时会发生），
      // 先按旧配置释放，避免这个键卡住或新按下被直接忽略
      if (activePointers[ev.pointerId]) endPointer(ev);
      activePointers[ev.pointerId] = { cfg: cfg, el: el };

      el.classList.add('down');
      press(cfg);
    });
  }

  /* 抬起统一在 document 上收口。
     以前绑在按钮自己身上 + setPointerCapture，手指滑出按钮、或者系统把手势抢走时
     pointerup 收不到，键就一直停在「按下」状态 —— 表现就是方向键失灵，
     点一下画面才能恢复。 */
  function endPointer(ev) {
    var rec = activePointers[ev.pointerId];
    if (!rec) return;
    delete activePointers[ev.pointerId];
    if (rec.el) rec.el.classList.remove('down');
    release(rec.cfg);
  }

  document.addEventListener('pointerup', endPointer, true);
  document.addEventListener('pointercancel', endPointer, true);

  /* 手指点在游戏画面上时，把所有虚拟键状态清干净。
     Ruffle 收到舞台点击会重置输入，这里同步清，避免两边状态不一致。 */
  document.addEventListener('pointerdown', function (ev) {
    if (!ev.isTrusted) return;  // 我们自己补发的 pointerdown 不能触发清空
    try {
      if (player && player.contains(ev.target)) releaseAll();
    } catch (e) {}
  }, true);

  function startDrag(ev, el, cfg) {
    var pad = layer.getBoundingClientRect();
    var sx = ev.clientX, sy = ev.clientY;
    var ox = cfg.x, oy = cfg.y;
    var moved = false;

    try { el.setPointerCapture(ev.pointerId); } catch (e) {}
    el.classList.add('dragging');

    function onMove(e) {
      var dx = (e.clientX - sx) / pad.width * 100;
      var dy = (e.clientY - sy) / pad.height * 100;
      if (!moved && Math.abs(e.clientX - sx) + Math.abs(e.clientY - sy) > 6) moved = true;
      if (!moved) return;
      cfg.x = clamp(ox + dx, 3, 97);
      cfg.y = clamp(oy + dy, 6, 94);
      place(el, cfg);
    }

    function onUp(e) {
      el.removeEventListener('pointermove', onMove);
      el.removeEventListener('pointerup', onUp);
      el.removeEventListener('pointercancel', onUp);
      el.classList.remove('dragging');
      try { el.releasePointerCapture(e.pointerId); } catch (err) {}
      if (moved) {
        save();
      } else {
        openPicker(cfg);
      }
    }

    el.addEventListener('pointermove', onMove);
    el.addEventListener('pointerup', onUp);
    el.addEventListener('pointercancel', onUp);
  }

  function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }

  /* 新按键别叠在已有按键上 */
  function nextFreeSpot() {
    var x = 45, y = 42, tries = 0;
    while (tries < 24 && layout.some(function (b) {
      return Math.abs(b.x - x) < 7 && Math.abs(b.y - y) < 9;
    })) {
      x += 7;
      if (x > 78) { x = 45; y += 10; }
      tries++;
    }
    return { x: x, y: y };
  }

  function addButton() {
    var spot = nextFreeSpot();
    var cfg = { id: 'b' + Date.now(), codes: ['Space'], x: spot.x, y: spot.y, size: 58 };
    layout.push(cfg);
    save();
    render();
    openPicker(cfg);
  }

  /* ---------- 键位选择面板 ---------- */
  function openPicker(cfg) {
    edittingBtn = cfg;
    pickerGrid.innerHTML = '';
    KEY_ORDER.forEach(function (code) {
      var b = document.createElement('button');
      b.className = 'pk' + (codesOf(cfg)[0] === code ? ' on' : '');
      b.textContent = KEYDEF[code].label;
      b.addEventListener('click', function () {
        cfg.codes = [code];
        delete cfg.code;
        save();
        render();
        closePicker();
      });
      pickerGrid.appendChild(b);
    });
    picker.classList.add('show');
    picker.querySelector('.pk-title').textContent = '这个键绑定到：';
  }

  function closePicker() {
    picker.classList.remove('show');
    edittingBtn = null;
  }

  /* ---------- 方向输入方式切换 ---------- */
  var DIR_KEY_SET = ['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'KeyW', 'KeyA', 'KeyS', 'KeyD'];

  function isDirBtn(cfg) {
    return codesOf(cfg).some(function (c) { return DIR_KEY_SET.indexOf(c) >= 0; });
  }

  function hasStick() {
    return layout.some(function (b) { return b.type === 'stick'; });
  }

  function toggleDirMode() {
    // 只换方向部分，动作键的位置和绑定保留
    var others = layout.filter(function (b) {
      return b.type !== 'stick' && !isDirBtn(b);
    });

    if (hasStick()) {
      layout = dpadLayout().filter(isDirBtn).concat(others);
    } else {
      layout = [{ id: 'stick', type: 'stick', x: 13, y: 66, size: 132 }].concat(others);
    }

    save();
    render();
    updateModeBtn();
    closePicker();
  }

  function updateModeBtn() {
    var b = document.getElementById('pk-mode');
    if (b) b.textContent = hasStick() ? '换成十字键' : '换成摇杆';
  }

  /* ---------- 编辑模式 ---------- */
  function setEditing(on) {
    editing = on;
    document.body.classList.toggle('editing', on);
    if (on) destroySticks();
    render();
    var btn = document.getElementById('btn-edit');
    if (btn) btn.textContent = on ? '完成' : '设置';
    if (on) {
      releaseAll();
      var tip = document.getElementById('tip');
      if (tip) tip.classList.add('show');
    } else {
      save();
      var t = document.getElementById('tip');
      if (t) t.classList.remove('show');
    }
  }

  /* ---------- 查看模式 ----------
     Flash 的物品说明由 onRollOver 触发，触摸屏没有悬停状态。
     这一版不再伪造鼠标事件：透明层不接收事件，真实 pointermove 直接
     落到 Ruffle 的画布上，浏览器会把 offsetX/offsetY 算对。
     只在捕获阶段挡掉「按下 / 抬起 / 点击 / 鼠标离开」：手指只移动鼠标、
     不会误用物品；抬手后鼠标仍算停在原地，说明不消失。 */
  var hoverLayer = null;
  var hovering = false;
  var lastUpAt = 0;

  function inStage(ev) {
    if (!player) return false;
    var t = ev.target;
    try {
      if (t === player || player.contains(t)) return true;
      var sr = player.shadowRoot;
      return !!(sr && t && t.nodeType === 1 && sr.contains(t));
    } catch (e) {
      return false;
    }
  }

  /* 开启瞬间把光标放回画面：点按钮时鼠标离开了画布，Ruffle 记成
     「鼠标不在舞台」，游戏自绘的光标随即消失。这一次唤醒仍要合成事件，
     所以手工把 offsetX/offsetY 修正成相对画布的坐标（合成事件默认会
     把它们填成视口坐标，画布一居中就偏出去）。之后的移动全靠真实事件。 */
  function wakeMouse() {
    var cv = getCanvas();
    if (!cv) return;
    var r = cv.getBoundingClientRect();
    if (!r.width || !r.height) return;
    var cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    var opts = {
      pointerId: 700, pointerType: 'mouse', isPrimary: true,
      clientX: cx, clientY: cy,
      bubbles: true, cancelable: true, composed: true, buttons: 0
    };
    function fix(e) {
      try {
        Object.defineProperty(e, 'offsetX', { value: cx - r.left, configurable: true });
        Object.defineProperty(e, 'offsetY', { value: cy - r.top, configurable: true });
      } catch (err) {}
      return e;
    }
    try { cv.dispatchEvent(fix(new PointerEvent('pointerenter', opts))); } catch (e) {}
    try { cv.dispatchEvent(fix(new PointerEvent('pointermove', opts))); } catch (e) {}
  }

  /* 查看模式 v15：合成一次真实坐标的鼠标移动，让 Ruffle 更新悬停对象。
     pointerType 用 mouse，Ruffle 按鼠标移动处理（不涉及按下，不会误用物品）。 */
  function synthHoverAt(cx, cy) {
    var cv = getCanvas();
    if (!cv) return;
    var r = cv.getBoundingClientRect();
    if (!r.width || !r.height) return;
    var e;
    try {
      e = new PointerEvent('pointermove', {
        pointerId: 701, pointerType: 'mouse', isPrimary: true,
        clientX: cx, clientY: cy, bubbles: true, cancelable: true,
        composed: true, buttons: 0
      });
    } catch (err) { return; }
    try {
      Object.defineProperty(e, 'offsetX', { value: cx - r.left, configurable: true });
      Object.defineProperty(e, 'offsetY', { value: cy - r.top, configurable: true });
    } catch (err) {}
    try { cv.dispatchEvent(e); } catch (err) {}
  }

  /* 把悬停指针移到画布外：Ruffle 计算不到任何命中对象，会给上一个物件派
     rollOut，物品说明随之 removeMovieClip（Item 脚本的 onRollOut）。 */
  function hoverLeaveStage() {
    var cv = getCanvas();
    if (!cv) return;
    var r = cv.getBoundingClientRect();
    synthHoverAt(r.left - 120, r.top + r.height / 2);
    try {
      cv.dispatchEvent(new PointerEvent('pointerleave', {
        pointerType: 'mouse', isPrimary: true, bubbles: false,
        cancelable: false, composed: true
      }));
    } catch (err) {}
  }

  function buildHoverLayer() {
    if (hoverLayer) return hoverLayer;
    hoverLayer = document.createElement('div');
    hoverLayer.id = 'hoverlayer';
    document.body.appendChild(hoverLayer);

    // 只看不点：真实手指在舞台内的按下 / 抬起 / 点击默认全挡。
    // 但若舞台焦点已丢，放行一组真实 down/up 让 Ruffle 重新认到舞台，
    // 否则查看模式下永远补不回焦点，虚拟键就一直失灵。
    //
    // 悬停靠合成鼠标移动驱动（v15）：
    //   按下 -> 把鼠标移到手指位置（点一下物件就能看到说明）
    //   抬起 -> 把鼠标移出舞台（说明与光标随抬手消失，不再跟着鼠标不散）
    var focusRepairPending = false;
    var BLOCK = ['pointerdown', 'pointerup', 'click', 'dblclick', 'contextmenu'];
    BLOCK.forEach(function (type) {
      document.addEventListener(type, function (ev) {
        if (!hovering || !ev.isTrusted || !inStage(ev)) return;
        if (type === 'pointerup') lastUpAt = Date.now();
        if (type === 'pointerdown' && !stageFocused) {
          focusRepairPending = true;
          return;
        }
        if (focusRepairPending && (type === 'pointerup' || type === 'click')) {
          focusRepairPending = false;
          return;
        }
        if (type === 'pointerdown') synthHoverAt(ev.clientX, ev.clientY);
        else if (type === 'pointerup') hoverLeaveStage();
        ev.preventDefault();
        ev.stopPropagation();
      }, true);
    });
    return hoverLayer;
  }

  function setHovering(on) {
    if (on) buildHoverLayer();
    hovering = on;
    document.body.classList.toggle('hovering', on);
    if (on) wakeMouse();
    else stageFocused = false;
  }

  function init(p) {
    player = p;
    layer = document.getElementById('pad');
    picker = document.getElementById('picker');
    pickerGrid = picker.querySelector('.pk-grid');

    document.getElementById('btn-hover').addEventListener('click', function () {
      setHovering(!hovering);
    });

    document.getElementById('btn-edit').addEventListener('click', function () {
      setEditing(!editing);
    });

    document.getElementById('pk-close').addEventListener('click', closePicker);

    document.getElementById('pk-del').addEventListener('click', function () {
      if (!edittingBtn) return;
      layout = layout.filter(function (b) { return b !== edittingBtn; });
      save();
      render();
      closePicker();
    });

    document.getElementById('pk-add').addEventListener('click', function () {
      closePicker();
      addButton();
    });

    var fbtn = document.getElementById('fbtn-add');
    if (fbtn) fbtn.addEventListener('click', addButton);

    document.getElementById('pk-mode').addEventListener('click', toggleDirMode);

    document.getElementById('pk-full').addEventListener('click', function () {
      var keepStick = hasStick();
      layout = fullLayout();
      if (!keepStick) {
        // 当前是十字键模式，切完整布局后仍然保持十字键
        layout = dpadLayout().filter(isDirBtn)
          .concat(layout.filter(function (b) { return b.type !== 'stick'; }));
      }
      save();
      render();
      closePicker();
    });

    document.getElementById('pk-reset').addEventListener('click', function () {
      if (!confirm('恢复默认按键布局？自定义的会被清掉。')) return;
      layout = defaultLayout();
      save();
      render();
      closePicker();
    });

    document.getElementById('btn-full').addEventListener('click', function () {
      var d = document.documentElement;
      if (!document.fullscreenElement) {
        (d.requestFullscreen || d.webkitRequestFullscreen || function () {}).call(d);
      } else {
        (document.exitFullscreen || document.webkitExitFullscreen || function () {}).call(document);
      }
    });

    // 屏幕旋转或尺寸变化时重新计算按键大小
    var rt;
    window.addEventListener('resize', function () {
      clearTimeout(rt);
      rt = setTimeout(render, 200);
    });

    // 切后台、锁屏、失焦时系统可能吞掉抬起事件，主动清掉所有按下状态防卡键
    window.addEventListener('blur', releaseAll);
    document.addEventListener('visibilitychange', function () {
      if (document.hidden) releaseAll();
    });

    picker.addEventListener('click', function (e) {
      if (e.target === picker) closePicker();
    });

    render();
    updateModeBtn();

    var tip = document.getElementById('tip');
    if (tip) {
      tip.addEventListener('click', function () { tip.classList.remove('show'); });
      if (!localStorage.getItem(STORAGE_KEY + '.seen')) {
        tip.classList.add('show');
        try { localStorage.setItem(STORAGE_KEY + '.seen', '1'); } catch (e) {}
      }
    }
  }

  window.initArcuzPad = init;
})();
