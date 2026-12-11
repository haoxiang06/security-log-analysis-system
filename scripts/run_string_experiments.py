"""运行字符串匹配实验（BF/KMP 矩阵）、多关键词对比和真实日志端到端检索。

用法：
    python scripts/run_string_experiments.py
    python scripts/run_string_experiments.py --quick
"""

import argparse
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core.config import RESULTS_DIR, STRING_RESULT_DIR  # noqa: E402
from core.experiments import (  # noqa: E402
    AC_ROW_FIELDS,
    LOG_SEARCH_FIELDS,
    STRING_ROW_FIELDS,
    count_repeats,
    load_experiment_config,
    run_ac_experiments,
    run_log_search_experiments,
    run_string_experiments,
    string_experiment_facts,
)
from exp_common import (  # noqa: E402
    check_environment,
    make_logger,
    print_summary_table,
    save_result,
    write_json,
)

QUICK_STRING = {
    "text_lengths": [128, 1024],
    "keyword_lengths": [2, 8],
    "repeats": 2,
    "inner_repeats": 5,
}
QUICK_AC = {
    "pattern_counts": [5, 20],
    "text_length": 2048,
    "repeats": 2,
    "log_count": 500,
    "log_pattern_count": 8,
}

STRING_SUMMARY_FIELDS = (
    "text_length",
    "text_kind",
    "keyword_length",
    "case",
    "algorithm",
    "timing_mode",
    "preprocess_us",
    "search_us",
    "total_us",
    "char_compares",
    "matches",
    "repeats",
    "search_us_min",
    "search_us_max",
)

AC_SUMMARY_FIELDS = (
    "pattern_count",
    "text_length",
    "timing_mode",
    "ac_build_us",
    "ac_match_us",
    "ac_total_us",
    "ac_chars",
    "kmp_preprocess_us",
    "kmp_match_us",
    "kmp_total_us",
    "kmp_char_compares",
    "matches",
    "correct",
    "repeats",
)

LOG_SEARCH_SUMMARY_FIELDS = (
    "approach",
    "n_logs",
    "pattern_count",
    "timing_mode",
    "build_us",
    "match_us",
    "total_us",
    "matched_logs",
    "matches",
    "char_compares",
    "repeats",
)


STRING_META_NAME = "string_run_meta.json"
AC_META_NAME = "ac_run_meta.json"
LOG_SEARCH_META_NAME = "log_search_run_meta.json"
SUITE_MANIFEST_NAME = "string_experiments_manifest.json"


def _section(name, ctx, written, result, raw_name, summary_name):
    """一个子实验在汇总清单中的条目：引用元数据/CSV，保留完成与未完成条件。"""
    facts = string_experiment_facts(result.rows, result.summary) if name == "string" else count_repeats(result.rows)
    return {
        "name": name,
        "meta": Path(written[-1]).name,
        "raw": raw_name,
        "summary": summary_name,
        "raw_rows": len(result.rows),
        "summary_rows": len(result.summary),
        "warmup_rows": facts.get("warmup", 0),
        "formal_rows": facts.get("formal", 0),
        "input_combos": facts.get("input_combos"),
        "algorithm_conditions": facts.get("algorithm_conditions"),
        "completed": len(result.completed),
        "missing": list(result.missing),
        "started_at": result.started_at,
        "finished_at": result.finished_at,
        "config": result.config,
    }


def _write_manifest(out_dir, mode, config, sections, started_at, finished, all_complete):
    payload = {
        "experiment": "string_suite",
        "mode": mode,
        "started_at": started_at,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "finished": bool(finished),
        "all_complete": bool(all_complete),
        "config_path": config.get("config_path"),
        "sections": sections,
    }
    write_json(out_dir / SUITE_MANIFEST_NAME, payload)
    return payload


