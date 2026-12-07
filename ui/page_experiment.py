"""页面五：实验对比（在界面里跑实验、载入完整结果、查看真实图表）。"""

import time
import tkinter as tk
from tkinter import messagebox, ttk

from core.config import FIGURE_DIR, HASH_RESULT_DIR, RESULTS_DIR
from core.experiments import (
    HASH_ROW_FIELDS,
    HASH_SUMMARY_FIELDS,
    load_experiment_config,
    read_rows_csv,
    run_hash_experiments,
    write_csv,
)
from ui.common import ImagePanel, make_treeview, scaled_px, set_tree_rows

MODES = (("quick", "快速冒烟（小规模，约几秒）"), ("full", "完整矩阵（1万/5万/10万，约 1~3 分钟）"))
QUICK_OVERRIDES = {
    "sizes": [2000, 5000],
    "target_loads": [0.5, 0.75],
    "success_queries": 500,
    "failed_queries": 500,
    "repeats": 2,
    "warmup": 1,
}
COLORS = {"linear": "#C0392B", "chained": "#2471A3"}
KIND_LABELS = {"linear": "线性探测", "chained": "链地址"}


class ExperimentPage(ttk.Frame):
    """实验对比页面。"""

    def __init__(self, parent, app):
        super().__init__(parent, padding=8)
        self.app = app
        self._last_result = None
        self._figure_files = []
        self._build()
        self.refresh_figure_list()

    # ---------- 布局 ----------
    def _build(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1, minsize=scaled_px(self, 200))

        controls = ttk.Frame(self)
        controls.grid(row=0, column=0, sticky="ew")
        ttk.Label(controls, text="实验模式").pack(side="left")
        self.mode_var = tk.StringVar(value=MODES[0][1])
        ttk.Combobox(
            controls,
            values=[label for _value, label in MODES],
            width=26,
            state="readonly",
            textvariable=self.mode_var,
        ).pack(side="left", padx=(4, 8))
        ttk.Button(controls, text="运行实验", command=self.run_experiment).pack(side="left")
        ttk.Button(controls, text="停止", command=self.app.stop_task).pack(side="left", padx=4)
        ttk.Button(controls, text="载入完整结果", command=self.load_saved_results).pack(side="left", padx=(12, 4))

        ttk.Label(controls, text="已有图表").pack(side="left", padx=(12, 2))
        self.figure_var = tk.StringVar()
        self.figure_box = ttk.Combobox(controls, values=[], width=24, state="readonly", textvariable=self.figure_var)
        self.figure_box.pack(side="left", padx=(2, 4))
        ttk.Button(controls, text="查看图表", command=self.show_selected_figure).pack(side="left")
        ttk.Button(controls, text="刷新", command=self.refresh_figure_list).pack(side="left", padx=4)

        self.info_var = tk.StringVar(
            value="可运行快速实验，或载入 scripts/run_all_experiments.py 生成的完整结果 CSV。"
        )
        ttk.Label(self, textvariable=self.info_var, style="Info.TLabel").grid(row=1, column=0, sticky="w", pady=(6, 4))

        columns = (
            ("n", "规模 N", 80, "center"),
            ("scenario", "场景", 85, "center"),
            ("kind", "实现", 90, "center"),
            ("load", "目标装填", 80, "center"),
            ("actual", "实际装填", 80, "center"),
            ("build", "构建 ms", 90, "center"),
            ("success", "成功 ASL", 90, "center"),
            ("failed", "失败 ASL", 90, "center"),
            ("us", "成功查询 µs", 100, "center"),
            ("collision", "冲突插入", 90, "center"),
        )
        container, self.tree = make_treeview(self, columns, height=10)
        container.grid(row=2, column=0, sticky="nsew")

        self.figure_panel = ImagePanel(self, width=1320, height=240)
        self.figure_panel.grid(row=3, column=0, sticky="ew", pady=(6, 0))
        self.figure_panel.show_message("运行实验或载入完整结果后在这里显示对比图")

    # ---------- 已有图表 ----------
    def refresh_figure_list(self):
        files = []
        if FIGURE_DIR.exists():
            for path in sorted(FIGURE_DIR.glob("*.png")):
                files.append(path.name)
        self._figure_files = files
        self.figure_box.configure(values=files)
        if files and not self.figure_var.get():
            self.figure_var.set(files[0])

    def show_selected_figure(self):
        name = self.figure_var.get()
        if not name:
            messagebox.showinfo("没有图表", "results/figures 下还没有图表，请先运行完整实验或绘图脚本。")
            return
        path = FIGURE_DIR / name
        if not path.exists():
            messagebox.showerror("图表不存在", str(path))
            return
        from PIL import Image, ImageTk

        image = Image.open(path)
        max_width = scaled_px(self, 1000)
        max_height = scaled_px(self, 700)
        ratio = min(max_width / image.width, max_height / image.height, 1.0)
        if ratio < 1.0:
            image = image.resize((int(image.width * ratio), int(image.height * ratio)), Image.LANCZOS)
        window = tk.Toplevel(self)
        window.title("实验图表：%s" % name)
        photo = ImageTk.PhotoImage(image)
        label = ttk.Label(window, image=photo)
        label.image = photo
        label.pack(padx=8, pady=8)
        ttk.Button(window, text="关闭", command=window.destroy).pack(pady=(0, 8))
        self.info_var.set("正在查看已有图表：%s（来自真实实验 CSV）" % name)

    # ---------- 运行实验 ----------
    def _mode(self):
        for value, label in MODES:
            if label == self.mode_var.get():
                return value
        return "quick"

    def run_experiment(self):
        mode = self._mode()
        config = load_experiment_config()
        hash_config = dict(config["hash"])
        if mode == "quick":
            hash_config.update(QUICK_OVERRIDES)

        def work(progress, should_stop):
            return run_hash_experiments(hash_config, progress=progress, should_stop=should_stop)

        self.info_var.set("实验运行中：%s 模式，结果会写入 results/gui_runs/…" % mode)
        self.app.start_task("散列表实验（%s）" % mode, work, self._finish_experiment)

    def _finish_experiment(self, result):
        self._last_result = result
        self._fill_tree(result.summary)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        out_dir = RESULTS_DIR / "gui_runs" / stamp
        out_dir.mkdir(parents=True, exist_ok=True)
        if result.rows:
            write_csv(out_dir / "hash_raw.csv", result.rows, HASH_ROW_FIELDS)
        if result.summary:
            write_csv(out_dir / "hash_summary.csv", result.summary, HASH_SUMMARY_FIELDS)

        status = "完成"
        if result.stopped:
            status = "已停止（完成 %d 组，未完成 %d 组）" % (len(result.completed), len(result.missing))
        self.info_var.set(
            "实验%s：汇总 %d 组，结果目录 %s"
            % (status, len(result.summary), out_dir.relative_to(RESULTS_DIR.parent))
        )
        self._draw_summary(result.summary, "本次实验（界面内运行）")
        self.app.set_status("实验%s：%d 组汇总结果" % (status, len(result.summary)))

    # ---------- 载入完整结果 ----------
    def load_saved_results(self):
        path = HASH_RESULT_DIR / "hash_summary.csv"
        if not path.exists():
            messagebox.showinfo(
                "还没有完整结果",
                "未找到 %s。\n请先运行：python scripts\\run_all_experiments.py" % path,
            )
            return
        rows = read_rows_csv(path)
        if not rows:
            messagebox.showwarning("结果为空", "CSV 存在但没有数据行。")
            return
        self._fill_tree(rows)
        self._draw_summary(rows, "完整实验结果（来自 hash_summary.csv）")
        self.info_var.set(
            "已载入完整实验结果：%d 组（%s）" % (len(rows), path.relative_to(RESULTS_DIR.parent))
        )
        self.app.set_status("已载入 %d 组完整实验结果" % len(rows))

    # ---------- 显示 ----------
    def _fill_tree(self, rows):
        display = []
        for row in rows[:300]:
            display.append(
                (
                    int(float(row["n_logs"])),
                    row["scenario"],
                    KIND_LABELS.get(row["table_kind"], row["table_kind"]),
                    "%.2f" % float(row["target_load"]),
                    "%.4f" % float(row["actual_load"]),
                    "%.2f" % (float(row["build_seconds"]) * 1000.0),
                    "%.3f" % float(row["success_asl"]),
                    "%.3f" % float(row["failed_asl"]),
                    "%.3f" % float(row["success_avg_us"]),
                    int(float(row["collision_inserts"])),
                )
            )
        set_tree_rows(self.tree, display, limit=300)

    def _draw_summary(self, summary, source_label):
        from matplotlib.figure import Figure

        figure = Figure(figsize=(11.0, 2.0), dpi=200)
        figure.clear()
        axis = figure.add_subplot(1, 1, 1)
        if not summary:
            axis.text(0.5, 0.5, "没有可绘制的数据", ha="center", va="center")
            axis.axis("off")
            self.figure_panel.canvas.draw_idle()
            return
        largest = max(float(row["n_logs"]) for row in summary)
        drew = False
        for kind in ("linear", "chained"):
            selected = [
                row
                for row in summary
                if row["table_kind"] == kind
                and row["scenario"] == "uniform"
                and float(row["n_logs"]) == largest
            ]
            if not selected:
                continue
            selected.sort(key=lambda row: float(row["target_load"]))
            axis.plot(
                [float(row["actual_load"]) for row in selected],
                [float(row["success_asl"]) for row in selected],
                marker="o",
                color=COLORS[kind],
                label=KIND_LABELS[kind],
            )
            drew = True
        if drew:
            axis.set_xlabel("实际装填因子")
            axis.set_ylabel("成功查询平均关键字比较次数")
            axis.set_title("%s：N=%d 均匀访问场景" % (source_label, int(largest)), fontsize=10)
            axis.legend()
        else:
            axis.text(0.5, 0.5, "没有完整的结果可绘图", ha="center", va="center")
            axis.axis("off")
        figure.tight_layout()
        tmp_dir = RESULTS_DIR / "tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        path = tmp_dir / ("experiment_chart_%d.png" % time.time_ns())
        figure.savefig(path, dpi=200)
        self.figure_panel.show_image(path)

    def on_data_changed(self):
        pass
