# 给 Codex 的项目交接（2026-12-07）

> 这份文件写给接手本项目的 Codex。作者是 DeepSeek Harness（DSH），它已经完成首版全功能、
> 一轮完整实验、Word 报告与零基础教学文档。下面所有内容都以**仓库里的真实文件**为准，
> 没有“计划中的功能”被写成已完成。用户是零基础学生，需要你继续按课程要求补齐时间维度上的
> 真实开发记录，并复核报告版式。

---

## 0. 一句话现状

项目可运行、测试全绿（2026-12-12 默认编码复测 200 通过 / 1 跳过）、完整实验已跑完（散列表 72 组 =
72 次预热 + 216 次正式 = 288 次构建；最大 10 万条日志 / 1 万个不同 IP）、报告已生成并
完成 Word 导出和逐页检查，当前为 44 页；答辩 PPT 为 16 页。12-10 留有推送记录；12-12 远程连接失败，目前只核实本地历史与缓存远程引用，未宣称在线同步成功。**“至少 4 个不同日期的 Git 提交”要求已满足，目前有 2026-12-07、12-08、12-09、12-10、12-12 五个日期；12-12 实质修改提交为 eb5fbc1、9296c06。**

以下分阶段章节保留各自发生时的状态；最新验证、材料整理和打包结果以 `docs/进度与交接.md` 第 16 节及其后续记录为准。

### 12-10 交付状态（历史记录）

* 测试：**197 passed, 1 skipped**（共 198 项）。
* 报告：24 张图、18 张表；**Word 43 页**，LibreOffice 58 页。
  Word COM 之前报 `0x80080005`，最终用“先启动 `WINWORD.EXE /q /n`、再 `GetActiveObject` 附着”
  的方式完成打开、统计页数、导出 PDF；43 页已逐页检查，无空白页和图片越界。
* 版式：删除截图区两处强制分页、整窗截图宽度调为 12.8 cm；代码表不再计入答辩材料生成脚本。
* Git：2026-12-10 完成第 4 个日期的提交，并打 `v1.0` 标签推送。
* 仍需用户本人：向杨老师口头申请优秀；按 `docs/答辩准备/` 完成模拟答辩与五页演示。

### 阶段 C/D 更新（2026-12-09）

* 测试：**197 passed, 1 skipped**（新增 AC 重复 build 回归）。
* 计时：所有耗时改为“关闭计数”的独立路径；ASL/冲突/字符比较由另一条计数路径得到，
  两条路径在每组实验中核对结果一致；`timing_mode=no_counters` 写入 CSV 与元数据。
* 理论曲线：新增 `hash_asl_theory.png`，线性探测成功 ½(1+1/(1-α))、失败 ½(1+1/(1-α)²)−1，
  链地址 1+α/2 与 α；实测与理论同图。
* 统计页：支持 IP/用户维度切换；新增“导出完整排名”，导出全部名次与各计数。
* 旧基线在 `results/_history/20261209_pre_nocount`；新结果于 2026-12-09 20:37–20:41 实际运行。
  20:51–20:56 的第二次完整复现因并发负载导致计时约为 2 倍，存于
  `results/_history/20261209_second_run`，仅证明链路可跑通，不用于报告。
* 报告：24 张图、18 张表；**Word 43 页**（2026-12-10 复核），LibreOffice 58 页。

### 阶段 B 更新（2026-12-08）

* 测试：**183 passed, 1 skipped**（阶段 B 新增 2 项截图裁剪与 manifest 检查）。
* 截图：新增 `scripts/crop_screenshots.py`，从整窗截图裁剪出 3 张局部图
  （索引状态与查询摘要、三算法对比表格、待核查记录），manifest 记录来源、SHA-256、
  裁剪像素框与用途；整窗原图保留。
* 报告：第五章改为“整窗概览 + 局部细节”共 9 张图、分 4 页，去掉了原先每张截图强制
  分页造成的大面积空白；代码块改为左对齐、等宽 7.5 pt、左缩进 0.5 cm。
* 报告当前 **23 张图、18 张表**，LibreOffice 渲染 **56 页**；自动检查无空白页、无图片越界。
* **Word 复核仍未完成**：本会话 Word COM 返回 `0x80080005 Server execution failed`，
  无法导出 Word 版 PDF；56 页是 LibreOffice 页数，Word 实际页数需 Codex/用户复核。

