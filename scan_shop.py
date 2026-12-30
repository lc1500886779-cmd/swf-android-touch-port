"""从 SWF 的字符串常量里找充值/内购相关的内容。
只解析 DoAction / DoInitAction 的 ConstantPool 和 Push 字符串，不碰二进制噪声。
"""
import struct
import zlib
import sys
import re


def decompress(raw):
    sig = raw[:3]
    if sig == b'CWS':
        return zlib.decompress(raw[8:])
    if sig == b'ZWS':
        import lzma
        return lzma.decompress(raw[12:])
    return raw[8:]


def header_end(data):
    nbits = data[0] >> 3
    total_bits = 5 + 4 * nbits
    return (total_bits + 7) // 8 + 4


def add_string(b, out):
    if not b:
        return
    for enc in ('utf-8', 'gbk'):
        try:
            out.append(b.decode(enc))
            return
        except Exception:
            continue
    out.append(b.decode('latin1'))


def parse_pool(arg, out):
    if len(arg) < 2:
        return
    cnt = struct.unpack('<H', arg[0:2])[0]
    for b in arg[2:].split(b'\x00')[:cnt]:
        add_string(b, out)


def parse_push(arg, out):
    i, n = 0, len(arg)
    while i < n:
        t = arg[i]
        i += 1
        if t == 0:
            end = arg.find(b'\x00', i)
            if end < 0:
                break
            add_string(arg[i:end], out)
            i = end + 1
        elif t in (1,):
            i += 4
        elif t in (6,):
            i += 8
        elif t in (2, 3):
            pass
        elif t == 4:
            i += 1
        elif t == 5:
            i += 1
        elif t == 7:
            i += 4
        elif t == 8:
            i += 1
        elif t == 9:
            i += 2
        else:
            break


def parse_actions(body, out):
    i, n = 0, len(body)
    while i < n:
        ac = body[i]
        i += 1
        if ac == 0:
            break
        if ac >= 0x80:
            if i + 2 > n:
                break
            ln = struct.unpack('<H', body[i:i + 2])[0]
            i += 2
            arg = body[i:i + ln]
            i += ln
            if ac == 0x88:
                parse_pool(arg, out)
            elif ac == 0x96:
                parse_push(arg, out)


def main(path):
    raw = open(path, 'rb').read()
    data = decompress(raw)
    pos = header_end(data)
    out = []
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
        if code == 12:
            parse_actions(body, out)
        elif code == 59:
            parse_actions(body[2:], out)
        pos += ln
        if code == 0:
            break
    return out


if __name__ == '__main__':
    strs = main(sys.argv[1])
    uniq = sorted(set(s for s in strs if s.strip()))
    print('字符串总数:', len(strs), ' 去重:', len(uniq))
    kw = ['mochi', 'coin', 'premium', 'buy', 'purchase', 'unlock', 'paid',
          'price', 'shop', 'store', 'chest', 'pack', 'bundle', 'special',
          'premium', 'diamond', 'cash', 'credit', 'promo', 'gift']
    low = [(s, s.lower()) for s in uniq]
    hits = [s for s, l in low if any(k in l for k in kw)]
    print('=== 命中关键词 %d 条 ===' % len(hits))
    for h in sorted(hits):
        print(' ', h[:140])
