"""根据 results/ 下的原始 CSV 生成报告用图表。

用法：
    python scripts/make_charts.py

约定：图表只读 CSV，不重算实验、不手改数值。每张图都注明固定的实验条件，
并把图名、标题、数据来源记录到 results/figures/figure_index.json。
"""

import csv
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

from core.config import FIGURE_DIR, HASH_RESULT_DIR, STRING_RESULT_DIR  # noqa: E402

_TEXT_FIELDS = {
    "scenario",
    "table_kind",
    "hash_mode",
    "algorithm",
    "text_kind",
    "case",
    "repeat",
    "approach",
    "env",
    "started_at",
    "experiment",
}

COLORS = {
    "linear": "#C0392B",
    "chained": "#2471A3",
    "BF": "#C0392B",
    "KMP": "#2471A3",
    "AC": "#1E8449",
}
KIND_LABEL = {"linear": "线性探测", "chained": "链地址"}


def setup_style():
    """中文字体与统一风格。"""
    candidates = ["Microsoft YaHei", "SimHei", "SimSun", "DejaVu Sans"]
    available = set()
    for font in font_manager.fontManager.ttflist:
        available.add(font.name)
    chosen = []
    for name in candidates:
        if name in available:
            chosen.append(name)
    if not chosen:
        chosen = ["DejaVu Sans"]
    plt.rcParams["font.sans-serif"] = chosen
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["figure.dpi"] = 150
    plt.rcParams["savefig.dpi"] = 150
    plt.rcParams["axes.grid"] = True
    plt.rcParams["grid.alpha"] = 0.3
    plt.rcParams["axes.spines.top"] = False
    plt.rcParams["axes.spines.right"] = False


def read_rows(path):
    path = Path(path)
    if not path.exists():
        return []
    rows = []
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for raw in reader:
            row = {}
            for key, value in raw.items():
                if key in _TEXT_FIELDS or key is None:
                    row[key] = value
                else:
                    try:
                        row[key] = float(value)
                    except (TypeError, ValueError):
                        row[key] = value
            rows.append(row)
    return rows


def pick(rows, **conditions):
    """按字段筛选，浮点用近似比较，字符串用相等比较。"""
    result = []
    for row in rows:
        matched = True
        for key, expected in conditions.items():
            actual = row.get(key)
            if isinstance(expected, float):
                if not isinstance(actual, float):
                    matched = False
                    break
                if abs(actual - expected) > 1e-6:
                    matched = False
                    break
            elif str(actual) != str(expected):
                matched = False
                break
        if matched:
            result.append(row)
    return result


def series(rows, x_key, y_key, **conditions):
    selected = pick(rows, **conditions)
    points = [(float(row[x_key]), float(row[y_key])) for row in selected if isinstance(row.get(y_key), float)]
    points.sort()
    return [point[0] for point in points], [point[1] for point in points]


FIGURE_INDEX = []


def save_figure(fig, name, title, caption, source):
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    path = FIGURE_DIR / name
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    FIGURE_INDEX.append(
        {
            "file": name,
            "title": title,
            "caption": caption,
            "source_csv": str(source),
        }
    )
    print("已生成 %s" % path)


def chart_build_time(hash_rows):
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.9), sharey=True)
    scenarios = [("uniform", "均匀访问"), ("hotspot", "热点访问"), ("collision", "受控碰撞(弱散列)")]
    for axis, (scenario, label) in zip(axes, scenarios):
        for kind in ("linear", "chained"):
            xs, ys = series(
                hash_rows, "n_logs", "build_seconds",
                scenario=scenario, table_kind=kind, target_load=0.5,
            )
            axis.plot(xs, ys, marker="o", color=COLORS[kind], label=KIND_LABEL[kind])
        axis.set_title("%s（装填因子 0.50）" % label)
        axis.set_xlabel("日志条数 N")
        axis.set_xscale("log")
        axis.set_xticks([10000, 50000, 100000])
        axis.set_xticklabels(["1万", "5万", "10万"])
    axes[0].set_ylabel("建索引耗时（秒）")
    axes[0].legend()
    save_figure(
        fig,
        "hash_build_time.png",
        "索引构建耗时",
        "固定装填因子 0.50、IP 索引；横轴为日志条数，纵轴为构建耗时中位数。",
        HASH_RESULT_DIR / "hash_summary.csv",
    )


