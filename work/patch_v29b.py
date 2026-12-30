# -*- coding: utf-8 -*-
"""
v29（基于 v28，patch_v29b 干净重写）：
A. 村庄付费宝箱 ChestMochiCoins.getItemFromMochiCoinsSlot0（tag 59）：
   - 品质三档：橙 40% / 蓝 30% / 套装 30%（原普通 30% 整档替换为套装，橙/蓝比例不动）
   - 套装档部位 reg6 = random(8)（0..7：三武器、盾、衣、盔、手、靴，均可参与套装；首饰不参套）
   - 套装标记：构造完成后（替换原末尾纯 trace 区 [5012,5092)）写 item.pack = 套装字母、item.times = 0
   - 词条概率不变（保底3次 + 4次50%追加，槽位随机），词条数值 7 处 random(3)+1 改为 random(3)+2（2~4）
B. 本地金币商城 showShop 拆两页：第0页「装备」16件、第1页「杂物」21条，底部页签切换。
"""
import struct, zlib, hashlib

SRC = 'work/v28_final.swf'
DST = 'work/v29_final.swf'

def push(*toks):
    p = b''.join(toks)
    return b'\x96' + struct.pack('<H', len(p)) + p
def ts(s): return b'\x00' + s.encode('utf-8') + b'\x00'
def ti(n): return b'\x07' + struct.pack('<i', n)
def tr(r): return b'\x04' + bytes([r])
TUNDEF = b'\x03'; TTRUE = b'\x05\x01'; TFALSE = b'\x05\x00'
GETVAR=0x1C; GETMEM=0x4E; SETMEM=0x4F; CALL=0x52; POP=0x17
ADD2=0x47; LESS2=0x48; EQ2=0x49; NOT=0x12; RANDOM=0x30; RET=0x3E
NEWOBJ=0x40; INITARR=0x42

def store(r): return b'\x87\x01\x00' + bytes([r])

class Asm:
    def __init__(self): self.items = []
    def raw(self, b): self.items.append(('raw', bytes(b)))
    def label(self, n): self.items.append(('label', n))
    def jmp(self, n): self.items.append(('jmp', n))
    def iff(self, n): self.items.append(('if', n))
    def build(self):
        labels = {}; pos = 0
        for k, v in self.items:
            if k == 'raw': pos += len(v)
            elif k == 'label': labels[v] = pos
            else: pos += 5
        out = bytearray(); pos = 0
        for k, v in self.items:
            if k == 'raw': out += v; pos += len(v)
            elif k == 'label': continue
            else:
                off = labels[v] - (pos + 5)
                assert -32768 <= off <= 32767
                out += bytes([0x99 if k == 'jmp' else 0x9D, 2, 0]) + struct.pack('<h', off)
                pos += 5
        return bytes(out)

def fn2(params, regs, flags, body):
    meta = b'\x00' + struct.pack('<H', len(params)) + bytes([regs]) + struct.pack('<H', flags)
    for r, n in params:
        meta += bytes([r]) + n.encode('utf-8') + b'\x00'
    return b'\x8E' + struct.pack('<H', len(meta) + 2) + meta + struct.pack('<H', len(body)) + body

def rootvar(): return push(ts('_root')) + bytes([GETVAR])
def getR(name): return rootvar() + push(ts(name)) + bytes([GETMEM])
def prop(obj, name): return obj + push(ts(name)) + bytes([GETMEM])
def setprop(name, val): return rootvar() + push(ts(name)) + val + bytes([SETMEM])
def setprop_on(obj, name, val): return obj + push(ts(name)) + val + bytes([SETMEM])
def newobj(): return push(ti(0), ts('Object')) + bytes([NEWOBJ])
def proto_method(cls, method):
    return push(ts('_global')) + bytes([GETVAR]) + push(ts(cls)) + bytes([GETMEM]) + push(ts('prototype')) + bytes([GETMEM]) + push(ts(method)) + bytes([GETMEM])
