"""极简 AS2 字节码反汇编器：把 ActionRecord 还原成可读的指令序列。
目的不是完整反编译，而是看清 openMe / randomItem 这类函数的判定流程。
"""
import struct
import zlib
import sys

PUSH_TYPES = {0: 'str', 1: 'float', 2: 'null', 3: 'undef', 4: 'reg', 5: 'bool',
              6: 'double', 7: 'int', 8: 'c8', 9: 'c16'}

NAMES = {
    0x04: 'NextFrame', 0x05: 'PrevFrame', 0x06: 'Play', 0x07: 'Stop',
    0x0A: 'Add', 0x0B: 'Subtract', 0x0C: 'Multiply', 0x0D: 'Divide',
    0x0E: 'Modulo', 0x0F: 'Not', 0x10: 'And', 0x11: 'Or', 0x12: 'Not2',
    0x13: 'StringEquals', 0x14: 'StringLength', 0x15: 'StringExtract',
    0x17: 'Pop', 0x18: 'ToInteger', 0x1C: 'GetVariable', 0x1D: 'SetVariable',
    0x20: 'SetTarget2', 0x21: 'StringAdd', 0x22: 'GetProperty',
    0x23: 'SetProperty', 0x24: 'CloneSprite', 0x25: 'RemoveSprite',
    0x26: 'Trace', 0x27: 'StartDrag', 0x28: 'EndDrag',
    0x30: 'Random', 0x31: 'MBStringLength', 0x32: 'CharToAscii',
    0x34: 'GetTime', 0x35: 'MBStringExtract', 0x36: 'MBCharToAscii',
    0x37: 'MBAsciiToChar', 0x3A: 'Delete', 0x3B: 'Delete2',
    0x3C: 'DefineLocal', 0x3D: 'CallFunction', 0x3E: 'Return',
    0x3F: 'Modulo2', 0x40: 'NewObject', 0x42: 'InitArray',
    0x43: 'InitObject', 0x44: 'TypeOf', 0x45: 'TargetPath',
    0x47: 'Enumerate', 0x48: 'Add2', 0x49: 'Less2', 0x4A: 'Equals2',
    0x4B: 'ToNumber', 0x4C: 'ToString', 0x4D: 'PushDuplicate',
    0x4E: 'GetMember', 0x4F: 'SetMember', 0x50: 'Increment',
    0x51: 'Decrement', 0x52: 'CallMethod', 0x53: 'NewMethod',
    0x54: 'InstanceOf', 0x55: 'Enumerate2', 0x60: 'BitAnd',
    0x61: 'BitOr', 0x62: 'BitXor', 0x63: 'BitLShift', 0x64: 'BitRShift',
    0x65: 'BitURShift', 0x66: 'StrictEquals', 0x67: 'Greater',
    0x68: 'StringGreater', 0x69: 'Extends', 0x81: 'GotoFrame',
    0x83: 'GetURL', 0x87: 'StoreRegister', 0x88: 'ConstantPool',
    0x8A: 'WaitForFrame', 0x8B: 'SetTarget', 0x8C: 'GoToLabel',
    0x8D: 'WaitForFrame2', 0x94: 'With', 0x96: 'Push',
    0x99: 'Jump', 0x9A: 'GetURL2', 0x9B: 'DefineFunction2',
    0x9D: 'If', 0x9E: 'Call', 0x9F: 'GotoFrame2',
}

RESERVED = {
    0x04: 'nextFrame', 0x06: 'play', 0x07: 'stop', 0x0A: 'add',
    0x0B: 'sub', 0x0C: 'mul', 0x0D: 'div', 0x0E: 'mod', 0x0F: 'not',
    0x10: 'and', 0x11: 'or', 0x12: 'not', 0x13: 'eq', 0x17: 'pop',
    0x18: 'int', 0x1C: 'getVar', 0x1D: 'setVar', 0x21: 'concat',
    0x22: 'getProp', 0x23: 'setProp', 0x25: 'removeSprite', 0x26: 'trace',
    0x30: 'random', 0x3D: 'callFn', 0x3E: 'return', 0x42: 'array',
    0x43: 'object', 0x47: 'for..in', 0x48: 'add2', 0x49: 'lt',
    0x4A: 'eq2', 0x4B: 'num', 0x4C: 'str', 0x4E: 'getMember',
    0x4F: 'setMember', 0x50: 'inc', 0x51: 'dec', 0x52: 'callMethod',
    0x60: 'bitAnd', 0x61: 'bitOr', 0x63: 'shl', 0x64: 'shr',
    0x66: 'strictEq', 0x67: 'gt', 0x99: 'jump', 0x9D: 'if',
}


def decompress(raw):
    if raw[:3] == b'CWS':
        return zlib.decompress(raw[8:])
    if raw[:3] == b'ZWS':
        import lzma
        return lzma.decompress(raw[12:])
    return raw[8:]


def header_end(data):
    nbits = data[0] >> 3
    return (5 + 4 * nbits + 7) // 8 + 4


