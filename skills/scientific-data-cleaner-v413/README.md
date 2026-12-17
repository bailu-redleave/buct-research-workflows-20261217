# Scientific Data Cleaner (`scientific-data-cleaner` v4.1.3)

Lightweight zero-dependency Python 3.9+ declarative scientific data cleaning, separate `unit_column` exact-Decimal SI conversion, superscript scientific notation parsing, 5-state missing/zero separation, cell-level audit logging, and zero-drift quality report reconciliation engine.

## Quick Start

```bash
python3 -B scripts/clean_engine.py init \
  --case examples/minimal-demo/sample-case.json \
  --input examples/minimal-demo \
  --work /tmp/clean_work \
  --output /tmp/clean_out

python3 -B scripts/clean_engine.py build \
  --spec assets/clean-spec-template.json \
  --case examples/minimal-demo/sample-case.json \
  --input examples/minimal-demo \
  --index /tmp/clean_work/material-index.json \
  --work /tmp/clean_work \
  --output /tmp/clean_out --strict

python3 -B /tmp/clean_out/verify_delivery.py --input-dir examples/minimal-demo --output-dir /tmp/clean_out
python3 -B /tmp/clean_out/reproduce_clean.py --output-dir /tmp/clean_out --input-dir examples/minimal-demo
```

## Verification

```bash
python3 -B -m unittest discover -s tests -v
python3 -B benchmarks/run_ablation.py
```

## Scope & Limitations

- Built for published aggregate table transcriptions with storage/encoding faults, data dictionaries, per-metric SI unit/QC rules, and explicit cleaning workorders.
- Never modifies `/input/`, never silently imputes missing/invalid values with mean/median/0, and never infers raw population statistics.
- Preserves leading-zero identifiers, case-sensitive SI units (`mW` != `MW`, `m` != `M`), unit exponents (`m²`/`cm⁻²`), and ambiguous slash dates for downstream audit.

## 4.1.3 修订说明

重名列、空表头和自动生成的列名不再相互覆盖。保留超出表头的单元格，短行补空并记录结构变化。

本版从 Research Skill Contributors 发布的 MIT 许可 v4.1.0 独立修订，保留 [许可证](LICENSE.txt)。复测方法与边界见 [提交说明](SUBMISSION.md)。