def call_with(obj, fn): return obj + push(ti(1)) + fn + push(ts('call')) + bytes([CALL, POP])

def callm(obj, name, args):
    out = b''
    for x in reversed(args): out += x
    return out + push(ti(len(args))) + obj + push(ts(name)) + bytes([CALL])

def setreg(a, r, expr):
    a.raw(expr); a.raw(store(r)); a.raw(bytes([POP]))

def keyname(prefix): return push(ts(prefix))

# ---------------- A. 宝箱 ----------------
def build_newblock():
    a = Asm()
    setreg(a, 12, push(ti(100)) + bytes([RANDOM]))
    a.raw(push(tr(12), ti(40)) + bytes([LESS2])); a.iff('ORANGE')
    a.raw(push(tr(12), ti(70)) + bytes([LESS2])); a.iff('BLUE')
    a.raw(push(ti(3)) + store(8) + bytes([POP]))
    setreg(a, 6, push(ti(8)) + bytes([RANDOM]))
    a.raw(setprop_on(push(tr(1)), '__chestSet', push(ti(1))))
    a.jmp('END')
    a.label('ORANGE')
    a.raw(push(ti(3)) + store(8) + bytes([POP]))
    setreg(a, 6, push(ti(12)) + bytes([RANDOM]))
    a.raw(setprop_on(push(tr(1)), '__chestSet', push(ti(0))))
    a.jmp('END')
    a.label('BLUE')
    a.raw(push(ti(2)) + store(8) + bytes([POP]))
    setreg(a, 6, push(ti(12)) + bytes([RANDOM]))
    a.raw(setprop_on(push(tr(1)), '__chestSet', push(ti(0))))
    a.label('END')
    return a.build()

def build_conv():
    a = Asm()
    a.raw(prop(push(tr(1)), '__chestSet') + push(ti(1)) + bytes([EQ2, NOT])); a.iff('RET')
    setreg(a, 10, push(ts('abcdefghijklmnop')))
    setreg(a, 12, push(ti(16)) + bytes([RANDOM]))
    setreg(a, 9, callm(push(tr(10)), 'charAt', [push(tr(12))]))
    a.raw(setprop_on(push(tr(13)), 'pack', push(tr(9))))
    a.raw(setprop_on(push(tr(13)), 'times', push(ti(0))))
    a.raw(setprop_on(push(tr(1)), '__chestSet', push(ti(0))))
    a.label('RET')
    a.raw(bytes([RET]))
    return a.build()

# ---------------- B. 商城两页 ----------------
def DLG(): return prop(getR('ui'), 'dlgSellStuff')
def TAB(k): return getR('__shopTab%d' % k)
def TF(k): return prop(TAB(k), 't')
def cellname(): return push(ts('storeItem')) + getR('__sI') + bytes([ADD2])
def cellref(): return getR('ui') + cellname() + bytes([GETMEM])

def emit_paint(a):
    for k in (0, 1):
        a.raw(getR('__shopPg') + push(ti(k)) + bytes([EQ2, NOT])); a.iff('UNSEL%d' % k)
        a.raw(setprop_on(TF(k), 'backgroundColor', push(ti(0x6B4423))))
        a.raw(setprop_on(TF(k), 'borderColor', push(ti(0xE0B86A))))
        a.raw(setprop_on(TF(k), 'textColor', push(ti(0xFFF2D0))))
        a.jmp('PDONE%d' % k)
        a.label('UNSEL%d' % k)
        a.raw(setprop_on(TF(k), 'backgroundColor', push(ti(0x2B241D))))
        a.raw(setprop_on(TF(k), 'borderColor', push(ti(0x6E5B45))))
        a.raw(setprop_on(TF(k), 'textColor', push(ti(0xB8A88E))))
        a.label('PDONE%d' % k)