def parse_push(arg, pool, out):
    i, n = 0, len(arg)
    while i < n:
        t = arg[i]
        i += 1
        if t == 0:
            end = arg.find(b'\x00', i)
            if end < 0:
                break
            v = arg[i:end]
            try:
                v = v.decode('utf-8')
            except Exception:
                try:
                    v = v.decode('gbk')
                except Exception:
                    v = v.decode('latin1')
            out.append('"%s"' % v)
            i = end + 1
        elif t == 1:
            out.append(str(round(struct.unpack('<f', arg[i:i + 4])[0], 3)))
            i += 4
        elif t == 2:
            out.append('null')
        elif t == 3:
            out.append('undefined')
        elif t == 4:
            out.append('reg%d' % arg[i])
            i += 1
        elif t == 5:
            out.append('true' if arg[i] else 'false')
            i += 1
        elif t == 6:
            out.append(str(struct.unpack('<d', arg[i:i + 8])[0]))
            i += 8
        elif t == 7:
            out.append(str(struct.unpack('<i', arg[i:i + 4])[0]))
            i += 4
        elif t == 8:
            idx = arg[i]
            i += 1
            out.append('pool[%d]="%s"' % (idx, pool[idx] if idx < len(pool) else '?'))
        elif t == 9:
            idx = struct.unpack('<H', arg[i:i + 2])[0]
            i += 2
            out.append('pool[%d]="%s"' % (idx, pool[idx] if idx < len(pool) else '?'))
        else:
            out.append('<bad push type %d>' % t)
            break


def disasm(body, pool):
    i, n = 0, len(body)
    lines = []
    while i < n:
        start = i
        ac = body[i]
        i += 1
        if ac == 0:
            lines.append('%06d (1) end' % start)
            break
        if ac >= 0x80:
            if i + 2 > n:
                break
            ln = struct.unpack('<H', body[i:i + 2])[0]
            i += 2
            arg = body[i:i + ln]
            i += ln
            tag = '%06d (%d) ' % (start, i - start)
            if ac == 0x96:
                ops = []
                parse_push(arg, pool, ops)
                lines.append(tag + 'push ' + ' '.join(ops))
            elif ac == 0x99:
                off = struct.unpack('<h', arg[:2])[0] if len(arg) >= 2 else 0
                lines.append(tag + 'jump %+d' % off)
            elif ac == 0x9D:
                off = struct.unpack('<h', arg[:2])[0] if len(arg) >= 2 else 0
                lines.append(tag + 'if %+d' % off)
            elif ac == 0x88:
                lines.append(tag + 'constantPool')
            elif ac == 0x87:
                lines.append(tag + ('storeReg %d' % arg[0] if arg else 'storeReg'))
            elif ac == 0x8E:
                # defineFunction2: name, params..., bodySize(UI16), code
                body_size = struct.unpack('<H', arg[-2:])[0] if len(arg) >= 2 else 0
                lines.append(tag + 'defineFunction2 bodySize=%d' % body_size)
            else:
                lines.append(tag + '%s  %s' % (NAMES.get(ac, hex(ac)), arg[:20].hex() if arg else ''))
        else:
            lines.append('%06d (1) %s' % (start, RESERVED.get(ac, 'op_%02x' % ac)))
    return lines


def main(path, needle):
    raw = open(path, 'rb').read()
    data = decompress(raw)
    pos = header_end(data)
    while pos < len(data) - 1:
        code_len = struct.unpack('<H', data[pos:pos + 2])[0]
        pos += 2
        code = code_len >> 6
        ln = code_len & 0x3f
        if ln == 0x3f:
            if pos + 4 > len(data):
                break
            ln = struct.unpack('<I', data[pos:pos + 4])[0]
            pos += 4
        body = data[pos:pos + ln]
        pos += ln
        if code == 0:
            break
        if code not in (12, 59):
            continue
        script = body[2:] if code == 59 else body
        # 先收集这个脚本里的常量池
        pool = []
        j, m = 0, len(script)
        while j < m:
            ac = script[j]
            j += 1
            if ac == 0:
                break
            if ac >= 0x80:
                if j + 2 > m:
                    break
                l = struct.unpack('<H', script[j:j + 2])[0]
                j += 2
                a = script[j:j + l]
                j += l
                if ac == 0x88 and len(a) >= 2:
                    cnt = struct.unpack('<H', a[0:2])[0]
                    pool = []
                    for b in a[2:].split(b'\x00')[:cnt]:
                        try:
                            pool.append(b.decode('utf-8'))
                        except Exception:
                            try:
                                pool.append(b.decode('gbk'))
                            except Exception:
                                pool.append(b.decode('latin1'))
        if needle in pool:
            print('=== 命中：DoInitAction/DoAction（%d 字节），常量池 %d 项 ===' % (len(script), len(pool)))
            for L in disasm(script, pool):
                print('  ' + L)
            return
    print('未找到包含 %s 的脚本' % needle)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else 'openMe')
