"""Detailed asset/industry report, driven by input status, public records and model results."""
import copy

PARAMETER_NAMES={
'reference_sales_usdm':'参考产品净销售（百万美元）','reference_capture_factor':'相对参考产品规模系数',
'net_annual_price_usd':'患者年净收入设定（美元）','operating_margin':'经营现金流转化率',
'discount_rate':'资金时间价值折现率','royalty_rate':'许可提成预算设定',
'buyer_surplus_fraction':'买方价值预留比例','exclusivity_years_after_launch':'上市后现金流期限（年）',
'annual_net_price_change':'年度净价变化率'}
STAGES={'preclinical':'临床前','phase1':'临床Ⅰ期','phase2':'临床Ⅱ期','phase3':'临床Ⅲ期','filing':'申报'}
TERRITORIES={'worldwide':'全球','worldwide_ex_Greater_China':'全球（不含中国大陆、香港、澳门、台湾）',
'global_with_China_option':'全球（中国推广 / 独立商业化含有条件选项）',
'worldwide_ex_mainland_China_HongKong_Macau':'全球（不含中国大陆、香港、澳门）'}
MODES={'oral_small_molecule':'口服小分子GLP-1受体激动剂','injectable_triple_agonist_peptide':'注射型GLP-1/GIP/glucagon三受体激动剂肽'}


def render_generic(result,data,sources,calc):
    a,p=result['asset'],data['assumptions']['parameters'];registry={s['id']:s for s in sources}
    base=result['models']['v1'][1];region=a.get('valuation_region',a['territory'])
    approved=result['assumption_status']=='human_approved'
    lines=[f"# {a['asset_name']}｜技术资产研究与估值预分析",'',
           f"基准日{a['as_of']}；现金流地区{region}；授权权益{a['territory']}；单位百万美元。",'',
           '## 执行摘要',f"本报告评估{a['asset_name']}在{a['indication']}适应症下的研发资产现金流，使用{p.get('revenue_mode','patient_funnel')}收入路径和分阶段rNPV。模型基准值{base['asset_rnpv_usdm']:.2f}，许可预算余额{base['upfront_budget_proxy_usdm']:.2f}；具体结论依据当前输入，不套用其他资产临床资料。",'',
           '## 1. 资产与公开证据',
           f"权益方{a['owner']}；机制{a['target']}；模态{a['modality']}；阶段{STAGES.get(a['stage'],a['stage'])}；适应症{a['indication']}。"]
    for sid in result['input_source_ids']:
        s=registry[sid];f=s.get('facts',{})
        if f.get('asset')==a['asset_name']:
            lines.append(f"[{sid}]已读原始事实：{f}。")
    narrative=data.get('research_sections',{})
    lines+=['## 2. 行业/商业研究',narrative.get('industry','行业观点应由本资产适应症/地域相符资料形成，当前未提供研究文字。'),
            '### 临床与差异化',narrative.get('clinical','本案临床研究文字未提供，补对应公开依据。'),
            '### 商业路径',narrative.get('commercial','商业规模、支付与竞争说明见参数依据；可提供进一步行业研究文字。'),
            '## 3. 参数与收入路径','| 参数 | 值 | 依据 |','|---|---|---|']
    for key,val in p.items():
        lines.append(f"| {key} | {val} | {data['assumptions']['rationales'].get(key,'详见结构化输入依据')} |")
    lines+=['## 4. 三情景资产rNPV','| 情景 | 收入尺度 | 研发成本现值 | 资产rNPV | 许可预算余额 |','|---|---:|---:|---:|---:|']
    for r in result['models']['v1']:
        lines.append(f"| {r['scenario']} | {r['peak_sales_usdm']:.2f} | {r['development_cost_pv_usdm']:.2f} | {r['asset_rnpv_usdm']:.2f} | {r['upfront_budget_proxy_usdm']:.2f} |")
    lines+=['## 5. 敏感性与许可条件','|价格因子/规模因子|0.8|1.0|1.2|','|---|---:|---:|---:|']
    for factor,row in zip([.8,1,1.2],result['sensitivity']['matrix']):lines.append('|'+str(factor)+'|'+'|'.join('不可用' if x is None else f'{x:.2f}' for x in row)+'|')
    lines += [f"本案提成设定{p['royalty_rate']:.1%}，买方收益预留{p['buyer_surplus_fraction']:.1%}；里程碑按输入事件/金额/时点与条件概率计算，条款适用范围见依据。",'## 6. 使用与校核',
              'AI整理材料和解释，固定脚本计算；研究对象、假设与最终结论由使用团队复核。',
              '研究参数已完成团队复核。' if approved else '研究参数范围与依据待团队复核。',
              narrative.get('limitations','行业/临床实证和研究范围需按本案来源核对。'),'### 决策建议',narrative.get('recommendations','根据临床、商业和权利范围的未决项安排尽职调查；未提供额外决策文字。'),'## 7. 引用与复算']
    for sid in result['input_source_ids']:
        s=registry[sid];lines.append(f"[{sid}] {s['organization']}，{s['title']}，发布{s['published_on']}，提取{s['retrieved_at']}，定位{s['locator']}。{s['url']}")
    lines.append('输入SHA-256：'+result['input_hash'])
    return '\n'.join(lines)+'\n'