def chart_asl_vs_load(hash_rows, metric, ylabel, filename, title, use_minmax=True):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=False)
    for axis, (scenario, label) in zip(axes, [("uniform", "均匀访问"), ("collision", "受控碰撞(弱散列)")]):
        for kind in ("linear", "chained"):
            selected = pick(
                hash_rows, scenario=scenario, table_kind=kind, n_logs=100000.0
            )
            selected.sort(key=lambda row: row["target_load"])
            xs = [row["actual_load"] for row in selected]
            ys = [row[metric] for row in selected]
            low_key = metric + "_min"
            high_key = metric + "_max"
            if use_minmax and selected and low_key in selected[0]:
                lower = [row[metric] - row[low_key] for row in selected]
                upper = [row[high_key] - row[metric] for row in selected]
            else:
                lower = upper = None
            axis.plot(
                xs, ys, marker="o", color=COLORS[kind], label=KIND_LABEL[kind],
            )
            if lower is not None:
                axis.fill_between(xs, [y - d for y, d in zip(ys, lower)],
                                  [y + d for y, d in zip(ys, upper)],
                                  color=COLORS[kind], alpha=0.15)
        axis.set_title(label)
        axis.set_xlabel("实际装填因子")
        axis.set_ylabel(ylabel)
        axis.set_ylim(bottom=0)
        axis.legend()
    save_figure(fig, filename, ylabel, "N=10 万，纵轴为 2000 次查询的平均值；阴影为 3 次运行的极差。", HASH_RESULT_DIR / "hash_summary.csv")


def chart_collision_compare(hash_rows):
    fig, axis = plt.subplots(figsize=(7.5, 4.4))
    for scenario, style in (("uniform", "-"), ("collision", "--")):
        for kind in ("linear", "chained"):
            selected = pick(hash_rows, scenario=scenario, table_kind=kind, n_logs=100000.0)
            selected.sort(key=lambda row: row["target_load"])
            xs = [row["actual_load"] for row in selected]
            ys = [row["success_asl"] for row in selected]
            axis.plot(
                xs, ys, style, marker="o", color=COLORS[kind],
                label="%s / %s" % (KIND_LABEL[kind], "均匀" if scenario == "uniform" else "受控碰撞"),
            )
    axis.set_xlabel("实际装填因子")
    axis.set_ylabel("成功查询平均关键字比较次数")
    axis.legend(fontsize=8)
    save_figure(
        fig, "hash_collision_asl.png", "碰撞对ASL的影响",
        "同一份均匀日志数据，collision 场景使用弱散列（FNV-1a 低 8 位）制造大量不同键冲突。",
        HASH_RESULT_DIR / "hash_summary.csv",
    )


def chart_query_time(hash_rows):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=False)
    for axis, (scenario, label) in zip(axes, [("uniform", "均匀访问"), ("collision", "受控碰撞(弱散列)")]):
        for kind in ("linear", "chained"):
            selected = pick(hash_rows, scenario=scenario, table_kind=kind, n_logs=100000.0)
            selected.sort(key=lambda row: row["target_load"])
            xs = [row["actual_load"] for row in selected]
            ys = [row["success_avg_us"] for row in selected]
            axis.plot(xs, ys, marker="o", color=COLORS[kind], label=KIND_LABEL[kind])
        axis.set_title(label)
        axis.set_xlabel("实际装填因子")
        axis.set_ylabel("单次成功查询耗时（微秒）")
        axis.legend()
    save_figure(
        fig, "hash_query_time.png", "装填因子与查询耗时",
        "计时范围只包含散列表查找，不含日志生成、CSV 读写与界面刷新。",
        HASH_RESULT_DIR / "hash_summary.csv",
    )


