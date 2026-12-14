"""格式探测：按文件签名、可读文本比例、扩展名综合判断。

只返回"探测结果"，不修改文件。所有读取都是一次性读入内存后立即关闭句柄。
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field


@dataclass
class DetectResult:
    container: str        # plain / gzip / zlib / zip / base64 / hex
    fmt: str              # json / xml / ini / text / sqlite / unknown
    encoding: str = "utf-8"
    confidence: float = 0.0
    notes: list[str] = field(default_factory=list)


_MAGIC = [
    (b"PK\x03\x04", "zip"),
    (b"\x1f\x8b", "gzip"),
    (b"SQLite format 3\x00", "sqlite"),
    (b"\x78\x9c", "zlib"),
    (b"\x78\xda", "zlib"),
    (b"\x78\x01", "zlib"),
]


def _read_all(path: str) -> bytes:
    """一次性读入内存后立即关闭句柄（不长期占用文件）。"""
    with open(path, "rb") as f:
        return f.read()


def detect_path(path: str) -> DetectResult:
    return detect_bytes(_read_all(path), os.path.splitext(path)[1].lower())


def detect_bytes(data: bytes, ext: str = "") -> DetectResult:
    if not data:
        return DetectResult(container="plain", fmt="unknown", confidence=0.0, notes=["empty file"])

    r = DetectResult(container="plain", fmt="unknown")

    # 1) 容器签名
    for magic, name in _MAGIC:
        if data.startswith(magic):
            r.container = name
            r.confidence = 0.9
            r.notes.append(f"magic {name}")
            break

    # 2) 编码层（仅在看起来是文本时判断）
    head = data[:4096]
    if r.container == "plain":
        sample = head
        # UTF-16 BOM
        if sample.startswith(b"\xff\xfe") or sample.startswith(b"\xfe\xff"):
            r.encoding = "utf-16"
            sample = sample[2:]
        try:
            txt = sample.decode(r.encoding, errors="ignore")
            printable = sum(c.isprintable() or c in "\r\n\t" for c in txt)
            ratio = printable / max(len(txt), 1)
            if ratio > 0.85:
                s = txt.lstrip()
                if s.startswith("{"):
                    r.fmt, r.confidence = "json", 0.9
                elif s.startswith("["):
                    # [ 开头既可能是 JSON 数组，也可能是 INI 节名；用解析区分
                    try:
                        json.loads(txt)
                        r.fmt, r.confidence = "json", 0.9
                    except Exception:
                        r.fmt, r.confidence = ("ini", 0.8) if "=" in txt else ("text", 0.5)
                elif s.startswith("<"):
                    r.fmt, r.confidence = "xml", 0.9
                elif ext in (".ini", ".cfg"):
                    r.fmt, r.confidence = "ini", 0.8
                else:
                    r.fmt, r.confidence = "text", 0.6
        except Exception:
            pass

    # 3) 扩展名兜底
    if r.fmt == "unknown":
        ext_map = {".json": "json", ".xml": "xml", ".ini": "ini", ".txt": "text",
                   ".db": "sqlite", ".sqlite": "sqlite", ".sqlite3": "sqlite"}
        if ext in ext_map:
            r.fmt = ext_map[ext]
            r.confidence = max(r.confidence, 0.5)
            r.notes.append(f"by extension {ext}")

    return r
