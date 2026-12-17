# 多表分析中的联接校验、指标复算与报告生成

把观测表与字典、数据库逐键核对，记录联表去向与筛选分母，按名称计算指标并生成可追溯图表和报告，支持局部缺列时保留其余分析。

## 环境

Python 3.9 或更新版本。CSV、TSV、简单 JSON、SQLite 和 SVG 仅用标准库。可选 XLSX 读取需 openpyxl 3.1 或以上，可运行 python3 -m pip install openpyxl。浏览器可打开 SVG，静态导出可用 Inkscape。

## 复现一个小案例

在 input 目录保存 obs.csv 和 site.csv。第一个文件为教学用观测表。

```csv
row,meter,signal
s1,T1,4
s2,T1,6
s3,T2,9
```

第二个文件给出区域。

```csv
code,area
T1,east
T2,west
```

另存 plan.json。

```json
{"facts":"obs.csv","row_key":["row"],"lookups":[{"name":"site","source":"site.csv","left":["meter"],"right":["code"],"fields":["area"]}],"group_by":["site.area"],"metrics":[{"name":"voltage","field":"signal","op":"mean","unit":"mV"}],"plot":{"metric":"voltage","title":"Mean voltage"}}
```

运行 `python3 -B scripts/run.py build input plan.json practice`。示例东区均值 5 mV，西区均值 9 mV。可在 metrics.csv、report.md 与 metric.svg 三处逐一复核。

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

借鉴历史案例中错联表、缺列降级和模板回填错位的经验。键对账、联接账本、指标与图表构建均为独立实现。

本项目按任务说明独立编写，使用人工确定的边界条件、AI 辅助编程和本地复测。样例为专门构造的公开教学数据，不包含正式测试答案。来源数据、模板、原图及字体权利归各自权利人。请核准材料许可后使用。