def chart_memory(hash_rows):
    fig, axis = plt.subplots(figsize=(7.2, 4.3))
    for kind in ("linear", "chained"):
        xs, ys = series(
            hash_rows, "n_logs", "index_peak_bytes",
            scenario="uniform", table_kind=kind, target_load=0.5,
        )
        axis.plot(xs, [value / 1024.0 for value in ys], marker="o",
                  color=COLORS[kind], label=KIND_LABEL[kind])
    axis.set_xlabel("日志条数 N")
    axis.set_xscale("log")
    axis.set_xticks([10000, 50000, 100000])
    axis.set_xticklabels(["1万", "5万", "10万"])
    axis.set_ylabel("索引峰值内存（KiB）")
    axis.legend()
    save_figure(
        fig, "hash_memory.png", "索引内存",
        "tracemalloc 只包住建索引过程，测的是索引与桶内编号列表的峰值增量。",
        HASH_RESULT_DIR / "hash_summary.csv",
    )


def chart_theory(hash_rows):
    """均匀访问、N=10 万：实测 ASL 与教科书公式对照。

    公式与本项目 ASL 口径对齐：
    - 线性探测成功：探查数 ≈ 1/2·(1+1/(1-α))，成功比较次数 = 探查数；
    - 线性探测失败：探查数 ≈ 1/2·(1+1/(1-α)^2)，失败比较次数 = 探查数 − 1（空槽不算比较）；
    - 链地址成功：≈ 1 + α/2；链地址失败：≈ α。
    """
    def linear_success(alpha):
        return 0.5 * (1.0 + 1.0 / (1.0 - alpha))

    def linear_failed(alpha):
        return 0.5 * (1.0 + 1.0 / (1.0 - alpha) ** 2) - 1.0

    def chained_success(alpha):
        return 1.0 + alpha / 2.0

    def chained_failed(alpha):
        return alpha

    metrics = (
        ("success_asl", "成功查询平均关键字比较次数", linear_success, chained_success),
        ("failed_asl", "失败查询平均关键字比较次数", linear_failed, chained_failed),
    )
    figure, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    for axis, (metric, ylabel, theory_linear, theory_chained) in zip(axes, metrics):
        for kind, theory in (("linear", theory_linear), ("chained", theory_chained)):
            selected = pick(hash_rows, scenario="uniform", table_kind=kind, n_logs=100000.0)
            selected.sort(key=lambda row: row["actual_load"])
            xs = [row["actual_load"] for row in selected]
            ys = [row[metric] for row in selected]
            axis.plot(xs, ys, marker="o", color=COLORS[kind], label="%s 实测" % KIND_LABEL[kind])
            axis.plot(
                xs,
                [theory(min(value, 0.999)) for value in xs],
                linestyle="--",
                color=COLORS[kind],
                label="%s 理论" % KIND_LABEL[kind],
            )
        axis.set_xlabel("实际装填因子")
        axis.set_ylabel(ylabel)
        axis.set_ylim(bottom=0)
        axis.legend(fontsize=8)
    figure.text(
        0.5,
        0.015,
        "理论曲线假设均匀散列、无删除、充分大的表；实测点为 2000 次查询的平均比较次数。",
        ha="center",
        fontsize=8.5,
        color="#566573",
    )
    save_figure(
        figure,
        "hash_asl_theory.png",
        "实测与理论 ASL",
        "N=10 万、均匀访问；理论公式见 report 第 5.3.3 节，失败比较次数按“空槽不算比较”换算。",
        HASH_RESULT_DIR / "hash_summary.csv",
    )


