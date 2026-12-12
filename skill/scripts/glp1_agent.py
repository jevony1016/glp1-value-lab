"""GLP-1 course valuation tools. Standard library only; no network or API calls."""
from __future__ import annotations
import argparse
import csv
from datetime import date, datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
VERSION = '0.2.0'
LABELS = {
    'eligible_population': '目标权益区可及人群（人）', 'diagnosed_fraction': '确诊 / 可及比例',
    'treated_fraction': '持续接受治疗比例', 'net_annual_price_usd': '年度净收入单价（美元/人）',
    'peak_market_share': '峰值市场份额', 'operating_margin': '经营现金流转化率（未税）',
    'discount_rate': '折现率', 'royalty_rate': '许可提成设定',
    'buyer_surplus_fraction': '买方预留收益比例',
    'exclusivity_years_after_launch': '上市后有限现金流年数',
    'remaining_stages': '剩余研发阶段链', 'milestones': '许可里程碑设定', 'uptake': '销售放量曲线',
    'preclinical': '临床前', 'phase1': '临床Ⅰ期', 'phase2': '临床Ⅱ期', 'phase3': '临床Ⅲ期', 'filing': '申报',
    'oral_small_molecule': '口服小分子', 'injectable_triple_agonist_peptide': '注射三受体激动剂肽',
    'worldwide': '全球', 'worldwide_ex_Greater_China': '全球（不含大中华区）',
    'global_with_China_option': '全球（中国权益含有条件选项）',
    'obesity / chronic weight management': '肥胖 / 长期体重管理',
    'obesity / weight management': '肥胖 / 体重管理',
    'obesity / weight management (teaching scope)': '肥胖 / 体重管理（研究限定）'
}


def display(v):
    return LABELS.get(v, v)


BLOCKED = ('astrazeneca', '阿斯利康', 'azd5004', 'ecc5004', 'azd6234', 'azd9550')
ALLOWED_DOMAINS = ('merck.com', 'pfizer.com', 'novonordisk.com', 'chugai-pharm.co.jp',
                   'lilly.com', 'hspharm.com', 'tul.com.cn', 'hengrui.com',
                   'hkexnews.hk', 'sse.com.cn', 'sec.gov', 'clinicaltrials.gov',
                   'fda.gov', 'who.int', 'bio.org')


class ValidationError(ValueError):
    pass


def load_companion(filename, name):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_json(path):
    p = Path(path)
    if p.stat().st_size > 2_000_000:
        raise ValidationError('JSON 超过 2MB，拒绝读取')
    with p.open(encoding='utf-8-sig') as f:
        return json.load(f)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def number(v, label, low=0, high=None):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValidationError(f'{label} 必须为有限数值')
    if v < low or (high is not None and v > high):
        raise ValidationError(f'{label} 不在允许范围内')
    return v


def check_boundary(text):
    if any(term in text.lower() for term in BLOCKED):
        raise ValidationError('排除企业 / 资产命中；不得使用该输入')


def validate_source(source, evidence_root=None):
    from urllib.parse import urlparse
    check_boundary(json.dumps(source, ensure_ascii=False))
    parsed = urlparse(source.get('url', '')); host = parsed.hostname or ''
    allowed = ALLOWED_DOMAINS + ('cdc.gov','regeneron.com','madrigalpharma.com','doc.irasia.com')
    if parsed.scheme != 'https' or not any(host == d or host.endswith('.'+d) for d in allowed):
        raise ValidationError('来源不是允许的公开域名：' + source.get('id',''))
    if source.get('access') != 'public' or source.get('read_status') != 'primary_page_read':
        raise ValidationError('来源须为已读公开原文')
    for key in ('published_on','retrieved_at','report_period','locator'):
        if not source.get(key): raise ValidationError('来源缺少：' + key)
    date.fromisoformat(source['published_on']); date.fromisoformat(source['retrieved_at'][:10])
    if evidence_root is not None:
        rel = Path(source.get('snapshot_path',''))
        if not str(rel) or rel.is_absolute() or '..' in rel.parts:
            raise ValidationError('来源快照须为注册表目录内相对路径')
        base = Path(evidence_root).resolve(); path = (base/rel).resolve()
        if not path.is_relative_to(base) or not path.is_file() or digest(path) != source.get('snapshot_sha256'):
            raise ValidationError('来源快照不存在或SHA-256不一致')
        snapshot=read_json(path)
        for key in ('id','url','published_on','retrieved_at','report_period','facts','locator','quote'):
            if key in source and snapshot.get(key)!=source[key]:
                raise ValidationError('来源注册表与快照字段不一致：'+key)
    return True


