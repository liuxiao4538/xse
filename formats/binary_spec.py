"""二进制 spec 适配器：按 games/<game>/spec.json 的偏移读写定长存档。

这是 C 方案（混合两层）的快路径：签名命中 -> 用预置偏移直接读写。
签名不命中 -> 交给 contrast 模块降级校准，不猜测写值。
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

from formats import Document, Field


def _off(v) -> int:
    return int(v, 16) if isinstance(v, str) and v.lower().startswith("0x") else int(v)


@dataclass
class BinarySpec:
    """把 spec.json 的二进制部分展开成可执行定义。"""
    spec_id: str
    adapter: str
    platforms: dict
    fields: list[dict]
    regions: list[dict]
    blacklist: list[dict]
    checksum: dict
    write: dict
    raw: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict) -> "BinarySpec":
        if d.get("adapter") != "binary_spec":
            raise ValueError("not a binary_spec spec")
        return cls(
            spec_id=d.get("id", "?"), adapter=d["adapter"],
            platforms=d.get("platforms", {}), fields=d.get("fields", []),
            regions=d.get("regions", []), blacklist=d.get("blacklist", []),
            checksum=d.get("checksum", {}), write=d.get("write", {}), raw=d,
        )

    def match(self, data: bytes) -> str | None:
        """签名校验：文件大小 + 魔数偏移。命中返回平台键，否则 None。"""
        for key, p in self.platforms.items():
            if "size" in p and len(data) != _off(p["size"]):
                continue
            if "magic" in p:
                mo = _off(p.get("magic_offset", 0))
                magic = bytes.fromhex(p["magic"])
                if data[mo:mo + len(magic)] != magic:
                    continue
            return key
        return None

    def shift(self, platform: str) -> int:
        return _off(self.platforms.get(platform, {}).get("shift", 0))


class BinaryDoc(Document):
    """二进制存档内存文档：model 是 bytearray，字段按 spec 偏移存取。"""

    def __init__(self, data: bytearray, bspec: BinarySpec, platform: str, encoding: str = "utf-8"):
        super().__init__(fmt="binary_spec", model=data, encoding=encoding)
        self.bspec = bspec
        self.platform = platform
        self.shift = bspec.shift(platform)

    def _abs(self, offset) -> int:
        return _off(offset) + self.shift

    def fields(self) -> list[Field]:
        out: list[Field] = []
        for f in self.bspec.fields:
            o = self._abs(f["offset"])
            t = f.get("type", "u32")
            label = f.get("label", f["path"])
            if t == "u32":
                if o + 4 > len(self.model):
                    continue
                val = struct.unpack_from("<L", self.model, o)[0]
            elif t == "u16str":
                val = _read_u16(self.model, o, _off(f.get("max_bytes", "0x50")))
            else:
                continue
            out.append(Field(path=f["path"], value=val, type=t, label=label))
        for r in self.bspec.regions:
            if r.get("type") != "bytes":
                continue
            o = self._abs(r["offset"])
            n = _off(r.get("length", 0))
            chunk = bytes(self.model[o:o + n])
            out.append(Field(path=r["path"], value=chunk.hex(), type="bytes",
                             label=r.get("label", r["path"])))
        return out

    def set_value(self, path: str, value) -> None:
        """按路径写单个字段，定长写回（不增删字节）。"""
        for f in self.bspec.fields:
            if f["path"] != path:
                continue
            o = self._abs(f["offset"])
            t = f.get("type", "u32")
            if t == "u32":
                v = int(value)
                lo, hi = f.get("min"), f.get("max")
                if lo is not None and v < lo:
                    raise ValueError(f"{path} < min {lo}")
                if hi is not None and v > hi:
                    raise ValueError(f"{path} > max {hi}")
                if not (0 <= v <= 0xFFFFFFFF):
                    raise ValueError(f"{path} out of u32 range")
                struct.pack_into("<L", self.model, o, v)
                return
            if t == "u16str":
                n = _off(f.get("max_bytes", "0x50"))
                _write_u16(self.model, o, str(value), n)
                return
        raise KeyError(f"no writable field: {path}")


def _read_u16(buf: bytearray, off: int, maxb: int) -> str:
    out = []
    end = min(off + maxb, len(buf) - 1)
    for i in range(off, end, 2):
        c = struct.unpack_from("<H", buf, i)[0]
        if c == 0:
            break
        out.append(chr(c) if 32 <= c < 0x5000 else "?")
    return "".join(out)


def _write_u16(buf: bytearray, off: int, text: str, maxb: int) -> None:
    """定长写 UTF-16LE：不足补 0，超出截断，绝不改变文件长度。"""
    encoded = text.encode("utf-16-le")[:maxb]
    if len(encoded) % 2:
        encoded = encoded[:-1]
    buf[off:off + maxb] = encoded + b"\x00" * (maxb - len(encoded))


def parse_binary(data: bytes, bspec: BinarySpec, platform: str) -> BinaryDoc:
    return BinaryDoc(bytearray(data), bspec, platform)


def serialize_binary(doc: BinaryDoc) -> bytes:
    return bytes(doc.model)
