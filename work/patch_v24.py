"""v24（基于 v23）：小地图缩小到原来的 3/4（75%）。
做法：主脚本末尾追加一次性 setInterval 钩子，找到 `_root.ui.miniMap` 后
把 `_xscale` / `_yscale` 设为 75（幂等，已设过就跳过）。
不改任何既有函数体与跳转，风险低。
"""
import struct, zlib, hashlib

SRC = 'work/v23_skill.swf'
DST = 'work/v24_minimap.swf'
raw = open(SRC, 'rb').read()
data = zlib.decompress(raw[8:])

# 定位主脚本 DoAction tag（v23 中 body 起点 6809148）
p = (5 + 4 * (data[0] >> 3) + 7) // 8 + 4
while p < len(data) - 1:
    hdr = p
    cl = struct.unpack('<H', data[p:p+2])[0]; p += 2
    code = cl >> 6; ln = cl & 0x3f
    if ln == 0x3f: ln = struct.unpack('<I', data[p:p+4])[0]; p += 4
    bs = p; body = data[p:p+ln]; p += ln
    if code == 0: break
    if code == 12 and bs == 6809148:
        tag_hdr, tag_code, tag_len = hdr, code, ln
        break
assert tag_code == 12 and bs == 6809148, (tag_code, bs)
sc = body
assert sc[-1] == 0x00

GETVAR, GETMEM, SETMEM, CALL, SM = 0x1C, 0x4E, 0x4F, 0x52, 0x4F
EQ, NOT, IF, JUMP, UNDEF = 0x49, 0x12, 0x9D, 0x99, b'\x96\x01\x00\x03'

def pstr(s):
    b = s.encode('utf-8')
    return b'\x96' + struct.pack('<H', len(b)+2) + b'\x00' + b + b'\x00'
def pint(n): return b'\x96\x05\x00\x07' + struct.pack('<i', n)
def gv(name): return pstr(name) + bytes([GETVAR])
def prop(obj, name): return obj + pstr(name) + bytes([GETMEM])

GLOBAL = gv('_global')
ROOT = gv('_root')
UI = prop(ROOT, 'ui')
MM = prop(UI, 'miniMap')

items = []
def emit(x): items.append(x)
def label(n): items.append(('label', n))
def iff(n): items.append(('if', n))
def jmp(n): items.append(('jump', n))

emit(UI + UNDEF + bytes([EQ, NOT])); iff('END')
emit(MM + UNDEF + bytes([EQ, NOT])); iff('END')
# 已等于 75 则跳过
emit(prop(MM, '_xscale') + pint(75) + bytes([EQ])); iff('END')
emit(MM + pstr('_xscale') + pint(75) + bytes([SETMEM]))
emit(MM + pstr('_yscale') + pint(75) + bytes([SETMEM]))
label('END')
emit(b'\x00')

pos = 0; labels = {}
for it in items:
    if isinstance(it, bytes): pos += len(it)
    elif it[0] == 'label': labels[it[1]] = pos
    else: pos += 5
body_fn = bytearray(); pos = 0
for it in items:
    if isinstance(it, bytes): body_fn += it; pos += len(it)
    elif it[0] == 'label': continue
    else:
        kind, name = it
        off = labels[name] - (pos + 5)
        body_fn += bytes([IF if kind == 'if' else JUMP, 0x02, 0x00]) + struct.pack('<h', off)
        pos += 5
body_fn = bytes(body_fn)

meta = b'__zoomMiniMap\x00' + struct.pack('<H', 0) + bytes([0]) + struct.pack('<H', 0)
define_fn = bytes([0x8E]) + struct.pack('<H', len(meta)) + meta + struct.pack('<H', len(body_fn)) + body_fn

hook = bytearray()
hook += GLOBAL + pstr('__zoomMiniMapFn') + define_fn + bytes([SETMEM])
# _global.__zoomMini = setInterval(_global.__zoomMiniMapFn, 1000)
hook += (GLOBAL + pstr('__zoomMini')
         + prop(GLOBAL, '__zoomMiniMapFn') + pint(1000) + pint(2)
         + GLOBAL + pstr('setInterval') + bytes([CALL, SETMEM]))

new_sc = sc[:-1] + bytes(hook) + b'\x00'
new_data = (data[:tag_hdr] + struct.pack('<H', (12 << 6) | 0x3f) + struct.pack('<I', len(new_sc))
            + new_sc + data[bs+tag_len:])
out = raw[:3] + bytes([raw[3]]) + struct.pack('<I', 8+len(new_data)) + zlib.compress(new_data, 9)
open(DST, 'wb').write(out)
print('hook', len(hook), 'fn body', len(body_fn), 'script', len(sc), '->', len(new_sc))
print('written', DST, len(out), 'MD5', hashlib.md5(out).hexdigest())
