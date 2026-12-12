"""Regression tests for calculation, evidence, calibration and document outputs."""
from __future__ import annotations
import copy
import importlib.util
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod

agent = load('test_glp1_agent', ROOT/'scripts/glp1_agent.py')
exporter = load('test_glp1_export', ROOT/'scripts/report_export.py')
calibration = load('test_glp1_calibration', ROOT/'scripts/calibration.py')
backtest = load('test_glp1_asset_backtest',ROOT/'scripts/asset_backtest.py')
NS={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}

class ValuationTests(unittest.TestCase):
    def setUp(self):
        self.sources=agent.read_json(ROOT/'data/source-registry.json')
        self.data=agent.read_json(ROOT/'data/inputs/yp05002.json')
        self.outcome=next(x for x in agent.read_json(ROOT/'data/outcomes/announced-deals.json') if x['case_id']=='yp05002')
        self.p=self.data['assumptions']['parameters']

    def test_all_input_snapshots_and_center(self):
        files=list((ROOT/'data/inputs').glob('*.json'));self.assertEqual(len(files),3)
        for f in files:
            r=agent.analyze(agent.read_json(f),self.sources,False,ROOT/'data')
            self.assertAlmostEqual(r['sensitivity']['matrix'][1][1],r['models']['v1'][1]['asset_rnpv_usdm'])

    def test_v0_conditional_probabilities_and_costs(self):
        r=agent.calculate(self.data,self.data['scenarios'][1],'v0')
        self.assertAlmostEqual(r['approval_probability'],0.52*0.289*0.578*0.906)
        self.assertAlmostEqual(r['development_rows'][2]['reach_probability'],0.52*0.289)
        self.assertEqual(r['development_rows'][0]['pv_usdm'],20)

    def test_v1_calibrated_probabilities_and_costs(self):
        prob,year,total=1.,0.,0.
        for i,s in enumerate(self.p['remaining_stages']):
            total+=s['development_cost_usdm']*prob/(1+self.p['discount_rate'])**year
            prob*=self.p['calibrated_stage_probabilities'][i];year+=s['duration_years']
        r=agent.calculate(self.data,self.data['scenarios'][1])
        self.assertAlmostEqual(r['approval_probability'],prob)
        self.assertAlmostEqual(r['development_cost_pv_usdm'],total)

    def test_cost_allocation_changes_buyer_not_asset(self):
        full=agent.calculate(self.data,self.data['scenarios'][1])
        for s in self.p['remaining_stages']:s['buyer_cost_fraction']=0
        zero=agent.calculate(self.data,self.data['scenarios'][1])
        self.assertEqual(full['asset_rnpv_usdm'],zero['asset_rnpv_usdm'])
        self.assertEqual(zero['buyer_development_cost_pv_usdm'],0)
        self.assertGreater(zero['upfront_budget_proxy_usdm'],full['upfront_budget_proxy_usdm'])

    def test_reference_sales_has_no_patient_double_count(self):
        a=agent.calculate(self.data,self.data['scenarios'][1]);self.p['eligible_population']*=2
        b=agent.calculate(self.data,self.data['scenarios'][1]);self.assertEqual(a,b)
        expected=self.p['reference_sales_usdm']*self.p['reference_capture_factor']
        self.assertAlmostEqual(a['peak_sales_usdm'],expected)

    def test_patient_funnel_mode_uses_price(self):
        self.p['revenue_mode']='patient_funnel'
        a=agent.calculate(self.data,self.data['scenarios'][1]);self.p['net_annual_price_usd']*=1.1
        b=agent.calculate(self.data,self.data['scenarios'][1]);self.assertGreater(b['asset_rnpv_usdm'],a['asset_rnpv_usdm'])

    def test_negative_rnpv_and_budget_preserved(self):
        self.p['reference_capture_factor']=0
        r=agent.calculate(self.data,self.data['scenarios'][1])
        self.assertLess(r['asset_rnpv_usdm'],0);self.assertLess(r['upfront_residual_usdm'],0)
        self.assertEqual(r['upfront_budget_proxy_usdm'],0)

    def test_sensitivity_monotone_and_repeatable(self):
        a=agent.analyze(self.data,self.sources);b=agent.analyze(self.data,self.sources);self.assertEqual(a,b)
        m=a['sensitivity']['matrix'];self.assertLess(m[0][1],m[1][1]);self.assertLess(m[1][1],m[2][1])

    def test_price_erosion_and_finite_horizon(self):
        r=agent.calculate(self.data,self.data['scenarios'][1])
        self.assertEqual(len(r['annual_cashflows']),12)
        self.p['annual_net_price_change']=0
        no=agent.calculate(self.data,self.data['scenarios'][1]);self.assertGreater(no['asset_rnpv_usdm'],r['asset_rnpv_usdm'])

    def test_future_source_stops(self):
        source=next(s for s in self.sources if s['id']==self.data['input_source_ids'][0]);source['published_on']='2026-01-01'
        with self.assertRaises(agent.ValidationError):agent.analyze(self.data,self.sources)

    def test_unknown_nonpublic_unread_and_internal_stops(self):
        self.data['input_source_ids']=['UNKNOWN']
        with self.assertRaises(agent.ValidationError):agent.analyze(self.data,self.sources)
        self.data['input_source_ids']=['S09']
        for key,value in [('access','private'),('read_status','search_snippet_only'),('url','https://internal.example.com/private')]:
            sources=copy.deepcopy(self.sources);source=next(s for s in sources if s['id']=='S09');source[key]=value
            with self.assertRaises(agent.ValidationError):agent.analyze(self.data,sources)

    def test_excluded_company_asset_and_parameter_source_stops(self):
        for v in ['AstraZeneca','阿斯利康','AZD5004']:
            d=copy.deepcopy(self.data);d['asset']['owner']=v
            with self.assertRaises(agent.ValidationError):agent.analyze(d,self.sources)
        self.data['assumptions']['rationales']['operating_margin']='AstraZeneca internal data'
        with self.assertRaises(agent.ValidationError):agent.analyze(self.data,self.sources)

    def test_missing_parameter_and_rationale_stops(self):
        d=copy.deepcopy(self.data);del d['assumptions']['parameters']['net_annual_price_usd']
        with self.assertRaises(agent.ValidationError):agent.analyze(d,self.sources)
        d=copy.deepcopy(self.data);del d['assumptions']['rationales']['net_annual_price_usd']
        with self.assertRaises(agent.ValidationError):agent.analyze(d,self.sources)

    def test_invalid_probability_fraction_and_scenario_stops(self):
        for v in [-.01,1.01,float('nan'),True]:
            d=copy.deepcopy(self.data);d['assumptions']['parameters']['remaining_stages'][0]['success_probability']=v
            with self.assertRaises(agent.ValidationError):agent.analyze(d,self.sources)
        self.p['remaining_stages'][0]['buyer_cost_fraction']=1.1
        with self.assertRaises(agent.ValidationError):agent.analyze(self.data,self.sources)

    def test_stage_chain_milestone_time_and_base_factor_stops(self):
        d=copy.deepcopy(self.data);d['assumptions']['parameters']['remaining_stages'].pop(1)
        with self.assertRaises(agent.ValidationError):agent.analyze(d,self.sources)
        d=copy.deepcopy(self.data);d['assumptions']['parameters']['milestones'][0]['years_from_asof']=1
        with self.assertRaises(agent.ValidationError):agent.analyze(d,self.sources)
        self.data['scenarios'][1]['price_factor']=1.1
        with self.assertRaises(agent.ValidationError):agent.analyze(self.data,self.sources)

    def test_conflict_and_duplicate_risk_stops(self):
        d=copy.deepcopy(self.data);d['conflicts']=['different currencies']
        with self.assertRaises(agent.ValidationError):agent.analyze(d,self.sources)
        self.data['risk_adjustments']=[{'risk':'competition','channel':'share'},{'risk':'competition','channel':'discount'}]
        with self.assertRaises(agent.ValidationError):agent.analyze(self.data,self.sources)

    def test_all_source_hashes(self):
        for s in self.sources:self.assertTrue(agent.validate_source(s,ROOT/'data'))
        bad=copy.deepcopy(self.sources[0]);bad['snapshot_sha256']='0'*64
        with self.assertRaises(agent.ValidationError):agent.validate_source(bad,ROOT/'data')

    def test_unknown_outcome_and_fake_flags_do_not_pass(self):
        self.data['asset']['valuation_region']='worldwide'
        self.data['input_snapshot_status']='pre_event_frozen_verified'
        self.data['snapshot_evidence']={'verified_by':'Reviewer'}
        self.data['assumptions']['review_status']='human_approved'
        actual=dict(self.outcome,source_id='NOT_IN_REGISTRY',completion_status='completed_primary_evidence',completion_evidence={'verified_by':'Reviewer'})
        r=agent.analyze(self.data,self.sources);c=agent.comparison(r,actual,self.data,self.sources,ROOT/'data')
        self.assertFalse(c['count_as_valid_historical_backtest'])
        self.assertTrue(any('结果来源' in x for x in c['ineligibility_reasons']))

    def test_future_target_result_in_input_does_not_count(self):
        self.data['asset']['as_of']='2025-12-09';self.data['input_source_ids'].append('S02')
        r=agent.analyze(self.data,self.sources);c=agent.comparison(r,self.outcome,self.data,self.sources,ROOT/'data')
        self.assertFalse(c['count_as_valid_historical_backtest']);self.assertTrue(any('目标交易结果' in x for x in c['ineligibility_reasons']))

    def test_region_mismatch_not_forced_error(self):
        r=agent.analyze(self.data,self.sources);c=agent.comparison(r,self.outcome,self.data,self.sources,ROOT/'data')
        self.assertIsNone(c['errors']['v1']['absolute_error_usdm']);self.assertFalse(c['count_as_valid_historical_backtest'])

    def test_actual_does_not_change_estimation(self):
        self.data['asset']['valuation_region']='worldwide'
        r=agent.analyze(self.data,self.sources)
        a=agent.comparison(r,self.outcome,self.data,self.sources,ROOT/'data')
        b=agent.comparison(r,dict(self.outcome,upfront_usdm=999),self.data,self.sources,ROOT/'data')
        self.assertEqual(a['errors']['v1']['estimate_usdm'],b['errors']['v1']['estimate_usdm'])
        self.assertNotEqual(a['errors']['v1']['absolute_error_usdm'],b['errors']['v1']['absolute_error_usdm'])

    def test_zero_actual_currency_and_identity(self):
        self.data['asset']['valuation_region']='worldwide';r=agent.analyze(self.data,self.sources)
        c=agent.comparison(r,dict(self.outcome,upfront_usdm=0),self.data,self.sources,ROOT/'data')
        self.assertIsNone(c['errors']['v1']['relative_error'])
        for key,val in [('currency','CNY'),('case_id','other'),('unit','billion')]:
            with self.assertRaises(agent.ValidationError):agent.comparison(r,dict(self.outcome,**{key:val}),self.data,self.sources,ROOT/'data')

    def test_report_completeness_and_status_driven_text(self):
        r=agent.analyze(self.data,self.sources);text=agent.render_report(r,self.data,self.sources)
        for term in ['执行摘要','Abstract','临床','2024年产品收入','敏感性','条件建议','AI范围','原始定位','S14']:
            self.assertIn(term,text)
        self.assertNotIn('教学假设',text);self.assertGreater(len(text),6500)
        d=copy.deepcopy(self.data);d['assumptions']['review_status']='human_approved';r=agent.analyze(d,self.sources)
        text=agent.render_report(r,d,self.sources);self.assertIn('研究参数已完成团队复核',text)
        self.assertNotIn('待团队最终复核',text)

    def test_gaps_without_estimate(self):
        del self.p['net_annual_price_usd'];text=agent.gaps_report(self.data,self.sources)
        self.assertIn('未提供',text);self.assertIn('停机项',text)

    def test_sales_holdout_never_changes_fit(self):
        rows=agent.read_json(ROOT/'data/calibration/sales.json');a=calibration.train_sales(rows)
        other=copy.deepcopy(rows)
        for r in other:
            if r['quarter']==4:r['sales_usdm']*=5
        b=calibration.train_sales(other)
        for c,d in zip(a['cases'],b['cases']):self.assertEqual(c['model'],d['model'])
        self.assertEqual(a['training_observations'],9);self.assertEqual(a['holdout_observations'],3)

    def test_license_holdout_never_changes_fit(self):
        deals=agent.read_json(ROOT/'data/calibration/deals.json');a=calibration.train_licensing(deals)
        other=copy.deepcopy(deals)
        for r in other:
            if r['case_id']=='yp05002':r['upfront_usdm']=999
        b=calibration.train_licensing(other);self.assertEqual(a['model'],b['model'])
        self.assertAlmostEqual(a['model']['predicted_upfront_usdm'],127.07208803511057)

    def test_calibration_has_harmed_series_not_hidden(self):
        a=calibration.train_sales(agent.read_json(ROOT/'data/calibration/sales.json'))
        cases={c['series']:c for c in a['cases']};c=cases['Mounjaro_global']
        self.assertGreater(c['scores']['v1_linear_trend']['relative_error'],c['scores']['v0_last_observation']['relative_error'])
        self.assertLess(a['mape']['v1_linear_trend'],a['mape']['v0_last_observation'])

    def test_probability_regularization_matches_formula(self):
        p=calibration.calibrate_probabilities(self.sources)
        self.assertAlmostEqual(p['regularized_endocrine'][0],(319*.433+100*.52)/419)
        self.assertLess(p['regularized_cumulative'],p['all_indications_cumulative'])

    def test_three_asset_prices_use_only_prior_deals(self):
        deals=agent.read_json(ROOT/'data/calibration/asset_deals.json')
        predictions=backtest.forecast_cases(deals)
        self.assertEqual([p['case_id'] for p in predictions],['hs10535','syh2086','yp05002'])
        for p in predictions:
            self.assertNotIn(p['case_id'],p['forecast']['training_ids'])
            self.assertLess(p['forecast']['training_latest_date'],p['target_date'])
        self.assertEqual(predictions[0]['forecast']['training_n'],1)
        self.assertEqual(predictions[0]['forecast']['prediction_usdm'],50)

    def test_target_price_does_not_change_its_asset_forecast(self):
        deals=agent.read_json(ROOT/'data/calibration/asset_deals.json')
        for case in backtest.TARGETS:
            a=next(p for p in backtest.forecast_cases(deals) if p['case_id']==case)
            other=copy.deepcopy(deals)
            next(d for d in other if d['case_id']==case)['upfront_usdm']=999
            b=next(p for p in backtest.forecast_cases(other) if p['case_id']==case)
            self.assertEqual(a['forecast'],b['forecast'])

    def test_three_asset_outcomes_have_primary_evidence(self):
        deals=agent.read_json(ROOT/'data/calibration/asset_deals.json')
        pred=backtest.forecast_cases(deals)
        r=backtest.verify_and_score(pred,deals,self.sources,agent.validate_source,ROOT/'data')
        self.assertEqual(r['asset_case_count'],3);self.assertEqual(r['data_and_metric_passed'],3)
        self.assertEqual(r['team_approved_cases'],0)
        self.assertAlmostEqual(r['mape']['v1_dated_market'],.24068261787852513)
        self.assertGreater(r['cases'][0]['scores']['v1_dated_market']['relative_error'],.5)

    def test_asset_forecast_hash_tampering_stops(self):
        deals=agent.read_json(ROOT/'data/calibration/asset_deals.json')
        pred=backtest.forecast_cases(deals);pred[0]['forecast']['prediction_usdm']=112
        with self.assertRaises(ValueError):backtest.verify_and_score(pred,deals,self.sources,agent.validate_source,ROOT/'data')

    def test_source_metadata_tampering_with_same_hash_stops(self):
        source=copy.deepcopy(next(s for s in self.sources if s['id']=='S17'))
        source['facts']['yp05002_upfront_received_usdm']=999
        with self.assertRaises(agent.ValidationError):agent.validate_source(source,ROOT/'data')
        source=copy.deepcopy(next(s for s in self.sources if s['id']=='S09'));source['published_on']='2024-01-01'
        with self.assertRaises(agent.ValidationError):agent.validate_source(source,ROOT/'data')

    def test_calibration_unknown_source_or_conflicting_value_stops(self):
        sales=agent.read_json(ROOT/'data/calibration/sales.json');deals=agent.read_json(ROOT/'data/calibration/deals.json')
        a=copy.deepcopy(sales);a[0]['source_id']='UNKNOWN'
        with self.assertRaises(ValueError):calibration.calibrate(a,deals,self.sources)
        a=copy.deepcopy(sales);a[0]['sales_usdm']=99999
        with self.assertRaises(ValueError):calibration.calibrate(a,deals,self.sources)
        b=copy.deepcopy(deals);b[0]['date']='2026-01-01'
        with self.assertRaises(ValueError):calibration.calibrate(sales,b,self.sources)

    def test_post_transaction_estimate_never_counts(self):
        self.data['asset']['as_of']='2026-03-01';self.data['asset']['valuation_region']='worldwide'
        self.data['assumptions']['review_status']='human_approved'
        r=agent.analyze(self.data,self.sources)
        c=agent.comparison(r,self.outcome,self.data,self.sources,ROOT/'data')
        self.assertFalse(c['count_as_valid_historical_backtest'])
        self.assertTrue(any('预测截止不早于' in x for x in c['ineligibility_reasons']))

    def test_new_asset_report_uses_actual_input_scope(self):
        d=copy.deepcopy(self.data);d['asset']['asset_name']='NEW-GLP';d['asset']['valuation_region']='China';d['asset']['territory']='China';d['asset']['indication']='type2_diabetes';d['assumptions']['parameters']['revenue_mode']='patient_funnel';d['assumptions']['parameters']['royalty_rate']=.05
        r=agent.analyze(d,self.sources);report=agent.render_report(r,d,self.sources)
        self.assertIn('现金流地区China',report);self.assertIn('type2_diabetes',report);self.assertIn('5.0%',report)
        self.assertNotIn('公告将HS-10535描述',report);self.assertNotIn('现金流地区为美国',report)

    def test_html_escape_unique_anchors_and_no_assets(self):
        with tempfile.TemporaryDirectory(prefix='glp1_html_test_') as temp:
            path=Path(temp)/'t.html';exporter.export_html('# Title\n\n## Main\n\n### Sub\n\n## Next\n\n<script>x</script>\n\n[bad](javascript:x)',path)
            t=path.read_text(encoding='utf-8');self.assertIn('&lt;script&gt;',t);self.assertNotIn('href="javascript:',t)
            import re
            ids=re.findall('id="(section-[^"]+)"',t);self.assertEqual(len(ids),len(set(ids)))
            self.assertNotIn('<script src=',t);self.assertNotIn('<link ',t);self.assertNotIn('@import',t)
            for hexvalue in ['eee7f8','fae9e1','e6f2eb']:self.assertNotIn(hexvalue,t.lower())
            self.assertIn('#4472c4',t.lower())

    def test_docx_xml_fonts_spacing_borders_and_header(self):
        with tempfile.TemporaryDirectory(prefix='glp1_docx_test_') as temp:
            path=Path(temp)/'t.docx';exporter.export_docx('# 标题\n\n## 1 研究\n\n正文English\n\n|参数|值|\n|---|---|\n|test|1|',path)
            with ZipFile(path) as z:
                self.assertIsNone(z.testzip())
                for name in z.namelist():
                    if name.endswith('.xml') or name.endswith('.rels'):ET.fromstring(z.read(name))
                st=ET.fromstring(z.read('word/styles.xml'));normal=st.find("w:style[@w:styleId='Normal']",NS)
                fonts=normal.find('w:rPr/w:rFonts',NS);self.assertEqual(fonts.get('{'+NS['w']+'}eastAsia'),'宋体')
                self.assertEqual(fonts.get('{'+NS['w']+'}ascii'),'Times New Roman')
                self.assertEqual(normal.find('w:rPr/w:sz',NS).get('{'+NS['w']+'}val'),'24')
                self.assertEqual(normal.find('w:pPr/w:spacing',NS).get('{'+NS['w']+'}line'),'400')
                doc=ET.fromstring(z.read('word/document.xml'))
                for b in doc.findall('.//w:tblBorders/*',NS):self.assertEqual(b.get('{'+NS['w']+'}val'),'nil')
                self.assertIsNotNone(doc.find('.//w:tblHeader',NS));self.assertIn('PAGE',z.read('word/footer1.xml').decode())
                self.assertIn('44546A',z.read('word/document.xml').decode());self.assertNotIn('vbaProject',''.join(z.namelist()))

    def test_exports_no_overwrite(self):
        with tempfile.TemporaryDirectory(prefix='glp1_no_overwrite_') as temp:
            exporter.export_both('# Report',temp)
            with self.assertRaises(FileExistsError):exporter.export_both('# Other',temp)

if __name__=='__main__':unittest.main(verbosity=2)