### 阶段 A 更新（2026-12-07，晚于下面第 1–6 节的初版记录）

Codex 复查后，DSH 已完成阶段 A，旧交接中的部分数字与现状不同，以本段为准：

* 测试：**181 passed, 1 skipped**（原 161 项 + 阶段 A 新增 20 项）。
* 实验计数：散列表 **72 组 = 72 次预热 + 216 次正式 = 288 次构建**；
  BF/KMP **63 个输入条件 × 2 种算法 = 126 个算法条件**（126 行预热 + 378 行正式，共 504 行）；
  AC 对比 3 组（3+9 行）；真实日志端到端 2 组（2+6 行）。
* 规模：最大 **10 万条日志、1 万个不同 IP**（不是 10 万个 IP）。
* 配置：`config/experiments.json` 已纳入版本库，内容与 `DEFAULT_*_CONFIG` 一致。
* 字符串元数据：`string_run_meta.json`、`ac_run_meta.json`、`log_search_run_meta.json`
  三份独立文件 + `string_experiments_manifest.json` 汇总清单，不再互相覆盖。
* 报告：新增 `framework.png`、`dataflow.png` 两张结构图（共 20 张图、18 张表）；
  生成入口先检查全部图片/数据，缺图直接失败，不再写“缺少图片”占位；测试数量由
  构建脚本现场运行 pytest 得到，不硬编码。
* 首轮数据备份在 `results/_history/20261207_first_round/`；现行字符串结果于
  2026-12-07 11:50 重新运行，三个子实验各有真实时间戳。
* 报告页数：Codex 用 Word 复核旧版为 43 个物理页；新增结构图后尚未用 Word 复核，
  不能再引用“55 页”。

---

## 1. 项目位置、提交与远程

| 项 | 值 |
|---|---|
| 项目根目录 | `C:\Users\xuhaoxiang\Desktop\大三上\算法与数据结构\安全日志分析系统` |
| 课程目录（原件所在） | `C:\Users\xuhaoxiang\Desktop\大三上\算法与数据结构` |
| 远程仓库（私有） | https://github.com/haoxiang06/security-log-analysis-system |
| 分支 | `master`，跟踪 `origin/master` |
| 当前 HEAD | 以 `git log --oneline` 为准（阶段 A 提交后为 2026-12-07 的新提交） |
| 工作区 | 阶段 A 完成后应干净 |
| Git 身份（仅本仓库） | `许浩翔 <187759246+haoxiang06@users.noreply.github.com>` |
| 代理（仅本仓库） | `http.proxy/https.proxy = http://127.0.0.1:7897`，代理关闭时 push 会失败 |


提交历史（全部在 2026-12-07 这一天）：

```
9aa6527 新增给 Codex 的完整交接文档：文件地图、实现契约、验证清单与后续任务
fb37bac 按真实提交记录重新生成报告 Git 表
45a11d3 更新进度与交接：记录推送成功与当前提交
6672bb6 生成 55 页 Word 设计报告、Windows 入口脚本与零基础教学文档
26db881 完成五个界面页面、完整实验矩阵、真实图表与界面截图
7a4501c 实现核心数据结构与算法：FNV-1a、双散列表、双索引、BF/KMP/AC、归并排序、统计筛查
```

> 注意：`docs/进度与交接.md` 里的提交号是它更新时的状态，不一定等于当前 HEAD。

---

## 2. 环境、依赖与命令

### 2.1 解释器

- 本机已验证：`D:\anaconda\python.exe`（Python 3.12.4；Tkinter 8.6、Matplotlib 3.10.8、
  python-docx 1.2.0、Pillow 12.3.0、pytest 7.4.4、pywin32）。
- `PATH` 上的 `python` 是 `D:\Python\python.exe`（3.13.0），**缺少 python-docx**。
- 所有 `.bat` 会调用 `scripts/_find_python.bat` 自动挑选满足依赖的解释器：
  依次尝试 `%PYTHON%` → `%CONDA_PREFIX%\python.exe` → `python` → `py -3` →
  `D:\anaconda\python.exe` → `%USERPROFILE%\anaconda3\python.exe`。
- 手动指定：`set PYTHON=D:\anaconda\python.exe` 后再运行 `.bat`。

### 2.2 依赖

`requirements.txt`：`matplotlib>=3.5`、`python-docx>=1.0`、`Pillow>=9.0`、`pytest>=7.0`。
NumPy 只是 Matplotlib 依赖，没有参与核心算法。

