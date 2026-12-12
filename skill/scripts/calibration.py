"""Public-data calibration with chronological holdouts; never fine-tunes an LLM."""
from __future__ import annotations
from datetime import date
import hashlib
import json
import math
import statistics


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def linear_fit(points):
    if len(points) < 2:
        raise ValueError('At least two observations are required')
    xs, ys = zip(*points); mx, my = statistics.mean(xs), statistics.mean(ys)
    denominator = sum((x-mx)**2 for x in xs)
    if denominator == 0: raise ValueError('No variation in observation time')
    slope = sum((x-mx)*(y-my) for x,y in points) / denominator
    return my-slope*mx, slope


def train_sales(rows):
    """Fit Q1–Q3 independently; Q4 is read only after each fit is frozen."""
    names = sorted({r['series'] for r in rows})
    results = []
    for name in names:
        observations = sorted([r for r in rows if r['series']==name], key=lambda r:r['quarter'])
        train = [r for r in observations if r['quarter']<=3]
        holdout = [r for r in observations if r['quarter']==4]
        if len(train)!=3 or len(holdout)!=1: raise ValueError('Expected three training quarters and one holdout')
        intercept, slope = linear_fit([(r['quarter'], r['sales_usdm']) for r in train])
        last = train[-1]['sales_usdm']
        # Fixed guardrail: no more than +/-50% move from the last observed quarter.
        trend_prediction = max(last*0.5, min(last*1.5, intercept+slope*4))
        frozen = {'intercept':intercept,'slope':slope,'training_hash':canonical_hash(train),
                  'training_source_ids':[r['source_id'] for r in train],
                  'maximum_input_date':max(r['published_on'] for r in train),
                  'prediction_usdm':trend_prediction,'last_observation_baseline_usdm':last}
        actual = holdout[0]['sales_usdm']
        scores = {}
        for model,predicted in [('v0_last_observation',last),('v1_linear_trend',trend_prediction)]:
            scores[model] = {'predicted_usdm':predicted,'actual_usdm':actual,
                             'absolute_error_usdm':abs(predicted-actual),
                             'relative_error':abs(predicted-actual)/abs(actual)}
        results.append({'series':name,'training_n':3,'holdout_n':1,'target_period':'2024Q4',
                        'model':frozen,'holdout_source_id':holdout[0]['source_id'],'scores':scores})
    return {'task':'quarterly_sales_parameter_calibration','training_period':'2024Q1–Q3','holdout_period':'2024Q4',
            'training_observations':9,'holdout_observations':3,'case_count':3,
            'protocol':'Separate series, fixed linear time trend, +/-50% guardrail; outcomes never used for fitting',
            'cases':results,'mape':{model:statistics.mean(r['scores'][model]['relative_error'] for r in results)
                    for model in ('v0_last_observation','v1_linear_trend')},
            'interpretation':'销售预测验证是商业参数校准证据，不是3个技术资产估值回测；模型为事后制定的回顾检验，不声称在2024年实际预测。'}


def train_licensing(deals, cutoff='2025-12-08'):
    """Oral-only nominal USD reference, earlier deals train; YP05002 held out."""
    limit = date.fromisoformat(cutoff)
    train = sorted([r for r in deals if r['modality']=='oral_small_molecule' and date.fromisoformat(r['date'])<=limit], key=lambda r:r['date'])
    holdout = [r for r in deals if r['case_id']=='yp05002']
    if len(train)!=2 or len(holdout)!=1: raise ValueError('Two dated oral precedents and one holdout are required')
    years = [(date.fromisoformat(r['date'])-date.fromisoformat(train[0]['date'])).days/365.25 for r in train]
    intercept, slope = linear_fit([(t,math.log(r['upfront_usdm'])) for t,r in zip(years,train)])
    slope = max(-0.25,min(0.25,slope))  # fixed +/-25% log-trend guardrail
    target_date = date.fromisoformat(holdout[0]['date'])
    target_year = (target_date-date.fromisoformat(train[0]['date'])).days/365.25
    predicted = math.exp(intercept+slope*target_year)
    baseline = train[-1]['upfront_usdm']
    frozen={'training_ids':[r['case_id'] for r in train],'training_source_ids':[r['source_id'] for r in train],
            'training_n':2,'cutoff':cutoff,'training_hash':canonical_hash(train),'intercept_log_usdm':intercept,
            'annual_log_slope':slope,'predicted_upfront_usdm':predicted,'baseline_upfront_usdm':baseline,
            'holdout_id':'yp05002','holdout_n':1}
    actual=holdout[0]['upfront_usdm']
    return {'task':'oral_glp1_licensing_upfront_reference','model':frozen,
            'actual_upfront_usdm':actual,'outcome_source_id':holdout[0].get('outcome_source_id',holdout[0]['source_id']),
            'scores':{k:{'estimate_usdm':v,'absolute_error_usdm':abs(v-actual),'relative_error':abs(v-actual)/actual}
                      for k,v in [('v0_last_deal',baseline),('v1_dated_log_trend',predicted)]},
            'reference_range_usdm':[predicted*0.65,predicted*1.4],
            'range_definition':'研究筛选区间：参考点估计×0.65至×1.40；非统计置信区间，非由实际首付拟合。',
            'comparability':'口服非肽/小分子、全球许可为初筛。OWL833为2018糖尿病，HS-10535为2024临床前且中国有条件选项；只训练时间趋势，未足量控制适应症、阶段、地域、价格环境。',
            'interpretation':'2个训练交易、1个时间留出交易；不能由单例误差推广到全部GLP-1项目，更不能据此宣布满足课程3案例要求。'}


