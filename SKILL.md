---
name: zzu-p2-q03
description: "ZZU P2 question 3: 生物机制与通路图。实体类型、激活/抑制/结合/调控/转位语义、被动与否定、来源区室、可编辑 SVG 和源文件保留编辑。"
---

# 生物机制与通路图（第 3 题）

适用于 `biological_mechanism_pathway`。从 `/input` 的真实生物材料生成来源可追溯的图，不内置任何具体基因、通路或表达数值，不负责统计结论和实验方案合理性判断。

## 调用

```bash
python src/reproduce.py
python scripts/run.py
python -B scripts/selftest.py
```

本地用 `PG_INPUT_DIR`/`PG_OUTPUT_DIR`/`PG_WORK_DIR` 覆盖正式路径；`ZZU_SELFTEST_TMP` 可指定合成测试的临时位置。

## 核心逻辑

1. **实体与证据**：保留基因、蛋白、受体、复合物、细胞、区室等原文名称和类型，不归一化成臆测 ID。实体证据为原始切片、字符位置和 SHA-256；后文重复出现也参与边与定位解析。
2. **相互作用图形语法**：
   - activation：实线箭头；inhibition：目标端垂直 T-bar。
   - binding：无箭头线，不伪造调控方向。
   - regulation/修饰：点线箭头；translocation：虚线箭头。
   - 图例和实际图元调用同一绘制函数，避免图例—图面不一致。
3. **方向与否定**：中文“B 被 A 抑制”和英文 `B is inhibited by A` 正确反转作用端点；`A 与 B 结合` 可抽取为无方向结合。紧邻触发词的不/未/无/not/never 等否定句不生成正向边，列入 manifest。
4. **区室只从来源定位**：从“位于/定位于/localize to/in”记录细胞外、细胞膜、细胞质、细胞核及其他实际出现的区室。跨膜实体标为膜相关；未注明的实体放入“位置未注明”，不自动推定受体/核内位置。冲突定位进入不确定性。
5. **布局和可编辑性**：区室分带、节点边界连线、边在节点下层，文字换行且完整标签入 manifest。SVG 保留 `<text>`、命名图层、实体/目标/方向/区室属性，并提供几何溢出检查。
6. **真实预览与源编辑**：CairoSVG 可用时导出矢量 PDF 和 PNG；PIL 降级明确为近似。输入 SVG 的明确文本替换另存副本，不改原件，未命中不猜改。
7. **结果契约**：`pathway_manifest.json` 保存实体、边、完整来源句、定位、否定排除与布局审计；`result.json` 动态保留全部 `output_contract` 字段和 `case_id`，异常以 `partial/failed` 诚实交付。

## 主要产物

`biological_pathway.svg/.pdf/.png`、`pathway_manifest.json`、可选源 SVG 编辑副本及 `source_edit_manifest.json`、`result.json`。

## 异常与限制

- 无可读材料、无边、否定排除、冲突区室、文字省略或预览降级均保留诊断和已有产物。
- 规则不能可靠解决跨句共指、长距离否定、所有被动句和家族/复合物消歧；应由 Harness/科研人员确认。实体类型来自原词，不声称权威命名验证。
- 区室分带是来源信息的可视化，不证明机制真实性；未注明位置不补画膜结构。
- SVG 跨多个 `tspan` 的标签替换、Office 原位编辑、字体嵌入和目标期刊色彩需额外工具/人工复核。
- 不联网安装依赖，遵守官方时间与资源上限。

示例和自检分别见 `examples/minimal_example.md`、`SELF_CHECK.md`。
