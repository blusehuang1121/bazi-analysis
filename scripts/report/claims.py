"""抽取成稿中明确写出的命盘判断。限定句式，不把邻近的每个天干都当成十神的主语。"""

from __future__ import annotations

import re

from . import core

GANS = ''.join(core.GAN10)
ZHIS = ''.join(core.ZHI12)
WX = core.WX_ORDER
GOD = '(?:' + '|'.join(core.SS_GROUP) + ')'
STEM = rf'(?:(?<!自)[{GANS}][{WX}]?)'
GZ = rf'[{GANS}][{ZHIS}]'
DAY = r'(?:日主|日元|日干)'
IS = r'(?:即为|正是|就是|乃是|属于|作为|为|是|乃|属|即|系|作)'
NEG = r'(?:并非|并不是|不是|非|不为|不属)'
VERB = rf'(?P<verb>{NEG}|{IS})'
SUBJECT = rf'(?P<stem>{STEM})'
OWNER = rf'(?P<owner>{STEM})'
LABEL = rf'(?P<god>{GOD})'
PASSIVE = r'(?:所|生扶|克制|合住)'

# 从左至右，长句优先。一个十神名只绑定一次。
# “甲木是丁火的正印”中的丁火是参照，“丁火的正印”单独出现不构成等式。
_IDENTITIES = [
    re.compile(rf'{SUBJECT}[，,]?{VERB}{OWNER}{DAY}?(?:所[喜忌用需])?[的之]?{LABEL}(?!{PASSIVE})'),
    re.compile(rf'{OWNER}(?:{DAY}[的之]?|[的之]){LABEL}(?:[，,]?{VERB})?{SUBJECT}'),
    re.compile(rf'{OWNER}{DAY}?(?:以|见){SUBJECT}{VERB}{LABEL}'),
    re.compile(rf'{SUBJECT}[，,]?{VERB}(?:{DAY}[之的]?|其)?{LABEL}'),
    re.compile(rf'{SUBJECT}{LABEL}'),
    re.compile(rf'{LABEL}{VERB}?{SUBJECT}'),
]
_START = re.compile(rf'[{GANS}]|{GOD}')
_PREDICATE = re.compile(rf'(?:{DAY})?(?:[所的之]|喜用|喜神|忌神|用神)')


def normalize(body):
    # 括注和排版空白不改变句意，保留标点、换行，避免跨段凑出一条判断。
    return re.sub(r'[【】（）() \t\u3000]', '', body)


def identities(text):
    """依次返回被描述的天干、参照日干、十神、是否否定和原短语。"""
    end = 0
    for token in _START.finditer(text):
        if token.start() < end:
            continue
        for pattern in _IDENTITIES:
            match = pattern.match(text, token.start())
            if not match:
                continue
            stem, god = match.group('stem', 'god')
            verb = match.groupdict().get('verb')
            if match.start('god') < match.start('stem'):
                # “偏印为丁火所喜”不曾断定偏印是丁火。“正财为庚金”仍须核验。
                if verb and _PREDICATE.match(text, match.end()):
                    continue
                if len(stem) == 1:
                    if text[match.end():match.end() + 1] in core.ZHI12:
                        continue  # 如“正财为甲子年所引动”，甲子表示年份
                    if text.startswith(('辛苦', '辛劳', '丁点', '己任', '己用', '己身'), match.start('stem')):
                        continue
            end = match.end()
            owner = match.groupdict().get('owner')
            yield stem, owner, god, bool(verb and re.fullmatch(NEG, verb)), match[0]
            break


def check_identities(text, day, errors):
    for stem, owner, god, negative, phrase in identities(text):
        ref = owner[0] if owner else day
        gan = stem[0]
        expected = core.SST_TABLE[ref][gan]
        if owner and len(owner) == 2 and owner[1] != core.WX_MAP[ref]:
            errors.append(f'“{phrase}”中{ref}属{core.WX_MAP[ref]}')
        wrong = god == expected if negative else god != expected
        if wrong or (len(stem) == 2 and stem[1] != core.WX_MAP[gan]):
            errors.append(f'十神不符，“{phrase}”以{ref}{core.WX_MAP[ref]}为日主应核为{gan}{core.WX_MAP[gan]}{expected}')


