# -*- coding: utf-8 -*-
"""实验配置：config/experiments.json 必须存在且与代码默认参数一致。"""

from pathlib import Path

import pytest

from core.experiments import (
    DEFAULT_AC_CONFIG,
    DEFAULT_HASH_CONFIG,
    DEFAULT_STRING_CONFIG,
    load_experiment_config,
    run_hash_experiments,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "config" / "experiments.json"


def test_config_file_exists_and_has_three_sections():
    assert CONFIG_PATH.exists(), "config/experiments.json 是报告与 README 声明过的配置文件，必须纳入版本库"
    config = load_experiment_config()
    assert Path(config["config_path"]).resolve() == CONFIG_PATH.resolve()
    for section in ("hash", "string", "ac"):
        assert isinstance(config[section], dict) and config[section]


def test_config_file_values_equal_code_defaults():
    config = load_experiment_config()
    assert config["hash"] == DEFAULT_HASH_CONFIG
    assert config["string"] == DEFAULT_STRING_CONFIG
    assert config["ac"] == DEFAULT_AC_CONFIG
    assert int(config["base_seed"]) == int(DEFAULT_HASH_CONFIG["base_seed"]) == 20261207


def test_omitted_config_and_explicit_same_file_are_equivalent():
    implicit = load_experiment_config(None)
    explicit = load_experiment_config(str(CONFIG_PATH))
    for section in ("hash", "string", "ac"):
        assert implicit[section] == explicit[section]
    assert implicit["base_seed"] == explicit["base_seed"]


def test_config_file_invalid_raises(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(Exception):
        load_experiment_config(str(bad))
    with pytest.raises(FileNotFoundError):
        load_experiment_config(str(tmp_path / "missing.json"))


def test_default_and_explicit_config_produce_same_logical_results():
    tiny = {
        "sizes": [1000],
        "scenarios": ["uniform"],
        "table_kinds": ["linear"],
        "target_loads": [0.5],
        "success_queries": 20,
        "failed_queries": 20,
        "repeats": 1,
        "warmup": 1,
        "measure_memory": False,
    }
    implicit = load_experiment_config(None)["hash"]
    explicit = load_experiment_config(str(CONFIG_PATH))["hash"]
    cfg_a = dict(tiny)
    cfg_a["base_seed"] = implicit["base_seed"]
    cfg_b = dict(tiny)
    cfg_b["base_seed"] = explicit["base_seed"]
    result_a = run_hash_experiments(cfg_a)
    result_b = run_hash_experiments(cfg_b)
    keys = ("n_logs", "distinct_keys", "capacity", "actual_load", "hash_mode",
            "repeat", "success_asl", "failed_asl", "success_queries", "failed_queries")
    assert [{k: row[k] for k in keys} for row in result_a.rows] == [
        {k: row[k] for k in keys} for row in result_b.rows
    ]