def calibrate_probabilities(sources, prior_strength=100):
    source=next(s for s in sources if s['id']=='S12')
    facts=source['facts']; allp=facts['all_indications_probabilities']; disease=facts['endocrine_probabilities']; ns=facts['endocrine_n']
    values=[(n*p+prior_strength*q)/(n+prior_strength) for p,q,n in zip(disease,allp,ns)]
    return {'source_id':'S12','source_url':source['url'],'locator':'Published PDF p7 Figure2 Endocrine / All indications',
            'prior_strength':prior_strength,'all_indications':allp,'endocrine_raw':disease,'endocrine_n':ns,
            'regularized_endocrine':values,'all_indications_cumulative':math.prod(allp),
            'endocrine_cumulative':math.prod(disease),'regularized_cumulative':math.prod(values),
            'formula':'(n×疾病领域公布转化率 + 100×全适应症转化率)/(n+100)',
            'interpretation':'利用公开疾病领域统计进行正则化先验校准。公布率已四舍五入，非原始逐项目训练；内分泌领域也不是GLP-1专项成功率。'}


def validate_observations(sales,deals,sources):
    registry={s['id']:s for s in sources}
    keys={'Zepbound_US':'zepbound_us_sales_usdm','Mounjaro_global':'mounjaro_global_sales_usdm','Trulicity_global':'trulicity_global_sales_usdm'}
    seen=set()
    for row in sales:
        source=registry.get(row.get('source_id'))
        if source is None: raise ValueError('校准观测来源ID不存在')
        if row.get('series') not in keys or row.get('quarter') not in (1,2,3,4):raise ValueError('销售系列或季度无效')
        if (row['series'],row['quarter']) in seen:raise ValueError('重复销售观测')
        seen.add((row['series'],row['quarter']))
        if row.get('period')!='2024Q'+str(row['quarter']) or row.get('published_on')!=source['published_on']:
            raise ValueError('销售期间或发布日期与来源不一致')
        if source['facts'].get(keys[row['series']])!=row.get('sales_usdm'):
            raise ValueError('校准金额与公开来源不一致')
        if row['quarter']<=3 and row['published_on']>'2024-12-31':raise ValueError('训练观测晚于固定截止日')
        if row['quarter']==4 and not source['report_period'].startswith('2024 Q4'):raise ValueError('留出结果不是2024Q4')
    for row in deals:
        source=registry.get(row.get('source_id'))
        if source is None:raise ValueError('交易训练来源ID不存在')
        if source['published_on']!=row.get('date') or source['facts'].get('upfront_usdm')!=row.get('upfront_usdm'):
            raise ValueError('交易观测日期/金额与公开来源不一致')
        normalize=lambda t:''.join(ch for ch in str(t).upper() if ch.isalnum())
        if normalize(source['facts'].get('asset'))!=normalize(row.get('case_id')):
            raise ValueError('交易观测与资产来源不一致')
        outcome_id=row.get('outcome_source_id')
        if outcome_id:
            outcome=registry.get(outcome_id)
            if outcome is None:raise ValueError('留出实际结果来源ID不存在')
            values=[v for k,v in outcome['facts'].items() if 'upfront' in k and isinstance(v,(int,float))]
            if row['upfront_usdm'] not in values:raise ValueError('留出实际作价与原始来源不一致')
    return True


def calibrate(sales,deals,sources):
    validate_observations(sales,deals,sources)
    return {'schema':'glp1-calibration-v1','version':'0.2','created_on':'2026-11-15',
            'sales':train_sales(sales),'licensing':train_licensing(deals),'probabilities':calibrate_probabilities(sources),
            'input_hashes':{'sales':canonical_hash(sales),'deals':canonical_hash(deals),'probabilities':canonical_hash(next(s for s in sources if s['id']=='S12')['facts'])}}


