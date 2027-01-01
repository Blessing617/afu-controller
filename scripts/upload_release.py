"""把 dist 下的产物传到 GitHub Release。

为什么用脚本而不是 gh：本机没有 gh CLI（实测 command not found）。
GitHub REST API 足够，而且能把「两个附件都必须上传」写成硬检查。

用法：
    set GITHUB_TOKEN=...        （PowerShell: $env:GITHUB_TOKEN="..."）
    python scripts/upload_release.py --tag v0.1.4 --title "v0.1.4 · ..."

token 只从环境变量读，不落盘、不进仓库。
"""

from __future__ import annotations

import json
import mimetypes
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
REPO = "Blessing617/afu-controller"
API = "https://api.github.com"

ASSETS = [
    ("afu-controller-windows-x64.zip", "application/zip"),
    ("afu-controller-android.apk", "application/vnd.android.package-archive"),
]


def token() -> str:
    value = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    if not value:
        raise SystemExit("缺少 GITHUB_TOKEN 环境变量")
    return value


def request(method: str, url: str, body: bytes | None = None, ctype: str = "application/json"):
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("Authorization", f"Bearer {token()}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    if body is not None:
        req.add_header("Content-Type", ctype)
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read() or b"{}"
            return resp.status, json.loads(raw.decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        detail = (exc.read() or b"").decode("utf-8", "replace")
        raise SystemExit(f"GitHub API {exc.code}：{detail[:400]}") from None


def ensure_release(tag: str, title: str, notes: str) -> dict:
    try:
        status, data = request("GET", f"{API}/repos/{REPO}/releases/tags/{tag}")
    except SystemExit as exc:
        # 还没有这个 Release 时 GitHub 返回 404；request() 会抛 SystemExit
        if "GitHub API 404" not in str(exc):
            raise
        status, data = 404, {}
    if status == 200:
        print(f"Release {tag} 已存在，复用")
        return data

    body = json.dumps(
        {
            "tag_name": tag,
            "name": title,
            "body": notes,
            "draft": False,
            "prerelease": False,
        }
    ).encode()
    status, data = request("POST", f"{API}/repos/{REPO}/releases", body)
    print(f"创建 Release {tag}（HTTP {status}）")
    return data


def upload_asset(release: dict, path: Path, ctype: str) -> None:
    upload_url = str(release["upload_url"]).split("{", 1)[0]
    data = path.read_bytes()
    url = f"{upload_url}?name={path.name}"
    request("POST", url, data, ctype or "application/octet-stream")
    print(f"  已上传 {path.name}（{len(data)} 字节）")


def main(argv: list[str]) -> int:
    tag = argv[argv.index("--tag") + 1] if "--tag" in argv else ""
    title = argv[argv.index("--title") + 1] if "--title" in argv else tag
    notes = argv[argv.index("--notes") + 1] if "--notes" in argv else f"发布 {tag}"
    if not tag:
        raise SystemExit("必须指定 --tag")

    missing = [name for name, _ in ASSETS if not (DIST / name).is_file()]
    if missing:
        raise SystemExit("dist 下缺少产物：" + "、".join(missing))

    release = ensure_release(tag, title, notes)
    existing = {a["name"] for a in release.get("assets", [])}
    for name, ctype in ASSETS:
        if name in existing:
            print(f"  {name} 已存在，跳过")
            continue
        upload_asset(release, DIST / name, ctype)

    status, final = request("GET", f"{API}/repos/{REPO}/releases/tags/{tag}")
    names = sorted(a["name"] for a in final.get("assets", []))
    print("\nRelease 附件：" + "、".join(names))
    if set(names) != {n for n, _ in ASSETS}:
        print("警告：附件与预期不一致")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
