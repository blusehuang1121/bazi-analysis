"""按清单打包，排除个人档案、报告和样本。"""

from __future__ import annotations

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

BASE = Path(__file__).resolve().parents[1]
SOURCES = ['__init__', '__main__', 'claims', 'edition', 'facts', 'icons', 'layout', 'publish']
PROMPTS = ['system', 'overall', 'dayun', 'career', 'study', 'marriage', 'wealth']
FILES = ['LICENSE', 'requirements.txt', 'SKILL.md', 'templates/report.css', 'references/report.md']
FILES += ['scripts/bazi_core.py', 'scripts/render_pdf.py']
FILES += [f'scripts/report/{name}.py' for name in SOURCES] + [f'prompts/report/{name}.md' for name in PROMPTS]


def pack(target):
    target = Path(target)
    target.parent.mkdir(exist_ok=True, parents=True)
    tmp = target.with_suffix('.tmp')
    with ZipFile(tmp, 'w', compression=ZIP_DEFLATED) as bundle:
        for name in FILES:
            bundle.write(BASE / name, 'bazi-analysis/' + name)
    tmp.replace(target)
    return target


if __name__ == '__main__':
    print(pack(BASE / 'output/bazi-analysis.skill'))