def build_shopGo():
    a = Asm()
    a.raw(getR('__shopPg') + push(tr(8)) + bytes([EQ2])); a.iff('RET')
    a.raw(setprop('__shopPg', push(tr(8))))
    # 清旧格子 0..40
    a.raw(setprop('__sI', push(ti(0))))
    a.label('CLR')
    a.raw(getR('__sI') + push(ti(41)) + bytes([LESS2, NOT])); a.iff('CLRE')
    a.raw(cellref() + push(TUNDEF) + bytes([EQ2])); a.iff('SKIP')
    a.raw(callm(cellref(), 'removeMovieClip', []) + bytes([POP]))
    a.label('SKIP')
    a.raw(setprop('__sI', getR('__sI') + push(ti(1)) + bytes([ADD2])))
    a.jmp('CLR')
    a.label('CLRE')
    cur = getR('__shopPages') + getR('__shopPg') + bytes([GETMEM])
    a.raw(setprop('__curGoods', cur))
    a.raw(setprop_on(getR('__shopNpc'), 'goods', getR('__curGoods')))
    a.raw(setprop_on(DLG(), 'goods', getR('__curGoods')))
    # 重挂
    a.raw(setprop('__sI', push(ti(0))))
    a.label('ATT')
    a.raw(getR('__sI') + prop(getR('__curGoods'), 'length') + bytes([LESS2, NOT])); a.iff('ATTE')
    item_i = getR('__curGoods') + getR('__sI') + bytes([GETMEM])
    a.raw(item_i + push(TUNDEF) + bytes([EQ2])); a.iff('ATTSK')
    depthcode = callm(getR('ui'), 'getNextHighestDepth', [])
    a.raw(setprop('__tmpC', callm(getR('ui'), 'attachMovie', [push(ts('item')), cellname(), depthcode])))
    a.raw(setprop_on(getR('__tmpC'), 'storeItem', push(TTRUE)))
    a.raw(setprop_on(getR('__tmpC'), 'npc', getR('__shopNpc')))
    attr0 = item_i + push(ti(0)) + bytes([GETMEM])
    amt1  = item_i + push(ti(1)) + bytes([GETMEM])
    a.raw(callm(getR('__tmpC'), 'setAttrib', [attr0]) + bytes([POP]))
    a.raw(callm(getR('__tmpC'), 'setPosition', [getR('__sI')]) + bytes([POP]))
    a.raw(callm(getR('__tmpC'), 'setAmount', [amt1]) + bytes([POP]))
    a.label('ATTSK')
    a.raw(setprop('__sI', getR('__sI') + push(ti(1)) + bytes([ADD2])))
    a.jmp('ATT')
    a.label('ATTE')
    emit_paint(a)
    a.label('RET')
    a.raw(bytes([RET]))
    return a.build()

def guard(a, expr, target='MSG'):
    a.raw(expr + push(TUNDEF) + bytes([EQ2])); a.iff(target)

