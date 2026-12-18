"""生成独立写作请求，校验批次、命盘事实与文风。"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import sleep

from . import TITLES, claims, core, facts
from .layout import fields, outline

ROOT = Path(__file__).resolve().parents[2]
PROMPTS = ROOT / 'prompts' / 'report'
FORMAT = 1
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


def _check_facts(key, f, body, errors, notes=None):
    text = claims.normalize(body)
    claims.check_identities(text, f['日主'][0], errors)
    claims.check_pillars(text, f, errors)
    claims.check_storage(text, f, errors)
    claims.check_timing(text, f, errors)
    claims.check_wealth(text, f, errors)
    if notes is not None:
        notes.extend(claims.preference_notes(text, f))
    if key == 'marriage':
        claims.check_marriage(text, f, errors)
    if key == 'dayun' and re.search(r'[您你]', text):
        errors.append('大运篇改用直述，不用第二人称')
    if re.search(r'【[稳分待]】|待填写|占位符|提示词', body) or claims.promises(text):
        errors.append('含绝对断言、占位符或非正文标记')


_DASH = r'(?:至|到|—+|–|-|~|～)'
_AGES = re.compile(rf'(?<!\d)(\d{{1,3}})岁?{_DASH}(\d{{1,3}})岁')
_YEARS = re.compile(rf'(?<!\d)(\d{{4}})(?:年?{claims.GZ})?年?{_DASH}(\d{{4}})(?!\d)')
_ANIMAL = re.compile(rf'([{claims.ZHIS}])([{facts.ANIMALS}])')


def _risk_years(f, value, errors):
    expected = {row['年'] for row in f['流年及财运候选'] if row['避险依据']}
    mentioned = {int(n) for n in re.findall(r'(?<!\d)(\d{4})(?!\d)', value)}
    for year in sorted(mentioned - expected):
        errors.append(f'{year}年未见对应避险依据，核对关键避险时机')
    for lo, hi in _YEARS.findall(value):
        start, end = int(lo), int(hi)
        if end - start not in range(10):
            errors.append(f'避险区间 {lo} 至 {hi} 顺序或跨度不符')
            continue
        span = set(range(start, end + 1))
        if span - expected:
            missing = '、'.join(map(str, sorted(span - expected)))
            errors.append(f'避险区间 {lo} 至 {hi} 中的 {missing} 年没有对应依据')
        mentioned.update(span)
    return sorted(expected - mentioned)


def _check_choices(f, name, value, errors):
    expected = f['扶抑调候候选']
    parts = {}
    if name == 'favor':
        # 事业篇可在同一行列喜忌，财运篇则分两栏。
        favor, separator, avoid = value.partition('忌')
        parts['喜用'] = favor
        if separator:
            parts['忌'] = avoid
    else:
        parts['忌'] = value
    for kind, part in parts.items():
        if set(re.findall('[木火土金水]', part)) != set(expected[kind]):
            errors.append(f'{name} 与共用喜忌不符，{kind}应为' + '、'.join(expected[kind]))


def _audit_field(key, f, b, items, errors, notes=None):
    value = claims.normalize('\n'.join(items))
    if b.key in ('favor', 'avoid_line'):
        _check_choices(f, b.key, value, errors)
    period = re.fullmatch(r'(cycle|time|gain|care)(\d+)', b.key)
    if period:
        rows = f['十步大运']
        if period[1] != 'cycle':
            rows = [r for r in rows if r['位置'] != '已过']
        row = rows[int(period[2]) - 1]
        gz = row['干支']
        if period[1] in ('cycle', 'time') and gz not in value:
            errors.append(f'{b.key} 须点明本运{gz}')
        issues = []
        claims.check_cycle(value, f, row, issues)
        errors.extend(f'{b.key} {issue}' for issue in issues)
        start, end = row['虚岁']
        for match in _AGES.finditer(value):
            lo, hi = map(int, match.groups())
            # 整运年龄必须准确，运内还可单独提一段较短的时期。
            full = (re.match(rf'(?:行|走|为|是){gz}大?运', value[match.end():]) or
                    re.search(rf'{gz}大?运[，,]?(?:年龄|虚岁|为期|自|从)$', value[:match.start()]))
            if not start <= lo <= hi <= end or (full and [lo, hi] != row['虚岁']):
                errors.append(f'{b.key} 虚岁应与栏目所示的{gz}大运一致')
    if key == 'marriage' and b.key == 'animals':
        m = f['姻缘']
        names = value.replace('驿马', '')
        missing = [z for z in [m['六合'], *m['三合另两支']] if z[1] not in names]
        if missing:
            errors.append('生肖匹配缺少' + '、'.join(missing))
        for z, animal in _ANIMAL.findall(names):
            expected = facts.ANIMALS[core.ZHI12.index(z)]
            if animal != expected:
                errors.append(f'{z}对应生肖{expected}')
    if key == 'wealth' and b.key == 'dates':
        missing = _risk_years(f, value, errors)
        if missing and notes is not None:
            notes.append('可复核未写入避险段的年份 ' + '、'.join(map(str, missing)))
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
        for index, t in enumerate(items, 1):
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
            issues, reminders = [], []
            _check_facts(key, f, t, issues, reminders)
            where = b.key if b.count == 1 else f'{b.key} 第{index}项'
            errors.extend(f'{where} {issue}' for issue in issues)
            notes.extend(f'{where} {reminder}' for reminder in reminders)
            all_text.append(t)
        _audit_field(key, f, b, items, errors, notes)
    text = '\n'.join(all_text)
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
    return {'章': len(outline(key, f)), '栏目': len(blocks), '段及条目': len(all_text),
            '正文字符': actual, '您': text.count('您'), '【': text.count('【'), '复核提示': notes}


def read_replies(folder, m, f):
    results, audit = {}, {}
    for key, token in m['jobs'].items():
        obj = load(Path(folder) / 'replies' / (key + '.json'))
        audit[key] = check(key, f, token, obj)
        results[key] = obj
    return results, audit