def main(argv=None):
    parser = argparse.ArgumentParser(description="字符串匹配实验")
    parser.add_argument("--quick", action="store_true", help="快速冒烟模式")
    parser.add_argument("--config", default="", help="实验配置 JSON 路径")
    parser.add_argument("--out", default="", help="结果目录")
    args = parser.parse_args(argv)

    log = make_logger("字符串 ")
    problems = check_environment(log)
    if problems:
        log("环境检查未通过，实验终止")
        return 2

    config = load_experiment_config(args.config or None)
    string_config = dict(config["string"])
    ac_config = dict(config["ac"])
    mode = "quick" if args.quick else "full"
    if args.quick:
        string_config.update(QUICK_STRING)
        ac_config.update(QUICK_AC)
        out_dir = Path(args.out) if args.out else RESULTS_DIR / "quick" / "string"
    else:
        out_dir = Path(args.out) if args.out else STRING_RESULT_DIR

    started = time.perf_counter()
    suite_started_at = time.strftime("%Y-%m-%d %H:%M:%S")
    sections = []
    log("开始 BF/KMP 矩阵实验（%s 模式）" % mode)
    string_result = run_string_experiments(string_config, progress=log)
    string_written = save_result(
        string_result,
        out_dir,
        STRING_ROW_FIELDS,
        STRING_SUMMARY_FIELDS,
        raw_name="string_raw.csv",
        summary_name="string_summary.csv",
        meta_name=STRING_META_NAME,
        mode=mode,
    )
    sections.append(_section("string", None, string_written, string_result,
                             "string_raw.csv", "string_summary.csv"))
    _write_manifest(out_dir, mode, config, sections, suite_started_at,
                    finished=False, all_complete=False)
    log("BF/KMP 完成：原始 %d 行，汇总 %d 组" % (len(string_result.rows), len(string_result.summary)))

    log("开始多关键词 AC 与逐关键词 KMP 对比")
    ac_result = run_ac_experiments(ac_config, progress=log)
    ac_written = save_result(
        ac_result,
        out_dir,
        AC_ROW_FIELDS,
        AC_SUMMARY_FIELDS,
        raw_name="ac_raw.csv",
        summary_name="ac_summary.csv",
        meta_name=AC_META_NAME,
        mode=mode,
    )
    sections.append(_section("ac", None, ac_written, ac_result,
                             "ac_raw.csv", "ac_summary.csv"))
    _write_manifest(out_dir, mode, config, sections, suite_started_at,
                    finished=False, all_complete=False)
    print_summary_table(
        ac_result.summary,
        [
            ("模式数", "pattern_count"),
            ("AC构建µs", "ac_build_us"),
            ("AC匹配µs", "ac_match_us"),
            ("KMP匹配µs", "kmp_match_us"),
            ("结果一致", "correct"),
        ],
        log,
    )

    log("开始真实日志端到端检索")
    log_result = run_log_search_experiments(ac_config, progress=log)
    log_written = save_result(
        log_result,
        out_dir,
        LOG_SEARCH_FIELDS,
        LOG_SEARCH_SUMMARY_FIELDS,
        raw_name="log_search_raw.csv",
        summary_name="log_search_summary.csv",
        meta_name=LOG_SEARCH_META_NAME,
        mode=mode,
    )
    sections.append(_section("log_search", None, log_written, log_result,
                             "log_search_raw.csv", "log_search_summary.csv"))
    _write_manifest(out_dir, mode, config, sections, suite_started_at,
                    finished=False, all_complete=False)
    print_summary_table(
        log_result.summary,
        [
            ("方法", "approach"),
            ("日志数", "n_logs"),
            ("构建µs", "build_us"),
            ("匹配µs", "match_us"),
            ("命中日志", "matched_logs"),
        ],
        log,
    )

    elapsed = time.perf_counter() - started
    missing = []
    for result in (string_result, ac_result, log_result):
        missing.extend(result.missing)
    _write_manifest(out_dir, mode, config, sections, suite_started_at,
                    finished=True, all_complete=not missing)
    if missing:
        log("存在未完成组合：%s" % ", ".join(missing[:8]))
        return 1
    log("字符串实验全部完成，用时 %.1f 秒，结果目录：%s" % (elapsed, out_dir))
    return 0


if __name__ == "__main__":
    from exp_common import configure_utf8_stdio
    configure_utf8_stdio()
    raise SystemExit(main())