def markdown_report(result):
    s,l,p=result['sales'],result['licensing'],result['probabilities']
    lines=['# GLP-1模型参数校准与验证报告', '',
           '本次校准使用公开销售、许可与临床开发统计；分别回答“销售曲线如何延伸”“口服许可首付处于什么参考水平”“疾病领域先验怎样进入rNPV”。三类数据不混为一个训练目标。', '',
           '## 1. 数据与评估设计',
           '销售：3个产品系列各用2024Q1–Q3拟合、Q4留出；许可：OWL833和HS-10535拟合时间趋势，YP05002留出；成功率：BIO公开全适应症与内分泌领域统计作正则化。没有进行基础大模型微调。',
           '模型设计在2026年完成，属于固定历史截点的回顾检验；留出结果不参与拟合，但不能声称模型规则在当时已经预注册。', '',
           '## 2. 销售曲线校准：9个训练点、3个留出点',
           '| 产品系列 / 口径 | Q4实际（百万美元） | v0最近一期 | v1趋势 | v0相对误差 | v1相对误差 |', '|---|---:|---:|---:|---:|---:|']
    for c in s['cases']:
        a,b=c['scores']['v0_last_observation'],c['scores']['v1_linear_trend']
        lines.append(f"| {c['series']} | {a['actual_usdm']:,.1f} | {a['predicted_usdm']:,.1f} | {b['predicted_usdm']:,.1f} | {a['relative_error']:.1%} | {b['relative_error']:.1%} |")
    lines += [f"三例平均绝对百分比误差：v0={s['mape']['v0_last_observation']:.1%}；v1={s['mape']['v1_linear_trend']:.1%}。Zepbound为美国收入，其他为全球收入，不相加成肥胖市场规模。", '',
              '增长中的供给、价格和渠道库存会使时间趋势失效。这里只验证短期商业输入，不证明长期达峰时间和专利期收入能线性延伸。', '',
              '## 3. 口服许可首付校准：2个训练交易、1个时间留出交易',
              f"训练交易：OWL833 2018年首付50百万美元；HS-10535 2024年首付112百万美元。时间斜率={l['model']['annual_log_slope']:.4f}，在2025年YP05002日期估计首付{l['model']['predicted_upfront_usdm']:.2f}百万美元。",
              '| 版本 | 预测首付 | 实际首付 | 绝对误差 | 相对误差 |', '|---|---:|---:|---:|---:|']
    for key,label in [('v0_last_deal','最近可比交易'),('v1_dated_log_trend','日期趋势校准')]:
        e=l['scores'][key];lines.append(f"| {label} | {e['estimate_usdm']:.2f} | {l['actual_upfront_usdm']:.2f} | {e['absolute_error_usdm']:.2f} | {e['relative_error']:.1%} |")
    lines += [l['comparability'], l['interpretation'], '', '## 4. 临床开发概率：有依据的先验校准',
              '| 阶段 | 全适应症 | 内分泌领域 | 领域转化样本数 | 正则化率 |', '|---|---:|---:|---:|---:|']
    for name,a,b,n,c in zip(['Ⅰ→Ⅱ','Ⅱ→Ⅲ','Ⅲ→申报','申报→批准'],p['all_indications'],p['endocrine_raw'],p['endocrine_n'],p['regularized_endocrine']):
        lines.append(f'| {name} | {a:.1%} | {b:.1%} | {n} | {c:.1%} |')
    lines += [f"从Ⅰ期到批准累计：全适应症{p['all_indications_cumulative']:.1%}，正则化内分泌{p['regularized_cumulative']:.1%}。{p['interpretation']}", '',
              '## 5. 如何进入估值与下一轮校准',
              '把参考净销售、公开净价边界、正则化概率与资产具体权益一起输入rNPV。净价、峰值占比、现金流率、成本承担和独占期仍要有研究设定与资产证据，不可能靠3个销售点估出所有合同条款。',
              '下一轮增加同模态/同地域历史交易与逐项目临床转化数据；保持时间留出，设固定模型版本，保存每案绝对误差与相对误差。不能删除误差大的交易或把股票市值当单管线成交价。', '',
              '## 6. 数据、模型与复算',
              f"销售训练哈希 / 许可训练哈希见calibration.json。许可训练哈希：{l['model']['training_hash']}。",
              '来源：S04、S01、S02/S17（许可）；S06–S09（销售）；S12（BIO2011–2020开发转化率）。发布/提取日期、URL、口径、记录摘要在来源注册表；结果与输入分目录保留。']
    return '\n'.join(lines)+'\n'
