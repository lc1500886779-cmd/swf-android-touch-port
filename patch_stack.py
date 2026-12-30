"""消耗品堆叠补丁：getItem 入包合并（v12_stack.swf）

在 Player.getItem 函数体末尾追加合并逻辑区：
  开头插 3 字节 jump 跳入新区；新区做「同 id + 消耗品 Type 白名单 → inventoryListN[i]+=1 → return」；
  未合并则 jump 回原开头走原找空格流程。codeSize 同步扩容（Ruffle 的函数体 slice 守卫）。
白名单按正向枚举（漏掉某个消耗品只是不堆叠，无害；漏掉装备类型会导致误合并，所以不用排除法）。
寄存器只依赖 reg1(this) 和 reg11(itemObj 参数，全局寄存器)，循环变量走 _global 避免冲突。
"""
import struct
import zlib
import hashlib

SRC = 'work/v11_final.swf'
DST = 'work/v12_stack.swf'

# getItem 定位：Player 脚本内偏移 118244（v9/v11 坐标系一致：等长补丁不改布局）
GETITEM_OFF = 118244    # Player 脚本内偏移（0x8E 声明起点）
CODESIZE_OFF_IN = 118262  # codeSize u16 相对脚本偏移（c3 02 = 707）
BODY_START_IN = 118264    # 函数体起点（原 push 20）
BODY_SIZE = 707

# 白名单：消耗品 Type + 灯的 id
CONSUMABLE_TYPES = ['Potion', 'Crystal', 'Teleporter', 'Book', 'MagicBook']
LAMP_IDS = ['mE', 'mEI', 'mEII']
EQUIP_COUNT = 8  # 装备 Type 排除数量（仅用于注释）

# ---------- 字节码构件 ----------
# 本 SWF 的壳给 >=0x80 的 action 统一加 2 字节长度前缀：opcode + len16 + data。
# Jump/If 同样带 len（data = off16），所以 jump/if 是 5 字节指令。
def push_str(s):
    b = s.encode('utf-8') if isinstance(s, str) else s
    return b'\x96' + struct.pack('<H', len(b) + 2) + b'\x00' + b + b'\x00'

def push_int(n):
    return b'\x96' + struct.pack('<H', 5) + b'\x07' + struct.pack('<i', n)

def push_reg(r):
    return b'\x96' + struct.pack('<H', 2) + b'\x04' + bytes([r])

def push_undef():
    return b'\x96' + struct.pack('<H', 1) + b'\x03'

GETMEMBER = b'\x4e'
SETMEMBER = b'\x4f'
EQ = b'\x47'      # 修正定案：0x47 = Equals2
GREAT = b'\x48'   # 0x48 = Greater2
LESS = b'\x49'    # 0x49 = Less2
NOT = b'\x12'
AND = b'\x10'
OR = b'\x11'
ADD = b'\x0a'
SETVAR = b'\x1d'
GETVAR = b'\x1c'
RET = b'\x3e'

def jump(off):
    # opcode 0x99 + len16(=2) + off16
    return b'\x99' + struct.pack('<H', 2) + struct.pack('<h', off)

def if_(off):
    return b'\x9d' + struct.pack('<H', 2) + struct.pack('<h', off)

# ---------- 生成新区（标签回填） ----------
GI = '_global.__stkI'   # 循环变量
GT = '_global.__stkT'   # 当前 Type 暂存
GD = '_global.__stkD'   # 当前 id 暂存
GM = '_global.__stkM'   # 当前物品暂存

# 结构：
#   GUARD: this.inventoryList == undefined -> BACK
#   INIT: _stkI = 20
#   LOOP: i >= list.length -> EXIT
#         it = list[i]; it == undefined -> NEXT
#         t = it.Type; d = it.id
#         (t in 白名单) or (d in 灯id) -> MERGE ; else NEXT
#   MERGE: it.id == itemObj.id? no -> NEXT
#          listN[i] += 1; RETURN（函数结束，不占格）
#   NEXT: i++; jump LOOP
#   EXIT: jump BACK
#   BACK 是"函数体原开头"（新区之外），由外部回填。

