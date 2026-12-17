---
name: series-artwork-registry
description: >-
  对已有 SVG、局部位图和新增图稿使用同一套对象样式，按原始节点与连线组织素材，保留标签、数值、方向及复用配置，输出可核验的图稿和预览。
metadata:
  version: "1.0.0"
---

# 按对象和素材清单统一系列科研图的样式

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

## 从同类对象出发

先开每张原图、参考样式、素材目录和对象表。建立逐图清单，记下实际图号、图幅与方向、节点数量与顺序、标签及单位、箭头起终点、图标文件、保留范围和允许改变的属性。分清数据编码色和仅用于装饰的颜色。不能按色相猜测对象身份。一个对象的画法、描边、字号、字族和色值统一登记，同一意义使用同一个角色。

### 先核准素材，再落到图中

1. 查看环境中指定的图像模型、调用方式、授权与尺寸。按工单调用实际接口，明确提供已确认素材及参考样式。局部请求示例为“沿用所给单个图标的轮廓、视角与比例，仅统一角色指定的线宽和配色。保持透明背景，不加字、不加箭头、不增减部件”。补入实际对象、颜色、图幅和保护条件。保存调用记录、候选图及采用理由。若工单要求整图生成，需提供结构约束并逐图核对候选的内容、方向和节点数，再作确定性校正。
2. 优先复用要求原样保留的原素材。对已有的图标只生成或处理一次，核准后固定同一文件供全系列复用。含科学数字、公式、坐标、图例和关键箭头的部分优先保留原生图元。模型未接入、调用失败或结果失真须记录，仍应在允许的范围内交付实际可用图。禁止把程序绘图描述成已成功调用模型。
3. 用 styles 定义角色，用 assets 记素材 ID 到输入根目录相对路径的映射，用 figures 逐图列任务。图名用字母开头的短 ID，禁止重名。不同图可以混用下列三条路径。可用 `python3 -B "$S/run.py" init /app/work/example.json` 查看完整旧图样例。

### A　已有可编辑 SVG

```json
{"styles":{"unit":{"fill":"#14766f","stroke":"#154356","stroke-width":"2"},"note":{"font-family":"Arial","font-size":"19","fill":"#183545"}},
 "assets":{"sensor":"icons/sensor.png"},"preview":true,
 "figures":[{"id":"beforeA","source":"original.svg","mapping":{"chamber":"unit","value":"note"},"images":{"../sensor.png":"sensor"},"expected":{"unit":1,"note":1},"preserve_text":["0.80 mV"]}]}
```

mapping 按唯一图元 ID 指向样式。缺少 ID 时先在工作副本按对象和结构补显式标识，保存对应表。选择真正绘制的 path、rect、text 或 tspan 等，检查 transform、层叠规则、父组与子节点的覆盖关系。外部位图引用要用 images 把原始引用精确映射到授权素材，不能按文件名相似替换。preserve_text 按完整 text 检验，expected 检查角色数量。重复定义、未解引用和关键标签缺失应先处理。不能仅改配置、保留原图。

### B　新增或替换图稿

以下是 figures 中一项的结构，根层另提供所用角色和素材。canvas 为画布宽高，box 是 x、y、宽、高。所有坐标使用同一套图稿单位。根据真实布局填写，不能直接套用示例的数量或方向。

```json
{"id":"added","canvas":[640,220],"background":"#ffffff",
 "nodes":[{"id":"left","kind":"icon","asset":"sensor","box":[30,36,110,110],"basis":"原图左侧传感器"},
 {"id":"right","kind":"rect","role":"unit","box":[360,36,150,110],"basis":"原图右侧采样区"},
 {"id":"legend","kind":"text","role":"note","text":"0.80 mV","at":[435,183],"basis":"原图读数"}],
 "edges":[{"id":"lead","from":"left","to":"right","points":[[150,92],[345,92]],"role":"wire","arrow":"tip"}]}
```

wire 角色请设 stroke、stroke-width 和 fill 为 none，tip 设同色 fill。没有方向的连接省略 arrow。kind 另支持 ellipse。图标为含 viewBox 的静态 SVG、PNG 或 JPEG。源文件与引用关系要保留。检查画布内边距、连线与标注的接触点、图标比例、方向与节点次序。原生文字允许二次编辑。工单规定的节点数量应按真实对象计，不能混入文字和箭头尖。

### C　旧位图的局部同色修订

figures 中使用 `{"id":"fixed","source":"old.png","protected":[[310,0,500,300]],"patches":[{"id":"meter","box":[10,20,180,170],"old":"#ff7755","role":"unit","basis":"对象表第 2 项","min_pixels":100}]}`。此处 box 和 protected 用像素左、上、右、下，右下开区间。仅在纯色区域和已授权范围操作，tolerance 默认 0。若选中了保护区、像素量不符或需要修改文字与形状，应重定区域或按 B 重建。不能把封装位图称作原生矢量图。

## 放大复核，再以目标尺寸看全系列

逐一查看原图和 PNG。用每个目标的内部非边缘样点比对实际颜色，检查透明度、真实字形、线宽、遮挡、缺件与方向。SVG 里写了颜色并不保证渲染后生效。按系列比对同一图标指纹与比例，再核对数字、单位和图号。查看 series_review.json 的 held 与 review。仅无缺件并通过实图检查的图可标完成。附 series_spec.json、asset_map.csv、原始素材定位、生成依据及重绘方法。新增一幅图时复用已核准的角色和图标，只更换有证据支持的节点或位置。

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
