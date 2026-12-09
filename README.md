# 基于散列表与字符串匹配的安全日志分析系统

算法与数据结构设计（第 5 题）课程项目。南京邮电大学 2026—2027 学年第一学期。

* 学生：许浩翔　学号：B24041215　班级：B240412　专业：信息安全
* 指导教师：杨尚东
* 技术栈：Python 3 + Tkinter/ttk + Matplotlib

系统的核心数据结构与算法全部手写实现，不使用 `dict` / `set` / 内置 `hash()`
充当散列索引，不使用 `str.find` / `in` / 正则 / 第三方匹配库代替字符串匹配，
排名使用自写的归并排序而不是 `sorted`。

* 远程仓库（私有）：https://github.com/haoxiang06/security-log-analysis-system
* 设计报告：`docs/基于散列表与字符串匹配的安全日志分析系统-设计报告.docx`
* 零基础学习与操作说明：`docs/零基础学习与操作说明.md`
* 答辩准备（冲刺手册、PPT、130 题库、全真模拟）：`docs/答辩准备/README.md`
* 进度与给 Codex 的交接：`docs/进度与交接.md`

## 1. 快速开始

```bat
启动程序.bat          :: 打开图形界面
运行测试.bat          :: 运行全部独立测试
复现实验.bat          :: 一键完成数据生成、测试、完整实验与绘图
生成报告.bat          :: 根据真实实验结果重新生成 Word 报告
```

命令行等价写法（在项目根目录执行）：

```bat
python app.py
python -m pytest tests -v
python scripts\run_all_experiments.py
python scripts\build_report.py
```

如果系统默认的 `python` 缺少依赖，可以显式指定解释器：

```bat
set PYTHON=D:\anaconda\python.exe
启动程序.bat
```

本机开发与实验使用的解释器是 `D:\anaconda\python.exe`（Python 3.12.4，
已安装 Tkinter、Matplotlib、python-docx、Pillow、pytest）。

## 2. 依赖

见 `requirements.txt`：

```
matplotlib>=3.5
python-docx>=1.0
Pillow>=9.0
pytest>=7.0
```

`requirements.txt` 之外不需要任何第三方库；NumPy 只是 Matplotlib 的依赖，
没有参与本题的数据结构与算法实现。

## 3. 目录结构

```
安全日志分析系统/
├─ app.py                 图形界面入口（五个页面）
├─ ui/                    界面辅助代码
├─ core/                  核心实现（日志模型、两类散列表、BF/KMP/AC、归并排序、统计、实验）
├─ tests/                 独立正确性测试
├─ scripts/               数据生成、实验、绘图、报告生成、截图
├─ data/demo/             演示用小数据集（纳入版本库）
├─ data/generated/        大样本数据（由脚本生成，不纳入版本库）
├─ results/
│  ├─ hash/               散列表实验原始 CSV、汇总 CSV、扩容演示
│  ├─ string/             字符串匹配实验原始 CSV、汇总 CSV
│  ├─ figures/            报告用图表
│  ├─ screenshots/        真实运行界面截图
│  └─ runs/               每次运行的控制台记录
├─ docs/                  Word 报告、零基础学习说明、进度与交接
└─ config/experiments.json 实验参数（与 CSV、图表同源）
```

## 4. 功能

* 日志生成与管理：统一 CSV 格式，导入时逐行校验并报告错误行，分页浏览。
* 双散列索引：线性探测（墓碑删除、清理重建）与链地址，可切换、可自动扩容。
* 字符串匹配：手写 BF、KMP，手写 AC 自动机（一次扫描多关键词）。
* 统计与筛查：访问频次、登录失败、异常事件排名（自写归并排序），阈值筛查并导出。
* 五个界面页面：日志管理、索引查询、关键词检索、统计分析、实验对比。

## 5. 实验与结果

完整实验的参数固定在 `config/experiments.json`，默认种子 `20261207`：

