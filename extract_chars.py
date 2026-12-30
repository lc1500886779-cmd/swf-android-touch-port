"""从 SWF 里挖出游戏真正用到的汉字。
只解析 DoAction / DoInitAction 里的 ActionConstantPool 和 Push 字符串，
不碰二进制随机字节 —— 那会把噪声当成汉字。
"""
import struct
import zlib
import sys


def decompress(raw):
    sig = raw[:3]
    if sig == b'CWS':
        return zlib.decompress(raw[8:])
    if sig == b'ZWS':
        import lzma
        return lzma.decompress(raw[12:])
    return raw[8:]


def header_end(data):
    """跳过头部的 RECT / frameRate / frameCount"""
    nbits = data[0] >> 3
    total_bits = 5 + 4 * nbits
    nbytes = (total_bits + 7) // 8
    return nbytes + 4


def parse_pool(arg, out):
    if len(arg) < 2:
        return
    cnt = struct.unpack('<H', arg[0:2])[0]
    parts = arg[2:].split(b'\x00')
    for b in parts[:cnt]:
        decode(b, out)


def parse_push(arg, out):
    i, n = 0, len(arg)
    while i < n:
        t = arg[i]
        i += 1
        if t == 0:  # 字符串，以 0 结尾
            end = arg.find(b'\x00', i)
            if end < 0:
                break
            decode(arg[i:end], out)
            i = end + 1
        elif t in (1, 6):  # float / double
            i += 4 if t == 1 else 8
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


def decode(b, out):
    if not b:
        return
    for enc in ('utf-8', 'gbk'):
        try:
            s = b.decode(enc)
            break
        except Exception:
            s = None
    if not s:
        return
    for ch in s:
        if '\u4e00' <= ch <= '\u9fff':
            out.add(ch)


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
    out = set()
    tags = {}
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
        tags[code] = tags.get(code, 0) + 1
        if code == 12:
            parse_actions(body, out)
        elif code == 59:          # DoInitAction：前面 2 字节是 sprite id
            parse_actions(body[2:], out)
        elif code == 34:          # DefineButton2：先跳到 action 偏移再解析
            if len(body) >= 4:
                action_off = struct.unpack('<H', body[3:5] if len(body) >= 5 else b'\x00\x00')[0]
                if 0 < action_off < len(body):
                    parse_actions(body[action_off:], out)
        elif code == 7:            # DefineButton
            pass
        elif code == 34:           # DefineButton2（按钮里也有 action）
            pass
        pos += ln
        if code == 0:
            break
    return out, tags


if __name__ == '__main__':
    chars, tags = main(sys.argv[1])
    text = ''.join(sorted(chars))
    with open(sys.argv[2], 'w', encoding='utf-8') as f:
        f.write(text)
    print('唯一汉字数:', len(chars))
    print('DoAction 标签数:', tags.get(12, 0), ' DoInitAction:', tags.get(59, 0))
    print('样例:', text[:50])
