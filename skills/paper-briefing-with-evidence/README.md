# 将论文证据编排为可编辑的学术汇报

按目标听众、模板、页数和时长制作可编辑 PPTX。原文引用逐页定位，原生表格逐格回读，原图按来源裁取，附讲稿、证据表、时长清单和真实导出检查。

## 环境

Python 3.9 或更新版本。建议 python3 -m pip install python-pptx==1.0.2 Pillow PyMuPDF openpyxl。用 python-pptx、lxml 和 Pillow 构建原生文件。PDF 证据定位、截图和预览读取需 PyMuPDF。另安装 LibreOffice 并让 soffice 或 libreoffice 可执行。字体使用本机已授权的实际字体。

## 复现一个小案例

准备 input/paper.md 和 input/design.pptx。教学文稿只需一段 The signal was measured twice. ，模板应有可用的标题和正文版式。把下列内容保存为 plan.json。

```json
{"paper":"paper.md","template":"design.pptx","layout":1,"audience":"Lab meeting","expected_pages":1,"budget_seconds":30,"pages":[{"title":"Two recorded measurements","points":["The signal was measured twice."],"sources":[{"locator":"Methods","quote":"The signal was measured twice."}],"seconds":25,"notes":"Explain what was measured, then discuss the sampling limit.","uncertainty":"Only two observations are described."}]}
```

运行 `python3 -B scripts/run.py build input plan.json practice`。示例得到一页 briefing.pptx、25 秒讲稿、来源清单和导出记录。单测可自动生成示例模板及原表。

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

采用历史案例中保留原表可编辑性、讲解备注与出处定位的经验。证据定位、模板编排、时间约束、图表导入及验证由本项目独立实现。

本项目按任务说明独立编写，使用人工确定的边界条件、AI 辅助编程和本地复测。样例为专门构造的公开教学数据，不包含正式测试答案。来源数据、模板、原图及字体权利归各自权利人。请核准材料许可后使用。
