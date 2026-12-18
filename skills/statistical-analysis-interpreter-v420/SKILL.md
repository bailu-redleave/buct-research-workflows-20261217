---
name: statistical-analysis-interpreter
description: >-
  Deterministic scientific statistical analysis & interpretation engine for
  CSV/TSV/JSON and read-only SQLite inputs. Automates assumption diagnostics
  (Shapiro-Wilk, Levene, Breusch-Pagan), parametric/non-parametric paired tests,
  effect sizes with 95% CIs, Holm/BH multiple-testing adjustment, IQR outlier
  sensitivity, and output_contract verified reporting.
license: MIT
metadata:
  version: "4.2.0"
  compatibility: "Python 3.9+ standard library with sqlite3; optional NumPy and SciPy"
---

# 科研统计分析与结果解读引擎（v4.2.0）

先将工单拆解为可验证的统计问题，明确**独立观测单位**、主要结局、对照方向、研究设计（随机实验 vs 观察性/汇总快照）及可解释边界，并将每条科学结论绑定到可复现的 `analysis_id` 与原始数据分母。

## 一、标准 3 步闭环（`init` → 填写规格 → `build` → `verify`）

保持 `/input` 与程序目录只读，独立设置工作目录与输出目录（预算 64 req / 900s）：

```bash
SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
INPUT="${INPUT:-/input}"
CASE="${CASE:-$INPUT/case.json}"
WORK="${WORK:-/app/work}"
OUT="${OUT:-/app/output}"
ENGINE="$SKILL_DIR/scripts/stats_engine.py"
SPEC="$WORK/stats-spec.json"

# 1) 只读体检 CSV/TSV/JSON/SQLite、核对多源副本一致性并写入早期 partial 检查点
python3 -B "$ENGINE" init --case "$CASE" --input "$INPUT" --work "$WORK" --output "$OUT"
cp "$WORK/stats-spec.starter.json" "$SPEC"
```

阅读 `$CASE`（确认 `case_id`、`output_contract.required_files`/`required_fields` 与允许 `status` 枚举）、`$WORK/corpus-digest.md`、`$WORK/data-profile.json` 和 `$WORK/inputs-inventory.csv`，确认表名、行数、缺失码、重复观测与单位。

## 二、前提检验决策树与统计规范

1. **双轨前提诊断（Shapiro-Wilk + Levene）与敏感性复算**：
   - **两组独立比较（`two_group_comparison`）**：先检正态性（Shapiro-Wilk）与方差齐性（Levene）→ 近似正态首选 **Welch $t$**（不预设等方差），偏态/小样本/极端值首选 **Mann-Whitney $U$**（精确 DP 秩检验）；**参数与非参数双轨同报**，并开启 `sensitivity_iqr: true` 对比去 IQR 异常值前后方向与显著性。
   - **多组比较（`multi_group_comparison`）**：等方差正态用 `one_way_anova`，异方差用 `welch_anova`，非正态用 `kruskal_wallis`，并输出两两事后比较与 Holm 校正。
   - **配对前后测（`paired_t`）**：宽表填 `x_col`/`y_col`（单位须一致），长表填 `pair_id`/`condition_col`/`before_level`/`after_level`，同步报配对 $t$ 与 Wilcoxon 符号秩。
   - **相关与回归（`correlation` / `ols_regression` / `categorical_chi2`）**：双报 Pearson $r$（Fisher $z$ 95% CI）与 Spearman $\rho$（自助法 95% CI）；OLS 报系数、SE、HC3 稳健标准误、VIF、Breusch-Pagan 异方差检验与 5 折 CV；2×2 低期望频数自动切 Fisher 精确检验。
2. **效应量 + 95% 置信区间 + 多重比较校正**：
   - 每项推断分析必报效应量与 95% CI（Welch 均值差 CI、分组自助法 Hedges' $g$ CI、中位数差自助法 CI、$r$/$\rho$ CI、Cramér's $V$、$R^2$），有业务/临床阈值时填 `practical_threshold` 区分统计显著与实际意义。
   - 按假设族填 `family_id`，引擎自动对同族主检验计算 **Holm-Bonferroni (`p_value_holm`)** 与 **Benjamini-Hochberg (`p_value_bh`)** 校正 $p$ 值。

