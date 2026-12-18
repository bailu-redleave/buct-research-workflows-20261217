---
name: research-data-visualizer
description: >-
  Publication-grade research data visualization & provenance audit engine for CSV/TSV/JSON
  tables and read-only SQLite databases (Python 3.9+ with Matplotlib; optional Pillow/SciPy).
  Automates exact-N profiling, SQLite numeric group_order equivalence, 18-col WCAG heatmaps,
  dual-factor grouped bars/boxes/violins with real-zero vs empty-cell tracking (<=36 NA tags,
  >36 summary pointer), CI95 ribbons, OLS + Kruskal-Wallis/Holm annotations, overlap-free
  layout, editable SVG + vector PDF + 300-DPI PNG + composite export, grayscale/CVD audit,
  bilingual captions, plot_repro.py, and output_contract verification.
license: MIT
metadata:
  version: "4.2.0"
  compatibility: "Python 3.9+ stdlib core (incl. sqlite3) with Matplotlib (optional Pillow / SciPy)"
---

# 科研数据可视化与出版级图注引擎（Research Data Visualizer v4.1）

> **预算与节奏**：单案例上限 **64 请求 / 900 秒 / 16,384 tokens**。坚持 **3 步轻量闭环（`init` 画像 → 精修 `viz-spec.json` → `build` + `verify`）**，保持 `/input` 只读，每条命令 stdout ≤ 40 行。详尽参数见 [references/domain-rules.md](./references/domain-rules.md)。

## 一、只读画像与表结构核对（`init`）

先并行读取 `/input/task.md` 与 `/input/case.json`（核实 `case_id`、`output_contract.required_files`/`required_fields` 与允许 `status` 枚举），再运行：

```bash
SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
INPUT="${INPUT:-/input}"
CASE="${CASE:-$INPUT/case.json}"
WORK="${WORK:-/app/work}"
OUT="${OUT:-/app/output}"

python3 -B "$SKILL_DIR/scripts/viz_engine.py" init \
  --case "$CASE" --input "$INPUT" --work "$WORK" --output "$OUT"
cp "$WORK/viz-spec.starter.json" "$WORK/viz-spec.json"
```

精读 `$WORK/corpus-digest.md`（32 KB）与 `$WORK/data-profile.json`，核对每张 CSV/TSV/JSON 与 SQLite 表名（多表必写 `table_name`）、精确行数、缺失/重复行、数值范围与分组水平。

## 二、编写最小可执行规格（`$WORK/viz-spec.json`）

基于 starter 精修（参考 [assets/viz-spec-template.json](./assets/viz-spec-template.json)），字段骨架如下：

```json
{
  "case_id": "<exact case_id from case.json>",
  "status": "answered",
  "scope_boundary": "Visualizations plotted directly from local /input/ snapshots; no fabricated records.",
  "executive_summary": "Concise overview of plotted variables, effective n, and visual encodings.",
  "cleaning_rules": [{"rule_id": "CL1", "target": "data.csv", "action": "retain_exact_rows_no_imputation"}],
  "charts": [
    {
      "chart_id": "fig01", "basename": "fig01_scatter_ols",
      "source_rel": "data.csv", "table_name": "", "chart_type": "scatter",
      "x_col": "dose", "y_col": "signal", "group_col": "group",
      "title": "Signal vs. Dose by Group", "x_label": "Dose (mg/L)", "y_label": "Signal (V)",
      "units_note": "mg/L and V", "reported_n": 24, "show_trendline": true,
      "error_bar_definition": "none", "truncated_baseline": false, "colorblind_safe_palette": true,
      "selection_rationale": "Scatter with OLS + 95% CI band shows subgroup slope and dispersion.",
      "rejected_alternatives": "Pie/bar chart rejected for continuous bivariate measurements.",
      "figure_caption": "Measured signal (V) versus dose (mg/L) across groups (n=24, Okabe-Ito palette)."
    }
  ],
  "exceptions": [],
  "uncertainties": ["Plotted directly from supplied local snapshot."],
  "contract_fields": {},
  "file_map": {}
}
```

### 五条出版级可视化红线
1. **真实数据与精确 `N` 对账**：支持 `scatter`（OLS + 95% CI 阴影带 + 智能避让 `r/ρ/R²/p`）、`bar_with_error`（强制 `y=0` 基线，`sd`/`se`/`ci95`/`iqr`/`none`）、`box`/`violin`（`show_points: true` + Kruskal-Wallis/Holm 显著性括号）、`line`（数值/ISO 日期轴、CI95 阴影带、缺失断线、`replicates: "mean"|"median"`、`log_x`/`log_y`）、`histogram` 与 2–18 列 WCAG 反色 `heatmap_corr`。SQLite 数值分组支持 `group_order` 规范等价匹配（如 `"1"` ↔ `"1.0"`）。
2. **实测零与空组合严格分离**：双因子分组柱形图保留实测 `0` 并计入有效 `n`，空组合写入 `figure_data_summary.csv`（`detail_kind=empty_cell`）；≤ 36 组合逐槽标注 `NA`，> 36 组合自动省略拥挤槽标并在图注引导查阅 `figure_data_summary.csv`。
3. **防重叠排版与双通道无障碍**：Okabe-Ito 色盲友好配色 + 差异标记/线型/填充纹；长标题自动换行、多组图例顶置避让、分类轴 8 档自动换行/旋转，`bbox_inches="tight"` 防裁切，输出 300-DPI `.png` + 可编辑 `.svg`（`fonttype='none'`）+ 矢量 `.pdf`（`fonttype=42`）、`figure_composite.png` 及四联灰度/色盲审计 `$WORK/accessibility_audit.png`。
4. **独立图注与可复现交付**：自动生成含精确有效 `n` 与单位的 `figure-captions.md`、`figure_data_summary.csv`、`viz-summary-stats.csv`、`plot_repro.py` 与 `verify_data_viz.py`。
5. **诚实隔离边界**：损坏文件登记 `exceptions[]`，绝不篡改旧基线或虚构审签批准。

## 三、渲染出图与独立终验（`build` + `verify`）

```bash
python3 -B "$SKILL_DIR/scripts/viz_engine.py" build \
  --spec "$WORK/viz-spec.json" --case "$CASE" --input "$INPUT" \
  --index "$WORK/material-index.json" --work "$WORK" --output "$OUT"

python3 -B "$OUT/verify_data_viz.py" --output-dir "$OUT" --input-dir "$INPUT" --report "$WORK/viz-verify.json"
```

## 四、`output_contract` 合规清单
- **精确契约对齐**：`result.json` 自动锁定 `$CASE` 的 `case_id` 与允许 `status` 枚举；额外 `required_fields` 写入 `contract_fields`（或 `result_extra`）。
- **目录镜像与 `file_map`**：契约包含 `figures/` 或 `accessibility_audit.json` 时自动镜像落盘；自定义文件名通过 `file_map`（如 `{"fig_main.png": "fig01_scatter_ols.png"}`）精确映射。
- **软告警不降级**：已成功出图且契约合规时，`validation.json` 显式写入 `"passed": true`，软 `WARN` 留在 `warnings[]` 绝不误将 `result.json["status"]` 降级为 `partial`；若提示 `[FIX]` 可快速微调重跑至 `BUILD PASS`。
- 混合时间轴（如 baseline、1、2）按输入顺序完整保留。可用 `x_axis_type` 指定 `auto`、`categorical`、`numeric` 或 `date`。重复观测的中位数建议配 `iqr`，均值才配 `se` 或 `ci95`。
