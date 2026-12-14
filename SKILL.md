---
name: zzu-p2-q03
description: "ZZU P2 第3题：来源可追溯的生物机制/通路图；九类相互作用语义、修饰端点、否定/被动、分支反馈、真实跨膜、显式数据编码审计及可编辑 SVG/PDF/PNG。"
---

# 生物机制与通路图（第 3 题）

适用于 `biological_mechanism_pathway`。读取 `/input` 的实际任务和科研材料，不内置具体基因、通路或表达数值，不代替统计结论、实验设计或科研人员的机制判断。

## 调用

```bash
python src/reproduce.py
# 或
python scripts/run.py
python -B scripts/selftest.py
```

正式默认路径为 `/input`、`/app/work`、`/app/output`；本地可用 `PG_INPUT_DIR`/`PG_WORK_DIR`/`PG_OUTPUT_DIR` 覆盖。`ZZU_SELFTEST_TMP` 可指定合成自检的临时位置。入口先写契约完整的 early-partial `result.json`，随后增量完成图稿，异常不抹掉已有产物。

## 科学语义与证据

1. **实体与来源**：保留基因、蛋白、受体、复合物、细胞、区室等原词及类型，不臆造权威 ID。实体、边和定位记录原始切片、字符位置/表格行、来源文件和 SHA-256；后文重复出现也参与关系与定位解析。
2. **九类图形语法**：图例和图面共用同一绘制函数，语义色不是表达量色。
   - `activation`：实线箭头；`inhibition`：目标端 T-bar；`binding`：无箭头、无方向线。
   - `phosphorylation`：短虚线箭头 + 目标侧 `P`；`ubiquitination`：点划组合 + 目标侧 `Ub`。
   - `transcription`：点线箭头；`recruitment`：募集/招募专用点划箭头；`translocation`：长虚线箭头；`regulation`：一般调控点线箭头。
   - 修饰边显式保存 `modifier`、`modified_target` 和 `endpoint_assignment`。明确主动、`被`/`by` 被动及 `A 使 B 磷酸化` 等结构才定向；`A 与 B 的磷酸化` 等不能判定修饰者的句子进入 `unresolved_relations`，不猜端点。
3. **被动与否定**：`B 被 A 抑制`/`B is inhibited by A` 反转实际作用端点；紧邻触发词的不/未/无/不能/not/never 等进入 `rejected_negated_statements`，不生成正向边。每条保留边带完整来源句。
4. **区室与跨膜**：区室仅来自明确文本或跨膜原词；冲突进入不确定性。跨膜节点只有在几何上同时越过来源支持的膜带上、下边界时才标 `data-straddles-membrane="true"`；否则在 `transmembrane_audit` 明确无法实现，不作虚假注释。
5. **拓扑与布局**：对有向边识别分支、汇聚、简单环和反馈边；结合边不参与方向环判定。邻接排序减少分离，反馈和跨多个区室的长边经右侧通道布线，记录路由原因及未绕行长跨区边数。
6. **标签**：节点保留两行文本、完整 `<title>`/SVG 属性和 manifest 标签；超长显示用省略号并报告。边标签在多个候选位置中避开节点与已放置标签，无法避让时省略显示但保留完整 trigger、证据和边属性。

## 显式数据编码（没有数据就不编码）

仅当 CSV/TSV/XLSX 或记录型 JSON 含明确实体列及 `expression`、`p_value/padj/fdr`、`time/timepoint` 等字段，且实体名与图中实体**完全匹配**时，才生成 `data_encoding`：

| 来源字段 | 实现的视觉通道 | 规则 |
|-|-|-|
| expression | 节点填充色 | 同一字段/单位内线性归一化，浅灰到蓝色 |
| significance | 节点边框宽度 | 仅 `0 < value <= 1`，`-log10(value)` 后归一化 |
| timepoint | 非跨膜节点大小 | 同一字段/单位内线性归一化；跨膜节点为保持真实跨界不变大 |

每个映射记录原字段、原值和数值、单位（未说明则 `null`/`not_stated`）、来源、行/记录定位、引用、哈希、归一化值及实际视觉值。缺失、非精确数值、非法显著性、多个字段/单位混用或同一静态节点的冲突值均不猜、不映射，并进入 `data_encoding_diagnostics`。显式测量表不会再被当作机制散文抽取关系。

定量图例由同一映射对象生成；自检逐项回读 SVG 的填充色、线宽和节点尺寸并核对图例通道。没有可用来源数据时，manifest **不含** `data_encoding`，图例明确说明节点填充/线宽/大小为固定样式。

## 产物与契约

- `biological_pathway.svg`：分层、命名、`<text>` 可编辑，含实体/关系/方向/区室/膜跨越和数据属性。
- `biological_pathway.pdf/.png`：真实导出件；CairoSVG 可用时为矢量 PDF + 渲染 PNG，否则 PIL 只标为近似预览。
- `pathway_manifest.json`：实体、边、修饰端点、完整证据、否定排除、歧义、九类图例、拓扑、跨膜、布局、标签与可选数据编码审计。
- 输入 SVG 的明确文本替换另存 `source_*_edited.svg` 和预览，不改原件；记录命中次数与再导出几何检查。
- `result.json`：动态保留全部 `output_contract` 字段和 `case_id`，含状态、来源、不确定性、修改记录与科学完整性检查；缺字段留空而非编造。

## 限制与人工复核

- 规则不能保证跨句共指、长距离否定、所有被动句、家族/复合物消歧或隐含修饰位点；一般调控不能替代更具体的实验结论。
- 简单环枚举最多保留 200 个环；大型稠密图、复杂路由和实际字体遮挡仍需视觉复核。右侧通道减少长跨区斜线，但不证明所有边交叉已消除。
- 静态节点不为多时间点/多显著性值擅自择一；需要时间序列或分面时应由科研人员明确设计。
- 区室分带是来源信息的可视化，不证明机制真实性；未注明位置不补画膜结构。
- 跨多个 `tspan` 的替换、Office 原位编辑、字体嵌入及期刊色彩需额外工具/人工复核。近似 PNG/PDF 不声称矢量准确。
- 不联网安装依赖，遵守运行预算。示例与可执行回归见 `examples/minimal_example.md`、`SELF_CHECK.md`；合成通过不等于官方分数。
