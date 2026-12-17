# 多步骤科研数据分析合成示例

**v4.1.2**　统一解析含千位分隔符或 Unicode 负号的数值。描述性统计中的真实零值按零显示。

合成剂量表共 15 行。两条对照组记录的数值相同，缺少试件编号，示例保留两行。响应值 45 被标记，主分析仍使用全部观察，另列敏感性结果。

从技能根目录运行 `python3 -B examples/run_demo.py ../demo-04`。示例使用[这份规格](../../assets/pipeline-template.json)。

在 `output/analysis-report.md` 核对平均响应 17.11，再从 `output/report-bindings.csv` 找到全精度来源。查看等级相关和组间比较各自的分析分母。

换用实际数据时，根据工单重新核对字段、数值和交付文件。详见[使用说明](../../SKILL.md)。