### 2.3 入口与预期

| 命令 | 作用 | 预期 |
|---|---|---|
| `启动程序.bat` | 打开 Tkinter 界面 | 最大化窗口，顶部显示“尚未载入日志” |
| `运行测试.bat` | `python -m pytest tests -v` | **200 passed, 1 skipped**，约 13 秒（2026-12-12） |
| `复现实验.bat` | 环境检查→生成数据→pytest→散列表实验→字符串实验→扩容→绘图 | 约 3 分钟，`results/runs/reproduce_full_*.log` 末尾出现“复现成功” |
| `生成报告.bat` | `python scripts/build_report.py` | 生成 `docs/基于散列表与字符串匹配的安全日志分析系统-设计报告.docx` |

等价的纯命令行：

```bat
python app.py
python -m pytest tests -v
python scripts\run_all_experiments.py
python scripts\generate_data.py --demo
python scripts\make_charts.py
python scripts\build_report.py
python scripts\capture_screenshots.py
```

单项实验：

```bat
python scripts\run_hash_experiments.py            :: 完整散列表矩阵，约 166 秒
python scripts\run_hash_experiments.py --quick    :: 冒烟，结果写 results\quick\
python scripts\run_string_experiments.py          :: BF/KMP 矩阵 + AC + 端到端
python scripts\run_resize_demo.py                 :: 动态扩容演示
```

---

## 3. 文件地图

### 3.1 核心（`core/`，全部手写，禁止换成 dict/set/内置排序）

| 文件 | 职责 | 你要注意的点 |
|---|---|---|
| `config.py` | 路径、事件类型、种子、默认装填因子 | 路径都相对项目根，不写死本机路径 |
| `hashfn.py` | 64 位 FNV-1a + splitmix 收尾混淆 + 弱散列模式 | 弱散列只用于碰撞实验 |
| `hashtable.py` | 线性探测、链地址、指标 `HashMetrics` | `_locate` 是核心；墓碑、回绕、容量耗尽都在这里 |
| `logmodel.py` | `LogRecord`、CSV 校验读写 | 错误行号用 `reader.line_num` |
| `logindex.py` | IP/用户双索引 | `enable_user_index` 实验时关掉用户表 |
| `logstore.py` | 日志列表 + 编号索引 + 双索引同步 | `remove_record` 三处同步 |
| `stringmatch.py` | BF、KMP 前缀表、`KMPMatcher` | 比较次数口径在文件头注释 |
| `charmap.py` | 链地址字符映射（AC 用） | 单字符键、开销小 |
| `ac.py` | AC 自动机 | 构建后物化转移表；表过大退回 fail 链 |
| `sorting.py` | 自底向上归并排序 + 比较器 | 排名并列规则在 `rank_compare` |
| `stats.py` | 统计、阈值筛查、导出 | 五条规则，原因合并 |
| `dataset.py` | 模拟日志与查询集合 | 热点占 80%、受控碰撞只改散列模式 |
| `experiments.py` | 实验矩阵、计时、内存、CSV 读写 | 41 KB，最核心也最容易改坏 |

### 3.2 界面（`ui/` + `app.py`）

| 文件 | 职责 |
|---|---|
| `app.py` | 主窗口、五个 Tab、`TaskRunner`（队列 + `after` 轮询） |
| `ui/common.py` | `scaled_px`（DPI 换算）、`make_treeview`、`ImagePanel`、`show_text_dialog`、`show_table_dialog` |
| `ui/page_logs.py` | 日志管理（演示、生成、导入、导出、分页、删除、详情） |
| `ui/page_index.py` | 索引重建、状态、按 IP/用户查询、按编号删除 |
| `ui/page_search.py` | BF/KMP/AC 检索、三算法对比对话框 |
| `ui/page_stats.py` | 阈值、排名、待核查、导出、柱状图 + 饼图 |
| `ui/page_experiment.py` | 界面内跑实验、载入完整 CSV、看已有图表 |

### 3.3 脚本（`scripts/`）

