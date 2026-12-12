"""Build a local, self-contained WorkBuddy skill ZIP. Never uploads files."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / 'skill'
DIST = ROOT / 'dist'
ALLOWED = {'SKILL.md', 'README.md', 'LICENSE.txt'}
ALLOWED_DIRS = {'scripts', 'references', 'data', 'tests', 'assets', 'templates'}
ALLOWED_SUFFIXES = {'.md', '.py', '.json', '.csv', '.html', '.docx', '.txt'}


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda: f.read(65536), b''): h.update(b)
    return h.hexdigest()


def build():
    header = (SKILL / 'SKILL.md').read_text(encoding='utf-8')
    assert header.startswith('---\n') and re.search(r'^name:\s+glp1-value-lab$', header, re.M)
    assert re.search(r'^description:\s+\S', header, re.M)
    files = []
    for f in SKILL.rglob('*'):
        if not f.is_file() or '__pycache__' in f.parts: continue
        rel = f.relative_to(SKILL)
        if f.is_symlink(): raise ValueError('Do not package symlinks')
        if rel.as_posix() in ALLOWED or (rel.parts[0] in ALLOWED_DIRS and f.suffix in ALLOWED_SUFFIXES):
            if any(x in f.name.lower() for x in ('学生名录', '逐字稿', '.env', 'secret', 'token')):
                raise ValueError('Sensitive filename excluded: ' + f.name)
            files.append((rel.as_posix(), f))
        else:
            raise ValueError('Unexpected file outside whitelist: ' + rel.as_posix())
    files.sort()
    manifest = {'skill': 'glp1-value-lab', 'version': '0.3', 'date': '2026-11-29',
                'client_import_status': 'not_tested_policy_blocked',
                'files': [{'path': rel, 'bytes': f.stat().st_size, 'sha256': sha(f)} for rel, f in files]}
    DIST.mkdir(exist_ok=True)
    archive = DIST / 'glp1-value-lab-workbuddy-skill-v0.3.zip'
    with ZipFile(archive, 'w', ZIP_DEFLATED) as z:
        for rel, f in files: z.write(f, rel)
        z.writestr('MANIFEST.json', json.dumps(manifest, ensure_ascii=False, indent=2))
    with ZipFile(archive) as z:
        assert z.testzip() is None and 'SKILL.md' in z.namelist()
        assert not any(n.startswith('/') or '..' in Path(n).parts for n in z.namelist())
    manifest['archive'] = {'path': archive.name, 'bytes': archive.stat().st_size, 'sha256': sha(archive)}
    (DIST / 'manifest-v0.3.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    lines = ['# GLP-1 Value Lab · 交付清单（v0.3）', '', '最后更新：2026-11-29（历史 v0.2 包保留于同目录不覆盖）', '',
             '[WorkBuddy技能包 v0.3](' + archive.name + ')', '',
             f"ZIP：{archive.stat().st_size:,}字节；SHA-256：{sha(archive)}。", '',
             'ZIP顶层含SKILL.md；标准库计算，不含个人资料、会议原文、内部资源、凭证、付费数据和字体文件。客户端导入未测试，当前公司策略限制未绕过。', '',
             '| 包内文件 | 字节 | SHA-256 |', '|---|---:|---|']
    lines += [f"| {x['path']} | {x['bytes']} | {x['sha256']} |" for x in manifest['files']]
    lines += ['', 'MANIFEST.json为包内内容摘要；完整manifest-v0.3.json含最终ZIP摘要。样例与所有限定说明随包交付。']
    (DIST / '交付清单-v0.3.md').write_text('\n'.join(lines), encoding='utf-8')
    print(json.dumps({'archive': str(archive), 'bytes': archive.stat().st_size, 'sha256': sha(archive), 'files': len(files)}, ensure_ascii=False))


if __name__ == '__main__': build()
