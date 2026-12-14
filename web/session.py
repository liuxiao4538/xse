"""会话管理：存档以 Document 形式驻留内存，原件句柄不保留。

每个打开的文件分配一个 sid；路径与原件 sha256 记录，保存时回写同一路径。
"""
from __future__ import annotations

import hashlib
import os
import uuid
from dataclasses import dataclass, field

from core import detect as detect_mod, unpack as unpack_mod
from core import write as write_mod
from formats import Document
from formats.json_xml_ini import (parse_json, set_json, serialize_json,
                                  parse_ini, set_ini, serialize_ini,
                                  parse_text, set_text, serialize_text,
                                  parse_xml, set_xml, serialize_xml)
from formats.sqlite import parse_sqlite, set_sqlite, serialize_sqlite


class SessionError(Exception):
    pass


@dataclass
class Session:
    sid: str
    path: str
    doc: Document
    fmt: str
    sha256_before: str
    layers: list[str] = field(default_factory=list)
    encoding: str = "utf-8"


_SESSIONS: dict[str, Session] = {}


def open_file(path: str) -> Session:
    if not os.path.isfile(path):
        raise SessionError(f"not found: {path}")
    # 一次性读入内存
    raw = write_mod.read_all(path)
    sha = hashlib.sha256(raw).hexdigest()
    det = detect_mod.detect_bytes(raw, os.path.splitext(path)[1].lower())

    candidates = unpack_mod.unpack(raw)
    # 取第一个能解析成对应格式的候选
    doc = None
    used_layers: list[str] = []
    for cand in candidates:
        try:
            d = _parse(cand.data, det, path)
            if d is not None:
                doc = d
                used_layers = cand.layers
                break
        except Exception:
            continue
    if doc is None:
        raise SessionError(
            f"无法解析该文件（探测={det.container}/{det.fmt}）。"
            "疑似加密或无已知格式，已停止，未做任何修改。")

    sid = uuid.uuid4().hex[:12]
    s = Session(sid=sid, path=os.path.abspath(path), doc=doc, fmt=doc.fmt,
                sha256_before=sha, layers=used_layers, encoding=doc.encoding)
    _SESSIONS[sid] = s
    return s


def _parse(data: bytes, det, path: str) -> Document | None:
    fmt = det.fmt
    ext = os.path.splitext(path)[1].lower()
    enc = det.encoding if det.encoding != "utf-16" else "utf-8"
    if fmt == "json":
        return parse_json(data, enc)
    if fmt == "xml":
        return parse_xml(data, enc)
    if fmt == "ini":
        return parse_ini(data, enc)
    if fmt == "text":
        return parse_text(data, enc)
    if fmt == "sqlite" or ext in (".db", ".sqlite", ".sqlite3"):
        return parse_sqlite(data)
    # 兜底：尝试按 utf-8 文本
    try:
        data.decode("utf-8")
        return parse_text(data, enc)
    except Exception:
        return None


def get(sid: str) -> Session:
    s = _SESSIONS.get(sid)
    if s is None:
        raise SessionError(f"no such session: {sid}")
    return s


def fields(sid: str) -> list[dict]:
    s = get(sid)
    return [{"path": f.path, "value": f.value, "type": f.type, "label": f.label}
            for f in s.doc.fields()]


def apply(sid: str, changes: dict) -> dict:
    s = get(sid)
    _apply_changes(s, changes)
    return {"ok": True, "changed": len(changes)}


def _apply_changes(s: Session, changes: dict) -> None:
    fmt = s.fmt
    if fmt == "json":
        set_json(s.doc, changes)
    elif fmt == "xml":
        set_xml(s.doc, changes)
    elif fmt == "ini":
        set_ini(s.doc, changes)
    elif fmt == "text":
        set_text(s.doc, changes)
    elif fmt == "sqlite":
        set_sqlite(s.doc, changes)
    else:
        raise SessionError(f"unsupported fmt for edit: {fmt}")


def save(sid: str) -> dict:
    s = get(sid)
    new_data = _serialize(s)
    result = write_mod.safe_write(s.path, new_data, slot=s.fmt)
    if result.ok:
        s.sha256_before = result.sha256_after
        return {"ok": True, "backup_dir": result.backup_dir,
                "opid": result.opid, "sha256": result.sha256_after}
    return {"ok": False, "message": result.message,
            "rolled_back": result.rolled_back}


def _serialize(s: Session) -> bytes:
    fmt = s.fmt
    if fmt == "json":
        return serialize_json(s.doc)
    if fmt == "xml":
        return serialize_xml(s.doc)
    if fmt == "ini":
        return serialize_ini(s.doc)
    if fmt == "text":
        return serialize_text(s.doc)
    if fmt == "sqlite":
        return serialize_sqlite(s.doc)
    raise SessionError(f"unsupported fmt for save: {fmt}")


def close(sid: str) -> None:
    _SESSIONS.pop(sid, None)