def render(result,data,sources,calc,calibration=None,comparison=None):
    a,p=result['asset'],data['assumptions']['parameters']
    if a['asset_name'] not in ('HS-10535','YP05002','UBT251') or a.get('valuation_region')!='US' or p.get('revenue_mode')!='reference_sales' or 'obesity' not in a['indication'].lower():
        return render_generic(result,data,sources,calc)
    registry={s['id']:s for s in sources}; used=set(result['input_source_ids'])
    for sid in result['input_source_ids']:
        if sid not in registry:raise ValueError('Source missing')
    actual_source=next((s for s in sources if s.get('facts',{}).get('asset')==a['asset_name']),None)
    f=actual_source['facts'] if actual_source else {}
    if actual_source:used.add(actual_source['id'])
    base=result['models']['v1'][1]; scenarios=result['models']['v1']
    low=min(s['asset_rnpv_usdm'] for s in scenarios); high=max(s['asset_rnpv_usdm'] for s in scenarios)
    oral=a['modality']=='oral_small_molecule'
    approved=result['assumption_status']=='human_approved'
    parameter_state='研究参数已完成团队复核' if approved else '研究参数依据与估计区间见附录，待团队最终复核'
    lines=[f"# {a['asset_name']}｜GLP-1技术资产研究与估值预分析", '',
           f"GLP-1 Value Lab · 研究报告 V0.2｜估值基准日：{a['as_of']}｜资料整理：2026年11月15日",'',
           '## 执行摘要',
           f"本报告支持GLP-1研发资产的许可筛选与尽职调查，回答三个问题：标的解决什么临床 / 商业问题，公开证据能支持多大商业规模，价格与研发条件变化如何影响资产价值。对{a['asset_name']}分别计算技术资产风险调整净现值（risk-adjusted net present value，rNPV）及许可预算；两者不是同一估值对象。",
           f"在本报告美国市场现金流范围内，三情景rNPV为{low:,.2f}–{high:,.2f}百万美元，基准值{base['asset_rnpv_usdm']:,.2f}百万美元。基准峰值销售尺度{base['peak_sales_usdm']:,.2f}百万美元，剩余阶段累计批准概率{base['approval_probability']:.1%}。授权合同覆盖{TERRITORIES.get(a['territory'],a['territory'])}；合同首付的全球权益范围不能与美国现金流估值机械等同。",
           f"核心判断：{'口服小分子有降低给药负担的商业潜力，但必须以差异化临床证据和长期耐受性兑现' if oral else '多受体药物的商业价值取决于疗效、体重管理质量、长期安全性和制造条件，而不只是靶点数量'}。本阶段优先核实临床开发路径、付费患者规模、净价以及权益 / 成本分配；不应仅凭名义里程碑总额对资产高低排序。",
           '资料覆盖：已读公开交易、历史临床登记、已上市产品销售和价格、流行病学及开发成功率统计。商业参数与许可条件的研究估计在文中给出依据、区间与复算方法。', '',
           '## 摘要与关键词',
           f"围绕{a['asset_name']}，报告将公开证据转化为资产画像、赛道判断、销售尺度、分阶段rNPV、许可经济和情景区间。美国成熟产品销售用于商业规模参考，疾病领域统计用于临床成功率先验，历史许可用于市场法交叉检验。结论服务于价格区间讨论、资料核验和交易条件设计；不对未披露合同作确定推断。",
           '关键词：GLP-1；技术资产估值；风险调整净现值；许可交易；公开数据校准', '',
           '## Abstract',
           f"This report evaluates {a['asset_name']} as a development-stage GLP-1 asset for licensing screening and due diligence. Public clinical records, commercial benchmarks and development-transition statistics are linked to staged cash flows, rNPV, scenario analysis and licensing economics. The US cash-flow valuation is distinguished from the broader contractual rights. Parameter estimates and empirical calibration are documented to support reproducibility and decision analysis.", '',
           'Keywords: GLP-1; technology asset valuation; rNPV; licensing; public-data calibration', '',
           '## 1. 研究任务、资产范围与决策场景',
           '### 1.1 用户与实际问题',
           '使用对象是研发项目评估人员、技术交易团队与课程评审。早期资产往往缺乏当期营业收入，不能直接以成熟公司利润倍数定价。需要把临床进展、市场支付能力、剩余研发投入、授权地域和交易风险分担映射到现金流。',
           '典型任务是输入一个分子、适应症、权益地域与基准日，核对公开证据并计算条件化区间，判断哪些参数是交易前必须验证的信息，提出付款结构和下一步资料要求。输出不是单一报价，而是来源清晰的研究结论、情景区间和可修改模型。',
           '### 1.2 本报告的估值对象',
           f"分子{a['asset_name']}；原始权益方{a['owner']}；机制{a['target']}；{MODES.get(a['modality'],a['modality'])}；本次计量以肥胖 / 长期体重管理为主要商业范围。现金流地区为美国，许可披露地区为{TERRITORIES.get(a['territory'],a['territory'])}。糖尿病及其他适应症的增量未直接相加，以避免患者重叠与权益重复估值。", '',
           '## 2. 标的技术、临床与许可画像',
           '### 2.1 技术路线及差异化问题',
           ('口服小分子有望扩大接受每日口服给药的人群，并改变储运、制造与给药便利性。但便利性不能替代疗效和安全性。关键研究问题包括受体选择性、暴露-效应关系、食物影响、胃肠耐受性、停药比例、长期治疗坚持与适应症有效剂量。' if oral else '三受体策略以GLP-1、GIP和glucagon的共同作用探索代谢获益。需要理解每条通路对体重、血糖、体成分和耐受性的影响，并核对剂量爬坡、给药依从性、制造纯度和临床人群。早期短疗程结果不能直接外推长期规模用药。'),
           '### 2.2 基准日临床状态与证据质量',
           f"模型基准阶段为{STAGES.get(a['stage'],a['stage'])}。交易公告记载的阶段为“{f.get('stage_at_announcement','未提供')}”；这一信息在交易公告之后可用于解释交易，但基准日模型输入应独立核对其当时公开性。",
           ]
    if a['asset_name']=='YP05002':
        lines += ['历史登记NCT07089823的V2提交于2025年7月31日、公开于2025年8月6日，记载Ⅰ期、随机、安慰剂对照、单次 / 多次递增剂量、预计76名健康试验参与者。预计起始2025年8月19日、主要完成2026年4月12日；本报告不把后续更新的完成日期或样本量倒灌入2025年12月8日输入。[S14]',
                  '这类Ⅰ期健康人试验主要回答安全性、耐受性、药代动力学（pharmacokinetics，PK）与初步药效学（pharmacodynamics，PD），不等于已经证明肥胖人群减重疗效。交易公告称药友将完成现有Ⅰ期试验；“执行试验”与“最终负担研发费用”是不同合同问题，故模型保留成本分配参数。[S02]']
    elif a['asset_name']=='UBT251':
        lines += ['公告披露中国Ⅰb期三剂量组共36人，12周给药；最高剂量完成者平均体重下降15.1%，安慰剂体重增加1.5%。这是小样本、短疗程、完成者口径，不能与其他药物较长疗程的全分析集做直接优效排名。中国Ⅱ期已启动也不自动等于海外Ⅱ期；美国现金流模型保守保留Ⅰ期路径，等待海外登记与监管资料确认。[S03]']
    elif a['asset_name']=='HS-10535':
        lines += ['公告将HS-10535描述为临床前口服小分子。临床前到Ⅰ期的70%通过率来自研究情景，而不是BIO临床阶段统计；需进一步取得毒理、CMC与首次人体试验准备的公开证据。[S01]']
    lines += ['### 2.3 真实披露条款与模型设定分开', '| 项目 | 公开披露 | 商业解释 |', '|---|---|---|',
              f"| 标的 / 双方 | {a['asset_name']}；{actual_source['organization'] if actual_source else a['owner']} | 单分子许可，不以公司总市值代替资产价值 |",
              f"| 首付款 | {f.get('upfront_usdm','未披露')}百万美元 | 对应授权权益；付款时点与条件另见后续证据 |",
              f"| 里程碑上限 | {f.get('milestones_cap_usdm','未披露')}百万美元 | 事件触发的名义总额，不是确定现金或当前现值 |",
              f"| 提成 | {'未披露具体比例' if f.get('royalty_rate') is None else f['royalty_rate']} | 不能把未披露填0后当作完整合同 |",
              f"| 地域 | {TERRITORIES.get(a['territory'],a['territory'])} | 美国现金流只覆盖合同的一部分 |",
              f"| 交割 / 付款描述 | {f.get('completion','未提供')} | 将来付款用语需后续原始材料确认 |", '',
              f"本报告提成设定{p['royalty_rate']:.1%}、成功支付等里程碑名义设定合计{sum(m['amount_usdm'] for m in p['milestones']):.2f}百万美元、买方预留{p['buyer_surplus_fraction']:.1%}，是输入里的估价条件，不声称是该合同未公开分项。[参数依据表]", '',
              '## 3. 行业景气与商业化环境',
              '### 3.1 需求规模不等于可变现市场',
              'CDC/NCHS基于2021年8月至2023年8月调查，报告美国20岁及以上成人肥胖比例40.3%，严重肥胖9.4%。这支持需求问题的重要性，但不能把所有患者立即视为支付、处方和持续治疗需求；付费人群还受适应症、医保、负担能力、诊疗识别及坚持治疗影响。[S13]',
              '本模型从成熟产品净销售建立商业尺度，同时保留人群×治疗率×份额×患者净收入的漏斗核对。这样避免用未经证实的“千亿市场”数字直接替代资产收入。',
              '### 3.2 已兑现收入与产品替代',
              '| 2024年产品收入系列 | Q1 | Q2 | Q3 | Q4 | 全年 |', '|---|---:|---:|---:|---:|---:|',
              '| Zepbound（美国） | 517.4 | 1,243.2 | 1,257.8 | 1,907.2 | 4,925.7 |',
              '| Mounjaro（全球） | 1,806.5 | 3,090.8 | 3,112.7 | 3,530.1 | 11,540.1 |',
              '| Trulicity（全球） | 1,456.3 | 1,245.6 | 1,301.4 | 1,250.2 | 5,253.5 |',
              '单位：百万美元。来源S06–S09；各季发布日期为2024年4月30日、8月8日、10月30日和2025年2月6日。Mounjaro与Trulicity的糖尿病收入不直接相加为肥胖市场。全年数据为报告的行业背景；基准日早于2025年2月6日时，估值仅使用已发表季度资料。',
              'Zepbound与Mounjaro增长证明相关疗法已有真实商业需求，Trulicity下降又说明成熟产品也会面临新药替代。赛道高增长和单资产成功是两回事：创新资产必须用差异化疗效、耐受性、剂型、供应与支付方案获取份额。[S06–S09，研究分析]',
              '### 3.3 支付、净价和供应约束',
              '2025年2月25日礼来公布5mg小瓶美国自费价格499美元/月；同年12月1日降到399美元/月，高剂量特定自费计划为449美元/月。公开自费价格的下降表明支付与竞争约束不能忽略，但并不等于厂家全部渠道的平均实现净收入。[S10,S11]',
              '模型对患者漏斗采用公开价格×12个月×80%净实现系数，80%是研究情景，并设置60%–100%检验。参考净销售路径已经包含成熟产品当期价格与数量，不能再次将同一次降价同时压低参考销量和折现率。未来年度2%价格下降仅是独立竞争情景，非企业指引。',
              '### 3.4 竞争与交易信号',
              '口服小分子许可与三受体注射肽许可都体现合作方扩展技术组合的意愿；再生元HS-20094的80百万美元首付和较低双位数提成显示成熟阶段不必然拥有更高首付。阶段、地区、成本责任、保留权益与合作战略必须同时比较。[S01–S04,S15,S16]', '',
              '## 4. 估值框架、数据源与参数校准',
              '### 4.1 先生命周期判断，再选方法',
              '研发期的主要不确定性是临床 / 注册通过与剩余投入，故先用分阶段rNPV。市场法以公开许可为价值分配参考，而不是成熟公司P/E。若以后形成完整公司管线、净现金与债务，可扩展分部加总法；当前不跨口径对标公司市值。',
              '### 4.2 公开数据校准的三个目标',
              '第一，已上市产品2024Q1–Q3收入用于拟合短期销售曲线，Q4留出；第二，较早口服许可拟合首付时间参考，YP05002留出；第三，BIO疾病领域转化统计正则化临床先验。没有用目标实际首付反推净价、峰值或成功率，三类训练目标分别记录。',
              '### 4.3 核心参数：取值、来源与作用',
              '| 参数 | 本案取值 | 依据 / 口径 | 模型作用 |', '|---|---:|---|---|']
    for key in PARAMETER_NAMES:
        if key not in p:continue
        val=p[key]; shown=f'{val:.1%}' if key in ['operating_margin','discount_rate','royalty_rate','buyer_surplus_fraction','annual_net_price_change'] else f'{val:,.2f}'
        lines.append(f"| {PARAMETER_NAMES[key]} | {shown} | {data['assumptions']['rationales'].get(key,'研究设定见输入底稿')} | {'市场规模校验' if key=='net_annual_price_usd' and p.get('revenue_mode')=='reference_sales' else '现金流 / 概率 / 条款估计'} |")
    lines += ['相对参考产品规模取75%，以50%–100%区间检查；它不是市场总份额，而是新资产达到参考产品规模的比例。净价×人群的漏斗与参考净销售是两条替代路径，不把两者相乘重复扩张市场。',
              '### 4.4 临床概率与成本责任',
              '| 阶段 | 基线分段成功率 | 持续年数 | 总阶段成本 | 买方承担 | 概率来源 |', '|---|---:|---:|---:|---:|---|']
    for s in p['remaining_stages']:
        lines.append(f"| {STAGES.get(s['name'],s['name'])} | {s['success_probability']:.1%} | {s['duration_years']:.1f} | {s['development_cost_usdm']:.2f} | {s.get('buyer_cost_fraction',1):.0%} | {s.get('probability_source_id') or '临床前研究区间'} |")
    lines += ['成本单位为百万美元。总资产rNPV扣除资产全部阶段成本；买方许可预算只扣买方承担部分。实际费用责任未披露时，比较0%、50%、100%责任场景，不能把“由卖方执行Ⅰ期试验”直接等同“由卖方全额付款”。[S02，研究设定]',
              'BIO全适应症成功率Ⅰ→Ⅱ52.0%、Ⅱ→Ⅲ28.9%、Ⅲ→申报57.8%、申报→批准90.6%。内分泌领域分别43.3%、26.6%、66.2%、86.3%，对应转化数319、293、151、124；报告按100次等效样本对全适应症先验作收缩，得到公开数据校准对照。疾病领域与GLP-1不是同一个样本集合。[S12，原报告第7页图2]',
              '阶段预算和持续年数为研究设定，非从公开公司总研发费直接分配。独占现金流年数同样是输入定义的评估窗口，需要进一步核实资产专利与地区监管独占期；未核实不写成法定专利剩余期。', '',
              '## 5. 三情景rNPV与价值拆解',
              '| 情景 | 参考峰值尺度 | 经营现金流现值 | 总研发成本现值 | 技术资产rNPV |', '|---|---:|---:|---:|---:|']
    for s in scenarios:
        lines.append('| '+s['scenario']+' | '+' | '.join(f'{s[k]:,.2f}' for k in ['peak_sales_usdm','operating_pv_usdm','development_cost_pv_usdm','asset_rnpv_usdm'])+' |')
    lines += ['单位：百万美元，现金流地区为美国。悲观 / 乐观分别改变独立商业规模、价格与成本条件；基准参数因子为1。正式计算保留全精度，表中两位小数只是展示。',
              f"基准价值可拆为经营现值{base['operating_pv_usdm']:,.2f}减研发成本现值{base['development_cost_pv_usdm']:,.2f}。获批概率{base['approval_probability']:.1%}只乘到获批后现金流；每阶段支出按进入该阶段的前序概率计量，而不是全部成本乘最终获批概率。",
              '### 5.1 许可预算与支付结构',
              f"买方承担研发成本现值{base.get('buyer_development_cost_pv_usdm',base['development_cost_pv_usdm']):,.2f}；提成现值{base['royalty_pv_usdm']:,.2f}；成功支付现值{base['milestone_pv_usdm']:,.2f}；买方价值预留{base['buyer_surplus_usdm']:,.2f}；美国现金流下的正首付预算余额{base['upfront_budget_proxy_usdm']:,.2f}百万美元。",
              '预算余额只是指定权利、费用和条款下的交易支付空间。全球合同还包含美国之外价值、技术转移、地域选项及买方战略，不用美国预算余额直接判定全球首付合理 / 不合理。真实里程碑上限只列在交易画像，未按总上限强行分配各事件。', '',
              '## 6. 敏感性、成本承担与概率校准',
              '### 6.1 商业尺度敏感性', '| 净价格因子 / 相对规模因子 | 0.8 | 1.0 | 1.2 |', '|---|---:|---:|---:|']
    for factor,row in zip([0.8,1,1.2],result['sensitivity']['matrix']):
        lines.append('| '+str(factor)+' | '+' | '.join('不可用' if v is None else f'{v:,.2f}' for v in row)+' |')
    lines += ['表内为rNPV，单位百万美元；中心格与基准值一致。价格与规模同时20%变化的效应具有乘数关系。模型对商业实现非常敏感，因此行业报告应先论证支付可及性和差异化，再讨论一个精确价格。',
              '### 6.2 研发成本分配敏感性', '| 买方阶段成本承担 | 资产rNPV | 买方许可前现金流价值 | 首付预算余额 |', '|---|---:|---:|---:|']
    for fraction in [0,0.5,1]:
        d=copy.deepcopy(data)
        for stage in d['assumptions']['parameters']['remaining_stages']:stage['buyer_cost_fraction']=fraction
        r=calc(d,data['scenarios'][1],'v1')
        lines.append(f"| {fraction:.0%} | {r['asset_rnpv_usdm']:,.2f} | {r.get('buyer_pre_license_pv_usdm',r['asset_rnpv_usdm']):,.2f} | {r['upfront_budget_proxy_usdm']:,.2f} |")
    if calibration:
        probs=calibration['probabilities'];d=copy.deepcopy(data)
        for st in d['assumptions']['parameters']['remaining_stages']:
            if st['name'] in ['phase1','phase2','phase3','filing']:st['success_probability']=probs['regularized_endocrine'][['phase1','phase2','phase3','filing'].index(st['name'])]
        amended=calc(d,data['scenarios'][1],'v1')
        baseline=result['models']['v0'][1]
        lines += ['### 6.3 疾病领域先验调整',
                  f"以原始全适应症概率估计基准rNPV{baseline['asset_rnpv_usdm']:,.2f}百万美元；采用公开内分泌样本正则化率后为{amended['asset_rnpv_usdm']:,.2f}百万美元，累计批准概率由{baseline['approval_probability']:.1%}变为{amended['approval_probability']:.1%}。这反映外部统计先验的变化，不是新资产真实临床结论或对目标成交价的拟合。"]
    lines += ['', '## 7. 市场法交叉检验与公开数据验证',
              '### 7.1 为什么要区分两类检验',
              '经营现金流研究需要评估销售实现；许可定价研究需要比较相同权益口径。销售留出检验不等于资产估值回测，美国资产价值不等于全球授权首付。报告分别展示它们，防止错误的对象桥接。']
    if calibration:
        sales=calibration['sales'];license=calibration['licensing']
        lines += ['### 7.2 销售留出检验：3个系列各留出1期',
                  '| 系列 | 2024Q4实际 | 最近一期预测 | 趋势校准预测 | 最近一期误差 | 校准误差 |', '|---|---:|---:|---:|---:|---:|']
        for c in sales['cases']:
            e0,e1=c['scores']['v0_last_observation'],c['scores']['v1_linear_trend']
            lines.append(f"| {c['series']} | {e0['actual_usdm']:,.1f} | {e0['predicted_usdm']:,.1f} | {e1['predicted_usdm']:,.1f} | {e0['relative_error']:.1%} | {e1['relative_error']:.1%} |")
        lines += [f"销售训练点9个、留出点3个，三例平均绝对百分比误差由{sales['mape']['v0_last_observation']:.1%}变为{sales['mape']['v1_linear_trend']:.1%}。趋势不是普遍更优：增长、价格和供应变化可能令简单模型失效，实际逐案结果保留。[S06–S09]",
                  '### 7.3 口服许可时间留出：训练2案，验证1案',
                  f"2018年OWL83350百万美元和2024年HS-10535首付112百万美元用于名义美元时间趋势；在2025年12月YP05002日期，参考点估计{license['model']['predicted_upfront_usdm']:.2f}百万美元。实际到账150百万美元由2026年2月3日辉瑞财报公开记录确认；该结果未用于拟合。[S04,S01,S17]",
                  f"最近交易基线相对误差{license['scores']['v0_last_deal']['relative_error']:.1%}，日期校准误差{license['scores']['v1_dated_log_trend']['relative_error']:.1%}。两个训练交易仍存在适应症、阶段和中国选项差异，单一时间变量无法分解这些因素；筛选区间不是统计置信区间。",
                  '若标的是注射多受体肽，上述口服参考仅作为方法验证，不作为该标的直接定价模型。其他候选必须先建立足量同模态 / 同地域样本；不把UBT251200百万首付或HS-2009480百万首付未经调整塞到口服回归。',
                  '### 7.4 资产回测状态',
                  '当前包含3个资产研究案例、3个销售留出检查和1个许可留出检查；它们是不同计量目标。课程“3个历史资产案例估值回测”尚需同权益资产模型和逐案证据签署，不能由销售验证数量替代。具备证据前不提高资产回测通过数量。']
        if calibration.get('asset_backtest'):
            bt=calibration['asset_backtest']
            lines += ['### 7.5 三个历史单资产作价回测（全球许可首付）',
                      '独立市场法子模块对HS-10535、SYH2086、YP05002作全球许可税前首付历史回放；不是拿本报告美国rNPV对全球首付算误差。每案只用更早公开交易，先保存预测冻结再读后续付款证据。',
                      '| 案例 | v0预测 | v1预测 | 实际首付 | v0相对误差 | v1相对误差 |', '|---|---:|---:|---:|---:|---:|']
            for c in bt['cases']:
                e0,e1=c['scores']['v0_last_comparable'],c['scores']['v1_dated_market']
                lines.append(f"| {c['asset']} | {e0['prediction_usdm']:.2f} | {e1['prediction_usdm']:.2f} | {e1['actual_gross_upfront_usdm']:.2f} | {e0['relative_error']:.1%} | {e1['relative_error']:.1%} |")
            lines += [f"三案MAPE由{bt['mape']['v0_last_comparable']:.1%}变为{bt['mape']['v1_dated_market']:.1%}。HS-10535实际112百万首付由Merck10-K确认2025年2月支付，SYH2086120百万由Madrigal10-K确认2025年10月支付，YP05002150百万由Pfizer财报确认收到。[S19,S21,S17]",
                      '首例只有1个历史可比，升级版不虚构时间斜率；后两例各用2/3个更早样本。均为单分子口服GLP-1全球许可，但主要适应症、临床阶段和中国条件性权益存在差异，仍须解释。详细绝对误差、训练哈希、实际段落、区间覆盖和逐案归因见asset-backtest配套报告。',
                      '该回放已完成3个明确许可价格子目标的计算与证据检查；团队核验和老师接受首付子口径仍需确认。它不是完整合同现值回测，也不自称2024/2025年真实执行的盲测。']
            used.update(['S19','S20','S21','S22','S17'])
        used.update(['S04','S01','S17','S06','S07','S08','S09','S12'])
    elif comparison:
        lines += ['已有结果的绝对 / 相对误差见比较记录，报告仅展示相同口径比较；未满足资格的记录保留具体原因，不产生假通过。']
    lines += ['', '## 8. 风险归因、交易条件与决策价值',
              '### 8.1 风险如何改变价值',
              '| 关键问题 | 现金流传导 | 需要的证据 | 应对与条件建议 |', '|---|---|---|---|',
              '| 临床成功 / 安全性 | 批准概率、开发周期、阶段支出 | 原始试验方案、公开结果、不同人群外推条件 | 分阶段开发里程碑，不以早期短疗程直接锁定峰值 |',
              '| 长期坚持与支付 | 可变现人数、净价、治疗年数 | 净实现收入、支付渠道、停药 / 维持证据 | 销售里程碑以净销售定义；明确退货 / 折扣 |',
              '| 竞争 / 剂型 | 相对规模与获份额速度 | 同口径效益 / 风险、给药差异、供应 | 授权前验证差异化，避免“口服一定更好” |',
              '| 专利与地域 | 保护期、区域现金流和法律费用 | 专利家族 / 法律状态、权益清单、FTO | 给有限现金流窗口，地域估值不得重叠 |',
              '| 费用与交易结构 | 买方付款空间、卖方保留收益 | 阶段成本承担、里程碑触发、股权 / 选择权 | 写清谁做、谁付、失败后是否继续投入 |',
              '同一风险只选择一个计量渠道。临床失败既已在分段概率，不再作为同一理由额外抬折现率；价格变化映射净价，不再同时压收入和市场倍数。[方法推导]',
              '### 8.2 可以据此采取的研究动作',
              '第一，优先补临床阶段、海外路径及CMC证据；第二，把净价、可及患者、相对参考规模和保护期做成可审核范围；第三，在买方成本承担和卖方保留权益清楚后，才谈首付预算；第四，比较支付结构的期望现值而不是名义合同上限。',
              '建议将固定首付与研发/监管/销售节点分开，给出可复算事件概率与基数；需要股权支付时另估股权而不重复加给资产。对技术转移完成、关键试验成功和净销售门槛明确验收标准、资料来源与付款时间。',
              '### 8.3 哪些信息会改变结论',
              '公开Ⅱ/Ⅲ期结果、真实净价与付费坚持、重大专利/权益变动、国际开发延迟、制造产能或新的同模态许可会触发参数更新。每次更新保留输入快照、版本和原因，再生成差异解释，不静默覆盖冻结模型。', '',
              '## 9. 智能体实现、使用方式与人工分工',
              '检索筛选→要素抽取→景气 / 风险判断→程序测算→报告引用五环节。WorkBuddy承接用户任务与获准公开检索，结构化来源记录与参数JSON进入固定引擎；无上下文用户可读随包入门、方法和操作指令。',
              '输入是资产/适应症/权益/基准日＋公开来源注册表及快照＋参数。输出为本报告Word和HTML、JSON、CSV、来源索引、校准/比较记录与待核验项。材料缺失时先出事实与缺口报告，不把没有参数的请求强行数值化。',
              'AI范围：资料整理、结构化抽取和解释草拟；公式由脚本计算。专业判断、参数选择、来源核验和最终结论由小组复核。技术、行业、投资方法、工程、证据台账和报告六类责任均有明确任务，贡献按真实完成记录写入最终课程材料。', '',
              '## 10. 参数依据、方法限制与引用',
              f"{parameter_state}。已上市参考净销售用于商业尺度，不代表新资产销售预测已获企业确认；年限、成本、现金流率、相对规模和许可预留均为公开证据支持下的研究估计。美国现金流不覆盖全部全球权益，完整税务、资本开支、营运资本、多适应症和真实股权未单独计入。本报告据此限定其计量范围。",
              '### 10.1 引用索引与原始定位']
    for sid in sorted(used):
        s=registry.get(sid)
        if not s:continue
        lines.append(f"- [{sid}] {s['organization']}. {s['title']}[EB/OL]. 发布{s['published_on']}；访问{s['retrieved_at']}；报告期{s['report_period']}；定位：{s.get('locator','披露正文')}。{s['url']}")
    lines += ['### 10.2 复算与版本',
              f"引擎{result['engine_version']}；输入SHA-256：{result['input_hash']}。来源记录、参数、年度现金流及校准训练/留出哈希随报告配套交付；显示值四舍五入不改变底稿精度。",
              '来源引用采用顺序标识和完整机构/题名/日期/URL，最终课程稿按学院指定现行著录规则复核。报告结构服务于技术资产评估，不借用任何公司内部模板。']
    return '\n'.join(lines)+'\n'
