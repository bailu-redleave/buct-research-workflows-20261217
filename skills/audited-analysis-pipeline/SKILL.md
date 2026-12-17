---
name: audited-analysis-pipeline
description: >-
  把观测表与字典、数据库逐键核对，记录联表去向与筛选分母，按名称计算指标并生成可追溯图表和报告，支持局部缺列时保留其余分析。
metadata:
  version: "1.0.0"
---

# 多表分析中的联接校验、指标复算与报告生成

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

## 从数据字典写出处理顺序

先读每项任务、原表和数据库结构。画出“源文件与工作表 → 观测粒度 → 映射表 → 纳入条件 → 分组 → 指标 → 图与报告”的依赖关系。把每一步的输入、输出、前置条件、异常和验收条件记入工作记录。提前锁定指标名、公式、单位、分母和舍入规则。统计结论与解释应以实际完成的步骤为限。

### 选表与对齐

- facts 是一行一条观测的主表，row_key 是定义该粒度的组合键。字符串保留前导零。只有字典明确不区分大小写时用 fold_keys。若无天然主键，先建立可回溯到原文件和行号的标识。两份无键数据不可仅靠行号假设个体已匹配。
- 读取 CSV、TSV、JSON 记录数组、显式工作表或 SQLite 实表。例如 `{"file":"lab.xlsx","sheet":"readings"}`、`{"file":"archive.db","table":"obs"}`。先比较数据库表数、表结构、字段类型、空值、单位和筛选口径。需要 SQL 时在副本上只读查询，显式写出字段、筛选和排序，保留实际执行的查询及参数。不要推断隐含的行序。
- 对照表须经同样的单位和时间规则预处理，保存原值、倍率、目标单位和原始定位。大小写、量纲或日期含义未确定时保留受限项。异常值用业务范围和稳健统计标记，是否排除由任务决定。记录每项规则影响的行数。
- lookups 按数组顺序联接。left、right 均为等长字段列表，fields 经挂接后写作 name.field。cardinality 只接受 many_to_one、one_to_one。先查右键唯一性。需要扩展明细时另建正确粒度的表，禁止无意中为一条事实记录复制多个权重。

### 一个配置示例

```json
{"facts":"readings.csv","row_key":["meter","time"],"missing":["","NA"],
 "lookups":[{"name":"area","source":"sites.tsv","left":["meter"],"right":["id"],"fields":["zone"],"cardinality":"many_to_one"}],
 "reference":{"source":{"file":"record.sqlite","table":"obs"},"fields":{"signal":"number","qc":"text"}},
 "filter":[{"column":"qc","allowed":["pass"]}],"group_by":["area.zone"],
 "metrics":[{"name":"mean_signal","field":"signal","op":"mean","unit":"mV"},{"name":"peak","field":"signal","op":"max","unit":"mV"}],
 "plot":{"metric":"mean_signal","title":"Signal by zone"}}
```

- 可省略没有依据的 lookups、reference、filter、plot 和 group_by。reference 始终通过 row_key 与事实表对齐，number 作十进制比较，text 逐字比较。证据不足不能把不同版本拼在一起。filter 按原字符串做允许列表过滤，多个条件取交集。零值不可擅自加入 missing。
- 指标 name 以拉丁字母开头，可带数字或下划线。op 可取 mean、median、sum、min、max、count，count 统计合法数值的个数。每个指标独立排除缺失和格式错误，保留原行号。全表报表可指定 template 文件，按 `{{mean_signal}}` 这样的名称回填。分组时改用逐组结果，不能拿任一组填全局数字。
- plot 从 metrics.csv 取一个命名指标生成点图，图上另标有效 n。检查数值范围、单位、标签与图题。若要求分布、回归、相关或显著性检验，使用 eligible.csv 的已核准子集和对应缺失规则另写执行脚本。先确认独立性与重复结构，给出效应方向、区间、分母和必要校正，保留脚本和运行日志。对没有覆盖的步骤逐项明确交付状态。

## 重算与故障定位

1. 检查 joins.csv 的输入行、映射行、重复键及未使用映射。查看 crosscheck.csv 和 records.csv。所有原因用竖线保留在同一行，按行号去重统计，多重原因计数不可直接相加。
2. 检查输入记录数等于纳入加排除。再看 metrics.csv，每组每指标都应满足 n + missing + invalid = eligible_rows。按 records 中的源行号直接复算一个总和与一个均值或中位数。核实 invalid.csv 里没有进入计算的坏值。缺列时只交付有数据支撑的指标，不为其余指标编造数值。
3. 对照 visual_key.csv、metric.svg 与 report.md，核对图元、正文、样本量和四舍五入。打开模板检查所有剩余标记。把结果写成带单位、方向、假设、质量影响和限制的说明。
4. 另建目录复跑，逐件比较指标、图表和日志。发现差异先查版本、行序、过滤和键类型。只从已核实输入重新构建受影响步骤。保留依赖清单、实际参数、输入摘要与可重跑命令。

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