# 仅在明确的柱位、藏干和透干语境中解读单字，避免把“自己”“未见”等日常用语当作干支。
_TERM = rf'(?:{STEM}{GOD}?|{GOD}{STEM}?)'
_POSITION = r'(?:[年月日时]支)'
_BRANCH = rf'(?:[{ZHIS}][{WX}]?|{_POSITION})'
_LAYER = r'(?:本气|主气|中气|余气)'
_CHART = r'(?:原局|原命局|原盘|命局|四柱)'
# “日主为乙木偏印所生”说明生扶关系，“日主为丁火”才是在指定日主。
_ASSIGN = rf'(?!为{STEM}{GOD}?{PASSIVE}){IS}?'
_PILLAR = re.compile(rf'([年月日时]柱){IS}?({GZ})')
_DAY_BEFORE = re.compile(rf'{DAY}{_ASSIGN}([{GANS}][{WX}]|[{GANS}](?=[，。；、\n]|$|日元|日主))')
_DAY_AFTER = re.compile(rf'([{GANS}][{WX}]){IS}?{DAY}(?![所的之]|[喜忌]神|喜用|带来|增添|提供|{GOD})')
_STEM_AT = re.compile(rf'([年月日时])干{_ASSIGN}(?!己所|己用|辛苦|辛劳)({_TERM})')
_BRANCH_AT = re.compile(rf'([年月日时])支{IS}?([{ZHIS}][{WX}]?)')
_STORAGE = re.compile(rf'({_CHART}|{_BRANCH})(?:之中|中|内)?(?:亦|又|尚|另|还|所)?'
                      r'(并未|未|不)?藏(?:有|着|干为|干是|干有|干|为)?(?:一位)?')
_HIDDEN_ITEM = re.compile(rf'(?:、|和|与|及|以及)?({_TERM})')
_LAYER_FIRST = re.compile(rf'({_BRANCH})(?:中|内|之)?[，,]?({_LAYER})(?:也|亦)?{IS}?({_TERM})')
_LAYER_LAST = re.compile(rf'({_BRANCH})(?:中|内)?以({_TERM})为({_LAYER})')
_BRANCH_LABEL = re.compile(rf'([{ZHIS}][{WX}])(?:为|是)?({GOD})(?!所)')
_EXPOSED = re.compile(rf'{_CHART}(?:中)?({_TERM})'
                      r'(并未|没有|未曾|不曾|未|不)?(?:透干|透出|明透|透于天干|透在天干)')
_ADVERB = re.compile('未(?:必|曾|见|能|知|受|有|可|出现|形成|显|被|定|得|透|入|遇|逢|藏|来)|子女|子孙|午后|辰时')


def _stem(term, f):
    if term[0] in GANS:
        return term[0]
    return f['十神分布'][term[:2]]['干'][0]


def _wrong_element(term, char):
    return len(term) > 1 and term[1] in WX and term[1] != core.WX_MAP[char]


_PREFERENCE = re.compile(rf'({_TERM})(?:为|是|属)(?:({STEM}){DAY}?|{DAY}|本局|命局|命中)'
                         r'(?:的|之)?(?:所([喜忌])|([喜忌])(?:用)?神)')


def preference_notes(text, f):
    """喜忌取决于本盘和取用前提。与全篇方向相反时提示复核，不改判十神。"""
    direction = f['扶抑调候候选']
    for match in _PREFERENCE.finditer(text):
        term, owner, attitude, kind = match.groups()
        if owner and not f['日主'].startswith(owner):
            continue
        wx = core.WX_MAP[_stem(term, f)]
        if ((attitude or kind) == '喜') != (wx in direction['喜用']):
            yield f'“{match[0]}”宜复核，本盘按{direction["取用前提"]}取喜用' + '、'.join(direction['喜用'])


def _branch(term, f):
    if term.endswith('支'):
        return f['四柱'][term[0] + '柱']['干支'][1]
    return term[0]


