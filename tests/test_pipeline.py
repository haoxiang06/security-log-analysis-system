# -*- coding: utf-8 -*-
"""复现总控必须逐行转发子进程输出，不能因管道缓冲区满而死锁。"""

import io
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import run_all_experiments  # noqa: E402


def test_run_command_streams_many_lines(tmp_path):
    script = tmp_path / "spam.py"
    script.write_text(
        "import sys\n"
        "for index in range(5000):\n"
        "    print('line-%d' % index, flush=True)\n",
        encoding="utf-8",
    )
    captured = io.StringIO()
    elapsed = run_all_experiments.run_command(
        "输出压力测试", [str(script)], lambda _message: None, captured
    )
    assert elapsed >= 0
    text = captured.getvalue()
    assert "line-0" in text
    assert "line-4999" in text
    assert text.count("line-") == 5000


def test_run_command_reports_failure(tmp_path):
    script = tmp_path / "fail.py"
    script.write_text("import sys\nprint('boom')\nsys.exit(7)\n", encoding="utf-8")
    captured = io.StringIO()
    try:
        run_all_experiments.run_command("失败测试", [str(script)], lambda _message: None, captured)
    except run_all_experiments.StepFailure as error:
        assert "退出码 7" in str(error)
    else:
        raise AssertionError("非零退出码必须抛出 StepFailure")
    assert "boom" in captured.getvalue()
