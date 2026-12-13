<!-- Retrieved 2026-12-13 from the public official challenge API. The content below is the official statement, not a synthetic case. -->
Official ID: `challenge-83d4f050`  
Source: https://play.bohrium.com/api/challenges/challenge-83d4f050

### 生物机制图与通路图：科研绘图：生成图稿，也保留可编辑来源

#### 1. 题目介绍

你需要围绕“生物机制图与通路图”制作一个可被 Agent 调用的 Skill，在组织方提供的 3 个固定科研案例上完成实际任务，并交付能够被复核的结果。  
依据固定科研材料生成或编辑可复用的科研图稿，保证实体关系、数据映射、可编辑源文件和导出规范。

组织方为本题准备 3 个固定案例。每个案例包含任务说明、科研材料、必要的输入约束和评分所需的证据范围；案例会以相同内容分别交给基础 Agent 和加载参赛 Skill 的 Agent。你不需要自带正式测试案例，也不需要提交预先写好的答案。

1. 从材料中提取实体、关系、数据和图面约束。
2. 完成指定示意图、机制图、流程图或图表编辑。
3. 同时交付可编辑源文件和目标导出件。
4. 标注每个关键元素的来源、版本和导出检查结果。

生物机制图与通路图不是装饰性插图，而是一份可以被逐条质疑的机制陈述。科研人员需要在一张图里同时表达：有哪些生物实体（基因、蛋白、复合物、细胞类型、亚细胞区室），它们之间是什么相互作用（激活、抑制、结合、修饰、转运），通路按什么方向流动，以及颜色、线宽、大小分别编码了什么数据。读者会依据这张图判断机制是否成立，因此图上的每一个箭头、每一处定位都带有语义，画错一处就等于给出一个错误论断。

现有 AI Agent 或工具在“生物机制图与通路图”场景中的常见问题，主要不是画不出来，而是画得像却不对：把输入句子里的名词平铺成一圈节点，节点之间随意连线，不区分激活与抑制；通路上下游方向颠倒，跨膜受体画在膜内，细胞区室错位；图例缺失，或图例说明与实际配色、线宽不一致；只输出一张位图截图，没有可编辑源文件；图中标注的数值（表达量、显著性、置信度）找不到数据来源。同时任务边界不清、输入输出不固定、过程不可复核、关键证据缺失、失败后无法定位或恢复，导致结果难以进入真实科研流程。

本课题聚焦 生物实体、相互作用、通路方向和图例规范的准确表达，要求把一个真实、高频、可检查的任务做成可复跑的 Benchmark，或做成可运行的 Skill、插件或轻量工作流。本课题不负责数值统计与统计分析结论、实验方案设计与实验逻辑、论文写作与版式美化；这些内容由相邻课题承担，本课题只对图形中的科学内容表达、布局、可编辑性和导出质量计分。

判断本课题是否做对，不看图画得多复杂、元素多密集，而看三件事：图上的每一个实体和每一条边能否回溯到输入材料或权威命名；图例、颜色映射与图形本身是否自洽；其他人能否打开源文件改掉一个标签并重新导出。

可选择的突破方向：  
优先考虑以下五个方向，也允许提出其他具有明确科研价值的绘图问题。

1. 生物实体与命名规范： 处理基因与蛋白的书写区分、物种前缀、同义名与旧名、复合物与家族成员、实体 ID 与来源标注，避免同名异义和异名同义造成的错画。
2. 相互作用与调控语义： 把输入文字里的“促进、抑制、磷酸化、泛素化、结合、募集、转运”等关系映射为可区分的箭头类型与端点样式，并标注证据强度或不确定性。
3. 通路方向与拓扑布局： 明确上下游顺序、受体—胞内—核内的层级、跨膜与区室位置、分支与反馈环的走向，使布局本身传达正确的机制结构。
4. 图例与数据编码： 处理颜色、线宽、节点大小与分组形状到表达量、显著性、置信度、时间点的映射，保证图例、图面与数据三者一致。
5. 可编辑源文件与导出： 生成分层、命名清晰、字体可替换的源文件（如 SVG、draw.io、矢量绘图工程），并保证 PDF、PNG、SVG 等导出格式在分辨率、字体和图层上可用。