def validate_input(data, sources, retrospective=False, evidence_root=None):
    if data.get('schema') != 'glp1-input-v1':
        raise ValidationError('输入 schema 不匹配')
    asset = data.get('asset', {})
    check_boundary(json.dumps(data, ensure_ascii=False))
    if data.get('conflicts'):
        raise ValidationError('输入含未解决的来源 / 参数冲突，停机核验')
    risk_channels = {}
    for item in data.get('risk_adjustments', []):
        name, channel = item.get('risk'), item.get('channel')
        if not name or not channel or name in risk_channels:
            raise ValidationError('同一风险被重复调整或风险映射缺失')
        risk_channels[name] = channel
    required = ('asset_name', 'owner', 'as_of', 'stage', 'indication', 'territory', 'modality')
    if any(not asset.get(k) for k in required):
        raise ValidationError('估值对象、阶段、适应症、地域或基准日缺失')
    if asset.get('value_scope') != 'single_asset_license':
        raise ValidationError('本版仅支持单资产许可，不把公司或多资产包对价当作单管线')
    cutoff = date.fromisoformat(asset['as_of'])
    warnings = []
    by_id = {s['id']: s for s in sources}
    ids = data.get('input_source_ids', [])
    if not ids:
        raise ValidationError('输入缺少来源 ID')
    for sid in ids:
        if sid not in by_id:
            raise ValidationError(f'未知来源 {sid}')
        s = by_id[sid]
        validate_source(s, evidence_root)
        if date.fromisoformat(s['published_on']) > cutoff:
            if not retrospective:
                raise ValidationError(f'{sid} 晚于输入截止日，正式回测停机')
            warnings.append(f'{sid} 晚于估值截止日，仅可用于回顾说明')
    assumptions = data.get('assumptions', {})
    if assumptions.get('provenance') not in ('explicit_team_assumptions','documented_research_estimates'):
        raise ValidationError('参数必须附事实或研究估计依据')
    p = assumptions.get('parameters', {})
    if p.get('revenue_mode') == 'reference_sales':
        number(p.get('reference_sales_usdm'), '已上市参考产品净销售')
        number(p.get('reference_capture_factor'), '相对规模系数', 0, 10)
        if not assumptions.get('rationales', {}).get('reference_sales_usdm'):
            raise ValidationError('参考销售缺少来源与适用依据')
        if not asset.get('valuation_region'):
            raise ValidationError('参考收入模式必须声明现金流地区')
    number(p.get('annual_net_price_change',0), '净价年度变化', -0.5, 0.5)
    for k in ('eligible_population', 'diagnosed_fraction', 'treated_fraction', 'net_annual_price_usd',
              'peak_market_share', 'operating_margin', 'discount_rate', 'royalty_rate', 'buyer_surplus_fraction'):
        if k not in p:
            raise ValidationError(f'关键参数未提供：{k}')
        number(p[k], k, high=1 if k.endswith('fraction') or k in ('peak_market_share', 'operating_margin', 'royalty_rate') else None)
        rationale = assumptions.get('rationales', {}).get(k)
        if not rationale:
            raise ValidationError(f'{k} 缺少假设依据 / 核验任务')
    number(p['discount_rate'], 'discount_rate', 0.0001, 1)
    number(p['exclusivity_years_after_launch'], 'exclusivity_years_after_launch', 1, 40)
    if isinstance(p['exclusivity_years_after_launch'], bool) or int(p['exclusivity_years_after_launch']) != p['exclusivity_years_after_launch']:
        raise ValidationError('专利 / 独占现金流年限须为整数')
    uptake = p.get('uptake', [])
    if len(uptake) < p['exclusivity_years_after_launch']:
        raise ValidationError('达峰曲线不足以覆盖现金流截止年')
    for u in uptake:
        number(u, 'uptake', 0, 1)
    calibrated = p.get('calibrated_stage_probabilities')
    if calibrated:
        if len(calibrated)!=4: raise ValidationError('校准临床概率须为四个连续阶段')
        for v in calibrated: number(v,'校准成功率',0,1)
    stages = p.get('remaining_stages', [])
    if not stages or stages[0].get('name') != asset['stage']:
        raise ValidationError('起始阶段与剩余阶段链不一致')
    known = ['preclinical', 'phase1', 'phase2', 'phase3', 'filing']
    first = known.index(asset['stage']) if asset['stage'] in known else -1
    if first < 0 or [s.get('name') for s in stages] != known[first:]:
        raise ValidationError('阶段链必须连续，终止于申报 → 获批')
    for s in stages:
        number(s['success_probability'], '分段成功率', 0, 1)
        number(s['duration_years'], '阶段年数', 0.01, 15)
        number(s['development_cost_usdm'], '阶段增量成本')
        number(s.get('buyer_cost_fraction',1), '买方承担阶段成本比例',0,1)
        if 'buyer_cost_fraction' in s and not s.get('cost_allocation_basis'):
            raise ValidationError('成本承担比例缺少合同或情景依据')
    stage_entries, elapsed = {}, 0.0
    for stage in stages:
        stage_entries[stage['name']] = elapsed
        elapsed += stage['duration_years']
    stage_entries['approval'] = elapsed
    if 'milestones' not in p:
        raise ValidationError('里程碑未提供；未知与已知为空须区分')
    for m in p['milestones']:
        number(m['amount_usdm'], '里程碑名义金额')
        number(m['years_from_asof'], '里程碑发生时间', 0, 60)
        number(m['conditional_probability'], '事件条件概率', 0, 1)
        if m['trigger'] not in [s['name'] for s in stages] + ['approval']:
            raise ValidationError('里程碑触发点不在剩余阶段链')
        if m['years_from_asof'] < stage_entries[m['trigger']]:
            raise ValidationError('里程碑发生时点早于对应阶段，停机核验')
    for s in data.get('scenarios', []):
        for key in ('price_factor', 'share_factor', 'cost_factor'):
            number(s[key], key, 0, 10)
        if p['peak_market_share'] * s['share_factor'] > 1:
            raise ValidationError('情景市场份额超过 100%')
    if [s.get('name') for s in data.get('scenarios', [])] != ['悲观', '基准', '乐观']:
        raise ValidationError('必须提供按顺序排列的三情景')
    scenarios = data['scenarios']
    if any(scenarios[1][k] != 1 for k in ('price_factor','share_factor','cost_factor')):
        raise ValidationError('基准情景因子必须为1，保证敏感性中心一致')
    if not (scenarios[0]['price_factor'] <= 1 <= scenarios[2]['price_factor'] and
            scenarios[0]['share_factor'] <= 1 <= scenarios[2]['share_factor'] and
            scenarios[0]['cost_factor'] >= 1 >= scenarios[2]['cost_factor']):
        raise ValidationError('悲观 / 基准 / 乐观因子方向冲突')
    if assumptions.get('review_status') != 'human_approved':
        warnings.append('研究参数尚待小组最终复核；估计值与披露事实分别列示')
    warnings.append('资产现值、许可对价与企业股权价值按各自口径列示')
    return warnings


