"""运行散列表性能实验。

用法：
    python scripts/run_hash_experiments.py            # 完整矩阵（默认参数）
    python scripts/run_hash_experiments.py --quick    # 冒烟模式，结果写入 results/quick/
    python scripts/run_hash_experiments.py --config config/experiments.json
"""

import argparse
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core.config import HASH_RESULT_DIR, RESULTS_DIR  # noqa: E402
from core.experiments import (  # noqa: E402
    HASH_ROW_FIELDS,
    HASH_SUMMARY_FIELDS,
    load_experiment_config,
    run_hash_experiments,
)
from exp_common import (  # noqa: E402
    check_environment,
    make_logger,
    print_summary_table,
    save_result,
)

QUICK_OVERRIDES = {
    "sizes": [2000, 5000],
    "target_loads": [0.5, 0.75],
    "success_queries": 500,
    "failed_queries": 500,
    "repeats": 2,
    "warmup": 1,
}


def main(argv=None):
    parser = argparse.ArgumentParser(description="散列表性能实验")
    parser.add_argument("--quick", action="store_true", help="快速冒烟模式")
    parser.add_argument("--config", default="", help="实验配置 JSON 路径")
    parser.add_argument("--out", default="", help="结果目录")
    args = parser.parse_args(argv)

    log = make_logger("散列表 ")
    problems = check_environment(log)
    if problems:
        log("环境检查未通过，实验终止")
        return 2

    config = load_experiment_config(args.config or None)
    hash_config = dict(config["hash"])
    mode = "quick" if args.quick else "full"
    if args.quick:
        hash_config.update(QUICK_OVERRIDES)
        out_dir = Path(args.out) if args.out else RESULTS_DIR / "quick" / "hash"
    else:
        out_dir = Path(args.out) if args.out else HASH_RESULT_DIR

    log("开始散列表实验（%s 模式），参数：%s" % (mode, summarize_config(hash_config)))
    started = time.perf_counter()
    result = run_hash_experiments(hash_config, progress=log)
    elapsed = time.perf_counter() - started
    log("实验完成，用时 %.1f 秒，原始 %d 行，汇总 %d 组"
        % (elapsed, len(result.rows), len(result.summary)))

    save_result(
        result,
        out_dir,
        HASH_ROW_FIELDS,
        HASH_SUMMARY_FIELDS,
        raw_name="hash_raw.csv",
        summary_name="hash_summary.csv",
        mode=mode,
        extra={"elapsed_seconds": elapsed},
    )
    print_summary_table(
        result.summary,
        [
            ("N", "n_logs"),
            ("场景", "scenario"),
            ("实现", "table_kind"),
            ("目标装填", "target_load"),
            ("实际装填", "actual_load"),
            ("构建秒", "build_seconds"),
            ("成功ASL", "success_asl"),
            ("失败ASL", "failed_asl"),
            ("成功µs", "success_avg_us"),
        ],
        log,
        limit=12,
    )
    if result.missing:
        log("未完成组合 %d 个：%s" % (len(result.missing), ", ".join(result.missing[:5])))
        return 1
    log("结果已写入：%s" % out_dir)
    return 0


def summarize_config(config):
    keys = ("sizes", "scenarios", "table_kinds", "target_loads", "repeats")
    parts = []
    for key in keys:
        parts.append("%s=%s" % (key, config.get(key)))
    return "; ".join(parts)


if __name__ == "__main__":
    from exp_common import configure_utf8_stdio
    configure_utf8_stdio()
    raise SystemExit(main())