| 文件 | 用途 |
|---|---|
| `generate_data.py` | `--demo`（纳入版本库）/ `--matrix`（不纳入）/ `--count ...` |
| `run_hash_experiments.py` / `run_string_experiments.py` | 单项实验入口 |
| `run_resize_demo.py` | 扩容演示 + 校验 JSON |
| `run_all_experiments.py` | 总控，非 0 退出表示未完成 |
| `make_charts.py` | 12 张报告图（**故意不带“图 5-x”总标题**，图号由报告统一编排） |
| `make_diagrams.py` | 框架图、数据流图 |
| `capture_screenshots.py` | 真实整窗截图（需要 pywin32 + 真实显示器） |
| `crop_screenshots.py` | 从整窗截图裁剪 3 张局部图，写回 manifest（可 `--check`） |
| `build_report.py` | Word 报告生成（约 2800 行，含结构图/局部图生成、缺图检查、现场测量测试数） |
| `report_lib.py` | docx 排版工具（在锚点前插入段落/图/表/代码块） |
| `exp_common.py` | 日志、环境检查、结果保存 |
| `_find_python.bat` | 解释器探测（**纯 ASCII**，原因见第 6 节） |

### 3.4 测试（当前 18 个测试模块，201 项）

`test_hashfn / test_hashtable / test_logmodel / test_logindex / test_stringmatch /
test_ac / test_sorting / test_stats / test_dataset / test_gui`。
以上是初版核心模块；后续另有编码、实验数据与截图等回归测试。当前结果为 200 通过、1 跳过。
`test_gui.py` 会真实创建窗口并跑后台任务，没有显示器时自动 skip。

### 3.5 数据与结果

- `data/demo/`：`demo_logs.csv`（1500 条、60 IP）、`demo_logs_with_errors.csv`（3 行错误）、
  `keywords.txt`。**纳入版本库。**
- `data/generated/`：实验矩阵大样本，**不纳入版本库**，用 `generate_data.py --matrix` 重建。
- `results/hash/`：`hash_raw.csv`（288 行）、`hash_summary.csv`（72 行）、`resize_demo.csv`、
  `resize_verification.json`、`run_meta.json`。
- `results/string/`：`string_raw.csv`（504 行）、`string_summary.csv`（126 行）、
  `ac_*.csv`、`log_search_*.csv`、`run_meta.json`。
- `results/figures/`：12 张 PNG + `figure_index.json`（图名、标题、来源 CSV）。
- `results/screenshots/`：6 张整窗 PNG + 3 张 `detail_*.png` 局部图 + `manifest.json`
  （局部图条目含来源、SHA-256、裁剪像素框、用途）。
- `results/runs/`：`reproduce_full_20261207_084735.log` + `reproduce_full_summary.json`。
- `results/quick/`、`results/gui_runs/`、`results/tmp/`、`docs/_render_tmp/`：临时产物，已忽略。

### 3.6 文档

- `docs/基于散列表与字符串匹配的安全日志分析系统-设计报告.docx`：24 张图（2 张结构图 + 6 张整窗截图 + 3 张局部截图 + 13 张实验图）、18 张表；当前 Word 44 页。
- `docs/零基础学习与操作说明.md`：约 34 KB，含 6 张界面截图、名词速查表、四个函数逐行讲解、
  手算练习与答辩自测。
- `docs/进度与交接.md`：DSH 的过程记录。
- `docs/templates/报告模板.docx`：老师模板副本，报告生成依赖它。
- 课程目录下的 `_read_tmp/`：DSH 读取旧版 `.doc` 任务书的临时脚本与文本，**不属于交付物，可删**。

---

## 4. 实现上的“隐形契约”（改代码前必读）

1. **禁止用内置高级结构**：`core/` 里不能用 `dict`、`set`、`collections.Counter/defaultdict`、
   内置 `hash()`；匹配不能用 `str.find`、`in`、正则；排名不能用 `sorted`/`list.sort`。
   `tests/` 里允许用它们做参照。
2. **FNV-1a 是 64 位、对 UTF-8 字节**；桶下标还要过一次 `avalanche_64` 再取模。
   改散列函数会让所有实验 CSV 失效，必须重跑。
3. **弱散列模式**：`(low8 * capacity) // 256`，把 256 个值均匀铺到容量区间。
   不要改成 `low8 % capacity`——那样 10 万键会挤在表头，线性探测构建会慢到不可用。
4. **ASL 口径**：一次查询里“关键字相等比较”的平均次数，成功/失败分开；
   空槽不算比较。CSV 里另有 `success_probe_avg` / `failed_probe_avg`（探查次数口径）。