def check_pillars(text, f, errors):
    for pattern in (_DAY_BEFORE, _DAY_AFTER):
        for term in pattern.findall(text):
            if not f['日主'].startswith(term):
                errors.append(f'“{term}”与日主不符，日主应为{f["日主"]}')
    for pos, gz in _PILLAR.findall(text):
        actual = f['四柱'][pos]['干支']
        if gz != actual:
            errors.append(f'{pos}应为{actual}，不是{gz}')
    for pos, term in _STEM_AT.findall(text):
        actual = f['四柱'][pos + '柱']['干支'][0]
        if _stem(term, f) != actual or _wrong_element(term, actual):
            errors.append(f'{pos}干应为{actual}{core.WX_MAP[actual]}')
    for match in _BRANCH_AT.finditer(text):
        pos, term = match.groups()
        if _ADVERB.match(text, match.start(2)):
            continue
        actual = f['四柱'][pos + '柱']['干支'][1]
        if not (actual + core.WX_MAP[actual]).startswith(term):
            errors.append(f'{pos}支应为{actual}{core.WX_MAP[actual]}')


def check_storage(text, f, errors):
    for match in _STORAGE.finditer(text):
        natal = re.fullmatch(_CHART, match[1])
        z = None if natal else _branch(match[1], f)
        # 日支恰为未时，“日支未藏丁”中的未也可以是支名。否定应写“未中不藏”。
        if z == '未' and match[1].endswith('支') and match[2] == '未':
            continue
        hidden = ([s['干'][0] for s in f['十神分布'].values() if s['藏']]
                  if natal else core.ZHI_CANGGAN[z])
        start = match.end()
        while item := _HIDDEN_ITEM.match(text, start):
            g = _stem(item[1], f)
            if bool(match[2]) == (g in hidden) or _wrong_element(item[1], g):
                if natal:
                    state = '藏有' if g in hidden else '未藏'
                    errors.append(f'原局{state}{g}{core.WX_MAP[g]}')
                else:
                    errors.append(f'“{text[match.start():item.end()]}”有误，{z}中藏' +
                                  '、'.join(h + core.WX_MAP[h] for h in hidden))
            start = item.end()
    layers = _LAYER_FIRST.findall(text)
    layers.extend((z, layer, term) for z, term, layer in _LAYER_LAST.findall(text))
    # “申金正财”以申中本气庚为准。“申中壬水正官”则是单独讲藏干，不等于本气。
    layers.extend((z, '本气', god) for z, god in _BRANCH_LABEL.findall(text))
    for branch, layer, term in layers:
        z = _branch(branch, f)
        if _wrong_element(branch, z):
            errors.append(f'{branch}应为{z}{core.WX_MAP[z]}')
        index = core.QI_LAYERS.index('本气' if layer == '主气' else layer)
        hidden = core.ZHI_CANGGAN[z]
        if index >= len(hidden):
            errors.append(f'{z}中无{layer}')
        elif _stem(term, f) != hidden[index] or _wrong_element(term, hidden[index]):
            g = hidden[index]
            god = core.SST_TABLE[f['日主'][0]][g]
            errors.append(f'{z}中{layer}应为{g}{core.WX_MAP[g]}{god}')
    for term, negative in _EXPOSED.findall(text):
        g = _stem(term, f)
        god = core.SST_TABLE[f['日主'][0]][g]
        visible = f['十神分布'][god]['透']
        if bool(visible) == bool(negative):
            state = '透于' + '、'.join(visible) if visible else '没有透干'
            errors.append(f'原局{g}{core.WX_MAP[g]}{god}{state}')


# 年干支和交运干支是两套时间基准。“某年某运交接”不能解成当年干支。
_YEAR_FIRST = re.compile(rf'(?<!\d)(\d{{4}})年?(?:流年|岁次)?({GZ})(?!大?运|[月日时])')
_YEAR_LAST = re.compile(rf'({GZ})年?(\d{{4}})(?!\d)')
_NOW = r'(?:当前|现在|目前|眼下|正在|现正)'
_CURRENT = re.compile(rf'(?:{_NOW}(?:的?大运|正?行|正?走|正在行|正行于)|现行(?:大运)?){IS}?({GZ})(?![年月日时])')
_NAMED_CYCLE = re.compile(rf'{_NOW}(?:正?处于|在|是|为)?({GZ})大?运')
_FLOW_TOP = re.compile(rf'({GZ})(大?运|年)[，,]?({GOD})(?:透干|明透|透出)')
_STRENGTH = re.compile(rf'(?:本造|本局|此造|此命|原局|日主|您)(?:[{GANS}][{WX}])?{IS}?'
                       r'(身强|身旺|身弱|身偏强|身偏弱|偏强|偏弱)(?!身[强弱]|时|者|则|与身|或身)')