def calculate(data, scenario, model='v1'):
    """US$ million. Stage costs are paid at stage entry regardless of its success."""
    if model not in ('v0', 'v1'):
        raise ValidationError('模型版本未知')
    p = data['assumptions']['parameters']
    stages = p['remaining_stages']
    r = p['discount_rate']
    probability, year = 1.0, 0.0
    cost_pv, buyer_cost_pv, dev_rows, reach = 0.0, 0.0, [], {}
    for stage in stages:
        reach[stage['name']] = probability
        gross_cost = stage['development_cost_usdm'] * scenario['cost_factor']
        # Both versions use economically consistent staged costs; v1 updates the disease prior.
        expected = gross_cost * probability
        when = year
        pv = expected / (1 + r) ** when
        cost_pv += pv
        fraction = stage.get('buyer_cost_fraction',1.0)
        buyer_cost_pv += pv * fraction
        dev_rows.append({'stage': stage['name'], 'year': when, 'reach_probability': probability,
                         'cost_usdm': gross_cost, 'expected_cost_usdm': expected, 'pv_usdm': pv,
                         'buyer_cost_fraction':fraction,'buyer_cost_pv_usdm':pv*fraction})
        index=['phase1','phase2','phase3','filing'].index(stage['name']) if stage['name'] in ['phase1','phase2','phase3','filing'] else -1
        calibrated = p.get('calibrated_stage_probabilities')
        step_probability=calibrated[index] if model=='v1' and calibrated and index>=0 else stage['success_probability']
        probability *= step_probability
        year += stage['duration_years']
    reach['approval'] = probability
    peak_usdm = (p['eligible_population'] * p['diagnosed_fraction'] * p['treated_fraction'] *
                 p['peak_market_share'] * scenario['share_factor'] * p['net_annual_price_usd'] *
                 scenario['price_factor']) / 1_000_000
    if p.get('revenue_mode') == 'reference_sales':
        peak_usdm = p['reference_sales_usdm'] * p['reference_capture_factor'] * scenario['share_factor'] * scenario['price_factor']
    sales_pv, royalty_pv, annual = 0.0, 0.0, []
    for j in range(int(p['exclusivity_years_after_launch'])):
        t = year + j + 0.5
        sales = peak_usdm * p['uptake'][j] * (1+p.get('annual_net_price_change',0))**j
        operating = sales * p['operating_margin']
        expected = operating * probability
        pv = expected / (1 + r) ** t
        royalty = sales * p['royalty_rate'] * probability / (1 + r) ** t
        sales_pv += pv
        royalty_pv += royalty
        annual.append({'year_from_asof': t, 'net_sales_usdm': sales, 'operating_cashflow_usdm': operating,
                       'approval_probability': probability, 'expected_cashflow_usdm': expected,
                       'pv_usdm': pv, 'royalty_pv_usdm': royalty})
    milestone_rows, milestone_pv = [], 0.0
    for m in p['milestones']:
        prob = reach[m['trigger']] * m['conditional_probability']
        pv = m['amount_usdm'] * prob / (1 + r) ** m['years_from_asof']
        milestone_pv += pv
        milestone_rows.append({'label': m['label'], 'nominal_usdm': m['amount_usdm'],
                               'probability': prob, 'years': m['years_from_asof'], 'pv_usdm': pv})
    asset_rnpv = sales_pv - cost_pv
    buyer_pre_license_pv = sales_pv - buyer_cost_pv
    reserve = max(0.0, buyer_pre_license_pv) * p['buyer_surplus_fraction']
    residual = buyer_pre_license_pv - royalty_pv - milestone_pv - reserve
    return {'scenario': scenario['name'], 'model': model, 'peak_sales_usdm': peak_usdm,
            'approval_probability': probability, 'launch_years_from_asof': year,
            'operating_pv_usdm': sales_pv, 'development_cost_pv_usdm': cost_pv,
            'buyer_development_cost_pv_usdm':buyer_cost_pv,'buyer_pre_license_pv_usdm':buyer_pre_license_pv,
            'revenue_mode':p.get('revenue_mode','patient_funnel'),'valuation_region':data['asset'].get('valuation_region',data['asset']['territory']),
            'asset_rnpv_usdm': asset_rnpv, 'royalty_pv_usdm': royalty_pv,
            'milestone_pv_usdm': milestone_pv, 'buyer_surplus_usdm': reserve,
            'upfront_residual_usdm': residual, 'upfront_budget_proxy_usdm': max(0.0, residual),
            'development_rows': dev_rows, 'annual_cashflows': annual, 'milestone_rows': milestone_rows}


