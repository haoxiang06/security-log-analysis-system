# -*- coding: utf-8 -*-
"""字符串三个子实验的元数据必须分文件保存并写入汇总清单，不能互相覆盖。"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from core.experiments import ExperimentResult, count_repeats, read_rows_csv  # noqa: E402
from exp_common import save_result  # noqa: E402

PYTHON = sys.executable


def test_save_result_custom_meta_name_does_not_overwrite(tmp_path):
    result = ExperimentResult("demo", {"a": 1})
    result.rows = [{"repeat": 0, "value": "0"}, {"repeat": 1, "value": "1"}]
    result.summary = [{"repeat": "median", "value": "m"}]
    result.finish()
    save_result(result, tmp_path, ("repeat", "value"), ("repeat", "value"),
                raw_name="raw.csv", summary_name="summary.csv",
                meta_name="alpha_run_meta.json")
    save_result(result, tmp_path, ("repeat", "value"), ("repeat", "value"),
                raw_name="raw2.csv", summary_name="summary2.csv",
                meta_name="beta_run_meta.json")
    assert (tmp_path / "alpha_run_meta.json").exists()
    assert (tmp_path / "beta_run_meta.json").exists()
    assert not (tmp_path / "run_meta.json").exists()


@pytest.fixture(scope="module")
def quick_string_dir(tmp_path_factory):
    out = tmp_path_factory.mktemp("string_quick")
    # 模拟默认 Windows 控制台/管道：不继承外部 UTF-8 变量，强制子进程 stdout 为 GBK。
    # 脚本入口应自行把标准输出切到 UTF-8，父进程再按 UTF-8 解码。
    env = os.environ.copy()
    for name in ("PYTHONUTF8", "PYTHONIOENCODING"):
        env.pop(name, None)
    env["PYTHONIOENCODING"] = "gbk"
    proc = subprocess.run(
        [PYTHON, "-u", str(PROJECT_ROOT / "scripts" / "run_string_experiments.py"),
         "--quick", "--out", str(out)],
        cwd=str(PROJECT_ROOT), capture_output=True, text=True, timeout=300,
        encoding="utf-8", errors="replace", env=env,
    )
    assert proc.returncode == 0, proc.stdout[-3000:] + proc.stderr[-1000:]
    return Path(out)


def test_three_metas_and_manifest_exist(quick_string_dir):
    names = {"string_run_meta.json", "ac_run_meta.json", "log_search_run_meta.json",
             "string_experiments_manifest.json"}
    for name in names:
        assert (quick_string_dir / name).exists(), name
    assert not (quick_string_dir / "run_meta.json").exists(), "旧共享 run_meta 不应再被覆盖写入"


def test_manifest_references_all_sections_and_counts(quick_string_dir):
    manifest = json.loads(
        (quick_string_dir / "string_experiments_manifest.json").read_text(encoding="utf-8"))
    assert manifest["experiment"] == "string_suite"
    assert manifest["finished"] is True
    assert manifest["all_complete"] is True
    assert manifest["mode"] == "quick"
    assert manifest["config_path"]
    sections = {section["name"]: section for section in manifest["sections"]}
    assert set(sections) == {"string", "ac", "log_search"}
    for section in sections.values():
        assert section["meta"] and (quick_string_dir / section["meta"]).exists()
        assert section["raw"] and (quick_string_dir / section["raw"]).exists()
        assert section["summary"] and (quick_string_dir / section["summary"]).exists()
        assert not section["missing"]
        assert section["completed"] >= 1, section["name"]


def test_manifest_counts_match_csv(quick_string_dir):
    manifest = json.loads(
        (quick_string_dir / "string_experiments_manifest.json").read_text(encoding="utf-8"))
    sections = {section["name"]: section for section in manifest["sections"]}
    string_raw = read_rows_csv(quick_string_dir / "string_raw.csv")
    string_summary = read_rows_csv(quick_string_dir / "string_summary.csv")
    facts = count_repeats(string_raw)
    section = sections["string"]
    assert section["raw_rows"] == facts["total"] == len(string_raw)
    assert section["warmup_rows"] == facts["warmup"]
    assert section["formal_rows"] == facts["formal"]
    assert section["algorithm_conditions"] == len(string_summary)
    assert section["input_combos"] * 2 == section["algorithm_conditions"]
    for name, raw_name in (("ac", "ac_raw.csv"), ("log_search", "log_search_raw.csv")):
        raw = read_rows_csv(quick_string_dir / raw_name)
        counts = count_repeats(raw)
        assert sections[name]["warmup_rows"] == counts["warmup"]
        assert sections[name]["formal_rows"] == counts["formal"]
