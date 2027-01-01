import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

# 让测试能直接 import app.*
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 测试期的数据目录（运行记录会落盘到 data/runs）与真实使用目录隔离，
# 退出时清理，避免测试往用户数据里写文件。
_test_data = tempfile.mkdtemp(prefix="orch-test-data-")
os.environ["ORCH_DATA_DIR"] = _test_data
atexit.register(shutil.rmtree, _test_data, ignore_errors=True)


@pytest.fixture(autouse=True)
def _clean_runs_dir():
    """每个用例前清空测试数据目录里的运行记录，避免用例之间互相看到历史。"""
    folder = Path(_test_data) / "runs"
    shutil.rmtree(folder, ignore_errors=True)
    yield
    # 有些用例会 reload app.core.config 并把 DATA_DIR 指到自己的临时目录；
    # 用例结束后恢复成测试数据目录，避免后续用例把运行记录写进别的目录。
    os.environ["ORCH_DATA_DIR"] = _test_data
    try:
        import importlib
        import app.core.config as cfg

        importlib.reload(cfg)
    except Exception:
        pass
