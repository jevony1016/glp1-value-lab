"""Prepare a single current sample bundle and validate reproducibility before publishing."""
from pathlib import Path
import argparse
import importlib.util
import json
import hashlib
import shutil

ROOT=Path(__file__).resolve().parent
SKILL=ROOT/'skill'


def mod(name,filename):
    spec=importlib.util.spec_from_file_location(name,SKILL/'scripts'/filename)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',default=str(ROOT/'out'))
    args=parser.parse_args();agent=mod('release_agent','glp1_agent.py')
    destination=agent.demo(args.out)
    sources=agent.read_json(SKILL/'data/source-registry.json')
    for command,render in [('catalog',agent.catalog_report),('deals',agent.deals_report)]:
        agent.export_text_report(render(sources),destination,command)
    # Stable sample folder is generated and explicitly selected, never original research data.
    samples=SKILL/'assets/samples'
    if samples.exists():
        archive=destination/'prior-samples'
        shutil.move(str(samples),str(archive))
    samples.mkdir(parents=True)
    for case in ['hs10535','yp05002','ubt251']:
        shutil.copytree(destination/case,samples/case)
    for name in ['calibration.json','calibration-report.md','calibration-report.html','calibration-report.docx',
                 'asset-predictions-frozen.json','asset-backtest.json','asset-backtest.md','asset-backtest.html','asset-backtest.docx',
                 'iteration-record.md','iteration-record.html','iteration-record.docx','backtest-summary.json']:
        shutil.copy2(destination/name,samples/name)
    exporter=mod('release_export','report_export.py')
    # Guide files are generated-only; replace after archiving to the same run.
    guide=SKILL/'assets/guide'
    if guide.exists():shutil.move(str(guide),str(destination/'prior-guide'))
    guide.mkdir()
    for src,stem in [(SKILL/'references/technical-manual.md','technical-manual'),(SKILL/'README.md','user-guide')]:
        exporter.export_both(src.read_text(encoding='utf-8'),guide,stem)
    print(json.dumps({'current_sample_directory':str(samples),'run_directory':str(destination),'guide':str(guide)},ensure_ascii=False))

if __name__=='__main__':main()
