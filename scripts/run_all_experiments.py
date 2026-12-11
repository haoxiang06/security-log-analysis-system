"""完整实验复现入口：环境检查 → 数据生成 → 正确性测试 → 实验 → 汇总 → 绘图。

用法：
    python scripts/run_all_experiments.py            # 完整矩阵（报告用）
    python scripts/run_all_experiments.py --quick    # 冒烟模式，结果写入 results/quick/
    python scripts/run_all_experiments.py --skip-tests

任一阶段失败或被停止时，脚本以非 0 状态退出，并列出未完成的部分。
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core.config import RESULTS_DIR, RUNLOG_DIR, ensure_directories  # noqa: E402
from exp_common import check_environment, make_logger, utf8_environment, write_json  # noqa: E402

PYTHON = sys.executable


class StepFailure(Exception):
    pass


def run_command(label, args, log, log_handle, timeout=None):
    log("开始：%s" % label)
    command = [PYTHON] + args
    log("命令：%s" % " ".join(command))
    started = time.perf_counter()
    # 逐行读取子进程输出：实验脚本会打印几十行进度，若用 capture_output
    # 一次性读取，管道缓冲区写满后子进程会阻塞、父进程又在等它结束，造成死锁。
    process = subprocess.Popen(
        command,
        cwd=str(PROJECT_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        env=utf8_environment(),
    )
    assert process.stdout is not None
    for line in process.stdout:
        line = line.rstrip("\n")
        print(line, flush=True)
        log_handle.write(line + "\n")
        log_handle.flush()
    try:
        returncode = process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
        log("%s 超时，已终止" % label)
        raise StepFailure("%s 超时" % label)
    elapsed = time.perf_counter() - started
    log("结束：%s（%.1f 秒，退出码 %d）" % (label, elapsed, returncode))
    if returncode != 0:
        raise StepFailure("%s 失败，退出码 %d" % (label, returncode))
    return elapsed


def main(argv=None):
    parser = argparse.ArgumentParser(description="完整实验复现")
    parser.add_argument("--quick", action="store_true", help="冒烟模式（小规模）")
    parser.add_argument("--skip-tests", action="store_true", help="跳过正确性测试")
    parser.add_argument("--skip-data", action="store_true", help="跳过数据文件生成")
    args = parser.parse_args(argv)

    ensure_directories()
    RUNLOG_DIR.mkdir(parents=True, exist_ok=True)
    log = make_logger("总控 ")
    mode = "quick" if args.quick else "full"
    log_path = RUNLOG_DIR / ("reproduce_%s_%s.log" % (mode, time.strftime("%Y%m%d_%H%M%S")))
    started_all = time.perf_counter()
    started_at_text = time.strftime("%Y-%m-%d %H:%M:%S")
    steps = []
    missing = []
    status = "ok"

    with open(log_path, "w", encoding="utf-8") as log_handle:
        log_handle.write("完整实验复现 模式=%s 开始=%s\n" % (mode, time.strftime("%Y-%m-%d %H:%M:%S")))
        try:
            log("第 1 步：环境检查")
            problems = check_environment(log)
            if problems:
                raise StepFailure("；".join(problems))
            steps.append("环境检查")

            if not args.skip_data:
                log("第 2 步：生成演示数据与实验矩阵数据")
                run_command(
                    "生成数据",
                    ["scripts/generate_data.py", "--demo"],
                    log,
                    log_handle,
                )
                if not args.quick:
                    run_command(
                        "生成实验矩阵数据",
                        ["scripts/generate_data.py", "--matrix"],
                        log,
                        log_handle,
                    )
                steps.append("数据生成")
            else:
                log("第 2 步：按要求跳过数据生成")

            if not args.skip_tests:
                log("第 3 步：正确性测试")
                run_command(
                    "pytest 正确性测试",
                    ["-m", "pytest", "tests", "-q"],
                    log,
                    log_handle,
                )
                steps.append("正确性测试")
            else:
                log("第 3 步：按要求跳过正确性测试")

            extra = ["--quick"] if args.quick else []
            log("第 4 步：散列表实验")
            run_command(
                "散列表实验",
                ["scripts/run_hash_experiments.py"] + extra,
                log,
                log_handle,
            )
            steps.append("散列表实验")

            log("第 5 步：字符串匹配实验")
            run_command(
                "字符串匹配实验",
                ["scripts/run_string_experiments.py"] + extra,
                log,
                log_handle,
            )
            steps.append("字符串匹配实验")

            log("第 6 步：动态扩容演示")
            resize_args = ["scripts/run_resize_demo.py"]
            if args.quick:
                resize_args += ["--out", str(RESULTS_DIR / "quick" / "hash")]
            run_command(
                "动态扩容演示",
                resize_args,
                log,
                log_handle,
            )
            steps.append("动态扩容演示")

            log("第 7 步：汇总与绘图")
            if args.quick:
                log("冒烟模式不重新绘图；图表只使用完整实验的 CSV")
                steps.append("汇总与绘图（跳过）")
            else:
                run_command(
                    "生成结构图",
                    ["scripts/make_diagrams.py"],
                    log,
                    log_handle,
                )
                run_command(
                    "绘图",
                    ["scripts/make_charts.py"],
                    log,
                    log_handle,
                )
                steps.append("汇总与绘图")

            log("第 8 步：核对结果文件")
            missing = collect_missing(mode)
            if missing:
                raise StepFailure("缺少结果文件：%s" % ", ".join(missing))
        except StepFailure as error:
            status = "failed"
            log("失败：%s" % error)
        except Exception as error:  # pragma: no cover - 兜底
            status = "failed"
            log("异常终止：%r" % error)

        elapsed = time.perf_counter() - started_all
        summary = {
            "mode": mode,
            "status": status,
            "started_at": started_at_text,
            "finished_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "elapsed_seconds": elapsed,
            "steps_completed": steps,
            "missing": missing,
            "log_path": str(log_path),
            "python": PYTHON,
        }
        write_json(RUNLOG_DIR / ("reproduce_%s_summary.json" % mode), summary)
        log_handle.write("\n结果：%s，用时 %.1f 秒\n" % (status, elapsed))
        log_handle.write("日志：%s\n" % log_path)

    log("全部步骤完成情况：%s" % "、".join(steps))
    log("用时 %.1f 秒，日志文件：%s" % (time.perf_counter() - started_all, log_path))
    if status != "ok":
        log("复现未全部成功，缺少：%s" % (", ".join(missing) if missing else "见日志"))
        return 1
    log("复现成功：原始 CSV、图表和运行记录均已更新")
    return 0


def collect_missing(mode):
    """核对关键输出文件是否存在。"""
    suffix = Path("quick") if mode == "quick" else Path()
    base = RESULTS_DIR / suffix if mode == "quick" else RESULTS_DIR
    required = [
        base / "hash" / "hash_raw.csv",
        base / "hash" / "hash_summary.csv",
        base / "hash" / "resize_demo.csv",
        base / "string" / "string_raw.csv",
        base / "string" / "string_summary.csv",
        base / "string" / "ac_raw.csv",
        base / "string" / "ac_summary.csv",
        base / "string" / "log_search_summary.csv",
        base / "string" / "string_run_meta.json",
        base / "string" / "ac_run_meta.json",
        base / "string" / "log_search_run_meta.json",
        base / "string" / "string_experiments_manifest.json",
        PROJECT_ROOT / "config" / "experiments.json",
    ]
    if mode != "quick":
        required.extend(
            [
                RESULTS_DIR / "figures" / "figure_index.json",
                RESULTS_DIR / "figures" / "framework.png",
                RESULTS_DIR / "figures" / "dataflow.png",
            ]
        )
    missing = []
    for path in required:
        if not path.exists():
            missing.append(str(path.relative_to(PROJECT_ROOT)))
    return missing


if __name__ == "__main__":
    from exp_common import configure_utf8_stdio
    configure_utf8_stdio()
    raise SystemExit(main())