def check_timing(text, f, errors):
    years = set(_YEAR_FIRST.findall(text))
    years.update((y, gz) for gz, y in _YEAR_LAST.findall(text))
    for year, gz in sorted(years):
        expected = core.year_ganzhi(int(year))
        if gz != expected:
            errors.append(f'{year}年干支应为{expected}')
    for gz, period, god in _FLOW_TOP.findall(text):
        expected = core.SST_TABLE[f['日主'][0]][gz[0]]
        if god != expected:
            errors.append(f'{gz}{period}透出的是{gz[0]}{core.WX_MAP[gz[0]]}{expected}')
    for gz in sorted(set(_CURRENT.findall(text) + _NAMED_CYCLE.findall(text))):
        current = next((d['干支'] for d in f['十步大运'] if d['位置'] == '当前'), None)
        if gz != current:
            expected = f'当前大运为{current}' if current else '查询时尚未起运或已过十步大运'
            errors.append(f'{gz}并非查询时的当前大运，{expected}')
    balance = f['扶抑调候候选']['扶抑']
    if balance in ('身强', '身弱'):
        for claim in _STRENGTH.findall(text):
            if claim.endswith('弱') != (balance == '身弱'):
                errors.append(f'“{claim}”与本盘{balance}判断矛盾')


_WEALTH = re.compile(rf'财星(?:五行)?{IS}(?:[{GANS}])?([{WX}])(?!所|之|的)')
_WEALTH_FIRST = re.compile(rf'以(?:[{GANS}])?([{WX}])为财(?:星|[，。；、\n]|$)')
_VAULT = re.compile(rf'财库(?:为|是|在|位于)(?!未来|未曾)([{ZHIS}])(?!大?运|年|月|所)')
_VAULT_IN_CHART = re.compile(r'(?:原局|命局|四柱)(?:中)?(自带|带有|已有|有|无|没有|不带|不见)财库')
_SEATED = re.compile(r'日(?:主|支)?(?:自)?(不|并非)?坐(?:在)?财库')
_BOTH = re.compile(r'(?:正财[、与]?偏财|偏财[、与]?正财|正偏财)(?:双透|齐透|皆透|同透)')
_NATAL = re.compile(rf'{_CHART}(?:中)?$')
_DENIAL = re.compile(r'(?:并非|不是|不算|未见|不能说|难称|不曾|没有)$')
_YEAR_STEM = re.compile(rf'(?<!\d)(\d{{4}})年?(?:{GZ})?年?|([{GANS}])[{ZHIS}]?年')


def _false_double_wealth(text, f, row):
    """只合并同一时点的天干。运支藏财和不同年份的岁干不能凑成双透。"""
    visible = set(f['财星与财库']['财透'])
    gods = core.SST_TABLE[f['日主'][0]]
    visible.add(gods[row['干支'][0]])
    required = {'正财', '偏财'}
    if required <= visible:
        return False
    for sentence in re.split('[。！？；\n]', text):
        for match in _BOTH.finditer(sentence):
            before = sentence[:match.start()]
            if _NATAL.search(before) or _DENIAL.search(before):
                continue  # 原局另由 check_wealth 核验
            years = _YEAR_STEM.findall(before)
            if not years:
                return True
            for year, gan in years:
                stem = core.year_ganzhi(int(year))[0] if year else gan
                if not required <= visible | {gods[stem]}:
                    return True
    return False


def check_wealth(text, f, errors):
    finance = f['财星与财库']
    for wx in sorted(set(_WEALTH.findall(text) + _WEALTH_FIRST.findall(text))):
        if wx != finance['财星五行']:
            errors.append('财星五行应为' + finance['财星五行'])
    for z in sorted(set(_VAULT.findall(text))):
        if z != finance['财库']:
            errors.append('财库应为' + finance['财库'])
    for verb in _VAULT_IN_CHART.findall(text):
        if (verb in ('无', '没有', '不带', '不见')) == finance['原局有财库']:
            errors.append('原局有财库' if finance['原局有财库'] else '原局没有财库')
    day_zhi = f['四柱']['日柱']['干支'][1]
    for match in _SEATED.finditer(text):
        if bool(match[1]) == (day_zhi == finance['财库']):
            errors.append(f'日支为{day_zhi}，财库为{finance["财库"]}，核对是否日坐财库')
    if len(finance['财透']) < 2:
        for m in _BOTH.finditer(text):
            natal = _NATAL.search(text[:m.start()])
            if natal and not _DENIAL.search(text[:natal.start()]):
                errors.append('原局正偏财没有双透')