def build_showShop():
    a = Asm()
    guard(a, getR('game'))
    guard(a, prop(getR('game'), 'map'))
    guard(a, prop(prop(getR('game'), 'map'), 'player'))
    guard(a, prop(prop(prop(getR('game'), 'map'), 'player'), 'money'))
    guard(a, prop(prop(prop(getR('game'), 'map'), 'player'), 'inventoryList'))
    a.raw(setprop('__shopA', newobj()))
    a.raw(setprop_on(getR('__shopA'), 'goods', push(ti(0)) + bytes([INITARR])))
    a.raw(call_with(getR('__shopA'), proto_method('Npc铁匠', 'updateStore')))
    a.raw(setprop('__shopB', newobj()))
    a.raw(setprop_on(getR('__shopB'), 'goods', push(ti(0)) + bytes([INITARR])))
    a.raw(call_with(getR('__shopB'), proto_method('Npc巫女', 'updateStore')))
    a.raw(setprop('__p0', push(ti(0)) + bytes([INITARR])))
    a.raw(setprop('__sI', push(ti(0))))
    a.label('LOOP')
    a.raw(getR('__sI') + prop(prop(getR('__shopA'), 'goods'), 'length') + bytes([LESS2, NOT])); a.iff('LOOPE')
    aitem = prop(getR('__shopA'), 'goods') + getR('__sI') + bytes([GETMEM])
    pair = push(ti(1)) + aitem + push(ti(2)) + bytes([INITARR])
    a.raw(pair + push(ti(1)) + getR('__p0') + push(ts('push')) + bytes([CALL, POP]))
    a.raw(setprop('__sI', getR('__sI') + push(ti(1)) + bytes([ADD2])))
    a.jmp('LOOP')
    a.label('LOOPE')
    pages = prop(getR('__shopB'), 'goods') + getR('__p0') + push(ti(2)) + bytes([INITARR])
    a.raw(setprop('__shopPages', pages))
    a.raw(setprop('__shopNpc', getR('__shopB')))
    a.raw(setprop('__shopPg', push(ti(-1))))
    a.raw(setprop_on(getR('__shopB'), 'goods', getR('__p0')))
    a.raw(call_with(getR('__shopB'), proto_method('Npc巫女', 'showStore')))
    a.raw(setprop('__shopPg', push(ti(0))))
    a.raw(setprop('__shopGo', fn2([(8, 'p')], 16, 0, build_shopGo())))
    # TextFormat 统一字号/居中（TextFormat 构造函数经 NEWOBJ）
    a.raw(setprop('__tfmt', push(ti(0), ts('TextFormat')) + bytes([NEWOBJ])))
    a.raw(setprop_on(getR('__tfmt'), 'size', push(ti(12))))
    a.raw(setprop_on(getR('__tfmt'), 'align', push(ts('center'))))
    for k in range(2):
        name = 'shopTab%d' % k
        depthcode = callm(DLG(), 'getNextHighestDepth', [])
        a.raw(setprop('__shopTab%d' % k, callm(DLG(), 'createEmptyMovieClip', [push(ts(name)), depthcode])))
        a.raw(setprop_on(TAB(k), '_x', push(ti(24 if k == 0 else 90))))
        a.raw(setprop_on(TAB(k), '_y', push(ti(320))))
        a.raw(callm(TAB(k), 'createTextField', [push(ts('t')), push(ti(1)), push(ti(0)), push(ti(0)), push(ti(56)), push(ti(16))]) + bytes([POP]))
        a.raw(setprop_on(TF(k), 'selectable', push(TFALSE)))
        a.raw(setprop_on(TF(k), 'background', push(TTRUE)))
        a.raw(setprop_on(TF(k), 'border', push(TTRUE)))
        a.raw(setprop_on(TF(k), 'text', push(ts('装备' if k == 0 else '杂物'))))
        a.raw(callm(TF(k), 'setNewTextFormat', [getR('__tfmt')]) + bytes([POP]))
        a.raw(callm(TF(k), 'setTextFormat', [getR('__tfmt')]) + bytes([POP]))
        hbody = callm(rootvar(), '__shopGo', [push(ti(k))]) + bytes([POP, RET])
        a.raw(setprop_on(TAB(k), 'onRelease', fn2([], 4, 0, hbody)))
        a.raw(setprop_on(TF(k), 'onRelease', fn2([], 4, 0, hbody)))
    emit_paint(a)
    a.jmp('END')
    a.label('MSG')
    a.raw(push(ti(2)) + push(ts('请先读取进度进入游戏，再点游戏内菜单→装备商店')) + push(ti(2)) + rootvar() + push(ts('newMessage')) + bytes([CALL, POP]))
    a.label('END')
    a.raw(bytes([RET]))
    return a.build()