参赛者只需要选择一个明确问题，形成能够真实运行、独立验证、持续改进的最小成果。

平台固定运行 3 个案例，比较不加载 Skill 与加载参赛 Skill 时的实际结果。双方使用相同案例输入、任务要求和可比条件；需要相对比较的评分项使用组织方预先固定的白板。白板是对照结果，不是参赛者答案。

#### 2. 评分维度概要

原题满分 **100 分**。GitHub 公开作品链接为额外附加分，最高加 **5 分**。综合三个固定案例的实际表现和提交材料评分，各评分项只计一次；本节只展示评分维度、分值和考察内容，不展示内部详细分档。

| 评分维度 | 分值 | 评分点及分值 | 考察内容 |
|-|-|-|-|
| 实际效果 | 40 分 | 任务完成度 15 分；结果正确性 15 分；结果完整性 5 分；结果可核验性 5 分 | \*\* 评价是否真正完成“读机制材料—定实体与关系—定布局与图例—出源文件与导出件”的完整闭环。**；** 评价实体是否画对（基因与蛋白、复合物与家族成员、细胞类型与区室不混用），相互作用类型是否画准（激活、抑制、结合、修饰、转运可区分），通路方向与数据编码是否与输入和来源一致。**；** 评价是否覆盖任务要求的实体、相互作用、并行分支与反馈环、图例项以及约定导出格式。**；** 评价从原始材料到最终图稿的追溯链是否成立：实体清单、边清单、图例依据、源文件、版本与导出参数能否被独立复核。\*\* |
| 使用增益 | 25 分 | 质量增益 15 分；效率增益 5 分；增益可验证性 5 分 | \*\* 评价相同输入、相同工具权限下，加载成果后相比基础 Agent 的图稿质量是否稳定提升。**；** 评价是否减少人工改图条目、重画轮次、重导出次数或整体出图耗时。**；** 评价是否通过同输入对照证明图稿质量改善。\*\* |
| 创新增益 | 15 分 | 新增能力 5 分；方法改进 5 分；创新证据 5 分 | \*\* 评价是否形成基础 Agent 或现有绘图方案不具备、或难以稳定实现的能力，例如机制文字到图元与边的结构化映射、箭头类型的语义判定、区室与跨膜位置约束布局、图例与数据编码一致性校验、可编辑源文件自动生成。**；** 评价实体消歧与命名归一、相互作用判定、通路布局、图例生成、导出校验等方法是否带来实质改进。**；** 评价是否证明创新点相对已有方案的边界与价值。\*\* |
| 可靠体验 | 10 分 | 调用与易用性 3 分；运行稳定性 4 分；异常处理 3 分 | \*\* 评价 Agent 是否能正确触发和调用，用户是否能按说明把一份机制材料变成可交付图稿。**；** 评价在不同通路类型（线性、分支、反馈环、多区室）和重复运行下能否持续产出结构一致、可编辑的图稿。**；** 评价对输入缺方向信息、实体名称歧义（同名基因与蛋白）、输入数据与图示矛盾、字体或图元缺失、导出失败、图面元素过多导致不可读等情况的识别与处置。\*\* |
| 生态贡献 | 10 分 | 文档完整性 3 分；资源可复用性 4 分；分享推广价值 3 分 | \*\* 评价使用说明、依赖、配置、示例、绘图规范、适用范围、限制和维护信息是否齐全。**；** 评价 Skill 本体、题集、图元库、布局模板、配色方案、校验脚本等资源能否被他人复用。**；** 评价是否沉淀可分享的机制图案例、绘图规范、题集与实践经验。\*\* |

质量与增益以平台固定案例、基础 Agent/Skill Agent 对照结果和可核验记录为依据；文字自述不能替代实际运行证据。

**GitHub 公开作品链接（5 分）**　提交本题作品的 GitHub 公开链接。评审无需登录即可打开链接并找到本次提交的作品，得 5 分。缺交或经核实链接无效，本项得 0 分，其他评分项按原规则计分。

#### 3. 交付要求

**提交材料**

参赛者只提交 Skill 及其必要资源；平台统一使用本题固定的 3 个案例运行 Skill。

