"""实验脚本的公共工具：日志输出、环境检查、结果保存。"""

import io
import json
import os
import platform
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.experiments import environment_summary, write_csv  # noqa: E402


def configure_utf8_stdio():
    """把真实进程的标准输出切到 UTF-8，避免 Windows 默认 GBK 无法输出 µ。

    只处理 io.TextIOWrapper（真实控制台/管道）。pytest 的捕获流通常不是这个类型，
    因此不会在测试进程里改掉调用者的捕获对象。出错时静默跳过，由写日志的兜底处理。
    """
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass


def utf8_environment(base=None):
    """子进程环境：强制 Python 使用 UTF-8 模式与 UTF-8 标准输出。"""
    env = dict(os.environ if base is None else base)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def make_logger(prefix=""):
    """带时间戳的进度输出；每行立即 flush，批处理里能实时看到阶段。"""

    def log(message):
        stamp = time.strftime("%H:%M:%S")
        text = "[%s] %s%s" % (stamp, prefix, message)
        try:
            print(text, flush=True)
        except UnicodeEncodeError:
            # 极少数调用者仍把 stdout 设成 GBK 且无法 reconfigure：
            # 直接按 UTF-8 字节写入底层 buffer，保证微秒符号不丢。
            buffer = getattr(sys.stdout, "buffer", None)
            if buffer is None:
                raise
            buffer.write((text + "\n").encode("utf-8", "replace"))
            buffer.flush()

    return log


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
    return path


def check_environment(log=None, require_docx=False):
    """检查解释器与关键依赖，返回问题列表；空列表表示全部就绪。

    python-docx 只在生成 Word 报告时需要，默认降级为提示，不算实验阻塞。
    """
    problems = []
    warnings = []
    details = []
    details.append(("解释器", sys.executable))
    details.append(("Python", platform.python_version()))

    try:
        import tkinter

        details.append(("Tkinter", "Tk %s" % tkinter.TkVersion))
    except Exception as error:  # pragma: no cover - 环境相关
        problems.append("Tkinter 不可用：%s" % error)

    try:
        import matplotlib

        details.append(("Matplotlib", matplotlib.__version__))
    except Exception as error:  # pragma: no cover
        problems.append("Matplotlib 不可用：%s" % error)

    try:
        import docx

        details.append(("python-docx", getattr(docx, "__version__", "已安装")))
    except Exception as error:  # pragma: no cover
        message = "python-docx 不可用：%s" % error
        if require_docx:
            problems.append(message)
        else:
            warnings.append(message + "（不影响实验，只影响生成报告）")

    try:
        import pytest

        details.append(("pytest", pytest.__version__))
    except Exception as error:  # pragma: no cover
        problems.append("pytest 不可用：%s" % error)

    if log is not None:
        for name, value in details:
            log("环境：%s = %s" % (name, value))
        for warning in warnings:
            log("环境提示：%s" % warning)
        for problem in problems:
            log("环境问题：%s" % problem)
    return problems


def save_result(
    result,
    out_dir,
    raw_fields,
    summary_fields,
    raw_name="raw.csv",
    summary_name="summary.csv",
    meta_name="run_meta.json",
    mode="full",
    extra=None,
):
    """保存原始 CSV、汇总 CSV 与指定的元数据文件。返回写出的文件路径清单。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    if result.rows:
        written.append(write_csv(out_dir / raw_name, result.rows, raw_fields))
    if result.summary:
        written.append(write_csv(out_dir / summary_name, result.summary, summary_fields))
    meta = {
        "experiment": result.name,
        "mode": mode,
        "started_at": result.started_at,
        "finished_at": result.finished_at,
        "completed": result.completed,
        "missing": result.missing,
        "stopped": result.stopped,
        "raw_rows": len(result.rows),
        "summary_rows": len(result.summary),
        "config": result.config,
        "environment": environment_summary(),
    }
    timing_modes = []
    for row in result.rows:
        value = row.get("timing_mode")
        if value and value not in timing_modes:
            timing_modes.append(value)
    if timing_modes:
        meta["timing_modes"] = timing_modes
        meta["measurement_note"] = (
            "计时路径关闭统计字段与字符比较计数；ASL/冲突等指标由独立计数路径得到。"
        )
    if extra:
        meta.update(extra)
    meta_path = out_dir / meta_name
    write_json(meta_path, meta)
    return [str(out_dir / raw_name), str(out_dir / summary_name), str(meta_path)]


def print_summary_table(rows, columns, log, limit=8):
    """在控制台打印一张简化表，便于确认结果已经生成。"""
    if not rows:
        log("（没有可打印的汇总行）")
        return
    header = " | ".join(str(name) for name, _key in columns)
    log(header)
    for row in rows[:limit]:
        cells = []
        for _name, key in columns:
            value = row.get(key, "")
            if isinstance(value, float):
                cells.append("%.4f" % value)
            else:
                cells.append(str(value))
        log(" | ".join(cells))
