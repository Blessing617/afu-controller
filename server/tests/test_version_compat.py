from pathlib import Path

import pytest

from app.engine import compat, version


@pytest.mark.parametrize(
    "text,expect",
    [
        ("6.23.2", (6, 23, 2)),
        ("6.23.2.0", (6, 23, 2)),
        ("v2026.11.30", (2026, 11, 30)),
        ("0.67.0", (0, 67, 0)),
        ("", ()),
    ],
)
def test_parse_version(text, expect):
    assert compat.parse_version(text) == expect


def test_resolve_statuses():
    assert compat.resolve("maa", "6.23.2")["status"] == "supported"
    assert compat.resolve("maa", "6.20.0")["status"] == "too_old"
    assert compat.resolve("maa", "6.20.0")["message"].startswith("当前版本")
    assert compat.resolve("bettergi", "0.67.0")["status"] == "supported"
    assert compat.resolve("m7a", "v2026.11.30")["status"] == "supported"
    assert compat.resolve("m7a", "2026.09.01")["status"] == "too_old"
    assert compat.resolve("maa", "")["status"] == "unknown"


def test_file_version_reads_real_executables():
    cases = [
        (r"F:/MuMu模拟器/明日方舟脚本/MAA-v5.17.2-win-x64/MAA.exe", "6."),
        # 工具会自动更新（本机已到 0.69.0），这里只验证能读到版本号
        (r"F:/原神/工具/BetterGI/BetterGI.exe", "0."),
    ]
    for path, prefix in cases:
        if not Path(path).is_file():
            pytest.skip("本机没有该工具，跳过")
        assert version.file_version(path).startswith(prefix)


def test_m7a_status_gives_version_and_data_dir():
    exe = Path(r"F:/星穹铁道/March7thAssistant_full/m7a.exe")
    if not exe.is_file():
        pytest.skip("本机没有三月七，跳过")
    status = version.m7a_status(exe)
    assert str(status.get("version", "")).startswith("v")
    assert Path(str(status.get("data_dir"))).is_dir()
