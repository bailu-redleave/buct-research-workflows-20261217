---
name: figure-text-bilingual-fixer
description: Correct scientific labels, numbers, chemical/math symbols, units, and Chinese/English/bilingual typography on raster figures (G04). Leads with host AI image-editing via deterministic canvas-locked, language-locked, 0-1000 coordinate-anchored edit & surgical repair prompts, 3x zoomed per-label crop inspection, diff heatmaps, and zero-drift feathered back-compositing (guaranteeing outside_changed_pixels == 0), with surgical Pillow typesetting (non-splittable scientific units, CJK+symbol fallback, median-tone sampling) as secondary fallback, plus spotless /app/output hygiene and contract-safe delivery.
license: MIT
metadata:
  version: "4.2.0"
  compatibility: "Python 3.9+ with Pillow (optional fontTools / tesseract)"
---

# 科研绘图｜G04 文字修正与中英双语排版（v4.1）

> 预算护栏：**64 请求 / 900 秒 / 16,384 tokens**。**主路径（Track A）**：以平台生图/图像编辑模型为核心，走 **Stage 0 锁契约 (`init`) → Stage 1 0–1000 网格定位 → Stage 2 编译提示词生图 (`prompt --mode edit`) → Stage 3 热图与 3× 裁切目检 + 定向修复 (`inspect` / `prompt --mode repair` / `composite`) → Stage 4 洁净交付 (`build` + `verify`)**。详尽字段与规则见 [references/domain-rules.md](references/domain-rules.md)。

## 不可违背的 4 条铁律
1. **逐字逐符号零差错**：严格按 `/input/task.md`、`capability_scope.json`、`terms.json` 与 `font_rules.json` 执行；保留大小写（`mW`≠`MW`、`mg`≠`Mg`）、正负号、上下标（`CO₂`、`Ca²⁺`、`10⁻³`、`mol L⁻¹`）、希腊字母、统计标注（`p < 0.001`、`95% CI`、`n = 6`）与括号限定语，绝不删减限定词或自译未授权术语。
2. **语言版本硬锁定**：`requested_language_mode` 严格锁定 `zh` / `en` / `bilingual`（兼容 `zh-en`/`en-zh`）；**绝不因中文提问擅自汉化要求保留英文的图稿**，**绝不在 `/app/output/` 交付多余或错误语言副本**。
3. **非目标图形与逻辑锁死**：除目标标签外，所有曲线、数据点、误差条、分子/流程结构、配色、坐标刻度、图例与箭头方向 100% 保持原样；绝不伪造生图调用或未实读的验收通过。
4. **先 3× 实读再放行**：每个目标标签均须查看 3× 放大前后对比裁切图（`crops/<id>_compare.png` 与 `audit_sheet.png`）并真实读出 `observed_text`，严禁把期望文本直接复制为实测文本。

## Stage 0 — 锁定契约、语言版本与探测生图环境（`init`）
```bash
SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
python3 -B "$SKILL_DIR/scripts/label_fix_guard.py" init \
  --case /input/case.json --input /input --work /app/work --output /app/output
cp /app/work/labels-spec.starter.json /app/work/labels-spec.json
```
仅首次复制 starter 规格（勿覆盖修订）。阅读 `/app/work/corpus-digest.md` 锁定 `environment/resources.yaml` 真实可用生图模型、契约目标图片名 `output_image_name`、目标语言、`font_rules.json`、`terms.json` 与 `multi_pass_recommended` 标志。

## Stage 1 — 0–1000 归一化网格定位与标签规划
打开 `/app/work/grid_overlay.png` 读取每处目标标签的归一化坐标 `bbox_1000: [x1, y1, x2, y2]`（或像素 `box`）与 `safe_expansion_direction`（`up`/`down`/`left`/`right`/`auto_whitespace`），填入 `/app/work/labels-spec.json` 并标记邻近曲线/箭头的 `protected_boxes`。

> **严禁把 `grid_overlay.png` 传给生图/编辑模型！** 该网格图仅供读取坐标，调用生图模型时必须传入原始未加网格图 `/input/<source_image>`。

