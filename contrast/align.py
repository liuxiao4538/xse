"""相似度对齐与结构指纹定位（只读，不改文件）。

三种手法，按可靠性排序：
  1. find_shift        全局平移对齐 -> 找平台偏移（已验证 k=-8）
  2. skeleton_similarity 零/非零骨架相似度 -> 消除进度数值差异
  3. locate_by_fingerprint 结构指纹(mask通配会变字节) -> 唯一定位字段
"""
from __future__ import annotations

from dataclasses import dataclass, field

from core.write import read_all


def find_shift(reference: bytes, target: bytes, span: int = 24) -> tuple[int, float]:
    """滑动窗口找字节相似度峰值，返回 (平移量k, 峰值相似度)。"""
    def sim(k: int) -> float:
        if k >= 0:
            a, b = reference[:len(reference) - k], target[k:]
        else:
            a, b = reference[-k:], target[:len(target) + k]
        n = min(len(a), len(b))
        if n <= 0:
            return 0.0
        return sum(1 for i in range(n) if a[i] == b[i]) / n
    best = max(range(-span, span + 1), key=sim)
    return best, sim(best)


def skeleton_similarity(a: bytes, b: bytes, lo: int = 0, hi: int | None = None) -> float:
    """骨架相似度：只比零/非零分布，忽略具体数值（进度差异不影响）。"""
    end = min(len(a), len(b), hi if hi is not None else min(len(a), len(b)))
    if end <= lo:
        return 0.0
    same = sum(1 for i in range(lo, end) if (a[i] == 0) == (b[i] == 0))
    return same / (end - lo)


def locate_by_fingerprint(buf: bytes, template: bytes, wild: set[int],
                          tol: int = 1) -> list[int]:
    """结构指纹定位：template 里 wild 位置的字节当通配，其余按容差匹配。

    返回命中的起始偏移列表。唯一命中 => 可高置信定位字段。
    """
    L = len(template)
    if L <= 0 or L > len(buf):
        return []
    hits = []
    for o in range(0, len(buf) - L + 1):
        bad = 0
        for i in range(L):
            if i in wild:
                continue
            if buf[o + i] != template[i]:
                bad += 1
                if bad > tol:
                    break
        if bad <= tol:
            hits.append(o)
    return hits


@dataclass
class ContrastReport:
    reference_platform: str
    target_platform: str
    shift: int
    shift_similarity: float
    skeleton: float
    candidates: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "reference_platform": self.reference_platform,
            "target_platform": self.target_platform,
            "shift": self.shift,
            "shift_similarity": round(self.shift_similarity, 4),
            "skeleton_similarity": round(self.skeleton, 4),
            "candidates": self.candidates,
            "notes": self.notes,
        }


def contrast(reference_path: str, target_path: str, bspec,
             wild_fields: list[str] | None = None) -> ContrastReport:
    """对两份不同进度/平台的存档做校准，产出候选字段报告。

    wild_fields: 已知会变的字段路径列表（如 player.gold），其字节位置设为通配。
    """
    ref = read_all(reference_path)
    tgt = read_all(target_path)
    rp = bspec.match(ref) or "reference"
    tp = bspec.match(tgt) or "target"

    k, simv = find_shift(ref, tgt)
    skel = skeleton_similarity(ref, tgt)

    # find_shift 的 k 语义：ref[k_off+i] == tgt[i] 时返回 k；
    # k=-8 表示 PC 偏移减 8 得到 Xbox 偏移，正好是 PC->Xbox 的 shift。
    # 不要再叠加平台 shift（那会重复计算，之前误算成 0）。
    net_shift = k

    report = ContrastReport(rp, tp, net_shift, simv, skel)

    # 用 spec 里定义的字段做结构指纹定位（把字段自身宽度设通配）
    wild_fields = wild_fields or [f["path"] for f in bspec.fields]
    for f in bspec.fields:
        if f.get("type") != "u32" or f["path"] not in wild_fields:
            continue
        off = int(f["offset"], 16) if isinstance(f["offset"], str) else int(f["offset"])
        # 取字段前后各 16 字节上下文做模板
        ctx_lo, ctx_hi = max(0, off - 16), off + 20
        template = ref[ctx_lo:ctx_hi]
        wild = set(range(off - ctx_lo, off - ctx_lo + 4))  # u32 宽度通配
        hits = locate_by_fingerprint(tgt, template, wild, tol=2)
        # 命中偏移是 tgt 基准；换算回 reference(PC) 基准需减 net_shift
        report.candidates.append({
            "path": f["path"],
            "label": f.get("label", f["path"]),
            "reference_offset": hex(off),
            "target_hits": [hex(h + 16 - net_shift) for h in hits[:5]],
            "unique": len(hits) == 1,
        })

    if simv < 0.5:
        report.notes.append("字节相似度偏低，可能存在字段重排或加密，建议人工复核")
    for c in report.candidates:
        if not c["unique"]:
            report.notes.append(f"{c['path']} 指纹非唯一命中，不可直接采用")
    return report
