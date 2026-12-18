---
name: scientific-data-cleaner
description: >-
  Deterministic scientific table cleaning & cell-level QC engine (CSV/TSV, Python 3.9+ stdlib).
  Profiles and repairs UTF-8/UTF-16 BOM, zero-width, full-width, and mojibake faults; converts
  inline and separate unit_column SI units with case-sensitive exact Decimal precision; parses
  superscript scientific notation without corrupting unit powers; enforces 5-state zero/missing/
  sentinel/ND/<LOD separation with zero silent imputation; preserves leading-zero IDs and flags
  ambiguous dates; and delivers reconciled cleaned CSVs, cell-level audit logs, reproduce_clean.py,
  verify_delivery.py, and contract-compliant result.json.
license: MIT
metadata:
  version: "4.2.0"
  compatibility: "Python 3.9+ stdlib only (zero external runtime dependencies)"
---

# 科研数据清洗与零漂移质控引擎（Scientific Data Cleaner v4.1）

> **预算与节奏**：单案例遵循 **4 步轻量闭环（`init` → 精修规格 → `build` → `verify`）**，保持 `/input` 只读，stdout 每条命令 ≤ 40 行。完整规范见 [references/domain-rules.md](./references/domain-rules.md)。

## 一、只读字节体检与初始化（`init`）

先并行读取 `/input/task.md` 与 `/input/case.json`（核对 `case_id`、`output_contract.required_files`、`required_fields` 与允许 `status` 枚举），再运行：

```bash
SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
INPUT="${INPUT:-/input}"
CASE="${CASE:-$INPUT/case.json}"
WORK="${WORK:-/app/work}"
OUT="${OUT:-/app/output}"

python3 -B "$SKILL_DIR/scripts/clean_engine.py" init \
  --case "$CASE" --input "$INPUT" --work "$WORK" --output "$OUT"
cp "$WORK/clean-spec.starter.json" "$WORK/clean-spec.json"
```

`init` 登记全部 `/input/` 文件 SHA-256，体检 UTF-8/UTF-16 BOM、零宽字符、全角字符、乱码、五态缺失、混排单位与重复主键，输出 32 KB `$WORK/corpus-digest.md`、`$WORK/profile-summary.md`、预填 `$WORK/clean-spec.starter.json` 及非覆盖早期 `partial` 检查点 `$OUT/result.json`。

## 二、编写声明式清洗规格（`$WORK/clean-spec.json`）

精读 `$WORK/corpus-digest.md`、数据字典、单位/质控规则与工单，修改 `$WORK/clean-spec.json`（完整模板见 [assets/clean-spec-template.json](./assets/clean-spec-template.json)）：

```json
{
  "case_id": "<exact case_id from case.json>",
  "status": "answered",
  "scope_boundary": "Published aggregate table transcriptions only; no silent imputation or population inference.",
  "executive_summary": "Reconciled raw->cleaned rows, SI units, 5-state missing tags, and QC flags.",
  "table_rules": [
    {
      "table_rel": "raw_table.csv",
      "output_name": "raw_table_cleaned.csv",
      "normalize_encoding_and_text": true,
      "column_rename_map": {},
      "primary_key_columns": ["sample_id"],
      "dedup_policy": {"enabled": true, "normalize_key": true, "keep": "most_complete", "rule_id": "DEDUP-01", "rationale": "Consolidate dictionary-backed PK duplicates"},
      "column_rules": [
        {"column": "sample_id", "role": "identifier_or_text", "missing_strategy": "tag_only_no_imputation", "rule_id": "ID-01", "rationale": "Preserve leading zeros verbatim"},
        {"column": "obs_date", "role": "date", "rule_id": "DATE-01", "rationale": "Normalize unambiguous dates to ISO; flag ambiguous slash dates"},
        {"column": "power_w", "role": "numeric_metric", "preserve_true_zero": true, "unit_column": "unit", "target_unit": "W", "unit_conversions": {"W": 1, "mW": "0.001", "MW": 1000000}, "unit_aliases": {"watt": "W"}, "sentinel_values": ["-999", "NA"], "physical_min": 0.0, "physical_max": 10000000, "outlier_action": "flag_only", "rule_id": "MET-01", "rationale": "Exact Decimal SI conversion & sync unit_column"}
      ]
    }
  ],
  "exceptions": [],
  "uncertainties": ["Preserved QC flags, ambiguous dates, or quarantined unreadable files."],
  "contract_fields": {},
  "file_map": {}
}
```

### 六条清洗保真红线
1. **独立 `unit_column` 精确十进制 SI 换算**：严格区分 SI 大小写（`mW` ≠ `MW`、`m` ≠ `M`），全程 `Decimal` 零浮点漂移，支持仿射换算（`{"factor": 1, "offset": 273.15}`）并在换算后同步更新单位列；行内单位与单位列冲突标 `UNIT_CONFLICT` 保留原值。
2. **排版科学计数法与单位幂次安全**：准确解析 `1.20×10⁻³ mW` / `1.2x10^-3 mW`，绝不把 `m²`/`cm⁻²` 误算为数值幂次；不完整表达式保留原文不猜数。
3. **五态严格分离、零静默填补**：真值 `0` 保留为数值 `0`；空白记 `missing_entry`；哨兵码记 `invalid_sentinel`；`ND` 记 `not_detected`；`<LOD`/`BDL` 记 `below_LOD`（空数值格 + `*_status` 列，绝不均值/0 填补）。
4. **前导零主键与日期保真**：主键/编号设 `identifier_or_text` 保留 `000`/`007`；不完整复合主键保留不误并；无歧义日期转 `YYYY-MM-DD`，歧义斜杠日期（如 `03/04/2025`）保留原值并标 `AMBIGUOUS_DATE`。
5. **物理/质控越界仅打标不删行**：超出 `[physical_min, physical_max]` 写入 `*_qc_flag` 与 `cleaning-audit-log.csv`，保留原值；损坏/二进制文件写入 `exceptions[]`。
6. **表文零漂移反算**：报告与 `quality-summary.json` 100% 重读落盘清洗 CSV 反算，绝不修改 `/input/`。

## 三、构建、反算与独立终验（`build` + `verify`）

```bash
python3 -B "$SKILL_DIR/scripts/clean_engine.py" build \
  --spec "$WORK/clean-spec.json" --case "$CASE" --input "$INPUT" \
  --index "$WORK/material-index.json" --work "$WORK" --output "$OUT"

python3 -B "$OUT/verify_delivery.py" --input-dir "$INPUT" --report "$WORK/delivery-review.json"
```

## 四、`output_contract` 合规清单
- **精确 `case_id` 与字段映射**：`result.json` 自动锁定 `$CASE` 的 `case_id` 与允许 `status` 枚举；额外 `required_fields` 写入 `contract_fields`（或 `result_extra`）。
- **必交文件别名与 `file_map`**：单表自动按契约镜像 `cleaned_table.csv` / `cleaned.csv` 及 `cleaning-audit-log.json`；其他自定义路径写入 `file_map`（如 `{"clean.csv": "cleaned/raw_table_cleaned.csv"}`）。
- **软告警不降级**：歧义日期、未映射单位保留、越界打标及措辞提醒写入 `warnings[]`，绝不将有效交付误降级为 `partial` 或导致 `verify_delivery.py` 失败；最终确认 `validation.json` 中 `passed=true` 且核心产物齐全。
- 当多个指标共用一个单位列且目标单位不同时，保留原始单位列，并逐个核对新增的 `<指标>_unit` 与数值。
