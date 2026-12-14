"""SQLite 适配器：行列编辑。

读入时把所有表读进内存（句柄随即关闭），编辑后整库重建。
只编辑带 rowid 的表中的字符串/数字列；拒绝 BLOB/无 rowid 表。
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

from . import Document, Field


@dataclass
class TableData:
    name: str
    columns: list[str]
    rows: list[list]          # 每行含 rowid 作为首元素


@dataclass
class SqliteDoc(Document):
    tables: list[TableData] = field(default_factory=list)

    def fields(self) -> list[Field]:
        out: list[Field] = []
        for t in self.tables:
            for ri, row in enumerate(t.rows):
                for ci, col in enumerate(t.columns):
                    val = row[ci + 1]  # row[0] 是 rowid
                    out.append(Field(path=f"{t.name}[{ri}].{col}", value=val,
                                     type=_typename(val)))
        return out


def _typename(v) -> str:
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "float"
    if isinstance(v, (bytes, bytearray)):
        return "blob"
    return "str"


def parse_sqlite(data: bytes) -> SqliteDoc:
    """用内存数据库读入，源数据句柄不保留。"""
    src = sqlite3.connect(":memory:")
    src.deserialize(data)
    cur = src.cursor()
    tables: list[TableData] = []
    names = [r[0] for r in cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    for name in names:
        info = list(cur.execute(f'PRAGMA table_info("{name}")'))
        cols = [r[1] for r in info]
        # 拒绝 BLOB 列
        if any(r[2].upper() == "BLOB" for r in info):
            continue
        try:
            rows = [list(r) for r in cur.execute(f'SELECT rowid, {", ".join(chr(34)+c+chr(34) for c in cols)} FROM "{name}"')]
        except sqlite3.Error:
            continue  # 无 rowid 表，跳过
        tables.append(TableData(name=name, columns=cols, rows=rows))
    src.close()
    return SqliteDoc(fmt="sqlite", model=None, tables=tables)


def _resolve(doc: SqliteDoc, path: str):
    import re
    m = re.match(r"^([^\[]+)\[(\d+)\]\.(.+)$", path)
    if not m:
        raise KeyError(f"bad field path: {path}")
    tname, ri, col = m.group(1), int(m.group(2)), m.group(3)
    t = next((x for x in doc.tables if x.name == tname), None)
    if t is None or ri >= len(t.rows):
        raise KeyError(f"no such row: {path}")
    if col not in t.columns:
        raise KeyError(f"no such column: {col}")
    ci = t.columns.index(col) + 1
    return t, ri, ci


def set_sqlite(doc: SqliteDoc, changes: dict) -> None:
    for path, value in changes.items():
        t, ri, ci = _resolve(doc, path)
        old = t.rows[ri][ci]
        if isinstance(old, int) and not isinstance(old, bool):
            try:
                value = int(value)
            except (TypeError, ValueError):
                raise ValueError(f"{path} expects int")
        elif isinstance(old, float):
            try:
                value = float(value)
            except (TypeError, ValueError):
                raise ValueError(f"{path} expects float")
        t.rows[ri][ci] = value


def serialize_sqlite(doc: SqliteDoc) -> bytes:
    """重建为二进制 SQLite 数据库（serialize() 保证可被游戏正常读取）。"""
    out = sqlite3.connect(":memory:")
    cur = out.cursor()
    for t in doc.tables:
        coldefs = ", ".join(f'"{c}"' for c in t.columns)
        cur.execute(f'CREATE TABLE "{t.name}" ({coldefs})')
        for row in t.rows:
            vals = row[1:]
            placeholders = ", ".join("?" for _ in vals)
            cur.execute(f'INSERT INTO "{t.name}" VALUES ({placeholders})', vals)
    out.commit()
    blob = out.serialize()
    out.close()
    return blob