# ---------------- 扫描与构包 ----------------
def scan_script(sc):
    starts = set(); branches = []
    def walk(start, end):
        pos = start
        while pos < end:
            s = pos; starts.add(s); ac = sc[pos]; pos += 1
            if ac >= 0x80:
                ln = struct.unpack('<H', sc[pos:pos+2])[0]; pos += 2
                if pos + ln > end: raise SystemExit('length overrun at %d' % s)
                if ac == 0x8E:
                    q = pos; z = sc.index(b'\x00', q); q = z + 1
                    np_ = struct.unpack('<H', sc[q:q+2])[0]; q += 2; q += 3
                    for _ in range(np_):
                        q += 1; z = sc.index(b'\x00', q); q = z + 1
                    cs = struct.unpack('<H', sc[q:q+2])[0]; q += 2
                    assert q == pos + ln
                    walk(q, q + cs); pos = q + cs
                elif ac == 0x9B:
                    q = pos; z = sc.index(b'\x00', q); q = z + 1
                    np_ = struct.unpack('<H', sc[q:q+2])[0]; q += 2
                    for _ in range(np_):
                        z = sc.index(b'\x00', q); q = z + 1
                    cs = struct.unpack('<H', sc[q:q+2])[0]; q += 2
                    pos = q + cs
                else:
                    if ac in (0x99, 0x9D):
                        off = struct.unpack('<h', sc[pos:pos+2])[0]
                        branches.append((s, ac, pos + ln + off))
                    pos += ln
    walk(0, len(sc))
    return starts, branches

def iter_tags(data):
    p = (5 + 4 * (data[0] >> 3) + 7) // 8 + 4
    while p < len(data) - 1:
        hdr = p; cl = struct.unpack('<H', data[p:p+2])[0]; p += 2
        code = cl >> 6; ln = cl & 0x3f
        if ln == 0x3f: ln = struct.unpack('<I', data[p:p+4])[0]; p += 4
        bs = p; p += ln
        if code == 0: break
        yield (hdr, code, bs, ln, p)

def rebuild_tag(code, body_bytes):
    return struct.pack('<H', (code << 6) | 0x3f) + struct.pack('<I', len(body_bytes)) + body_bytes

