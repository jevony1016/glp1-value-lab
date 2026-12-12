# GLP-1 Value Lab｜WorkBuddy 交接、降级路线与静态演示备份指南

版本：v0.3｜更新日期：2026-11-29｜适用场景：WorkBuddy 客户端导入、独立验收与 12-12 结课现场演示

> 本文件借鉴课程示范案例的“E 交接说明 + F 静态备份 + Go/No-Go 降级预案”，保证即使现场遇到网络中断或 WorkBuddy 平台波动，答辩仍可在 10 秒内无缝衔接、全部数字可核验。

---

## 一、WorkBuddy 导入与独立验收流程（两阶段分离）

遵循课程工程纪律：**搭建者自测 ≠ 独立验收**。

1. **阶段 1：本地工程自检（已完成）**
   - 压缩包结构核验、顶层 `SKILL.md` 检查、独立解压复跑 `selfcheck`、`demo`、`backtest` 及 `test_agent.py` 全部 39 项自动化回归测试均已通过。
2. **阶段 2：WorkBuddy 客户端真实导入与独立验收（待非公司受限网络执行）**
   - **导入方式 A（首选）**：在非受限网络环境打开 WorkBuddy → 技能/项目上传入口 → 导入 `dist/glp1-value-lab-workbuddy-skill-v0.3.zip`（若需回溯可用 v0.2）。
   - **导入方式 B（若当前客户端版本不支持 ZIP 技能包）**：在 WorkBuddy 新建「GLP-1 Value Lab」项目 → 粘贴 `skill/references/project-instructions.md` 作为项目指令 → 上传 `skill/references/` 与 `skill/assets/samples/` 关键冻结文件作为项目知识库资产。
   - **独立验收动作**：由非搭建成员在全新对话窗口依次运行 `smoke-test-and-answer-key.md` 中的 **T1–T4 基础冒烟测试**与 **TC-001~TC-005 五道固定综合题**，逐题保存截图、运行时间、回答摘要与核验结论，不修改项目内原始数据。

---

## 二、Go / No-Go 降级决策矩阵（借鉴课程六天执行方案）

| 现场 / 客户端测试结果 | 决策路径 | 现场演示组合 |
|---|---|---|
| **WorkBuddy 读取资料 + 模板输出 + 调用 Python 均通过** | **路线 A（完整动态）** | WorkBuddy 现场提问 1–2 道核心题 + 展示预生成完整 Word/HTML 报告与三案例回测 |
| **WorkBuddy 读取资料与模板输出通过，但不能执行 Python 脚本** | **路线 B（双轨协同，推荐稳健版）** | 本地 `python -I -X utf8 skill/scripts/glp1_agent.py` 负责实时复算/改参演示 + WorkBuddy 读取冻结结果负责结构化解释与问答 |
| **现场断网 / WorkBuddy 登录异常 / 响应超时 > 20 秒** | **路线 C（静态备份无缝接替）** | 操作人当场口头宣布“切换静态备份”，10 秒内切至本地离线静态备份包（预渲染 HTML 报告、Word、3×3 敏感性与回测结果、预录演示视频/截图） |

---

## 三、静态演示备份资产索引（零外链、断网可用）

以下静态文件均已随技能包或项目仓库本地就位，不依赖任何外部网络或字体服务：

| 备份模块 | 对应本地文件（相对 `skill/`） | 用途 |
|---|---|---|
| 核心单资产完整研究样例 | `assets/samples/yp05002/report.html` / `report.docx` | 展示 10 节商业级估值报告、三情景、3×3 敏感性与来源溯源 |
| 另两资产研究底稿 | `assets/samples/hs10535/report.html`、`assets/samples/ubt251/report.html` | 现场追问临床前 vs 注射三靶点差异时随时调出 |
| 三案例历史作价回测报告 | `assets/samples/asset-backtest.html` / `asset-backtest.docx` / `asset-backtest.json` | 核心评分项（25%）：展示 MAPE 27.3%→24.1%、稀疏误差保留与归因 |
| 参数校准与迭代记录 | `assets/samples/calibration-report.html`、`assets/samples/iteration-record.html` | 展示 9/3 销售校准（16.7%→8.9%）与内分泌先验正则化迭代 |
| 技术说明书与使用指南 | `assets/guide/technical-manual.docx`、`assets/guide/user-guide.docx` | 对应课程要求“技术说明书/资料包”交付物 |
| 统一口径、风险映射与五题答案 | `references/unified-scope-and-risk-mapping.md`、`references/smoke-test-and-answer-key.md` | 答辩 Q&A 2–3 分钟高难度追问的即查底稿 |

---

## 四、现场演示操作与切换检查单

1. **演示前 15 分钟检查**：确认本地离线 HTML 全部能在 Chrome 打开；确认命令行可一键跑通 `python -I -X utf8 skill/scripts/glp1_agent.py selfcheck`；提前打开 WorkBuddy 网页标签页（或准备好预录 60 秒动态演示视频）。
2. **动态演示原则**：只使用已冻结版本的输入与数据，**绝不在现场临时引入未经核验的新数字**；若参数改动演示，只改 1 个预设演示参数（如 `annual_net_price_change` 从 `-0.02` 改为 `0`）并展示中心格/rNPV 联动变化。
3. **异常切换口令**：若动态页面卡顿超过 15–20 秒或报错，演示操作员立即口述：“为保证 7 分钟节奏，切换至本地静态备份继续演示”，由备份负责人无缝切屏展示对应静态 HTML 章节，不冷场、不慌乱。
