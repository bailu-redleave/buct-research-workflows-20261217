---
name: slide-template-adapter
description: Native academic PPTX template migration and template-based deck builder supporting 4:3/16:9 and narrow-canvas slot pull-in, automatic top/bottom banner reservation, native charts with embedded workbooks, merged tables, cropped images, grouped shapes, hyperlinks, speaker notes, zero-config slides:[] auto-migration, fresh paper-to-template creation, before/after diff, and PyMuPDF post-render PDF geometry audit.
license: MIT
metadata:
  version: "4.2.0"
  compatibility: "Python 3.9+ with python-pptx, Pillow (optional PyMuPDF / LibreOffice)"
---

# 学术演示稿模板适配引擎（Slide Template Adapter v4.2.0）

> 预算护栏：**64 请求 / 900 秒 / 16,384 tokens**。采用 **模板与原稿盘点 (`init`) → 选定模式编排映射 (`deck-spec.json`) → 原生构建、回读验真与 PDF 几何审计 (`build`)** 三步闭环；完整字段字典与进阶规则见 [references/domain-rules.md](./references/domain-rules.md)。

## 核心原则
1. **严格继承目标母版与主题 XML**：所有页面基于目标 `template.pptx` 的真实母版、主题色板与版式创建，绝不修改目标模板的母版/版式/主题 XML（保存后逐件 canonical XML 校验 `template_parts_changed == []`）。
2. **窄画布越界自动收进 + 上下横幅自动避让**：模板改过页幅（4:3 ↔ 16:9 或竖版窄画布）或母版/版式上下沿存在固定横幅时，引擎仅在新建页面局部按越界方向成组收进占位框并为横幅预留实测空间，保证图片与对象零出界、零横幅遮挡，同时保持原母版 XML 与显式比例框不变。
3. **100% 原生对象与讲稿保真**：完整保留原稿中的原生图表及内嵌 Excel 工作簿、合并单元格表格、图片等比与裁剪参数、组合图形、超链接与全部演讲者备注。
4. **双模式非阻断交付**：无论整册迁入（模式 A）还是基于论文与数据套模板新建（模式 B），只要成稿可打开、回读通过且满足 `output_contract`，`result.json["status"]` 始终输出 `"completed"`，所有软提示透明写入 `warnings[]`。

## 第 1 步：盘点目标模板、原稿与材料（`init`）

```bash
S=/skills/weekly-skill/scripts/ppt_engine.py
python3 -B "$S" init --case /input/case.json --input /input --work /app/work --output /app/output
cp /app/work/deck-spec.starter.json /app/work/deck-spec.json
```

阅读 `/app/work/corpus-digest.md` 与 `/app/work/pptx-inventory.json`：
- 目标模板：`masters[].layouts[].placeholders` 列出每个版式的索引、`name`、占位符 `idx` 与边界坐标（注意区分模板版式与可替换的示例页）；
- 源稿：`slides[].objects[].id` 列出每页对象的整数 `shape_id`、类型与原文内容。

## 第 2 步：编排 `deck-spec.json`（双模式任选其一）

### 模式 A：将已有源稿迁入目标模板（`starting_deck_rel` + `template_rel`）

#### A1. 零配置整册自动迁移（推荐首选，`slides: []`）
按原顺序全册迁入目标模板，引擎自动为每页匹配最合适版式、自动对齐页数、自动执行窄画布越界收进与横幅避让，并完整迁移所有原生对象与讲稿：

```json
{
  "case_id": "ADAPT_01",
  "mode": "from_template",
  "starting_deck_rel": "starting.pptx",
  "template_rel": "template.pptx",
  "output_pptx_name": "adapted_deck.pptx",
  "slides": [],
  "contract_fields": {}
}
```

#### A2. 显式版式与槽位映射 / 整页等比迁移
需要指定版式、重排页序或精细指定左右双栏/自定义坐标框时，按成稿顺序列出每个 `source_slide` 一次（完整示例见 [assets/deck-spec-template.json](./assets/deck-spec-template.json)）：

