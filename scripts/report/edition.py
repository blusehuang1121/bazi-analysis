"""生成独立写作请求，校验批次、命盘事实与文风。"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import sleep

from . import TITLES, core
from .layout import fields, outline

ROOT = Path(__file__).resolve().parents[2]
PROMPTS = ROOT / 'prompts' / 'report'
FORMAT = 1
GANS, ZHIS = ''.join(core.GAN10), ''.join(core.ZHI12)
GODS = '|'.join(core.SS_GROUP)
GOD_RE = re.compile(rf'([{GANS}])([{core.WX_ORDER}])?(?:为|是|属|乃|的)?({GODS})')
YEAR_RE = re.compile(rf'(?<!\d)(\d{{4}})年?[（(]?([{GANS}][{ZHIS}])')
MODULE_NAMES = {t.removesuffix('分析报告'): k for k, t in TITLES.items()}
MODULE_NAMES.update({'婚姻': 'marriage', **{k: k for k in TITLES}})


class Invalid(ValueError):
    pass


def modules(raw):
    if not raw or raw in ('全部', 'all'):
        return list(TITLES)
    names = re.split(r'[,，、\s]+', raw.strip())
    if any(n not in MODULE_NAMES for n in names):
        raise Invalid('专题可选整体、大运、事业、学业、姻缘、财运，多个用逗号分隔')
    return list(dict.fromkeys(MODULE_NAMES[n] for n in names))


def _unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise Invalid(f'JSON 出现重复键 {k}')
        obj[k] = v
    return obj


def parse(s):
    try:
        return json.loads(s, object_pairs_hook=_unique)
    except json.JSONDecodeError as e:
        raise Invalid(f'JSON 在第 {e.lineno} 行第 {e.colno} 列格式有误，{e.msg}') from e


def load(path):
    try:
        return parse(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError) as e:
        raise Invalid(f'无法读取 {path}，{e}') from e


def replace_file(source, dest):
    """在 Windows 索引或扫描短暂占用文件时保留旧稿，稍后再尝试原子替换。"""
    for delay in (.04, .08, .16, .32, .64):
        try:
            source.replace(dest)
            return
        except PermissionError as exc:
            if getattr(exc, 'winerror', None) not in (5, 32, 33):
                raise
            sleep(delay)
    source.replace(dest)


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(data, ensure_ascii=False, indent=2) + '\n'
    with NamedTemporaryFile(mode='w', encoding='utf8', dir=path.parent, suffix='.tmp', delete=False) as file:
        file.write(content)
    tmp = Path(file.name)
    try:
        replace_file(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def digest(obj):
    encoded = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf8')
    return hashlib.sha256(encoded).hexdigest()[:20]


def request(key, f):
    instructions = '\n\n'.join((PROMPTS / (topic + '.md')).read_text(encoding='utf8').strip()
                               for topic in ('system', key))
    structure = [{'章': c.title, '副题': c.note, '栏目': [b.brief() for b in c.blocks]}
                 for c in outline(key, f)]
    payload = {'篇名': TITLES[key], '命盘': f, '章节': structure}
    token = digest([FORMAT, instructions, payload])
    body = json.dumps({'_chart': token, **payload}, ensure_ascii=False, separators=(',', ':'))
    return token, [{'role': 'system', 'content': instructions}, {'role': 'user', 'content': body}]


def prepare(folder, f, keys):
    folder = Path(folder)
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise Invalid(f'{folder} 已有内容，为避免串盘，请选空目录或继续使用 check、render')
    if not keys or any(k not in TITLES for k in keys):
        raise Invalid('至少选择一个有效专题')
    jobs = {k: request(k, f) for k in keys}
    (folder / 'replies').mkdir(parents=True, exist_ok=True)
    save(folder / 'facts.json', f)
    for key, (_, messages) in jobs.items():
        save(folder / 'requests' / (key + '.json'), messages)
    manifest = {'version': FORMAT, 'facts_id': digest(f),
                'jobs': {key: token for key, (token, _) in jobs.items()}}
    save(folder / 'manifest.json', manifest)
    return manifest


def open_book(folder):
    folder = Path(folder)
    m, f = load(folder / 'manifest.json'), load(folder / 'facts.json')
    if not isinstance(m, dict) or m.get('version') != FORMAT or digest(f) != m.get('facts_id'):
        raise Invalid('批次版本或命盘指纹不一致，请从原排盘重新准备')
    if not isinstance(m.get('jobs'), dict) or not m['jobs'] or not set(m['jobs']) <= set(TITLES):
        raise Invalid('批次的专题清单已损坏')
    for key, fingerprint in m['jobs'].items():
        token, expected = request(key, f)
        if token != fingerprint or load(folder / 'requests' / (key + '.json')) != expected:
            raise Invalid(f'{TITLES[key]}的提示词、事实或版式有变动，请另建批次')
    return m, f


def _check_facts(key, f, body, errors):
    text = re.sub(r'[【】 \t]', '', body)
    day = f['日主'][0]
    by_gan = core.SST_TABLE[day]
    pairs = set(GOD_RE.findall(text))
    for god, gan, wx in re.findall(rf'({GODS})(?:为|是)?([{GANS}])([{core.WX_ORDER}])', text):
        pairs.add((gan, wx, god))
    for gan, wx, god in sorted(pairs):
        if by_gan[gan] != god or (wx and wx != core.WX_MAP[gan]):
            errors.append(f'十神不符，{gan}{wx}{god} 应核为 {gan}{core.WX_MAP[gan]}{by_gan[gan]}')
    for gan in set(re.findall(rf'日主(?:为|是)?([{GANS}])(?:[木火土金水]|日元)', text)):
        if gan != day:
            errors.append(f'日主应为{f["日主"]}')
    for god, star in f['十神分布'].items():
        name = rf'(?:{star["干"]}{god}|{god}(?:{star["干"]})?)'
        if not star['透'] and re.search(rf'原局(?:中)?{name}(?:透干|透出|明透)', text):
            errors.append(f'原局{god}没有透干')
    for pos, info in f['四柱'].items():
        for gz in set(re.findall(rf'{pos}(?:为|是)?([{GANS}][{ZHIS}])', text)):
            if gz != info['干支'] and gz in core.JIAZI:
                errors.append(f'{pos}应为{info["干支"]}')
    for z, gan in re.findall(rf'([{ZHIS}])中(?:本气为|藏有|藏|所藏)([{GANS}])', text):
        if gan not in core.ZHI_CANGGAN[z]:
            errors.append(f'{z}中不藏{gan}')
    for z, god in re.findall(rf'([{ZHIS}])(?:[木火土金水])?本气(?:为|是)?({GODS})', text):
        if god != by_gan[core.ZHI_CANGGAN[z][0]]:
            errors.append(f'{z}本气十神应为{by_gan[core.ZHI_CANGGAN[z][0]]}')
    for year, gz in set(YEAR_RE.findall(text)):
        if core.year_ganzhi(int(year)) != gz:
            errors.append(f'{year}年干支应为{core.year_ganzhi(int(year))}')
    for g in set(re.findall(rf'(?:当前(?:正)?行|当前(?:的)?大运(?:是|为)?)([{GANS}][{ZHIS}])', text)):
        if not any(d['位置'] == '当前' and d['干支'] == g for d in f['十步大运']):
            errors.append(f'{g}并非查询时的当前大运')
    balance = f['扶抑调候候选']
    if balance['扶抑'] in ('身强', '身弱'):
        other = '身弱' if balance['扶抑'] == '身强' else '身强'
        if re.search(rf'(?:本造|本局|此造|此命|日主|您)(?:为|属|属于|是)?{other}', text):
            errors.append('强弱判断与全篇共用判断矛盾')
    if key == 'marriage':
        if ('男命' if f['性别'] == '女' else '女命') in text:
            errors.append('姻缘篇性别与本盘不符')
        for z in set(re.findall(rf'夫妻宫(?:为|在|是)(?:日支)?([{ZHIS}])', text)):
            if z != f['姻缘']['夫妻宫']:
                errors.append(f'夫妻宫应为{f["姻缘"]["夫妻宫"]}')
    if key in ('overall', 'wealth'):
        finance = f['财星与财库']
        for claimed in re.findall(r'财星(?:五行)?(?:属|为|是)([木火土金水])', text):
            if claimed != finance['财星五行']:
                errors.append('财星五行应为' + finance['财星五行'])
        for claimed in re.findall(rf'财库(?:为|是|在)([{ZHIS}])', text):
            if claimed != finance['财库']:
                errors.append('财库应为' + finance['财库'])
        if not finance['原局有财库'] and re.search('日(?:主|支)?(?:自)?坐财库|原局自带财库', text):
            errors.append('原局没有财库')
    if key == 'dayun' and re.search(r'[您你]', text):
        errors.append('大运篇改用直述，不用第二人称')
    if re.search(r'稳赚|包赚|必定破产|必然离婚|保证收益|必患|必死|百分之百|【[稳分待]】|待填写|占位符|提示词', body):
        errors.append('含绝对断言、占位符或非正文标记')


def _audit_field(key, f, b, items, errors):
    value = '\n'.join(items).replace('【', '').replace('】', '')
    if b.key in ('favor', 'avoid_line'):
        want = f['扶抑调候候选']['喜用' if b.key == 'favor' else '忌']
        first = re.split('[忌。]', value)[0]
        if set(re.findall('[木火土金水]', first)) != set(want):
            errors.append(f'{b.key} 与共用喜忌不符')
    if b.key.startswith(('cycle', 'time')):
        gz = re.search(rf'，([{GANS}][{ZHIS}])', b.title)[1]
        if gz not in value:
            errors.append(f'{b.key} 须点明本运{gz}')
        if re.search('(?:正财[、与]?偏财|偏财[、与]?正财|正偏财)(?:双透|齐透)', value) and not f['财星与财库']['财透']:
            errors.append(f'{b.key} 核对运干与运支藏财，不可合称双透')
        row = next(d for d in f['十步大运'] if d['干支'] == gz)
        for lo, hi in re.findall(r'(\d{1,3})岁?(?:至|到|—|-)(\d{1,3})岁', value):
            if [int(lo), int(hi)] != row['虚岁']:
                errors.append(f'{b.key} 虚岁应与栏目所示的{gz}大运一致')
    if key == 'marriage' and b.key == 'animals':
        m = f['姻缘']
        missing = [z for z in [m['六合'], *m['三合另两支']] if z[1] not in value]
        if missing:
            errors.append('生肖匹配缺少' + '、'.join(missing))
    if key == 'wealth' and b.key == 'dates':
        rows = f['流年及财运候选']
        by_year = {r['年'] for r in rows if r['避险依据']}
        for num in re.findall(r'(?<!\d)(\d{4})(?!\d)', value):
            if int(num) not in by_year:
                errors.append(f'{num}年未见对应避险依据，核对关键避险时机')
        for lo, hi in re.findall(r'(\d{4})年?(?:至|到|—|-)(\d{4})', value):
            if int(hi) - int(lo) not in range(10) or not set(range(int(lo), int(hi) + 1)) <= by_year:
                errors.append(f'避险区间 {lo} 至 {hi} 含无对应依据的年份')
    if b.style == 'tags' and (len(set(items)) < len(items) or any(len(t) > 24 for t in items)):
        errors.append(f'{b.key} 只列不同的行业短语')


def check(key, f, token, obj):
    """硬错误阻止出稿，字数与称谓等风格偏离列入核对文件。"""
    blocks = fields(outline(key, f))
    keys = {b.key for b in blocks}
    if not isinstance(obj, dict) or obj.get('_chart') != token:
        raise Invalid(f'{TITLES[key]} 缺少或错用了 _chart 标识')
    missing, extra = keys - set(obj), set(obj) - keys - {'_chart'}
    if missing or extra:
        raise Invalid(f'{TITLES[key]} 缺少 {sorted(missing)}，多出 {sorted(extra)}')
    errors, notes, all_text, seen = [], [], [], set()
    for b in blocks:
        value = obj[b.key]
        items = [value] if b.count == 1 else value
        if not isinstance(items, list) or len(items) != b.count or any(
                not isinstance(t, str) or not t.strip() for t in items):
            errors.append(f'{b.key} 应有 {b.count} 项非空文字')
            continue
        for t in items:
            if (re.search(r'[\x00-\x1f]|^\s*(?:[-•#*>]|\d+[.、])|</?\w|\x60{3}|\*\*|[，。]{2}', t)
                    or re.search('[【】]', re.sub('【[^【】]+】', '', t)) or t != t.strip()):
                errors.append(f'{b.key} 含多余排版、未闭合括号或首尾空白')
            if t in seen and len(t) >= 5:
                errors.append(f'{b.key} 出现重复段落或清单项')
            seen.add(t)
            if b.style not in ('line', 'tags'):
                if len(t) < b.size * .38 or len(t) > b.size * 2:
                    errors.append(f'{b.key} 篇幅异常，{len(t)}字，目标约{b.size}字')
                elif not b.size * .72 <= len(t) <= b.size * 1.35:
                    notes.append(f'{b.key} 为{len(t)}字，约定{b.size}字')
            all_text.append(t)
        _audit_field(key, f, b, items, errors)
    text = '\n'.join(all_text)
    _check_facts(key, f, text, errors)
    if errors:
        raise Invalid(TITLES[key] + '，' + '。'.join(dict.fromkeys(errors)))
    actual = sum(map(len, all_text))
    target = sum(b.size * b.count for b in blocks)
    if not .85 <= actual / target <= 1.15:
        notes.append(f'全文约定{target}字，当前{actual}字')
    density = text.count('【') * 100 / max(1, actual)
    lo, hi = {'overall': (.9, 2.6), 'dayun': (.3, 1.7), 'career': (1.2, 3.1),
              'study': (1, 3), 'marriage': (1, 3), 'wealth': (.04, .35)}[key]
    if not lo <= density <= hi:
        notes.append('术语括注疏密偏离原件')
    if key == 'wealth':
        expected = {str(row['年']) for row in f['流年及财运候选'] if row['避险依据']}
        mentioned = set(re.findall(r'\d{4}', obj['dates']))
        for start, end in re.findall(r'(\d{4})年?(?:至|到|—|-)(\d{4})', obj['dates']):
            mentioned.update(str(n) for n in range(int(start), int(end) + 1))
        if expected - mentioned:
            notes.append('可复核未写入避险段的年份 ' + '、'.join(sorted(expected - mentioned)))
    return {'章': len(outline(key, f)), '栏目': len(blocks), '段及条目': len(all_text),
            '正文字符': actual, '您': text.count('您'), '【': text.count('【'), '复核提示': notes}


def read_replies(folder, m, f):
    results, audit = {}, {}
    for key, token in m['jobs'].items():
        obj = load(Path(folder) / 'replies' / (key + '.json'))
        audit[key] = check(key, f, token, obj)
        results[key] = obj
    return results, audit
