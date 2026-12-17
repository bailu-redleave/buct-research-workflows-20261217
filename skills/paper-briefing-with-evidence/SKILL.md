---
name: paper-briefing-with-evidence
description: >-
  按目标听众、模板、页数和时长制作可编辑 PPTX。原文引用逐页定位，原生表格逐格回读，原图按来源裁取，附讲稿、证据表、时长清单和真实导出检查。
metadata:
  version: "1.0.0"
---

# 将论文证据编排为可编辑的学术汇报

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

## 把论文改写成有限时间内能讲清的主线

先盘点源论文、任务书、真实模板、图表、补充表格与术语说明。记录目标听众、语言、页数是否包含封面和致谢、总秒数、重点章节、图表数量、引用方式和导出格式。原论文优先于文件名、目录摘要或模板示例文字。禁止把文献转述写成作者本次实验，不能扩展适用范围。

### 定位证据

将初稿改成 `{"paper":"article.pdf","template":"theme.pptx","inventory_only":true}`。执行 `python3 -B "$S/run.py" build /input /app/work/plan.json /app/work/probe`。读取 layouts.json、paper_index.json 和相关 source-页号.txt。原 PDF 逐页打开核对方法、结果、图注、表注与限制。索引不能替代原图。扫描页或无文本图表须按实际图像查读，使用环境中可用的解析或 OCR 工具，给出页码、区域和置信限制。只做盘点不会生成演示稿。

- 先用一句话概括作者回答的问题。依次组织缺口、方法为何合适、两到三个关键结果、限制和结论。依据时长取舍辅助材料。每页以一个具体主张为题，保留一组关键证据和一句解释。封面明确题名和作者，不把模板示例作者带入。
- 为每页写页面目标、出处、原文短片段、条件、样本与单位。把对应原文放进 sources 的 quote。程序只忽略空白和软连字符，对 PDF 还要求物理页号 page，从 1 开始。无法检索的真实图像证据用 visual_basis 写明实际目视核对的区域、图元与判断，不能用它绕开文本不匹配。必要时列多条证据。
- 图片裁切保留坐标、图例、单位、面板号与标尺。表格采用原始 CSV、TSV、SQLite 或审定工作表。若只提供 PDF，先核对原表图像，转录为工作区表格并二次逐格复核。保存原页、区域和转录方法。不能从像素补造精确数值。

### 页计划

从 plan.json 删除 inventory_only。全局设置 paper、template、audience、expected_pages 和 budget_seconds，若必须恰好达到用 exact_seconds。数组 pages 每项的必要结构如下，展开为工单要求的页数。秒数包含过渡句，备注要讲解证据和局限，不能逐字重复屏幕文字。

```json
{"title":"两站读数在同一量程下获得","points":["统一仪器量程，比较原始读数","保留两位小数与各站观测数"],
 "sources":[{"page":3,"locator":"方法，第 3 页","quote":"Both stations used the same range."}],
 "notes":"说明统一量程的目的，随后请听众比较表中的观测数。","seconds":38,
 "uncertainty":"仅限报告所述条件，不能据此确定变化原因。",
 "table":{"source":"values.csv","columns":["Site","mV","n"],"rows":[1,2],"caption":"表 1　观测与样本数","locator":"表 1，第 4 页"}}
```

- table 的 rows 从 1 开始，不计表头，columns 按确切列名给出。省略则取全部。原文列名有单位须保持。只取部分行或列时明确说明理由与范围。表格过密先精简重复文字或分跨页显示，重复表头和来源，不可擅删关键对照。
- 图页使用 `"figure":{"file":"article.pdf","page":4,"clip_pt":[45,110,525,415],"dpi":216,"locator":"Fig. 2b, p. 4","caption":"图 2b　原文所示条件下的信号"}`。坐标为未旋转页面的点数，依次是左、上、右、下。独立 PNG、JPEG 只需 file、locator、caption。两图并列改用 visuals 数组，分别指定 kind 为 figure 或 table。图注须含编号、对象与必要限制，正文引用对应同一面板。
- 模板通过 master 和 layout 指定，从 0 开始，layout 也可填唯一名称。逐页设置可覆盖全局参数。按布局清单选择真实封面或正文页，程序不带入模板中的示范页。确认版心和徽标位置，reserve 为禁放框数组，每项用英寸的左、上、宽、高。必要时用 title_box 和 content_box 明确可用范围。模板缺失需说明，并仅在允许使用默认模板时继续。
- 字体可设 font、east_asian_font、title_font，颜色用 title_color、body_color、caption_color，六位十六进制无井号。title_pt、body_pt、table_pt 管字号，title_min_pt、body_min_pt、table_min_pt 管下限。两栏内容可改 text_fraction。来源行默认取 locator，可用 credit 提供短定位，完整出处仍保存在证据表中。多页的字级、强调方式和脚注位置保持一致。

### 交付核验

比较 briefing.pptx 的原生表格、图注、备注和 page_sources.json。逐项检查概念、数字、方向、显著性、量纲、图号和范围。rundown.csv 按累计秒数排出讲稿，speaker_notes.md 含解释和边界。用口头讲述速度复核，估时不可冒充实际演讲计时。检查 inheritance.json 与模板的结构关联。

确认 PDF 确由演示稿导出。默认调用可用的 LibreOffice，require_pdf 为 true 时导出和页数必须通过。看 render_check.json 和各页 PNG，检查文字截断、页眉页脚、字体、图片裁切、表格行高、图例和引用。超出 50 页或无 PyMuPDF 时用其他可用工具补看预览。OCR 和文本提取有误时回看原图。对受限项逐页记录原因，再在新目录重建并复核。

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
