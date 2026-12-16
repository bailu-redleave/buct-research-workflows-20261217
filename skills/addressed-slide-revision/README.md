# 逐格修订学术幻灯片并核对未改区域

根据勘误表定位真实 PPTX 中的原生表格、混合字形段落和图片，保留非目标页、动态字段、备注及母版，交付可回读的改稿和修改清单。

## 环境

Python 3.9 或更新版本。文字与表格编辑使用标准库。图片替换需要 Pillow 10 或更新版本。集成测试另需 python-pptx 1.0 或更新版本，可用 python3 -m pip install Pillow python-pptx PyMuPDF 安装。渲染由路径中的 LibreOffice 提供，PyMuPDF 1.24 及以上用于回读；缺少软件时明确保留未核验状态。

## 复现一个小案例

执行 `python3 -B -m unittest discover -s tests -k test_a_cell -v`。测试在临时目录生成含两页、同名表格项的原稿，把第一页表格第二行第一列的 U & V 换成 R < H & X，然后打开新文件检查。示例期望为同页另三格不变，整包只有第一张幻灯片的 XML 改变。

使用自己的输入时，在 input 目录放置 talk.pptx，将 `{"source":"talk.pptx","edits":[]}` 写入 survey.json，运行 `python3 -B scripts/run.py build input survey.json inventory`。从 inventory/inventory.json 选取真实对象，按 SKILL.md 填入 edits，在新目录中生成成稿。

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

根据已有编辑流程的故障复盘独立设计。实现重点是原始字节区间、动态域边界和跨页媒体引用的验证。

本项目按任务说明独立编写，使用人工确定的边界条件、AI 辅助编程和本地复测。样例为专门构造的公开教学数据，不包含正式测试答案。来源数据、模板、原图及字体权利归各自权利人。请核准材料许可后使用。
