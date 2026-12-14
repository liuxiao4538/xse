"""M1 端到端验证：合成样本 → 打开 → 列字段 → 改值 → 备份 → 写回 → 回读校验。"""
import hashlib
import json
import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from web import session as sess


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def check(cond, label):
    print(("  [OK] " if cond else "  [FAIL] ") + label)
    if not cond:
        raise AssertionError(label)


def test_json(tmp):
    p = os.path.join(tmp, "save.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"player": {"gold": 1000, "name": "2B", "hp": 500.5}}, f)
    before = sha(p)
    s = sess.open_file(p)
    check(s.fmt == "json", "json 探测")
    fs = {f["path"]: f["value"] for f in sess.fields(s.sid)}
    check(fs.get("player.gold") == 1000, f"json 读金币 {fs.get('player.gold')}")
    sess.apply(s.sid, {"player.gold": 999999, "player.name": "9S"})
    r = sess.save(s.sid)
    check(r["ok"], "json 保存+回读校验")
    check(sha(p) != before, "json 文件已改变")
    with open(p, encoding="utf-8") as f:
        d = json.load(f)
    check(d["player"]["gold"] == 999999 and d["player"]["name"] == "9S", "json 值写回正确")
    return r


def test_ini(tmp):
    p = os.path.join(tmp, "save.ini")
    with open(p, "w", encoding="utf-8") as f:
        f.write("[Player]\ngold=100\nname=2B\n")
    s = sess.open_file(p)
    check(s.fmt == "ini", "ini 探测")
    sess.apply(s.sid, {"Player.gold": "777"})
    r = sess.save(s.sid)
    check(r["ok"], "ini 保存")
    txt = open(p, encoding="utf-8").read()
    check("gold = 777" in txt or "gold=777" in txt, f"ini 值写回 ({txt.strip()[:40]})")
    return r


def test_xml(tmp):
    p = os.path.join(tmp, "save.xml")
    with open(p, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0"?><root><player><gold>100</gold><name>2B</name></player></root>')
    s = sess.open_file(p)
    check(s.fmt == "xml", "xml 探测")
    sess.apply(s.sid, {"player[0].gold[0]": "888"})
    r = sess.save(s.sid)
    check(r["ok"], "xml 保存")
    check("<gold>888</gold>" in open(p, encoding="utf-8").read(), "xml 值写回")
    return r


def test_text(tmp):
    p = os.path.join(tmp, "save.txt")
    with open(p, "w", encoding="utf-8") as f:
        f.write("hello world")
    s = sess.open_file(p)
    check(s.fmt == "text", "text 探测")
    sess.apply(s.sid, {"text": "hello xsa"})
    r = sess.save(s.sid)
    check(r["ok"] and open(p, encoding="utf-8").read() == "hello xsa", "text 保存+写回")
    return r


def test_sqlite(tmp):
    p = os.path.join(tmp, "save.db")
    con = sqlite3.connect(p)
    con.execute("CREATE TABLE player (name TEXT, gold INTEGER)")
    con.execute("INSERT INTO player VALUES ('2B', 100)")
    con.commit()
    con.close()
    before = sha(p)
    s = sess.open_file(p)
    check(s.fmt == "sqlite", "sqlite 探测")
    fs = {f["path"]: f["value"] for f in sess.fields(s.sid)}
    check(fs.get("player[0].gold") == 100, f"sqlite 读金币 {fs.get('player[0].gold')}")
    sess.apply(s.sid, {"player[0].gold": "5555"})
    r = sess.save(s.sid)
    check(r["ok"], "sqlite 保存")
    check(sha(p) != before, "sqlite 二进制重建")
    con = sqlite3.connect(p)
    v = con.execute("SELECT gold FROM player").fetchone()[0]
    con.close()
    check(v == 5555, f"sqlite 值写回 {v}")
    return r


def main():
    tmp = tempfile.mkdtemp(prefix="xsa-test-")
    print("test dir:", tmp)
    results = []
    for fn in (test_json, test_ini, test_xml, test_text, test_sqlite):
        print(f"\n== {fn.__name__} ==")
        results.append(fn(tmp))
    print("\n== backup integrity ==")
    for r in results:
        if r and r.get("ok"):
            mf = os.path.join(r["backup_dir"], "manifest.json")
            check(os.path.isfile(mf), f"备份 manifest 存在 {r['opid']}")
    print("\nALL TESTS PASSED")


if __name__ == "__main__":
    main()
