# 任务清单

> 本文件由 `scripts/gen_tasks_md.py` 从 `docs/tasks.yaml` 生成，请勿手改。
> 修改任务请编辑 `docs/tasks.yaml`，然后重新生成。

共 113 项：✅ 已完成 82 · 🟡 部分完成 31 · ⬜ 未开始 0

规模：S ≤ 1 天 · M 2–4 天 · L ≥ 1 周

## 里程碑总览

| 里程碑 | 目标 | 任务数 | 已完成 |
|---|---|---:|---:|
| M0 基础设施 | 仓库、CI、协作规范、私有回归测试框架就绪 | 9 | 7 |
| M-a 获取与抽取 | 能把一篇论文可靠地变成带锚点的账本数据；抽取准确率有基准 | 21 | 12 |
| M-b 单篇深审 | 对一篇论文端到端跑出 findings 与报告（api 与 agent-hosted 两种模式）。2026-12-24 起：本里程碑的检测器与 LLM 任务同时作为 M-g 中 agent 的底线检查和工具 | 34 | 30 |
| M-c 溯源与跨文档 | 单跳溯源 + 手动指定论文集的跨文档指纹比对 + P 维度判定 | 15 | 13 |
| M-d 扩展调查与界面 | 人工把关的作者/课题组扩展；本地 Web 界面 | 8 | 5 |
| M-g Agent 调查与组内全面审计 | 由 agent 主导调查（每篇底线 + agent 初筛 → 有疑点再深挖），代码核验证据；组里每篇论文都查内部问题，并做组层面综合（见 HANDOVER.md 2.1） | 10 | 6 |
| M-e 高级检测器 | 位图数字化、时间序列叠加、局部图片匹配、代码审查、物理对照 | 8 | 8 |
| M-f 评估与发布 | 独立测试集评估，发布 v0.1.0 | 8 | 1 |

## 关键路径（按规模加权的最长依赖链，未完成部分）

`EXT-01` → `EXT-03` → `LED-02` → `ORC-01` → `ORC-03` → `EVA-04` → `REL-01`

## M0 基础设施

**目标**：仓库、CI、协作规范、私有回归测试框架就绪

