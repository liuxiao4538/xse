import glob, os, struct, sys

BASE = sys.argv[1] if len(sys.argv) > 1 else os.environ.get(
    'NIER_SAMPLE_DIR', '/root/.codebuddy/artifact/2f8a7d30-9c21-4f0b-1d98-0e8a56634000/nier')
PC_PATH = os.path.join(BASE, 'pc', 'SlotData_0.dat')
PC = open(PC_PATH, 'rb').read()
XB_FILES = sorted(f for f in glob.glob(BASE + '/**/atoms/*.bin', recursive=True) if os.path.getsize(f) > 200000)
XB = [open(f, 'rb').read() for f in XB_FILES]

def u32(b, o): return struct.unpack_from('<L', b, o)[0] if 0 <= o <= len(b) - 4 else None
def u16str(b, o, n=0x50):
    out = []
    for i in range(o, min(o + n, len(b) - 1), 2):
        c = struct.unpack_from('<H', b, i)[0]
        if c == 0: break
        out.append(chr(c) if 32 <= c < 0x5000 else '?')
    return ''.join(out)

# ---------- 1) 平移对齐 ----------
def sim_shift(a, b, k):
    aa, bb = (a[:len(a)-k], b[k:]) if k >= 0 else (a[-k:], b[:len(b)+k])
    n = min(len(aa), len(bb))
    return sum(1 for i in range(n) if aa[i] == bb[i]) / n

print('=== [1] 全局平移对齐 (PC -> XB) ===')
for i, x in enumerate(XB):
    best = max(range(-24, 25), key=lambda k: sim_shift(PC, x, k))
    print(f'  XB槽{i}: 最佳k={best:+d}  字节相似度={sim_shift(PC,x,best):.4f}')
SHIFT = 8   # xb_off = pc_off - 8

# ---------- 2) 分块结构骨架相似度 ----------
# 骨架 = 只看 零/非零 分布, 忽略具体数值 -> 消除进度差异
def skel_sim(a, b, lo, hi):
    n = min(hi, len(a), len(b))
    cnt = tot = 0
    for i in range(lo, n):
        tot += 1
        if (a[i] == 0) == (b[i] == 0): cnt += 1
    return cnt / tot if tot else 0

print('\n=== [2] 分块结构骨架相似度 (32KB/块, 忽略数值, 找布局固定区) ===')
CH = 0x8000
xb0 = XB[0]
for lo in range(0, 0x40000, CH):
    vals = [skel_sim(PC[8:] if SHIFT > 0 else PC, x, lo, lo + CH) for x in XB]
    avg = sum(vals) / len(vals)
    bar = '#' * int(avg * 20)
    print(f'  PC[0x{lo:05X}-0x{lo+CH:05X}] avg={avg:.3f} {bar}')

# ---------- 3) 通用字段锚点校准 ----------
# 已知锚点: 金币 PC 0x3056C. 其余字段先按公开偏移候选读值, 跨平台交叉验证
print('\n=== [3] 通用字段跨平台校准 (PC偏移 -> XB偏移=PC-8) ===')
FIELDS = [
    ('玩家名',   0x34,   'u16str'),
    ('游戏时间', 0x24,   'u32'),
    ('章节',     0x2C,   'u32'),
    ('金钱',     0x3056C,'u32'),
    ('经验',     0x3871C,'u32'),
    ('武器区首', 0x31D6C,'u32'),
]
def read(fld, b, off):
    if fld == 'u16str': return u16str(b, off)
    return u32(b, off)

hdr = f'  {"字段":<8}{"PC偏移":<10}{"XB偏移":<10}{"PC值":<14}{"XB槽0":<12}{"XB槽1":<12}{"XB槽2":<12}'
print(hdr)
for name, off, typ in FIELDS:
    xoff = off - SHIFT
    pcv = read(typ, PC, off)
    xvs = [read(typ, x, xoff) for x in XB]
    pcv_s = f'"{pcv}"' if isinstance(pcv, str) else str(pcv)
    xv_s = [ (f'"{v}"' if isinstance(v,str) else str(v)) for v in xvs ]
    print(f'  {name:<8}0x{off:<8X}0x{xoff:<8X}{pcv_s:<14}{xv_s[0]:<12}{xv_s[1]:<12}{xv_s[2]:<12}')

# ---------- 4) 进度差异 vs 布局固定的量化 ----------
print('\n=== [4] 进度差异量化: 在不同进度档里, 哪些字节恒为0/恒不变 ===')
n = min(len(PC) - SHIFT, min(len(x) for x in XB))
# 找出所有档都相同的字节位置(布局常量)比例
same_across = 0
for i in range(n):
    vals = [PC[i+SHIFT]] + [x[i] for x in XB]
    if len(set(vals)) == 1: same_across += 1
print(f'  跨平台4档完全相同的字节: {same_across}/{n} = {same_across/n:.1%} (这些是固定布局/常量区)')
print(f'  存在差异的字节: {(n-same_across)/n:.1%} (这些承载进度/数值差异)')

print('\nDONE')
