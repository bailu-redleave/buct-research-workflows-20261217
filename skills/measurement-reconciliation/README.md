# 按数据字典核对测量值与已发表汇总表

清理转录表中的单位混写、重复键、限值和错误编码，按指标分别核算质量报告，并保留逐行变更依据。

## 环境

Python 3.9 或更新版本。CSV、TSV、文本、简单 JSON 和 SQLite 只需标准库。读取 XLSX 需 openpyxl 3.1 或以上，可用 python3 -m pip install openpyxl 安装。含公式的表格先核对并导出审定值。

## 复现一个小案例

在空目录中准备 input/readings.csv 和 plan.json。以下为教学输入。

```csv
code,power,u
007,750,µW
008,0,mW
009,ND,mW
```

```json
{"source":"readings.csv","key":["code"],"fields":{"power":{"unit":"mW","unit_column":"u","nondetect":["ND"]}}}
```

执行 `python3 -B scripts/run.py build input plan.json practice`。示例中 007 的标准值为 0.75 mW，008 为有效零，009 的状态为 nondetect。查看 clean.csv 的标准值列、row_ledger.csv 的行去向和 quality.md 的字段小计。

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

设计参考了测量单位分列和原始行定位的公开任务要求，以及既有方法评审中记录的单位冲突案例。换算、分组、长表分发、输出核对与测试均为独立实现。

本项目按任务说明独立编写，使用人工确定的边界条件、AI 辅助编程和本地复测。样例为专门构造的公开教学数据，不包含正式测试答案。来源数据、模板、原图及字体权利归各自权利人。请核准材料许可后使用。
