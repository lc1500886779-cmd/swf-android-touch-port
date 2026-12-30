"""v21（基于 v20）：修复第 1 章剧情场景 newSceneChapter1_1 未触发导致的卡关。
根因：存档 chapter=1/phase=3 是 newSceneChapter1_1 的触发节点，但触发依赖
      qcm.onEnterFrame 里 _currentframe == _totalframes-3 的精确帧判断，
      Ruffle 下跳帧会漏掉，剧情永远不播、NPC 不给下一步、第 4 层之后不通。
改动（两处，均不动存档数值、不跳过剧情）：
  A) qcm.onEnterFrame 精确帧判断 equals2(0x49) -> less2(0x48)（1 字节，等长）：
     改成「只要 qcm 开始播放（cf < tf-3）就触发」；触发后 gotoAndStop(tf-2,1)
     使 cf=tf-2，条件不再成立，天然防重复。
  B) 主脚本 DoAction @6808179 末尾追加一次性 setInterval 补播钩子：
     读档后若 chapter==1 && phase==3 && ui.scene 未播，则自动调用
     _root.newSceneChapter1_1()，并 clearInterval + 置标志防重复。
"""
import struct, zlib, hashlib

SRC = 'work/v20_final.swf'
DST = 'work/v21_scene.swf'
raw = open(SRC, 'rb').read()
data = bytearray(zlib.decompress(raw[8:]))

# ---- 定位主脚本 tag ----
p = (5 + 4 * (data[0] >> 3) + 7) // 8 + 4
while p < len(data) - 1:
    hdr = p
    cl = struct.unpack('<H', data[p:p+2])[0]; p += 2
    code = cl >> 6; ln = cl & 0x3f
    if ln == 0x3f: ln = struct.unpack('<I', data[p:p+4])[0]; p += 4
    bs = p; body = data[p:p+ln]; p += ln
    if code == 0: break
    if code == 12 and bs == 6808179:
        tag_hdr, tag_body, tag_len = hdr, bs, ln
        break
assert tag_body == 6808179
sc = bytearray(data[tag_body:tag_body+tag_len])
assert sc[-1] == 0x00  # End

# ---- A) 1 字节修正：qcm.onEnterFrame 帧比较 ----
assert sc[61520] == 0x49 and sc[61521] == 0x12 and sc[61522] == 0x9D
sc[61520] = 0x48  # Equals2 -> Less2
print('A) qcm frame check 0x49 -> 0x48 @script 61520 (abs', tag_body+61520, ')')

# ---- B) 构造补播钩子 ----
def pstr(s):
    b = s.encode('utf-8')
    return b'\x96' + struct.pack('<H', len(b)+2) + b'\x00' + b + b'\x00'
def pint(n):
    return b'\x96' + struct.pack('<H', 5) + b'\x07' + struct.pack('<i', n)
UNDEF = b'\x96\x01\x00\x03'
GV, GM, SM, CALL, POP = 0x1C, 0x4E, 0x4F, 0x52, 0x17
EQ, NOT = 0x49, 0x12

def gv(name): return pstr(name) + bytes([GV])
def prop(obj, name): return obj + pstr(name) + bytes([GM])
def call0(obj, method): return pint(0) + obj + pstr(method) + bytes([CALL, POP])
def call1(arg0, obj, method): return arg0 + pint(1) + obj + pstr(method) + bytes([CALL, POP])

items = []
def emit(x): items.append(x)
def label(n): items.append(('label', n))
def iff(n): items.append(('if', n))
def jmp(n): items.append(('jump', n))

ROOT = gv('_root')
GLOBAL = gv('_global')
GAME = prop(ROOT, 'game')
MAP = prop(GAME, 'map')
PLAYER = prop(MAP, 'player')
UI = prop(ROOT, 'ui')

# 守卫：等游戏数据就绪
for expr in [GAME, MAP, PLAYER, UI]:
    emit(expr + UNDEF + bytes([EQ, NOT]))
    iff('END')
emit(prop(PLAYER, 'chapter') + pint(1) + bytes([EQ, NOT]))
iff('END')
emit(prop(PLAYER, 'phase') + pint(3) + bytes([EQ, NOT]))
iff('END')
emit(prop(UI, 'scene') + UNDEF + bytes([EQ, NOT]))
iff('END')
emit(prop(GLOBAL, '__arcuzFixDone') + UNDEF + bytes([EQ, NOT]))
iff('END')

# 执行一次并防重复
emit(GLOBAL + pstr('__arcuzFixDone') + pint(1) + bytes([SM]))
emit(call1(prop(GLOBAL, '__arcuzFix'), GLOBAL, 'clearInterval'))
emit(call0(ROOT, 'newSceneChapter1_1'))
label('END')
emit(b'\x00')  # function End

# 汇编跳转
pos = 0; labels = {}
for it in items:
    if isinstance(it, bytes): pos += len(it)
    elif it[0] == 'label': labels[it[1]] = pos
    else: pos += 5
body = bytearray(); pos = 0
for it in items:
    if isinstance(it, bytes): body += it; pos += len(it)
    elif it[0] == 'label': continue
    else:
        kind, name = it
        off = labels[name] - (pos + 5)
        body += bytes([0x9D if kind == 'if' else 0x99, 0x02, 0x00]) + struct.pack('<h', off)
        pos += 5
body = bytes(body)

# DefineFunction2 "__arcuzFixFn"
meta = b'__arcuzFixFn\x00' + struct.pack('<H', 0) + bytes([0]) + struct.pack('<H', 0)
define_fn = bytes([0x8E]) + struct.pack('<H', len(meta)) + meta + struct.pack('<H', len(body)) + body

hook = b''
hook += GLOBAL + pstr('__arcuzFixFn') + define_fn + bytes([SM])
hook += (GLOBAL + pstr('__arcuzFix')
         + prop(GLOBAL, '__arcuzFixFn') + pint(1000) + pint(2)
         + GLOBAL + pstr('setInterval') + bytes([CALL, SM]))

# 替换主脚本：去掉末尾 End，追加 hook 后再补 End
new_sc = bytes(sc[:-1]) + hook + b'\x00'
print('B) hook bytes', len(hook), 'fn body', len(body), 'script', len(sc), '->', len(new_sc))

# 写回 data（先 A 已在 sc 上；B 改 tag 长度；后续 tag 整体顺移）
new_data = (bytes(data[:tag_hdr])
            + struct.pack('<H', (12 << 6) | 0x3F) + struct.pack('<I', len(new_sc)) + new_sc
            + bytes(data[tag_body+tag_len:]))

out = raw[:3] + bytes([raw[3]]) + struct.pack('<I', 8+len(new_data)) + zlib.compress(new_data, 9)
open(DST, 'wb').write(out)
print('written', DST, len(out), 'MD5', hashlib.md5(out).hexdigest())
