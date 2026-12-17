---
name: master-aware-slide-transfer
description: >-
  把有原稿的学术演示文档套到给定 PPTX 模板，按目标画布、占位符和避让区等比定位，保留原生图表、图片裁切、表格、备注和证据映射。
metadata:
  version: "1.0.0"
---

# 将现有幻灯片迁入指定母版并复核编辑结构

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

## 先核原稿和目标模板

识别真实起始 PPTX、指定模板、论文、图表和更改指令。页数、听众、语言、时长、讲稿、字段和导出格式以本例为准。不要把模板示例页当成研究素材。按源页列出主张、论文章节与页码、图表编号、数据单位、证据位置、限制、备注和讲解用时。若内容需修订或合并拆页，先在工作区另存经过核对的内容稿，再迁移，写清源页到目标页的映射。

### 两阶段使用

先将 plan.json 写成 `{"source":"start.pptx","template":"target.pptx","inventory_only":true}`。调用 `python3 -B "$S/run.py" build /input /app/work/plan.json /app/work/probe`。阅读 layouts.json 和 source_inventory.json，打开模板真实页面确认母版、版式、占位符编号与可用区域。盘点模式只列清单。第二次删除 inventory_only，选择与页型匹配的实际版式。完整运行的配置示例如下。

```json
{"source":"start.pptx","template":"target.pptx","master":0,"layout":1,"fit":"contain","render":true,"minimum_pt":12,
 "pages":[{"page":1,"layout":0,"source_ref":"论文题名与报告人信息"},
          {"page":2,"layout":"Title and Content","title_id":4,"title_pt":26,"source_ref":"论文第 3 页，图 2"}]}
```

- master、layout 从 0 开始，layout 也可用唯一的实际版式名。page 是原稿页序，从 1 开始。pages 中的参数只覆盖指定页。expected_pages 可锁页数。不要照抄示例版式名。将封面、章节、正文、证据图表和结论分别映射，全册检查。
- 原生标题一般自动识别。无占位符的源标题指定真实形状 ID 为 title_id，明确没有标题可传 null。目标标题占位符可按 title_idx 指定。保留标题占位符身份，模板框退化时在安全区域内重排。缺少标题位置时记录替代。正文占位符需能对应上，普通图表不能被强行变成占位符文本。
- 坐标统一英寸。reserve 为禁放矩形数组，每项是左、上、宽、高。margins 是左、上、右、下四边各自留白。默认识别模板页眉、页脚、边条等，不处理整页装饰底图。人工核对标志与页码，无法可靠检测时补入 reserve。仅在已逐件核准范围后才可调整 detect_bands。指定 title_box 或 content_box 时也要通过边界和避让检查。
- fit 为 contain 时内容组共同等比缩放和平移，shrink_only 不放大。默认 follow_body 优先采用宽高足够的目标正文区域。图片只改外框，保留媒体和裁切。原生表格与图表要在实际软件内继续可编辑。若模板要求更改显式字体、强调色和字号，按需设置 font、title_font、text_color、title_color、body_pt、title_pt。颜色写六位十六进制，不带井号。字体未指定时保留可继承设置并检查主题显示。
- 显式字号不应为了塞下文字不断缩小。保留数据标签、限定语和引用，缩短可重写的非核心表述，按工单许可拆分或重排。若已达到下限，优先重新安排可用区域。继承字号、自适应文本、图表内字与组内子元素必须另看渲染，不能据外框判断完全可读。

### 对照成稿

1. 查看 adapted.pptx、inheritance.json 和 migration.json。核实每页的版式路径、母版、主题、标题索引、图片比例及对象边界。按原表逐格查关键数字、单位、符号和备注，检查源图标签与说明一一对应。原始媒体和备注会保留，涉及隐私时须另做正式脱敏。
2. 默认尝试 LibreOffice 导出 PDF。PyMuPDF 可用时核对页数、文字提取结果并为不超过 50 页的文稿生成逐页 PNG。require_pdf 为 true 时将导出或页数失败作为硬错误。无工具时保留可编辑稿，注明缺口并使用平台允许的其他渲染工具完成导出。切勿用重画的近似图充当文稿渲染。
3. 检查 render_check.json 中的缺字。逐页打开预览，重点查看窄屏、边栏、密集表格、公式、图例、脚注和长标题。核对字体替换、图片清晰度、换行、遮挡、标题与横幅间距。对导出中不可提取的文字按原图逐字目审。按页记录修正前后偏差，必要时只改有问题页面的配置，在新目录重建。
4. 交付原生可编辑稿、实际预览、页级来源表、讲稿与总时长、模板与字体环境、变更清单和复跑配置。说明没有实际在放映器验证的动画、链接或字形。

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