_LUCK_GAN = re.compile(rf'(?<![前后])运干{_ASSIGN}({_TERM})')
_LUCK_ZHI = re.compile(rf'(?<![前后])运支{IS}?([{ZHIS}][{WX}]?)')
_LUCK_MAIN = re.compile(rf'(?<![前后])运支(?:的|之)?(?:本气|主气){IS}?({_TERM})')
_SITTING = re.compile(rf'({GOD})坐({GOD})')
_SAME = re.compile(rf'(?:干支|天干地支)(?:一气|同气)?(?:同|皆|均)?为({GOD})|({GOD})干支一气')


def check_cycle(text, f, row, errors):
    """核对大运卡的运干与运支本气。明确提及别柱、前后运或流年的组合另论。"""
    gz = row['干支']
    gan, zhi = gz
    main = core.ZHI_CANGGAN[zhi][0]
    gods = core.SST_TABLE[f['日主'][0]]
    expected = gods[gan], gods[main]
    if _false_double_wealth(text, f, row):
        errors.append('核对运干与运支藏财，不可合称双透')
    for pattern, char, label in ((_LUCK_GAN, gan, '运干'), (_LUCK_MAIN, main, '运支本气')):
        for term in pattern.findall(text):
            if _stem(term, f) != char or _wrong_element(term, char):
                errors.append(f'{gz}大运的{label}应为{char}{core.WX_MAP[char]}{gods[char]}')
    for m in _LUCK_ZHI.finditer(text):
        if not _ADVERB.match(text, m.start(1)) and not (zhi + core.WX_MAP[zhi]).startswith(m[1]):
            errors.append(f'{gz}大运的运支应为{zhi}{core.WX_MAP[zhi]}')
    for sentence in re.split('[。！？；\n]', text):
        if re.search(r'原局|[年月日时]柱|前运|后运|流年|[前后]一步|并非|不是', sentence):
            continue
        pairs = _SITTING.findall(sentence)
        pairs += [(a or b, a or b) for a, b in _SAME.findall(sentence)]
        if any(pair != expected for pair in pairs):
            errors.append(f'{gz}大运按运干与运支本气应为{expected[0]}坐{expected[1]}')


_PALACE = re.compile(rf'夫妻宫(?:为|在|是|位于)([年月日时]支)?([{ZHIS}]?)')
_SPOUSE = re.compile(r'(?:配偶星|夫星|妻星)(?:为|是|取)(正财|偏财|财星|正官|七杀|官杀)')


def check_marriage(text, f, errors):
    gender = f['性别']
    other = '男命' if gender == '女' else '女命'
    # 允许并列说明“男命取财，女命取官杀”，只拒绝把本盘的性别写反。
    if (other in text and gender + '命' not in text) or re.search(r'(?:本造|本盘|命主|您)(?:是|为|属)?' + other, text):
        errors.append('姻缘篇性别与本盘不符')
    expected = f['姻缘']['夫妻宫']
    for pos, z in _PALACE.findall(text):
        if (pos and pos != '日支') or (z and z != expected):
            errors.append(f'夫妻宫应为日支{expected}')
    if '男命' not in text or '女命' not in text:
        allowed = set(f['姻缘']['配偶星']) | {'财星' if gender == '男' else '官杀'}
        if set(_SPOUSE.findall(text)) - allowed:
            errors.append('配偶星与本盘不符，应核对' + '、'.join(f['姻缘']['配偶星']))


_ABSOLUTE = re.compile(r'稳赚|包赚|必定破产|必然离婚|保证收益|必患|必死|百分之百')
_DISCLAIMER = re.compile(r'(?:不|不能|无法|难以|并非|不是|不会|没有|不可|未必|勿信|莫信|切勿相信|不要相信|谨防)'
                         r'(?:称为|承诺|所谓的?|意味着|等于|代表|一定|说|会)?[“「]?$')


def promises(text):
    for match in _ABSOLUTE.finditer(text):
        if not _DISCLAIMER.search(text[max(0, match.start() - 14):match.start()]):
            return True
    return False
