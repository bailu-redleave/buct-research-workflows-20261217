# 科研绘图·文字修正与中英双语排版（v4.1.3）

## 好任务

科研图片中的拼写错字、科学符号/单位失真、短标签改长标签以及中文/英文/中英双语排版，极易在直接调用生图模型时产生非目标区 VAE 漂移、语言串改、汉字笔画粘连或科学单位断行。本 Skill 在保持轻量三脚本与非阻断收敛的基础上，建立面向平台图像编辑模型的确定性提示词/修复编译与 3× 放大逐标签闭环核验，兼顾复杂科研图高质量改字与非目标图形零破坏。

## 好作品

以 [SKILL.md](SKILL.md) 为入口，由 `scripts/label_fix_guard.py`、`scripts/typeset.py` 与 `scripts/core_guardrails.py` 协同实现：
1. **0–1000 归一化定位与确定性提示词编译（`init` + `prompt`）**：自动生成仅供读坐标的 0–1000 网格参考图 `grid_overlay.png`；`prompt --mode edit` 编译含画布/纵横比锁、严格语言锁、0–1000 坐标与安全扩展方向、难字/科学符号单点强调及原子科学单元禁断行的提示词（>8 标签自动提示 `--subset` 分批）；`prompt --mode repair` 读取 `observations.json`，锁定全部已通过标签并仅定向修复失败项。
2. **量化差异热图、3× 放大逐标签裁切与零漂移回贴（`inspect` + `composite`）**：输出 `diff_heatmap.png`、`diff_metrics.json`（`outside_changed_pixels`/`pct`/`luma_corr`/`mae`/`ssim`）、3× 放大 `audit_sheet.png` 及逐条 `crops/<id>_compare.png` 供真实读字；`composite` / `guard-composite` 数学保证 `outside_changed_pixels == 0`。
3. **次选确定性排版与洁净交付（`typeset.py` + `build`）**：保留不可拆分科学单元换行（`1.20×10⁻³ mW`、`5.0 × 10⁻³ mol L⁻¹`、`p < 0.001`、`95% CI`）、中位底色采样与 CJK/符号字形回退作为纯色单点次选；`build` 自动清理 `/app/output/` 临时草稿与错误语言副本，交付精确契约目标图片、`label_verification.json`、`label_verification.md`、`labels_check.json`、`verify_labels_fix.py` 与 `result.json`。

## 好效果

修正高分辨率画布右下边缘的坐标舍入，确保最末像素映射到 0–1000 范围内。

本地合成用例对比（v4.1.0 与本修订版）

4096×3072、6000×4000 和 8000×8000 的右下末像素，归一化由 [1000,1000,1001,1001] 修正为 [999,999,1000,1000]，逆转换均在画布内。

回归用例为 `test_normalized_boxes_stay_inside_last_grid_cell`。在本目录执行 `python -B -m unittest discover -s tests -v` 可复核。以上仅为本地验证，平台固定案例由组织方独立评测。