def build_new_logic(back_label):
    # 简单两遍汇编：pass1 记录各标签处字节量，pass2 回填
    # 用占位符函数生成；标签用 dict[str,int] 存绝对区内偏移。
    labels = {}
    fixups = []  # (pos, kind, label)  kind: 'jump' | 'if'
    code = bytearray()

    def emit(b):
        code.extend(b)

    def mark(label):
        labels[label] = len(code)

    def emit_jump(label):
        fixups.append((len(code), 'jump', label))
        code.extend(b'\x99\x02\x00\x00\x00')

    def emit_if(label):
        fixups.append((len(code), 'if', label))
        code.extend(b'\x9d\x02\x00\x00\x00')

    # GUARD: list == undefined -> BACK
    emit(push_reg(1)); emit(push_str('inventoryList')); emit(GETMEMBER)
    emit(push_undef()); emit(EQ); emit_if(back_label)

    # INIT
    emit(push_str(GI)); emit(push_int(20)); emit(SETVAR)

    # LOOP
    mark('LOOP')
    emit(push_str(GI)); emit(GETVAR)
    emit(push_reg(1)); emit(push_str('inventoryList')); emit(GETMEMBER)
    emit(push_str('length')); emit(GETMEMBER)
    emit(LESS); emit(NOT); emit_if('EXIT')

    # it = list[i]  存 GD（id）/GT（Type）暂存
    emit(push_reg(1)); emit(push_str('inventoryList')); emit(GETMEMBER)
    emit(push_str(GI)); emit(GETVAR); emit(GETMEMBER)          # 栈: it
    emit(push_str(GM)); emit(SETVAR)                            # _stkM = it（避免重复取）
    # it == undefined -> NEXT
    emit(push_str(GM)); emit(GETVAR); emit(push_undef()); emit(EQ); emit_if('NEXT')

    # t = it.Type ; d = it.id
    emit(push_str(GM)); emit(GETVAR); emit(push_str('Type')); emit(GETMEMBER)
    emit(push_str(GT)); emit(SETVAR)
    emit(push_str(GM)); emit(GETVAR); emit(push_str('id')); emit(GETMEMBER)
    emit(push_str(GD)); emit(SETVAR)

    # 白名单判定：ok = (t in Types) or (d in Lamps)
    # 第一组初始化 ok = !(t == 'Potion')?? —— 用累计 AND 结构：
    # ok = false; 对每个白名单项: ok = ok or (t == X)；最后 ok or (d == 灯X)
    # AVM1 里用 And/Or 组合：res = c1 or c2 or ... 直接用 Or(0x11) 链接。
    OR = b'\x11'
    def type_eq(x):
        return push_str(GT) + b'\x00'[:-1] + b'' + push_str(x) + EQ + NOT
    # 注意：push_str(GT) 是 _global.__stkT 名字；GETVAR 取值。上面 type_eq 写错了，重写：
    def cond_type(x):
        return push_str(GT) + GETVAR + push_str(x) + EQ
    def cond_lamp(x):
        return push_str(GD) + GETVAR + push_str(x) + EQ

    chain = b''
    for k, x in enumerate(CONSUMABLE_TYPES + LAMP_IDS):
        c = cond_type(x) if k < len(CONSUMABLE_TYPES) else cond_lamp(x)
        if k == 0:
            chain += c
        else:
            chain += OR + c
    emit(chain)          # 栈顶: ok
    emit_if('MERGE')     # ok=true → 合并
    emit_jump('NEXT')    # 否则下一格

    # MERGE: it.id == itemObj.id ? listN[i] += 1 : NEXT
    mark('MERGE')
    emit(push_str(GD)); emit(GETVAR)
    emit(push_reg(11)); emit(push_str('id')); emit(GETMEMBER)
    emit(EQ); emit_if('DO_MERGE')
    emit_jump('NEXT')
    mark('DO_MERGE')
    emit(push_reg(1)); emit(push_str('inventoryListN')); emit(GETMEMBER)
    emit(push_str(GI)); emit(GETVAR)
    emit(push_reg(1)); emit(push_str('inventoryListN')); emit(GETMEMBER)
    emit(push_str(GI)); emit(GETVAR); emit(GETMEMBER)
    emit(push_int(1)); emit(ADD)
    emit(SETMEMBER)
    emit(RET)            # 已合并：函数返回（不占新格）

    # NEXT
    mark('NEXT')
    emit(push_str(GI)); emit(GETVAR); emit(push_int(1)); emit(ADD)
    emit(push_str(GI)); emit(SETVAR)
    emit_jump('LOOP')

    # EXIT
    mark('EXIT')
    emit_jump(back_label)

    # 回填（jump/if 均 5 字节，offset 相对指令结束 pos+5）
    for pos, kind, label in fixups:
        inst_end = pos + 5
        if label == 'BACK':
            # 目标 = 函数体原开头：区起点 = body_start+5+BODY_SIZE，目标 = body_start+5
            # off = -(BODY_SIZE + pos + 5)
            off = -(BODY_SIZE + pos + 5)
        else:
            target = labels[label]
            off = target - inst_end
        code[pos + 3:pos + 5] = struct.pack('<h', off)
    return bytes(code)


