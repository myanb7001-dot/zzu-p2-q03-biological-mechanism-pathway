# 输出契约说明（来自题面，字段清单以运行时 case.json 为准）

- `result.json` 必须包含 `case_id` 与原始 `output_contract` 的全部字段。
- 必须包含 `status`、`sources`、`uncertainty`、`changes`、`self_check`。
- 可编辑源文件与导出件放在 `/app/output`，可编辑 Office/幻灯片/图稿另附真实渲染的 PDF/PNG 预览。
- 页面未给出 `output_contract` 的具体字段名；本初版从 `case.json` 动态读取，缺失时留空并记入 `uncertainty`。
