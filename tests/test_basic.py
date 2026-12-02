"""单元测试：只覆盖纯函数，不碰 Photoshop / ffmpeg。"""
import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from tlflow import cli  # noqa: E402


def test_parse_ev_both():
    assert cli.parse_ev("0.05:-0.10") == (0.05, -0.10)


def test_parse_ev_single():
    assert cli.parse_ev("0.2") == (0.2, 0.2)


def test_parse_ev_empty():
    assert cli.parse_ev("") == (None, None)


def test_signature_changes_with_grade():
    a = cli.signature("xmp", 0.0, 0.0, 1, 10, {"highlights": -60})
    b = cli.signature("xmp", 0.0, 0.0, 1, 10, {"highlights": -70})
    assert a != b, "改调色必须产生新签名，否则旧帧会被误当成已完成"


def test_signature_stable():
    a = cli.signature("xmp", 0.1, -0.1, 1, 10, {"shadows": 40})
    b = cli.signature("xmp", 0.1, -0.1, 1, 10, {"shadows": 40})
    assert a == b


def test_frames_in_filters_raf(tmp_path):
    for name in ("a.RAF", "b.raf", "c.JPG", "d.txt"):
        (tmp_path / name).write_bytes(b"x")
    names = [os.path.basename(p).lower() for p in cli.frames_in(str(tmp_path))]
    # 大小写不限，但要排除非 RAW
    assert names == ["a.raf", "b.raf"]


def test_frames_in_ignores_sidecar(tmp_path):
    for name in ("a.dng", "a.xmp", "a.jpg"):
        (tmp_path / name).write_bytes(b"x")
    assert [os.path.basename(p) for p in cli.raw_files(str(tmp_path))] == ["a.dng"]


def test_log_lines_decodes_gb18030(tmp_path):
    # Photoshop 在中文系统上按 GB18030 写日志，直接当 UTF-8 读会变成乱码
    p = tmp_path / "r.log"
    p.write_bytes("OK 0 a.jpg 7.6\rERR 1 b.CR3 :: 无法打开\r".encode("gb18030"))
    lines = cli.log_lines(str(p))
    assert lines[0] == "OK 0 a.jpg 7.6"
    assert lines[1].startswith("ERR 1 b.CR3") and "无法打开" in lines[1]


def test_link_file_hardlink_and_copy(tmp_path):
    src = tmp_path / "a.dng"
    src.write_bytes(b"raw")
    dst = tmp_path / "out" / "a.dng"
    (tmp_path / "out").mkdir()
    mode = cli.link_file(str(src), str(dst))
    assert mode in ("hardlink", "copy", "symlink")
    assert dst.read_bytes() == b"raw"


def test_smooth_preserves_length():
    import numpy as np
    y = np.array([0.1, 0.2, 0.5, 0.4, 0.3], dtype=float)
    assert len(cli.smooth(y, 1.0)) == len(y)


def test_brand_of_empty_is_not_fuji():
    # "" in "FUJIFILM" 恒为 True，空值必须先挡住，否则读不到相机时所有人都会看到富士滤镜
    from tlflow import profiles as P
    assert P.brand_of("", "") == ""
    assert P.brand_of("Canon", "Canon EOS R10") == "Canon"
    assert P.brand_of("NIKON CORPORATION", "NIKON Z 8") == "NIKON"


def test_groups_for_unknown_camera_only_adobe():
    from tlflow import profiles as P
    groups, brand = P.groups_for("", "")
    assert brand == ""
    assert [g[0] for g in groups] == ["Adobe 通用"]
