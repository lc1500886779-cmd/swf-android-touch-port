# -*- coding: utf-8 -*-
"""
v30（基于 v29）：
1. 回退 v24–v28 对常驻小地图 ui.miniMap 的误改：主脚本整段换回 work/v23_skill.swf 的主脚本
   （v29 的商城两页与宝箱补丁在另外两个 tag 里，完整保留）。
2. 给真正要改的可开关地图 ui.dlgMap（sprite cid=4821）缩到 75% 并贴右上角：
   在 sprite 首帧插入 DoAction，挂一次性 onEnterFrame：
   _xscale/_yscale=75；getBounds(_root) 右边缘贴 494、上边缘贴 6；随后 onEnterFrame=undefined。
"""
import struct, zlib, hashlib, sys
sys.path.insert(0, 'work')
from patch_v29b import push, ts, ti, tr, TUNDEF, GETVAR, GETMEM, SETMEM, POP, CALL, ADD2, RET, fn2, prop, getR, rootvar, callm, setprop_on, iter_tags, rebuild_tag, scan_script

SRC = 'work/v29_final.swf'
BASE = 'work/v23_skill.swf'
DST = 'work/v30_final.swf'
SUB = 0x0B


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


def setreg(a, r, expr):
    a.raw(expr); a.raw(b'\x87\x01\x00' + bytes([r]) + bytes([POP]))


def build_align_fn():
    """匿名函数体，r1/r2/r3 为局部寄存器；r2=dlgMap, r3=getBounds(_root)"""
    d = prop(getR('ui'), 'dlgMap')
    a = Asm()
    setreg(a, 2, d)
    a.raw(setprop_on(push(tr(2)), '_xscale', push(ti(75))))
    a.raw(setprop_on(push(tr(2)), '_yscale', push(ti(75))))
    setreg(a, 3, callm(push(tr(2)), 'getBounds', [rootvar()]))
    # d._x = d._x + 494 - b.xMax
    val_x = (push(tr(2), ts('_x')) + bytes([GETMEM]) + push(ti(578)) + bytes([ADD2])  # 578=494+84，补偿 getBounds 含不可见命中区约84
             + prop(push(tr(3)), 'xMax') + bytes([SUB]))
    a.raw(setprop_on(push(tr(2)), '_x', val_x))
    # d._y = d._y + 6 - b.yMin
    val_y = (push(tr(2), ts('_y')) + bytes([GETMEM]) + push(ti(6)) + bytes([ADD2])
             + prop(push(tr(3)), 'yMin') + bytes([SUB]))
    a.raw(setprop_on(push(tr(2)), '_y', val_y))
    # 取消回调，只执行一次
    a.raw(setprop_on(push(tr(2)), 'onEnterFrame', push(TUNDEF)))
    a.raw(bytes([RET]))
    return fn2([], 4, 0, a.build())


def build_doaction():
    d = prop(getR('ui'), 'dlgMap')
    return setprop_on(d, 'onEnterFrame', build_align_fn())


def load_data(fn):
    raw = open(fn, 'rb').read()
    assert raw[:3] == b'CWS', (fn, raw[:3])
    return raw[3], zlib.decompress(raw[8:])


def find_main(data):
    for (hdr, code, bs, ln, end) in iter_tags(data):
        if code == 12 and ln > 1000000:
            return (hdr, code, bs, ln, end)
    raise RuntimeError('main script not found')


def find_sprite(data, cid):
    for (hdr, code, bs, ln, end) in iter_tags(data):
        if code == 39 and ln >= 4 and struct.unpack('<H', data[bs:bs+2])[0] == cid:
            return (hdr, code, bs, ln, end)
    raise RuntimeError('sprite %d not found' % cid)


def first_showframe_rel(data, bs, end):
    q = bs + 4
    while q < end:
        tcl = struct.unpack('<H', data[q:q+2])[0]
        tc = tcl >> 6; tl = tcl & 0x3f
        if tl == 0x3f:
            tl = struct.unpack('<I', data[q+2:q+6])[0]
            hdr_len = 6
        else:
            hdr_len = 2
        if tc == 1:
            return (q - bs)
        q += hdr_len + tl
    raise RuntimeError('no ShowFrame in sprite')


def main():
    v, data = load_data(SRC)
    _, data23 = load_data(BASE)

    # 1) 主脚本整段回退到 v23（保留 v29 的 showShop 与 Gamble tag）
    m29 = find_main(data)
    m23 = find_main(data23)
    print('[main] v29 len=%d -> v23 len=%d' % (m29[3], m23[3]))
    assert data[m29[2]:m29[4]].count(b'\x00miniMap\x00') == 29
    assert data23[m23[2]:m23[4]].count(b'\x00miniMap\x00') == 3
    data = data[:m29[0]] + rebuild_tag(12, bytes(data23[m23[2]:m23[4]])) + data[m29[4]:]

    # 2) dlgMap sprite 首帧插入 DoAction
    sp = find_sprite(data, 4821)
    hdr, code, bs, ln, end = sp
    body = bytes(data[bs:end])
    ins = first_showframe_rel(data, bs, end)
    assert struct.unpack('<HH', body[:4]) == (4821, 2)
    print('[dlgMap] sprite hdr=%d bs=%d len=%d ShowFrame@+%d' % (hdr, bs, ln, ins))
    da = build_doaction()
    st, br = scan_script(da)
    assert all(t in st for (_, _, t) in br), [b for b in br if b[2] not in st]
    da_tag = rebuild_tag(12, da)
    new_body = body[:ins] + da_tag + body[ins:]
    data = data[:hdr] + rebuild_tag(39, new_body) + data[end:]
    print('[dlgMap] DoAction=%d bytes, sprite len %d -> %d' % (len(da), ln, len(new_body)))

    # 全 tag 完整性检查
    cnt = 0
    for t in iter_tags(data): cnt += 1
    outswf = b'CWS' + bytes([v]) + struct.pack('<I', 8 + len(data)) + zlib.compress(bytes(data), 9)
    open(DST, 'wb').write(outswf)
    print('OK tags=%d data=%d swf=%d md5=%s -> %s' % (cnt, len(data), len(outswf), hashlib.md5(outswf).hexdigest(), DST))


if __name__ == '__main__':
    main()
