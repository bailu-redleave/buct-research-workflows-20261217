# 用同一份观测清单生成科研图、图注和逐点索引

从表格或 SQLite 绘制可编辑散点、折线和分组柱图。用原始行号核对图元、有效样本、缺口和重复观测，保留重绘所需的尺度与参数。

## 环境

Python 3.9 或更新版本。CSV、TSV、JSON、SQLite 与 SVG 只需标准库。读 XLSX 可安装 openpyxl。导出 PNG 可安装 resvg-py、CairoSVG 或 Inkscape，导出 PDF 需 CairoSVG 或 Inkscape。建议 python3 -m pip install resvg-py Pillow。字体须由执行系统提供，中文优先 Noto Sans CJK SC 或微软雅黑。

## 复现一个小案例

将教学输入存为 input/readings.csv。

```csv
second,mV,arm
3,7,R
1,4,R
2,NA,R
4,9,R
```

另存 plan.json。

```json
{"source":"readings.csv","kind":"line","x":"second","y":"mV","series":"arm","title":"Sensor response","x_label":"Time (s)","y_label":"Potential (mV)","missing":["","NA"]}
```

执行 `python3 -B scripts/run.py build input plan.json practice`。示例图 figure.svg 保留 3 个点，只有 3 至 4 秒之间连线，图注记录有效观测 3 / 4。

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

参考了历史方法复盘中关于图注分母和重复测量的失败案例。尺度函数、几何标记、索引、校验和样例为本项目独立实现。

本项目按任务说明独立编写，使用人工确定的边界条件、AI 辅助编程和本地复测。样例为专门构造的公开教学数据，不包含正式测试答案。来源数据、模板、原图及字体权利归各自权利人。请核准材料许可后使用。
