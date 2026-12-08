# -*- coding: utf-8 -*-
"""报告入口必须先生成/检查全部结构图与数据，缺图时必须失败而不是写占位。"""

import json
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import build_report  # noqa: E402
import crop_screenshots  # noqa: E402


def test_collect_missing_assets_reports_figures_and_data(tmp_path):
    fig = {"framework": tmp_path / "missing_framework.png"}
    data = {"hash_summary": tmp_path / "missing.csv"}
    missing = build_report.collect_missing_assets(fig, data)
    assert len(missing) == 2
    assert any("framework" in item for item in missing)
    assert any("hash_summary" in item for item in missing)


def test_required_assets_raises_when_figure_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(build_report, "generate_diagrams", lambda: None)
    fig = {"framework": tmp_path / "nope.png"}
    with pytest.raises(build_report.MissingAssetsError) as info:
        build_report.ensure_required_assets(fig, data={})
    assert any("framework" in item for item in info.value.missing)


def test_required_data_file_missing_raises(tmp_path):
    with pytest.raises(build_report.MissingAssetsError):
        build_report._load_required_csv(tmp_path / "missing.csv", "hash_summary")


def test_required_data_file_empty_raises(tmp_path):
    empty = tmp_path / "empty.csv"
    empty.write_text("col1,col2\n", encoding="utf-8")
    with pytest.raises(build_report.MissingAssetsError):
        build_report._load_required_csv(empty, "hash_summary")


def test_report_cli_fails_without_creating_file_when_assets_missing(tmp_path, monkeypatch):
    missing_fig = tmp_path / "missing.png"
    monkeypatch.setattr(build_report, "FIG", {"framework": missing_fig})
    monkeypatch.setattr(build_report, "REQUIRED_DATA", {})
    monkeypatch.setattr(build_report, "generate_diagrams", lambda: None)
    output = tmp_path / "should_not_exist.docx"
    code = build_report.main(["--out", str(output)])
    assert code == 3
    assert not output.exists(), "缺图时不能生成带占位文字的正式 DOCX"


def test_report_source_has_no_stale_claims():
    source = (PROJECT_ROOT / "scripts" / "build_report.py").read_text(encoding="utf-8")
    assert "缺少图片" not in source, "报告源不应再保留“缺少图片”占位文案"
    assert "10 万个不同 IP" not in source
    assert "4.6 万" not in source
    assert "288 次正式运行" not in source


def test_detail_crops_exist_and_manifest_records_source():
    expected = {
        "detail_index_status.png",
        "detail_compare_table.png",
        "detail_stats_screening.png",
    }
    for key in ("detail_index", "detail_compare", "detail_stats"):
        assert build_report.FIG[key].exists(), key

    manifest_path = PROJECT_ROOT / "results" / "screenshots" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    details = [entry for entry in manifest if str(entry.get("file", "")).startswith("detail_")]
    assert {entry["file"] for entry in details} == expected
    for entry in details:
        assert entry["source"], "必须记录来源整窗图"
        assert entry["source_sha256"], "必须记录来源图哈希"
        assert entry["crop_box_px"] and len(entry["crop_box_px"]) == 4
        assert entry["use"] and entry["description"]


def test_crop_check_passes():
    assert crop_screenshots.main(["--check"]) == 0
