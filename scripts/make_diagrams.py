"""生成报告用的结构示意图（功能框架、数据流），不是实验数据图。

用法：python scripts/make_diagrams.py
输出：results/figures/framework.png、results/figures/dataflow.png
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

from core.config import FIGURE_DIR  # noqa: E402
from scripts.make_charts import setup_style  # noqa: E402


def add_box(axis, x, y, width, height, text, facecolor="#D6EAF8", edgecolor="#2874A6", fontsize=9):
    box = FancyBboxPatch(
        (x - width / 2, y - height / 2),
        width,
        height,
        boxstyle="round,pad=0.012,rounding_size=0.02",
        linewidth=1.1,
        facecolor=facecolor,
        edgecolor=edgecolor,
    )
    axis.add_patch(box)
    axis.text(x, y, text, ha="center", va="center", fontsize=fontsize, linespacing=1.5)


def add_arrow(axis, start, end, color="#566573"):
    arrow = FancyArrowPatch(
        start,
        end,
        arrowstyle="-|>",
        mutation_scale=12,
        linewidth=1.2,
        color=color,
        shrinkA=2,
        shrinkB=2,
    )
    axis.add_patch(arrow)


def framework():
    figure, axis = plt.subplots(figsize=(10.5, 6.0))
    axis.set_xlim(0, 1)
    axis.set_ylim(0, 1)
    axis.axis("off")

    axis.text(0.5, 0.965, "基于散列表与字符串匹配的安全日志分析系统", ha="center", fontsize=13, weight="bold")

    # 界面层
    axis.text(0.02, 0.87, "界面层", fontsize=9, color="#7B241C", weight="bold")
    pages = ["日志管理", "索引查询", "关键词检索", "统计分析", "实验对比"]
    for index, name in enumerate(pages):
        add_box(axis, 0.16 + index * 0.17, 0.87, 0.145, 0.085, name, "#FDEBD0", "#B9770E")

    # 业务层
    axis.text(0.02, 0.68, "业务层", fontsize=9, color="#7B241C", weight="bold")
    services = [
        (0.16, "LogStore\n日志仓库与编号索引"),
        (0.42, "LogIndex\nIP / 用户双索引"),
        (0.68, "统计与筛查\n排名 / 阈值 / 导出"),
        (0.90, "实验调度\n参数 / 计时 / 结果"),
    ]
    for x, text in services:
        add_box(axis, x, 0.68, 0.22, 0.12, text, "#D5F5E3", "#1E8449")

    # 核心算法层
    axis.text(0.02, 0.45, "核心算法", fontsize=9, color="#7B241C", weight="bold")
    core_boxes = [
        (0.11, "线性探测散列表\n墓碑 / 清理 / 扩容"),
        (0.30, "链地址散列表\n桶链 / 摘链"),
        (0.49, "BF / KMP\n字符比较计数"),
        (0.68, "AC 自动机\n失配指针 / 转移表"),
        (0.87, "归并排序\n排名与并列次序"),
    ]
    for x, text in core_boxes:
        add_box(axis, x, 0.45, 0.17, 0.12, text, "#E8DAEF", "#6C3483")

    # 数据层
    axis.text(0.02, 0.20, "数据层", fontsize=9, color="#7B241C", weight="bold")
    add_box(axis, 0.28, 0.20, 0.30, 0.09, "日志列表（list）+ 编号散列表", "#F2F3F4", "#566573")
    add_box(axis, 0.66, 0.20, 0.30, 0.09, "CSV 日志文件 / 结果 CSV / 图表", "#F2F3F4", "#566573")

    for index in range(5):
        add_arrow(axis, (0.16 + index * 0.17, 0.825), (0.16 + index * 0.17, 0.745))
    add_arrow(axis, (0.16, 0.62), (0.16, 0.515))
    add_arrow(axis, (0.42, 0.62), (0.42, 0.515))
    add_arrow(axis, (0.68, 0.62), (0.68, 0.515))
    add_arrow(axis, (0.28, 0.39), (0.28, 0.255))
    add_arrow(axis, (0.66, 0.39), (0.66, 0.255))

    axis.text(0.5, 0.08, "箭头表示调用与数据依赖：界面只调用业务层，业务层只依赖手写的数据结构与算法。",
              ha="center", fontsize=8.5, color="#566573")
    axis.text(0.5, 0.035, "注：模块名与源码目录一致（app.py、ui/、core/、scripts/）。",
              ha="center", fontsize=8, color="#7F8C8D")

    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    path = FIGURE_DIR / "framework.png"
    figure.tight_layout()
    figure.savefig(path, bbox_inches="tight")
    plt.close(figure)
    print("已生成", path)


def dataflow():
    figure, axis = plt.subplots(figsize=(11.0, 4.2))
    axis.set_xlim(0, 1)
    axis.set_ylim(0, 1)
    axis.axis("off")

    steps = [
        (0.08, "① 生成 / 导入\nCSV 校验与错误行报告", "#FDEBD0"),
        (0.28, "② 建索引\nIP/用户 双散列表", "#D5F5E3"),
        (0.48, "③ 查询与检索\n按关键字的日志与 BF/KMP/AC", "#D6EAF8"),
        (0.68, "④ 统计与排名\n频次 / 失败 / 异常", "#E8DAEF"),
        (0.88, "⑤ 筛查与导出\n阈值命中 + 原因", "#FADBD8"),
    ]
    for x, text, color in steps:
        add_box(axis, x, 0.62, 0.17, 0.22, text, color, fontsize=8.5)
    for index in range(4):
        add_arrow(axis, (0.08 + index * 0.20 + 0.085, 0.62), (0.08 + (index + 1) * 0.20 - 0.085, 0.62))

    axis.text(0.5, 0.92, "日志数据流：从输入到待核查记录", ha="center", fontsize=12, weight="bold")
    axis.text(0.5, 0.22, "日志编号 log_id 贯穿全流程：索引里存编号，匹配结果带编号，筛查结果可按编号回到原记录。",
              ha="center", fontsize=9, color="#566573")

    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    path = FIGURE_DIR / "dataflow.png"
    figure.tight_layout()
    figure.savefig(path, bbox_inches="tight")
    plt.close(figure)
    print("已生成", path)


def main():
    setup_style()
    framework()
    dataflow()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