def chart_string(hash_unused, string_rows):
    metrics = [
        ("char_compares", "字符比较次数", "string_compares.png", "图 5-7 BF/KMP 的字符比较次数（关键词长 8）"),
        ("search_us", "搜索耗时（微秒）", "string_time.png", "图 5-8 BF/KMP 的搜索耗时（关键词长 8）"),
    ]
    kinds = [("low_repeat", "低重复文本"), ("high_repeat", "高重复文本"), ("stress", "重复前缀压力文本")]
    for metric, ylabel, filename, title in metrics:
        fig, axes = plt.subplots(1, 3, figsize=(13, 3.9), sharey=False)
        for axis, (kind, label) in zip(axes, kinds):
            case = "stress" if kind == "stress" else "present"
            for algorithm in ("BF", "KMP"):
                selected = pick(
                    string_rows, text_kind=kind, algorithm=algorithm,
                    keyword_length=8.0, case=case,
                )
                selected.sort(key=lambda row: row["text_length"])
                xs = [row["text_length"] for row in selected]
                ys = [row[metric] for row in selected]
                axis.plot(
                    xs, ys, marker="o", linestyle="--" if algorithm == "BF" else "-",
                    color=COLORS[algorithm], label=algorithm,
                )
            axis.set_title(label)
            axis.set_xlabel("文本长度（字符）")
            axis.set_xscale("log", base=2)
            axis.set_xticks([128, 1024, 8192])
            axis.set_xticklabels(["128", "1024", "8192"])
        axes[0].set_ylabel(ylabel)
        axes[0].legend()
        save_figure(
            fig, filename, ylabel,
            "关键词存在于文本中；位置单位为 Python 字符下标；耗时中位数来自 3 次运行。",
            STRING_RESULT_DIR / "string_summary.csv",
        )


def chart_keyword_length(string_rows):
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.9), sharey=False)
    kinds = [("low_repeat", "低重复文本"), ("high_repeat", "高重复文本"), ("stress", "重复前缀压力文本")]
    for axis, (kind, label) in zip(axes, kinds):
        case = "stress" if kind == "stress" else "present"
        for algorithm in ("BF", "KMP"):
            selected = pick(
                string_rows, text_kind=kind, algorithm=algorithm,
                text_length=8192.0, case=case,
            )
            selected.sort(key=lambda row: row["keyword_length"])
            xs = [row["keyword_length"] for row in selected]
            ys = [row["char_compares"] for row in selected]
            axis.plot(
                xs, ys, marker="o", linestyle="--" if algorithm == "BF" else "-",
                color=COLORS[algorithm], label=algorithm,
            )
        axis.set_title(label)
        axis.set_xlabel("关键词长度（字符）")
    axes[0].set_ylabel("字符比较次数")
    axes[0].legend()
    save_figure(
        fig, "string_keyword_length.png", "关键词长度影响",
        "文本固定 8192 字符，关键词存在于文本中。",
        STRING_RESULT_DIR / "string_summary.csv",
    )


def chart_ac(ac_rows, log_rows):
    fig, axis = plt.subplots(figsize=(7.6, 4.4))
    pattern_counts = sorted({row["pattern_count"] for row in ac_rows})
    ac_total = []
    kmp_total = []
    ac_match = []
    kmp_match = []
    for count in pattern_counts:
        row = pick(ac_rows, pattern_count=count)[0]
        ac_total.append(row["ac_total_us"])
        kmp_total.append(row["kmp_total_us"])
        ac_match.append(row["ac_match_us"])
        kmp_match.append(row["kmp_match_us"])
    axis.plot(pattern_counts, ac_total, marker="o", color=COLORS["AC"], label="AC 总耗时（构建+匹配）")
    axis.plot(pattern_counts, kmp_total, marker="s", color=COLORS["KMP"], label="逐关键词 KMP 总耗时")
    axis.plot(pattern_counts, ac_match, marker="o", linestyle="--", color=COLORS["AC"], alpha=0.6, label="AC 匹配")
    axis.plot(pattern_counts, kmp_match, marker="s", linestyle="--", color=COLORS["KMP"], alpha=0.6, label="KMP 匹配")
    axis.set_xlabel("关键词数量")
    axis.set_ylabel("耗时（微秒）")
    axis.legend(fontsize=8)
    save_figure(
        fig, "ac_vs_kmp.png", "AC与KMP多关键词对比",
        "所有匹配结果先与逐关键词 KMP 逐项核对一致，再比较耗时。",
        STRING_RESULT_DIR / "ac_summary.csv",
    )

    if log_rows:
        fig, axis = plt.subplots(figsize=(6.4, 4.2))
        labels = []
        build_values = []
        match_values = []
        for row in log_rows:
            labels.append(row["approach"])
            build_values.append(row["build_us"] / 1000.0)
            match_values.append(row["match_us"] / 1000.0)
        positions = list(range(len(labels)))
        axis.bar(positions, build_values, width=0.55, label="预处理", color="#AEB6BF")
        axis.bar(positions, match_values, width=0.55, bottom=build_values, label="检索", color="#5D6D7E")
        axis.set_xticks(positions)
        axis.set_xticklabels(labels)
        axis.set_ylabel("耗时（毫秒）")
        axis.legend()
        save_figure(
            fig, "log_search.png", "模拟日志端到端检索",
            "对生成的日志消息逐条检索，两种方法命中日志条数与匹配总数一致。",
            STRING_RESULT_DIR / "log_search_summary.csv",
        )