5. **冲突统计**：只有“新键插入”且比较过不等键才计入 `collision_*`；重复键更新不计。
6. **扩容与清理分开**：`metrics.resizes` 是扩容，`metrics.cleanup_rebuilds` 是同容量清理重建。
7. **线性探测插入**：先定位判断重复键，再决定扩容/清理，重建后重新定位并重新统计；
   整圈无空位且关闭自动扩容时抛 `CapacityExhausted`。
8. **AC 转移表**：`build()` 末尾 `_materialize_table()`；超过 400 万单元格退回
   `_goto_cached`。不要在 `match()` 里用 dict。
9. **日志编号 `log_id`** 贯穿索引、匹配、筛查；导出 CSV 不包含它（导入时重新编号）。
10. **实验基准只建 IP 索引**（`enable_user_index=False`），内存测量只包住建索引，
    日志已提前加载。
11. **计时**：`perf_counter_ns`，预热 1 次 + 正式 3 次取中位数；查询集合固定种子；
    失败查询确认不在数据集中。
12. **GUI 线程**：worker 线程只发队列消息，主线程 `after` 轮询；不要在 worker 里碰 Tk。
13. **DPI**：`ui/common.scaled_px` 把 96 DPI 设计值换算成当前缩放；`ImagePanel` 是
    “Matplotlib 渲染 PNG → Tk 显示”，**不要换回 `FigureCanvasTkAgg`**（之前被网格拉伸导致裁剪）。
14. **`.bat` 必须是纯 ASCII**：中文批处理在 cmd 下会因 GBK/UTF-8 编码和 `|`/`^` 字节撞车而解析失败。
15. **报告图不能带“图 5-x”总标题**：`make_charts.py` 已去掉，图号由 `build_report.py` 统一编排；
    如果加回去会出现双图号。
16. **报告章节七**：老师模板里“请不要删除”的说明块必须保留，我们的内容追加在它后面。

---

## 5. 真实测试与实验结果（可用于复核）

### 5.1 测试

```text
D:\anaconda\python.exe -m pytest tests -q
200 passed, 1 skipped（2026-12-12；首轮为 161 通过）
```

跳过项：`test_capacity_exhausted_linear_message` 只对线性探测有意义（`test_hashtable.py`）。

### 5.2 完整实验

```text
python scripts\run_all_experiments.py
用时 187.7 秒，状态 ok
日志：results\runs\reproduce_full_20261207_084735.log
summary：results\runs\reproduce_full_summary.json
```

矩阵：3 规模 × 3 场景 × 2 实现 × 4 装填因子 = 72 组；每组预热 1 + 正式 3，
每次 2000 成功 + 2000 失败查询，共 115.2 万次查询。**无缺失组合。**

### 5.3 关键数值（重跑后应在同一量级，允许机器差异）

散列表（N=10 万、均匀、中位数）：

| 实现 | α=0.25 成功/失败 ASL | α=0.50 | α=0.75 | α=0.90 |
|---|---|---|---|---|
| 线性探测 | 1.147 / 0.360 | 1.425 / 1.389 | 2.366 / 6.457 | 4.452 / 45.438 |
| 链地址 | 1.141 / 0.229 | 1.265 / 0.513 | 1.403 / 0.727 | 1.472 / 0.947 |

受控碰撞（α=0.5，10 万键压到 256 入口）：线性 19.282 / 38.816，链地址 21.598 / 38.816。

构建耗时：10 万条约 0.25～0.71 秒；索引峰值内存约 1.9～2.6 MiB。

字符串（8192 字符、关键词长 8）：

| 文本 | BF 比较 | KMP 比较 | BF 耗时 | KMP 耗时 |
|---|---|---|---|---|
| 低重复 | 8491 | 8485 | 865 µs | 714 µs |
| 高重复 | 16060 | 11087 | 1488 µs | 1021 µs |
| 重复前缀压力 | 65480 | 16377 | 5326 µs | 1408 µs |

多关键词（8192 字符）：AC 匹配 5/20/50 模式 ≈ 2.04/2.17/2.12 ms；
逐关键词 KMP 3.85/15.39/37.18 ms；50 模式时 AC 快约 17 倍。
端到端（1 万日志、20 关键词）：AC 检索 119.2 ms，KMP 618.1 ms，命中 4019 条日志 / 6461 处匹配，
两者逐项一致。

扩容演示：容量 8 起插入 300 键，6 次扩容（17/37/79/163/331/673）+ 1 次清理重建，
`resize_verification.json` 全部校验为 true。

### 5.4 报告

