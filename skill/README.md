# GLP-1 Value Lab｜研究与估值技能

版本0.3，2026年11月29日（较v0.2新增统一口径与7大风险单向映射、T1–T4冒烟测试与五题标准答案、WorkBuddy交接与Go/No-Go降级预案；历史v0.2包保留不覆盖）。面向GLP-1减重/代谢药物的技术资产研究、许可预分析和公开数据验证。

## 第一次拿到资料包，从这里开始

1. 打开[五分钟入门](references/start-here.md)，理解任务、术语与课程验收。
2. 看assets中的[YP05002研究报告](assets/samples/yp05002/report.html)和[参数校准报告](assets/samples/calibration-report.html)。报告不依赖聊天上下文。
3. 在WorkBuddy导入本地技能包，启用glp1-value-lab；先让它解释输入/输出，再运行研究任务。
4. 用自己的公开来源和参数副本执行；来源、日期、事实、估计和现金流能回查。

## 功能与输入输出

| 功能 | 输入 | 输出 |
|---|---|---|
| 行业/资产研究 | 一句任务＋公开资料 | 行业与资产画像、来源/事实记录 |
| 许可拆解 | 已读公开交易条款 | 首付/里程碑/提成/权益拆解Word、HTML |
| 估值 | 资产、适应症、权利/现金流地区、基准日、参数和来源 | 完整Word/HTML报告、JSON、现金流CSV、三情景和敏感性 |
| 参数校准 | 历史销量、许可、开发转化率 | 冻结训练参数、留出评估、误差、校准报告 |
| 实际结果比较 | 估值结果＋单独的实际结果证据 | 同口径误差、资格检查、迭代记录 |
| 缺项与验收 | 来源/参数/运行环境 | 核验任务、5题应答标准、运行日志 |

WorkBuddy组织自然语言研究与获准公开检索，Python负责固定计算和文件产出。无额外LLM API、内部连接器或外部Python依赖。

## 导入WorkBuddy

在技能管理/添加技能选择本地包：`glp1-value-lab-workbuddy-skill-v0.3.zip`（历史归档版 `v0.2.zip` 同目录保留）。ZIP第一层直接含SKILL.md、README、scripts、references、data、assets、templates、tests，不套父目录。确认文件读取与Python执行权限，按软件安全提示操作。

启动指令：

> 使用glp1-value-lab，先读取入门、方法、数据和报告标准。说明你能接收的输入与产出。把包内3个资产研究、公开数据校准和验证报告输出到我的工作目录，格式为中文Word和离线HTML。计算用固定脚本；记录每项来源与估计依据，再给出决策解释。

新资料任务：

> 针对我给的GLP-1公开资料，生成资产参数和来源注册表副本，保留原始定位与SHA-256。先核验基准日、适应症、地域和缺项，再执行估值。输出执行摘要、临床/市场/许可画像、三情景、敏感性、可比验证和条件建议，Word与HTML同源。

完整官方技能页链接为 https://www.workbuddy.ai/docs/zh/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills 。检索摘要显示支持本地技能包；当前企业网络阻断完整页面，未绕过。包结构与本地脚本实测、客户端实际导入分别验收，只在获准环境使用。

没有本地技能入口时，采用老师示范的自定义项目指令＋资料资产方式，粘贴references/project-instructions.md并接入本包资料；先确认脚本是否能执行。不把静态样例浏览说成运行成功。

## 本地执行

```sh
python -I -X utf8 scripts/glp1_agent.py selfcheck
python -I -X utf8 scripts/glp1_agent.py demo --out outputs
python -I -X utf8 scripts/glp1_agent.py calibrate --out outputs
python -I -X utf8 scripts/glp1_agent.py backtest --out outputs
python -I -X utf8 scripts/glp1_agent.py analyze --input data/inputs/yp05002.json --sources data/source-registry.json --out outputs
python -I -X utf8 tests/test_agent.py
```

新资料无需改安装目录。复制资产示例、来源注册表及evidence目录到工作目录，增添公开证据，`--sources`指向自己的注册表。`--actual`只在估值后用于结果检查。新输出在新目录，原始数据只读。

## 数据与验证覆盖

23条公开来源记录、12个季度销售观测、6笔许可，3个资产现金流研究案例，另有HS-10535、SYH2086、YP05002三笔全球单资产许可首付作价回放。公开资料包括公司公告/财报、临床登记历史版本、CDC流行病学和BIO开发转化率。没有阿斯利康、企业内部、未授权或付费终端数据。

参数校准不是基础大模型训练：销售9训练点+3留出点，口服许可2训练案+1留出案，临床概率采用外部领域统计正则化。每项模型有独立输入和实际误差；3个销售验证不能替代课程要求的3个历史资产估值回测。美国现金流和全球许可对价也不能机械等同，资格不足的资产比较不算误差。

## 三案作价回放与许可

[三案例作价回测报告](assets/samples/asset-backtest.html)统一比较税前美元首付款；实际完成/付款来自S19/S21/S17，输入训练只含更早可比。平均绝对百分比误差27.3%→24.1%，第一案因仅1个可比仍55.4%，不隐去高误差。时间窗口、预测冻结与逐案证据随包保留。首付不是完整合同现值，模型规则在2026年制定，不能称真实事前盲测；课程子口径和小组签署另确认。

使用许可：学习、教学、非商业研究和同伴验证允许；**未经书面授权不得商用**，包括商业估值/咨询/SaaS/培训/Agent或模型开发和企业营利活动。详见LICENSE.txt。此为自定义非商业源代码可见许可，不是MIT/Apache或OSI开源许可。[GitHub与导入](references/github-and-import.md)说明仓库资料阅读和技能安装的区别。

## 文档规范与报告

使用Microsoft Office蓝灰白主题，中文宋体/西文Times New Roman、小四12pt、20pt行距、A4。标题、表题、来源与页码明确；无卡片边框、装饰横竖线和表格网格。HTML单文件离线，Word为真正DOCX。

商业报告以研究对象、执行摘要、证据、价值驱动、估值、验证与决策建议为主；参数依据和方法局限集中于表和附录，不混进安装/制作过程。课程需披露AI范围和人工贡献，以真实完成情况记录。

## 资料导航

[报告结构](references/report-standard.md) · [模型方法](references/methodology.md) · [公开证据](references/public-sources.md) · [来源政策](references/source-policy.md) · [版式](references/style-guide.md) · [验收](references/validation.md) · [统一口径与风险映射](references/unified-scope-and-risk-mapping.md) · [冒烟与五题答案](references/smoke-test-and-answer-key.md) · [交接与降级备份](references/demo-handover-and-static-backup.md)