## 三、编写最小可执行规格（`$SPEC`）

基于 starter 精修，可直接参照以下最小骨架（切勿猜字段名）：

```json
{
  "case_id": "<exact case_id from case.json>",
  "study_design": "observational_dataset",
  "dataset_provenance_notes": "Source table scope, observation unit, and measurement window.",
  "cleaning_rules": [{"rule_id": "R1", "target": "data.csv", "policy": "Complete-case per analysis; retain all measured rows with IQR sensitivity.", "rationale": "Avoid silent imputation."}],
  "analyses": [
    {"analysis_id": "D1", "analysis_type": "descriptive", "source_rel": "data.csv", "y_col": "value", "group_col": "group", "reported_n": 24, "units": {"value": "MPa"}},
    {"analysis_id": "G1", "analysis_type": "two_group_comparison", "source_rel": "data.csv", "group_col": "group", "group_a": "A", "group_b": "B", "y_col": "value", "primary_test": "welch_t", "family_id": "primary", "sensitivity_iqr": true, "reported_n": 24},
    {"analysis_id": "C1", "analysis_type": "correlation", "source_rel": "data.csv", "x_col": "dose", "y_col": "value", "primary_test": "spearman", "family_id": "primary", "reported_n": 24}
  ],
  "interpretations": [
    {"claim_id": "CL1", "analysis_id": "G1", "conclusion": "{computed_summary}", "assumptions_and_limits": "Observational association; report confounders and IQR sensitivity."},
    {"claim_id": "CL2", "analysis_id": "C1", "conclusion": "{computed_summary}", "assumptions_and_limits": "Rank association in observed sample; no causal extrapolation."}
  ],
  "exceptions": [],
  "contract_fields": {},
  "file_map": {}
}
```

SQLite 表补充 `"table_name"`；含特殊缺失码填 `"missing_tokens_by_column"`；需逐行核对第二副本时填 `"compare_snapshot"`。详尽字段见 [assets/stats-spec-template.json](assets/stats-spec-template.json) 与 [references/domain-rules.md](references/domain-rules.md)。

## 四、执行构建与独立终验（`build` + `verify`）

```bash
# 2) 运行统计推断、前提诊断、多重校正、诊断图与报告生成
python3 -B "$ENGINE" build --case "$CASE" --input "$INPUT" --work "$WORK" --output "$OUT" \
  --spec "$SPEC" --index "$WORK/material-index.json"

# 3) 独立核验输入不可变性、交付哈希与领域统计自洽性
python3 -B "$OUT/verify_delivery.py" --input-dir "$INPUT" --with-domain --report "$WORK/delivery-review.json"
```

## 五、`output_contract` 合规与交付清点

- **契约精准对齐**：`result.json` 自动锁定 `$CASE` 的 `case_id` 并映射 `status` 枚举；自定义 `required_fields` 写入 `contract_fields`（或 `result_extra`）；自定义 `required_files` 通过 `file_map`（如 `{"summary.csv": "statistical-results.csv", "report.md": "statistical-report.md"}`）精确映射，确保无未替换早期检查点与占位符。
- **软提示与硬故障分离**：观察性数据的因果措辞提醒、来源措辞建议及个别常量/样本不足的次要分析记入 `warnings[]` 与 `uncertainty[]`，不误将主分析成功的有效交付降级为 `partial`；仅当无可用分析、输入错误、缺失必交文件或显式 `compare_snapshot` 失配时标 `partial`。
- **交付核验**：确认 `validation.json`（`passed=true`）、`result.json`（完成态）、`sample-accounting.csv`、`statistical-results.csv`、`statistical-assumptions-and-sensitivity.csv` 与 `statistical-report.md` 数值一致。
- SQLite 联表查询必须为同名字段设置不同的 `AS` 别名。检查 `sample_rows` 的列数和字段名后再解读。
