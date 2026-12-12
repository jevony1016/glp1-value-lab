# GLP-1 Value Lab

面向减重与代谢领域创新药研发资产的行业观察、分阶段风险调整净现值（rNPV）估值与历史许可首付回测智能体（v0.3）。

本项目为复旦大学国际金融学院技术转移硕士（MTT）《技术资产评估》课程研究原型，全部数据严格源自 23 份公开披露文件（SEC Form 10-K、上市公司业绩与许可公告、ClinicalTrials.gov 历史版本、BIO 2011–2020 行业统计及 CDC/WHO 流行病学报告），不依赖付费金融终端，不含任何非公开或企业内部数据，仅用于学术研究与教学演示，不构成投资建议或医疗决策意见。

## 核心能力

- **五环节闭环架构**：公开检索筛选 → 要素结构化抽取 → 行业景气与七大风险单向映射 → 离线 Python 标准库零幻觉复算 → 同源多格式报告与来源溯源导出。
- **人机协同与合规守门**：内置三道人工审阅闸门与联网前逐项域名授权协议；底层离线引擎强制校验公开域名白名单、源文件 SHA-256 哈希、估值基准日时间截点防泄露及风险防双重计量。
- **双层公开数据验证**：
  - 商业销售参数留出校准（2024Q1–Q3 训练 / 2024Q4 留出，3 系列平均 MAPE 由 16.7% 降至 8.9%，完整保留变差序列）与 BIO 内分泌临床成功率经验贝叶斯收缩正则化（累计获批概率 7.87% → 6.84%）；
  - 三案例全球单资产口服 GLP-1 税前许可首付逐时点回测（HS-10535、SYH2086、YP05002，MAPE 由 27.3% 降至 24.1%，首例稀疏窗口误差 55.4% 完整保留不事后反调）。
- **零外部依赖**：纯 Python 标准库实现，内置 39 项自动化回归与边界停机测试（全部通过）。

## 目录结构

```text
glp1-value-lab/
├─ README.md                                        # 项目说明与快速复现指南
├─ LICENSE.txt                                      # 非商业研究许可协议
├─ build_package.py                                 # 白名单技能包构建脚本
├─ prepare_release.py                               # 样例报告重建脚本
├─ dist/
│  ├─ glp1-value-lab-workbuddy-skill-v0.3.zip       # 可直接导入 WorkBuddy 的独立技能包
│  ├─ manifest-v0.3.json                            # 技能包文件清单与 SHA-256 哈希
│  └─ 交付清单-v0.3.md                              # 版本交付说明
└─ skill/
   ├─ SKILL.md                                      # 技能主指令（含五步人审与联网授权规范）
   ├─ scripts/                                      # 离线 rNPV、校准、三案例回测与报告导出引擎
   ├─ data/                                         # 23 条公开来源台账、3 资产输入快照与回测底稿
   ├─ references/                                   # 方法论、七大风险映射、冒烟测试与交接预案
   ├─ assets/                                       # 样例输出（Word/HTML/Markdown/JSON/CSV）
   └─ tests/test_agent.py                           # 39 项自动化单元测试与停机拦截验证
```

## 快速开始（本地复现）

环境要求：Python 3.10+（无需安装任何第三方依赖库）。

```bash
# 1. 运行自检（校验 23 条公开来源、哈希、时间截点与白名单）
python -I -B -X utf8 skill/scripts/glp1_agent.py selfcheck

# 2. 运行 YP05002 / HS-10535 / UBT251 演示估值与报告导出
python -I -B -X utf8 skill/scripts/glp1_agent.py demo --out outputs

# 3. 运行销售曲线与临床概率参数校准
python -I -B -X utf8 skill/scripts/glp1_agent.py calibrate --out outputs

# 4. 运行三案例口服 GLP-1 许可首付逐时点回测
python -I -B -X utf8 skill/scripts/glp1_agent.py backtest --out outputs

# 5. 运行全部 39 项自动化回归与守门测试
python -I -B -X utf8 skill/tests/test_agent.py
```

## WorkBuddy 技能导入

1. 下载 `dist/glp1-value-lab-workbuddy-skill-v0.3.zip`（顶层包含 `SKILL.md` 及完整离线脚本与公开来源台账）。
2. 在腾讯 WorkBuddy 中新建项目并导入该技能 ZIP（或按 `skill/references/github-and-import.md` 配置项目指令与资产目录）。
3. 按 `skill/references/smoke-test-and-answer-key.md` 执行五道标准验收题验证。

## 许可协议与免责声明

本项目依据根目录 [`LICENSE.txt`](LICENSE.txt) 采用非商业研究许可发布，未经书面授权不得用于任何商业用途。所有测算结果仅作学术研究与方法论探讨之用，不构成投资、法律或医疗建议。
