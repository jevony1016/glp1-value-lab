"""Three historical single-asset licensing-price replays; outcomes never enter fitting."""
from __future__ import annotations
from datetime import date
import hashlib
import json
import math
from pathlib import Path
import statistics

TARGETS=('hs10535','syh2086','yp05002')
OUTCOME_IDS={'hs10535':'S19','syh2086':'S21','yp05002':'S17'}
ALLOWED_RIGHTS=('worldwide','global_with_China_option','worldwide_with_China_other_program_conditions')


def sha(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def fit_price(prior_deals, target_date):
    """Freeze a dated market method. Sparse first window explicitly falls back to level."""
    deals=sorted(prior_deals,key=lambda d:d['date'])
    if not deals:raise ValueError('No transaction known before target')
    target=date.fromisoformat(target_date)
    if any(date.fromisoformat(d['date'])>=target for d in deals):
        raise ValueError('Training contains contemporaneous or future transaction')
    last=deals[-1]['upfront_usdm'];prediction=last;slope=0.;model='last_comparable_sparse_window'
    if len(deals)>=2:
        origin=date.fromisoformat(deals[0]['date'])
        xs=[(date.fromisoformat(d['date'])-origin).days/365.25 for d in deals]
        ys=[math.log(d['upfront_usdm']) for d in deals]
        mx,my=statistics.mean(xs),statistics.mean(ys)
        slope=sum((x-mx)*(y-my) for x,y in zip(xs,ys))/sum((x-mx)**2 for x in xs)
        slope=max(-0.25,min(0.25,slope))
        intercept=my-slope*mx
        prediction=math.exp(intercept+slope*((target-origin).days/365.25))
        model='dated_log_trend'
    return {'training_ids':[d['case_id'] for d in deals], 'training_source_ids':[d['source_id'] for d in deals],
            'training_n':len(deals),'training_latest_date':deals[-1]['date'],
            'training_hash':sha(deals),'target_date':target_date,'metric':'single_asset_license_gross_upfront',
            'currency':'USD','unit':'million','baseline_usdm':last,'prediction_usdm':prediction,
            'annual_log_slope':slope,'model':model,
            'research_range_usdm':[prediction*0.65,prediction*1.40],
            'range_definition':'固定研究范围系数0.65–1.40，非置信区间/合同全价值'}


def forecast_cases(deals):
    """Target descriptors deliberately exclude target price, milestones, outcome or quote."""
    oral=[d for d in deals if d['modality']=='oral_small_molecule' and d.get('target')=='GLP-1' and d['territory'] in ALLOWED_RIGHTS]
    forecasts=[]
    for case_id in TARGETS:
        target=next(d for d in oral if d['case_id']==case_id)
        prior=[d for d in oral if d['date']<target['date']]
        frozen=fit_price(prior,target['date'])
        forecasts.append({'case_id':case_id,'asset':case_id.upper(),'contract_rights':target['territory'],
                          'target_modality':target['modality'],'target_indication':target['indication_at_signing'],
                          'target_date':target['date'],'information_cutoff':str(date.fromordinal(date.fromisoformat(target['date']).toordinal()-1)),
                          'forecast':frozen,'prediction_hash':sha(frozen),
                          'scope':'该单资产全球许可首付（税前名义美元）；非完整合同现值或资产rNPV',
                          'protocol_status':'historical_replay_rules_defined_2026_not_prospective_blind'})
    return forecasts


def verify_and_score(forecasts, deals, sources, validate_source, evidence_root):
    registry={s['id']:s for s in sources};actuals={d['case_id']:d for d in deals}
    results=[]
    for forecast in forecasts:
        case_id=forecast['case_id'];frozen=forecast['forecast'];issues=[]
        if sha(frozen)!=forecast['prediction_hash']:raise ValueError('Prediction changed before outcome comparison')
        for training_id,sid in zip(frozen['training_ids'],frozen['training_source_ids']):
            s=registry[sid];validate_source(s,evidence_root)
            row=actuals[training_id]
            normalize=lambda value: ''.join(ch for ch in str(value).upper() if ch.isalnum())
            if normalize(row['case_id'])!=normalize(s['facts'].get('asset')) or row['date']!=s['published_on'] or row['upfront_usdm']!=s['facts'].get('upfront_usdm'):
                raise ValueError('Training asset/date/price differs from primary source record')
            if s['published_on']>forecast['information_cutoff']:issues.append('Training source after cutoff: '+sid)
        actual=actuals[case_id]
        s=registry[OUTCOME_IDS[case_id]];validate_source(s,evidence_root)
        facts=s['facts']
        if not s.get('quote') or not s.get('locator'):
            raise ValueError('Payment evidence lacks an original quote or locator')
        if case_id!='yp05002' and not facts.get('closed'):
            raise ValueError('Primary record does not identify completed transaction')
        amount=facts.get('upfront_usdm',facts.get('yp05002_upfront_received_usdm'))
        if amount!=actual['upfront_usdm']:raise ValueError('Primary payment record and actual value disagree')
        normalize=lambda value: ''.join(c for c in value.upper() if c.isalnum())
        if normalize(facts.get('asset', 'YP05002' if s['id']=='S17' else ''))!=normalize(forecast['asset']):
            raise ValueError('Outcome is a different asset')
        if actual['territory']!=forecast['contract_rights']:issues.append('Contract rights mismatch')
        if s['id'] in frozen['training_source_ids'] or case_id in frozen['training_ids']:raise ValueError('Target price leaked into training')
        scores={}
        for model,p in [('v0_last_comparable',frozen['baseline_usdm']),('v1_dated_market',frozen['prediction_usdm'])]:
            error=abs(p-amount)
            scores[model]={'prediction_usdm':p,'actual_gross_upfront_usdm':amount,
                           'absolute_error_usdm':error,'relative_error':error/abs(amount) if amount else None}
        low,high=frozen['research_range_usdm']
        results.append({**forecast,'actual_gross_upfront_usdm':amount,'completion_source_id':s['id'],
                        'completion_source_url':s['url'],'completion_publication':s['published_on'],
                        'completion_evidence':facts,'scores':scores,'actual_inside_research_range':low<=amount<=high,
                        'data_and_metric_checks_passed':not issues,'issues':issues,
                        'team_review_status':'pending','teacher_acceptance_status':'license_upfront_scope_to_confirm'})
    return {'schema':'glp1-asset-backtest-v1','version':'0.2','replay_date':'2026-11-15',
            'target':'3历史单资产口服GLP-1全球许可首付预估；非销售验证',
            'protocol':'逐时点扩展训练窗，目标前一日截止，先写预测冻结文件再读取付款结果；模型规则2026年制定。',
            'asset_case_count':3,'data_and_metric_passed':sum(c['data_and_metric_checks_passed'] for c in results),
            'independent_blind_cases':0,'team_approved_cases':0,'cases':results,
            'mape':{model:statistics.mean(c['scores'][model]['relative_error'] for c in results)
                    for model in ('v0_last_comparable','v1_dated_market')},
            'boundaries':['首付是许可价格的一个确定组成，不代表总技术资产价值或全合同现值',
                          '均为全球单资产口服GLP-1，但阶段/适应症/中国选项/年代不相同，未建足量多因子调整',
                          '首例只有1个历史可比，无可识别时间斜率，升级版保持基线不虚报改善',
                          '模型规则是在2026年看到公开历史后制定，时间过滤不等于真正盲测',
                          '是否接受BD许可首付作为课程3历史资产案例回测的作价口径需与老师确认；团队核验签署尚未完成']}


def run(deals,sources,validate_source,evidence_root,destination):
    forecast=forecast_cases(deals)
    # This file is written BEFORE payment evidence is looked up by verify_and_score.
    (Path(destination)/'asset-predictions-frozen.json').write_text(json.dumps(forecast,ensure_ascii=False,indent=2),encoding='utf-8')
    result=verify_and_score(forecast,deals,sources,validate_source,evidence_root)
    (Path(destination)/'asset-backtest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return result


def report(r):
    lines=['# 三个历史GLP-1单资产许可作价回测与迭代', '',
           '## 执行结论',
           f"本次对HS-10535、SYH2086和YP05002三笔已完成单资产许可作价执行市场法历史回放，不以销售预测替代资产交易检验。统一比较税前美元首付款：基线平均绝对百分比误差{r['mape']['v0_last_comparable']:.1%}，日期趋势迭代版{r['mape']['v1_dated_market']:.1%}。三笔实际付款或完成交易的原始证据、预测冻结和误差均保留。",
           '统计检查完成3案，团队签署尚待完成；这不是2024/2025年真实执行的盲测，也不是对整项技术资产公允价值的鉴证。老师是否接受“许可首付”作为实际作价比较范围需确认。', '',
           '## 1. 为什么换用这三个案例',
           '选择HS-10535（翰森/默沙东）、SYH2086（石药/Madrigal）、YP05002（药友/辉瑞），均为单资产口服小分子GLP-1全球许可。排除多资产组合、注射多靶点和公司并购总价。OWL833全球口服非肽许可仅作为早期训练参考，不计成被测的第四案。',
           '同为首付款并不消除可比性差异：OWL833签署时研究糖尿病，SYH2086定位MASH联合治疗；临床前与Ⅰ期、条件性中国权利、2018与2025价格环境都有差异。当前样本不足以识别这些调整系数，因此错误归因逐项保留，不包装成同质大样本。', '',
           '## 2. 回测规则与防结果泄漏',
           '每案以目标交易公告日前一天为信息截止日，只将更早公开的交易首付用于市场法。先冻结训练ID、数据哈希、模型参数和预测金额，再用后续年报/财报付款段落比较。目标实际价格、目标里程碑总额和事后临床结果不参与该案拟合。',
           'v0采用最近一次可比公开首付；v1在至少2笔更早可比上拟合名义美元对数时间趋势，斜率固定限制±0.25。首例只有1个可比，v1明确退回v0。不是把错误预算模型换成正确模型后宣称训练变好。',
           '研究范围为点估计×0.65–1.40，用于条件讨论而非统计置信区间。模型规则在2026年制定，未来应固定方案并增加留出案例以降低规则选择偏差。', '',
           '## 3. 三案例预测与实际作价',
           '| 资产 | 截止日 | 更早训练案数 | v0首付 | v1首付 | 实际首付 | v0绝对误差 | v1绝对误差 | v0相对误差 | v1相对误差 |',
           '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for c in r['cases']:
        a,b=c['scores']['v0_last_comparable'],c['scores']['v1_dated_market']
        lines.append(f"| {c['asset']} | {c['information_cutoff']} | {c['forecast']['training_n']} | {a['prediction_usdm']:.2f} | {b['prediction_usdm']:.2f} | {a['actual_gross_upfront_usdm']:.2f} | {a['absolute_error_usdm']:.2f} | {b['absolute_error_usdm']:.2f} | {a['relative_error']:.1%} | {b['relative_error']:.1%} |")
    lines += ['金额单位：百万美元。绝对误差=|预测−实际|，相对误差=绝对误差/|实际|。没有比较税前首付与净到账，也没有把美国现金流rNPV直接对全球许可价格算误差。', '',
              '## 4. 实际支付与交易完成证据']
    for c in r['cases']:
        lines += [f"### {c['asset']}",f"权益：{c['contract_rights']}；实际税前首付{c['actual_gross_upfront_usdm']:.2f}百万美元。证据{c['completion_source_id']}，发布{c['completion_publication']}，提取2026年11月15日。",
                  f"原始记录：{c['completion_evidence']}。",
                  c['completion_source_url'],
                  f"预测哈希：{c['prediction_hash']}；训练案：{', '.join(c['forecast']['training_ids'])}；训练最大公布日{c['forecast']['training_latest_date']}；区间覆盖：{'是' if c['actual_inside_research_range'] else '否'}。"]
    lines += ['', '## 5. 逐案误差归因',
              'HS-10535：2018年OWL833为唯一更早口服参考，50百万美元预测对112百万美元实际低估55.4%。6年时差、减重支付环境、资产临床前准备、全球合作战略与权利选项难以由单例分解。迭代版不虚构斜率，保持同值；这例显示样本与模型的不足。',
              'SYH2086：加入HS-10535后可识别简单时间趋势，预测121.26对实际120百万美元。改善主要来自两个较早口服价格尺度的日期延伸，不能将约1%误差归因为模型捕获了MASH协同或药物真实价值；相关临床/组合效益未进回归。',
              'YP05002：训练窗增加已先公开SYH2086价格，v1预测126.30对实际150百万美元。仍低估约15.8%；Ⅰ期状态、全球开发任务、组合战略、授权方完成早期试验的责任及未披露条款可能影响价值分配，但缺足量可比不能量化为已证实归因。', '',
              '## 6. 迭代效果与下一轮',
              f"三案v0 MAPE={r['mape']['v0_last_comparable']:.1%}；v1 MAPE={r['mape']['v1_dated_market']:.1%}。首案未改善，后两案改善，结果没有删除高误差案例。下一轮应增加同阶段、同主要适应症、同保留权益的历史许可，采用冻结的特征和时间留出。",
              '本回测验证市场法的明确首付价格子目标；rNPV仍验证资产商业现金流与风险，两个模块不混成同一总价值。若课程要求完整交易现值，必须补里程碑事件、概率、时点、提成和股权对价，不能把名义上限当现值。', '',
              '## 7. 复核与交付',
              '已完成原始证据读取、3个价格回放、错误/区间计算与迭代。交付包括本Word/HTML、asset-predictions-frozen.json、asset-backtest.json和原始来源快照。待团队复核事件和作价范围，待老师确认BD许可首付口径。不得将团队未签字写成已批准。']
    return '\n'.join(lines)+'\n'
