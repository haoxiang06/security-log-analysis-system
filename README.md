# 基于散列表与字符串匹配的安全日志分析系统

算法与数据结构设计（第 5 题）课程项目。南京邮电大学 2026—2027 学年第一学期。

* 学生：许浩翔　学号：B24041215　班级：B240412　专业：信息安全
* 指导教师：杨尚东
* 技术栈：Python 3 + Tkinter/ttk + Matplotlib

系统的核心数据结构与算法全部手写实现，不使用 `dict` / `set` / 内置 `hash()`
充当散列索引，不使用 `str.find` / `in` / 正则 / 第三方匹配库代替字符串匹配，
排名使用自写的归并排序而不是 `sorted`。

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
* 运行记录：`results/runs/reproduce_full_*.log`

## 6. 说明

* 本项目中的日志是**模拟数据**，阈值筛查结果只表示规则命中，不代表真实攻击判定。
* 弱散列模式仅用于实验对照（构造大量不同键冲突），正常功能始终使用完整 64 位
  FNV-1a。
* Git 仓库保留完整提交历史，用于课程的过程性检查。