* 规模：1 万、5 万、10 万条日志；不同 IP 数 = N/10；
* 场景：均匀访问、热点访问（约 80% 记录来自 20 个 IP）、受控碰撞（弱散列）；
* 装填因子：0.25 / 0.50 / 0.75 / 0.90；
* 查询：每种组合 2000 次成功 + 2000 次失败；预热 1 次，正式运行 3 次取中位数。

运行后：

* 原始数据：`results/hash/*.csv`、`results/string/*.csv`
* 图表：`results/figures/*.png`
* 界面截图：`results/screenshots/*.png`（6 张整窗 + 3 张由 `crop_screenshots.py` 裁剪的局部图）
* 运行记录：`results/runs/reproduce_full_*.log`
已完成两轮真实实验：2026-12-07 为计数口径基线，2026-12-09 改为“关闭计数”的计时路径后重跑。

* 散列表 72 组：每组 1 次预热 + 3 次正式运行，合计 **72 次预热、216 次正式运行、
  288 次构建**。最大规模为 **10 万条日志、1 万个不同 IP**。均匀访问时，线性探测成功
  ASL 从 1.147（α=0.25）升到 4.452（α=0.90），失败 ASL 从 0.36 升到 45.44；链地址
  对应为 1.141→1.472 与 0.229→0.947。ASL 由独立计数路径得到，不受计时开关影响。
* 字符串实验：**63 个输入条件 × 2 种算法 = 126 个算法条件**（126 行预热 + 378 行正式，
  原始 CSV 共 504 行）。重复前缀压力文本（8192 字符、关键词长 8）BF 65480 次比较，
  KMP 16377 次。
* 2026-12-09 无计数计时：50 个关键词时 AC 匹配 2.03 ms，逐关键词 KMP 31.08 ms（约 15 倍）；
  1 万条真实日志端到端检索 AC 103.4 ms、KMP 672.0 ms（匹配阶段约 6.5 倍；含预处理总耗时约 6.3 倍），
  结果逐项一致。
* 图 5-13 把实测 ASL 与理论曲线（线性探测 ½(1+1/(1-α)) 与 ½(1+1/(1-α)²)−1，链地址
  1+α/2 与 α）画在一起，用于验证实现和解释偏差。
* 实验参数来自 `config/experiments.json`；字符串三个子实验各有独立元数据
  （`string_run_meta.json`、`ac_run_meta.json`、`log_search_run_meta.json`），
  由 `string_experiments_manifest.json` 汇总，不再互相覆盖。
* 两轮产物分别备份在 `results/_history/20261207_first_round/` 与
  `results/_history/20261209_pre_nocount/`，当前报告使用 `results/` 下的现行数据；
  两轮计时口径不同，不能混画。

## 6. 报告与文档

```bat
生成报告.bat
```

报告沿用老师模板，读取真实 CSV、结构图与截图，输出到 `docs/`。
生成前会检查全部必需图片和数据；缺图或缺数据时**直接失败**，不会写出带
“缺少图片”占位的文档。截图部分采用“整窗概览 + 局部细节”：6 张整窗图加 3 张
由 `python scripts/crop_screenshots.py` 从原图裁剪的局部图（来源、哈希与裁剪框记录在
`results/screenshots/manifest.json`）。当前报告含 2 张结构图、9 张界面截图、12 张实验图、1 张扩容示意图，共 24 张图、18 张表。
LibreOffice 渲染为 59 页；Word 实际页数需在 Word 中重新导出确认
（Codex 2026-12-07 复核旧版为 43 个物理页，之后版式已变化，不能沿用旧数字）。

零基础学习说明见 `docs/零基础学习与操作说明.md`：先跑通五页界面，再看散列表、
BF/KMP/AC 的通俗解释、四个关键函数的逐行讲解、手算练习（带答案）和答辩自测题。

## 7. 说明

* 本项目中的日志是**模拟数据**，阈值筛查结果只表示规则命中，不代表真实攻击判定。
* 弱散列模式仅用于实验对照（构造大量不同键冲突），正常功能始终使用完整 64 位
  FNV-1a。
* Git 仓库保留完整提交历史，用于课程的过程性检查。