def chart_resize(resize_rows):
    if not resize_rows:
        return
    fig, axis = plt.subplots(figsize=(7.6, 4.3))
    xs = [row["keys"] for row in resize_rows]
    capacities = [row["capacity"] for row in resize_rows]
    axis.step(xs, capacities, where="post", color="#2471A3", label="容量")
    axis.set_xlabel("已插入不同键数量")
    axis.set_ylabel("表容量")
    axis2 = axis.twinx()
    axis2.plot(xs, [row["load_factor"] for row in resize_rows], color="#C0392B", alpha=0.7, label="装填因子")
    axis2.set_ylabel("装填因子")
    axis2.grid(False)
    lines = axis.get_lines() + axis2.get_lines()
    axis.legend(lines, [line.get_label() for line in lines], loc="upper left", fontsize=8)
    save_figure(
        fig, "resize_demo.png", "动态扩容演示",
        "每次新键插入检查装填因子，超过 0.75 就扩容到下一个质数容量并重新散列。",
        HASH_RESULT_DIR / "resize_demo.csv",
    )


def main():
    setup_style()
    hash_rows = read_rows(HASH_RESULT_DIR / "hash_summary.csv")
    string_rows = read_rows(STRING_RESULT_DIR / "string_summary.csv")
    ac_rows = read_rows(STRING_RESULT_DIR / "ac_summary.csv")
    log_rows = read_rows(STRING_RESULT_DIR / "log_search_summary.csv")
    resize_rows = read_rows(HASH_RESULT_DIR / "resize_demo.csv")

    if not hash_rows:
        print("缺少 results/hash/hash_summary.csv，请先运行实验")
    else:
        chart_build_time(hash_rows)
        chart_asl_vs_load(
            hash_rows, "success_asl", "成功查询平均关键字比较次数",
            "hash_asl_success.png",
            "图 5-2 装填因子与成功查询的平均查找长度（N=10 万）",
        )
        chart_asl_vs_load(
            hash_rows, "failed_asl", "失败查询平均关键字比较次数",
            "hash_asl_failed.png",
            "图 5-3 装填因子与失败查询的平均查找长度（N=10 万）",
        )
        chart_collision_compare(hash_rows)
        chart_query_time(hash_rows)
        chart_memory(hash_rows)
        chart_theory(hash_rows)

    if string_rows:
        chart_string(hash_rows, string_rows)
        chart_keyword_length(string_rows)
    if ac_rows:
        chart_ac(ac_rows, log_rows)
    if resize_rows:
        chart_resize(resize_rows)

    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    with open(FIGURE_DIR / "figure_index.json", "w", encoding="utf-8") as handle:
        json.dump(FIGURE_INDEX, handle, ensure_ascii=False, indent=2)
    print("共生成 %d 张图，索引写入 %s" % (len(FIGURE_INDEX), FIGURE_DIR / "figure_index.json"))
    return 0


if __name__ == "__main__":
    from exp_common import configure_utf8_stdio
    configure_utf8_stdio()
    raise SystemExit(main())
