# -*- coding: utf-8 -*-
"""默认 Windows 编码下的 CLI/管道路径：UTF-8 输出不能被 GBK 打断。"""

import io
import json
import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import run_all_experiments  # noqa: E402

PYTHON = sys.executable


def gbk_child_env():
    env = os.environ.copy()
    for name in ("PYTHONUTF8", "PYTHONIOENCODING"):
        env.pop(name, None)
    env["PYTHONIOENCODING"] = "gbk"
    return env


def test_quick_string_cli_under_gbk_pipe_outputs_utf8(tmp_path):
    proc = subprocess.run(
        [PYTHON, "-u", str(PROJECT_ROOT / "scripts" / "run_string_experiments.py"),
         "--quick", "--out", str(tmp_path)],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        timeout=300,
        env=gbk_child_env(),
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    text = proc.stdout.decode("utf-8")  # 严格解码：不是 errors=replace
    assert "µs" in text, "微秒单位必须完整输出"
    assert "\ufffd" not in text
    names = {
        "string_run_meta.json", "ac_run_meta.json",
        "log_search_run_meta.json", "string_experiments_manifest.json",
    }
    assert {path.name for path in tmp_path.iterdir()} >= names
    manifest = json.loads(
        (tmp_path / "string_experiments_manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["all_complete"] is True
    assert len(manifest["sections"]) == 3


def test_run_command_decodes_utf8_child(tmp_path):
    script = tmp_path / "unicode_child.py"
    script.write_text(
        "print('µs 中文输出', flush=True)\n",
        encoding="utf-8",
    )
    captured = io.StringIO()
    elapsed = run_all_experiments.run_command(
        "UTF-8 子进程", [str(script)], lambda _message: None, captured
    )
    assert elapsed >= 0
    assert "µs 中文输出" in captured.getvalue()


def test_batch_entrypoints_are_ascii_and_force_utf8():
    for name in ("运行测试.bat", "复现实验.bat", "生成报告.bat"):
        data = (PROJECT_ROOT / name).read_bytes()
        assert all(byte < 128 for byte in data), "%s 必须保持纯 ASCII" % name
        text = data.decode("ascii")
        assert "PYTHONUTF8=1" in text
        assert "PYTHONIOENCODING=utf-8" in text
