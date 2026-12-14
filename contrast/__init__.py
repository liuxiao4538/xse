"""降级校准：spec 签名不命中时，用相似度对齐 + 结构指纹定位字段。

复用 contrast_test.py 三轮实证的逻辑，产出候选字段供人工确认后固化成 spec。
不自动写值——校准结果只做定位建议，避免章节字段（0xFFFFFFFF）那类误判。
"""
from .align import find_shift, skeleton_similarity, locate_by_fingerprint, ContrastReport