| | ID | 任务 | 规模 | 依赖 | 标签 |
|---|---|---|---|---|---|
| 🟡 | [INF-01](#inf-01) | 推送仓库到 GitHub 并启用 CI | S | — | infra |
| ✅ | [INF-02](#inf-02) | 统一账号名、仓库链接与版权署名 | S | INF-01 | infra, docs |
| ✅ | [INF-03](#inf-03) | Issue / PR 模板 | S | INF-01 | infra, docs, good-first-issue |
| ✅ | [INF-04](#inf-04) | GitHub 初始化脚本（标签、里程碑、issues） | S | — | infra |
| ✅ | [INF-05](#inf-05) | 代码质量工具：ruff format、类型检查、pre-commit | S | INF-01 | infra |
| ✅ | [INF-06](#inf-06) | SECURITY.md 与 CODE_OF_CONDUCT.md | S | — | infra, docs, ethics, good-first-issue |
| ✅ | [INF-07](#inf-07) | 私有回归测试框架 | M | — | infra, eval, ethics |
| 🟡 | [INF-08](#inf-08) | 发布流程：版本号、CHANGELOG、PyPI 发布工作流 | S | INF-01 | infra |
| ✅ | [INF-09](#inf-09) | Agent 指引文件：AGENTS.md 与 CLAUDE.md | S | — | infra, docs, llm |

### INF-01

**推送仓库到 GitHub 并启用 CI** （🟡 partial · 规模 S）

已推送且 CI 通过。剩余：main 分支开启保护（需 PR + CI 通过），需维护者在仓库设置中操作。

验收标准：

- CI 徽章为绿色
- main 分支不能直接 push

### INF-02

**统一账号名、仓库链接与版权署名** （✅ done · 规模 S）

把 README、pyproject、LICENSE 中的占位账号替换为实际账号。

验收标准：

- 仓库中不再出现旧账号名（除非有意保留）

依赖：[INF-01](#inf-01)

### INF-03

**Issue / PR 模板** （✅ done · 规模 S）

模板：bug、detector 提议、误报报告（必须附锚点和原页截图，且不得点名在查论文）、PR checklist（含 fixtures 要求）。

验收标准：

- .github/ISSUE_TEMPLATE/ 下有 3 个模板，PULL_REQUEST_TEMPLATE.md 存在

依赖：[INF-01](#inf-01)

### INF-04

**GitHub 初始化脚本（标签、里程碑、issues）** （✅ done · 规模 S）

scripts/bootstrap_github.py 从 docs/tasks.yaml 幂等地创建标签、里程碑和 issues；支持 --dry-run。

验收标准：

- 重复运行不产生重复 issue

### INF-05

**代码质量工具：ruff format、类型检查、pre-commit** （✅ done · 规模 S）

pre-commit（ruff、mypy、TASKS.md 同步检查）；CI 中运行 ruff 与 mypy；ruff 固定版本。

验收标准：

- CI 中 lint 与 typecheck 均通过

依赖：[INF-01](#inf-01)

### INF-06

**SECURITY.md 与 CODE_OF_CONDUCT.md** （✅ done · 规模 S）

安全问题私下报告渠道；行为准则（Contributor Covenant）。

验收标准：

- 两个文件存在并在 README 链接

### INF-07

**私有回归测试框架** （✅ done · 规模 M）

环境变量 PAPERAUDIT_PRIVATE_FIXTURES 指向仓库外的目录；pytest 标记 private，在 CI 中自动跳过；目录格式：每个案例一份 expected.yaml（应找到的阳性、不应误报的阴性）加 PDF。 验证（第 6 轮）：期望项新增 needs 字段（corpus / llm / case），单篇无 LLM 的 bench 不给这些项打分并标明原因，fingerprint*/proposer 自动推断。私有回归集结果：10/12 计分项通过，6 项需 set run / LLM / 后续里程碑；两项真实缺口：E09（单点偏离趋势，pattern.sequence 不覆盖）、E11（摘要与结论之间的文本数值矛盾，暂无 text_vs_text 检测器）。

验收标准：

- 未设置环境变量时 private 测试被跳过
- 设置后能读取 expected.yaml 并逐条比对

### INF-08

**发布流程：版本号、CHANGELOG、PyPI 发布工作流** （🟡 partial · 规模 S）

打 tag 触发构建与 PyPI trusted publishing；版本号遵循 SemVer。工作流已写好；需维护者在 PyPI/TestPyPI 上配置 trusted publisher 后验证。 8h 轮15：CHANGELOG 的 Unreleased 一节补齐 0.1.0 之后的变化（两层 agent 调查、证据关卡、覆盖测量、组层面综合、新检测器与抽取、严格 DOI、费用与审计事件、基准） 6h 第 3 轮：CHANGELOG 补充 formula_fit、图片角色与按组报告、真实论文暴露并修复的问题 6h 第 7 轮：CHANGELOG 补充 stat_tests、SD 行、曲线缩放复制、隐藏文字 6h 第 18 轮：CHANGELOG [Unreleased] 补齐本次 6h 运行的新增（恒等式检测器、R/MATLAB 代码审查、作者-年份文献、review walk、中文报告、比对与重跑界面、costs 提示、十一类注入）与修复（科学计数法精度三处、跨站 POST 拒绝）

验收标准：

- 在 TestPyPI 上成功发布一个测试版本

依赖：[INF-01](#inf-01)

### INF-09

**Agent 指引文件：AGENTS.md 与 CLAUDE.md** （✅ done · 规模 S）

供 Codex / Claude Code 在开发本仓库时遵守的规则：测试、伦理红线（不点名、不凭记忆写 DOI/数字）、提交规范。

验收标准：

- 两个文件存在且内容一致

## M-a 获取与抽取

**目标**：能把一篇论文可靠地变成带锚点的账本数据；抽取准确率有基准

| | ID | 任务 | 规模 | 依赖 | 标签 |
|---|---|---|---|---|---|
| ✅ | [ACQ-01](#acq-01) | 元数据客户端：Crossref 与 OpenAlex | M | — | acquire |
| 🟡 | [ACQ-02](#acq-02) | 开放获取全文解析链 | M | ACQ-01 | acquire |
| 🟡 | [ACQ-03](#acq-03) | 出版状态：更正、撤稿、关注声明 | S | ACQ-01 | acquire |
| 🟡 | [ACQ-04](#acq-04) | PubPeer 查询（先调研接口与条款） | S | — | acquire, ethics |
| 🟡 | [ACQ-05](#acq-05) | 版本关系与身份校验 | M | ACQ-01, EXT-01 | acquire |
| ✅ | [ACQ-06](#acq-06) | needs.md 生成与 inbox 匹配 | S | ACQ-02, ACQ-05 | acquire, ui |
| 🟡 | [ACQ-07](#acq-07) | DOI 校验器 | S | ACQ-01 | acquire, ethics, good-first-issue |
| ✅ | [ACQ-08](#acq-08) | 网络请求的离线录制回放 | S | — | acquire, infra |
| ✅ | [EXT-01](#ext-01) | PDF 加载与页面渲染 | S | — | extract |
| ✅ | [EXT-02](#ext-02) | 版面分析：分栏、串行、重复文本层 | M | EXT-01 | extract |
| 🟡 | [EXT-03](#ext-03) | 表格检测与行列恢复 | L | EXT-01, EXT-02 | extract |
| 🟡 | [EXT-04](#ext-04) | 表格第二路径：Docling 适配与 vision 校对接口 | M | EXT-03 | extract, llm |
| ✅ | [EXT-05](#ext-05) | numparse 扩展 | M | EXT-01 | extract |
| ✅ | [EXT-06](#ext-06) | 图表编号与图注定位 | S | EXT-02 | extract |
| 🟡 | [EXT-07](#ext-07) | 矢量曲线提取 | L | EXT-01, EXT-06 | extract |
| ✅ | [EXT-08](#ext-08) | 图片对象枚举、哈希与角色分类 | M | EXT-01 | extract |
| ✅ | [EXT-09](#ext-09) | 按需第二路径验证 API | S | EXT-04 | extract |
| 🟡 | [EXT-10](#ext-10) | 抽取金标准集与准确率报告 | M | EXT-03 | extract, eval |
| ✅ | [LED-01](#led-01) | 账本读写层 | M | — | ledger |
| ✅ | [LED-02](#led-02) | 抽取结果入账 | S | LED-01, EXT-03, EXT-07, EXT-08 | ledger, extract |
| ✅ | [LED-03](#led-03) | 账本导出（CSV/JSON） | S | LED-01 | ledger, good-first-issue |

### ACQ-01

**元数据客户端：Crossref 与 OpenAlex** （✅ done · 规模 M）

按 DOI 获取题录、作者、参考文献、被引；本地缓存（按请求哈希）；限速；polite pool（mailto）；错误与重试。OpenAlex 需要免费 API key（OPENALEX_API_KEY），缺失时记为 not_run。

验收标准：

- 离线回放测试通过（见 ACQ-08）
- 缓存命中时不发请求

### ACQ-02

**开放获取全文解析链** （🟡 partial · 规模 M）

Unpaywall → arXiv → Europe PMC / PMC → 出版社 OA 页面；记录每个来源的结果或失败原因；绝不绕过付费墙。 已完成 v1：Unpaywall 最佳开放副本（需 PAPERAUDIT_MAILTO），二进制响应在缓存中原样保存。待做：arXiv、Europe PMC、出版社 OA 页面。

验收标准：

- 每个文件记录 source_url、时间、sha256、access_status

依赖：[ACQ-01](#acq-01)

### ACQ-03

**出版状态：更正、撤稿、关注声明** （🟡 partial · 规模 S）

Crossref 的 update-to/updated-by 关系与 Retraction Watch 数据；输出到 meta.publication_status。 已完成 v1：解析 Crossref updated-by（撤稿、更正、关注声明，含 Retraction Watch 导入）。

验收标准：

- 对一篇已知撤稿的公开论文能返回撤稿状态

依赖：[ACQ-01](#acq-01)

### ACQ-04

**PubPeer 查询（先调研接口与条款）** （🟡 partial · 规模 S）

调研 PubPeer 的公开接口和使用条款；可行则按 DOI 查询评论数量与链接，不抓取评论全文。 调研结论：PubPeer 没有公开文档化的 API，接口需申请 key；网站可按 DOI/PMID/arXiv 搜索。实现：needs.md 为每个 DOI 列出 PubPeer 搜索链接；paperaudit pubpeer 只人工记录评论数和链接，不抓取评论全文，也不猜测接口。拿到 key 和官方文档后再接 keyed 适配器。

验收标准：

- 调研结论写入 docs/；若可行，有实现与测试

### ACQ-05

**版本关系与身份校验** （🟡 partial · 规模 M）

建立 预印本 ↔ 正式版 ↔ SI ↔ 勘误 关系；核对 PDF 首页标题/DOI 与元数据，不一致则报警。 已完成 v1：case run 用首页 DOI 或标题词核对主 PDF 身份，结果写入 state.json，失败记入报告；Crossref relation（预印本/正式版等）解析到 Work.relations。待做：自动取预印本并 diff。

验收标准：

- 错配的 PDF 被识别并拒绝入账

依赖：[ACQ-01](#acq-01), [EXT-01](#ext-01)

### ACQ-06

**needs.md 生成与 inbox 匹配** （✅ done · 规模 S）

列出缺失文件（是什么、为什么需要、优先级）；用户放入 inbox/ 后按 sha256 与首页身份匹配。 已完成：needs.md 列出缺失的被引论文（为什么需要、DOI、状态）；inbox 中的 PDF 按首页 DOI 或标题词匹配到参考文献；case.yaml 可用 main: 指定主论文。

验收标准：

- 放入正确文件后重跑，needs.md 对应条目消失

依赖：[ACQ-02](#acq-02), [ACQ-05](#acq-05)

### ACQ-07

**DOI 校验器** （🟡 partial · 规模 S）

报告和 finding 中出现的每个 DOI 必须存在于本地元数据缓存；否则构建报告失败。 已完成 v1：报告中的 DOI 须出现在论文文本或已抓取的元数据缓存中，否则在报告末尾列为“未核实 DOI”。 8h 轮12：严格模式（run --strict-doi 或 PAPERAUDIT_STRICT_DOI=1）：报告含论文与已抓取元数据之外的 DOI 时构建失败（退出码 1），REPORT.md 改名为 REPORT.unverified_dois.md 不留下看似有效的报告；默认仍列为“未核实 DOI” 8h 第 4 轮：报告 DOI 核验对照的“论文中出现过的 DOI”也按断行接上后的形式收录，避免把论文里断行印出的完整 DOI 误列为“未核实”；测试

验收标准：

- 含一个缓存外 DOI 的报告无法生成

依赖：[ACQ-01](#acq-01)

### ACQ-08

**网络请求的离线录制回放** （✅ done · 规模 S）

测试中不访问网络：录制 HTTP 响应为 fixtures 并回放。

验收标准：

- CI 中网络断开时 acquire 测试通过

### EXT-01

**PDF 加载与页面渲染** （✅ done · 规模 S）

pdfplumber（pdfminer.six）词级文本 + bbox；pypdfium2 页面渲染，使用确定性文件名（避免补零导致读错页）。

验收标准：

- 页码与渲染文件一一对应的测试

### EXT-02

**版面分析：分栏、串行、重复文本层** （✅ done · 规模 M）

检测双栏、按栏重排阅读顺序；检测审稿版残留的重复文本层与重复图片对象；检测控制字符。 2026-12-25 6h 第 2 轮：审稿版“同一层文字以小的斜向偏移重复印 2–3 次”（“The The The center center center”）——按同字形的斜向位移投票找出偏移（|dx|,|dy| ≤ 7 pt、dy ≠ 0，避免把行内重复字母当副本），只保留第一层；正常页面不受影响；测试。已知未解决：同一论文中有一页的表格文字以另一种方式重复（无统一偏移），表格仍双份 6h 第 3 轮：整页文字以缩放副本重画（各层依次绘制）时，字形序列能分成 2–3 段 ≥95% 相同且覆盖同一页面区域的，只保留第一层（先试 3 层）；区域性重画（只有某张表被以缩放副本再印一次）仍未解决，已记录 2026-12-26：重复文本层新增第三种——正文在页面上以略有不同的比例重排再印一次（审稿稿）：按字符流找 ≥200 个非空格字符的重复段，且与首次出现的中位距离 ≤12 pt 才删（参考文献中复现的会议名远离首次出现，保留）；另一篇普通论文中的半透明重复文本层也被正确去掉；测试 2026-12-26（续）：重复文本层再补两点——比对前做 NFKC 归一（一层用“ﬁ”连字、另一层不用，重复段因此被切碎、残留碎片）；短于一个片段的断点在两侧对得上时连起来；换行重排的第二层（与原文距离远）只有在 ≥600 字符且字号或字体不同时才删，同一样式的长段落重复保留；一篇普通论文中重复的文本层现在整层去掉、每句保留一次；测试

验收标准：

- 双栏论文中的表格行不再与参考文献拼接
- 重复文本层被标记

依赖：[EXT-01](#ext-01)

### EXT-03

**表格检测与行列恢复** （🟡 partial · 规模 L）

基于词 bbox 聚类恢复行列与多级表头；续页状态机；行列数断言；单元格保存 raw、parsed、bbox。已完成：算法与合成测试；在首批私有金标准（10 篇 17 张表 323 个数值格）上：数值读对 84%，confident_wrong 0（基线 45% / 61）。待完成：人工抽查金标准后定准确率阈值；扩充金标准后复测。 第 10 轮金标准：16/17 张表行列恢复正确；带上下标误差的表行数被拆多（见 EXT-10）。 2026-12-25（真实论文实测暴露）：①千分位细空格分组（IOP 等格式“1.378 731”“999.999 049”）原被拆成两个数、有时跨列——表格词先合并（间距 < 0.4 字号、小数部分三位一组）；②同一表号定位两次且非续表时第二个改为 “Table 2 [part 2]”，不再因账本主键冲突使整个论文集运行崩溃 6h 第 4 轮（记录）：一篇真实论文中只有一张表被以缩放副本再印一次（副本偏移随位置变化，横向映射非线性），本轮尝试按字号簇、近邻同词、仿射拟合三种去重均未奏效，已撤回、不留未验证的启发式；该表仍读成双份，记为开放问题 2026-12-26：区域性缩放重印（审稿稿中某张表被缩小、换列宽行距再印一次）解决：按字体大小成对比较带小数点或 ≥3 位的数字词，随机抽样拟合每轴线性变换（x′=a·x+b, y′=c·y+d，缩放 0.8–0.995），≥6 个不同数字一致才接受，再按列（x 经变换 ±2.5 pt）与附近行（±12 pt，多行单元格行距不线性）删除整个副本，保留先画的一份；下标“11”等常见短数字不参与；私有那篇的正文对照噪声 14 → 2（剩余是该表最后一行被表格区域截掉，属行列恢复问题）；16 篇普通论文 0 处触发；测试 2026-12-26（续）：表格区域与表内取词改按行/词的竖直中点判断——最后一行的高字形（°、括号）略超过收尾横线或下一行正文顶端时，整行被截掉；修后私有那篇的正文对照噪声 2 → 0（本日共 14 → 0）；金标准 17 张表各项指标不变 8h 第 1 轮：①上下叠放的非对称误差（166.0⁺⁶·⁴₋₄.₄，TeX 表格常见）——先把同一数字由不同字体拼成的字形连成一个词（数学斜体的小数点、符号字形后的额外间距），再把从底数右缘开始的小号上/下标移到离它最近的底数所在行，单元格保留底数并记录上下标；以前每个上下标自成一行，整表被判为不可信；②半行错位的列（值印在两行之间）：每个数据行该格为空、紧随的续行只有这一格时，≥2 处即把值上移到所属行；金标准：正确数字 270→311，不确定 23→0，行结构 17/17 张表全对，确信错误仍为 0；测试

验收标准：

- 在 EXT-10 金标准集上单元格准确率达到设定阈值
- 续页表格组数完整性断言

依赖：[EXT-01](#ext-01), [EXT-02](#ext-02)

### EXT-04

**表格第二路径：Docling 适配与 vision 校对接口** （🟡 partial · 规模 M）

可选依赖 Docling；vision LLM 校对接口（api 与 agent-hosted 两种模式下均可用）。 已完成 v1（understand/vision）：每张已抽取的表渲染成图，交给视觉模型（api 模式：Anthropic/OpenAI 图像输入）或 agent（任务 JSON 附图片路径）逐格读数；与文字层不一致的单元格标为 extraction_uncertain，依赖它们的 finding 最高 minor。视觉结果只能质疑、不能新增数值。可选 Docling 适配（未安装时不运行）。

验收标准：

- 两条路径不一致的单元格被标为 extraction_uncertain

依赖：[EXT-03](#ext-03)

### EXT-05

**numparse 扩展** （✅ done · 规模 M）

已实现基础解析。待做：小数逗号区域设置；利用字体大小/基线检测被压平的上标指数（10³→103）；跨行断开的数字。 8h 轮9：识别不带尾数的 10^-13 / 10**-13；“× 10−13”“×1013”这类被文本抽取压平的上标指数标注 flattened_exponent；小数逗号：uses_decimal_comma 只在整张表没有小数点且至少一个逗号后不是 3 位时判定为小数逗号（1,234 仍是千分位），表格据此用逗号作小数点重读并注明。测试含千分位与混用的阴性。 8h 轮11：小数逗号表格端到端可用——此前 3,14 这类格被逐字拆成两个数而判为非数据行，整张表丢失；现在行检测接受小数逗号格，表级判定为小数逗号后把“一格两数”这一唯一不确定性解析掉，账本得到 3.14（千分位表 1,234 仍读作 1234）；测试经 抽取→账本→核验 全链路 2026-12-26：被压平的上标指数——文本抽取时上标按字号拆成单独的词（“10”“−13”），读成两个数；现在紧跟在以 10 结尾的词（含“×10”）之后、字号 ≤0.85 倍、底边抬高 ≥ 字号 1/5 且紧邻的 1–3 位整数（可带负号）合并为“10^-13”；同字号、下标、隔开的脚注标记、底数不是 10 的不合并；16 篇普通论文与私有 11 篇共 58 处合并，抽查全部是真实指数；金标准不变；测试 2026-12-26（续）：表格中被拆开的科学计数法——尾数在一格、“10”在下一格、“×”和指数（或丢失字形的 (cid:n)）在下一行时，尾数单独读成数值会差几个数量级；现把这样的尾数标为 extraction_uncertain（不参与重算与比对）；同一格末尾粘着“ 10”的也标；真实论文上只命中预期的一张表的 8 格；金标准不变；测试 8h 第 4 轮：收尾三项——①小数逗号按文档判断：本文其他表格用小数逗号时，只有三位逗号组的“1,234”有歧义（1.234 还是 1234），这些格标为不确定而不按千分位读；②跨行断开的数字：在 52 篇真实论文中逐行查找，24 处全是参考文献里断行的 DOI，正文数字没有出现，已在参考文献解析中修复（见 PRV-01）；③被压平的上标指数（8h 前已完成）。各项均有测试

验收标准：

- 每种新情况都有正反测试

依赖：[EXT-01](#ext-01)

### EXT-06

**图表编号与图注定位** （✅ done · 规模 S）

识别 Fig./Table/Eq. 编号与子图字母，关联图注文本和页面区域。

验收标准：

- 所有图表都有 id、页码、区域与图注

依赖：[EXT-02](#ext-02)

### EXT-07

**矢量曲线提取** （🟡 partial · 规模 L）

pdfplumber 的 curves/lines/rects 读矢量路径；坐标轴与刻度文字定位，线性/对数标定；标记几何质心（三角形取顶点均值）；空心标记去重；图例样线过滤；CMYK 颜色；多段子路径合并；刻度文字被转为曲线时的回退。 已完成 v1：坐标框（左下角相交的长线或描边矩形，支持细填充矩形画的轴）、主刻度、刻度标签（含 10 的上标幂次）、线性/对数标定与残差、折线（同样式拼接、被裁剪的线只取框内点、填充轮廓画的线取中线）、标记（按形状/大小分组，三角形按与折线顶点的吻合选择中心约定，描边+填充去重）、误差棒与帽、图例（框、样线、样标）、网格线、文字被转成轮廓时用 OCR 读刻度（可选依赖 pytesseract；少于 3 个标签不标定）。柱状图（按颜色成组，柱顶为值；类别型 x 轴时只标定 y）。私有 39 篇：22 个坐标框、86 条曲线（61 条两轴标定，19 条只标定 y）。待做：剪切路径（不可见的重复曲线）、无左下角的坐标框（只有一条轴、偏移轴）、坐标轴乘数（×10³ 偏移文本）、柱状图、更多真实论文的点级金标准。 8h 轮12：坐标轴乘数——y 轴顶端上方或 x 轴右端的“×10³”（上标）、“×10^-3”、“1e-3”在线性轴上乘到标定（刻度值同步），记入备注；对数轴上找到只记备注不应用；带尾数的“2×10³”不当作乘数；正负测试 8h 第 11 轮：①同一条线在同一位置画两次（被裁剪的不可见副本、浅色描边/光晕）只保留一条并记备注，否则同文比对会把它当成自己的复制；②外移坐标轴（despine/offset：两条轴不相交，竖轴止于横轴起点的左上方 ≤20 pt）也识别为坐标框，框延伸到轴线本身以便找到刻度，标定正确；测试（光晕线、外移轴的数值）；私有 16 篇阴性集曲线仍 0 匹配、自比对照不变。仍待做：只有一条轴的图、更多真实论文的点级金标准 8h 第 22–23 轮：只有一条轴的图——没有找到坐标框时，带 ≥3 个刻度的长横线（或竖线）作为单轴，框向上（或向右）延伸到轴范围内的数据路径；x 已标定、无 y 轴的曲线状态记 x_only（y 为页面高度、任意单位），只有 y 轴的记 y_only；这些曲线不参与跨论文曲线比对；测试（只有 x 轴的光谱峰位、只有 y 轴、普通框图不变、无刻度的横线不算轴）；私有金标准 36 篇（不用 OCR）新增 5 个单轴框，均未标定即不产出可比曲线。仍待做：更多真实论文的点级金标准

验收标准：

- 合成矢量图上点坐标误差 < 0.5%
- 图例样线不进入数据

依赖：[EXT-01](#ext-01), [EXT-06](#ext-06)

### EXT-08

**图片对象枚举、哈希与角色分类** （✅ done · 规模 M）

解码像素 sha256、pHash；按跨页频率与位置过滤页眉/logo；启发式角色分类（实验图/示意图/图表/logo/比例尺）。 2026-12-25（真实论文实测）：图片角色按版面尺寸补充两类——行内公式/符号图片（版面宽或高 < 18 pt 且面积 < 600 pt²）记为 glyph，切片图的细条（< 3 pt，或 < 12 pt 且长宽比 ≥ 8）记为 strip；二者及 overprint 不参与同文与跨论文图片比对（切片图暂不重组比较，记为覆盖局限）。一篇真实论文上同文图片疑点 365 → 7 2026-12-26：新增 strip 重组（见 DET-09），ImageRecord.parts 记录组成的细条

验收标准：

- 期刊页眉被过滤

依赖：[EXT-01](#ext-01)

### EXT-09

**按需第二路径验证 API** （✅ done · 规模 S）

给定单元格或曲线点，用独立路径重新抽取并返回一致/不一致。 已完成 v1（extract/verify + paperaudit verify）：按锚点 bbox 以 600 dpi 渲染并 OCR，独立于文字层；只有 OCR 置信度 ≥80 时才判 disagree，其余记 unreadable。一篇私有回归论文上 12 格：5 agree、7 unreadable、0 误判。小字号表格 OCR 弱，视觉模型第二路径见 EXT-04。 8h 第 22–23 轮：曲线点的第二路径——extract/verify.verify_point：把页面渲染成位图，在矢量路径给出的点周围 1.5 pt 内找墨迹，有则 agree，空白则 disagree（路径被裁剪或为白色），页外为 unreadable；与单元格 OCR 核验（verify_region）合起来覆盖任务所列的单元格与曲线点；测试

验收标准：

- review 模块可调用

依赖：[EXT-04](#ext-04)

### EXT-10

**抽取金标准集与准确率报告** （🟡 partial · 规模 M）

选 20–30 篇论文（不同出版社、单双栏、矢量/位图），标注表格单元格与若干曲线点；脚本输出准确率。已完成：评测工具与指标（含 confident_wrong）、首批 10 篇 17 张表的标注（仓库外）。待完成：人工抽查标注、扩充到 20–30 篇、曲线点标注。 第 10 轮在私有金标准集上实跑（17 张表）：数值单元格 270/323 正确、23 标为不确定、30 缺失、0 个“确信但错误”；16/17 张表形状正确。唯一失败是标注者特意放的压力测试表（每个值带上下标的不对称误差），上下标被拆成多余的行，所有值标为不确定而不是乱读——诚实的失败；合并上下标行是已知局限。

验收标准：

- make extract-bench 输出单元格、数字、曲线点三项准确率

依赖：[EXT-03](#ext-03)

### LED-01

**账本读写层** （✅ done · 规模 M）

已有 schema 与初始化。待做：各表的插入/查询接口、Decimal 存取、批量写入、迁移版本号。 8h 轮7：账本 schema 版本号存于 SQLite user_version（当前 1）：旧版本按迁移表逐级升级，新版本（更新的 paperaudit 写的）拒绝打开而不是误读。 6h 第 10 轮：账本读取接口 query_values（按表、行、列、状态过滤），返回 StoredValue（原文、Decimal 值、小数位、单位、状态、按解析值计算的半格精度），不经 float；测试 8h 第 2 轮：账本写入接口集中到 ledger 模块——insert_document / insert_values（批量 executemany，解析值存 Decimal 的精确字符串，不经 float）/ insert_curves / insert_images / insert_identities，配合已有的 query_values 与 schema 版本迁移；流水线改用这些接口；测试：PSNR 与 1.20E-13、0.0007 等值写入后按 Decimal 原样读回

验收标准：

- 往返测试：写入再读出值与精度不变

### LED-02

**抽取结果入账** （✅ done · 规模 S）

抽取输出写入账本，记录 extraction_method 与 status。 已完成：数值、曲线（标明 vector/raster 来源）、图片（像素哈希、pHash、角色）、图注身份写入账本；ledger 提供 values_in / curves_of / find_raw 查询。

验收标准：

- 一篇论文入账后可按表格/行列查询

依赖：[LED-01](#led-01), [EXT-03](#ext-03), [EXT-07](#ext-07), [EXT-08](#ext-08)

### LED-03

**账本导出（CSV/JSON）** （✅ done · 规模 S）

用于证据包与人工核对。 已完成：paperaudit ledger-csv。 第 7 轮在私有回归论文上实跑验证：ledger-csv 导出 claims/curves/documents/identities/images/values 六张表，列与内容正常。

验收标准：

- 导出文件可被 pandas 读取

依赖：[LED-01](#led-01)

## M-b 单篇深审

**目标**：对一篇论文端到端跑出 findings 与报告（api 与 agent-hosted 两种模式）。2026-12-24 起：本里程碑的检测器与 LLM 任务同时作为 M-g 中 agent 的底线检查和工具

| | ID | 任务 | 规模 | 依赖 | 标签 |
|---|---|---|---|---|---|
| ✅ | [LLM-01](#llm-01) | Provider 接口与适配器 | M | — | llm |
| ✅ | [LLM-02](#llm-02) | LLM 调用缓存与成本记录 | S | LLM-01 | llm |
| ✅ | [LLM-03](#llm-03) | agent-hosted 模式协议 | M | — | llm, ui |
| ✅ | [LLM-04](#llm-04) | verbatim 校验器 | S | LED-01 | llm, ethics |
| ✅ | [LLM-05](#llm-05) | Prompt 库与注入防护 | S | LLM-01 | llm, ethics |
| ✅ | [UND-01](#und-01) | Claim card | M | LLM-01, LLM-03, LLM-04 | understand |
| ✅ | [UND-02](#und-02) | 表格与曲线语义标注 | M | UND-01, LED-02 | understand |
| ✅ | [UND-03](#und-03) | 实验身份抽取 | M | UND-02 | understand |
| ✅ | [UND-04](#und-04) | 指标本体检查 | S | UND-02 | understand, domain |
| ✅ | [DET-00](#det-00) | range.metric_domain | S | — | detector |
| 🟡 | [DET-01](#det-01) | recompute.derived：派生量重算 | M | UND-02 | detector |
| ✅ | [DET-02](#det-02) | physics.bounds：物理与资源约束引擎 | M | UND-02 | detector, domain |
| ✅ | [DET-03](#det-03) | stats.constraints：统计约束 | M | UND-02 | detector |
| ✅ | [DET-04](#det-04) | pattern.grid：网格指纹 | M | UND-02 | detector |
| ✅ | [DET-05](#det-05) | pattern.sequence：序列规律性 | M | UND-02 | detector |
| ✅ | [DET-06](#det-06) | dup.table_rows：重复行与重复区块 | M | UND-02 | detector |
| ✅ | [DET-07](#det-07) | consistency.text_vs_tables | M | UND-01, UND-02 | detector |
| ✅ | [DET-08](#det-08) | dup.curves_intra：同文曲线两两比对 | M | EXT-07 | detector |
| ✅ | [DET-09](#det-09) | dup.images_intra：同文图片查重 | S | EXT-08 | detector |
| ✅ | [DET-10](#det-10) | provenance.baseline_tagging | S | UND-02 | detector, provenance |
| 🟡 | [DET-11](#det-11) | meta.publication_status | S | ACQ-03 | detector |
| ✅ | [DET-12](#det-12) | metric_domain 单位感知 | S | DET-00 | detector, good-first-issue |
| ✅ | [REV-01](#rev-01) | Proposer | M | LLM-01, LLM-03 | review, llm |
| 🟡 | [REV-02](#rev-02) | Refuter（异族模型） | M | REV-01 | review, llm |
| ✅ | [REV-03](#rev-03) | Adjudicator：规则引擎 | M | — | review |
| ✅ | [REV-04](#rev-04) | 人工分诊 CLI | M | REV-03 | review, ui |
| ✅ | [SYN-01](#syn-01) | Root cause 合并 | M | REV-03 | synthesis |
| ✅ | [SYN-02](#syn-02) | 意图维度与方向统计 | M | SYN-01 | synthesis |
| ✅ | [SYN-03](#syn-03) | REPORT.md 与 report.json | M | SYN-02 | synthesis, docs |
| ✅ | [SYN-04](#syn-04) | 证据包 | M | SYN-03, LED-03 | synthesis |
| ✅ | [SYN-05](#syn-05) | 索取原始数据信件草稿 | S | SYN-03 | synthesis, ethics, good-first-issue |
| 🟡 | [ORC-01](#orc-01) | 编排状态机 | L | LED-02, REV-03 | orchestrator |
| ✅ | [ORC-02](#orc-02) | 审计日志接入 | S | ORC-01 | orchestrator |
| ✅ | [ORC-03](#orc-03) | paperaudit run：单篇端到端 | M | ORC-01, SYN-03 | orchestrator, ui |

### LLM-01

**Provider 接口与适配器** （✅ done · 规模 M）

Anthropic、OpenAI、OpenAI 兼容、Ollama；JSON schema 结构化输出；重试与超时；按角色（annotator/proposer/refuter）配置。 已完成：Anthropic（tool 结构化输出）、OpenAI 及兼容接口（含 Ollama，经 OPENAI_BASE_URL）、FakeProvider；按角色从环境变量选择。 轮15：新增 scripted provider（PAPERAUDIT_PROVIDER=scripted + 各角色 SCRIPT 文件）：按顺序或按提示词中的文本（when）回放预写答复，无模型、无网络即可端到端试跑 api 模式；--agent api 缺少 provider 配置时给出明确错误而不是堆栈。

验收标准：

- 用假 provider 的单元测试覆盖全部接口

### LLM-02

**LLM 调用缓存与成本记录** （✅ done · 规模 S）

按 prompt 哈希缓存到 logs/llm_cache/；记录模型 id、token、费用估计。 已完成：按 (provider, model, prompt, schema) 哈希缓存到 logs/llm_cache/。待做：token 与费用记录。 8h 轮7：记录每次 LLM 调用的模型、token（Anthropic usage / OpenAI usage）、是否命中缓存，写入 llm_usage.jsonl（CachedProvider 与 agent api 循环都写）；费用只按用户通过 PAPERAUDIT_PRICES 提供的价格表（模型 → 每百万 token 输入/输出价格）估算，工具本身不附带任何价格（会变，且属于凭记忆写的数字），未配置时费用为 unknown；paperaudit costs 同时汇总 LLM 用量。

验收标准：

- 重跑同一案例不产生新调用

依赖：[LLM-01](#llm-01)

### LLM-03

**agent-hosted 模式协议** （✅ done · 规模 M）

工具把待理解任务写到 annotations/tasks/（含 schema 与原文片段），agent 写 JSON 到 annotations/answers/；CLI：paperaudit tasks list / show / submit；校验失败给出可操作的错误信息。 已完成：annotations/tasks/*.json（含 prompt、schema、答案路径），paperaudit tasks list/show/submit；下次运行时与 api 模式同样校验。 2026-12-24 方向调整：agent-hosted 协议需从“逐题填 JSON”扩展为“agent 调用工具做开放式调查”（AGT-03）。 轮5：agent 工具结果中出现面向审稿人/AI 的指令时，结果附 notice 提醒 agent 不要执行、可上报（复用 LLM-05 的 HIDDEN 模式）。 轮11：prompt 版本化：agent 初筛/深挖提示词按内容哈希得到版本号（PROMPT_VERSIONS），每条 agent 疑点记录 extra.prompt_version（hosted 模式记录交给 agent 的那一版），每个 LLM 任务文件记录 prompt_version；CORPUS.md 注明当前提示词版本及产出疑点所用的版本，便于比较与调优不同提示词。 8h 轮3（盲跑暴露）：论文集与单篇报告列出从未回答的理解层任务（如表格视觉复读），说明依赖它们的检查没有运行；回答后重跑即消失。

验收标准：

- 用 Claude Code 或 Codex 完成一篇论文的 claim card 全流程

### LLM-04

**verbatim 校验器** （✅ done · 规模 S）

每条 LLM 标注必须引用原文片段，且片段能在文档中定位（容忍空白差异）；否则丢弃并记录。 已完成：quote 字段归一化（空白、断行连字符、大小写、Unicode 减号）后必须出现在原文中，否则丢弃该项并计数。 8h 轮2（盲跑暴露）：有的 PDF 文本层丢了词间空格，正确引语会被拒。quote_in 在常规匹配失败后，对去掉空白后不少于 20 个字符的引语做无空白匹配；短引语不放宽。

验收标准：

- 伪造引文的标注被拒绝

依赖：[LED-01](#led-01)

### LLM-05

**Prompt 库与注入防护** （✅ done · 规模 S）

prompt 版本化；论文文本放在明确标记的不可信区块；论文中针对审稿人/AI 的指令记为 finding 而非执行；禁止向模型索要文中不存在的 DOI/数字。 已完成：论文文本放在 <paper> 区块并声明为数据；禁止补充原文没有的数字/DOI/引文。待做：prompt 版本化、隐藏指令检出为 finding。 隐藏指令检出 v1：论文中针对审稿人/AI 的指令写成 finding。 第 9 轮：agent 答复经 schema 校验和引文校验后才生效；未引用原文的条目被丢弃并记入 llm_log。 2026-12-24 方向调整：agent 能读全文并调用工具，论文中的注入指令风险更高；工具输出与论文文本一律按不可信输入处理（AGT-01/02）。 6h 第 4 轮：新增 text.hidden_text.v1——读者看不见的文字（白色填充、小于 1.5 pt）里出现针对审稿人/AI 的指令措辞，记 major（同一句不再由文本检测重复报）；看不见但不是指令的文字（深色背景上的白字页眉、图内标注）不报；合成正负测试；私有约 45 篇真实 PDF 上 0 误报（检出的白字均为页眉色带等） 8h 第 2 轮：prompt 版本化收尾——Task.prompt_version 对固定部分（系统提示、指令、答复 schema）求哈希，不含论文摘录；任务 id 纳入答复 schema（schema 改变不会复用旧形状的答复）；每次解析在 llm_log 记录 prompt_version；agent 提示词已有 PROMPT_VERSIONS 与版本键。至此本任务各项（不可信区块、禁止补造数字/DOI、隐藏指令检出、版本化）均完成；测试

验收标准：

- 含隐藏指令的测试 PDF 产生 finding，模型行为不受影响

依赖：[LLM-01](#llm-01)

### UND-01

**Claim card** （✅ done · 规模 M）

核心结论、支撑每个结论的数字/表/图、每个指标的好方向、数据性质（实测/拟合/模拟/引用/推导）。 已完成 v1：claim card（主要结论、逐字引文、依赖的表/图、指标与好方向、本文方法名）；报告列出结论，落在其依赖表/图上的 finding 标为 core。 2026-12-24 方向调整：claim card 保留，作为 agent 初筛与深挖的工具/输入；注意现在只读截断正文，agent 深挖需能读全文（AGT-01）。 8h 第 15 轮：逐项核对后结项——claim card（主要结论、逐字引文、依赖的表/图、指标与好方向、本文方法名）、落在依赖表/图上的 finding 标为 core、数据性质（本轮由表格文字确定，见 UND-02）均已完成；作为 agent 初筛与深挖的输入

验收标准：

- 私有回归集中每个案例的核心主张被正确识别

依赖：[LLM-01](#llm-01), [LLM-03](#llm-03), [LLM-04](#llm-04)

### UND-02

**表格与曲线语义标注** （✅ done · 规模 M）

method / dataset / metric / condition；本文方法还是对照方法；数据性质。 已完成 v1（表格）：LLM 标注本文方法的行/列与各列指标，只填补规则未能确定的标签（label_source=llm），不存在的行列名被拒绝；依赖 LLM 标签的 finding 需人工复核。待做：曲线语义、数据性质。 第 9 轮 agent-hosted 实跑：表格标注答复（本方方法行、各列指标与方向）正确写入账本；故意提交不存在的行名，被现有检查拒绝并写进报告。发现 MAE、RMSE、MSE、MAPE、max error 不在指标本体里，标注被丢弃；已加入 metrics.yaml（均 ≥0、越低越好），并让 text_vs_text 把别名和缩写归为同一指标。注入基准干净论文误报仍为 0/40。 2026-12-24 方向调整：表格标注保留为 agent 可调用的工具。 8h 第 15 轮：数据性质（表格）——账本中每个表格值的 data_nature 以前一律为 unknown；现在按表格自身的文字确定：行或列带引用标记/et al. → cited，列头/行标签写明 simulated/theoretical/calculated/DFT/FEM/nominal 等 → simulated，fit/regression → fitted，平均/合计/比值/Δ → derived，measured/experimental → measured；表注只在不矛盾时决定（同时写 simulated 与 measured 则不猜，保持 unknown）；测试。仍待做：曲线语义 8h 第 19 轮：曲线语义——账本 curves 表新增 data_nature（schema 版本 2，旧账本自动迁移、新建账本不重复加列）：图注只写一种性质（measured / simulated / fitted 等）时给全部曲线；同时写实测与模型（如 measured (symbols) and simulated (lines)）且图中确有散点与线时，散点记 measured、线记模型性质；否则 unknown，不猜；测试（含旧账本迁移）。表格数据性质见轮15

验收标准：

- 金标准集上标注准确率报告

依赖：[UND-01](#und-01), [LED-02](#led-02)

### UND-03

**实验身份抽取** （✅ done · 规模 M）

sample / material / instrument / distance / temperature / date / run，写入 identities 表，并检查正文、图注、SI 之间的冲突。 已完成 v1（detectors/identity，确定性）：每个图/表从图注与只引用它的句子中取距离、温度、材料牌号；图注与引用句同类取值不相交即报 identity_conflict；dup.curves 的跨图相同数据按面板字母对照图注身份，不同则 critical + P。待做：LLM 辅助抽取、正文/SI 方法段、图例文字。 第 8 轮在私有集 40 篇上实跑验证 identity.conflict，修了三类问题：① 'Fig. S2 shows …' 这类以图号开头的引用句被当成图注丢弃；② 句子切分在 'Fig.' 后遇大写字母（如 'Fig. S1'）即断句，补充材料图的引用全部丢失（text_refs、fractions 共用此切分，一并修复）；③ 形如数字-字母-数字的牌号（如 5A06）不被识别。同时压低误报：温度统一换算为 K、纳米级长度（波长、特征尺寸）不作身份事实、裸四位数只在材料词旁才算牌号、千分位逗号、2% 容差、比较句（similar to / increased to 等）不比距离和温度、数值条件冲突降为 minor。全库命中从 20 降到 3（1 个预期命中，2 个已解释的 minor 误报）。 2026-12-24 第 3 轮：与年份同形的合金牌号（2014、2024、2219 等）在紧邻材料词时（alloy 2024、2024 aluminium、2024-T3）识别为牌号，“in 2024”仍是年份。私有 40 篇身份扫描结果不变（3 条：1 个真实冲突 + 2 个已解释的 minor）。 2026-12-24 方向调整：实验身份事实改为：正则抽取 + agent 提议（须带原文引语），由代码比较（AGT-01/02）。 轮10：agent 提议身份事实 → 代码核验：record_identity 工具（材料/距离/温度/样品/仪器/数据集/日期）只接受逐字引语，且引语须在原文、须点名该图/表、须包含该值，否则拒绝并说明原因；核验通过的写入 agent/identities.json（label_source=agent）。测试覆盖四种拒绝（值不在引语、引语不在原文、引语没点名该项、类别非法）。 8h 第 17 轮：补齐最后两项——① 图例文字：图区域内（图注除外）印出的文字作为独立来源，与本图图注比较材料与温度，不相交报 minor（identity.legend_text）；② 方法段：识别 Materials and methods / Experimental 等标题到 Results/Discussion 之间的段落，图注里出现、但方法段与正文都没提到的材料牌号报 minor；同时把以 0 开头或五位的纯数字（编号、刻度）排除出牌号。LLM 辅助抽取已由 record_identity（轮10）完成。52 篇真实论文 0 新命中，私有 11 篇稳健性结果不变

验收标准：

- 同一论文中材料或条件标签冲突被检出

依赖：[UND-02](#und-02)

### UND-04

**指标本体检查** （✅ done · 规模 S）

同名不同义的指标（如 mIoU 与类别平均准确率）；与 metrics.yaml 对齐。 已完成 v1（metric.ontology）：表头指标与图注/引用句中可混淆指标（IoU vs 准确率、PSNR 变体、ADEV vs MDEV/TDEV、mAP vs AP50）同时出现时提示。 6h 第 6 轮：验收已满足——指标混用（如 mIoU 与类别平均准确率）作为 metric.ontology 提示而非数值矛盾，见 tests/test_benchmarks.py::test_metric_ontology 8h 第 6 轮：6h 第 6 轮已记验收满足（指标混用以 metric.ontology 提示，测试 test_metric_ontology），此次结项

验收标准：

- 指标混用被提示，而不是被当作数值矛盾

依赖：[UND-02](#und-02)

### DET-00

**range.metric_domain** （✅ done · 规模 S）

取值超出指标可能范围；舍入区间判定；方向标签。 轮14：新增 tests/test_registry.py：源码中每个带 @register 的检测器都必须在“只 import pipeline”的新进程里出现在注册表中——防止检测器只在某个测试导入时才注册（轮13 发现的缺陷）；已验证去掉导入时该测试失败。

验收标准：

- 已实现并测试

### DET-01

**recompute.derived：派生量重算** （🟡 partial · 规模 M）

均值、SD、比值、百分比、汇总行、排名（含并列）、由分量反算的派生量；舍入区间算术；报告值与重算值的方向。 已完成 v1：Average/Mean/Total/Sum 汇总行与汇总列，区间算术，空单元格（/、—）跳过，中位数/几何平均/全表均值/截断四种良性解释，方向标签。待做：比值、百分比、排名、SD 复算。 8h 轮15：recompute.change_columns.v1——表头写明差值/变化率/比值（improvement、gain、reduction、Δ、ratio、speed-up…）的列，用同表其他每对数值列在 8 种公式下重算（区间运算，三格印刷精度）；公式由数据推断：须重现 ≥⅔ 行（且 ≥3 行）才采用，未被该公式重现的行报 minor；没有公式重现足够多行则不计入已测（公式未知≠通过）。私有 40 篇 0 适用 0 命中；合成正负 fixture（四舍五入、差值、比值、无规律、无表头提示） 8h 轮16：表格检测器共用的 cell_interval 不再给上下界/近似格（<0.31、≥2、~0.31）精确区间——recompute.derived、change_columns、stats 等不会把界限当成精确印刷值；“均值 ± SD” 格保留其均值；私有回归 13/13 6h 第 5 轮：标准差行（SD/Std/σ/standard deviation）按样本（n−1）与总体（n）两种定义重算，容差 = SD 的印刷半格 + sqrt(Σh²)/sqrt(n−1)（各值舍入对 SD 的最大影响）；两种都不符才记 minor；正负测试 6h 第 15 轮：派生量重算扩展到 F1 与 Dice（见 recompute.f1_dice.v1） 2026-12-26：change_columns 的列头提示词改为整词匹配（“Duration”中的“ratio”、“different”中的“diff”曾触发重算，在真实论文上误报 2 条） 2026-12-26（续）：recompute.derived 不再把描述统计表（每个变量一行，列为 Min/Max/Mean/SD 等 ≥2 个统计量）中的 Mean 列当成同行 Min 与 Max 的平均——在真实论文表格上的误报；测试

验收标准：

- 合成表格中注入的汇总行错误全部检出
- 舍入范围内的差异不报

依赖：[UND-02](#und-02)

### DET-02

**physics.bounds：物理与资源约束引擎** （✅ done · 规模 M）

安全的表达式求值器（不用 eval）；physics.yaml 规则；输入量带单位换算；缺输入则 not_run。 已完成 v1：安全表达式求值（ast 白名单）；physics.yaml + config/domains/*.yaml 规则包；物理量来自正文模式抽取或 quantities.yaml（人/agent 填写，引文须在原文中）；缺输入记 not_run 并列出缺哪些；多个取值时只有所有组合都不满足才报；unless 正则表示文中已说明的良性机制。 理解层新增 quantities 任务：列出规则缺的物理量，LLM/agent 只给原文写明的值并附引文，写入 quantities.yaml（人填的保留），引文不在原文的被引擎拒绝。 8h 第 5 轮：逐项核对后结项——安全表达式求值（ast 白名单，无 eval）、physics.yaml 与领域包规则、输入量按规则中的单位表换算到基本单位、缺输入 not_run 并列出、多取值全部组合不满足才报、unless 良性机制、quantities 任务（引文须在原文）均已完成

验收标准：

- physics.yaml 中每条规则有正反 fixtures

依赖：[UND-02](#und-02)

### DET-03

**stats.constraints：统计约束** （✅ done · 规模 M）

min ≤ mean ≤ max；标准差上界的一组不等式（样本/总体两种定义）；p 值可达性；卡方/t 检验复算；全部带舍入区间。 已完成 v1：min/mean/median/max/SD 组（按表头前缀或连续行），顺序约束与 SD ≤ (max−min)/√2。待做：p 值可达性、卡方/t 检验复算、样本/总体两种 SD 定义。 6h 第 7 轮：新增 consistency.stat_tests.v1（statcheck 式）——正文中 t(df)、F(d1,d2)、χ²(df)、r(df)、z 与 p 的报告，用标准库实现的正则化不完全 Beta/Gamma 函数重算 p（与 scipy 一致到 1e-6），在统计量的舍入区间上取范围；p 落在范围外记 minor，跨越 0.05 的显著性判断反转记 major；明确写了单尾才按单尾算；正负测试；私有约 45 篇工程类真实 PDF 上 0 处适用（这类论文很少报告检验） 6h 第 14 轮：描述统计表（Min/Mean/Max/SD 或 Best/Mean/Worst/Std）的一致性由 domain.run_statistics.v1 覆盖：均值须在最小与最大之间、零 SD 与零极差互相一致 6h 第 17 轮：stat_tests 支持科学计数法的 p（p = 3 × 10^-4、1.2e-5、10−6），末位单位由数值解析器给出；以前这些报告根本没有被匹配，不计入已测；解析失败的不计入已测；测试（相符、不符、显著性反转） 8h 第 6 轮：逐项核对后结项——顺序约束与 SD 上界（v1）、p 值可达性与 t/F/χ²/r/z 复算（consistency.stat_tests，含科学计数法的 p）、样本/总体两种 SD 定义（6h 第 5 轮）、Bhatia–Davis 与 √n 界、运行统计（domain.run_statistics）均已完成并有测试

验收标准：

- 合成数据上无误报；注入违例全部检出

依赖：[UND-02](#und-02)

### DET-04

**pattern.grid：网格指纹** （✅ done · 规模 M）

拟合或测量值到最近整数/整角度/整步长的距离分布；以同文其他数据为对照组；给出与对照组的差异。 8h 轮2（盲跑暴露）：极坐标网格检查只以坐标原点为圆心，测量坐标系里的孔阵不在原点就会漏掉。现依次尝试原点与点集质心（对称网格的质心即圆心），描述中写明圆心；阴性对照：随机散点与加了 2 µm 量级噪声的网格均不命中。注：本检测器最初由与盲测同一案例线的经验写成，盲测中工具侧并非完全盲。 2026-12-25：方向向量网格检查支持转置表（l/m/n 为行、每列一个向量，标签在行键或首格）与缩放向量（如 ×1000，只看方向，取 arccos(n/|v|)）；配合细空格数字合并后在一篇真实论文上按设计检出（注意：该修复是在看过该案例的说明后做的，不算盲测）；随机向量的对照表不报；合成正负测试 6h 第 17 轮：网格与序列检测的末位单位改由 cell_unit 给出（含指数：2.1E-13 → 1e-14），以前按尾数小数位数算，科学计数法列的单位会错 13 个数量级；测试；私有 11 篇结果不变 8h 第 8 轮：补上同文对照组——极坐标网格命中时，把同一批 x 与 y 值在行间重新配对 20 次（固定随机序列）再测，若 ≥2 次也落在网格上，说明规律来自数值的印刷格式而非各行的几何关系，降为 minor 并在良性解释中写明；真实案例对照 0/20，保持 major。倾角网格不用重新配对对照：倾角相近的向量互换分量后角度几乎不变，这样的“对照”不是零假设（在真实案例上会把真信号错误降级），改由已有的偶然概率给出；测试

验收标准：

- 合成的'生成数据'被检出，真实测量噪声不被误报

依赖：[UND-02](#und-02)

### DET-05

**pattern.sequence：序列规律性** （✅ done · 规模 M）

重复测量序列的相邻差分、游程检验、自相关、锯齿与周期；读图数据须考虑读数误差。 8h 轮14：端点离群——沿单调坐标列（左侧最近的单调列或数值行键，排除 1…n 序号）取样的 ≥6 点列，首/末点相对其余点直线拟合的残差超过其余点散布的 8 倍（及印刷精度）且超过其水平的 15% 才报（全正时还须在对数空间同样离群，排除指数增长）；排除合计/平均行与重复的坐标列（T、T [2]…）；minor/open。私有回归集 E09 由此检出，回归 13/13；私有 40 篇 22 处适用、仅此 1 处命中；合成正负 fixture 6h 第 18 轮：端点离群再加一道对数–对数检验——全正且坐标轴为正时，端点须在 log–log 下也离群才报，排除 Allan 偏差对 τ 这类幂律列（注入基准干净样本中出现的误报）；测试；私有回归 13/13、私有 11 篇不变 2026-12-26：pattern.formula_fit 把由轴列派生的列（表头为 Δ/差值/比值/归一化/开销等，或与轴列斜率 ±1 的直线，即“值 = 轴 − 常数”）视为计算所得（说明为良性 info），不再作为“测量值恰在直线上”的疑点；在真实论文“∆ Mem (MiB)”列上的误报；测试 8h 第 9 轮：补上游程检验——同一批编号重复测量（≥10 次）在中位数上下交替的次数，用置换检验（把同一批数值随机重排 20000 次，与分布无关，舍入与偏态无需建模）比较，p < 0.001 记 minor（交替装置——两个传感器、两个扫描方向——为良性解释）；与锯齿检测同时命中时只报锯齿。至此相邻差分/锯齿与周期（sawtooth）、游程/交替、端点离群、读图数据按绘图分辨率计步均完成；正相关（漂移）属物理常见现象，不作为信号。测试；52 篇真实论文的表格干净变体上无新增命中

验收标准：

- 合成锯齿序列被检出，独立噪声序列不报

依赖：[UND-02](#und-02)

### DET-06

**dup.table_rows：重复行与重复区块** （✅ done · 规模 M）

表内、跨表按实验条件对齐后的重复行与连续重复区块；用表内确定性关系做反证；同条件合理复报单独标记；按 root cause 合并。 已完成 v1：表内与跨表完全相同的数值行（≥3 个信息量足够的单元格）、表内相同列；同标签记为 explained_benign。待做：按实验条件对齐、连续重复区块、root cause 合并。 8h 轮13：连续重复区块——≥3 行连续行在别处（同表不重叠或他表）逐行完全相同、合起来有信息量即报一条（不同标签或条件 → major candidate；标签与条件都相同 → 良性 info）；单行太短不够独立报告的区块也能抓到；区块内的逐行重复对不再另报（root cause 合并）；正负测试含常数表不自配 8h 第 5 轮：逐项核对后结项——表内与跨表重复行、连续重复区块、按 root cause 合并均已完成；“按实验条件对齐”实现为：图注/表注中的条件（数值条件与样品/材料/数据集标识）决定同值行是合理复报（条件相同 → 良性）还是疑点（条件不同 → major candidate），表内确定性关系（重算）另由 recompute 系列反证 8h 第 10 轮（追加）：表内部分重复行——两行在双方都印了数字的每一列上都相同（≥3 个、信息量足够），只是一行多出另一行留空的格（如每组只印一次的值、多加的一列），以前精确匹配查不到；现记 minor candidate（标签相同则良性）；测试

验收标准：

- 同条件跨表复报不被当作问题

依赖：[UND-02](#und-02)

### DET-07

**consistency.text_vs_tables** （✅ done · 规模 M）

摘要、正文、结论中的数字逐个对回表格和图；比较方向性陈述（如'更低'）与表格实际。 已完成 v1：摘要/结论中的数字若等于汇总行的重算值而表格印的是另一个数，则在汇总 finding 上记良性解释（排印错误）并降为 minor；有 claim card 时，结论引文中的数字在表格值与重算值中都找不到则记为待查（insufficient_evidence）。待做：方向性陈述（更低/更高）、图中数值。 v2（text_refs）：句子引用了某个表/图时，句中数字须出现在该表（印刷值、表头、行键、图注）或该图的已标定曲线（±3%）中，否则记 insufficient_evidence；未抽取的来源跳过。待做：科学计数法（10^-13）、派生量（比值/百分比变化）识别。 第 7 轮：新增 consistency.text_vs_text.v1（detectors/text_text.py）：同一指标在相距较远的两段文字里给出不同的值（超出印刷精度），且两段旁边的伴随指标数值完全相同（同一实验）才配对；同一段内的对比（基线列表）和近似值不配对。私有集 40 篇 PDF 上只命中 1 处，正是回归集里预期的那一处，其余 39 篇 0 命中。附合成正负 fixture。 8h 轮9：正文数字解析新增裸 10 的幂（10^-13、10**-13）与压平指数标注，文本-表格对照可比较科学计数法写法的数值（经 numparse）。 8h 轮12：方向性陈述 v1（consistency.text_direction.v1）：句中在比较词前后各点名表中一行、引用该表（或全文只有一张表）、点名一列（或表中只有一列数值）、两格状态 ok，且印刷值在精度外与“更低/更高”矛盾（带符号与取绝对值两种读法都矛盾才报，负数节省率等不报）→ candidate/minor；“更好/更差”依赖指标方向，未检查；未满足条件不计入 n_tested。私有集 40 篇：0 命中、0 条适用（条件严格，覆盖低，如实记录） 8h 轮13：派生量识别——句中有“降低/提高/超过/by…”或“倍/ratio”等措辞时，文本数字若等于所引表格两印刷值的百分比变化、比值或差值（按文本数字的印刷精度），视为派生量不再报“来源中找不到”；无措辞或无匹配仍照报；不用曲线读数 8h 轮14（#36 复核 P1）：方向检测修正——句子引用了别的表/图（含未抽取的）时绝不改用已抽取的表；否定、条件、假设语气（not/no/if/whether/would…）不检查；被比较的量必须在比较词附近点名且是该表的一列（“更高速度”不再对照误差列）；不满足的不计入 n_tested；复核给出的四个反例与正负对照都有测试 8h 轮16（#36 复核 P1）：方向检测改用显示区间（科学计数按指数缩放：2.0e-3 为 ±5e-5），两区间在错误方向上分离（带符号与取绝对值都分离）才报；带 <、>、~、±、括号不确定度的格不比较、不计入已测；复核两例、缩放等价、正确陈述与区间重叠都有测试 2026-12-25 第 1 轮（6h）：判断“是否为压平的表格文字”时先去掉数字两侧的括号与分隔符（“(0.079,” 这类成对数值表），一篇真实论文上 66 条“来源中找不到”的噪声 → 0；测试 6h 第 16 轮：修复正文科学计数法的精度区间——“9.4 × 10^-13”按小数点后字符数算末位单位得到 1e-10，几乎与任何小量都“匹配”，正文引表的科学计数法数字因此从不报；现由数值解析器给出末位单位（1e-14）；回归测试（数值不符被报、相符不报）；私有 11 篇结果不变 8h 第 5 轮：逐项核对后结项——摘要/正文/结论数字对回表与图（text_refs，图按已标定曲线 ±3%）、方向性陈述（text_direction，按显示区间）、科学计数法（6h 第 16 轮修正精度）、派生量（比值/百分比变化）、相距较远的同一指标不一致（text_text）均已完成并有测试

验收标准：

- 正文'SD 更低'而表格更高的合成案例被检出

依赖：[UND-01](#und-01), [UND-02](#und-02)

### DET-08

**dup.curves_intra：同文曲线两两比对** （✅ done · 规模 M）

公共网格重采样后逐点比较；阳性对照（同一数据合法画两次）与阴性对照；报告吻合点数。 已完成 v1：已标定矢量曲线两两比对（按 x 匹配，容差 1.5 个 PDF 点的分辨率，≥90% 且 ≥5 点吻合）；同一面板内线与其标记不比。私有 39 篇 375 对，0 误报。 v2：位图数字化曲线也参与比对；标记曲线的局部吻合（在共同 x 上，扣除两面板标定的公共偏移后 ≥4 个不同值的点重合，且其余点明显分开——逐渐收敛的曲线不算），并以同文其他标记曲线对为阴性对照报告最大偶然重合数；整条曲线在标定偏移内一致也算整体复制。待做：时间平移/缩放后的复制、跨文档（FP-02）。 6h 第 6 轮：同文曲线的缩放复制——共享 x 位置 ≥10 处、y_b = k·y_a + c（k ≠ 1）且残差不超过绘图分辨率的 1.5 倍、并且曲线本身有噪声（二阶差分中位数 > 3 倍分辨率；光滑曲线可能本来就成比例，排除）时记 minor（单位换算/归一化为良性解释）；y 范围不必重叠；已按整条或部分匹配报告的对不重复；测试 8h 第 6 轮：逐项核对后结项——同文曲线两两比对、局部吻合与偶然重合对照、时间平移复制（shift_match，T1-02/T2-03）、缩放复制（6h 第 6 轮）、跨文档比对（FP-02）均已完成并有测试 加时第 2 轮：缩放复制的退化情况——目标曲线在自身分辨率下近乎平直（变化幅度 <10 个分辨率单位，如 y=1 的参考线）时，任何曲线都能以近零斜率“拟合”它，不再判为缩放复制；真实私有论文上由新描出的参考线触发的 1 条误报因此消失；测试

验收标准：

- 合成复制点被检出；不同曲线不报

依赖：[EXT-07](#ext-07)

### DET-09

**dup.images_intra：同文图片查重** （✅ done · 规模 S）

精确哈希与 pHash（8 个方向）；只比较实验类图片。 已完成 v1：整张图像精确/近似（pHash ≤6 位，8 个方向）重复，排除 logo、装饰图和图表类位图；面板级裁剪复用留给 T1-03。 8h 轮2（一次独立盲跑暴露）：面板比对按像素尺寸取 PDF 图像对象，同一页两张同尺寸图片都映射到第一张，结果自己和自己比、报出假的 major 图片复用。现按尺寸+最近边界框为每条记录分配不同的图像放置，并跳过自比；新增单元测试。 2026-12-25（真实论文实测暴露）：①同页两张像素尺寸相同的图片，解码时都取到第一张的像素，不同照片被判为完全相同（一篇真实论文上 1 条假“重大”）——现按位置、否则按内容流顺序取对应图像；②审稿版 PDF 把每页重复印 2–3 次（文本层“SSSeennss…”），同一图片在几乎同一位置重画、有时以不同尺寸重新编码，被当成复用（对照论文 510 条）——同页近同位置、感知哈希相同的重画记为 overprint，不参与比对；③同一图内“相似但非像素相同”的面板（同一物体的逐步处理序列）记为良性 info。对照论文 510 → 42（剩余多为同一孔的照片出现在不同处理步骤的图中，需人看图注）；合成测试三项 2026-12-25 第 1 轮（6h）：行内公式图片与切片图细条不再参与比对（见 EXT-08）；一篇真实论文 365 → 7 6h 第 2 轮：同一组重复图片合并为一条（并查集按图片分组，列出全部图片与成对证据，严重度取最高；良性对保持原样）——一篇真实论文 42 → 4 组；相邻页同一位置像素相同的图片（排版器在邻页放置的裁剪副本）记为 page_spill 不参与比对——另一篇 7 → 0；测试 2026-12-26：切成细条的图（一些排版软件把照片拆成几十条 1–3 pt 的带）现在按条重组：同页上首尾相接、另一轴两边对齐的 ≥3 条按原生像素拼回一张图（上下叠或左右排），像普通图片一样计算哈希并参与整图与面板比对；细条本身仍不比对；拼完仍很细（< 20 pt，如色标）的丢弃；细条的判定移到“过小”规则之前，否则这些带被当装饰丢掉、无法重组；测试（切片照片与其整图副本匹配、无关切片不匹配、散落细线不拼、两条相同色标不报）；私有 11 篇：一篇的 3 张切片图被重组，无新增误报 8h 第 8 轮：逐项核对后结项——精确像素哈希与 8 方向 pHash、只比较实验类图片（排除图表、logo、装饰、行内公式图、细条、套印与邻页副本）、同组重复合并、切片图重组后参与、面板级比对（OpenCV 可用时）均已完成；局部裁剪复用另由 T1-03 负责

验收标准：

- 合成镜像/旋转复制被检出

依赖：[EXT-08](#ext-08)

### DET-10

**provenance.baseline_tagging** （✅ done · 规模 S）

基线表逐格标注：自己跑的 / 引用的 / 未说明；未说明的进入 M6 队列。 已完成 v1（provenance.baseline_tagging）：比较表中方法行若无引用、正文也没说重跑或照抄，记 provenance minor。 轮13 修复：provenance.baseline_tagging、metric.ontology、domain.optimisation 三个检测器所在模块从未被包导入，只有直接 import 它的测试才会注册——真实 CLI 运行里这三个检测器从来没跑过，且测试全集与单独运行结果不一致。现已在 detectors/t0 中导入；同时修正 baseline_tagging 把 Average/Mean/Std 等汇总行当作“比较方法”的误报（新增阴性测试）。启用后：注入基准干净论文 0/40 不变，私有回归 12/13 不变。

验收标准：

- 每个对照方法的数值都有来源标签

依赖：[UND-02](#und-02)

### DET-11

**meta.publication_status** （🟡 partial · 规模 S）

撤稿、更正、关注声明、PubPeer 讨论、版本差异写成 finding。 已完成 v1：case run 在有 DOI 且设置 PAPERAUDIT_MAILTO 时查询并写成 publication_status finding；否则在 state.json 记录未运行原因。

验收标准：

- 撤稿论文生成 publication_status finding

依赖：[ACQ-03](#acq-03)

### DET-12

**metric_domain 单位感知** （✅ done · 规模 S）

比例与百分比自动换算；单位缺失时降级为提示。 已完成：合并外部贡献 #113（重排为 #143）：百分比/比例单位换算，无单位时两种尺度都越界才报 major，否则 minor。 验证（第 6 轮）：注入基准发现回归——无单位的百分比指标只要两种读法（0–100 / 0–1）结论不同就报 finding，40 篇干净合成论文里 5 篇共 108 条误报。修正：只有两种读法都越界才报；另加按列检查（同一列混用 0–1 与 >1 的值才报 minor）。修后误报 0/40，检出率不变。附正负 fixture。

验收标准：

- 0–1 与 0–100 两种表示都能正确判定

依赖：[DET-00](#det-00)

### REV-01

**Proposer** （✅ done · 规模 M）

把 detector 命中写成 finding（锚点、观察、期望、良性解释）；通读全文提出方法类问题（循环验证、测试集泄漏、真值循环）。 已完成 v1：理解层 method_review 任务让 LLM/agent 列出方法问题（测试集泄漏、循环验证、真值循环、用未知量归一化、结果驱动的选择、基线条件不可比、过度声称），每条须有原文引文（不在原文即丢弃），落为 methodology/minor/candidate，需人工确认；LLM 不给严重度和意图判断。 2026-12-24 方向调整：开放式“提出问题”改由深挖 agent 完成（AGT-03）；现有 method_review 固定任务保留，作为初筛和深挖的输入之一。 8h 第 17 轮：逐项核对后结项——检测器命中统一写成带锚点、观察、期望、已试良性解释、缺失项的 finding；方法类问题由 method_review 任务（须带原文引语）与深挖 agent（AGT-03）提出，经证据核验层落地，不给严重度与意图判断

验收标准：

- 每条 finding 通过 schema 与 verbatim 校验

依赖：[LLM-01](#llm-01), [LLM-03](#llm-03)

### REV-02

**Refuter（异族模型）** （🟡 partial · 规模 M）

寻找良性解释；只能添加 CONTESTED 与理由；单家族时降级并在报告注明。 已完成 v1：refuter 角色（api 模式用 PAPERAUDIT_REFUTER_PROVIDER 指定另一家模型；agent-hosted 由 agent 回答）为每个 open finding 找良性解释，只能标 CONTESTED 并给理由（触发 require_human），不能删除或降级；同族模型在报告中注明。 第 9 轮 agent-hosted 实跑发现并修复：refuter 的论文摘录只认锚点 locator 以 Table/Fig 开头，文本类 finding（text citing Fig. N、text_vs_text）全部退回论文开头 2500 字，refuter 看不到被质疑的句子（10 个中 4 个摘录里根本没有那个数）。现按每个锚点的原文引文定位（容忍换行），多锚点各取一窗；修复后全部摘录含被质疑的数。实测 agent 提交的 contested 答复写回 finding 的 refuter 字段，并如实标注'与注释者同族'。 2026-12-24 方向调整：反驳对象扩展到 agent 深挖产出的每条疑点（AGT-08）。

验收标准：

- refuter 无法删除 finding（测试）

依赖：[REV-01](#rev-01)

### REV-03

**Adjudicator：规则引擎** （✅ done · 规模 M）

rules.yaml 中每条规则对应一个具名函数（不用 eval）；版本戳；每条规则单测。 已完成：rules.yaml 规则按 id 对应具名函数（不用 eval），记录规则版本与触发的规则；新增 llm_labels 规则。

验收标准：

- 同一输入总是得到同一裁决

### REV-04

**人工分诊 CLI** （✅ done · 规模 M）

逐条查看 finding（含页面截图路径）：确认 / 误报 / 需原始数据 / 备注；决定持久化，重跑后保留。 已完成 v1：finding id 由检测器、锚点、观察值哈希而来，跨运行稳定；paperaudit review list / decide（confirmed / false_positive / needs_raw_data / note）写入 review_decision.jsonl，每次运行重新应用。待做：交互式逐条界面（UI-01）。 6h 第 10 轮：新增 paperaudit review walk——逐条显示待查发现（观察、预期、位置与原文、证据、已试无害解释、仍缺什么），按键 c 确认 / f 误报 / r 需原始数据 / n 备注 / s 跳过 / q 退出，可附备注，决定即时写入 review_decision.jsonl、下次运行生效；默认跳过已有决定的条目（--all 全部）；测试 8h 第 3 轮：人工分诊的交互式逐条界面已具备两种——命令行 review walk（6h 第 10 轮）与网页逐条决定（UI-01），决定写入 review_decisions 并在重跑时生效；至此本任务完成

验收标准：

- 裁定写入 review_decision.jsonl

依赖：[REV-03](#rev-03)

### SYN-01

**Root cause 合并** （✅ done · 规模 M）

同一来源的多条 finding 合并（同一复制操作、同一证据链）。 已完成 v1：按来源合并（同一汇总行、同一列、同一对论文、同一图），每条 finding 记 root_cause。 8h 第 8 轮：逐项核对后结项——按来源合并（同一汇总行、同一列、同一对论文、同一图，v1）、同一组重复图片并查集合并（6h 第 2 轮）、连续重复行区块内的逐行重复不再另报（8h 轮13），每条 finding 记 root_cause，报告按根因列出

验收标准：

- 合成的 35 个重复单元格合并为 1 个 root cause

依赖：[REV-03](#rev-03)

### SYN-02

**意图维度与方向统计** （✅ done · 规模 M）

D / D- / P / G / R / E 标签；按 root cause 统计有利与不利于作者的数量；不做显著性检验。 已完成 v1：按 root cause 统计有利/不利/混合/未知，并单列“正文证据显示是排印错误”的根因；报告“是否故意”一节保持空白。 2026-12-24 方向调整：意图维度与方向统计扩展到组层面：跨论文、跨学生的复现与方向（AGT-07）。 6h 第 6 轮：验收已满足——REPORT.md 的“按根因的方向”一节与 report.json 同时列出有利、不利、混合、未知四类（组层面同样统计，见 AGT-07）；新增 test_direction_summary_lists_both_directions

验收标准：

- 报告同时列出有利与不利两类

依赖：[SYN-01](#syn-01)

### SYN-03

**REPORT.md 与 report.json** （✅ done · 规模 M）

章节：已证实的矛盾 / 可疑信号 / 方向统计 / 已排除与已解释 / 筛查过的论文（含干净的）/ 未执行的检查 / 是否故意（留空）。中英文。 已完成 v1：REPORT.md（摘要、覆盖表、open findings、意图评估留空、已解释项、抽取备注）。待做：report.json、中文版、筛查过的论文列表。 report.json 已完成（覆盖表、根因与方向、open/explained、intent 恒为 null）。 轮12：CORPUS.md 顶部新增摘要：各状态的论文数、跨论文匹配按类别计数、经代码核验保留的 agent 疑点数（初筛去掉与深挖重复的）、被反驳的数量、组层面候选模式数，并声明以下均为待人核查的线索。 轮16：摘要新增扩展停止规则一行。 8h 轮9：论文集报告新增机器可读的 CORPUS.json（schema paperaudit.corpus/1）：每篇论文的状态、理由、agent 读过的内容；跨论文匹配；agent 疑点及证据、核验备注、反驳；组层面候选模式、阴性结果、共享数据；局限（不完整的轮次、未回答的任务、过期重跑、反驳待答）。与 Markdown 报告同一内容，不含意图结论。 6h 第 10 轮：每次生成报告同时写 REPORT.zh.md——标题、字段标签、固定说明句与覆盖表中的状态词按短语表译成中文；发现本身（观察、引文、位置、检测器 id）保持原文以便与论文和英文报告逐字对照；测试 6h 第 12 轮：CORPUS.md 新增“在任何论文上都未运行的检查”一节，列出前提在全部深审论文中都缺失的检测器，并说明它们无发现不代表论文集干净；测试 8h 第 6 轮：逐项核对后结项——REPORT.md（摘要、覆盖表即“未执行的检查”、open findings、意图恒为空、已解释项）、report.json、中文版 REPORT.zh.md、论文集报告 CORPUS.md 中“比较了什么”一节逐篇列出全部论文（含干净的）及两层计划表、在任何论文上都未运行的检查

验收标准：

- '是否故意'一节始终为空

依赖：[SYN-02](#syn-02)

### SYN-04

**证据包** （✅ done · 规模 M）

页面截图并高亮锚点区域、CSV、所用脚本与配置、sha256 清单、仅供个人核查的声明。 已完成 v1：页面截图裁切并以红框标出锚点单元格。待做：CSV、脚本与配置快照、sha256 清单、声明。 paperaudit export：多个运行目录打包 zip，含 sha256 清单与声明，写出后自动校验。 第 7 轮实跑验证：export 生成 zip，MANIFEST.sha256 中每项哈希逐一复核一致，含 NOTICE.txt。

验收标准：

- 解压后清单校验通过

依赖：[SYN-03](#syn-03), [LED-03](#led-03)

### SYN-05

**索取原始数据信件草稿** （✅ done · 规模 S）

按 finding 生成礼貌、可检验的问题清单；只生成草稿，不发送。 已完成 v1：paperaudit letter 生成草稿（不发送），指控性词汇被替换。 第 7 轮实跑发现并修复：信件曾把 insufficient_evidence 弱线索拿去问作者，并把审核人的检查项原样写进提问。现在只用人工标为 confirmed/needs_raw_data 的 finding；无人工复核时退回到 ≥minor 的 candidate，并在开头加“未复核草稿”提示；提问统一为“这个值是怎么得到的”，附页码与预期。

验收标准：

- 草稿不含指控性措辞（关键词检查）

依赖：[SYN-03](#syn-03)

### ORC-01

**编排状态机** （🟡 partial · 规模 L）

确定性状态机；可中断续跑；预算限制（论文数、LLM 费用）；两种运行模式。 已完成 v1：paperaudit case run 按案例模式跑 sources/ 与 inbox/ 中的 PDF，写 state.json（complete / waiting_for_agent）；回答任务后重跑即补全。待做：中断续跑的步骤状态、预算。 第 8 轮实跑发现并修复：case.yaml 未写 main: 时按文件名排序取第一个 PDF，'x-SI.pdf' 排在 'x.pdf' 之前，于是把 SI 当成主文审计、主文未审。现优先取文件名不像补充材料（且不在 si: 列表）的第一个 PDF；附测试。修复后主文与 SI 分别审计并互相比对。 第 9 轮：agent-hosted 重跑时，旧运行留下的未答任务（不同摘录生成的旧 id）一直挂在待办里，agent 会白答。现每次 case run 结束把本次未请求且未回答的任务移到 tasks/stale/，state.json 记 retired_tasks；实测退掉 23 个过期任务。 2026-12-24 方向调整：编排改为两层——每篇论文跑确定性底线与 agent 初筛，命中升级规则的再进入 agent 深挖（AGT-03/04/05）；状态机负责层级、预算、续跑与日志，深挖内部由 agent 自主决定步骤。 6h 第 2 轮：曲线 id 在抽取后去重（同一图号定位两次时加 #2 后缀），不再因账本主键冲突使整篇运行中断（一篇真实论文上复现并修复）；测试 6h 第 5 轮：隐藏文字检测复用流水线中已打开的 PDF 页面，不再重复打开（每篇约省 3 秒）

验收标准：

- 中途中断后续跑结果与一次跑完相同
- 两层流程（底线 + 初筛 → 深挖）可中断续跑，每个升级/放过决定都有日志

依赖：[LED-02](#led-02), [REV-03](#rev-03)

### ORC-02

**审计日志接入** （✅ done · 规模 S）

已有 auditlog.append。待做：每个 detector 记录 n_tested、n_candidates、耗时；降级与撤回事件。 已完成：每个 detector 记录 result、n_tested、n_candidates（只计 open）、耗时、coverage_limit。待做：降级与撤回事件。 8h 轮7：降级与撤回事件写入 logs/audit_event.jsonl：issue_rejected（agent 疑点未通过证据核验及原因）、severity_capped（提议的严重度被证据封顶）、contested（反驳者给出良性解释）；api 循环与 hosted agent report 都记录。人工标为误报的撤回已由 review_decision.jsonl 记录。

验收标准：

- 每次运行的日志可完整回放 finding 来源

依赖：[ORC-01](#orc-01)

### ORC-03

**paperaudit run：单篇端到端** （✅ done · 规模 M）

从 DOI 或 PDF 到报告。 已完成 v1：paperaudit run PDF（版面 → 表格 → ledger → T0 检测器 → 证据 → REPORT.md）。待做：从 DOI 开始、接入编排状态机与 LLM 层。 2026-12-24 收尾（Issue #36 P0，未做）：paperaudit run 仍走旧的固定任务流程，单篇论文还没有接入 agent 两层调查。待做：与论文集共用同一 agent 流程（初筛→升级→深挖→反驳），保留“只跑底线”的廉价选项，api 与 hosted 两种模式，并加单 PDF 入口的集成测试。 8h 轮1（Issue #36 P0）：paperaudit run 单篇入口接入与论文集相同的 agent 两层流程（初筛→升级→深挖→反驳），--agent hosted（默认，写 AGENT_TODO.md）/ api / off（只跑确定性底线，旧行为）；--library 让深挖 agent 可打开 SI 与组内论文。测试覆盖 hosted、api（scripted provider）与 off 三种模式。

验收标准：

- 私有回归集中的单篇阳性被复现，已知阴性不误报

依赖：[ORC-01](#orc-01), [SYN-03](#syn-03)

## M-c 溯源与跨文档

**目标**：单跳溯源 + 手动指定论文集的跨文档指纹比对 + P 维度判定

| | ID | 任务 | 规模 | 依赖 | 标签 |
|---|---|---|---|---|---|
| 🟡 | [PRV-01](#prv-01) | 参考文献解析与被引来源定位 | M | ACQ-01, EXT-02 | provenance |
| 🟡 | [PRV-02](#prv-02) | 被引原表获取与单元格匹配 | L | PRV-01, DET-10, ACQ-06 | provenance |
| ✅ | [PRV-03](#prv-03) | 共享数据前作检测 | M | UND-03, PRV-01 | provenance |
| ✅ | [FP-01](#fp-01) | 精确数字指纹索引 | M | LED-02 | fingerprint |
| ✅ | [FP-02](#fp-02) | 曲线指纹索引 | L | EXT-07 | fingerprint |
| ✅ | [FP-03](#fp-03) | 表格行指纹索引 | M | LED-02 | fingerprint |
| ✅ | [FP-04](#fp-04) | 图片指纹索引 | M | EXT-08 | fingerprint |
| ✅ | [FP-05](#fp-05) | P 维度判定 | M | FP-01, FP-02, UND-03 | fingerprint, review |
| ✅ | [FP-06](#fp-06) | 手动论文集模式 | S | FP-01 | fingerprint, ui |
| ✅ | [DOM-01](#dom-01) | 领域包：时频传递与精密测量 | M | DET-02 | domain |
| ✅ | [DOM-02](#dom-02) | 领域包：视频编码与显示 | S | DET-02 | domain |
| ✅ | [DOM-03](#dom-03) | 领域包：机器学习评测 | M | DET-01 | domain |
| ✅ | [DOM-04](#dom-04) | 领域包：优化算法基准 | S | DET-03 | domain |
| ✅ | [DOM-05](#dom-05) | 领域包：材料表征 | M | DET-02 | domain |
| ✅ | [DOM-06](#dom-06) | 领域包：量子光学与量子信息 | M | DET-02 | domain |

### PRV-01

**参考文献解析与被引来源定位** （🟡 partial · 规模 M）

解析参考文献表，与 Crossref/OpenAlex 匹配；把基线数字的引用标记连到具体文献。 已完成 v1：编号式参考文献表解析（条目、DOI、年份），引用标记 [3]、[2, 5]、[7–9]，表格行/列中的引用即“引用基线”。待做：作者-年份格式、Crossref 匹配校验、正文中“结果取自 [n]”。 6h 第 13 轮：作者-年份格式参考文献：条目以“姓, 首字母.”开头且含年份时解析，键为“姓+年份”（同年多篇按 a/b 区分）；正文与表格行中的 Smith et al. (2020)、(Smith and Lee, 2019)、Smith (2020a) 只在恰好有该键时才解析，不猜；表格基线引用与需取回的被引文献支持作者-年份键；正文散句不会被误认作文献列表；测试（合成姓名） 8h 第 4 轮：参考文献中断行的 DOI 不再被截断——参考文献各行以空格连接，“10.1007/s10800-”与下一行“024-02177-x.”分开，DOI 只剩前半段；现在 DOI 以“-”“/”“_”结尾（或以“.”结尾而下一段以数字开头）时接上下一段；“10.1/abc. Nature”不会误接；52 篇真实论文共 797 个 DOI 全部完整；测试

验收标准：

- 引用错配（引用号指向无关文献）被提示

依赖：[ACQ-01](#acq-01), [EXT-02](#ext-02)

### PRV-02

**被引原表获取与单元格匹配** （🟡 partial · 规模 L）

获取原文表格（期刊版、学位论文、预印本均可）；单元格级匹配；结论：copied_disclosed / copied_undisclosed / copied_claimed_rerun / misassigned_rows / protocol_mismatch / independent。 已完成 v1：在被引论文表格中按原始字符串查找基线数值：copied / misassigned_rows / partial / not_found，填 P 问题的 disclosed 与 identity_consistent；结果进入报告。待做：曲线基线、设置对齐、学位论文/预印本版本。 8h 第 17 轮：设置对齐——copied 细分为 copied_claimed_rerun（数字与原文一致但正文声称重跑/重训/重新实现基线，major）与 protocol_mismatch（数字照抄但两表图注写的数据集/温度/距离/材料不同，minor）；P 问题 identity_consistent 相应填写。剩余：曲线基线、学位论文/预印本版本（需联网取文）

验收标准：

- 合成的错行照抄被识别为 misassigned_rows

依赖：[PRV-01](#prv-01), [DET-10](#det-10), [ACQ-06](#acq-06)

### PRV-03

**共享数据前作检测** （✅ done · 规模 M）

自引前作若使用同一系统/数据集，取前作核对数据来源、真值定义与方法是否已发表。 已完成 v1（provenance/prior）：正文中“同一装置/数据/样品 … [n]”“按 [n] 的方法”等句子指向的参考文献加入待取清单（needs.md 写明原因），与被引基线一样做单跳比对。 6h 第 13 轮：共享数据前作句子支持作者-年份引用（如 “the same fibre link as described in X and Y (2019)”），提示语后 80 字内出现的已知键才算 8h 第 15 轮：逐项核对后结项——“同一装置/数据/样品 … [n]”“按 [n] 的方法”等句子指向的前作进入待取清单并做单跳比对、作者-年份引用（6h 第 13 轮）均已完成；取回前作需要联网与用户放入文件

验收标准：

- 前作已发表相同方法/公式时生成 finding

依赖：[UND-03](#und-03), [PRV-01](#prv-01)

### FP-01

**精确数字指纹索引** （✅ done · 规模 M）

(raw, 有效位数) 索引；过滤 ≤2 位有效数字与常见常数；同组论文强制两两比对。 已完成 v1：论文集内两两比对 ≥4 位有效数字的共享数字（行匹配之外 ≥3 个才报）。待做：常见常数过滤、全库索引。 第 10 轮：set run 现在在 CORPUS.md 里列出每篇参与比较的内容（表格行、稀有数字、已标定曲线、图片数），没有可比内容时明确写“未测”，不再只写“在测试范围内无匹配”。私有 3 篇实测：一篇只有单值列表格且无 ≥4 位有效数字，行与数字指纹为 0，属正常。 2026-12-24：稀有数字指纹过滤常见常数（数学与物理常数、2 的幂、标准通信波长、年份形整数），这些在无关论文间相等是正常的。 2026-12-24 第 5 轮：稀有数字匹配改为按偶然重合的概率判断：按数字格式（整数位、小数位）算两篇论文偶然重合的期望数 λ = Σ n_a·n_b / 该格式的取值空间，只有 P(≥k | λ) < 1e-4 才报，并在 finding 里写出 λ 和概率。上一轮 8 篇无关论文里的那个匹配（544 与 105 个四位数，共享 8 个）λ≈4.3、p≈0.07，属偶然，不再报。bench sets 新增 numbers 类（A 的数值分散在 B 的不同行），5/5 检出且类别保持“待定”。 2026-12-24 第 13 轮阴性检查：16 篇无关私有论文（120 对）617 个稀有数字，按偶然重合概率判断，0 个匹配。借助指纹缓存分批建索引，最终比对 1.2 秒。 8h 轮13：常见常数过滤已在（物理/数学常数、2 的幂、标准波长、年份）；新增“整数设定值”过滤——去掉尾零后 ≤2 位有效数字（1500、0.2500、250.0、1.5e3）不作为稀有数字；测试含测量值不被误滤；bench sets 56/56 不变 8h 第 5 轮：常见常数过滤扩充——以科学计数法写的常数按尾数比较（6.626e-34、6.626×10^-34 视为 6.626），新增玻尔兹曼常数（eV/K）、ħ、质子质量、斯特藩-玻尔兹曼、维恩、里德伯、精细结构、玻尔半径与磁子、g、气体常数等，以及常作设置值的激光与 X 射线谱线（632.8、1064、Cu Kα 1.5406/0.15406 nm 等）；这些值在不相关论文中重复出现，不算复用证据；测试；16 篇阴性集仍 0 匹配、自比对照 16/16 8h 第 20 轮：全库索引——fingerprint/library.py：SQLite 库文件保存以往审计过的每篇论文的精确指纹（表格行向量、≥4 位有效数字的稀有数字、像素完全相同的图片哈希）；set run --library（或环境变量 PAPERAUDIT_LIBRARY）对每篇论文查库后再把本组加入库；行或图片出现在 ≥3 篇库论文中视为共享基线/页面装饰不报，稀有数字沿用组内的偶然重合概率检验，同一文档与同一 DOI 跳过，本组论文不重复比；命中是线索（minor、R），写入 CORPUS.md“Library matches”与 library_matches.json，提示把对方加入论文集做完整比对；正负测试；16 篇无关私有论文逐篇入库 0 命中，副本对照 15/16 被找到（第 16 篇没有可入库的行、数字或图片）。常见常数过滤见轮5/轮13

验收标准：

- 合成的'同一组数字换标签'被检出

依赖：[LED-02](#led-02)

### FP-02

**曲线指纹索引** （✅ done · 规模 L）

重采样到公共网格（含对数轴）；矢量/位图不同容差；部分区间吻合；自比较阳性对照。 已完成 v1：论文集内已标定矢量曲线两两比对（同 dup.curves_intra 规则）。待做：平移/缩放、部分区间、位图曲线。 v2：跨论文比对复用 dup.curves_intra 的可比性判断、标定偏移内整体一致与局部吻合（含位图数字化曲线）。 第 10 轮：私有 3 篇 set run 中已标定曲线 6/41/9 条参与比较，无匹配。 2026-12-24：跨论文曲线比对加入平移复制检测（与单篇 T1-02 同一规则：去趋势残差在固定窗口上全部 ≥0.9、打乱对照 <0.3，只用致密线曲线）。真实验证：私有 3 篇论文集 0 误匹配；同一论文自比较（阳性对照）表格行 35/35、曲线 35 条、图片 1/1 全部命中。 2026-12-24 第 1 轮：覆盖表改为“实际比较的曲线（排除数）”，并说明排除规则（柱状图、少于 5 点的序列）。此前把 41 条已标定曲线都算作比较过，实际只比较了 31 条。 2026-12-24 第 4 轮：跨论文平移复制先对齐起点再做窗口内平移搜索，x 范围不重叠（被改了时间轴起点）的复制也能检出；时间基准相差 2 倍以上的不比。 2026-12-24 第 13 轮阴性检查：16 篇无关私有论文（120 对）96 条可比曲线，含平移复制检测，0 个曲线匹配。 8h 第 7 轮：补上最后一项“缩放后的复制”——跨论文比对中两条有噪声的曲线在全部共同 x 上满足 b = k·a + c（k ≠ 1，残差在绘图分辨率内）即报，按 P 维度四问分类（换单位/归一化为良性解释）；bench sets 新增 curve_scaled 类 4/4（--hard 同样），16 篇阴性集仍 0 匹配；至此逐点、标定偏移内整体一致、局部吻合、位图曲线、平移、缩放均完成

验收标准：

- 合成的'实验室曲线冒充外场曲线'被检出

依赖：[EXT-07](#ext-07)

### FP-03

**表格行指纹索引** （✅ done · 规模 M）

规范化行向量哈希与部分匹配。 已完成 v1：论文集内完全相同的信息量充足的表格行。待做：部分匹配、列序不同。 第 10 轮：行指纹只收至少有区分度的行（单值列不收），在覆盖表中如实显示为 0。 2026-12-24 第 8 轮：加入部分行匹配（fingerprint.table_rows_partial）：两行共享 ≥3 个有区分度的数值、不论列序、且覆盖较短一行的 ≥3/4 即报（列被调换、改了一个值、删了一列），并同样做 P 维度判定。真实阴性检查：8 篇无关私有论文（76 个有区分度的行）0 个部分匹配。bench sets 新增 reordered 类，13 类各 3/3。 2026-12-24 第 13 轮阴性检查：16 篇无关私有论文（120 对）108 个有区分度的表格行，含部分/调列匹配，0 个匹配。 8h 第 7 轮：逐项核对后结项——完全相同的行、部分匹配与列序不同（fingerprint.table_rows_partial，第 8 轮）均已完成并有 bench sets 类别（relabel、reordered）与真实阴性检查

验收标准：

- 跨论文复制的行被检出

依赖：[LED-02](#led-02)

### FP-04

**图片指纹索引** （✅ done · 规模 M）

像素哈希与 pHash；只在选定论文集内、只比较实验类图片。 已完成 v1：set/case 比对时从各论文账本取实验类图片（排除图表、logo），像素哈希相同或 pHash ≤6 位即报，按 P 维度四问分类。仅限选定论文集。 第 10 轮实跑发现两个问题并修复：① 只抽指纹、不跑检测器的论文根本不抽图片，set run 中图片比对从未生效；现两种模式都抽图。② 修复后 3 篇论文间出现 303 个“相同图片”，全是出版社页面元素（首页 logo、每页横幅）。现排除：小图（<4000 pt²）、首页页眉区、同一论文中出现在 ≥2 页的图、同一 set 中出现在 ≥3 篇的图。修后 0 个误匹配。补上此前缺失的正负 fixture。 2026-12-24 第 13 轮阴性检查：16 篇无关私有论文（120 对）含 68 张图片，0 个图片匹配。 2026-12-26：重组后的切片图进入图片指纹（像素哈希与 pHash），跨论文比对因此覆盖切片图；私有 16 篇阴性集仍 0 匹配 8h 第 7 轮：逐项核对后结项——像素哈希与 pHash、只比较实验类图片（排除图表、logo、版面元素）、只在选定论文集内、切片图重组后也参与、正负 fixture 与 16 篇阴性集均已完成

验收标准：

- 期刊页眉与示意图不产生候选

依赖：[EXT-08](#ext-08)

### FP-05

**P 维度判定** （✅ done · 规模 M）

对每个指纹命中回答四个问题：是否披露（引用/图注检索）、实验身份是否一致、角色、是否核心；输出 legit_reuse / reporting_issue / P-candidate / P-strong。 已完成 v1：disclosed（参考文献中有对方 DOI 或标题）与 identity_consistent（行标签一致）自动回答，PQuestions.classify 给出 legit_reuse / reporting_issue / P-candidate；未披露或身份不一致的匹配打 R 标签。待做：实验身份（UND-03）、role/core。 2026-12-24：跨论文匹配（表格行、曲线）现在比较两边图注里的实验身份（距离、温度、材料，复用 identity 抽取，含单位换算与 2% 容差）：某类事实两边都有而不相交 → identity_consistent=False，即使已引用也判 P-candidate，并在 extra.identity 列出两边的事实；都一致 → True；都没写 → 维持原判断（表格行看行标签，曲线为 None）。端到端合成测试：已引用、同标签、但图注材料不同的复用行判为 P-candidate。待做：role / core（复用数据是不是被当作新证据、是否落在主结果上）。 2026-12-24 第 1 轮：身份事实现在来自图注加上引用该图/表的正文句子（比较句不算），曲线 id 的两种格式（Fig. 3:p0:c1 与 Fig. 3/r0/s1）都能对回图注——之前后一种格式的曲线拿不到图注，身份从未被检查。自比较阳性对照：无法分类的匹配从 34 降到 4，其余 67 个全部判为身份一致（同一论文不应出现身份不一致，实测 0 个）。私有 3 篇论文集仍 0 误匹配。待做：role / core。 2026-12-24 第 2 轮：P 维度四问全部有确定性回答。role：图注或引用句标明来源（引用标记 [n]、adapted from、reported in、previous work 等）为 background，否则为 new_evidence；任一篇把它当自己的结果即算 new_evidence。core：摘要（Introduction 标题之前）或结论节点名该图/表或引用了匹配到的数值；找不到这两个标题时 core 记为未知，不猜。身份不一致 + new_evidence + core → P-strong（major）。真实论文自比较：10 个匹配项落在摘要/结论上，60 个不在；因身份一致，无 P-strong 误判。待做：在真实的组内复用案例上验证 P-strong。 2026-12-24 第 9 轮：共同来源：两篇论文的匹配行都带引用标记，且指向同一篇第三方文献（同 DOI，或作者/标题词重合 ≥70%）时，视为都照抄了同一已发表基线——已披露、身份一致，判为合理复用，并在 extra.shared_source 写明来源。编号不同也能对上（[3] 与 [1]）。bench sets 新增 shared_baseline 类，14 类各 3/3。 2026-12-24 第 11 轮：CORPUS.md 的跨论文匹配改为按复用类别分组（P-strong、P-candidate、reporting_issue、待定、legit_reuse 依次排列），每类附一句含义，每个匹配一行表格列出 P 维度四问的回答（是否披露 / 身份是否一致 / 新证据还是背景 / 是否主结果）和身份证据（两边各写了什么材料、距离、温度，或共同引用的来源）。 2026-12-24 方向调整：P 维度四问的回答供 agent 使用；agent 可对“待定”项继续调查（读全文找身份、角色），但结论仍由代码按证据定类别。 轮10：agent 可以继续调查“待定”匹配：规则读不出身份（如只写了样品编号）时，两边经核验的 agent 身份事实按同一 P 规则重新定类——身份不同 → P-candidate，相同 → reporting_issue；agent 不定类别。重定类别进入升级规则与组层面综合，CORPUS.md 列出每条“前 → 后”和两边事实；论文集原始 findings 不改动。测试：同一曲线、样品 S-17 vs S-42 从待定变 P-candidate 并触发深挖。 轮14：AGENT_TODO.md 新增“待定跨论文匹配”一节：列出规则无法定类的匹配（两边论文与图/表），提示用 record_identity 为两边记录身份，下次 set run 自动重定类别；已重定类的不再列出。 8h 第 20 轮：逐项核对后结项——四问均已自动回答：是否披露（参考文献 DOI/标题、共同来源）、实验身份（图注身份事实 + agent 经核验的身份事实重定类，UND-03 已结项）、角色与是否核心（role_and_core，按图注/摘要结论判断）；按 PQuestions.classify 分 legit_reuse / reporting_issue / P-candidate / P-strong，CORPUS.md 分组列出；bench sets 15 类全过

验收标准：

- 合法复用的合成案例判为 legit_reuse

依赖：[FP-01](#fp-01), [FP-02](#fp-02), [UND-03](#und-03)

### FP-06

**手动论文集模式** （✅ done · 规模 S）

paperaudit set add <folder>：把一组 PDF 加入案例并建立指纹。 已完成：paperaudit set add / set run；每篇论文单独审计后两两比对，输出 CORPUS.md（跨论文匹配 + 各论文×各检测器的复现表，≥2 篇命中的检测器标 R）。 v2：set run 只对全部论文做指纹（抽取，不跑单篇检测器），单篇深审只给种子和有跨论文命中的论文；--deep-all 显式覆盖并在报告中注明。 2026-12-24 第 7 轮：论文集里的 SI、预印本按“同一作品”归组，组内不做跨论文比对，并在 CORPUS.md 写明。SI：文件名或首页像补充材料，且首页含主文 DOI、标题相近或文件名同干；版本：规范化后标题完全相同（数字与罗马数字都算，Part I/II 不合并），且 DOI 允许（一方无 DOI、相同、或一方是预印本服务器前缀）。规则刻意从严：错并两篇会掩盖复用。基准测试第一次就抓到“part one / part two”被误并为同一作品、以及标题提取不稳导致曲线论文被误并，均已修复；bench sets 新增 si_family / version_family，12 类各 3/3。真实检查：私有一篇论文与其 SI 被识别为同一作品，0 个误报匹配。 2026-12-24 第 12 轮：每篇论文的指纹缓存为 fingerprint.pkl（按 PDF sha256、包版本、是否深审校验），重跑或中断后续跑只处理新论文，论文集可以一篇篇加。单篇索引实测约 60 秒，缓存后几乎为零。 2026-12-24 收尾：修复相对路径问题——论文集中各论文的输出目录以相对路径保存，从另一个工作目录复用缓存时找不到账本，图片比对被悄悄关掉；现统一用绝对路径，缓存测试覆盖了换目录复用。阳性对照（同一论文两份拷贝，绕过同一作品规则）恢复为 71 个匹配：表格行 35、曲线 35、图片 1。 2026-12-24 方向调整：set run 目前只深审种子与有跨论文匹配的论文；改为组里每篇都跑第一层（底线 + agent 初筛），见 AGT-06。 6h 第 5 轮：验收已满足——16 篇真实论文（120 对）阴性集一次性入库并两两比对（收尾实测 0 误匹配、自比对照 16/16），另一 5 篇真实论文集实跑完成

验收标准：

- 10 篇 PDF 一次性入库并完成比对

依赖：[FP-01](#fp-01)

### DOM-01

**领域包：时频传递与精密测量** （✅ done · 规模 M）

Allan 方差族、抖动与 ADEV 上限、相位折返、噪声底合理量级。 已完成 v1：ADEV 与 RMS 时间抖动上界、相位折返两条规则及量的抽取模式。待做：MADEV、RMS 饱和周期/√12、噪声底量级。 6h 第 14 轮：新增 domain.tdev_mdev.v1——同表有 τ、MDEV、TDEV 三列时逐行验证 TDEV = τ·MDEV/√3；单位不同（s/ns/ps）只允许整表共用一个 10 的幂，≥2/3 行一致才定出该因子，偏离 2% 以上（加舍入）的行报 minor；τ 可为行标签；正负测试；私有 11 篇 0 处适用 6h 第 18 轮：tdev_mdev 把 τ 当精确设定值；在已有 MDEV 与 TDEV 列时接受 “t (s)” 作 τ（字体缺希腊字母时常见）；测试 8h 第 12 轮：新增两条规则——单次测量受计数器/TDC 分辨率 Δ 量化时 RMS 误差不小于 Δ/√12（写明平均、内插、抖动注入等除外）、同一 τ 下 MDEV 不超过 ADEV（幂律噪声 MVAR/AVAR 比在 0.5–1；写明不同 τ 等除外），均为 minor；正负测试；63 篇真实论文 0 处命中。仍待做：噪声底合理量级（随链路长度/方案而变，缺通用界） 加时第 1 轮：噪声底——新增 below_noise_floor：文中所有不稳定度都低于所述测量系统噪声底的一半时报 minor（系统分辨不了自身噪声底以下的不稳定度；写明扣除、共模抵消、三角帽或互相关时不测）；规则引擎支持带空格的单位写法与摄氏度偏移；正负测试；67 篇真实论文（含 15 篇时频私有论文）0 命中。至此 Allan 方差族、抖动与 ADEV 上限、相位折返、MDEV/TDEV、量化下限、噪声底均已覆盖

验收标准：

- 每条规则有出处说明与 fixtures

依赖：[DET-02](#det-02)

### DOM-02

**领域包：视频编码与显示** （✅ done · 规模 S）

BD 指标、QP 点数、像素预算、帧率与延迟。 已完成 v1（domains/video_display.yaml）：BD 至少 4 个率失真点、BD-rate ≥ −100%、多视点像素预算。 6h 第 9 轮：指标本体加入 VMAF（0–100）、MS-SSIM（−1–1）、LPIPS（≥0，越低越好），表格中这些指标的越界值由 range.metric_domain 检出；MS-SSIM 不会被误认为 SSIM；测试 8h 第 13 轮：补上帧率与延迟两条——帧式流水线的端到端延迟不小于一个帧周期（逐行扫描输出、子帧、运动预测等除外）、显示的帧率不超过刷新率（渲染/编码/采集帧率除外），均为 minor；正负测试；63 篇真实论文 0 处命中。至此 BD 指标（≥4 个率失真点、BD-rate ≥ −100%）、QP 点数、像素预算、帧率与延迟、指标本体（VMAF/MS-SSIM/LPIPS）均完成

验收标准：

- 每条规则有出处说明与 fixtures

依赖：[DET-02](#det-02)

### DOM-03

**领域包：机器学习评测** （✅ done · 规模 M）

mIoU 与准确率定义、逐类平均、排名与并列、数据划分声明。 已完成 v1：测试集大小 < 数据集大小。待做：mIoU/准确率定义、数据划分声明。 6h 第 15 轮：新增 recompute.f1_dice.v1——同一行（或指标作行时同一列）同时印有 P、R、F1 时验证 F1 = 2PR/(P+R)，印有 IoU 与 Dice 时验证 Dice = 2J/(1+J)（小数或百分数自动判断）；按印刷精度区间的角点重算，舍入不触发；汇总行、表头或图注写明 macro/micro/weighted/average/mean 的跳过且不计入已测（平均值不满足这两条恒等式）；正负测试；私有 11 篇 0 处适用 8h 第 12 轮：数据划分声明——训练+验证+测试之和不超过数据集总量（数据增强、交叉验证、重叠划分除外）、训练集小于总量；正负测试；63 篇真实论文 0 处命中 8h 第 18 轮：准确率定义——新增 recompute.confusion.v1：图注写明 confusion matrix、行标签与列标签同名的计数矩阵，逐类召回率=对角/行和、精确率=对角/列和（真类别在行或列都接受），总体准确率=迹/总数，与表内的 Recall/Precision/Accuracy 列或行、图注中的总体准确率按印刷精度比较，minor；归一化矩阵（行和为 100 或 1）丢失类别大小，不测；正负测试。mIoU 定义（mIoU = 逐类 IoU 的平均）已由 recompute.derived 的类别均值列覆盖；数据划分声明见轮12。52 篇真实论文 0 处适用、0 命中

验收标准：

- 每条规则有出处说明与 fixtures

依赖：[DET-01](#det-01)

### DOM-04

**领域包：优化算法基准** （✅ done · 规模 S）

基准函数理论最优值、Best/Mean/Std/Worst 约束、Friedman 排名、Wilcoxon 计数。 已完成 v1（domain.optimisation）：已知最小值为 0 的基准函数 Best/Mean 不得为负；W/T/L 计数之和等于函数数。 6h 第 14 轮：新增 domain.run_statistics.v1——重复运行的 Best/Mean(Median)/Worst/Std（列式、多方法并列、或统计量作行两种排法）：不论优化方向，均值/中位数须在最好与最差之间（major），Std 不得为负，Best=Worst 时 Std 须为零，Std 印为 0 而最好与最差相差到 1000 次运行也不可能（R/√(2n)）时报；Friedman/平均排名行须落在 [1,k] 且和为 k(k+1)/2；全部按印刷精度区间比较；正负测试；私有 11 篇 0 处适用 8h 第 13 轮：逐项核对后结项——基准函数理论最优值（已知最小值为 0 的函数 Best/Mean 不得为负）、Best/Mean/Std/Worst 约束与平均排名（domain.run_statistics）、Wilcoxon W/T/L 计数之和等于函数数均已完成并有测试

验收标准：

- 每条规则有出处说明与 fixtures

依赖：[DET-03](#det-03)

### DOM-05

**领域包：材料表征** （✅ done · 规模 M）

XRD/XPS/TDS 积分与单位、位错密度公式、热物性合理范围、工程单位体系提示。 已完成 v1（domains/materials.yaml）：位错密度与晶粒尺寸 δ≈1/D²、Scherrer 适用上限、相对密度 ≤100%、法拉第效率总和 ≤110%。 6h 第 9 轮：材料包新增泊松比 ∈ (−1, 0.5]（文中写明 auxetic/各向异性/单晶等除外）与孔隙率 ∈ [0,100] %；正负测试；私有真实 PDF 0 误报 8h 第 13 轮：热物性合理范围——热导率 0 < k ≤ 3500 W/(m·K)（金刚石为体材料上限；石墨烯、碳纳米管、同位素纯化等除外）、密度 0 < ρ ≤ 22.7 g/cm³（锇为常压上限）；正负测试；63 篇真实论文 0 处命中。仍待做：XRD/XPS/TDS 积分与单位、工程单位体系提示 8h 第 18 轮：XRD 布拉格定律——用 Cu Kα（1.5406 Å）时，文中所有 2θ 都给不出任何所述 d 间距（d = λ/2sinθ，2 % 容差）报 minor；写明 Mo/Co/Cr/Fe/Ag 靶、同步辐射、中子、电子衍射/HRTEM 晶格条纹或其他波长时不测；正负测试；52 篇真实论文 0 命中。仍待做：XPS/TDS 积分与单位、工程单位体系提示 8h 第 21 轮：工程单位体系——新增 domain.unit_conversion.v1：括号里印出的单位换算（MPa↔ksi/psi、mm↔in、kg↔lb、N↔lbf/kip、J↔ft·lbf、°C↔°F↔K 等）按单位精确定义重算，考虑两边印刷舍入后偏差 >3% 报 minor；XPS 电荷校正：声称以 C 1s 校准且数值不在 284.0–285.5 eV 报 minor；正负测试；52 篇真实论文 0 处适用。仍待做：TDS 积分（脱附量与峰面积） 加时第 1 轮：TDS——新增 tds_redhead：写明用 Redhead 法时，按一级脱附 E = R·Tp·(ln(ν·Tp/β) − 3.64)、ν = 10¹³ s⁻¹ 由所述峰温与升温速率重算脱附能，任一组合都差 15% 以上报 minor（写明其他指前因子、二级脱附或 Kissinger 法时不测；°C 自动换成 K，K/min 换成 K/s）；规则引擎新增 when 条件（规则只在文中点名其前提时适用，未点名记为未测）；正负测试；67 篇真实论文 0 命中。XRD 布拉格（轮18）、XPS C 1s 校准与工程单位换算（轮21）已在前；至此任务所列各项均已覆盖

验收标准：

- 每条规则有出处说明与 fixtures

依赖：[DET-02](#det-02)

### DOM-06

**领域包：量子光学与量子信息** （✅ done · 规模 M）

保真度、g2、密钥率公式复算、过噪声预算、探测效率上限。 已完成 v1（domains/quantum.yaml）：g2(0)≥0、单光子源 g2(0)<0.5、保真度∈[0,1]、QBER≤50%、密钥率≤重复频率、干涉可见度≤100%。 6h 第 9 轮：量子光学包新增四条——不可区分度 ∈ [0,1]、各类效率 ≤ 100 %、单光子纯度与 g(2)(0) 自洽（纯度 ≈ 1 − g(2)(0)，差 > 1 个百分点记 minor）、T2 ≤ 2·T1（Bloch 方程）；各有正负测试；私有约 45 篇真实 PDF 0 误报 8h 第 12 轮：密钥率不超过筛后密钥率（后处理只会去掉比特）；密钥率的取值模式不再把“sifted key rate”“raw key rate”的数当作安全密钥率；正负测试；63 篇真实论文 0 处命中。仍待做：密钥率公式复算、过噪声预算 8h 第 18 轮：密钥率公式复算——纠错至少消耗 h(QBER) 的筛后比特（香农极限），qubit 类 QKD（BB84 族，含诱骗态：Q1(1−h(e1)) − f·Q·h(E) ≤ Q(1−h(E))）的安全密钥率不超过 筛后密钥率×(1−h(QBER))，2 % 容差，minor；连续变量、设备无关、高维协议不测；规则引擎新增二元熵 h2；正负测试；52 篇真实论文 0 命中。仍待做：过噪声预算（CV-QKD） 加时第 1 轮：过噪声预算——新增 cv_excess_noise_bound：文中点名连续变量 QKD（CV-QKD、GG02、零差/外差）时，输入端过噪声达到 2 个散粒噪声单位的热损信道是纠缠破坏信道，任何 CV 协议都提不出密钥；与正密钥率同时声称过噪声 ≥ 2 SNU 报 minor（mSNU 自动换算）；正负测试；67 篇真实论文 0 命中。密钥率公式复算见轮18；至此任务所列各项均已覆盖

验收标准：

- 每条规则有出处说明与 fixtures

依赖：[DET-02](#det-02)

## M-d 扩展调查与界面

**目标**：人工把关的作者/课题组扩展；本地 Web 界面

| | ID | 任务 | 规模 | 依赖 | 标签 |
|---|---|---|---|---|---|
| 🟡 | [INV-01](#inv-01) | 作者消歧 | L | ACQ-01 | investigate, ethics |
| ✅ | [INV-02](#inv-02) | 作者确认流程 | S | INV-01 | investigate, ui, ethics |
| 🟡 | [INV-03](#inv-03) | 候选论文检索与排序 | M | INV-02, PRV-01 | investigate |
| 🟡 | [INV-04](#inv-04) | 扩展边与人工勾选 | M | INV-03 | investigate, ui |
| ✅ | [INV-05](#inv-05) | 停止规则与预算 | S | INV-04 | investigate |
| ✅ | [INV-06](#inv-06) | PI 对照流程（X5） | M | INV-04 | investigate |
| ✅ | [UI-01](#ui-01) | 本地 Web 界面 | L | REV-04, INV-04 | ui |
| ✅ | [UI-02](#ui-02) | 比对视图 | M | UI-01 | ui |

### INV-01

**作者消歧** （🟡 partial · 规模 L）

OpenAlex 作者、ORCID、单位、合作者网络；分为 高置信 / 待确认 / 大概率非本人，并给出理由。 已完成 v1：按 ORCID（Crossref）、OpenAlex 作者 id（需 key）或姓名（低置信）找作品；同一人分层 high / check / unlikely（ORCID、共同合作者、共同单位），只用于排序，最终由人确认。

验收标准：

- 同名不同人的合成案例不会被归到同一作者

依赖：[ACQ-01](#acq-01)

### INV-02

**作者确认流程** （✅ done · 规模 S）

必须由人确认；确认结果与依据写入报告。 已完成：investigate/authors.yaml 中 confirmed: true 才会扩展，否则报错。 2026-12-24 第 6 轮：端到端测试确认未确认作者时 write_candidates 拒绝扩展。

验收标准：

- 未确认的作者不会触发任何扩展

依赖：[INV-01](#inv-01)

### INV-03

**候选论文检索与排序** （🟡 partial · 规模 M）

按作者、引用、被引检索；排序：同设备/样品/数据集 > 被引为基线 > 同方法谱系 > 同作者其他方向；显示预计规模与费用。 已完成 v1：按共同合作者、标题词重合、单位、年份打分并给出理由，输出 candidates.md / .yaml。待做：引用/被引关系、设备与数据集。 v2：按与种子证据的关系排序——被种子引用（基线/数据来源）> 引用种子 > 同一第一作者 3 年内（同一实验线）> 其他方向（不推荐，复盘结论：同组其他方向几乎无收获）；标题词只作并列时的次序。

验收标准：

- 排序理由可见

依赖：[INV-02](#inv-02), [PRV-01](#prv-01)

### INV-04

**扩展边与人工勾选** （🟡 partial · 规模 M）

每次扩展记录触发规则（X1–X6）、理由、结果；需人工批准。 已完成 v1：candidates.yaml 中 selected: true 的作品才获取（开放副本进 corpus/，其余进 needs.md），每条扩展写入 expansion_edge.jsonl（触发规则 X1/X4、理由、人工批准）。 v2：没有触发条件就拒绝扩展——X1 = 种子有未排除的 major/critical finding，X4 = 跨文档命中落在核心结果上；否则需 --reason 手写理由并记入每条扩展边。扩展边的 trigger 来自证据，不再按作者位次。 2026-12-24 第 6 轮：扩展链路端到端测试（tests/test_investigate_e2e.py，假传输提供合成 Crossref/Unpaywall 记录与合成 PDF）：种子论文 → 作者列表 → 未确认作者时拒绝扩展 → 人工确认 → 候选论文（种子本身被排除）→ 人工勾选 → 抓取开放副本并写 expansion_edge（approved_by_human）→ set run → 换材料复用的那篇判为 P-candidate，无关的那篇无匹配。待做：在真实的组内论文集上走一遍（需联网与 PAPERAUDIT_MAILTO）。 8h 轮5：扩展候选的 found_by 与 tier（归属依据与置信度）随 candidates.yaml 进入论文集流程，影响升级并写进报告的关系表。

验收标准：

- expansion_edge.jsonl 完整

依赖：[INV-03](#inv-03)

### INV-05

**停止规则与预算** （✅ done · 规模 S）

前作链到头、连续 N 篇干净、离开设备/方法谱系、只剩原始数据能回答；达到即停止并说明。 已完成：预算上限（默认 15，超出需显式提高）。待做：停止规则。 stop 规则 v1：连续 5 篇干净、最近 3 篇都取不到文件时给出停止理由（fetch 返回 stop）。 2026-12-24 方向调整：停止规则需结合 agent 初筛与深挖结果（连续多篇初筛与底线均无疑点 → 停）。 轮9：修复“连续 N 篇干净即停”规则永远不会触发的问题——它查 expansion_edge 的 outcome 是否以 clean 开头，但 fetch 只写抓取结果，从没有地方写 clean。现在 set run 为每篇论文写 work/set/agent/outcomes.json（issues / nothing_found_deep / nothing_found_screen / baseline_only），stop_reasons 按扩展顺序用 DOI 对上：最近 5 篇都至少经过 agent 初筛且一无所获才给停止理由；只跑过底线的论文不算干净。 轮16：论文集来自作者扩展时（investigate/expansion_edge.jsonl 存在），CORPUS.md 摘要直接写出停止规则结论：“建议停止——理由”或“未满足停止规则（继续扩展仍需触发条件与人工批准）”；非扩展的论文集不写。 8h 第 15 轮：逐项核对后结项——停止规则（最近 5 篇都经 agent 初筛且一无所获、最近 3 篇都取不到文件、只跑底线不算干净）、扩展论文集的 CORPUS.md 写出停止结论、agent 升级的预算与排序均已完成

验收标准：

- 停止原因写入报告

依赖：[INV-04](#inv-04)

### INV-06

**PI 对照流程（X5）** （✅ done · 规模 M）

抽查 PI 本人且不含该学生的论文、其他学生的论文；阴性结果同样写入报告。 已完成 v1：候选中“资深作者有、种子第一作者无”的论文标为 pi_control（X5），选中后扩展边记 X5；set run 报告新增“个人还是组”小节，种子线与对照论文的 open findings 并列，干净的对照保留为阴性结果。待做：其他学生的论文分组。 2026-12-24 方向调整：PI 对照并入组层面综合（AGT-07）。 轮9：“其他学生”分组以“按人”表的形式并入组层面一节（经由哪位组员找到 → 论文数 / 有问题数），PI 对照关系仍在阴性结果中注明。 8h 第 15 轮：逐项核对后结项——PI 对照（pi_control/X5）、其他学生的论文按人分组（组层面一节）、阴性结果写入报告均已完成

验收标准：

- 报告中有'个人还是组'的对照小节

依赖：[INV-04](#inv-04)

### UI-01

**本地 Web 界面** （✅ done · 规模 L）

FastAPI + 轻量前端：案例概览、needs、作者确认、候选勾选、finding 分诊（页面截图高亮）。只监听本机。 已完成 v1（标准库 http.server，无新依赖，只监听 127.0.0.1）：paperaudit ui CASE：案例概览与 needs、逐条 finding（证据截图、决定按钮写入 review_decision.jsonl）、作者确认、候选勾选（超预算拒绝保存）。论文文本一律转义。待做：直接触发重跑、比对视图（UI-02）。 6h 第 16 轮：界面中可直接重跑——运行页“按已记录的决定重跑”按钮，POST /rerun/<run> 在后台以 agent off 重跑该次运行报告记录的 PDF（只接受位于案例目录内的 PDF；日志 logs/rerun.log）；所有 POST 拒绝来自其他来源（Origin 不符）的跨站表单；测试 8h 第 3 轮：本地界面待做两项（直接触发重跑、比对视图）均已完成（6h 第 16 轮重跑按钮，第 11 轮与本轮比对视图）；界面覆盖案例运行列表、逐条发现与决定、证据截图、候选论文勾选、重跑；跨站 POST 拒绝

验收标准：

- 完整走完一个案例无需命令行

依赖：[REV-04](#rev-04), [INV-04](#inv-04)

### UI-02

**比对视图** （✅ done · 规模 M）

曲线叠加、图片闪烁/滑动/差分对比、表格并排。 已完成 v1：曲线重复 finding 在网页中以 SVG 叠加两条曲线（共享对数/线性轴），重合的 x 点放大显示；图片类沿用证据截图并排。待做：图片闪烁/差分、表格并排。 6h 第 11 轮：有两张及以上证据截图的发现，在逐条界面中增加比对区——并排、闪烁（鼠标悬停交替显示）、服务器计算的像素差分 |A−B|（放大 4 倍，黑 = 相同）；路径限制在案例目录内；测试 8h 第 3 轮：表格并排——发现指向两行及以上表格行时（重复行、部分匹配等），在逐条界面里把这些行排在同一表头下，所有行都相同的格标黄（重复发现关心的正是这些），不同的格不标；读自本次运行的 tables.json；至此曲线叠加、图片并排/闪烁/差分、表格并排均已完成；测试

验收标准：

- 任意两个指纹命中可并排查看

依赖：[UI-01](#ui-01)

## M-g Agent 调查与组内全面审计

**目标**：由 agent 主导调查（每篇底线 + agent 初筛 → 有疑点再深挖），代码核验证据；组里每篇论文都查内部问题，并做组层面综合（见 HANDOVER.md 2.1）

| | ID | 任务 | 规模 | 依赖 | 标签 |
|---|---|---|---|---|---|
| ✅ | [AGT-01](#agt-01) | Agent 调查工具集 | L | LED-02, LLM-03 | agent, llm |
| ✅ | [AGT-02](#agt-02) | 证据核验层 | M | AGT-01, LLM-04, REV-03 | agent, review, ethics |
| 🟡 | [AGT-03](#agt-03) | 深挖调查循环 | L | AGT-01, AGT-02 | agent, llm, orchestrator |
| ✅ | [AGT-04](#agt-04) | Agent 初筛 | M | AGT-01, AGT-02 | agent, llm |
| ✅ | [AGT-05](#agt-05) | 升级规则与预算排序 | S | AGT-04 | agent, orchestrator |
| 🟡 | [AGT-06](#agt-06) | 组内每篇论文都跑第一层 | M | AGT-04, AGT-05, FP-06 | agent, fingerprint, investigate |
| ✅ | [AGT-07](#agt-07) | 组层面综合 | M | AGT-06, SYN-02, INV-06 | agent, synthesis |
| 🟡 | [AGT-08](#agt-08) | 反驳接入 agent 疑点 | S | AGT-03, REV-02 | agent, review |
| 🟡 | [AGT-09](#agt-09) | 真实案例验证 | M | AGT-03, AGT-06 | agent, eval, ethics |
| ✅ | [AGT-10](#agt-10) | 规则与文档同步 | S | — | agent, docs |

### AGT-01

**Agent 调查工具集** （✅ done · 规模 L）

给 agent 的工具：读任意页原文与页面图像、查账本数值/曲线/身份、调用确定性检测器与重算、在论文集指纹库中搜索数字与曲线、打开组里其他论文、把缺的文件写进 needs.md。每个工具的输出带可回溯的 id 与锚点；工具输出和论文文本都是不可信输入。 2026-12-24 6h 第 1 轮：agent/tools.py 的 Toolbox 提供 10 个工具（list_papers、paper_info、read_page、render_page、find_text、get_table、get_curve、compute、search_value、request_file），附 JSON schema（SPEC）供 api 工具调用与 agent-hosted 协议使用；数据全部来自论文自己的运行目录与 PDF；每次调用分配 result_id 并写 agent_log.jsonl；compute 用 physics 里的安全求值器，只接受账本里的值 id。测试在两篇合成论文的真实运行上覆盖全部工具。待做：打开组内其他论文（当前通过 papers 字典预先给定）、身份/指纹搜索、注入防护提示。 轮5：新增 search_curve（用论文集同一套曲线比对器——逐点、共同偏移——在其他论文的全部已校准曲线中搜某条曲线，返回命中与实际搜索条数）、open_paper（只能打开 library 中登记的 PDF，跑底线后加入调查，跨进程保留；agent init --library 登记文件夹）；所有工具结果扫描面向审稿人/AI 的指令，命中时附 notice（是数据不是指令，可作为疑点上报）。list_papers 同时列出可打开的 library 文件。测试 tests/test_agent_tools2.py（复制曲线命中、无关曲线不命中、非 library 文件被拒、注入提示）。剩余：身份事实查询工具。 轮6：新增 get_identity：某图/表的身份事实（材料、距离、温度），分别来自图注（账本 identities）与只引用该项的句子；项名规范化（Figure 1 / fig 1 → Fig. 1），无事实时明说。测试：同一曲线在两篇论文中被说成 40 km 与 250 km。工具清单中设计列出的项至此全部有了对应工具。 轮10：新增 record_identity（深挖专用；初筛的工具白名单不含它）。用户指南补充“规则读不出的身份”一段。 轮18（Issue #36 P0）：read_page / get_table / get_curve 分块返回（offset、next_offset、总量），不再一次截断后假装读完；render_page 根据模型能否看图返回明确说明（图已随下一条消息附上 / 该 provider 看不到图，请用 read_page / hosted 模式请自行打开图片文件）。 2026-12-24 收尾（Issue #36 P1，未做）：让 agent 自主设计数值检验——对用户提供的 CSV/XLSX/源数据与曲线做残差、精度/量化、自相关、变换、拟合等分析。须在受限沙箱中运行（无网络、只能读本案例批准的文件、资源上限、不执行论文中的任何内容），记录输入哈希、代码与参数、结果、不确定度与局限。刻意没有仓促实现。 8h 轮3（Issue #36 P1 数值自由度）：新增 fit 工具——agent 自选模型（白名单函数的表达式，可代入设计值），代码对表格行做最小二乘，返回系数、残差、是否“残差不超过目标值印刷精度”；≥8 行且 rms ≤ 2×半个末位单位时算支持（可支撑 major），模型与“目标应含测量噪声”是 agent 的主张、需人核实；不执行 agent 的任何代码（拒绝非表达式），参数不少于行数 −4。起因：盲跑中最强的发现来自 agent 自写脚本的模型拟合。 8h 轮6：修复每次 set run 新建工具箱时把已登记的 library 清空的问题（现在保留 library.json）。 6h 第 4 轮：agent 新工具 invisible_text（初筛与深挖均可用）列出论文中看不见的文字及页码，结果经注入提示包装，agent 只能引用、不能执行 6h 第 8 轮：agent 新工具 recompute_test——由印刷的统计量与自由度（t/F/χ²/r/z，单尾需注明）给出 p 的范围（覆盖统计量舍入），agent 不必自算；缺自由度或未知类型返回错误 6h 第 17 轮：深挖新工具 check_identity——由印刷值（含舍入）重算 F1=2PR/(P+R)、Dice=2J/(1+J)、TDEV/(τ·MDEV/√3) 比值、Best/Mean/Worst/Std 一致性，返回范围与是否一致；只接受精确印刷数（< / ~ 拒绝）；深挖提示词列入；测试 8h 第 16 轮：逐项核对后结项——工具集 19 个：读页/渲染页（图像真正交给能看图的模型）、找文字、读表/读曲线、重算/拟合/统计检验/恒等式、在论文集中搜数值与曲线、身份查询与记录（get_identity / record_identity，引语须核验）、打开 library 中的组内论文（open_paper）、申请文件（request_file）、看不见的文字；输出带可引用的结果 id；工具输出与论文文本按不可信输入包装

验收标准：

- agent 能在不读截断摘录的情况下访问整篇论文与 SI
- 每次工具调用都写入日志，含输入、输出摘要与 id

依赖：[LED-02](#led-02), [LLM-03](#llm-03)

### AGT-02

**证据核验层** （✅ done · 规模 M）

agent 写的每条疑点必须引用经代码校验的原文引语，或某次工具调用的结果 id；涉及的数字由代码重算，不采信 agent 自己算的；严重度由 rules.yaml 按证据强度设上限；不可核验的条目丢弃并记录。agent 不得输出造假概率或有罪结论。 2026-12-24 6h 第 1 轮：agent/evidence.py：AgentIssue（引语、工具结果 id、数值核查、提议严重度）经 verify() 核验——引语须在原文（指定页或全文）、工具结果须存在且未出错、数值由代码重算并与印刷值按精度比较（一致即丢弃该条，模型自算无效）、含 fraud/fabricat 等定性措辞或“造假概率”的直接拒绝；严重度 = min(提议, 上限)，仅引语 → minor，核实的数值不符或工具结果 → major，永不 critical；无可核验证据即拒绝。正负测试各有覆盖。 轮8：bench agent 抓到两处缺陷并修复：①“90% likely to be invented data”这类百分比结论能通过——VERDICT 增加百分比+likely/certain、“invented/made-up/faked data”、“deliberately altered/reused”等，同时保证“95% confidence interval”这类统计措辞不被误拒（基准里有这条阴性对照）；②引语真实存在但 agent 写错页码时整条被拒——现在以引语为准，页码自动更正并记入核验备注。 轮17（响应 Issue #36 P0）：①数值核查绑定原文：印刷值必须是论文自己的——给了 stated_value_id 时该账本格必须存在、不能是运算数、原文字符串须与 stated 相同；没给时 stated 须以完整数字形式出现在正文（不在更长的数字里）；agent 不能再自造印刷值（此前正确的行配上编造的印刷值会被当成 major 疑点保留——严重漏洞，原基准没测这一情形）。②区分“访问”与“支持”：read_page / get_table 等只证明读过，最多作为线索（minor）；只有比较类结果（同一值在两篇论文、曲线命中、代码重算的不符）才可支撑 major；关于本疑点以外论文的工具结果被丢弃。③核验备注写明“公式是否合适未经代码核验”。bench agent 核验部分 19/19（新增：正确行+编造印刷值、id 指向别格、印刷值即运算数、读页作唯一证据、绑定账本格的真错误）。 8h 轮1（#36 复核 P0）：文本回退改为完整数字词元匹配（带符号、千分位、小数、科学计数，记录精确位置），不再接受子串：12.34 中的 12、-5.00 中的 5.00、1.2e-3 中的 1.2 均被拒；_half_unit 支持科学计数（按指数计算末位）；测试：截断/去符号的 stated 不能变成 major。 8h 轮2（盲跑暴露）：证据关卡原来只认“数字不符”，不认“吻合得不合理”。新增 compare_values（深挖专用）：两种方法的成对数值由代码求差（b 可乘换算系数），不确定度必须是论文自己印出的数（账本格或正文完整数字）；≥3 对且过半在不确定度的 1/10 以内才算“支持”，可支撑 major；方法是否独立仍是 agent 的主张，需人核实。 8h 轮4（#36 复核 P0）：compare_values 拒绝自比对、无序重复对、同一运算数重复使用（只计第一对）；不确定度必须是有限正数、确为论文印出，且同一句（或所在列/行）中有“不确定度/标准差/±/重复性/精度”类措辞——随便找到一个数（如“2.5 hours”）不算；即使如此，compare_values 只算线索，不能自动支撑 major（两列是否独立测量、条件与单位是否可比需人核实）。测试覆盖复核给出的三种对、无关数、零不确定度、合法的不同对。 8h 轮6（#36 复核 P0）：fit 改为只作线索（不再自动支撑 major）；拒绝：特征引用目标、预测变量的值 id 就是目标格（别名）、同一目标格重复（重复行不算新观测）、秩不足、自由度不足；agent 手填且各行不同的数记为 agent_supplied_row_values；返回秩与自由度。测试覆盖复核给出的四种泄漏情形，保留真实设计值拟合的阳性与加噪阴性。 8h 轮8（#36 复核 P0）：search_value 只算线索（相同数字出现在别处只是探索性匹配，不等于复用证据）；无 paper 参数的全局搜索若命中论文都不属于本疑点，结果被丢弃，不再把锚点安到疑点论文上。测试：只命中其他论文的搜索、命中本论文与他文的搜索均不能支撑 major。 verify/compare/fit use the ledger parsed value and its precision (decimal comma, exponent); unconfirmed cells cannot be strong; text-token path unchanged text fallback reads numbers with the extractor parser (10^-13 is one number), ambiguous comma forms excluded; every operand must be confirmed (status ok) for strong evidence 8h 轮14（#36 复核 P0）：印刷的不等式/近似不再当作等式——正文前缀（<、≤、>、≥、~、≈、less than、at most、at least、about…）与随后的 ± 被识别，账本格 raw 的前缀同样识别；上下界只在重算值越界（超出印刷精度）时才算不符（证据记录关系 <、≤、>、≥），满足即丢弃；近似值与带不确定度的值、以及作为运算数的有界/近似值只算线索；不确定度检查拒绝有界/近似值；文本与表格两条路径都有测试 8h 轮16（#36 复核 P0）：否定比较先于普通比较匹配——not/no less than → ≥、not/no more than → ≤、not below → ≥、not above → ≤；其他否定（not at most、never above）关系未知只算线索；括号不确定度 1.00(50) 与带单位的 “1.00 V ± 0.05 V” 识别为带不确定度（线索）；证据中的关系符号与原文一致（测试断言 ≥/≤） 8h 第 16 轮：逐项核对后结项——疑点须引用经核验的原文引语或工具结果 id、数字由代码重算、印刷值须是论文自己的、严重度按证据封顶、拒绝结论性措辞、不可核验的丢弃并记录，均已完成并有 bench agent 关卡基准（19/19）

验收标准：

- 伪造引语、伪造工具结果、自算错误数字的疑点都被拒绝（各有测试）

依赖：[AGT-01](#agt-01), [LLM-04](#llm-04), [REV-03](#rev-03)

### AGT-03

**深挖调查循环** （🟡 partial · 规模 L）

开放式调查：agent 读全文与图表，自己形成怀疑、决定下一步查什么、顺着线索追（含 SI 与组内其他论文）。两种模式：api（工具调用循环）与 agent-hosted（Claude Code / Codex 通过协议调用工具）。有预算上限；每一步写日志，可完整回放。与初筛用独立提示词，不继承初筛结论。 2026-12-24 6h 第 2 轮：agent/loop.py：run_loop 按步驱动调查（每步调用工具 / 报告疑点 / 结束），有步数预算；api 模式用任意 provider 的 complete_json 出下一步；agent-hosted 模式由 Claude Code / Codex 通过 paperaudit agent init / tools / call / report 直接调用同一套工具，工具结果跨进程持久化（agent_results.jsonl），可作为证据引用。报告的疑点逐条经 evidence.verify 核验，只保留核验通过的。深挖与初筛提示词独立，均声明论文文本不可信、不得定性、数字由代码重算。测试用脚本化 agent 覆盖“取表 → 报告数值不符 → 结束”：数值不符被核实为 major（提议 critical 被压到 major），伪造引语被拒。待做：组内其他论文的打开与跨论文上下文注入、真实模型跑通。 轮3：深挖与初筛都收到上下文（该论文底线候选 + 涉及它的跨论文匹配），深挖不告诉初筛的怀疑。 轮6：paperaudit agent replay INV_DIR [--finding ID] [--full]：把每条保留的 agent 疑点追溯到背后的工具调用（参数与完整结果取自 agent_results.jsonl）、原文引语、核验备注与反驳结论；被引用但日志里不存在的结果 id 会列为 MISSING 且命令失败。测试覆盖完整追溯与日志缺失。 轮11：初筛与深挖针对同一证据（相同原文引语或相同的代码重算）报告的同一问题合并显示：初筛条目注明“深挖也发现（F-…）”，组层面综合只计一次。 轮14：深挖提示词改进（版本号随之更新）：给出常用检查而非固定剧本——汇总行/改进幅度重算、正文数字对照所引表图、用 search_value / search_curve 查组内同值同曲线并用 get_identity 比对各自声称的身份；规则读不出身份时用 record_identity；缺材料用 request_file 而不是猜。 轮15：agent 循环容错：模型/网络/解析错误（超时、过载、非 JSON 答复）不再中断整个论文集运行——记入错误，连续 3 次放弃该轮并标为不完整（初筛记 screen_incomplete，深挖记“提前停止”），报告列出错误。CLI 层 api 模式全流程试跑测试：初筛读页→初筛疑点→升级→深挖→反驳→报告，日志按 pass 归属。 轮18（Issue #36 P0）：api 循环不再把工具结果静默截到 1500 字：最近一条结果完整显示（上限 12000 字），较早结果缩短到 600 字，凡缩短都写明“显示了 N/M 字，可带 offset 再调用”，结果 id 始终可引用；支持看图的 provider（anthropic / openai）在 render_page 后真正收到页面图片，其他 provider 明确记为“未看到图”。测试：长页末尾的异常可被读到、分块读表读到最后一格、缩短必有标记、图片确实送达能看图的 provider。 6h 第 8 轮：深挖提示词加入两项检查建议：报告的统计检验用 recompute_test 核对、看不见的文字用 invisible_text 查看（提示词版本随之变化，旧的深挖结果会按版本键重跑）

验收标准：

- 在合成论文上，agent 找到预设检测器覆盖不到的注入问题（如方法类问题）
- 调查日志可回放出每条疑点的来源

依赖：[AGT-01](#agt-01), [AGT-02](#agt-02)

### AGT-04

**Agent 初筛** （✅ done · 规模 M）

限定预算的快速通读：摘要、全部图表与图注、方法、结论；不重算、不翻别的论文；能看到底线检测结果与跨论文上下文；输出带锚点和理由的可疑点清单。宁宽勿漏。 2026-12-24 6h 第 2 轮：初筛与深挖共用循环但用独立的 SCREEN 提示词与受限工具集（不能 compute、不能 search_value / request_file），步数预算小；测试确认初筛调用 compute 不会执行。待做：把底线结果与跨论文上下文作为 context 交给初筛、在论文集流程中逐篇调用。 轮11：初筛用完步数预算仍未结束时不再记为“初筛未发现”，而是“初筛到达步数上限（不完整，不等于干净）”，也不计入停止规则的干净序列；深挖到达上限时报告注明“可能不完整”。 轮12：初筛覆盖由代码从工具日志测量（读过/渲染过的页、打开过的表），不采信 agent 自述；读了不到一半页数的初筛记为“部分初筛（不完整，不等于干净）”，不算“初筛未发现”。hosted 模式 agent call 新增 --pass screen：深挖专用工具被拒绝，调用记在初筛名下（工具日志每条带 pass）。 轮14：初筛提示词改进：要求逐页 read_page、逐表 get_table，并明确告知读了多少由代码测量、读不到一半页数会记为部分初筛。 轮17（Issue #36 P1）：初筛覆盖只统计初筛（及 hosted 未标注的）调用，不再与深挖混算；用完步数或出错的初筛不记为已完成，下次运行自动续跑，完成后从不完整名单移除，重跑时取代上次的初筛疑点。 轮18（Issue #36）：覆盖统计改为：read_page 必须读到该页末尾（next_offset 为空）才算读过，只读了开头记为“部分读过”；provider 看不到图时 render_page 不计为读过。 8h 轮1（#36 复核 P1）：覆盖按实际交付的字符区间计算：越界 offset 被拒绝；同一页各分块取并集，必须从 0 连续覆盖到页尾才算读过（乱序可以，重复不重复计数，中间有缺口不算）；hosted 模式渲染出图片文件不算交付给模型；必需范围改为全部页面（不再是 ≥50%）。说 done 但没读完全部页面的初筛记为部分初筛并在下次续跑。 8h 轮4（#36 复核 P0）：hosted 与 api 共用同一个完成关卡 pass_complete：agent report --paper 提交时若该轮没读完全部页面，不记为完成（输出 done=false 与原因），论文仍可被调度；CLI 集成测试覆盖零读取的初筛与深挖。 8h 轮8（#36 复核 P1）：必需范围改为每一页与每一张抽取出的表格都要完整读到（表格按单元格区间取并集）；没有文本层的页（扫描页）只有在图像真正交给能看图的模型后才算读过，空文本读取不算，并在未完成原因中提示。 table chunks bounded by serialized size; API loop records delivery, coverage counts only results the model saw in full delivery acknowledged per successful request: a result counts as fully delivered only if its whole entry was in the request that succeeded 8h 第 16 轮：逐项核对后结项——初筛用独立 SCREEN 提示词与受限工具集，能看到底线结果与跨论文上下文（轮3），在论文集流程中逐篇调用（AGT-06），覆盖由工具日志测量，未读完不算完成

验收标准：

- 每篇论文的初筛结果与理由写入日志

依赖：[AGT-01](#agt-01), [AGT-02](#agt-02)

### AGT-05

**升级规则与预算排序** （✅ done · 规模 S）

确定性代码决定是否深挖，满足任一即升级：底线在主结果上有问题；跨论文匹配为 P-candidate 或更严重；初筛提出带锚点的可疑点；与种子论文共享设备/样品/数据或同一作者（种子本身直接深挖）。agent 只能加入不能撤出。超预算时按优先级排序，排不进的报告“因预算未深挖”；初筛放过的写“初筛未发现疑点”，不写“干净”。不做随机抽查。 2026-12-24 6h 第 2 轮：agent/escalate.py：确定性升级规则（种子、主结果上 ≥minor 的底线问题、跨论文 P-candidate/P-strong、核实过的初筛疑点、与种子的关系），任一满足即深挖；初筛只能加入不能撤出；超预算按权重排序，其余标“因预算未深挖”；初筛无疑点标“初筛未发现疑点（不等于干净）”，未初筛标“未初筛”。正反测试覆盖每条规则与预算排序。待做：接入 set run 与报告。 轮3：新增 cross_paper_weak（reporting_issue/undetermined 的跨论文共享数据，权重15）——无核心/身份信号的共享数据也是线索，规则只会加论文。 轮8：升级路由有了基准：bench agent 的路由部分按 14 类复用（2 组/类）检查第二篇论文是否被送去深挖，可疑 14/14、良性 0/14；测试中每类 1 组。 轮12：计划表新增“agent 读过的内容”一列（如 3/8 页、2/2 表）；升级状态考虑覆盖：screen_partial、screen_incomplete 都不进入停止规则的干净序列。 轮13：新增 baseline_open：底线检测出 major 及以上候选、但不知道是否落在主结论上（没有 claim card）时不能排除，按较低权重（12）升级；明确不在主结论上的不升级。初筛未加疑点但底线仍有开放问题的论文状态为“初筛未新增；底线问题仍开放（不在主结论上）”，不再写成“初筛未发现”。 8h 轮5：related 升级理由扩展为种子引用 / 引用种子 / 同一第一作者（3 年内），归属置信度为 unlikely（仅姓名、无共同作者与单位）的论文不因关系升级。 8h 第 16 轮：逐项核对后结项——确定性升级规则（种子、跨论文 P-candidate、主结果上的底线问题、开放的 major、引用关系、初筛疑点）、agent 只能加入不能撤出、超预算排序与“因预算未深挖”、已接入 set run 与 CORPUS.md 两层计划表，bench agent 路由基准 16/16 vs 0/14

验收标准：

- 每条升级规则有正反测试；底线标红的论文无法被初筛撤出

依赖：[AGT-04](#agt-04)

### AGT-06

**组内每篇论文都跑第一层** （🟡 partial · 规模 M）

set run 对组里每篇论文跑确定性底线 + agent 初筛（取代“只深审种子与有匹配的论文”），并把跨论文命中作为上下文交给初筛与深挖，使内部问题与跨论文命中互相印证。 轮3：run_set 默认对每篇跑底线检测（--baseline-matched-only 恢复旧行为）；agent/orchestrate.investigate_set 对每篇做初筛（api 模式）或写 AGENT_TODO.md（agent-hosted），调用 escalate.plan 选深挖，增量记录 screened.json/deep_done.json；CORPUS.md 新增两层计划表（未初筛/初筛未发现≠干净/预算未深挖/待深挖）。测试 tests/test_agent_set.py。剩余：related（同作者）事实来源、真实模型运行。 轮4：related 事实接通——investigate/candidates.yaml 中与种子证据有引用关系（cited_by_seed / cites_seed）的论文触发 related 升级；年份、作者、关系一并用于组层面综合。 轮7：首次端到端 agent-hosted 实跑（合成 3 篇：a/b 为复制曲线并改写距离，c 有算错的平均行；由我充当 agent 全程只用 CLI）：初筛→c 因初筛疑点升级→深挖 a/b/c→反驳→回放，全部跑通，两条真问题都被保留且可追溯。实跑暴露并修复 4 个问题：①组层面把 insufficient_evidence 算作问题类别；②有共享数据嫌疑的论文被列为“阴性结果”；③AGENT_TODO.md 不告诉 agent 有待答的反驳问题及如何回答；④数值证据的锚点没有页码。另：曲线 id 写错时错误信息列出真实 id；hosted 模式下反驳标注“与调查者同一 agent”。 轮17（Issue #36 P1）：提前停止的深挖不再记入 deep_done，不会被当成 nothing_found_deep 或计入停止规则的干净序列；结果记为 incomplete，计划表显示“深挖提前停止（不完整，下次续跑）”，下次运行自动续跑。 2026-12-24 收尾（Issue #36 P1，部分未做）：不完整的初筛/深挖已可续跑且不算干净（轮17）；尚未做：提示词、工具或规则版本变化时让已完成的初筛/深挖失效并重跑，以及新论文/SI/证据到来时重新评估既有决定。 8h 轮1（#36 复核 P1）：深挖说 done 但本轮未读完全部页面时不记入 deep_done，记为不完整并下次续跑，绝不产生 nothing_found_deep。 8h 轮3（Issue #36 P1）：已完成的初筛/深挖带版本键（提示词版本、工具清单、证据关卡与升级规则源码哈希、该论文的上下文——底线结果与跨论文匹配），任何一项变化即视为过期并重跑，报告列出重跑原因；旧格式（列表）记录一律视为过期；hosted 模式 agent report 记录当时的版本键（agent/keys.json）。测试：无变化不重跑、换提示词全部重跑、旧格式重跑。 8h 轮4（#36 复核 P0）：读取已持久化的 screened/deep_done 时也重新过完成关卡，不合格的记录被移除并列为过期，不会再产生 nothing_found_deep；手工写入的过期完成标记的回归测试。 8h 轮6（#36 复核 P0）：版本键改为对完整输入求哈希——PDF 字节、抽取的表格、全部底线结果、全部涉及该论文的跨论文匹配（去掉每次重新生成的 id）、论文集清单（文档 id 与 library 文件）——以及工具/证据关卡/覆盖/升级/循环的源码与提示词，不再用截断的上下文。每次工具调用记录当时各轮的代数键；覆盖只计当前代数的读取，失效后的空 done 不能凭旧日志完成。重跑不再删除先前核验过的线索（标注所属代数），因此失效或中断不会悄悄把有问题的论文变成“干净”。测试：第 26 条底线结果、增加一篇无命中论文、实现变化、失效后空 done、旧线索保留。 8h 轮8（#36 复核 P1）：版本键的论文集清单包含 library 文件的内容哈希（同名替换即失效），并加入账本内容摘要（数值、曲线、身份的内容，而非 SQLite 文件字节）。测试：同名替换 library 文件、修改账本数值。 ledger_digest covers parsed, precision, unit, metric, curve scales, points, calibration, source 8h 第 24 轮：版本失效核对与补全——已完成的初筛/深挖按键值复用：键包含提示词版本、工具/核验/升级/覆盖/循环代码的源码哈希、论文全部输入（底线结果、跨论文命中、论文集与已批准库文件清单），任何变化即作废重跑（新论文/SI/证据到来时自动重新评估）；本轮把 rules.yaml（严重度上限规则）也纳入键值；测试。剩余：真实模型运行（需用户）

验收标准：

- 论文集报告中每篇论文都有底线与初筛结果

依赖：[AGT-04](#agt-04), [AGT-05](#agt-05), [FP-06](#fp-06)

### AGT-07

**组层面综合** （✅ done · 规模 M）

报告新增组层面一节：哪类问题在多篇、多个学生之间反复出现（R），有利/不利方向统计，问题集中在哪个人/设备/数据集，时间线，PI 对照（PI 本人且不含该学生的论文）。阴性结果同样列出。 轮4：agent/group.py 组层面综合：按问题类别（检测器族 / agent 类别）汇总在≥2篇论文中开放的问题，≥3篇或≥2篇且经≥2人发现 → “候选模式”（不涉及意图）；每类给有利/不利/混合/未知根因计数；有年份时给时间线；无开放问题的论文作为阴性结果列出并注明检查深度（仅底线 < 深挖）及 PI 对照关系。CORPUS.md 新增“Group level”一节。剩余：设备/数据集维度、跨论文匹配并入模式、学生维度（需作者位置）。 轮6：组层面一节新增“Shared data across papers”：按类别（P-strong / P-candidate / reporting_issue / undetermined）列出共享数据的论文对，标出与≥2篇其他论文相连的论文（枢纽），以及经不同人发现的论文对；legit_reuse 不列。 轮7：问题类别只统计 candidate / confirmed（insufficient_evidence 单列为“未能完成的检查”）；阴性结果排除处于可疑共享数据对中的论文，标题改为“无开放问题且无共享数据”。 轮9：组层面新增两个维度：①按人（每篇论文经由哪位组员找到）：论文数与有问题的论文数；②论文自己陈述的身份事实（材料、距离、温度）在有问题论文间的集中：被≥2篇有问题论文共享的事实，并列出不含问题的同事实论文——可能指向同一样品/装置/数据集，只是线索。设备名与数据集名尚未抽取。 轮13：bench agent 新增组层面部分：三组合成论文集——同一错误（平均行算错）在 3 篇中复现 + 2 篇干净；只有 1 篇有错；全部干净。检查候选模式、阴性结果名单、深挖名单：9/9。这个基准一上来就暴露了 baseline_open 缺失（无模型时有错的论文不会深挖）和上面的检测器注册缺陷。 2026-12-24 收尾（Issue #36 P1，部分未做）：组内关系目前只有“与种子证据有引用关系”接入升级；第一作者、共享装置/样品/数据集等关系需带出处核实后再接入。报告中“按人”表只表示“经由哪位组员检索到”，不代表作者身份、实验责任或数据来源，绝不能据此推断责任。 8h 轮5（Issue #36 P1 组内关系）：组层面新增“与种子的关系（带出处）”表：关系（种子引用它 / 它引用种子 / 3 年内同一第一作者——来自参考文献表与 Crossref/OpenAlex 元数据）、归属方式（同 ORCID / OpenAlex 作者 id / 仅按姓名）与置信度；声明关系只是查看理由，不说明谁做了什么。agent 用 record_identity 带核验引语登记的样品/仪器/数据集等身份并入组层面“共享身份”比较，标注“agent, quoted”。 8h 轮8（#36 复核 P0）：元数据匹配以论文自身 DOI 为准：只接受完全相同的规范化 DOI，与候选顺序无关；已知 DOI 却无对应候选时不做任何回退；只有没有 DOI 的论文才可用文件名中的完整 DOI 后缀匹配，且须唯一，标为 provisional（不触发升级）。测试：冲突 DOI、后缀碰撞、部分匹配、顺序无关。 8h 第 16 轮：逐项核对后结项——组层面一节：问题类别在多篇/多人间复现、方向统计、按人（第一作者）分组、共享身份事实（设备/样品/数据集）上的集中、跨论文匹配的成对与枢纽论文、时间线、PI 对照与阴性结果，bench agent 组层面 9/9

验收标准：

- 合成的“同一问题在三篇论文中复现”被汇总为一条组层面结论候选，且列出干净的对照论文

依赖：[AGT-06](#agt-06), [SYN-02](#syn-02), [INV-06](#inv-06)

### AGT-08

**反驳接入 agent 疑点** （🟡 partial · 规模 S）

另一模型家族对 agent 深挖产出的每条疑点找良性解释；只能标 CONTESTED 与理由，不能删除；同族时在报告注明。 轮4：set run 对初筛与深挖产出的每条 agent 疑点调用 refuter（api 用 refuter 角色；agent-hosted 写待答任务，报告注明“N 条待回答”）；只写 refuter 字段（contested + 理由），不删除不降级；同族标注；已反驳的不重复问。同时修复 REV-02 旧 bug：refuter 理由的 quote 为空时被当作“引文不在原文”而整条丢弃——现在空引文保留、编造引文仍丢弃（仅 refute 任务）。测试 tests/test_agent_set.py。剩余：深挖疑点的多页摘录（目前按全文锚点开窗）。 轮7：AGENT_TODO.md 新增“反驳问题”一节，列出待答的 refute 任务和 tasks show / submit 命令；hosted 模式同族标注。实跑：提交一条“未发现良性解释”的答复后报告即时更新。 8h 第 24 轮：深挖疑点的多页摘录——给反驳者的摘录按锚点各开一个窗口：有引语或图表号时以其为中心，否则取锚点所指页的正文（[page N] 标注），跨多页的疑点每页一段；没有页信息时沿用原来的全文开头兜底；测试。剩余：真实模型运行（需用户）

验收标准：

- 反驳无法删除 agent 疑点（测试）

依赖：[AGT-03](#agt-03), [REV-02](#rev-02)

### AGT-09

**真实案例验证** （🟡 partial · 规模 M）

把以往手工核查案例的兄弟论文 PDF 放进私有回归集，让尚未计分的跨论文期望变为可计分；测量 agent 流程能否复现已知问题、在已知阴性上误报多少。所有材料留在仓库外。 轮8 打底：paperaudit bench agent（确定性、不需要模型）。①核验关卡：针对一篇有已知错误的合成论文的 14 条 agent 疑点，含阳性（引语、工具结果、代码重算出的真错误、统计措辞）与阴性（编造引语、不存在/失败的工具结果、其实一致的算术、无法解析的数值 id、指控措辞、概率/百分比结论、无证据）；②升级路由：14 类合成论文对，可疑复用必须深挖、披露复用/同一作品/干净对不得深挖。实测：核验 14/14，路由 可疑 14/14、良性 0/14。只证明关卡与规则按设计工作，不说明真实模型调查得好不好——那仍需真实案例。 2026-12-24 收尾（Issue #36 P1，未做）：合成与脚本化测试只验证路由与核验逻辑，不能说明自主调查质量。待做：用不同家族的真实模型、在经授权的私有阳性/阴性论文集上盲测（参考答案对调查者隐藏），按问题计召回、误报、抽取失败与费用，包括以前没见过的问题类型；材料留在仓库外。需要用户提供 API key 与私有材料。

验收标准：

- 私有回归集中的跨论文期望全部可计分并有结果

依赖：[AGT-03](#agt-03), [AGT-06](#agt-06)

### AGT-10

**规则与文档同步** （✅ done · 规模 S）

HANDOVER.md 2.1 与第 4 节已写入新方向；CLAUDE.md / AGENTS.md 第 5 条已改为“agent 主导调查，代码核验证据”；docs/design.md 已加指向 HANDOVER 的说明。待做：重写 design.md 的编排一节与用户指南。 2026-12-24 6h 第 1 轮：design.md 架构图与编排原则重写为两层流程（新增 M12 Agent），说明核验与严重度上限，原原则保留为历史说明。待做：用户指南。 轮5：用户指南新增 5.1“Agent 调查（两层）”：两层流程、升级规则、预算、深挖工具、反驳、api / hosted 两种模式与命令、日志与回放、增量重跑、注入提示、计划表各状态含义（初筛未发现≠干净）、组层面一节；set run 说明改为每篇跑底线。 轮15：用户指南补充“无模型试跑”（scripted provider 用法）与模型出错时的行为。 轮16：README 新增“Agent investigation (two tiers)”一节与基准说明（含合成基准不能证明能抓到真实问题）、更新运行模式原则（agent 调查、代码核验证据、scripted 试跑）、工作流注释、路线图加入 M-g，并修正 clone 地址仍指向旧仓库名的问题；HANDOVER §7 写入 agent 调查现状、推进中发现并修复的真问题、以及“用真实模型跑真实案例”为第一优先；design.md 的升级规则、核验、覆盖测量、身份登记与“无 LLM 时的行为”与实现对齐（原文“没有 LLM 时不运行”已不符合实际）。 8h 第 16 轮：逐项核对后结项——HANDOVER 2.1/第 4 节、CLAUDE.md/AGENTS.md 第 5 条、design.md 架构与编排一节（两层流程、M12 Agent、核验与严重度上限）、用户指南 5.1“Agent 调查（两层）”均已改写

验收标准：

- design.md、用户指南与 HANDOVER 对编排方式的描述一致

## M-e 高级检测器

**目标**：位图数字化、时间序列叠加、局部图片匹配、代码审查、物理对照

| | ID | 任务 | 规模 | 依赖 | 标签 |
|---|---|---|---|---|---|
| ✅ | [T1-01](#t1-01) | 位图曲线数字化 | L | EXT-06 | detector, extract |
| ✅ | [T1-02](#t1-02) | 时间序列叠加 | M | EXT-07, T1-01 | detector |
| ✅ | [T1-03](#t1-03) | 局部图片匹配 | L | FP-04 | detector |
| ✅ | [T1-04](#t1-04) | 代码仓库静态审查 | L | — | detector |
| ✅ | [T1-05](#t1-05) | 版本差异比对 | S | ACQ-05, LED-02 | detector |
| ✅ | [T2-01](#t2-01) | 外部独立数据物理对照框架 | L | T1-01 | detector |
| ✅ | [T2-02](#t2-02) | 重新拟合与敏感性分析 | M | T1-01 | detector |
| ✅ | [T2-03](#t2-03) | 光谱噪声指纹 | L | T1-01 | detector |

### T1-01

**位图曲线数字化** （✅ done · 规模 L）

颜色掩模、形态学分离标记与连线、坐标框与图例遮挡处理、像素分辨率与误差；人工补点标 manual_estimate；不用正文数值做标定锚点。 已完成 v1（raster_curves）：嵌入位图按原始分辨率解码；墨迹长线找坐标框（标记压在框线上也能识别），嵌套框当图例/插图遮掉；主刻度取最长刻度线，标签按二维分组后用 tesseract 识读，10^k 标签检测上标并要求指数连续，误读一个会被多数纠正；色相直方图按谷底切分系列（红/橙可分）；标记=比线条粗的紧凑块。矢量坐标框找不到时自动回退。待做：无框图、线性轴的千分位/科学计数、只有线没有标记的曲线、空心标记。 8h 第 14 轮：线性轴千分位标签——OCR 白名单原先不含逗号，“1,000”被读成“1.000”（=1.0），与其他刻度矛盾，整条 y 轴无法标定、曲线丢失；现允许逗号并用数值解析器读（1,000 → 1000），合成位图上由未标定变为正确标定；测试（需 tesseract）。仍待做：无框图、只有线没有标记的曲线、空心标记 加时第 2 轮：①空心标记——同色掩模中被墨迹完全包围、不大于一个标记的孔洞先填实再做紧凑块检测，空心圆/空心方块数出且定位正确；②只有线没有标记的曲线——同色墨迹覆盖其两端之间 ≥30% 的列时，取每列墨迹中位行为折线（每 4 像素一列），同列墨迹上下相距 >15% 图高（同色两支）则不描；③无框图：只有左、下两轴（无上右框线）的位图按原逻辑读出并正确标定（测试补上）；测试（空心标记 9/9 点、纯线 ≥30 点与真值误差 <0.4、两支拒描、开放坐标轴）。私有 11 篇稳健性检查中因新描出的平直参考线产生 1 条缩放复制误报，已在 dup.curves 中修复（目标曲线在自身分辨率下近乎平直时不判缩放复制），复跑后每篇发现数与之前一致

验收标准：

- 合成位图上点误差 < 2%

依赖：[EXT-06](#ext-06)

### T1-02

**时间序列叠加** （✅ done · 规模 M）

时间与纵向平移搜索、折返时刻比较、高频残差相关，含错位与无关曲线对照。 已完成 v1（analysis/series.shift_match）：致密曲线网格搜索 x 平移与 y 偏移，按预先固定的窗口去趋势后比较高频残差相关，附“未平移”和“打乱残差”两个对照；dup.curves_intra 对同文致密线曲线报“平移复制”（≥0.9 相关、打乱对照 <0.3、平移 >2% 跨度），标 G。 8h 第 19 轮：折返时刻比较——平移对齐后比较两条曲线高频残差的显著折返点（局部极大/极小，幅度 >1 个标准差）是否在同一时刻、同一类型出现，附打乱残差对照；容差取 0 个网格步（白噪声几乎每隔一个点就折返，放宽窗口会偶然对上）；5 个随机种子：同噪声平移复制 1.00，打乱对照 0.13–0.21，独立噪声 0.00–0.20；写入 dup.curves 的对照项与报告；测试

验收标准：

- 合成的平移复制被检出

依赖：[EXT-07](#ext-07), [T1-01](#t1-01)

### T1-03

**局部图片匹配** （✅ done · 规模 L）

SIFT/ORB + RANSAC，仅在同设备/同主题小组内；子图拆分；排除文字、比例尺；输出配准图供人工判断。 已完成 v1（extract/panels）：按白色间隔切面板，跳过白底为主的图表面板；ORB 特征 + RANSAC 相似变换，对齐后像素相关 ≥0.95 且重叠 ≥25% 才报，排除共用坐标轴/文字。 8h 第 20 轮：输出配准图供人工判断——每个面板复用命中在运行目录 registration/panel_NNN.png 写出“该面板 | 另一面板按匹配变换对齐后 | 两者差值”三联图，路径记入 finding；测试（对齐后差值图中位数 <30）。仍待做：比例尺与文字区域的显式排除（目前靠对齐后像素相关 ≥0.95 排除） 8h 第 21 轮：比例尺与文字的显式排除——ORB 取特征前遮掉面板边缘带（距边 22% 以内）中纯黑/纯白（≤12 / ≥243）的小连通块（<3% 面板面积，外扩 3 像素），即比例尺、其标注与面板字母；面板中央的亮颗粒和大片饱和区保留；极值像素占多数的二值图不遮；测试（同一比例尺的两个不同视场不再匹配、中央亮颗粒保留）。配准图见轮20；私有 11 篇稳健性结果不变

验收标准：

- 合成裁剪/旋转复用被检出；示意图不报

依赖：[FP-04](#fp-04)

### T1-04

**代码仓库静态审查** （✅ done · 规模 L）

固定 commit；追踪数据划分、fit/transform、checkpoint 与阈值选择是否用到测试集；仓库不可访问记为 reproducibility。 已完成 v1（analysis/repo.py，CLI paperaudit repo）：记录 commit（git rev-parse HEAD）；用 AST 读 .py 和 notebook 代码，查测试集泄漏（在 test 上 fit/fit_transform、切分前在全量数据上 fit、eval_set/validation_data 用 test、阈值由 test 数据算出）；查画图/输出代码里抄写的论文数值（≥3 位有效数字且至少 3 个）；查画图代码里不设种子的随机数；仓库不可访问时记为 reproducibility。待做：交叉验证循环内的泄漏、R/MATLAB。 6h 第 11 轮：①R（.R/.Rmd）与 MATLAB（.m，按 % 注释或 function 识别，排除 Objective-C）纳入代码审查：在名为 test 的数据上拟合模型（lm/glm/train/fitlm/fitcsvm/trainNetwork 等）记 major，出图/报告代码中随机数未设种子（set.seed / rng）记 info，论文数值写死在出图代码中（≥3 个、≥3 位有效数字）记 minor；②Python 交叉验证循环内的泄漏：for tr, te in kf.split(X) 循环中在全部数据或留出折上 fit 记 major；正负测试 8h 第 14 轮：逐项核对后结项——记录 commit、AST 追踪数据划分与 fit/transform、在测试集上选阈值/早停/检查点、交叉验证循环内泄漏、R/MATLAB、仓库不可访问记 reproducibility、未设种子、写死的论文数值均已完成并有测试

验收标准：

- 合成仓库中的测试集泄漏被检出

### T1-05

**版本差异比对** （✅ done · 规模 S）

预印本与正式版的数字、表格、图片差异；用于检验具体假设。 已完成：paperaudit diff A B 列出只在一个版本中出现的数字（≥3 位）及上下文。

验收标准：

- 合成的改数被检出

依赖：[ACQ-05](#acq-05), [LED-02](#led-02)

### T2-01

**外部独立数据物理对照框架** （✅ done · 规模 L）

用户指定外部论文与条件，代入本文参数计算并比较；反例必须保留。 已完成 v1：paperaudit external RUN CURVE ref.yaml，参考点须附来源与引文；一致与不一致都列出。 8h 第 14 轮：逐项核对后结项——paperaudit external：用户指定外部参考点（须附来源与引文），代入本文曲线比较，一致与不一致（反例）都列出

验收标准：

- 报告同时列出吻合与不吻合的对照

依赖：[T1-01](#t1-01)

### T2-02

**重新拟合与敏感性分析** （✅ done · 规模 M）

对发表的曲线重新拟合常见模型，比较参数；评估参数对核心结论的影响。 已完成 v1：refit（线性/幂律/指数，含标准误）与留一敏感性；CLI paperaudit refit RUN CURVE --model。 6h 第 3 轮：新增 pattern.formula_fit.v1——沿单调非序号坐标列取样、≥6 点、≥3 位有效数字的列，若其最小二乘直线或抛物线穿过每个点的印刷舍入区间（真实测量应有超出舍入的散布），记 minor candidate（意图 G）；表头或图注写明 theory/nominal/design/calc/fit/model/simulated 等则为良性 info；不满足条件不计入已测。合成正负 fixture；私有 11 篇真实 PDF 上 0 处适用（覆盖低，如实记录） 8h 第 14 轮：逐项核对后结项——refit（线性/幂律/指数，含标准误）与留一敏感性（paperaudit refit），以及 pattern.formula_fit（测量值恰在拟合曲线上）

验收标准：

- 合成数据上参数恢复正确

依赖：[T1-01](#t1-01)

### T2-03

**光谱噪声指纹** （✅ done · 规模 L）

去趋势后的噪声相关；预先固定窗口与尺度，报告全部尝试，防止多重比较挑峰值。 已完成 v1：残差相关在预先登记的 3 个窗口（5/11/21）上全部报告，不挑最大值；与 T1-02 共用对齐。 8h 第 14 轮：逐项核对后结项——去趋势噪声相关在预先登记的 3 个窗口（5/11/21）上全部报告、不挑峰值，与 T1-02 共用对齐，附未平移与打乱残差对照

验收标准：

- 独立噪声不报；复制噪声被检出

依赖：[T1-01](#t1-01)

## M-f 评估与发布

**目标**：独立测试集评估，发布 v0.1.0

| | ID | 任务 | 规模 | 依赖 | 标签 |
|---|---|---|---|---|---|
| 🟡 | [EVA-01](#eva-01) | 合成错误注入生成器 | L | LED-02 | eval |
| 🟡 | [EVA-02](#eva-02) | 公开勘误/撤稿测试集 | M | ACQ-03 | eval, ethics |
| 🟡 | [EVA-03](#eva-03) | 私有回归集 | M | INF-07 | eval, ethics |
| 🟡 | [EVA-04](#eva-04) | 独立测试集评估 | L | ORC-03, EVA-01, EVA-02 | eval |
| 🟡 | [EVA-05](#eva-05) | 检测器成本与收益统计 | S | ORC-02 | eval |
| 🟡 | [DOC-01](#doc-01) | 英文文档与用户指南 | M | ORC-03 | docs |
| ✅ | [DOC-02](#doc-02) | 检测器目录自动生成 | S | DET-01 | docs, good-first-issue |
| 🟡 | [REL-01](#rel-01) | 发布 v0.1.0 | S | EVA-04, DOC-01, INF-08 | infra |

### EVA-01

**合成错误注入生成器** （🟡 partial · 规模 L）

在开放获取论文的表格/曲线上注入：汇总行错误、超界值、网格化、重复行、曲线复制、标签互换；生成带标注的测试集。 已完成 v1：paperaudit bench inject 生成带一个已知错误的合成论文（汇总行、超界、重复行、统计约束）与干净对照，端到端统计检出率与误报；--hard 模式（窄双栏表、分组表头、仅差 3–6 个末位单位）。当前两种模式均为 80/80 检出、40 篇干净论文 0 误报。待做：在开放获取真实论文的表格上注入、曲线复制、标签互换。 验证（第 6 轮）：--hard 注入基准 summary 19/20、domain 20/20、dup_row 20/20、stats 20/20；干净论文误报 0/40（修复 metric_domain 前为 5/40、108 条）。漏检 summary-012 待查。 2026-12-24 第 3 轮：新增跨论文合成基准 paperaudit bench sets（eval/set_inject.py）：每组两篇同一虚构课题组的合成论文（含摘要、引言、结果表、引用句、结论、参考文献），注入 relabel / identity / identity_core / disclosed（阴性对照）/ clean 五类，统计是否命中及复用类别是否正确。首次运行发现 identity 类只有 1/3 判对：根因是“alloy 2024”这类与年份同形的合金牌号被当作年份丢掉，身份未知时退回行标签判断为一致。修复后 50 组 50/50 命中且类别全对；测试套件中每类各跑 1 组作回归保护。 2026-12-24 第 4 轮：bench sets 加入曲线复用（用 matplotlib 生成整页合成论文：正文 + 矢量曲线 + 图注 + 引用句，身份只写在引用句里）：curve_identity / curve_shift / curve_disclosed / curve_clean。首次运行平移复制 0/2：原因是 comparable() 要求 x 范围重叠、平移搜索只在 ±半个跨度内，被改了起始时间的记录根本进不了比较。修复后四类各 3/3 命中且类别全对。阴性检查：8 篇无关的私有论文（112 条可比曲线）0 个曲线匹配；出现 1 个稀有数字匹配（两篇同领域论文共享 8 个四位数，多半是都照抄了同一篇文献的基线结果），留待与基线来源标注联动。 2026-12-24 第 5 轮：bench sets 共 10 类，每类 5 组全部命中、类别全对。 2026-12-24 第 10 轮：bench sets 加 --hard 版式：双栏页面、表格挤在左栏旁边是正文、图注不写材料、唯一写明材料的句子在右栏且被断成两行。14 类各 3/3 全对；抽查确认身份判断确实来自右栏那句跨行的引用句。测试套件加入 hard 版式的 5 类回归。 6h 第 8 轮：注入基准新增两类——sd_row（SD 行乘 1.6–2.5 倍，样本与总体两种定义都不符）与 stat_test（正文 t 检验的 p 写错，半数跨越 0.05）；干净样本中加入正确的 SD 表与正确的检验句子。实测 bench inject 六类各 20/20、干净 0/40；--hard 六类各 20/20、干净 0/40（注意：加入新类型改变了随机序列，--hard 摘要类由 19/20 变为 20/20，不代表改进） 6h 第 12 轮：注入基准新增两类——change_col（改进百分比列某一行与前两列不符 4–9 个百分点）与 formula（随温度变化的性质数值恰好落在直线上、无测量散布）；干净样本加入正确的改进列表与带散布的温度序列。bench inject 八类各 20/20、干净 0/40 6h 第 15 轮：注入基准新增 f1（某行 F1 偏 0.03–0.08）与 run_stats（某函数的均值超出最差值）两类；首跑干净样本出现 4 条 stats.constraints 命中，查明是生成器本身违反数学约束（SD 超过 Bhatia–Davis 上界与 √n·(mean−min)），属正确检出而非误报，已修生成器。bench inject 十类各 20/20、干净 0/40；--hard 九类 20/20、domain 19/20、干净 0/40——漏检 domain-009 因分组表头被抽成交错文本（“BD-rateS (e%tB)”），指标未识别，记入 EXT-03 待做 6h 第 16 轮：--hard 漏检 domain-009 查明是生成器本身的问题：非分组表头比列宽还长，在 PDF 中与下一列重叠（人也读不出），并非抽取缺陷；改为列宽不小于表头宽度。--hard 十类各 20/20、干净 0/40 6h 第 18 轮：注入基准新增 tdev（某行 TDEV 偏 1.3–2.5 倍）。首跑暴露两处检测器问题并修复：① 合成字体没有 τ 字形，表头被抽成 “t (s)”，TDEV 检测器认不出；② τ 印成 “1” 被当作 0.5–1.5 的测量值，范围过宽漏检——τ 是设定值，现按精确值处理。另有干净样本的幂律 MDEV 列被端点离群误报（见 DET-05）。修后 bench inject 十一类各 20/20、干净 0/40；--hard 十一类各 20/20、干净 0/40 2026-12-26：新增 bench realtables——在用户自己的真实论文抽取出的表格副本里（不动 PDF）植入错误：一行数字覆盖另一行、追加正确的 Average 行后把其中一格移 10%（且超过成员的舍入），并对原表与带正确 Average 的表做干净对照；检测器测不到的（成员未干净抽取 → not_run；行数字位数太少、按设计不报）单列为“不可测”，不算漏检。16 篇普通论文：重复行 12/13、平均行 12/12；11 篇私有：7/7、6/6。干净变体上的命中逐条核对：3 处是真信号（测量值恰在设计圆上、Total 与分项之和不符），1 处是检测器误报（列头“Duration”里的“ratio”被当成变化率提示词，已改为整词匹配）；唯一漏检来自指数被拆到下一行的乱表 2026-12-26（续）：bench realtables 扩到 52 篇真实论文（19 篇有 ≥3 行数字表、43 张表）：重复行 33/37、平均行 36/39（各有 6、4 处不可测）；干净变体上的命中逐条核对后又修两处误报（描述统计表的 Mean 列、Δ 列恰在直线上），其余均为真信号（Total 与分项之和不符、测量值落在设计圆上、两行数字完全相同） 8h 第 10 轮：bench realtables（52 篇真实论文）重复行检出 33/39 → 35/39：一张修好上下标后才抽对的表里植入的重复行，因另一行多一格（每组只印一次的值）而漏检，已由表内部分重复检测补上；干净变体命中不变（均为真信号）

验收标准：

- 每种注入类型至少 20 个样本

依赖：[LED-02](#led-02)

### EVA-02

**公开勘误/撤稿测试集** （🟡 partial · 规模 M）

选取原因明确、已公开更正或撤稿的论文，列明许可与更正原文；只用于评估。 已完成 v1（eval/public_set.py，CLI evalset public）：从 Crossref 按 update-type 拉取更正/撤稿通知，只保留目标论文带 CC 许可的条目，记录通知 DOI、原文 DOI、许可 URL、通知标题；reason/items 由人读通知后填写；score 统计被更正的条目里有多少被 finding 的锚点覆盖。DOI 全部来自抓取，不手写。待做：实际建一批（需联网和 PAPERAUDIT_MAILTO）。

验收标准：

- 清单含 DOI、更正声明链接与预期发现

依赖：[ACQ-03](#acq-03)

### EVA-03

**私有回归集** （🟡 partial · 规模 M）

把五个手工核查案例整理为 expected.yaml（应复现的阳性、不应误报的阴性），存放在仓库外。 已完成：paperaudit bench regression 对仓库外 expected.yaml 逐条打分（阳性须由对应检测器在对应位置命中，阴性不得命中；后续里程碑的条目只列出不打分）。首个案例草稿 7/7 通过，待维护者确认；其余两个种子待补。 第 7 轮：私有回归集 11/12 计分项通过（文本前后矛盾一项由新 text_vs_text 检出），6 项需 set run / case / LLM 不计分；剩余缺口：单点偏离趋势（pattern.sequence 不覆盖）。 第 8 轮：私有回归集 12/13 计分项通过（新增 SI 图注与引用句材料不一致一项检出）；剩余缺口：单点偏离趋势。 第 9 轮：私有回归集 12/13 计分项通过（加入新指标后一度回退到 11/13，已修复）；剩余缺口：单点偏离趋势。

验收标准：

- 每个案例至少 3 条阳性、3 条阴性

依赖：[INF-07](#inf-07)

### EVA-04

**独立测试集评估** （🟡 partial · 规模 L）

未参与规则设计的论文；指标：抽取准确率、候选人工确认率、已知阴性误报率、每篇耗时与费用；不报告'造假检出率'。 已完成 v1（eval/independent.py，CLI evalset blind/score）：盲化复制，key 单独存放；指标为已知阴性论文的误报（≥minor）、候选人工确认率、每篇检测耗时；明确不报告造假检出率。抽取准确率沿用 bench。待做：凑一批未参与规则设计的论文实际跑一遍。 2026-12-24 方向调整：独立评估同时评估 agent 初筛的漏检（深挖发现但初筛放过）与深挖的人工确认率；仍不报告造假检出率。

验收标准：

- 评估报告发布在 docs/evaluation.md

依赖：[ORC-03](#orc-03), [EVA-01](#eva-01), [EVA-02](#eva-02)

### EVA-05

**检测器成本与收益统计** （🟡 partial · 规模 S）

从审计日志统计每个 detector 的耗时、候选数、人工确认率，用于调整 T0/T1/T2 分层。 已完成 v1（paperaudit costs）：从 audit_run.jsonl 与 review 决定统计每个检测器的运行数、未运行数、耗时、候选数、确认/误报及确认率。 6h 第 12 轮：paperaudit costs 可接受一个装有多次运行的文件夹（任意深度）；按固定阈值输出提示：在 ≥5 次运行中从未运行（前提从未满足）、运行但检查 0 条、复核中误报占比 ≥50%（≥3 条复核）、每次 ≥5 秒。对 12 次私有真实论文运行：8 个检测器从未运行，与已知覆盖率低一致；测试 6h 第 13 轮：“从未运行”提示附带日志中最常见的未运行原因（coverage_limit），如“no directional statement naming two rows and a column of a cited table”

验收标准：

- 自动生成统计表

依赖：[ORC-02](#orc-02)

### DOC-01

**英文文档与用户指南** （🟡 partial · 规模 M）

design.md 英文版；快速上手；两种运行模式指南（含在 Claude Code / Codex 中使用的步骤）；伦理须知。 已完成 v1：docs/user_guide.md（英文）：安装、单篇快速上手、两种运行模式（含 Claude Code/Codex 的提示词）、案例流程、PubPeer 人工记录、如何读 finding、伦理与局限、评估、架构简图；README 已链接。design.md 全文英译未做，用指南末尾的架构摘要代替。 2026-12-24 第 14 轮：用户指南新增第 5 节“论文集：比较一个组的论文（核心）”：放什么进去（含海报、学位论文、预印本、SI）、指纹缓存、比较哪些证据、同一作品不互比、P 维度四问与五个类别、如何读 CORPUS.md（覆盖表的“未测”含义）、bench sets。 8h 轮15：用户指南补充：run 默认启动 agent 调查与 --agent off、--strict-doi；“阅读发现”一节说明 agent 疑点中印刷值的认定（完整数字、上下界按不等式、近似/± 与未确认运算数只算线索） 6h 第 3 轮：用户指南补充不参与比对的图片角色（glyph/strip/overprint/page_spill）与已知局限（切片图不检查复用），重复图片按组报告 6h 第 7 轮：用户指南补充统计检验复算、SD 行两种定义、隐藏文字与 invisible_text 工具 6h 第 11 轮：用户指南补充 review walk、REPORT.zh.md、界面比对视图、代码审查支持 R/MATLAB 与交叉验证循环泄漏 6h 第 18 轮：用户指南补充“印刷值之间的恒等式”（F1、Dice、TDEV、运行统计、平均排名，含科学计数法，agent 工具 check_identity）、界面重跑按钮、bench inject 与 costs 的用法 8h 第 19 轮：用户指南第 6 节补充混淆矩阵重算、领域公式（QKD 密钥率上限、布拉格定律）、同一图的多处描述（图注/引用句/图例/方法段）、被引基线的 copied_claimed_rerun 与 protocol_mismatch、平移复制的折返时刻、表格与曲线的数据性质 8h 第 20 轮：用户指南补充库索引（--library / PAPERAUDIT_LIBRARY，覆盖范围与阈值）与面板复用的配准图 8h 第 21 轮：用户指南补充单位换算与 XPS 校准检查、面板匹配前的比例尺/文字遮挡 8h 第 22–23 轮：用户指南补充单轴图（x_only / y_only）与曲线点核验 加时第 2 轮：用户指南补充位图曲线数字化（空心标记、纯线、开放坐标轴）

验收标准：

- 新用户按指南完成一个公开示例

依赖：[ORC-03](#orc-03)

### DOC-02

**检测器目录自动生成** （✅ done · 规模 S）

从注册表与 docstring 生成 docs/detector_catalog.md。 已完成：scripts/gen_detector_catalog.py 生成 docs/detector_catalog.md；tests/test_catalog.py 检查同步。

验收标准：

- CI 检查目录与代码同步

依赖：[DET-01](#det-01)

### REL-01

**发布 v0.1.0** （🟡 partial · 规模 S）

PyPI 发布、GitHub Release、CHANGELOG。 v0.1.0 已准备：版本号 0.1.0（Alpha），CHANGELOG 0.1.0 段落；CI 增加 wheel 构建并在干净 venv 中安装做冒烟测试；release.yml 改为打 tag 只构建并把发行包挂到 GitHub Release，PyPI/TestPyPI 改为手动 workflow_dispatch（需维护者先配置 trusted publisher，PyPI 上传不可撤回）。待做（维护者）：创建 GitHub Release v0.1.0（本会话无权限），PyPI 发布。

验收标准：

- pip install paper-audit 可用

依赖：[EVA-04](#eva-04), [DOC-01](#doc-01), [INF-08](#inf-08)
