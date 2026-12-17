# 按对象和素材清单统一系列科研图的样式

对已有 SVG、局部位图和新增图稿使用同一套对象样式，按原始节点与连线组织素材，保留标签、数值、方向及复用配置，输出可核验的图稿和预览。

## 环境

Python 3.9 或更新版本。SVG 操作只需标准库，位图处理需 Pillow 10 或以上。PNG 预览可用 resvg-py、CairoSVG 或 Inkscape。建议 python3 -m pip install Pillow resvg-py。图像模型使用运行环境提供的接口。没有随包发布模型、原图或字体。 像素见证与完整自测需安装 Pillow 并提供可用的 PNG 渲染器。

## 复现一个小案例

教学输入为 input/panel.svg。

```xml
<svg xmlns="http://www.w3.org/2000/svg" width="200" height="120"><circle id="disk" cx="100" cy="60" r="30" fill="#bb6611"/></svg>
```

另存 plan.json。

```json
{"styles":{"sample":{"fill":"#12786d"}},"figures":[{"id":"panelA","source":"panel.svg","mapping":{"disk":"sample"},"expected":{"sample":1}}],"preview":true}
```

运行 `python3 -B scripts/run.py build input plan.json practice`。示例的 panelA.svg 仍有一个半径为 30 的圆，填充色变为 #12786d。安装渲染器时另有 panelA.png，查看 series_review.json 核实实际状态。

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

以过往系列图复盘中发现的旧画面未修改、同色误伤和图标引用冲突为反例。节点构建、样式约束、位图检查、样例与测试为本项目独立实现。

本项目按任务说明独立编写，使用人工确定的边界条件、AI 辅助编程和本地复测。样例为专门构造的公开教学数据，不包含正式测试答案。来源数据、模板、原图及字体权利归各自权利人。请核准材料许可后使用。
