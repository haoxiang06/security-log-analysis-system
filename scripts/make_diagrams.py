"""生成报告用的结构示意图（功能框架、数据流），不是实验数据图。

用法：python scripts/make_diagrams.py
输出：results/figures/framework.png、results/figures/dataflow.png

布局约定：所有坐标都落在 [0.03, 0.98] 内，文字用 box 内的换行控制长度，
避免出现方框重叠、文字压住行标签或图片被裁边。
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


def add_box(axis, x, y, width, height, text, facecolor="#D6EAF8",
            edgecolor="#2874A6", fontsize=10):
    box = FancyBboxPatch(
        (x - width / 2, y - height / 2),
        width,
        height,
        boxstyle="round,pad=0.005,rounding_size=0.012",
        linewidth=1.0,
        facecolor=facecolor,
        edgecolor=edgecolor,
    )
    axis.add_patch(box)
    axis.text(x, y, text, ha="center", va="center", fontsize=fontsize, linespacing=1.45)


def add_arrow(axis, start, end, color="#566573", width=1.1):
    arrow = FancyArrowPatch(
        start,
        end,
        arrowstyle="-|>",
        mutation_scale=11,
        linewidth=width,
        color=color,
        shrinkA=1,
        shrinkB=1,
    )
    axis.add_patch(arrow)


def row_centers(start, count, width, gap):
    """计算一行等宽方框的中心 x 坐标。"""
    centers = []
    for index in range(count):
        centers.append(start + width / 2 + index * (width + gap))
    return centers


def framework():
    figure, axis = plt.subplots(figsize=(8.8, 5.2))
    axis.set_xlim(0, 1)
    axis.set_ylim(0, 1)
    axis.axis("off")

    axis.text(0.5, 0.965, "基于散列表与字符串匹配的安全日志分析系统",
              ha="center", va="center", fontsize=14, weight="bold")

    content_left = 0.10
    content_right = 0.975
    content_width = content_right - content_left

    # ---------- 界面层 ----------
    ui_y = 0.855
    ui_width = (content_width - 4 * 0.026) / 5
    ui_centers = row_centers(content_left, 5, ui_width, 0.026)
    axis.text(0.015, ui_y, "界面层", ha="left", va="center",
              fontsize=10, color="#7B241C", weight="bold")
    for center, label in zip(ui_centers, ["日志管理", "索引查询", "关键词检索", "统计分析", "实验对比"]):
        add_box(axis, center, ui_y, ui_width, 0.085, label, "#FDEBD0", "#B9770E", fontsize=10.5)

    # ---------- 业务层 ----------
    service_y = 0.655
    service_width = (content_width - 3 * 0.026) / 4
    service_centers = row_centers(content_left, 4, service_width, 0.026)
    axis.text(0.015, service_y, "业务层", ha="left", va="center",
              fontsize=10, color="#7B241C", weight="bold")
    services = [
        "LogStore\n日志仓库 / 编号索引",
        "LogIndex\nIP / 用户双索引",
        "统计与筛查\n排名 / 阈值 / 导出",
        "实验调度\n参数 / 计时 / 结果",
    ]
    for center, label in zip(service_centers, services):
        add_box(axis, center, service_y, service_width, 0.115, label, "#D5F5E3", "#1E8449")

    # ---------- 核心算法层 ----------
    core_y = 0.445
    core_width = (content_width - 4 * 0.026) / 5
    core_centers = row_centers(content_left, 5, core_width, 0.026)
    axis.text(0.015, core_y, "核心算法", ha="left", va="center",
              fontsize=10, color="#7B241C", weight="bold")
    cores = [
        "线性探测表\n墓碑 / 清理 / 扩容",
        "链地址表\n桶链 / 摘链",
        "BF / KMP\n字符比较计数",
        "AC 自动机\n失配指针 / 转移表",
        "归并排序\n排名与并列次序",
    ]
    for center, label in zip(core_centers, cores):
        add_box(axis, center, core_y, core_width, 0.115, label, "#E8DAEF", "#6C3483")

    # ---------- 数据层 ----------
    data_y = 0.215
    data_width = (content_width - 0.04) / 2
    data_centers = row_centers(content_left, 2, data_width, 0.04)
    axis.text(0.015, data_y, "数据层", ha="left", va="center",
              fontsize=10, color="#7B241C", weight="bold")
    data_boxes = [
        "内存结构\n日志列表 + 编号散列表 + 双关键字索引",
        "文件与产物\nCSV 日志 / 结果 CSV / 图表 PNG",
    ]
    for center, label in zip(data_centers, data_boxes):
        add_box(axis, center, data_y, data_width, 0.10, label, "#F2F3F4", "#566573")

    # ---------- 层间箭头 ----------
    middle = (content_left + content_right) / 2
    add_arrow(axis, (middle, 0.808), (middle, 0.716))
    axis.text(middle + 0.012, 0.762, "调用", ha="left", va="center", fontsize=9, color="#566573")
    add_arrow(axis, (middle, 0.594), (middle, 0.506))
    axis.text(middle + 0.012, 0.550, "使用", ha="left", va="center", fontsize=9, color="#566573")
    add_arrow(axis, (data_centers[0], 0.384), (data_centers[0], 0.268))
    add_arrow(axis, (data_centers[1], 0.384), (data_centers[1], 0.268))
    axis.text(data_centers[0] + 0.012, 0.326, "读写", ha="left", va="center", fontsize=9, color="#566573")

    axis.text(0.5, 0.105, "箭头表示调用与数据依赖：界面只调用业务层，业务层只依赖手写的数据结构与算法。",
              ha="center", fontsize=9.5, color="#566573")
    axis.text(0.5, 0.055, "注：模块名与源码目录一致（app.py、ui/、core/、scripts/）。",
              ha="center", fontsize=9, color="#7F8C8D")

    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    path = FIGURE_DIR / "framework.png"
    figure.tight_layout()
    figure.savefig(path, bbox_inches="tight")
    plt.close(figure)
    print("已生成", path)


def dataflow():
    figure, axis = plt.subplots(figsize=(9.6, 3.4))
    axis.set_xlim(0, 1)
    axis.set_ylim(0, 1)
    axis.axis("off")

    axis.text(0.5, 0.92, "日志数据流：从输入到待核查记录", ha="center",
              fontsize=14, weight="bold")

    left = 0.035
    right = 0.975
    count = 5
    gap = 0.03
    width = (right - left - gap * (count - 1)) / count
    centers = row_centers(left, count, width, gap)
    y = 0.56
    height = 0.26
    steps = [
        ("① 生成 / 导入\nCSV 校验与错误行报告", "#FDEBD0", "#B9770E"),
        ("② 建索引\nIP / 用户双散列表", "#D5F5E3", "#1E8449"),
        ("③ 查询与检索\n按关键字或 BF/KMP/AC", "#D6EAF8", "#2874A6"),
        ("④ 统计与排名\n频次 / 失败 / 异常", "#E8DAEF", "#6C3483"),
        ("⑤ 筛查与导出\n阈值命中 + 原因", "#FADBD8", "#C0392B"),
    ]
    for center, (label, face, edge) in zip(centers, steps):
        add_box(axis, center, y, width, height, label, face, edge, fontsize=10.5)

    for index in range(count - 1):
        start = centers[index] + width / 2 + 0.004
        end = centers[index + 1] - width / 2 - 0.004
        add_arrow(axis, (start, y), (end, y))

    axis.text(0.5, 0.24, "日志编号 log_id 贯穿全流程：索引里存编号，匹配结果带编号，筛查结果可按编号回到原记录。",
              ha="center", fontsize=10, color="#566573")
    axis.text(0.5, 0.12, "每一步都由同一套 core 实现完成，界面与命令行实验共用这些函数。",
              ha="center", fontsize=9, color="#7F8C8D")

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
    from exp_common import configure_utf8_stdio
    configure_utf8_stdio()
    raise SystemExit(main())
