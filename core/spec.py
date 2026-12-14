"""格式定义（spec）加载骨架。

M1：只定义数据结构与校验，不解析 Kaitai（.ksy 留到 M4）。
spec 是一份 JSON，描述某游戏/格式的可编辑字段：
  {
    "id": "demo.json",
    "adapter": "json_xml_ini",
    "fields": [ {"path": "player.gold", "type": "u32", "label": "金币"} ]
  }
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field


class SpecError(Exception):
    pass


@dataclass
class FieldSpec:
    path: str
    type: str = "auto"
    label: str = ""
    min: int | None = None
    max: int | None = None


@dataclass
class Spec:
    id: str
    adapter: str
    fields: list[FieldSpec] = field(default_factory=list)
    raw: dict = field(default_factory=dict)


def load_spec(path: str) -> Spec:
    if not os.path.isfile(path):
        raise SpecError(f"spec not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        d = json.load(f)
    if not isinstance(d, dict) or "adapter" not in d:
        raise SpecError("spec must be an object with 'adapter'")
    # 二进制 spec 不需要 path 型 fields，单独走 BinarySpec
    if d["adapter"] == "binary_spec":
        return Spec(id=d.get("id", os.path.basename(path)), adapter="binary_spec",
                    fields=[], raw=d)
    fields = []
    for fspec in d.get("fields", []):
        fields.append(FieldSpec(
            path=fspec["path"],
            type=fspec.get("type", "auto"),
            label=fspec.get("label", fspec["path"]),
            min=fspec.get("min"),
            max=fspec.get("max"),
        ))
    return Spec(id=d.get("id", os.path.basename(path)), adapter=d["adapter"],
                fields=fields, raw=d)


def load_specs_dir(directory: str) -> list[Spec]:
    """加载目录下所有 *.json spec，忽略解析失败的（返回可用集合）。"""
    specs = []
    if not os.path.isdir(directory):
        return specs
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".json"):
            continue
        try:
            specs.append(load_spec(os.path.join(directory, name)))
        except Exception:
            continue
    return specs
