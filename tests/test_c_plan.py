"""C 方案端到端测试：spec 快路径 + 定长写回 + 降级校准。

用真实 PC/Xbox 样本，全程在临时副本上操作，不动原始样本。
"""
import os, shutil, sys, tempfile, struct

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from formats.binary_spec import BinarySpec
from contrast import find_shift, skeleton_similarity, locate_by_fingerprint
from web import session as sess

SAMPLE_DIR = '/root/.codebuddy/artifact/2f8a7d30-9c21-4f0b-1d98-0e8a56634000/nier'
PC = os.path.join(SAMPLE_DIR, 'pc', 'SlotData_0.dat')

def load_bspec():
    import json
    with open('games/nier/spec.json', encoding='utf-8') as f:
        return BinarySpec.from_dict(json.load(f))

def test_signatures():
    print('\n[1] 签名校验（快路径入口）')
    bs = load_bspec()
    pc = open(PC, 'rb').read()
    assert bs.match(pc) == 'pc_steam', bs.match(pc)
    print('  PC 签名命中: pc_steam  OK')
    # Xbox 四字节魔数在 0x4
    import glob
    xb = sorted(glob.glob(SAMPLE_DIR + '/**/atoms/*.bin', recursive=True))
    xb = [f for f in xb if os.path.getsize(f) > 200000][0]
    assert bs.match(open(xb, 'rb').read()) == 'xbox'
    print('  Xbox 签名命中: xbox  OK')
    assert bs.shift('xbox') == -8
    print('  Xbox shift = -8  OK')

def test_session_read():
    print('\n[2] Session 打开真实 PC 存档并读字段')
    tmp = tempfile.mkdtemp()
    dst = os.path.join(tmp, 'SlotData_0.dat')
    shutil.copy(PC, dst)
    s = sess.open_file(dst)
    assert s.fmt == 'binary_spec', s.fmt
    assert 'spec:nier_automata' in s.layers
    fs = {f['path']: f['value'] for f in sess.fields(s.sid)}
    print('  fmt=%s  platform=%s' % (s.fmt, s.layers[1]))
    print('  玩家名=%r 金钱=%s 经验=%s 时间=%s' % (
        fs['player.name'], fs['player.gold'], fs['player.exp'], fs['player.time_seconds']))
    assert fs['player.gold'] == 9774619
    assert fs['player.name'] == 'Hoopder'
    assert s.checksum_status == 'unverified'
    print('  字段读取 + checksum_status=unverified  OK')
    sess.close(s.sid)
    shutil.rmtree(tmp)

def test_write_roundtrip():
    print('\n[3] 改金钱 -> 定长写回 -> 回读校验')
    tmp = tempfile.mkdtemp()
    dst = os.path.join(tmp, 'SlotData_0.dat')
    shutil.copy(PC, dst)
    before_size = os.path.getsize(dst)
    s = sess.open_file(dst)
    sess.apply(s.sid, {'player.gold': 1234567})
    r = sess.save(s.sid)
    assert r['ok'], r
    assert os.path.getsize(dst) == before_size, '定长被破坏'
    assert r['checksum_warning'] and '未逆向' in r['checksum_warning']
    # 重新打开验证值
    s2 = sess.open_file(dst)
    fs = {f['path']: f['value'] for f in sess.fields(s2.sid)}
    assert fs['player.gold'] == 1234567, fs['player.gold']
    print('  写入 1234567 -> 回读 %s  OK' % fs['player.gold'])
    print('  文件大小 %d -> %d (定长)  OK' % (before_size, os.path.getsize(dst)))
    print('  告警: %s' % r['checksum_warning'])
    sess.close(s.sid); sess.close(s2.sid)
    shutil.rmtree(tmp)

def test_write_name():
    print('\n[4] 改名字 -> 定长写回（UTF-16 补零）')
    tmp = tempfile.mkdtemp()
    dst = os.path.join(tmp, 'SlotData_0.dat')
    shutil.copy(PC, dst)
    size = os.path.getsize(dst)
    s = sess.open_file(dst)
    sess.apply(s.sid, {'player.name': '2B'})
    r = sess.save(s.sid)
    assert r['ok'] and os.path.getsize(dst) == size
    s2 = sess.open_file(dst)
    fs = {f['path']: f['value'] for f in sess.fields(s2.sid)}
    assert fs['player.name'] == '2B', repr(fs['player.name'])
    print('  名字 -> %r, 定长 OK' % fs['player.name'])
    sess.close(s.sid); sess.close(s2.sid)
    shutil.rmtree(tmp)

def test_range_guard():
    print('\n[5] 范围守卫（超界拒写）')
    tmp = tempfile.mkdtemp()
    dst = os.path.join(tmp, 'SlotData_0.dat')
    shutil.copy(PC, dst)
    s = sess.open_file(dst)
    try:
        sess.apply(s.sid, {'player.gold': -1})
        print('  FAIL: 负数被接受')
        assert False
    except ValueError as e:
        print('  负数被拒: %s  OK' % e)
    sess.close(s.sid)
    shutil.rmtree(tmp)

def test_contrast():
    print('\n[6] 降级校准（真实跨平台）')
    from contrast.align import contrast
    bs = load_bspec()
    import glob
    xb = sorted(glob.glob(SAMPLE_DIR + '/**/atoms/*.bin', recursive=True))
    xb = [f for f in xb if os.path.getsize(f) > 200000][1]
    rep = contrast(PC, xb, bs)
    print('  shift=%d (期望-8) sim=%.4f skeleton=%.4f' % (
        rep.shift, rep.shift_similarity, rep.skeleton))
    print('  候选字段数=%d, 唯一命中=%s' % (
        len(rep.candidates), [c['path'] for c in rep.candidates if c['unique']]))
    print('  提示: 跨玩家不同进度时上下文字节也会变,指纹非唯一属预期,只作定位建议')
    assert rep.shift == -8, rep.shift          # 核心能力: 自动发现平台偏移
    assert rep.shift_similarity > 0.8
    assert len(rep.candidates) >= 3             # 候选报告产出
    assert rep.notes                            # 非唯一命中如实告警

if __name__ == '__main__':
    test_signatures()
    test_session_read()
    test_write_roundtrip()
    test_write_name()
    test_range_guard()
    test_contrast()
    print('\nALL C-PLAN TESTS PASSED')