def main():
    raw = open(SRC, 'rb').read()
    assert raw[:3] == b'CWS'
    data = bytearray(zlib.decompress(raw[8:]))

    t_ss = None
    for (hdr, code, bs, ln, end) in iter_tags(data):
        if code == 12:
            seg = bytes(data[bs:end])
            if b'showShop\x00' in seg and b'getItemCallBackFun' in seg:
                t_ss = (hdr, code, bs, ln, end, seg); break
    assert t_ss is not None
    hdr, code, bs, ln, end, sc = t_ss
    i = sc.index(b'showShop\x00'); hs = i - 3
    assert sc[hs] == 0x8E
    q = hs + 3; z = sc.index(b'\x00', q); q = z + 1
    nparams = struct.unpack('<H', sc[q:q+2])[0]; q += 2
    nregs_off = q; nregs = sc[q]; q += 1; q += 2
    assert nparams == 0
    cs_off = q; old_cs = struct.unpack('<H', sc[q:q+2])[0]; q += 2
    body_start = q; old_end = q + old_cs
    print('[showShop] hdr=%d nregs=%d old_cs=%d body=%d..%d' % (hs, nregs, old_cs, body_start, old_end))
    new_body = build_showShop()
    nst, nbr = scan_script(new_body)
    assert all(t in nst for (_, _, t) in nbr), [b for b in nbr if b[2] not in nst]
    new_hdr = bytearray(sc[hs:body_start])
    new_hdr[nregs_off - hs] = max(nregs, 16)
    struct.pack_into('<H', new_hdr, cs_off - hs, len(new_body))
    new_sc = sc[:hs] + bytes(new_hdr) + new_body + sc[old_end:]
    nst_all, nbr_all = scan_script(new_sc)
    assert all(t in nst_all for (_, _, t) in nbr_all), 'showShop outer branches broken'
    data = data[:hdr] + rebuild_tag(12, new_sc) + data[end:]
    print('[showShop] new body=%d bytes, outer branches ok' % len(new_body))

    t_g = None
    for (hdr, code, bs, ln, end) in iter_tags(data):
        if code == 59:
            seg = bytes(data[bs:end])
            if b'getItemFromMochiCoinsSlot0' in seg and b'ChestMochiCoins' in seg:
                t_g = (hdr, code, bs, ln, end, seg); break
    assert t_g is not None
    hdr, code, bs, ln, end, seg = t_g
    sprite_id = seg[:2]
    sc = bytearray(seg[2:])
    assert len(sc) == 7226, len(sc)
    assert sc[1386] == 0x8E
    q = 1386 + 3; z = sc.index(b'\x00', q); q = z + 1
    np_ = struct.unpack('<H', sc[q:q+2])[0]; q += 2
    nregs = sc[q]; q += 3
    for _ in range(np_):
        q += 1; z = sc.index(b'\x00', q); q = z + 1
    cs_off = q; old_cs = struct.unpack('<H', sc[q:q+2])[0]; q += 2
    assert q == 1397 and old_cs == 3695, (q, old_cs)
    assert nregs >= 14, nregs

    pat = b'\x96\x05\x00\x07\x01\x00\x00\x00\x47'
    hits = []; k = 2418
    while True:
        j = sc.find(pat, k, 2704)
        if j < 0: break
        hits.append(j); k = j + 1
    assert len(hits) == 7, hits
    for j in hits: struct.pack_into('<i', sc, j + 4, 2)

    starts, branches = scan_script(bytes(sc))
    assert all(t in starts for (_, _, t) in branches)
    assert 1937 in starts and 2048 in starts and 5012 in starts
    for (src, op, tgt) in branches:
        if not (1937 <= src < 2048):
            assert not (1937 < tgt < 2048), ('ext target into NEWBLK', src, tgt)
        assert not (5012 < tgt < 5092), ('target inside trace', src, tgt)
        assert not (5012 <= src < 5092), ('branch src inside trace', src, tgt)
    for s in starts:
        if 2048 <= s < 5012 and sc[s] == 0x87:
            assert sc[s + 3] != 1, 'reg1 overwritten in body at %d' % s

    NEWBLK = build_newblock(); CONV = build_conv()
    d1 = len(NEWBLK) - (2048 - 1937)
    d2 = len(CONV) - 80
    conv_start = 5012 + d1
    out = bytearray(sc[:1937]) + NEWBLK + sc[2048:5012] + CONV + sc[5092:]

    def newpos(o):
        if o < 1937: return o
        if o < 2048:
            assert o == 1937, o
            return 1937
        if o < 5012: return o + d1
        if o == 5012: return conv_start
        if o < 5092: raise AssertionError(('unexpected target in trace', o))
        return o + d1 + d2

    nfix = 0
    for (src, op, tgt) in branches:
        if (1937 <= src < 2048) or (5012 <= src < 5092): continue
        ns = newpos(src); nt = newpos(tgt)
        assert out[ns] == op, (src, ns, op, out[ns])
        out[ns:ns+5] = bytes([op, 2, 0]) + struct.pack('<h', nt - (ns + 5))
        nfix += 1
    struct.pack_into('<H', out, cs_off, 3695 + d1 + d2)
    fstarts, fbranches = scan_script(bytes(out))
    bad = [b for b in fbranches if b[2] not in fstarts]
    assert not bad, bad[:5]
    print('[Gamble] NEWBLK=%d CONV=%d d1=%d d2=%d remapped=%d new_sclen=%d branch_ok=%d' % (
        len(NEWBLK), len(CONV), d1, d2, nfix, len(out), len(fbranches)))

    data = data[:hdr] + rebuild_tag(59, sprite_id + bytes(out)) + data[end:]
    cnt = sum(1 for _ in iter_tags(data))
    outswf = b'CWS' + bytes([raw[3]]) + struct.pack('<I', 8 + len(data)) + zlib.compress(bytes(data), 9)
    open(DST, 'wb').write(outswf)
    print('OK tags=%d data=%d swf=%d md5=%s -> %s' % (cnt, len(data), len(outswf), hashlib.md5(outswf).hexdigest(), DST))

if __name__ == '__main__':
    main()
