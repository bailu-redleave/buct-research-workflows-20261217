---
name: addressed-slide-revision
description: >-
  根据勘误表定位真实 PPTX 中的原生表格、混合字形段落和图片，保留非目标页、动态字段、备注及母版，交付可回读的改稿和修改清单。
metadata:
  version: "1.0.0"
---

# 逐格修订学术幻灯片并核对未改区域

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

## 首先确定版次和修改对象

使用原始可编辑 PPTX、勘误表、论文与明确指令。逐项记录页码、原文、目标文本、理由和证据位置。检查展示顺序，不能从 slide 文件名猜页码。除非有新的明确指令，保留母版、主题、脚注、链接、演讲备注和非目标页。用于公开演示的删密任务另行做彻底清理，本工具保留旧媒体以供核对。

先生成目录。把 plan.json 写成如下结构并在独立工作目录中运行一次，读取 inventory.json。此轮只盘点，返回 partial 是预期行为。

```json
{"source":"talk.pptx","edits":[]}
```

```bash
python3 -B /skills/weekly-skill/scripts/run.py build /input /app/work/plan.json /app/work/survey
```

将真实 source_sha256 复制到 expected_sha256，按 inventory 中的 slide、shape_id 和文本坐标编制编辑列表。禁止使用办公软件界面的形状序号代替 XML 对象 ID。段落、表格行和列从 1 开始。每项 reason 都需写明原始依据。多处相同文字不做全文替换。

## 三种编辑

- 定点改表。cell 填写原生表格的行列坐标。仅在目标格指定的段落中匹配 old。合并区域的延续格不能直接改，确认左上角锚格后才可明确允许 allow_merged_anchor。逐格核对表头、分组、单位和有效位。
- 混合格式。对跨多个文本片段的匹配，提供依次对应各段的 parts，其拼接结果必须等于 new。先查原稿中的 a:r 片段，保留原有空格、上下标和强调关系。段内重复时同时给出 occurrence 和 expected_paragraph，动态域、软换行在上下文中以 U+FFFC 表示，不能跨越。需要删除文字时仅对指令授权的范围设置 allow_delete_text。
- 图片。指定 image 相对路径和 inventory 中的 expected_image_sha256。把原始图号、合法替换来源和图注写入理由。相同比例且同一文件格式才替换。共享图稿通过新媒体与本页关系单独落位，其他页不改。同一页的同一关系被多个对象引用时须另行拆分核验。保留裁切，查看坐标轴和图例是否仍完整。

```json
{"source":"talk.pptx","render":true,"edits":[{"slide":2,"shape_id":5,"cell":[3,2],"paragraph":1,"old":"0.36","new":"0.63","reason":"修订表第二行已核准"}]}
```

## 校验与回退

1. 每次都从未改的原稿重建。不同指令触及同一片段时，按原稿坐标一次性安排无重叠替换。若任一目标缺证，先提取其他可独立确认的指令生成部分版本，不能把未改项计入完成数。
2. 对照 changes.json、inventory.json、after.json。确认每个目标都落在正确的页、单元格和文本段，其他部件未动。图片只应新增指定媒体和本页的关系变化。不要把 «状态成功» 当作证据。
3. 保持 render 为 true。若环境有 LibreOffice 与 PyMuPDF，可设 require_pdf 为 true。逐页打开 revised.pptx、PDF 和预览。检查长句、行距、跨页页码、字体替换、图片裁切和图注数字。PDF 无法导出时保留可编辑稿，明确哪些版面检查缺证。
4. 若要求增页或改图表结构，用可用原生工具在副本上完成并重新读回页序、字段与引用。本文工具只对确定的已有对象做小范围修改。交付另附逐页变更表和审阅状态，列出原始版、修订版以及回退到源文件的办法。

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
