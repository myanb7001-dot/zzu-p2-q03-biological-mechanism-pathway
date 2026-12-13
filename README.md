# 生物机制图与通路图

比赛：郑州大学分站赛 第二期（科研绘图与学术 PPT）
赛题：**生物机制图与通路图**
Challenge ID：`challenge-83d4f050`
赛事页：https://play.bohrium.com/station/zzu/p2

Build biological mechanism and pathway diagrams from evidence in the source.

本仓库是该赛题的**独立 Skill 项目**，仓库根目录即 Skill 根目录。

---

## 结构

```
.
├── SKILL.md            # 技能入口：frontmatter(name/description) + 用途 + 调用 + 限制
├── meta.json           # entrypoint 声明
├── src/reproduce.py    # 执行入口（按 meta.json 转发到 scripts/run.py）
├── scripts/            # 业务逻辑与公共工具
├── references/         # 题面要点、输出契约
├── examples/           # 最小调用示例（示意，非正式案例结果）
├── SELF_CHECK.md       # 交付前自查清单
└── GITHUB_URL.txt      # 本仓库地址
```

## 调用

```bash
python src/reproduce.py --input /input --work /app/work --output /app/output
```

- 读 `/input/case.json` 取 `case_id` 与 `output_contract`
- 中间产物写 `--work`，交付物写 `--output`
- 异常会落 `result.json`（`status=failed` + `uncertainty` + `traceback.txt`），不静默失败
- stdout 最后一行恒为合法 JSON

## 约束

- 仅含 UTF-8 文本资源，无 PDF / 图片 / 二进制
- 无符号链接、无 BOM
- 单文件 < 500 KB

## 页面

- 仓库：https://github.com/myanb7001-dot/zzu-p2-q03-biological-mechanism-pathway
- 本 Skill 在仓库内的位置：https://github.com/myanb7001-dot/zzu-p2-q03-biological-mechanism-pathway（仓库根）
