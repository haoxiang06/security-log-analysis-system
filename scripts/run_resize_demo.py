"""动态扩容与重新散列演示，结果写入 results/hash/。

用法：python scripts/run_resize_demo.py
"""

import argparse
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core.config import HASH_RESULT_DIR  # noqa: E402
from core.experiments import RESIZE_FIELDS, run_resize_demo, write_csv  # noqa: E402
from exp_common import check_environment, make_logger, write_json  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description="动态扩容与重新散列演示")
    parser.add_argument("--out", default="", help="输出目录（默认 results/hash）")
    args = parser.parse_args(argv)

    log = make_logger("扩容 ")
    problems = check_environment(log)
    if problems:
        return 2
    started = time.perf_counter()
    result, verification = run_resize_demo(progress=log)
    out_dir = Path(args.out) if args.out else HASH_RESULT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    rows_written = write_csv(out_dir / "resize_demo.csv", result.rows, RESIZE_FIELDS)
    write_json(
        out_dir / "resize_verification.json",
        {
            "verification": verification,
            "rows": rows_written,
            "started_at": result.started_at,
            "finished_at": result.finished_at,
            "config": result.config,
        },
    )
    log("扩容演示完成，%d 行，用时 %.2f 秒" % (rows_written, time.perf_counter() - started))
    for key, value in verification.items():
        log("校验：%s = %s" % (key, value))
    passed = all(
        [
            verification["query_before_resize_ok"],
            verification["deleted_absent_ok"],
            verification["remaining_present_ok"],
            verification["reinsert_ok"],
            verification["all_present_after_reinsert"],
        ]
    )
    return 0 if passed else 1


if __name__ == "__main__":
    from exp_common import configure_utf8_stdio
    configure_utf8_stdio()
    raise SystemExit(main())
