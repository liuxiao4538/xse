"""格式适配器统一接口。

每个适配器实现：
  parse(data: bytes, encoding: str) -> Document
  set_values(doc: Document, changes: dict) -> None
  serialize(doc: Document, encoding: str) -> bytes

Document 提供 fields() -> list[Field]，供 Web 层渲染。
"""
from __future__ import annotations

from dataclasses import dataclass, field as dc_field


@dataclass
class Field:
    path: str          # 字段路径，如 player.gold 或 employees/0/name
    value: object      # 当前值（JSON 可序列化）
    type: str          # str / int / float / bool / text
    label: str = ""


@dataclass
class Document:
    fmt: str
    model: object
    encoding: str = "utf-8"
    extra: dict = dc_field(default_factory=dict)

    def fields(self) -> list[Field]:
        raise NotImplementedError
