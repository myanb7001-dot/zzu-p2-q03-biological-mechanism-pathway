# 第 3 题 · 自检说明

官方 ID：`challenge-83d4f050`；工作单：`biological_mechanism_pathway`。自包含入口 `src/reproduce.py`，核心 `scripts/core.py`，共享模块 `scripts/common.py`。以下均为合成回归，不是官方案例、白板或评分。

## 可执行检查

```bash
cd q03_biological_mechanism_pathway
python -B scripts/selftest.py
python -B -c "import ast,pathlib; [ast.parse(p.read_text(encoding='utf-8'), filename=str(p)) for p in pathlib.Path('scripts').glob('*.py')]; print('syntax OK')"
python ../tools/preflight.py .
python ../tools/isolated_test.py q03_biological_mechanism_pathway
python ../tools/check_decoupling.py .
```

可用 `ZZU_SELFTEST_TMP` 指定可写临时目录；测试自动清理，不保留合成运行产物，不修改公共 tools。

## 合成语义与科学完整性回归

### 旧语义缺陷

- 同一材料分别抽取激活、抑制、结合、磷酸化、泛素化、转录、募集和转位，不再把修饰/转录并入 `regulation`。
- 磷酸化/泛素化验证 `modifier == source`、`modified_target == target`；`AMBA 与 AMBB 的磷酸化` 必须进入未解析项，不能捏造 AMBA 为修饰者。
- `KINASD 被 KINASA 抑制` 验证被动句实际 source=KINASA、target=KINASD；明确否定进入 `rejected_negated_statements`，不能画成抑制。
- T-bar 位于目标端且与水平线垂直；结合线无 `marker-end`；P/Ub 徽章位于修饰目标侧。图例与图面调用相同 glyph 函数。
- 验证带空格实体和后文第二次出现的区室定位；每条边完整引用源句并回查该句确在实际材料中。

### 分支、反馈和跨膜

- 构造 KINASA 一分二支路及有向反馈环，要求 `topology.branches`、`cycles`、`feedback_edge_ids` 非空且引用真实边。
- 反馈边经右侧通道路由；长跨区直线的未绕行计数必须为零。结合边不参与有向环判断。
- `跨膜受体 TMR` 的节点矩形必须同时越过膜带上、下边界；manifest 和 SVG 的 `visual_straddles_membrane`/`data-straddles-membrane` 必须与几何一致。无法实现时检查失败并报告，不能只写 straddle 注释。

### 数据与图例

- 有明确 CSV 的用例包含 `entity, expression (TPM), p_value, time, time_unit`，验证表达量→节点填充、显著性→边框宽度、时间点→非跨膜节点大小。
- 逐条检查字段、原值/数值、单位、来源、行定位、引用和视觉值；回读 SVG 核对实际填充、线宽、尺寸与图例通道，`data_encoding.audit.ok` 必须为真。
- `NA` 和非法时间不得编码；未精确匹配的实体不得映射。测量表不得再作为机制散文产生关系。
- 无数值表用例必须**不含** `data_encoding`，且固定样式图例不能冒充定量映射。

### 标签、编辑和交付

- 节点和边标签进行碰撞规避；无法安全放置的边标签省略显示但保留完整 trigger 和证据，长标签省略必须报告。
- 输入 SVG 的 `OLDLABEL` 替换为长标签后另存并再导出；原件字节不变，编辑命中数为 1。
- 正式入口子进程验证动态契约缺字段留空、`case_id`、XML 可解析、科学完整性 `self_check.ok`、PNG/PDF 文件签名。

## 2026-12-14 本地实际结果

- `Q03 PASS`：7 条单元语义边、1 条否定排除；修饰端点、歧义不猜、募集/转录/转位、分支反馈、真实跨膜、显式数据编码、无数据不编码、源文件保留编辑均通过。
- 两个正式入口合成用例均通过动态契约、科学完整性、布局和预览签名检查。
- `syntax OK`；`preflight: PASS (1/1)`；`isolated_test: 1/1 passed`；`check_decoupling: PASS (0 hits)`。
- 本地可用运行环境没有 CairoSVG，本次预览由 PIL 生成并明确标为近似；SVG 仍为真实可编辑 XML，PDF 为栅格内嵌而非声称的矢量 PDF。

这些结果只说明上述合成断言实际通过，不推导固定案例表现或任何分数。

## 人工复核清单

- 逐条核对基因/蛋白/复合物命名、上下游方向、修饰者/底物、位点及证据；未解析关系必须回到原文判断。
- 核对 `locations` 原文是否支持区室；“位置未注明”不得解释为胞质，跨膜几何不等于实验证明。
- 检查分支/反馈是否生物学上成立；简单环检测只表达图中拓扑，不判断反馈正负或动力学。
- 核对数据字段、单位、归一化范围和多值冲突；单位未说明时不自行补单位。
- 在 SVG 编辑器修改标签并重导出；检查实际字体、边交叉、徽标遮挡和近似预览差异。

## 页面信息缺失项（未编造）

- 固定案例生物材料、指定物种与权威命名/ID 词表。
- 原图编辑对象、目标导出参数、`output_contract` 的具体正式字段。
- 金标准/白板、评分明细与官方测评结果。

## 假设与边界

- 不内置具体基因；实体类型由原词和后缀辅助识别，不声称完成权威消歧。
- 仅解析明确局部否定、常见被/by 被动和显式使令/促进过程端点；长距离否定、共指、条件机制仍需人工/Harness。
- 环枚举上限 200；复杂稠密图、跨多个 `tspan` 替换、Office 原位编辑、字体嵌入和期刊色彩不在已验证范围。
- CairoSVG 缺失时导出质量降级会进入不确定性；科学完整性通过不替代视觉审阅或科研判断。

本自检不声称任何固定分数或提分幅度。
