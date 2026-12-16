---
name: measurement-reconciliation
description: >-
  清理转录表中的单位混写、重复键、限值和错误编码，按指标分别核算质量报告，并保留逐行变更依据。
metadata:
  version: "1.0.0"
---

# 按数据字典核对测量值与已发表汇总表

## 从工单确定交付

先打开 /input/case.json、task.md 和所指材料。字段名、输入角色、输出语言、路径、文件数量、状态枚举与单位以本例为准。脚本示例只说明接口，不能作为案例事实。先在 /app/work 形成清单。以下命令假设从同一终端运行。

```bash
S=/skills/weekly-skill/scripts
mkdir -p /app/work /app/output
python3 -B "$S/delivery.py" scan /input /app/work/inventory.json
python3 -B "$S/run.py" init /app/work/plan.json
```

1. 逐项阅读 inventory.json 中的 output_contract，再看原文件。文件摘要只供定位，截取的开头不代表全部内容。材料不足时明确缺口和仍能做的工作。
2. 先把已经核实的发现、来源与限制写入工作区。按案例允许的状态在输出区留一份有实质内容的阶段结果，保留上一稿。不要把空结构标为完成。
3. 用实际文件和字段重写 plan.json。命令中的输入根目录下只放核准材料。相对路径不能越出根目录。需要派生数据时，在工作区另建输入目录并记录原文件、转换脚本与行号。

## 先判定一行代表什么

读原始工单、数据字典、字段注释、单位表、质控规则和参考来源。已发表汇总表的均值、误差、上下界、样本量各自保留。不要合成个体、估算总体分布或凭借邻行填补。以真实输入为准，不能把论文标题或文件名当作数据证据。

- 先记录原始文件、编码、分隔符、工作表或物理表名。标识符保留前导零。疑似转码损坏时先按已知编码严格解码，借助表头和数值列确认，保留修复前后的字面串。混合编码需在工作区按来源分开转码，并保留行号对照。
- 宽表使用 source、key 和 fields。source 可写文件名，也可写包含 file、encoding、delimiter、sheet 或 table 的对象。key 是确定同一记录所需的完整列名列表，通常要带条件、指标、时间或行标识。不要把重复实验误并成重复存储。
- 长表设置 metric_column、value_column、by_metric，并将指标列纳入 key。每个指标独立约定单位、阈值和空值词。未定义指标进入 unmapped.csv，补齐规则前不纳入有效数据。示例按实际工单改写。

```json
{"source":"entries.csv","key":["item","metric"],"metric_column":"metric","value_column":"reading","by_metric":{"voltage":{"unit":"mV","unit_column":"u","missing":["","-999"],"nondetect":["ND"],"min":"0"},"distance":{"unit":"mm","unit_column":"u"}}}
```

## 值、单位和质控

1. 对于混有数值、缺失、上下界的原表，先对照字典判定 missing、nondetect 和 censored。负号、科学计数、大小写和微符号都可能有意义。真零单独保留，只有原始字典明确把零定义成哨兵时才允许 documented_zero_code。
2. unit 是目标单位，unit_column 是实际单位列名，source_unit 只用于确认未注明单位的记录。数值后缀和分列单位矛盾须交回核验。单位不明不可默许为目标值。转换按同一量纲进行，不跨量纲估算。无单位的计数可省略 unit。
3. 对于数据字典明确的新量纲，若只需原样保留，可设 identity_unit 为 true。自定义乘法换算在该指标中指定 factors 和 factor_source。先核对数值范围与实际来源，涉及截距或非线性定义要单独推导和验证。原始有效位见 raw 列，必要时按工单格式输出展示值。
4. min 和 max 是闭区间质控值。仅对合适的可比观测启用 iqr。分位数采用排序后 (n−1)p 线性内插，四分位距为零或观测不足四条时不给分布判定。标记异常不等于剔除。按事先给定的处理表另建分析子集，保留理由、变更前后分母和敏感性核对。
5. date_formats 按列给定明确格式，日期不可猜测。fold_key 仅在键不区分大小写时使用。忽略不影响重复判断的来源编号时需列出 ignore_duplicate_fields 并给出 duplicate_reason。等价记录保留首条，冲突记录全部进入账本等待核对。

## 交付前重算

检查 row_ledger.csv、changes.csv、clean.csv、quality.md 与 audit.json。至少抽取一个真零、一个质控异常和一个需换算的值回查原行。若未出现则如实注明。检查原始行数等于保留、重复、冲突、待核与未映射行之和，各字段状态之和等于相应分母。多个表分别保留来源和映射。工单指定的清洗主表只放所需列，把原样字面和保留依据另放证据表。

## 构建、核对和交付

```bash
S=/skills/weekly-skill/scripts
python3 -B "$S/run.py" build /input /app/work/plan.json /app/work/pass1
python3 -B "$S/run.py" verify /app/work/pass1
```

- 每次用新目录。先解决 failure.json 指出的具体问题再重跑。可用部分单独交付。脚本只负责它能验证的子任务。对工单中的额外要求，使用当地可用的工具补做，附本次真正执行的代码和依据。不要用帮助页或方案说明代替成果。
- 打开成品并对照原始材料。audit.json 记载脚本状态、文件摘要和警告，verify 只复核文件集合和内容指纹。执行成功不等于工单已完成。遇到 needs_review 或 partial 要找到原因，能修就修，不能修的保留具体影响范围。
- 按工单文件名将通过核验的成品、证据及所需复现材料放入 /app/output。若需要重命名，更新文内引用。严禁把未完成的预览或旧版路径当作交付结果。保留信息来源、筛选范围、重要假设和可逆修改记录。
- 根据 case.json 中的原始 output_contract 亲自填写 /app/output/result.json。保留 case_id 的类型与值、全部必填字段及嵌套层级。状态用工单允许值，区分已完成、受限与缺证，未执行的检查不得写作通过。无依据的数字不可补零。结果 JSON 放在最终目录顶层。
- 用下列命令核对 case_id、可识别的约束和实际文件。按本例为每件工件追加一次 `--file 相对路径`。字段描述、条件合同、数组约束和非标准写法需逐条人工对照原文。若通用检查器误解自然语言合同，按原合同交付并记录差异。

```bash
python3 -B /skills/weekly-skill/scripts/delivery.py check /input/case.json /app/output/result.json /app/output
```

最后从交付目录重新打开关键文件。核实引用能定位、结论不越过证据，确认目录中没有练习样例。报告完成的任务、文件位置、异常与复核结果。