def analyze(data, sources, retrospective=False, evidence_root=None):
    warnings = validate_input(data, sources, retrospective, evidence_root)
    models = {v: [calculate(data, s, v) for s in data['scenarios']] for v in ('v0', 'v1')}
    base = data['scenarios'][1]
    sensitivity = []
    for price in (0.8, 1.0, 1.2):
        row = []
        for share in (0.8, 1.0, 1.2):
            s = dict(base, price_factor=price, share_factor=share)
            if data['assumptions']['parameters']['peak_market_share'] * share > 1:
                row.append(None)
            else:
                row.append(calculate(data, s)['asset_rnpv_usdm'])
        sensitivity.append(row)
    return {'schema': 'glp1-result-v1', 'engine_version': VERSION, 'case_id': data['case_id'],
            'asset': data['asset'], 'assumption_status': data['assumptions']['review_status'],
            'warnings': warnings, 'models': models,
            'sensitivity': {'metric': 'single_asset_rnpv_usdm', 'price_factors': [0.8, 1, 1.2],
                            'share_factors': [0.8, 1, 1.2], 'matrix': sensitivity},
            'input_source_ids': data['input_source_ids'], 'input_hash': hashlib.sha256(
                json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()}


def comparison(result, actual, data, sources=None, evidence_root=None):
    reasons = []
    by_id = {s['id']:s for s in (sources or [])}
    outcome = by_id.get(actual.get('source_id'))
    if outcome is None:
        reasons.append('结果来源ID不存在于可核验来源注册表')
    else:
        try: validate_source(outcome,evidence_root)
        except ValidationError as e: reasons.append('结果证据未通过：'+str(e))
    if evidence_root is None:
        reasons.append('未执行证据文件哈希核验')
    a = result['asset']
    if actual.get('case_id') != result['case_id']:
        raise ValidationError('实际结果与预测案例ID不一致')
    if actual['value_scope'] != 'single_asset_license_upfront' or actual['territory'] != a['territory']:
        raise ValidationError('实际值 / 预测值地域或首付口径不一致')
    if actual.get('currency') != 'USD' or actual.get('unit') != 'million':
        raise ValidationError('比较币种或单位不一致')
    amount = number(actual['upfront_usdm'], '实际首付')
    ce=actual.get('completion_evidence', {})
    if actual['completion_status'] != 'completed_primary_evidence' or not ce.get('verified_by'):
        reasons.append('未补交割 / 首付到账原始证据与人工核验记录')
    transaction_date=actual.get('transaction_date')
    if not transaction_date:
        reasons.append('实际交易日期未提供')
    else:
        try:
            if date.fromisoformat(data['asset']['as_of'])>=date.fromisoformat(transaction_date):
                reasons.append('预测截止不早于目标交易日期')
        except (ValueError,TypeError): reasons.append('实际交易日期无效')
    if outcome is not None:
        facts=outcome.get('facts',{})
        normalized=lambda text: ''.join(ch for ch in str(text).upper() if ch.isalnum())
        if normalized(facts.get('asset',''))!=normalized(data['asset']['asset_name']):
            reasons.append('付款原始来源不是本案资产')
        event=facts.get('event_type')
        if event not in ('upfront_paid','upfront_received','license_closed_and_paid'):
            reasons.append('结果来源没有确认付款/到账事件')
        known_amounts=[v for k,v in facts.items() if 'upfront' in k and isinstance(v,(int,float))]
        if amount not in known_amounts or ce.get('source_id')!=outcome['id'] or ce.get('amount_usdm')!=amount:
            reasons.append('实际付款金额、核验来源与原始记录不一致')
        if ce.get('published_on')!=outcome['published_on'] or not ce.get('quote') or ce.get('quote')!=outcome.get('quote'):
            reasons.append('实际结果核验发布日期或原句与来源不一致')
    snapshot=data.get('snapshot_evidence', {})
    if not snapshot.get('verified_by') or not snapshot.get('verified_on') or snapshot.get('source_ids')!=data['input_source_ids']:
        reasons.append('输入冻结签署缺少核验者、日期或对应来源清单')
    if snapshot.get('verified_on'):
        try: date.fromisoformat(snapshot['verified_on'])
        except (ValueError,TypeError): reasons.append('输入核验日期无效')
    if not data['assumptions'].get('approval_record',{}).get('verified_by'):
        reasons.append('参数批准状态没有人工审批记录')
    if data.get('input_snapshot_status') != 'pre_event_frozen_verified':
        reasons.append('历史输入已重建但尚未完成事前可得性签署')
    for sid in result['input_source_ids']:
        source=by_id.get(sid)
        if source is None: reasons.append('输入来源ID未可核验：'+sid); continue
        try: validate_source(source,evidence_root)
        except ValidationError as e: reasons.append('输入证据未通过：'+str(e))
        if date.fromisoformat(source['published_on'])>date.fromisoformat(data['asset']['as_of']):
            reasons.append('输入来源晚于截止日：'+sid)
        facts=source.get('facts',{})
        if (facts.get('asset')==result['asset']['asset_name'] and 'upfront_usdm' in facts) or sid in (actual.get('source_id'),actual.get('outcome_followup_source_id')):
            reasons.append('预测输入含目标交易结果来源：'+sid)
    if data['asset'].get('valuation_region',data['asset']['territory']) != actual.get('valuation_region',actual['territory']):
        reasons.append('现金流估值地域与实际首付款权益地域不同')
    if result['assumption_status'] != 'human_approved':
        reasons.append('团队尚未签署关键假设')
    if any('晚于' in w for w in result['warnings']):
        reasons.append('存在输入截止日之后的来源')
    errors = {}
    for v in ('v0', 'v1'):
        comparable_region=data['asset'].get('valuation_region',data['asset']['territory'])==actual.get('valuation_region',actual['territory'])
        estimate = result['models'][v][1]['upfront_budget_proxy_usdm']
        error = abs(estimate - amount) if comparable_region else None
        low, high = sorted((result['models'][v][0]['upfront_budget_proxy_usdm'],
                            result['models'][v][2]['upfront_budget_proxy_usdm']))
        errors[v] = {'estimate_usdm': estimate, 'absolute_error_usdm': error,
                     'relative_error': None if amount == 0 or error is None else error / abs(amount),
                     'announced_upfront_in_scenario_range': (low <= amount <= high) if comparable_region else None,
                     'comparison_basis':'same_rights_region' if comparable_region else 'not_comparable_region'}
    delta=errors['v1']['absolute_error_usdm']-errors['v0']['absolute_error_usdm'] if errors['v1']['absolute_error_usdm'] is not None else None
    return {'case_id': result['case_id'], 'label': '资产预算与实际交易对价的资格检查',
            'announced_upfront_usdm': amount, 'outcome_source_id': actual['source_id'],
            'count_as_valid_historical_backtest': not reasons,
            'ineligibility_reasons': reasons, 'errors': errors,
            'iteration_delta_absolute_error_usdm': delta}


def render_report(result, data, sources, cmp=None, calibration=None):
    renderer = load_companion('research_report.py', 'glp1_research_report')
    return renderer.render(result, data, sources, calculate, calibration, cmp)


def new_run_dir(parent):
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    p = Path(parent) / (stamp + '-' + uuid.uuid4().hex[:6])
    p.mkdir(parents=True, exist_ok=False)
    return p


def write_run(path, result, data, sources, cmp=None, calibration=None):
    (path / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    (path / 'input-snapshot.json').write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    markdown = render_report(result, data, sources, cmp, calibration)
    (path / 'report.md').write_text(markdown, encoding='utf-8')
    import importlib.util
    spec = importlib.util.spec_from_file_location('glp1_report_export', Path(__file__).with_name('report_export.py'))
    exporter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exporter)
    exporter.export_both(markdown, path)
    if cmp:
        (path / 'comparison.json').write_text(json.dumps(cmp, ensure_ascii=False, indent=2), encoding='utf-8')
    rows = result['models']['v1'][1]['annual_cashflows']
    with (path / 'cashflows.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def demo(out):
    sources = read_json(ROOT / 'data/source-registry.json')
    actuals = {x['case_id']: x for x in read_json(ROOT / 'data/outcomes/announced-deals.json')}
    destination = new_run_dir(out)
    calibration_module=load_companion('calibration.py','glp1_calibration_run')
    calibration=calibration_module.calibrate(read_json(ROOT/'data/calibration/sales.json'),read_json(ROOT/'data/calibration/deals.json'),sources)
    (destination/'calibration.json').write_text(json.dumps(calibration,ensure_ascii=False,indent=2),encoding='utf-8')
    calibration_text=calibration_module.markdown_report(calibration)
    (destination/'calibration-report.md').write_text(calibration_text,encoding='utf-8')
    load_companion('report_export.py','glp1_calibration_export').export_both(calibration_text,destination,'calibration-report')
    backtest_module=load_companion('asset_backtest.py','glp1_three_asset_replay')
    asset_backtest=backtest_module.run(read_json(ROOT/'data/calibration/asset_deals.json'),sources,validate_source,ROOT/'data',destination)
    backtest_text=backtest_module.report(asset_backtest)
    (destination/'asset-backtest.md').write_text(backtest_text,encoding='utf-8')
    load_companion('report_export.py','glp1_asset_backtest_export').export_both(backtest_text,destination,'asset-backtest')
    calibration['asset_backtest']=asset_backtest
    (destination/'calibration.json').write_text(json.dumps(calibration,ensure_ascii=False,indent=2),encoding='utf-8')
    comparisons = []
    for file in sorted((ROOT / 'data/inputs').glob('*.json')):
        data = read_json(file)
        result = analyze(data, sources, retrospective=False, evidence_root=ROOT/'data')
        cmp = comparison(result, actuals[data['case_id']], data, sources, ROOT/'data')
        target = destination / data['case_id']
        target.mkdir()
        write_run(target, result, data, sources, cmp, calibration)
        comparisons.append(cmp)
    count = sum(c['count_as_valid_historical_backtest'] for c in comparisons)
    summary = {'label': '资产研究、参数校准与交易证据检查',
               'valid_historical_backtests': count, 'required_minimum': 3, 'cases': comparisons,
               'sales_holdout_cases':calibration['sales']['case_count'],'licensing_holdout_cases':1,
               'asset_license_price_replay_cases':asset_backtest['asset_case_count'],
               'asset_price_replay_data_metric_checks':asset_backtest['data_and_metric_passed'],
               'asset_price_replay_team_review':'pending',
               'calibration_metrics':{'sales':calibration['sales']['mape'],'licensing':calibration['licensing']['scores']}}
    (destination / 'backtest-summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    lines = ['# GLP-1参数校准、模型迭代与资产回测记录', '',
             '## 1. 迭代内容',
             '初版与迭代版都采用一致的分阶段概率成本。迭代版使用BIO公开内分泌转化数据正则化临床先验；市场尺度使用已上市产品公开净销售。许可参考另外在较早口服交易上拟合、在YP05002留出。',
             '## 2. 商业参数验证',
             f"销售留出3个系列，MAPE由{calibration['sales']['mape']['v0_last_observation']:.1%}变为{calibration['sales']['mape']['v1_linear_trend']:.1%}；许可留出1例，误差由{calibration['licensing']['scores']['v0_last_deal']['relative_error']:.1%}变为{calibration['licensing']['scores']['v1_dated_log_trend']['relative_error']:.1%}。完整训练集、留出集和哈希见校准报告。",
             '## 3. 资产对价回测资格',
             f'资产研究案例{len(comparisons)}个；合格同口径历史资产回测{count}/3。美国现金流研究与全球许可首付不是同一个计量地域，因此不强算错误的资产误差。',
             '| 案例 | 披露首付（百万美元） | 资格 / 原因 |', '|---|---:|---|']
    for c in comparisons:
        lines.append(f"| {c['case_id']} | {c['announced_upfront_usdm']:.2f} | {'；'.join(c['ineligibility_reasons'])} |")
    lines += ['', '## 4. 独立资产作价子目标回测',
              f"已另外完成HS-10535、SYH2086、YP05002三笔全球单资产口服许可税前首付市场法回放；数据和计量检查{asset_backtest['data_and_metric_passed']}/3，MAPE由{asset_backtest['mape']['v0_last_comparable']:.1%}变为{asset_backtest['mape']['v1_dated_market']:.1%}。详细冻结/证据/误差/原因见asset-backtest报告。",
              '该子模块不将美国rNPV对全球首付做错误比较；首付子范围是否满足老师课程验收和团队签署仍待确认。',
              '## 5. 下一轮', '复核许可价格子范围、扩充同阶段/同权益可比与全球现金流；取得团队复核和客户端实际运行记录。']
    iteration_text='\n'.join(lines)
    (destination / 'iteration-record.md').write_text(iteration_text, encoding='utf-8')
    load_companion('report_export.py','glp1_iteration_export').export_both(iteration_text,destination,'iteration-record')
    print(json.dumps({'output_directory': str(destination), 'candidate_cases': len(comparisons),
                      'valid_historical_backtests': count, 'status': 'research_package_with_parameter_validation'}, ensure_ascii=False))
    return destination


def export_text_report(markdown, out, stem):
    destination = new_run_dir(out)
    (destination / (stem + '.md')).write_text(markdown, encoding='utf-8')
    import importlib.util
    spec = importlib.util.spec_from_file_location('glp1_export_aux', Path(__file__).with_name('report_export.py'))
    exporter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exporter)
    exporter.export_both(markdown, destination, stem)
    print(str(destination))
    return destination


def catalog_report(sources):
    lines = ['# GLP-1 Value Lab · 行业观察与公开资料目录', '',
             '**公开案例核对 / 非完整行业调查 / 不构成投资或用药建议**', '',
             '## 1. 项目范围与行业观察',
             '聚焦GLP-1相关减重 / 代谢药物。公开许可显示口服小分子和多受体肽均有商业合作活动；少数交易不能证明总体景气或收益。',
             '应分别研究临床证据、长期治疗坚持、净支付价格、制造 / 供应、差异化、专利与地域权益。', '',
             '## 2. 候选案例与可比边界',
             '| 资产 | 机制 / 模态 | 当时阶段 | 地域 | 公告首付（百万美元） |', '|---|---|---|---|---:|']
    for s in sources:
        f = s.get('facts', {})
        if f.get('asset') and 'upfront_usdm' in f:
            lines.append(f"| {f['asset']} | {f.get('modality','未提供')} | {f.get('stage_at_announcement','未提供')} | {f.get('territory','未提供')} | {f.get('upfront_usdm','未提供')} |")
    lines += ['', '## 3. 不直接合并的理由',
              '口服单激动剂、三靶点注射肽、2018糖尿病许可与2025肥胖许可的模态、时点和地域不同；这些是筛选目录，不是已经通过同质可比检验的样本。',
              'UBT251中国II期不代表海外II期。公告首付不等于完整合同现值；公司并购 / 多资产包不直接用于单管线比较。', '',
              '## 4. 尚需补齐的公开证据',
              '目标地域患病 / 诊疗 / 支付人群、净价 / 坚持治疗、竞争、市占率、临床登记历史版本、专利和监管独占、实际交易完成 / 到账。',
              '当前目录包含5笔公开许可及产品销售、流行病学、临床历史登记和开发成功率资料；是否可用于同质比较由资产、阶段、地域和时点筛选决定。', '', '## 5. 来源与状态']
    for s in sources:
        lines.append(f"- [{s['id']}] {s['title']}（发布{s['published_on']}；读取{s['retrieved_at']}）：{s['url']}。限制：{s['limitation']}")
    return '\n'.join(lines)


def deals_report(sources):
    lines = ['# GLP-1 Value Lab · 许可条款拆解与口径检查', '',
             '## 1. 必须先分清的金额',
             '首付款是确定 / 约定现金项，里程碑通常是未确定事件的名义上限；提成依赖净销售与比例；股权要另估。公告总额不是当前现值。', '',
             '| 资产 | 公告首付 | 里程碑名义上限 | 首付+名义上限 | 提成比例 | 交割 / 到账 |', '|---|---:|---:|---:|---|---|']
    for s in sources:
        f = s.get('facts', {})
        if not f.get('asset') or 'upfront_usdm' not in f: continue
        cap = f.get('milestones_cap_usdm')
        total = f['upfront_usdm'] + cap if cap is not None else '不可得'
        lines.append(f"| {f['asset']} | {f['upfront_usdm']} | {cap if cap is not None else '未披露'} | {total} | 未披露，不填0 | {f.get('completion','公告条件待核对')} |")
    lines += ['', '单位：百万美元。上表名义金额仅辅助理解交易披露，不参与rNPV或预算代理反推。', '',
              '## 2. 现值计算需要哪些额外字段',
              '每笔里程碑金额、事件、时点、条件概率；净销售基数 / 阶梯提成 / 地域；付款币种 / 税；已授予权益 / 保留选择权；成本谁承担；股权估值。未披露就保留未知。', '',
              '## 3. 披露合同与估价设定',
              '实际条款按公开原句记录；里程碑事件、提成比例未公开时，模型用独立研究场景估计付款空间。目标实际首付不参与商业预测或临床概率校准。', '',
              '## 4. 需人工核验',
              '逐案核验公开交割 / 到账记录；固定输入截止日；确保比较的是相同单资产 / 地域 / 首付口径。', '', '## 5. 引用']
    for s in sources:
        if s.get('facts', {}).get('asset'):
            lines.append(f"- [{s['id']}] {s['organization']}（{s['published_on']}）：{s['url']}")
    return '\n'.join(lines)


def gaps_report(data, sources):
    issues = []
    try:
        validate_input(data, sources, False)
    except (ValidationError, KeyError, ValueError) as e:
        issues.append(str(e))
    a = data.get('asset', {})
    required = ['asset_name','owner','as_of','stage','indication','territory','modality','value_scope']
    for k in required:
        if not a.get(k): issues.append('对象字段缺失：' + k)
    p = data.get('assumptions', {}).get('parameters', {})
    keys = ['eligible_population','diagnosed_fraction','treated_fraction','net_annual_price_usd','peak_market_share',
            'operating_margin','discount_rate','royalty_rate','buyer_surplus_fraction','remaining_stages','milestones',
            'exclusivity_years_after_launch','uptake']
    lines = ['# GLP-1 Value Lab · 参数缺口与人工核验任务', '',
             '输入只作检查，不生成确定估值。缺项、未来信息与待签署假设不能由AI自动改成事实。', '',
             '## 1. 停机项', *['- ' + x for x in (issues or ['未发现结构停机项；仍须核验来源与假设'])], '',
             '## 2. 逐参数核验', '| 参数 | 当前状态 | 核验任务 |', '|---|---|---|']
    reasons = data.get('assumptions', {}).get('rationales', {})
    for k in keys:
        state = '未提供' if k not in p else '已提供但需核验 / 签署'
        lines.append(f"| {display(k)} | {state} | {reasons.get(k, '补公开依据、适用范围、责任人与签署')} |")
    lines += ['', '## 3. 回测资格',
              '补交易完成、事前输入快照、同口径实际值；没有证据不计正式回测。', '',
              '## 4. 校核签署', '临床 / 市场 / 金融方法 / 工程 / 来源数据 / 报告各责任人填“通过、不通过、证据不足”与具体理由，不替团队自动签字。']
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description='GLP-1 可复算课程估值工具（无网络）')
    sub = ap.add_subparsers(dest='command', required=True)
    d = sub.add_parser('demo'); d.add_argument('--out', default=str(ROOT.parent / 'out'))
    sub.add_parser('selfcheck')
    c = sub.add_parser('calibrate'); c.add_argument('--out', default=str(ROOT.parent / 'out'))
    c.add_argument('--sources', default=str(ROOT / 'data/source-registry.json'))
    c.add_argument('--sales', default=str(ROOT / 'data/calibration/sales.json'))
    c.add_argument('--deals', default=str(ROOT / 'data/calibration/deals.json'))
    b = sub.add_parser('backtest'); b.add_argument('--out', default=str(ROOT.parent / 'out'))
    b.add_argument('--sources', default=str(ROOT / 'data/source-registry.json'))
    b.add_argument('--deals', default=str(ROOT / 'data/calibration/asset_deals.json'))
    for name in ('catalog', 'deals'):
        parser = sub.add_parser(name)
        parser.add_argument('--out', default=str(ROOT.parent / 'out'))
        parser.add_argument('--sources', default=str(ROOT / 'data/source-registry.json'))
    gap = sub.add_parser('gaps'); gap.add_argument('--input', required=True)
    gap.add_argument('--out', default=str(ROOT.parent / 'out'))
    gap.add_argument('--sources', default=str(ROOT / 'data/source-registry.json'))
    a = sub.add_parser('analyze'); a.add_argument('--input', required=True); a.add_argument('--out', required=True)
    a.add_argument('--sources', default=str(ROOT / 'data/source-registry.json'))
    a.add_argument('--actual', help='可选实际结果JSON；只供比较，不参与估值输入')
    a.add_argument('--retrospective', action='store_true', help='允许截止日后的资料作回顾说明，不用于正式资产回测')
    args = ap.parse_args()
    try:
        if args.command == 'demo':
            demo(args.out)
        elif args.command == 'backtest':
            module = load_companion('asset_backtest.py','glp1_asset_price_backtest')
            sources = read_json(args.sources); destination=new_run_dir(args.out)
            result=module.run(read_json(args.deals),sources,validate_source,Path(args.sources).parent,destination)
            text=module.report(result);(destination/'asset-backtest.md').write_text(text,encoding='utf-8')
            load_companion('report_export.py','glp1_backtest_export').export_both(text,destination,'asset-backtest')
            print(json.dumps({'output':str(destination),'historical_price_cases':3,'evidence_metric_checks':result['data_and_metric_passed'],'mape':result['mape'],'team_review':'pending'},ensure_ascii=False))
        elif args.command == 'calibrate':
            sources = read_json(args.sources)
            for s in sources: validate_source(s,Path(args.sources).parent)
            module = load_companion('calibration.py','glp1_public_calibration')
            calibration = module.calibrate(read_json(args.sales),read_json(args.deals),sources)
            destination = export_text_report(module.markdown_report(calibration),args.out,'calibration-report')
            (destination/'calibration.json').write_text(json.dumps(calibration,ensure_ascii=False,indent=2),encoding='utf-8')
        elif args.command in ('catalog', 'deals', 'gaps'):
            sources = read_json(args.sources)
            for source in sources: validate_source(source,Path(args.sources).parent)
            text = catalog_report(sources) if args.command == 'catalog' else deals_report(sources) if args.command == 'deals' else gaps_report(read_json(args.input), sources)
            export_text_report(text, args.out, args.command)
        elif args.command == 'selfcheck':
            sources = read_json(ROOT / 'data/source-registry.json')
            n = 0
            for file in (ROOT / 'data/inputs').glob('*.json'):
                result = analyze(read_json(file), sources, False, ROOT/'data')
                assert math.isclose(result['sensitivity']['matrix'][1][1], result['models']['v1'][1]['asset_rnpv_usdm'])
                n += 1
            print(json.dumps({'status': 'passed', 'input_files': n, 'engine': VERSION, 'network': 'none'}))
        else:
            data = read_json(args.input)
            sources = read_json(args.sources)
            result = analyze(data, sources, args.retrospective, Path(args.sources).parent)
            cmp = comparison(result,read_json(args.actual),data,sources,Path(args.sources).parent) if args.actual else None
            p = new_run_dir(args.out)
            write_run(p, result, data, sources, cmp)
            print(str(p))
    except (ValidationError, KeyError, ValueError, OSError) as e:
        print('STOP / 需人工核验：' + str(e), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
