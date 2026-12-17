# 将现有幻灯片迁入指定母版并复核编辑结构

把有原稿的学术演示文档套到给定 PPTX 模板，按目标画布、占位符和避让区等比定位，保留原生图表、图片裁切、表格、备注和证据映射。

## 环境

Python 3.9 或更新版本。使用 python-pptx 1.0.2、lxml 5 或以上、Pillow 10 或以上。建议 python3 -m pip install python-pptx==1.0.2 lxml Pillow PyMuPDF。导出另需系统安装 LibreOffice，soffice 或 libreoffice 命令需可执行。安装模板字体后再运行。

## 复现一个小案例

教学示例使用两份本地 PPTX，放入 input/old.pptx 与 input/theme.pptx。先准备 plan.json。

```json
{"source":"old.pptx","template":"theme.pptx","layout":1,"minimum_pt":12,"title_pt":26,"render":true}
```

运行 `python3 -B scripts/run.py build input plan.json practice`。示例预期得到 adapted.pptx、migration.json 和 inheritance.json，有 LibreOffice 时另得 PDF。想直接验证程序，可运行 tests/test_task.py 中的单元测试，在临时目录生成原稿和模板。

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

参考既有迁移方法复盘中宽画布坐标导致窄屏越界的案例。关系图复制、避让区域选择、几何缩放、结构差异检查和合成测试由本项目独立实现。

本项目按任务说明独立编写，使用人工确定的边界条件、AI 辅助编程和本地复测。样例为专门构造的公开教学数据，不包含正式测试答案。来源数据、模板、原图及字体权利归各自权利人。请核准材料许可后使用。