- DOCX：`docs/基于散列表与字符串匹配的安全日志分析系统-设计报告.docx`
- 已转 PDF：LibreOffice 渲染页数会随结构图/版式变化；Word 实际页数需重新复核，不能沿用旧的 55/43。
- 已抽查页面：封面、第 1～2 章、表 3-1/3-2、代码块、图 5-1～5-6、表 5-4/5-5、
  问题章节、AI 协作章节、Git 表、总结。
- 修过的问题：封面标题换行、代码块换行丢失、截图跨页拆分、图表内重复图号、
  表格跨页无表头。
- 尚未在**微软 Word** 中逐页打开查看（只用 LibreOffice 渲染核对），需要你补这一步。

---

## 6. 已知问题、坑与限制

1. **GitHub 推送依赖代理**：仓库级 `http.proxy=127.0.0.1:7897`、`http.sslBackend=openssl`。
   代理关闭时 `git push` 会 `schannel failed to receive handshake`；先确认 `127.0.0.1:7897`
   在监听，再执行 `git push origin master`。schannel 握手失败时改用
   `git -c http.sslBackend=openssl push origin master`。
2. **报告里的 Git 表会滞后一个提交**：它是构建时用 `git log` 生成的；最后那个
   “重新生成报告”的提交本身不会出现在表里。这是正常现象，报告已注明“截至报告生成时”。
3. **截图文字偏小**：界面截图 2880×1659，插入报告 15.5 cm，打印后正文约 4 pt。
   PDF 可放大看清，但纸面偏小。若要改，见第 8 节 P1。
4. **LibreOffice 与 Word 分页可能不同**：报告用 `keep_together` + 截图前分页避免拆分，
   但 Word 的行高/字体度量略有差异，需用 Word 复核。
5. **截图脚本依赖 Windows**：`win32gui/win32ui` + `PrintWindow`；Linux/macOS 需改回
   `ImageGrab` 或 `import` 方式（会受遮挡影响）。
6. **`test_gui.py` 需要真实显示器**：无显示环境自动 skip；CI 上不要期待它运行。
7. **完整实验约 3 分钟**，主要耗在 `tracemalloc`；`--quick` 只写 `results/quick/`，不要拿它做报告。
8. **报告生成依赖模板副本** `docs/templates/报告模板.docx`；若丢失会回退到课程目录原件并复制，
   但不要修改原件。
9. **`_read_tmp/`** 在课程目录（项目外），是读旧版 `.doc` 的临时产物，可删。
10. **`results/tmp/`** 是界面渲染的临时 PNG（`stats_chart.png`、`experiment_chart_*.png`），已忽略。
11. **数据真实性**：`hash_raw.csv` 的 `repeat` 为 0（预热）和 1～3（正式），`run_meta.json`
    记录 completed/missing/config，控制台日志在 `results/runs/`；截图 manifest 记录尺寸与说明。
    没有手改 CSV。

---

## 7. 建议你先做的验证（按顺序，约 5 分钟）

```bat
cd /d "C:\Users\xuhaoxiang\Desktop\大三上\算法与数据结构\安全日志分析系统"
git log --oneline                      :: 至少 7 个提交，HEAD 以实际输出为准
git status                             :: 应为空
python -m pytest tests -q              :: 200 passed, 1 skipped（2026-12-12）
python scripts\make_charts.py          :: 重新生成 12 张图
python scripts\build_report.py         :: 重新生成报告
```

然后：

1. 用 Word 打开报告，逐页检查：封面、评分表、目录结构、图表编号、表格跨页、
   代码块缩进、截图清晰度、页脚页码。
2. 打开 `results/hash/hash_summary.csv`，用表 5-4 的数值抽查两行。
3. 打开 `results/runs/reproduce_full_summary.json`，确认 `"status": "ok"`、`"missing": []`。
4. （可选）跑一次 `python scripts\run_all_experiments.py --quick` 验证流程，不动全量结果。
5. 若要完整复跑，先备份 `results/`，再跑全量，最后重新生成图表与报告。

---

## 8. 后续任务与优先级

### P0：补足“4 个不同日期”的 Git 记录（课程硬性要求）

阶段 A 已于 2026-12-07 完成并提交（`cf34300`）。目前仍只有 **1 天**（2026-12-07），
不能回填日期、不能空提交。剩余阶段严格按 `docs/DSH下一阶段优化指令.md` 执行：

