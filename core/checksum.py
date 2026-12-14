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


# ---- 可插拔校验和钩子 ----------------------------------------------------
# 现状：游戏级校验算法（如尼尔的 SteamID/XUID 绑定 + 三槽共用特征码）
# 尚未逆向，spec 里 checksum.status="unverified"。此时一律直通，不 guessing。
# 逆向出算法后，用 register() 注入 (read_offset, recipe, write_offset) 三元组，
# 编辑流水线会自动在写回前重算。这是 C 方案"校验和留空位"的落点。
_CHECKSUM_HOOKS: dict[str, dict] = {}


def register(game_id: str, read_offset: int, recipe: str,
             write_offset: int | None = None, payload_range: tuple[int, int] | None = None) -> None:
    """注册某游戏的校验和方案。recipe 必须是 RECIPES 里的键。"""
    if recipe not in RECIPES:
        raise ValueError(f"unknown recipe: {recipe}")
    _CHECKSUM_HOOKS[game_id] = {
        "read_offset": read_offset, "recipe": recipe,
        "write_offset": write_offset if write_offset is not None else read_offset,
        "payload_range": payload_range,
    }


def has_hook(game_id: str) -> bool:
    return game_id in _CHECKSUM_HOOKS


def reseal(game_id: str, data: bytearray) -> bool:
    """按已注册方案重算并写回校验字段。未注册返回 False（直通，不改字节）。"""
    hook = _CHECKSUM_HOOKS.get(game_id)
    if not hook:
        return False
    lo, hi = hook["payload_range"] or (0, len(data))
    value = RECIPES[hook["recipe"]](bytes(data[lo:hi]))
    struct.pack_into("<L", data, hook["write_offset"], value & 0xFFFFFFFF)
    return True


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
