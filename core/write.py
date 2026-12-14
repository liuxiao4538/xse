"""安全写回：强制备份 + 临时文件 + fsync + os.replace 原子替换 + 回读校验。

关键约束（不可裁剪）：
  1. 绝不长期持有原文件句柄：读入内存后立即关闭
  2. 按原长度写回，不悄悄改变文件大小
  3. 写入失败或回读校验失败 → 用备份回滚
  4. 备份可追溯：带 opid 目录 + manifest
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import time
import uuid
from dataclasses import dataclass

BACKUP_ROOT = "_backup"


class WriteError(Exception):
    pass


@dataclass
class WriteResult:
    ok: bool
    path: str
    backup_dir: str
    opid: str
    sha256_before: str
    sha256_after: str
    rolled_back: bool = False
    message: str = ""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_all(path: str) -> bytes:
    """一次性读入内存，句柄立即关闭。"""
    with open(path, "rb") as f:
        return f.read()


def _atomic_write(path: str, data: bytes, expect_len: int | None = None) -> None:
    if expect_len is not None and len(data) != expect_len:
        raise WriteError(f"length mismatch: expected {expect_len}, got {len(data)}")
    directory = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(prefix=".xsa-", dir=directory)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _make_backup(path: str, data: bytes, opid: str, slot: str) -> str:
    base = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", BACKUP_ROOT))
    d = os.path.join(base, opid)
    os.makedirs(d, exist_ok=True)
    name = os.path.basename(path)
    dst = os.path.join(d, name)
    with open(dst, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    manifest_path = os.path.join(d, "manifest.json")
    manifest = {
        "opid": opid,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "files": [{"name": name, "slot": slot, "sha256": _sha256(data)}],
    }
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    return d


def safe_write(path: str, new_data: bytes, slot: str = "unknown",
               require_same_length: bool = False) -> WriteResult:
    """对单文件做安全写回。

    require_same_length: 仅二进制定长存档需要 True；JSON/XML/SQLite 等
    通用格式编辑后长度会变，必须 False，否则误判为损坏。
    """
    if not os.path.exists(path):
        raise WriteError(f"not found: {path}")
    original = read_all(path)
    before = _sha256(original)
    opid = f"{time.strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:6]}"
    backup_dir = _make_backup(path, original, opid, slot)

    try:
        _atomic_write(path, new_data,
                      expect_len=len(original) if require_same_length else None)
        after_data = read_all(path)
        after = _sha256(after_data)
        if after != _sha256(new_data):
            raise WriteError("readback mismatch after write")
        return WriteResult(True, path, backup_dir, opid, before, after,
                           message="written and verified")
    except Exception as e:
        # 回滚
        try:
            _atomic_write(path, original, expect_len=len(original))
            rolled = True
        except Exception:
            rolled = False
        return WriteResult(False, path, backup_dir, opid, before, _sha256(read_all(path)),
                           rolled_back=rolled, message=f"failed: {e}; rolled_back={rolled}")


def restore_backup(backup_dir: str, target_path: str, filename: str) -> WriteResult:
    """从指定 opid 备份恢复（只认该备份内的文件，不跨槽混搭）。"""
    src = os.path.join(backup_dir, filename)
    if not os.path.isfile(src):
        raise WriteError(f"backup file not found: {src}")
    data = read_all(src)
    manifest_path = os.path.join(backup_dir, "manifest.json")
    if os.path.isfile(manifest_path):
        with open(manifest_path, "r", encoding="utf-8") as f:
            m = json.load(f)
        entry = next((x for x in m.get("files", []) if x.get("name") == filename), None)
        if entry and entry.get("sha256") != _sha256(data):
            raise WriteError("backup sha256 mismatch; refuse to restore")
    return safe_write(target_path, data, slot="restore")
