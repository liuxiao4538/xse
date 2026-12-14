"""校验和计算与还原。

常见存档校验算法：CRC32 / MD5 / FNV-1a / Adler32 / Sum32。
用于"重算校验"与"差分定位"（byte-rosetta 的 seal search 简化版）。
"""
from __future__ import annotations

import binascii
import hashlib
import struct
import zlib
from typing import Callable

Recipe = Callable[[bytes], int]


def crc32(data: bytes) -> int:
    return zlib.crc32(data) & 0xFFFFFFFF


def md5_32(data: bytes) -> int:
    """MD5 前 4 字节，按小端还原为 u32。"""
    return struct.unpack("<L", hashlib.md5(data).digest()[:4])[0]


def fnv1a32(data: bytes) -> int:
    h = 0x811C9DC5
    for b in data:
        h ^= b
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h


def adler32(data: bytes) -> int:
    return zlib.adler32(data) & 0xFFFFFFFF


def sum32(data: bytes) -> int:
    return sum(data) & 0xFFFFFFFF


def xor8(data: bytes) -> int:
    h = 0
    for b in data:
        h ^= b
    return h & 0xFF


RECIPES: dict[str, Recipe] = {
    "crc32": crc32,
    "md5_32": md5_32,
    "fnv1a32": fnv1a32,
    "adler32": adler32,
    "sum32": sum32,
    "xor8": xor8,
}


def find_recipe(target: int, payload: bytes, width: int = 4, endian: str = "<") -> list[str]:
    """给出 payload，找出哪种算法算出的值等于 target（按指定宽度/字节序）。"""
    hits: list[str] = []
    for name, fn in RECIPES.items():
        v = fn(payload)
        if width == 1:
            packed = struct.pack("<B", v & 0xFF)
        elif width == 2:
            packed = struct.pack(endian + "H", v & 0xFFFF)
        else:
            packed = struct.pack(endian + "L", v & 0xFFFFFFFF)
        if struct.unpack(endian + {1: "B", 2: "H", 4: "L"}[width], packed[:width])[0] == target:
            hits.append(name)
    return hits
