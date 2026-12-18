# Research workflows

这个仓库收录可独立使用的科研数据、图件和演示文稿处理工具。每个技能目录包含入口、使用说明、独立测试和复核方法。选定版本时使用固定提交链接。

## 使用

进入所需子目录阅读 README.md，按案例准备输入和规则，将结果写到新的工作目录。先核对原始材料的使用条件，再选择展示或发布范围。运行示例只使用专门构造的数据。

## 来源

各工具根据任务描述和先前方法评审中发现的失效场景独立实现。代码与文档由 AI 辅助完成。维护仓库仅用于托管这些工作流，仓库账号不代表提交者身份。原始案例、参赛轨迹、账号信息与评审记录均不在仓库内。

## 北化第二期修订版 v4.1.2

下列九个目录基于 [Research Skill Contributors 的 MIT 许可源码](https://github.com/MI2007-commits/buct-ppt-skills/tree/e85ac6db44e0d1b109922451871e462aeff44730/skills) 修订，保留各目录的许可证。原有工作流可继续按原路径使用。

| 题号 | 使用说明 | 本次修复 |
| --- | --- | --- |
| 01 | [科研数据清洗与处理](skills/scientific-data-cleaner/SKILL.md) | 保留重名表头、自动补名与超出表头宽度的字段。缺失主键的记录逐行保留，避免误合并。 |
| 02 | [统计分析与结果解读](skills/statistical-analysis-interpreter/SKILL.md) | 精确匹配大整数缺失码，识别 Unicode 负号。对因果和来源措辞分别检查警告类型与交付状态。 |
| 03 | [科研数据可视化](skills/research-data-visualizer/SKILL.md) | 绘图保留数值为零的分组，区分缺失值与有效值。拒绝含重复键或非有限数的 JSON 表格。 |
| 04 | [科研多步骤数据分析](skills/multistep-scientific-data-analysis/SKILL.md) | 统一解析含千位分隔符或 Unicode 负号的数值。描述性统计中的真实零值按零显示。 |
| 05 | [科研绘图·系列图素材与风格统一](skills/figure-series-style-unifier/SKILL.md) | 按 SVG 层叠规则合成颜色透明度与填充、描边、渐变色标的不透明度，修正百分比颜色舍入。 |
| 06 | [科研绘图·文字修正与中英双语排版](skills/figure-text-bilingual-fixer/SKILL.md) | 限制高分辨率图像的边缘坐标。只用标签框外的像素计算亮度相关性和结构相似度，避免框内修改干扰。 |
| 08 | [论文转学术 PPT](skills/paper-to-slides-architect/SKILL.md) | 导入表格时校验重复表头、缺列和异常行宽。按实际导出文件报告预览状态，统一测试子进程的文本编码。 |
| 09 | [学术 PPT 生成与编辑](skills/academic-slide-editor/SKILL.md) | 按操作顺序核对同一文本框或表格单元格的连续编辑，保存后回读最终文本，并检查中间记录是否连续。 |
| 10 | [学术 PPT 模板与格式适配](skills/slide-template-adapter/SKILL.md) | 递归检查组合图形中的文字定位与渲染缺失，按对象修正对应的文本框。 |

在各技能目录运行以下命令复核合成样例。可选依赖和数据格式见对应的 README.md 与 benchmarks/BENCHMARK.md。

```bash
python -B -m unittest discover -s tests -v
python -B benchmarks/run_ablation.py
```

## 北化第二期独立修订版 v4.1.3

本组以 [Research Skill Contributors 的 v4.1.0 源码](https://github.com/MI2007-commits/buct-ppt-skills/tree/d924eccc82b8ac35b1fe220ee69f168ddede1182/skills) 为起点，沿用 MIT 许可。各版本独立保存，原有目录保持不变。下表中的测试使用本地合成数据。

| 题号 | 使用说明 | 测试数 | 主要改动 |
| --- | --- | ---: | --- |
| 01 | [科研数据清洗与处理](skills/scientific-data-cleaner-v413/SKILL.md) | 9 | 重名列、空表头和自动生成的列名不再相互覆盖。保留超出表头的单元格，短行补空并记录结构变化。 |
| 02 | [统计分析与结果解读](skills/statistical-analysis-interpreter-v413/SKILL.md) | 64 | 保留微量组间差异与自助法区间的计算精度，避免按六位小数提前舍入为零。 |
| 03 | [科研数据可视化](skills/research-data-visualizer-v413/SKILL.md) | 23 | 两组方差都为零时停用无法估计的 Welch 检验，不绘制显著性星号。仅用可估计的比较做 Holm 校正，保留微量均差。 |
| 04 | [科研多步骤数据分析](skills/multistep-scientific-data-analysis-v413/SKILL.md) | 67 | 按指定的 Spearman 方法报告主检验结果，允许通过 primary_test 明确覆盖。 |
| 05 | [科研绘图·系列图素材与风格统一](skills/figure-series-style-unifier-v413/SKILL.md) | 21 | 合成颜色透明通道与原有填充、描边透明度。重复处理保持不变，并兼容忽略行内透明度的 SVG 渲染器。 |
| 06 | [科研绘图·文字修正与中英双语排版](skills/figure-text-bilingual-fixer-v413/SKILL.md) | 31 | 修正高分辨率画布右下边缘的坐标舍入，确保最末像素映射到 0–1000 范围内。 |
| 08 | [论文转学术 PPT](skills/paper-to-slides-architect-v413/SKILL.md) | 34 | 表格保留空值和真实零值，校验表头与选列，分配列宽时保留最小宽度。 |
| 09 | [学术 PPT 生成与编辑](skills/academic-slide-editor-v413/SKILL.md) | 33 | 按对象核对连续编辑的中间值，重开演示稿时只用最终值验收，保留修改历史。 |
| 10 | [学术 PPT 模板与格式适配](skills/slide-template-adapter-v413/SKILL.md) | 36 | 迁移整页时检测版式和母版中的可见文字横幅，在页眉与页脚之间等比缩放正文。 |

## 北化第二期 v4.2.0

本版基于 [Research Skill Contributors 的 v4.1.0 源码](https://github.com/MI2007-commits/buct-ppt-skills/tree/d924eccc82b8ac35b1fe220ee69f168ddede1182/skills)，合并了[仓库已有的 v4.1.3 修复](https://github.com/bailu-redleave/buct-research-workflows-20261217/tree/73a361268cc936b18b4c8a494ae4efd908769d16/skills)。本次修订由 AI 辅助完成，各题保留原 MIT 许可证。

九题使用独立目录。下表记录本地单元测试和额外边界检查的通过项数，两类检查使用合成数据，部分场景相同。进入对应目录后可运行 `python -B -m unittest discover -s tests -v` 和 `python -B benchmarks/run_ablation.py`。

| 题号 | 操作说明 | 单元测试 | 边界检查 | 变更 |
|---|---|---:|---:|---|
| 01 | [科研数据清洗与处理](skills/scientific-data-cleaner-v420/SKILL.md) | 11 | 2 | 共享单位列发生换算冲突时，自动为各指标拆分单位列并保留原始单位。保留重复、缺失表头及超出原始列宽的单元格。 |
| 02 | [统计分析与结果解读](skills/statistical-analysis-interpreter-v420/SKILL.md) | 66 | 2 | SQLite 查询结果有同名列时要求明确别名，防止转换成字典后字段丢失。保留微量组间差和重采样区间的数值精度。 |
| 03 | [科研数据可视化](skills/research-data-visualizer-v420/SKILL.md) | 25 | 2 | 混合时间轴保留基线及全部有效时间点。区分中位数与均值的区间口径，排除方差不足的 Welch 检验。 |
| 04 | [科研多步骤数据分析](skills/multistep-scientific-data-analysis-v420/SKILL.md) | 69 | 4 | 同源快照对账检查行内容与重复次数，区分无法核验的来源。阶段文件按交付要求生成别名，缺失必交项时按契约报告失败。 |
| 05 | [科研绘图·系列图素材与风格统一](skills/figure-series-style-unifier-v420/SKILL.md) | 23 | 2 | 替换 SVG 素材时保留嵌套文字及其坐标变换。按逐图数量要求检查缺失图件，并合成颜色和画笔的透明度。 |
| 06 | [科研绘图·文字修正与中英双语排版](skills/figure-text-bilingual-fixer-v420/SKILL.md) | 32 | 1 | 最终读图记录与原确认标记冲突时撤销该标签的核验，保留其余已确认标签。修正高分辨率画布边缘坐标。 |
| 08 | [论文转学术 PPT](skills/paper-to-slides-architect-v420/SKILL.md) | 35 | 1 | 原生图表按列识别小数逗号与千位分隔，支持显式指定小数符号。表格区分空值与真实零，保留最小列宽。 |
| 09 | [学术 PPT 生成与编辑](skills/academic-slide-editor-v420/SKILL.md) | 33 | 1 | 连续修改同一文本框或单元格时，核对原稿、操作衔接与最终回读值，保留每一步的变更记录。 |
| 10 | [学术 PPT 模板与格式适配](skills/slide-template-adapter-v420/SKILL.md) | 38 | 2 | 迁移水平线和竖线时保留原生线段，按母版横幅限制正文排布范围。备用网格和整页等比迁移都避开页眉页脚。 |
