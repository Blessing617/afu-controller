"""发布前校验：版本号必须处处一致。

为什么需要它
------------
v0.1.3 那次发布只传了桌面 zip、漏了 APK；版本号也散落在服务端两个常量、
安卓 gradle、git tag、Release 标题五处，靠人记必然出错。

用法：
    python scripts/release_check.py            # 只校验
    python scripts/release_check.py --tag v0.1.4
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def server_versions() -> tuple[str, str]:
    main = re.search(r'VERSION = "([^"]+)"', read(ROOT / "server/app/main.py"))
    health = re.search(r'VERSION = "([^"]+)"', read(ROOT / "server/app/api/health.py"))
    return (
        main.group(1) if main else "",
        health.group(1) if health else "",
    )


def android_versions() -> tuple[str, str]:
    text = read(ROOT / "android/app/build.gradle.kts")
    code = re.search(r"versionCode = (\d+)", text)
    name = re.search(r'versionName = "([^"]+)"', text)
    return (code.group(1) if code else "", name.group(1) if name else "")


def git_tag() -> str:
    try:
        out = subprocess.run(
            ["git", "describe", "--tags", "--exact-match"],
            cwd=ROOT, capture_output=True, text=True, timeout=10,
        )
        return out.stdout.strip() if out.returncode == 0 else ""
    except Exception:
        return ""


def main(argv: list[str]) -> int:
    expect_tag = ""
    if "--tag" in argv:
        expect_tag = argv[argv.index("--tag") + 1].lstrip("v")

    main_v, health_v = server_versions()
    code, name = android_versions()
    errors: list[str] = []

    if not main_v or main_v != health_v:
        errors.append(f"服务端版本不一致：main.py={main_v!r} health.py={health_v!r}")
    if not name:
        errors.append("读不到 android versionName")
    elif main_v and name != main_v:
        errors.append(f"服务端与安卓版本不一致：{main_v} != {name}")

    tag = git_tag()
    if expect_tag:
        if main_v != expect_tag:
            errors.append(f"版本号 {main_v} 与目标 tag v{expect_tag} 不一致")
        if tag and tag.lstrip("v") != expect_tag:
            errors.append(f"当前 HEAD 的 tag 是 {tag}，不是 v{expect_tag}")

    print(f"服务端 main.py : {main_v}")
    print(f"服务端 health.py: {health_v}")
    print(f"安卓 versionCode: {code}  versionName: {name}")
    print(f"HEAD tag        : {tag or '（未打 tag）'}")

    if errors:
        print("\n校验失败：")
        for err in errors:
            print("  - " + err)
        return 1
    print("\n版本号一致（OK）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
