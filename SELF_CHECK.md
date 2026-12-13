# 第 3 题 · 自检说明

官方 ID：`challenge-83d4f050`；工作单：`biological_mechanism_pathway`。自包含入口 `src/reproduce.py`，核心 `scripts/core.py`，共享模块 `scripts/common.py`。

## 基础自检（可执行）

```bash
cd q03_biological_mechanism_pathway
python -B scripts/selftest.py
python -B -c "import ast,pathlib; [ast.parse(p.read_text(encoding='utf-8'), filename=str(p)) for p in pathlib.Path('scripts').glob('*.py')]; print('syntax OK')"
python ../tools/preflight.py .
python ../tools/isolated_test.py q03_biological_mechanism_pathway
python ../tools/check_decoupling.py .
```

可用 `ZZU_SELFTEST_TMP` 指定可写临时目录；测试自动清理，不保留运行产物。

### 合成语义回归

- 激活、抑制、结合和 `KINASD 被 KINASA 抑制`：验证被动句实际 source=KINASA、target=KINASD。
- 一条明确否定句必须进入 `rejected_negated_statements`，不能画成抑制。
- T-bar 在目标端且与水平连线垂直；结合线无 `marker-end`。
- KINASB 在后文第二次出现时仍能抽取“位于细胞质”，防止只查首次出现的漏抽。
- 额外验证“蛋白 A 抑制蛋白 B”的空格编号；零边时 `self_check.ok` 不得为真。
- 每条边证据完整引用源句；XML 可解析，区室/实体写入 manifest，布局审计通过。
- 正式入口子进程、动态契约缺字段和 PNG/PDF 文件签名自动验证。

2026-12-13 本地结果：`Q03 PASS`，4 条合成边、1 条否定排除、被动方向、T-bar、后文区室和 2 个预览通过。非官方案例或评分。

## 人工复核清单

- 逐条核对基因/蛋白/复合物命名、相互作用方向、结合无方向及反馈环。
- 核对 `locations` 的原文是否确实支持区室；“位置未注明”不得被解读为胞质。
- 检查图例、线型、端点、跨膜节点和实际图元一致；在 SVG 编辑器中修改标签并重导出。
- 检查近似预览与 SVG 差异、字体和实际视觉遮挡。

## 页面信息缺失项（未编造）

- 固定案例生物材料、指定物种与权威命名/ID 词表。
- 原图编辑对象、目标导出参数、`output_contract` 具体字段。
- 金标准/白板与官方测评结果。

## 假设与边界

- 不内置具体基因；实体类型由原词和后缀辅助识别，不声称完成权威消歧。
- 抑制=T-bar、激活=箭头、结合=无方向线、调控/修饰和转位用不同虚线。
- 仅解析明确局部否定和常见被/by 被动；长距离否定、共指、条件机制仍需人工/Harness。
- 区室仅来自明确文本或跨膜原词，不根据常识补定位。
- Office 原位编辑、跨 `tspan` 替换、字体嵌入与期刊色彩不在已验证范围。

本自检不声称任何固定分数。