def decompress(raw):
    if raw[:3] == b'CWS':
        return zlib.decompress(raw[8:])
    return raw[8:]


def main():
    raw = open(SRC, 'rb').read()
    magic, version = raw[:3], raw[3]
    import probe_lamp
    probe_lamp.PATH = SRC
    from probe_lamp import find_scripts
    data, hits = find_scripts()

    # 动态定位 Player 脚本与其 data 绝对基址
    hs = [x for x in hits if x['kind'] == 'DoInitAction'
          and b'encumbrance0' in x['script'] and len(x['script']) > 100000]
    assert len(hs) == 1, 'Player 脚本定位失败: %d' % len(hs)
    h = hs[0]
    player_base = h['abs'] + 2           # script 相对偏移 0 对应的 data 绝对坐标
    assert h['script'][GETITEM_OFF] == 0x8e, 'getItem 0x8E 不在预期偏移'
    cs_abs = player_base + CODESIZE_OFF_IN
    assert struct.unpack('<H', data[cs_abs:cs_abs + 2])[0] == BODY_SIZE, 'codeSize != 707'
    body_start_abs = player_base + BODY_START_IN

    back = 'BACK'

    new_logic = build_new_logic(back)
    # jump(5字节) 在 body 开头：目标 = 新区起点 = body_start+5+BODY_SIZE
    # offset = 新区起点 - jump指令结束(body_start+5) = BODY_SIZE
    trampoline = jump(BODY_SIZE)

    print('新逻辑字节数:', len(new_logic))
    new_codesize = BODY_SIZE + 5 + len(new_logic)

    new_data = (data[:body_start_abs]
                + trampoline
                + data[body_start_abs:body_start_abs + BODY_SIZE]
                + new_logic
                + data[body_start_abs + BODY_SIZE:])
    new_data = (new_data[:cs_abs]
                + struct.pack('<H', new_codesize)
                + new_data[cs_abs + 2:])
    print('codeSize: %d -> %d' % (BODY_SIZE, new_codesize))

    out = magic + bytes([version]) + struct.pack('<I', 8 + len(new_data)) + zlib.compress(new_data, 9)
    open(DST, 'wb').write(out)
    print('已写出:', DST, '%.1fMB' % (len(out) / 1048576),
          'MD5', hashlib.md5(open(DST, 'rb').read()).hexdigest())


if __name__ == '__main__':
    main()
