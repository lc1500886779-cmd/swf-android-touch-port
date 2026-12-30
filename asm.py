"""AS2 字节码编辑器：支持在函数内插入指令，并自动重算所有相对跳转。

只处理一层（不进嵌套函数体），够用于改 Enemy.dropItem 这种线性逻辑。
"""
import struct
import zlib
import sys

# ---------- 指令长度表（>=0x80 的都有 UI16 长度前缀） ----------
# AS2 规范特例：这两个 code >= 0x80 但没有 UI16 长度字段
#   0x87 StoreRegister：1 字节寄存器号
#   0x9E Call：无参数
NO_LENGTH = set()      # 实测本文件所有 >=0x80 的指令都带长度字段
ARG_SIZE = {}


def action_len(code, arg_len):
    if code in NO_LENGTH:
        return 1 + ARG_SIZE[code]
    return 1 + (3 + arg_len if code >= 0x80 else 0)


class Ins:
    """一条指令：code + 参数（不含 Push 的内容解析）"""
    def __init__(self, code, arg=b'', pos=0):
        self.code = code
        self.arg = arg
        self.pos = pos

    @property
    def size(self):
        return action_len(self.code, len(self.arg))

    def to_bytes(self):
        if self.code in NO_LENGTH:
            return bytes([self.code]) + self.arg[:ARG_SIZE[self.code]]
        if self.code >= 0x80:
            return bytes([self.code]) + struct.pack('<H', len(self.arg)) + self.arg
        return bytes([self.code])


def parse_actions(body):
    """把一段 action 流解析成 Ins 列表（遇到 0x00 结束）"""
    out = []
    i, n = 0, len(body)
    while i < n:
        pos = i
        code = body[i]
        i += 1
        if code == 0:
            out.append(Ins(0, b'', pos))
            break
        if code in NO_LENGTH:
            sz = ARG_SIZE[code]
            arg = body[i:i + sz]
            i += sz
            out.append(Ins(code, arg, pos))
        elif code >= 0x80:
            if i + 2 > n:
                break
            ln = struct.unpack('<H', body[i:i + 2])[0]
            i += 2
            arg = body[i:i + ln]
            i += ln
            out.append(Ins(code, arg, pos))
        else:
            out.append(Ins(code, b'', pos))
    return out


def relayout(ins_list):
    """重排偏移，并把 jump/if 的相对偏移改成指向原来的目标指令。"""
    # 1. 记录旧位置（重排会改写 pos，必须留一份原始值）
    old_positions = [it.pos for it in ins_list]
    old_size = [it.size for it in ins_list]

    # 2. 把跳转偏移换算成绝对目标位置
    for it in ins_list:
        if it.code in (0x99, 0x9D) and len(it.arg) >= 2:
            off = struct.unpack('<h', it.arg[:2])[0]
            it._target_old = it.pos + it.size + off

    # 3. 计算新位置
    new_pos = 0
    for it in ins_list:
        it.pos = new_pos
        new_pos += it.size
    total = new_pos

    # 4. 目标绝对位置 -> 新位置
    def map_target(t):
        if t >= total:
            return total
        for idx, op_pos in enumerate(old_positions):
            if op_pos <= t < op_pos + old_size[idx]:
                return ins_list[idx].pos
        for idx, op_pos in enumerate(old_positions):
            if op_pos >= t:
                return ins_list[idx].pos
        return total

    for it in ins_list:
        t = getattr(it, '_target_old', None)
        if t is None:
            continue
        new_target = map_target(t)
        it.arg = struct.pack('<h', new_target - (it.pos + it.size))
        it._target_old = None
    return total


def assemble(ins_list):
    return b''.join(it.to_bytes() for it in ins_list)


# ---------- Push 构造 ----------
def push(*items):
    """构造一条 push，items 可以是 str / int"""
    payload = b''
    for v in items:
        if isinstance(v, str):
            payload += bytes([0]) + v.encode('utf-8') + b'\x00'
        elif isinstance(v, int):
            payload += bytes([7]) + struct.pack('<i', v)
        else:
            raise TypeError(type(v))
    return Ins(0x96, payload)


CODE = {
    'getMember': 0x4E, 'setMember': 0x4F, 'getVar': 0x1C, 'setVar': 0x1D,
    'callMethod': 0x52, 'callFn': 0x3D, 'newObject': 0x40,
    'pop': 0x17, 'return': 0x3E, 'lt': 0x49, 'gt': 0x67,
    'eq2': 0x4A, 'not': 0x12, 'random': 0x30, 'initArray': 0x42,
    'duplicate': 0x4D, 'storeReg': 0x87, 'if': 0x9D, 'jump': 0x99,
    'add2': 0x48, 'int': 0x18, 'inc': 0x50,
}


def op(name, arg=b''):
    return Ins(CODE[name], arg)
