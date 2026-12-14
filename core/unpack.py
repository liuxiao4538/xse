"""分层解包：ZIP / Gzip / Zlib / Base64 / Hex / UTF-16。

输入字节，输出解包后的若干候选文本。全部在内存中完成，不持有文件句柄。
每层都做安全限制（解压炸弹、最大尺寸），超限即拒绝。
"""
from __future__ import annotations

import base64
import binascii
import gzip
import io
import json
import zlib
from dataclasses import dataclass, field

MAX_INPUT = 64 * 1024 * 1024      # 64 MB
MAX_EXPANDED = 96 * 1024 * 1024   # 96 MB


class UnpackError(Exception):
    pass


@dataclass
class Unpacked:
    data: bytes
    layers: list[str] = field(default_factory=list)
    name_hint: str = ""


def _guard(data: bytes) -> bytes:
    if len(data) > MAX_INPUT:
        raise UnpackError("input exceeds 64MB limit")
    return data


def unpack(data: bytes, max_depth: int = 8) -> list[Unpacked]:
    """尽量解包，返回所有可解析候选（通常一个）。"""
    data = _guard(data)
    out: list[Unpacked] = []
    _walk(data, [], out, max_depth, 0)
    # 去重
    seen = set()
    uniq = []
    for u in out:
        k = (u.data, tuple(u.layers))
        if k not in seen:
            seen.add(k)
            uniq.append(u)
    return uniq or [Unpacked(data=data)]


def _walk(data: bytes, layers: list[str], out: list[Unpacked], max_depth: int, depth: int) -> None:
    if depth >= max_depth:
        out.append(Unpacked(data=data, layers=layers.copy()))
        return

    # ZIP
    if data[:2] == b"PK":
        try:
            import zipfile
            zf = zipfile.ZipFile(io.BytesIO(data))
            for info in zf.infolist():
                if info.is_dir():
                    continue
                # 防路径穿越
                name = info.filename.replace("\\", "/")
                if name.startswith("/") or ".." in name.split("/"):
                    continue
                content = zf.read(info)
                if len(content) > MAX_EXPANDED:
                    continue
                _walk(content, layers + [f"zip:{info.filename}"], out, max_depth, depth + 1)
            return
        except Exception:
            pass

    # Gzip
    if data[:2] == b"\x1f\x8b":
        try:
            d = gzip.decompress(data)
            if len(d) <= MAX_EXPANDED:
                _walk(d, layers + ["gzip"], out, max_depth, depth + 1)
                return
        except Exception:
            pass

    # Zlib
    if data[:1] == b"\x78":
        try:
            d = zlib.decompress(data)
            if len(d) <= MAX_EXPANDED:
                _walk(d, layers + ["zlib"], out, max_depth, depth + 1)
                return
        except Exception:
            pass

    # Base64 / Hex（仅当整段看起来是编码且可解码出可读文本）
    if data and all(c in b" \t\r\nABCDEFabcdef0123456789+/=" for c in data[:4096]):
        for label, fn in (("base64", _try_b64), ("hex", _try_hex)):
            try:
                d = fn(data)
                if d and _printable_ratio(d) > 0.8:
                    _walk(d, layers + [label], out, max_depth, depth + 1)
                    break
            except Exception:
                pass

    # UTF-16 with BOM → utf-8 bytes
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        try:
            txt = data[2:].decode("utf-16", errors="strict")
            d = txt.encode("utf-8")
            _walk(d, layers + ["utf16->utf8"], out, max_depth, depth + 1)
            return
        except Exception:
            pass

    out.append(Unpacked(data=data, layers=layers.copy()))


def _printable_ratio(data: bytes) -> float:
    try:
        txt = data.decode("utf-8", errors="ignore")
    except Exception:
        return 0.0
    good = sum(c.isprintable() or c in "\r\n\t" for c in txt)
    return good / max(len(txt), 1)


def _try_b64(data: bytes) -> bytes:
    s = b"".join(data.split())
    if len(s) % 4:
        s += b"=" * (4 - len(s) % 4)
    return base64.b64decode(s, validate=True)


def _try_hex(data: bytes) -> bytes:
    s = b"".join(data.split())
    if len(s) % 2:
        raise ValueError("odd hex")
    return binascii.unhexlify(s)
