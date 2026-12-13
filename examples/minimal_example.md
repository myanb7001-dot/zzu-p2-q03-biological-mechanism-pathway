# 最小调用示例（示例输入，非官方案例结果）

```bash
mkdir -p examples/fixture_input examples/fixture_output
printf '{"case_id":"EXAMPLE_ONLY","output_contract":{"editable_source":"","exported_previews":""}}' > examples/fixture_input/case.json
printf '# 示例任务\n从材料生成可编辑产物。\n' > examples/fixture_input/task.md
printf '示例材料仅用于演示接口，不代表赛题内容。\n' > examples/fixture_input/material.txt
PG_INPUT_DIR=examples/fixture_input PG_OUTPUT_DIR=examples/fixture_output python scripts/run.py
```

示意输出（仅示意，不是正式案例结果）：`result.json` 含 `case_id`、`status`、`sources`、`uncertainty`、`changes` 与 `output_contract` 字段；无真实材料时状态为 `partial`。
