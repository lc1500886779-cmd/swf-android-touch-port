"""把中文字体裁成只含游戏用字的子集，体积从 9.4MB 降到 1-2MB。"""
import sys
import os
from fontTools import subset


def gb2312_level1():
    """GB2312 全部汉字（0xB0-0xF7），一级 3755 + 二级 3008，共 6763 字"""
    out = []
    for hi in range(0xB0, 0xF8):
        for lo in range(0xA1, 0xFF):
            try:
                out.append(bytes([hi, lo]).decode('gb2312'))
            except Exception:
                pass
    return out


def gb2312_symbols():
    """GB2312 符号区（0xA1-0xA9），含中文标点、数字序号等"""
    out = []
    for hi in range(0xA1, 0xAA):
        for lo in range(0xA1, 0xFF):
            try:
                out.append(bytes([hi, lo]).decode('gb2312'))
            except Exception:
                pass
    return out


def main(src, chars_file, dst):
    game_chars = open(chars_file, encoding='utf-8').read()
    chars = set(game_chars)
    chars |= set(gb2312_level1())
    chars |= set(gb2312_symbols())
    chars |= set(chr(c) for c in range(0x20, 0x7F))  # ASCII
    chars |= set('　·—…‘’“”《》〈〉【】')

    text = ''.join(sorted(chars))
    print('子集字符数:', len(chars))

    options = subset.Options()
    # 保守策略：只裁字形，不动排版表结构。激进裁剪会让 Ruffle 的字体解析器吐不出来。
    options.drop_tables = []
    options.notdef_outline = True
    options.recalc_bounds = True
    options.name_IDs = ['*']
    options.name_legacy = True
    options.name_languages = ['*']

    font = subset.load_font(src, options)
    subsetter = subset.Subsetter(options)
    subsetter.populate(text=text)
    subsetter.subset(font)
    subset.save_font(font, dst, options)

    before = os.path.getsize(src) / 1048576
    after = os.path.getsize(dst) / 1048576
    print('%s  %.1fMB -> %.2fMB  (省 %.0f%%)' % (os.path.basename(dst), before, after, (1 - after / before) * 100))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3])
