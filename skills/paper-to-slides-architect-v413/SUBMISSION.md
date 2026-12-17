# 论文转学术 PPT 引擎（`paper-to-slides-architect` v4.1.3）

## 好任务
将长篇学术论文（PDF/Markdown/DOCX）、定量数据表（CSV/TSV）与实验原图转化为面向指定听众、页数和汇报时长的可编辑学术 PPT，是科研组会、学术会议与答辩中的高频刚需。通用 Agent 常出现文字墙堆砌、数值/单位/置信区间串写、破坏母版样式、讲稿照念要点以及因软告警阻断交付等问题。本 Skill 提供「全量盘点 → 循证编排 → 非阻断渲染与几何审计 → 独立验真」的端到端确定性流水线。

## 好作品
本 Skill 采用 `init → build + verify` 闭环（入口 [SKILL.md](SKILL.md)，完整字段与规则见 [references/domain-rules.md](references/domain-rules.md)），v4.1.3 在久经验证的精简稳定架构上完成四项精准升级：
1. **全量盘点与契约自动对齐（`init`）**：解析 `/input/` 论文、数据表、原图与 `.pptx` 模板，自动发现 PDF 嵌入图 `rect_pt` 与邻近图注，自动识别 `output_contract` / `task.md` 要求的 `.pptx` 输出文件名并预填 `deck-spec.starter.json`。
2. **母版隔离与非阻断高信噪比构建（`build`）**：逐页隔离 KPI 卡片、媒体、页脚与讲稿异常防止整册退化；支持顶部 `kpi_cards`、左右双栏 `media_side`、比例归一化原生表格、内嵌工作簿 CSV 图表、等比锁定原图/`pdf_crop`、结构化讲稿与 `usable_seconds` 控时；只要 PPTX 可打开且满足契约，`result.json["status"]` 始终保持 `"completed"`。
3. **非阻断 CI 区间与讲稿一致性审计**：自动识别倒置区间、跨锚点拼接区间、置信水平错配以及讲稿与正文/原文 `±` 误差冲突，输出至 `warnings[]` 与 `claim-source-map.json["ci_notes_warnings"]`，绝不阻断交付或降级为 `partial`。
4. **PyMuPDF 渲染后 PDF 几何审计 + 安全 `fixfit`**：当容器具备 LibreOffice 与 PyMuPDF 时，实测渲染 PDF 每页的真实文本块与前景图外框，检出文本-文本重叠、文本-图像重叠、页边界裁切与拥挤溢出，将结构化指标写入 `page-audit.json["pages"][i]["pdf_geometry"]` 与 `pdf_geometry_summary`；无 LibreOffice/PyMuPDF 时优雅降级为空操作。

## 好效果

表格保留空值和真实零值，校验表头与选列，分配列宽时保留最小宽度。

本地合成用例对比（v4.1.0 与本修订版）

PPTX 保存后重开，确认 0 与空值不同，列名错误和重复能够报错。

回归用例为 `test_csv_table_preserves_blanks_and_rejects_ambiguous_columns`。在本目录执行 `python -B -m unittest discover -s tests -v` 可复核。以上仅为本地验证，平台固定案例由组织方独立评测。