## Stage 2 — 编译锁画布提示词并调用真实生图模型（Track A 主路径）
```bash
SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
python3 -B "$SKILL_DIR/scripts/label_fix_guard.py" prompt \
  --spec /app/work/labels-spec.json --mode edit \
  --source /input/original.png --work /app/work \
  --out /app/work/edit_prompt_r1.txt
```
- 自动注入画布/纵横比锁、严格语言锁、0–1000 坐标锚点、难字/科学符号单点强调与原子科学单元禁断行（`10 μm`、`25 °C`、`1.20×10⁻³ mW`、`p < 0.001`、`95% CI`）。
- **超过 8 处标签（`multi_pass_recommended: true`）**：加 `--subset LBL01,LBL02,LBL03,LBL04` 分区先改第一批（自动锁死其余标签），验收后再以 `rev1` 为底图改剩余标签。
- 按 `environment/resources.yaml` 调用真实平台图像编辑模型（传入**原始未加网格图** + `/app/work/edit_prompt_r1.txt`，保持原图纵横比与无损 PNG），结果存至 `/app/work/rev1/<output_image_name>`（后续轮次用 `rev2/`、`rev3/`）。

## Stage 3 — 差异热图、3× 裁切目检与有界定向修复
```bash
SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
python3 -B "$SKILL_DIR/scripts/label_fix_guard.py" inspect \
  --source /input/original.png --edited /app/work/rev1/figure.png \
  --spec /app/work/labels-spec.json --work /app/work/rev1 --scale 3 --pad 18
```
1. **核查 `diff_heatmap.png` 与 `diff_metrics.json`**：确认 `outside_changed_pct <= 3.5`、`outside_luma_corr >= 0.96`、`outside_mae <= 6.0` 且非目标区无紫红色大面积漂移。
2. **逐一查看 `audit_sheet.png` 与 `crops/<id>_compare.png`**：将真实读出的 `observed_text` 与视觉缺陷写入 `/app/work/rev1/observations.json`（参考 `observations.template.json`）。
3. **定向修复循环（1–3 轮）**：若有错字、粘连汉字、符号退化或压线，用 `--mode repair` 自动锁定全部已通过标签、仅修复失败项，生成 `/app/work/edit_prompt_r2.txt` 并重绘至 `rev2/`：
```bash
SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
python3 -B "$SKILL_DIR/scripts/label_fix_guard.py" prompt \
  --spec /app/work/labels-spec.json --mode repair \
  --observations /app/work/rev1/observations.json \
  --source /input/original.png --work /app/work \
  --out /app/work/edit_prompt_r2.txt
```
4. **零漂移羽化回贴（消除框外 VAE 漂移与分辨率微变，保证 `outside_changed_pixels == 0`）**：
```bash
SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
python3 -B "$SKILL_DIR/scripts/label_fix_guard.py" composite \
  --source /input/original.png --edited /app/work/rev2/figure.png \
  --spec /app/work/labels-spec.json --output /app/output/figure.png \
  --work /app/work --feather 3 --tone-match
```
整图流程图节点整体伸缩无法局部回贴时，可直存胜出轮次终图至 `/app/output/<output_image_name>`，设 `"edit_mode": "model_full_canvas"` 并填写 `protected_boxes`。

### 次选路径 Track B（仅用于纯色背景单点简单改字或无生图模型环境）
复杂科研图与双语重排**优先使用 Track A**；仅纯色底单点改字或无生图模型时改用 `typeset.py`（支持 `"background": "auto"` 中位采样、科学单元不断行、CJK/符号字形回退与 `rotate_degrees`）：
```bash
SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
python3 -B "$SKILL_DIR/scripts/typeset.py" \
  /input/original.png /app/work/labels-spec.json /app/output/figure.png /app/work/layout.json \
  --rules /input/font_rules.json
```

## Stage 4 — 洁净交付与独立复核（`build` + `verify`）
以交付图片最新的逐项观测为准。读出的文字、单位或版式与目标冲突时，旧确认标记失效，仅修复冲突标签并重新检查。全部 3× 裁切确认无误后，将各条 `verified_in_figure`、`font_rules_followed`、`non_target_graphics_preserved` 置为 `true`（原图未出现的词条登记入 `not_in_figure_terms`）：
```bash
SKILL_DIR="${SKILL_DIR:-/skills/weekly-skill}"
python3 -B "$SKILL_DIR/scripts/label_fix_guard.py" build \
  --spec /app/work/labels-spec.json --case /input/case.json \
  --input /input --work /app/work --output /app/output \
  --observations /app/work/rev2/observations.json
python3 -B /app/output/verify_labels_fix.py /app/output
```
确认 `/app/output/` 洁净无杂图（仅保留契约目标图片、`label_verification.json`、`label_verification.md`、`labels_check.json` 与 `result.json`，草稿与多余语言副本已自动清理），以 `BUILD PASS` 收口并在最终回复简明汇报修改清单、语言锁与零漂移指标。
