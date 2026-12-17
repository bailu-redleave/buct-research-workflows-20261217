---
name: denominator-and-contrast
description: >-
  核对 CSV 与 SQLite 记录，按观测设计执行描述统计、两组与多组比较、配对检验或单一连续预测量的线性分析，同时给出纳入记录、效应、区间与局限。
metadata:
  version: "1.0.0"
---

# 按独立观测单位核算效应方向与区间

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

## 先固定问题，再打开结果

核对数据字典、数据库表结构、记录粒度、分组含义和单位。列出研究问题、观测单位、唯一键、比较顺序、主次指标、参考组、区间水平、检验族、异常处理规则和缺失策略。禁止为了得到较小的 p 值反复切换方法。真实零必须保留。只有字典明确指定的编码才作缺失。重复数值可能是不同观察，不能仅因整行相似就删掉。

- 从实际 SQLite 表核对列名、类型、主键、NULL、类别和选样条件。运行时只读。用源表名、筛选 SQL、字段映射、前后行数、单位和摘要记录口径。若题目指定子集，必须先将两种来源按同样条件取出。不要用全库行数充当分析分母。
- source 接受文件名或 `{"file":"export.tsv","delimiter":"\t","encoding":"utf-8-sig"}`、`{"file":"measures.db","table":"obs"}` 或 `{"file":"data.xlsx","sheet":"run1"}`。reference 用相同结构指向另一份同口径明细。按键、所需列及重复次数核对，发现 discrepancies.json 先定位来源。若数据库另有总计列，先确认它是否能直接与明细比较。
- 如果缺少可靠 ID，在能核实“一行一个独立观测”时用多组或线性模式并声明 rows_are_independent。两组模式可先在工作区为已确认独立的记录添加稳定源行号并保存映射，绝不可替重复随访编造独立个体。明确区分不同来源的同名编号。

## 选择一条对应的计算路径

### 两组与配对

```json
{"source":"readings.csv","id":"site","group":"setting","levels":["after","before"],"confidence":0.95,"adjust":"holm","missing":["","NA"],
 "comparisons":[{"name":"signal","value":"voltage","unit":"mV","test":"paired_t","family":"primary"}]}
```

levels 从左减右。独立连续结局用 welch，各组至少两个独立样本，不强制等方差。配对 t 使用 paired_t，按标识符取交集后看组内差值分布，禁止按文件行序配对。二分类独立组用 fisher，提供风险差和双侧精确概率。小型独立可交换样本可用 permutation，枚举全部组合并按绝对均值差计尾部，上限 200000。配对方向用 sign，平局不进入二项分母，效应为非平局中正向比例减负向比例。不同方法的效应定义不能互换。区间仅在已计算时报告。

### 多组、描述与连续关系

```json
{"mode":"omnibus","source":"s.csv","reference":{"file":"s.sqlite","table":"observations"},"id":"sample","group":"condition","order":["L","M","H"],"outcomes":["loss","mass"],"units":{"loss":"%","mass":"g"},"pairwise":true,"adjust":"holm"}
```

- 只需要各组或全表分布时设 mode 为 profile，可省略 group。不自动剔除围栏外记录。检查 estimates.json 的分位数、均值、标准差、异常标记及分母。核对有无零方差和严重偏态。
- 多个独立组先作总体 Welch F，保留自由度。order 须包含所有有效组。描述性 η² 取组间与总平方和之比。需要时 pairwise 生成预定两两差与区间。总体检验按预设结局校正，成对比较在各指标内另成一族。adjust 可为 holm、bh 或明确有依据的 none。受限检验保留预设位置，不能通过删除它缩小检验族。
- 单一连续预测量设 `{"mode":"linear","source":"s.csv","id":"sample","x":"age","outcomes":["strength"]}`。报告斜率、单位、区间、相关系数、残差和适用范围。此为带截距的简单线性模型。查看散点、残差与杠杆点，经典区间依赖模型与误差假设。涉及协变量时按协议另做多元回归并保存设计矩阵定义与诊断代码，不能将简单斜率称为调整后效应。
- 独立性来自设计。用直方图、Q–Q 图或按组点图观察形态。Shapiro–Wilk 和 Brown–Forsythe 的概率可作补充，不能凭未拒绝零假设宣称正态或同方差成立。严重偏态、离群或小样本须对照适当的稳健或精确分析，并区分各分析的估计目标。

## 交付前的反向复算

从 observations.csv 逐指标数 included、未配对、排除及缺测，另列不属于目标水平的记录。查清暂缓原因再处理。把原始单位、来源键与行号连回去，独立复算至少一个均值差、区间端点和校正值。区间为单项双侧区间，明确置信水平与检验族。若尾概率下溢，报告可验证的界，不能写成零概率。图表按同一子集绘制，独立组展示原始点和区间、配对用连线、连续关系用散点和残差。不要把标准差标成标准误。

按工单用清楚的自然语言解释差值大小和方向、区间与零值及实际重要阈值的关系、缺失和设计所限。区间跨零不等于证明相同。交付实际执行的脚本、配置、依赖版本、输出表和所需图表，确保报告每个数字可从文件复算。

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