- **12-08（阶段 B，已完成）**：已从真实截图裁剪 3 张关键局部图（索引状态与查询摘要、
  三算法对比表格、待核查记录），manifest 记录来源/哈希/裁剪框；报告改为 9 张截图、4 页；
  代码块左对齐、等宽 7.5 pt；减少了强制分页。**唯一遗留**：本会话 Word COM 不可用
  （`0x80080005`），需在 Word 中重新导出 PDF、记录实际页数并放大检查截图。
  更新学习说明中的截图与步骤。
- **12-09（阶段 C，已完成）**：计时路径已与计数路径分离，两组结果逐组核对；旧基线在
  `results/_history/20261209_pre_nocount`；已新增“实测 vs 理论”图（图5-13）。
- **12-10（阶段 D，已完成）**：统计页已支持 IP/用户维度切换与“导出完整排名”；
  已补空数据、并列、维度切换、CSV 内容等用例；完整 pytest 通过。
- **12-11（最后一天）**：用 Word 重新导出 PDF、记录真实页数并逐页检查截图与表格；
  刷新报告 Git 表、最终提交与推送。这是第 4 个 Git 日期。

每次提交前跑测试，提交信息写清实际变更；同一天多个提交只算一天。

### P1：报告版式复核（Word）

- 用 Word 打开最终 DOCX，导出 PDF 逐页检查：封面、评分表、结构图、界面截图、
  跨页表格（表 5-2）、长代码折行、末页是否只剩几行。
- 如果截图文字太小，用阶段 B 的局部裁剪图替换；保持图号连续。

### P2：可选改进（不加分也不扣分，量力而行）

- 增加“探查次数口径”的 ASL 图（CSV 已有 `*_probe_avg`）。
- AC 的 `fail_walks` / `cache_hits` 目前只在非物化模式下统计，可补一组对比。
- 弱散列位数（8/10/12 bit）敏感性实验，说明“散列函数区分度”与 ASL 的关系。
- 给 `test_gui.py` 增加“导入错误 CSV 后选择性导入”的用例。

---

## 9. 不要做的事

- 不要修改或改名课程目录下的两份老师原件；不要结束用户正在使用的 WPS/Word。
- 不要用 dict/set/内置 hash/内置排序/`str.find` 替换 `core/` 里的手写实现。
- 不要手改 `results/*.csv` 或图表 PNG；要改就重跑脚本。
- 不要空提交、不要改系统时间、不要回填日期凑四天。
- 不要把仓库改成公开：用户明确选择**私有**。
- 不要在 `.bat` 里写中文（会解析失败）。
- 不要把 `results/quick/` 的数据写进报告。
- 不要在报告里把 AI 生成写成学生独立完成；第七章已如实说明。

---

## 10. 用户情况与沟通建议

- 用户是**零基础**，没学过 Java，理解偏慢；需要中文、分步骤、少术语。
- 用户明确要求：不确定的地方**多问**；要有一份小白教学文档（已提供，可继续补充）。
- 答辩前用户需要：口头申请优秀、亲手操作五页界面、能讲清 `_locate` / KMP 前缀表 / AC fail。
- 给用户的结论要区分“已完成 / 待完成 / 需要用户本人做”，不要把“生成了文件”说成“全部完成”。

---

## 11. 复制给 Codex 的启动提示词（可直接粘贴）

```text
你在 Windows 上接手一个已完成的课程设计项目，目录：
C:\Users\xuhaoxiang\Desktop\大三上\算法与数据结构\安全日志分析系统

请先完整阅读 docs\交接给Codex.md，再按第 7 节的验证清单逐条执行：
git log / git status / pytest / make_charts / build_report。

要求：
1. 不要修改课程目录下的两份老师原件；
2. 不要用 dict/set/内置 hash/内置排序/str.find 替换 core 里的手写实现；
3. 不要手改 results 下的 CSV/PNG，要改就重跑脚本；
4. 当前最紧要的是补足“至少 4 个不同日期”的真实 Git 提交（目前只有 2026-12-07），
   请按交接文档第 8 节 P0 的建议，在不同日期做真实改进后再提交，禁止空提交和回填日期；
5. 用微软 Word 逐页复核 docs 下的报告，重点看截图清晰度、表格跨页、代码块折行；
6. 每次改动后运行 pytest，并在 docs\进度与交接.md 记录真实结果。
用户是零基础学生，遇到必须由用户决定的事（例如是否公开仓库）先集中询问，不要擅自决定。
```
