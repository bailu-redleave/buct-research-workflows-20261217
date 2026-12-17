# 按独立观测单位核算效应方向与区间

核对 CSV 与 SQLite 记录，按观测设计执行描述统计、两组与多组比较、配对检验或单一连续预测量的线性分析，同时给出纳入记录、效应、区间与局限。

## 环境

Python 3.9 或更新版本。标准库提供核心计算和 CSV、JSON、SQLite 读取。XLSX 需 openpyxl 3.1 或以上。可用 python3 -m pip install scipy openpyxl 安装可选工具。有 SciPy 时多组模块还尝试提供 Shapiro–Wilk 和中位数中心的 Brown–Forsythe 诊断，未给出的检验不能声称已执行。

## 复现一个小案例

把教学样例保存到 input/meter.csv。

```csv
id,g,x
01,A,2
02,B,7
03,B,6
04,A,1
05,B,NA
06,A,3
07,B,8
```

把下列内容存为 plan.json。

```json
{"source":"meter.csv","id":"id","group":"g","levels":["B","A"],"missing":["","NA"],"comparisons":[{"name":"signal","value":"x","unit":"mV","test":"welch"}]}
```

运行 `python3 -B scripts/run.py build input plan.json practice`。示例的 B 减 A 为 5 mV，各有 3 条有效记录。查看 estimates.json、observations.csv 和 interpretation.md。

## 通用操作

在本项目子目录执行命令。Windows 可将 python3 改为 python。

```bash
python3 -B scripts/run.py --help
python3 -B scripts/run.py init local-plan.json
python3 -B -m unittest discover -s tests -v
```

init 创建的是可改写的接口样例。把文件名、字段名、方向、单位和约束替换为自己的真实任务。用 `python3 -B scripts/run.py build INPUT PLAN.json NEW_DIR` 构建。输入路径相对 INPUT，输出目录必须尚不存在。用 `python3 -B scripts/run.py verify NEW_DIR` 比对产物与清单。构建失败请查看 failure.json 并指定新目录重试。序列化为 UTF-8，保留原始记录和配置。打开外部 CSV 时把单元格按文本导入，避免表格软件自动解释公式、日期或前导零。

scripts/delivery.py 用于有 case.json 的受约束任务。scan 列出实际材料和原始字段约定，check 验证候选结果及指定文件。对一般本地练习不要求另造 case.json。

## 版本与来源

以先前方法复盘中的分母错位、效应方向与异源对账问题为测试依据。计算、校正、台账、报告和测试均在本项目独立编写。

本项目按任务说明独立编写，使用人工确定的边界条件、AI 辅助编程和本地复测。样例为专门构造的公开教学数据，不包含正式测试答案。来源数据、模板、原图及字体权利归各自权利人。请核准材料许可后使用。
