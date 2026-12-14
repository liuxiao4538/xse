"""JSON / XML / INI / 文本适配器。"""
from __future__ import annotations

import configparser
import io
import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from . import Document, Field


@dataclass
class JsonDoc(Document):
    def fields(self) -> list[Field]:
        out: list[Field] = []
        _walk_json(self.model, "", out, 0)
        return out


def _walk_json(node, prefix, out, depth):
    if depth > 40:
        return
    if isinstance(node, dict):
        for k, v in node.items():
            _walk_json(v, f"{prefix}.{k}" if prefix else str(k), out, depth + 1)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _walk_json(v, f"{prefix}[{i}]", out, depth + 1)
    else:
        out.append(Field(path=prefix, value=node, type=_typename(node)))


def _typename(v) -> str:
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "float"
    if isinstance(v, str):
        return "text" if "\n" in v else "str"
    return "str"


def parse_json(data: bytes, encoding: str = "utf-8") -> JsonDoc:
    txt = data.decode(encoding)
    return JsonDoc(fmt="json", model=json.loads(txt), encoding=encoding)


def _set_path(model, path: str, value) -> None:
    """按 a.b[0].c 路径设值。路径不存在则抛错，不猜。"""
    import re
    tokens = re.findall(r"([^.\[\]]+)|\[(\d+)\]", path)
    tokens = [t for pair in tokens for t in pair if t != ""]
    cur = model
    for i, tok in enumerate(tokens[:-1]):
        nxt = tokens[i + 1]
        if isinstance(cur, list):
            cur = cur[int(tok)]
        else:
            cur = cur[tok]
    last = tokens[-1]
    if isinstance(cur, list):
        cur[int(last)] = value
    else:
        cur[last] = value


def set_json(doc: JsonDoc, changes: dict) -> None:
    for path, value in changes.items():
        _set_path(doc.model, path, value)


def serialize_json(doc: JsonDoc, encoding: str | None = None) -> bytes:
    enc = encoding or doc.encoding
    return json.dumps(doc.model, ensure_ascii=False, indent=2).encode(enc)


# ---------- INI ----------
@dataclass
class IniDoc(Document):
    def fields(self) -> list[Field]:
        out = []
        cp: configparser.ConfigParser = self.model
        for sec in cp.sections():
            for key, val in cp.items(sec):
                out.append(Field(path=f"{sec}.{key}", value=val, type="str"))
        return out


def parse_ini(data: bytes, encoding: str = "utf-8") -> IniDoc:
    cp = configparser.ConfigParser(interpolation=None)
    cp.read_string(data.decode(encoding))
    return IniDoc(fmt="ini", model=cp, encoding=encoding)


def set_ini(doc: IniDoc, changes: dict) -> None:
    cp: configparser.ConfigParser = doc.model
    for path, value in changes.items():
        sec, _, key = path.partition(".")
        if not cp.has_section(sec):
            raise KeyError(f"no such section: {sec}")
        cp.set(sec, key, str(value))


def serialize_ini(doc: IniDoc, encoding: str | None = None) -> bytes:
    buf = io.StringIO()
    doc.model.write(buf)
    return buf.getvalue().encode(encoding or doc.encoding)


# ---------- 文本 ----------
@dataclass
class TextDoc(Document):
    def fields(self) -> list[Field]:
        return [Field(path="text", value=self.model, type="text")]


def parse_text(data: bytes, encoding: str = "utf-8") -> TextDoc:
    return TextDoc(fmt="text", model=data.decode(encoding), encoding=encoding)


def set_text(doc: TextDoc, changes: dict) -> None:
    if "text" in changes:
        doc.model = str(changes["text"])


def serialize_text(doc: TextDoc, encoding: str | None = None) -> bytes:
    return doc.model.encode(encoding or doc.encoding)


# ---------- XML ----------
@dataclass
class XmlDoc(Document):
    def fields(self) -> list[Field]:
        root: ET.Element = self.model
        out: list[Field] = []
        def walk(el: ET.Element, prefix: str, idx_map: dict, depth: int):
            if depth > 40:
                return
            tag = el.tag.split("}")[-1]
            # 同名兄弟用 [i] 区分
            n = idx_map.get(tag, 0)
            idx_map[tag] = n + 1
            p = f"{prefix}.{tag}[{n}]" if prefix else f"{tag}[{n}]"
            if len(el) == 0:
                val = el.text or ""
                typ = "str"
                if val.strip().lstrip("+-").isdigit():
                    typ = "int"
                out.append(Field(path=p, value=val, type=typ))
            else:
                child_map: dict = {}
                for ch in el:
                    walk(ch, p, child_map, depth + 1)
        walk(root, "", {}, 0)
        return out


def parse_xml(data: bytes, encoding: str = "utf-8") -> XmlDoc:
    root = ET.fromstring(data.decode(encoding))
    return XmlDoc(fmt="xml", model=root, encoding=encoding)


def set_xml(doc: XmlDoc, changes: dict) -> None:
    root: ET.Element = doc.model
    for path, value in changes.items():
        el = _find_xml(root, path)
        if el is None:
            raise KeyError(f"no such xml element: {path}")
        el.text = str(value)


def _find_xml(root: ET.Element, path: str) -> ET.Element | None:
    import re
    tokens = re.findall(r"([^.\[\]]+)(?:\[(\d+)\])?", path)
    cur = [root]
    for name, idx in tokens:
        nxt = []
        for el in cur:
            for ch in el:
                if ch.tag.split("}")[-1] == name:
                    nxt.append(ch)
        if idx:
            i = int(idx)
            cur = [nxt[i]] if i < len(nxt) else []
        else:
            cur = nxt
        if not cur:
            return None
    return cur[0]


def serialize_xml(doc: XmlDoc, encoding: str | None = None) -> bytes:
    enc = encoding or doc.encoding
    ET.indent(doc.model, space="  ")
    return ET.tostring(doc.model, encoding=enc, xml_declaration=True)