```json
{
  "source_slide": 1,
  "master_index": 0,
  "layout_index": 3,
  "layout_name": "Two Content",
  "slots": [
    {"shape_id": 3, "idx": 1},
    {"shape_id": 4, "box": [0.52, 0.24, 0.42, 0.60]}
  ]
}
```

- `source_slide` 从 1 起，`master_index`/`layout_index` 从 0 起；自由文本框标题可用 `title_shape_id` 指定；
- `idx` 指向目标占位符。空间不足时可指定 `box: [left, top, width, height]`，避开固定横幅。自动网格预留上下横幅，未显式分配槽位的连接线页采用整页等比映射，保留端点和原生线条。
- 若工单明确要求保持源页全部元素的相对坐标比例，设 `"mode": "adapt_existing"`（按整页等比居中缩放，可配 `"layout_map": {"1": 0}`）。

### 模式 B：基于论文/数据直接套模板新建（省略 `starting_deck_rel`）

当输入不含源稿、要求依据论文、CSV 数据和实验原图套用目标模板新建演示稿时，设置 `"mode": "from_template"` 与 `"template_rel": "template.pptx"`（省略 `starting_deck_rel`），逐页编写 `slide_number`、`layout_index`、`narrative_role`、`title`、`bullets`、`speaker_notes`、`source_anchors` 及可选 `table` / `chart` / `image_rel` / `pdf_crop`：

```json
{
  "case_id": "FRESH_TPL_01",
  "mode": "from_template",
  "template_rel": "conference_template.pptx",
  "slide_count_target": 2,
  "slides": [
    {
      "slide_number": 1,
      "layout_index": 1,
      "narrative_role": "findings",
      "title": "复核后的新方法产率提升至 85%",
      "bullets": ["实验组产率达 85%，较基线显著提高。"],
      "table": {"source_rel": "chart.csv", "columns": ["Method", "Rate"]},
      "speaker_notes": "说明实验条件与基线对照口径。",
      "source_anchors": [{"source_rel": "source.md", "locator": "Update", "quote": "New yield 85%."}]
    }
  ]
}
```

模板原生页脚与页码将完整保留，且同样自动享受窄画布收进与横幅避让保护。

## 第 3 步：构建、视觉对比与 PyMuPDF 几何验收（`build`）

```bash
S=/skills/weekly-skill/scripts/ppt_engine.py
python3 -B "$S" build --spec /app/work/deck-spec.json --index /app/work/material-index.json \
  --case /input/case.json --input /input --work /app/work --output /app/output
python3 -B /app/output/verify_pptx_deck.py /app/output /input
```

1. **模板适配台账**：检查 `template-adaptation-audit.json`（确认 `template_xml_changed == []`、`aspect_ratio_adapted`、`pages_by_source` 与 `pdf_geometry_summary`）以及 `slide-diff-ledger.json`（核查 `inherited_slot_emu`、`slot_emu`、`actual_emu` 与全部 `reopened_verified: true`）。
2. **前后对比与联图目检**：打开 `/app/work/before_after_diff.png`（模式 A 源页/成稿同屏对比）与 `/app/output/deck_contact_sheet.png`，核查断词、图例、合并表头、图片裁切与页眉页脚。
3. **PyMuPDF PDF 几何审计与文本回读**：具备 LibreOffice 与 PyMuPDF 时，自动检查渲染 PDF 页面的文本-文本重叠、文本-图像重叠、页边界裁切与拥挤溢出，写入 `page-audit.json` 与 `template-adaptation-audit.json`；模式 A 若检出长文本裁切会自动执行局部 `refit` 并在改善时保留。

## `output_contract` 交付核对清单
- [ ] **输出文件名**：`/app/output/` 中的 `.pptx`（及要求的 `.pdf`）与 `output_contract` / `task.md` 指定文件名完全一致。
- [ ] **契约字段与状态**：检查 `result.json` 含全部必需字段、`status == "completed"`、`master_inherited`、`aspect_ratio_adapted` 与自定义 `contract_fields`。
- [ ] **完整性验真**：确认 `template-adaptation-audit.json`、`slide-diff-ledger.json`、`page-audit.json`、`speaker-notes.md` 与 `delivery-hashes.json` 齐全，且 `verify_pptx_deck.py` 返回 `VERIFY PASS`。