| 材料 | 必需内容 | 交付标准 |
|-|-|-|
| Skill 本体 | `SKILL.md`，以及实际使用的提示、规则或处理流程；写清用途、适用条件、调用方式、输入输出和异常处理。 | 平台能据此加载并执行给定案例，不能用预制答案代替实际运行。 |
| 运行必需的脚本与资源 | 实际依赖的脚本、配置、模板、词表或其他资源；写清版本、安装方式、路径、来源和使用条件。 | 文件齐备、路径有效，不依赖作者未说明的个人文件或手工操作。 |
| 使用与方法说明 | 完整调用步骤、输入输出解释、关键方法、适用场景、限制、失败处理和自查方法。 | 其他人或 Agent 可按说明独立使用，说明与提交版本一致。 |
| 最小调用示例 | 至少一组输入、调用方式和示意输出；示意输出须标明为示例。 | 足以说明接口和完整使用流程，不冒充正式案例结果。 |

**Skill 运行后的输出要求**

每个案例返回一份结构化结果，保留输入标识、主结果、证据/来源定位、运行状态和不确定性。

| 内容 | 字段与要求 |
|-|-|
| 可编辑源文件 | 示意图、机制图、流程图或图表的分层源文件；完成标准：实体、关系、图例和数据映射正确 |
| 导出件 | 目标格式、尺寸、分辨率、字体和色彩检查；完成标准：可在目标场景打开和使用 |
| 来源与修改记录 | 元素来源、版本、数据映射和人工确认；完成标准：关键图面可核验，异常有说明 |

正式测试案例、白板和测评结果由平台提供或生成，参赛者无须另交三个测试案例、白板或预先生成的正式答案。材料缺失、无法判断和运行失败要分别说明。

**本题作品的 GitHub 公开链接**　请在提交材料中填写作品所在的 GitHub 仓库、目录或文件链接。如一个仓库包含多个作品，请直接链接到本题作品所在位置，或在链接旁注明目录或文件名。提交前请用未登录 GitHub 的浏览器窗口打开一次，确认能看到作品。

请在提交目录根路径放置 `GITHUB_URL.txt`，第一行写 GitHub 链接。如需指定作品文件，可在第二行写本次提交目录中的相对文件路径。

## Harbor技术提交约定

# Runtime contract
This is a Skill authoring task. Create /app/submission/SKILL.md and any required text resources. Use valid name/description YAML frontmatter. Do not submit prepared answers or formal test outputs. The evaluator installs the actual Skill under /skills/weekly-skill, then runs official DeepSeek Harness on each fixed original case.

At execution time original input is /input/case.json and task.md. Material and artifacts are provided according to the topic; PDF parsing receives the actual PDF without a pre-extracted answer layer. Read actual files instead of assuming source content from labels. Work under /app/work; final actual results and editable artifacts belong under /app/output, including result.json with all original output_contract fields and case_id. Include honest status, sources, uncertainty and change records. Editable Office/slide/diagram outputs should also have real rendered PDF/PNG previews for inspection. A partial result must identify its limits. Do not fabricate missing software state or scientific data.

Model, source/case versions, runtime, budgets and actual native traces are recorded by the platform; do not invent benchmark scores. Execution budget: 64 model requests, 900 seconds, 16384 tokens per response including reasoning. Save honest partial deliverables early and improve incrementally. Three cases, three repetitions per condition; actual service failures are paused separately. The platform provides/generates any required comparison; participants do not provide hidden tests or whiteboards. Skill resources: at most 50 UTF-8 text files, 500KB each and 2MB total, no symlinks. Runtime artifacts may be binary and are retained independently of final JSON validity.

实际输入文件和原论文是事实依据；不依据错误的领域标签补造数据。


Provided resources and preinstalled tools are listed in `environment/resources.yaml`.


## 组织方具体输入修订
Concrete source-bound drawing workorder: biological_mechanism_pathway. Primary biological sources for figure03; actual source data for charts. Original own16rubric unchanged. Real editable SVG/PNG/PDF and source-preserving edit required; scientific judgement remains native/LLM Judge, not a literal quote or export pass.
