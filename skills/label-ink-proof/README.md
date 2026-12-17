# 按原图坐标修订科研图标签并核对双语字形

依据审定的标签对照表修正图片中的拼写、单位或科学符号，按指定中英顺序排版，核查文字可见性及非目标区域。

## 环境

Python 3.9 或更新版本。使用 Pillow 10 或以上，建议安装 fonttools 4 以读取字体编码表。可运行 python3 -m pip install "Pillow>=10" "fonttools>=4"。英文测试需 DejaVu Sans、Arial 或同类可发现字体，中文建议 Noto Sans CJK SC 或用户提供的已授权字体。实际图像模型由运行环境提供，调用前核实权限和可用工具。

## 复现一个小案例

在空目录里放入 input/panel.png，教学用图宽 600、高 220 像素。图中首个框只包含待改的旧文字，背景白色。把下列示例存为 plan.json。

```json
{"source":"panel.png","language":"en","labels":[{"id":"legend","box":[12,12,380,110],"en":"Signal (mV)","source":"legend row 2"}],"protected":[[400,0,600,220]],"editable":true}
```

执行 `python3 -B scripts/run.py build input plan.json practice`。示例预期在 figure.png 中看见 Signal (mV)，labels_check.json 中仅一条英文记录，audit.json 的 outside_changed_pixels 为 0。也可直接运行测试，用例会自行生成全部素材。

## 通用操作

在本项目子目录执行命令。Windows 可将 python3 改为 python。

```bash
python3 -B scripts/run.py --help
python3 -B scripts/run.py init local-plan.json
python3 -B -m unittest discover -s tests -v
```

init 创建的是可改写的接口样例。把文件名、字段名、方向、单位和约束替换为自己的真实任务。用 `python3 -B scripts/run.py build INPUT PLAN.json NEW_DIR` 构建。输入路径相对 INPUT，输出目录必须尚不存在。用 `python3 -B scripts/run.py verify NEW_DIR` 比对产物与清单。构建失败请查看 failure.json 并指定新目录重试。序列化为 UTF-8，保留原始记录和配置。打开外部 CSV 时把单元格按文本导入，避免表格软件自动解释公式、日期或前导零。

scripts/delivery.py 用于有 case.json 的受约束任务。scan 列出实际材料和原始字段约定，check 验证候选结果及指定文件。对一般本地练习不要求另造 case.json。

## 版本与来源

吸收了过往图中文字核查中对漏行、共享缩写和框外变动的经验。字形测量、文字规划、差分和用例由本项目独立实现，未附带字体或历史作品。

本项目按任务说明独立编写，使用人工确定的边界条件、AI 辅助编程和本地复测。样例为专门构造的公开教学数据，不包含正式测试答案。来源数据、模板、原图及字体权利归各自权利人。请核准材料许可后使用。
