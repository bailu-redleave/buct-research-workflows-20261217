# 科研统计分析与结果解读（v4.1.3）

## 好任务

把工单写成可回答的统计问题，明确观测单位、主要结局、对照方向、研究设计和可解释范围，并把每个判断连回分析编号、原始数据分母和工单的 `output_contract`。

## 好作品

基于 CSV/TSV/JSON 与只读 SQLite 自动完成 Shapiro-Wilk 正态性、Levene 方差齐性及 Breusch-Pagan 异方差诊断，双轨报告参数与非参数检验、效应量（Hedges' $g$/Cohen's $d$/rank-biserial $r$/Cramér's $V$/$R^2$）及 95% 置信区间、Holm-Bonferroni 与 Benjamini-Hochberg 多重比较校正、以及 IQR 异常值敏感性复算。

- 对照 `sample-accounting.csv` 核对源行数、剔除行、缺失字段与独立分析单元。
- 阅读 `statistical-report.md`、`statistical-results.csv` 与 `statistical-assumptions-and-sensitivity.csv`，核实效应量、区间与原始/校正 $p$ 值。
- 支持 `file_map` 与 `contract_fields` 无缝满足自定义交付契约，并通过 `verify_delivery.py --with-domain` 与 `reproduce_stats.py` 独立复核。

## 好效果

保留微量组间差异与自助法区间的计算精度，避免按六位小数提前舍入为零。

本地合成用例对比（v4.1.0 与本修订版）

纳量级两组数据经 JSON 往返后中位数差仍为 -3e-9，bootstrap 区间包含估计值且上界小于零。

回归用例为 `test_small_median_difference_and_bootstrap_survive_serialization`。在本目录执行 `python -B -m unittest discover -s tests -v` 可复核。以上仅为本地验证，平台固定案例由组织方独立评测。
