"""基础事实和解释候选分层。规则起点为原始干支，完全不读取旧报告、档案、信号及评分。"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from itertools import combinations

from lunar_python.util import LunarUtil

from . import core

GAN, ZHI = core.GAN10, core.ZHI12
WX, HIDDEN = core.WX_MAP, core.ZHI_CANGGAN
ANIMALS = '鼠牛虎兔龙蛇马羊猴鸡狗猪'
VAULTS = {wx: group[-1] for group, wx, _ in core.SANHE_GROUPS}
VAULTS['土'] = '辰'  # 土财暂取水土同库，样本不能确定该流派选择
DIRECTIONS = {'木': '东方、东南', '火': '南方', '土': '本地、中部、西南、东北', '金': '西方、西北', '水': '北方'}
INDUSTRIES = {
    '木': '教育培训、文化出版、设计、园艺、健康服务',
    '火': '传媒、软件、光电、餐饮、广告、影视、能源',
    '土': '建筑、家居、工程、农业、咨询管理、仓储',
    '金': '精密制造、机械、法律、审计、金融、珠宝',
    '水': '商贸、交通、物流、旅游、传播、信息服务',
}
# 以下为本次选择的神煞表。歧义项与查法见 references/report.md。
NOBLE = ('丑未', '子申', '亥酉', '亥酉', '丑未', '子申', '丑未', '寅午', '卯巳', '卯巳')
FORTUNE = ('寅子', '丑卯', '寅子', '亥', '申', '未', '午', '巳', '辰', '丑卯')
EIGHT = {'甲寅', '乙卯', '丁未', '戊戌', '己未', '庚申', '辛酉', '癸丑'}


def _move(zhi, n):
    return ZHI[(ZHI.index(zhi) + n) % 12]


def _trine(zhi):
    return next((chars, wx) for chars, wx, _ in core.SANHE_GROUPS if zhi in chars)


def _phase(gan, zhi):
    # 从临官起，阳顺阴逆
    distance = (ZHI.index(zhi) - ZHI.index(LunarUtil.LU[gan])) * (1 if gan in core.YANG_GAN else -1)
    return ('临官', '帝旺', '衰', '病', '死', '墓', '绝', '胎', '养', '长生', '沐浴', '冠带')[distance % 12]


def _stars(chart):
    """每项保留实际落柱。年、日两种起法只合并同星同位。"""
    dg, dz = chart.day_gz
    yz = chart.year_gz[1]
    mz = chart.month_gz[1]
    idx = GAN.index(dg)
    season = next(group for group, _ in core.SANHUI_GROUPS if yz in group)
    year_first, day_first = _trine(yz)[0][0], _trine(dz)[0][0]
    anchors = set((year_first, day_first))
    nayin = LunarUtil.NAYIN[chart.year_gz][-1]
    virtue = next(g for g in GAN if g in core.YANG_GAN and WX[g] == _trine(mz)[1])
    blade = _move(LunarUtil.LU[dg], 1 if dg in core.YANG_GAN else -1)
    rules = {
        '羊刃': blade, '血刃': '丑未寅申卯酉辰戌巳亥午子'[(ZHI.index(mz) - 2) % 12],
        '金舆': _move(LunarUtil.LU[dg], 2), '福星贵人': FORTUNE[idx], '天乙贵人': NOBLE[idx],
        '词馆': {'木': '寅', '火': '巳', '土': '巳', '金': '申', '水': '亥'}[nayin],
        '驿马': {_move(f, 6) for f in anchors}, '文昌贵人': '巳午申酉申酉亥子寅卯'[idx],
        '丧门': _move(yz, 2), '孤辰': _move(season[-1], 1),
        '亡神': {_move(f, 3) for f in anchors}, '劫煞': {_move(f, -3) for f in anchors},
        '流霞': '酉戌未申巳午辰卯亥寅'[idx], '桃花': {_move(f, 1) for f in anchors},
    }
    found = {}
    for pos, (gan, zhi) in zip(core.PILLAR_POS, chart.pillars):
        names = [name for name, values in rules.items() if zhi in values]
        if gan == virtue:
            names.insert(0, '月德贵人')
        if pos == '日柱' and chart.day_gz in EIGHT:
            names.append('八专')
        found[pos] = names
    return found


def _voids(chart):
    result = {}
    for key, gz in [('年柱', chart.year_gz), ('日柱', chart.day_gz)]:
        empty = LunarUtil.getXunKong(gz)
        result[key] = {'旬空': empty, '落位': [pos[0] + '支' + pair[1]
                                       for pos, pair in zip(core.PILLAR_POS, chart.pillars) if pair[1] in empty]}
    return result


def _positions(chart):
    visible, buried = defaultdict(list), defaultdict(list)
    pillars = {}
    dg = chart.day_gz[0]
    for pos, (g, z) in zip(core.PILLAR_POS, chart.pillars):
        if pos != '日柱':
            visible[chart.ss(g)].append(pos[0] + '干' + g)
        for layer, h in zip(core.QI_LAYERS, HIDDEN[z]):
            buried[chart.ss(h)].append(pos[0] + '支' + z + layer + h)
        pillars[pos] = {
            '干支': g + z, '天干': '日主' if pos == '日柱' else chart.ss(g),
            '藏干依次': [h + WX[h] + chart.ss(h) for h in HIDDEN[z]],
            '日主在该支': _phase(dg, z), '本柱天干坐': _phase(g, z),
        }
    stars = {}
    for g in GAN:
        ss = chart.ss(g)
        stars[ss] = {'干': g + WX[g], '透': visible[ss], '藏': buried[ss]}
    return pillars, stars


def _strength(chart):
    """质性扶抑候选。月令、月外根、透干分别保留，不复用旧版根气分或阈值。"""
    dm = chart.day_gz[0]
    month = chart.month_gz[1]
    mapping = {core.SS_GROUP[chart.ss(g)]: WX[g] for g in GAN}
    peers, seal = mapping['比劫'], mapping['印']
    roots, helpers, drain = [], [], []
    source = defaultdict(list)
    main = defaultdict(list)
    hidden = defaultdict(list)
    for pos, (gan, zhi) in zip(core.PILLAR_POS, chart.pillars):
        if pos != '日柱':
            source[WX[gan]].append(pos[0] + '干' + gan)
            (helpers if WX[gan] in (peers, seal) else drain).append(pos[0] + '干' + gan)
        main[WX[HIDDEN[zhi][0]]].append(pos[0] + '支' + zhi)
        for layer, g in zip(core.QI_LAYERS, HIDDEN[zhi]):
            hidden[WX[g]].append(pos[0] + '支' + zhi + layer + g)
            if WX[g] == peers:
                roots.append(pos[0] + '支' + zhi + layer + g)
    season = WX[HIDDEN[month][0]]
    season_support = season in (peers, seal)
    deep = bool(main[peers])
    outside_month = any(p[0] != '月' for p in roots)
    other_main = len(main[peers]) + len(main[seal]) - int(season_support)
    if not (drain or any(hidden[x] for x in core.WX_ORDER if x not in (peers, seal))):
        balance = '专旺待辨'
    elif not helpers and not roots and not main[seal]:
        balance = '从弱待辨'
    elif season_support and deep and (outside_month or helpers) and (
            len(helpers) >= 2 or other_main or (outside_month and helpers)):
        balance = '身强'
    elif not season_support and not deep and len(helpers) <= 1:
        balance = '身弱'
    elif other_main >= 2 and deep and len(helpers) >= 2:
        balance = '身强'
    elif not deep and len(drain) >= 2 and not other_main:
        balance = '身弱'
    else:
        balance = '强弱待辨'
    # 月令与根气有分歧时保留条件，各专题共用同一暂取方向，不能各自决断。
    reading = balance
    if balance == '强弱待辨':
        sustained = deep and (season_support or (other_main and helpers) or len(helpers) >= 2)
        assisted = season_support and (outside_month or len(helpers) >= 2)
        reading = '暂按偏强' if sustained or assisted else '暂按偏弱'
    elif balance == '专旺待辨':
        reading = '专旺若成，暂顺印比'
    elif balance == '从弱待辨':
        reading = '从弱若成，暂顺克泄耗'
    climate = '以月令寒暖燥湿佐证，不凭五行缺失定喜忌'
    cold = month in '亥子丑'
    hot = month in '巳午未'
    if cold:
        climate = '冬月偏寒，先察有无火暖局、燥土调湿'
    elif hot:
        climate = '夏月偏热，先察有无水润燥、湿土蓄水'
    use = [mapping[k] for k in ('财', '官杀', '食伤')]
    support = [seal, peers]
    drain_first = reading in ('身强', '暂按偏强', '从弱若成，暂顺克泄耗')
    favorable, avoid = (use, support) if drain_first else (support, use)
    primary = '火' if cold else '水' if hot else None
    if primary in favorable:
        favorable = [primary] + [x for x in favorable if x != primary]
    density = {}
    for x in core.WX_ORDER:
        if not source[x] and not hidden[x] and x != peers:
            label = '未见'
        elif season == x and len(main[x]) >= 2 and (source[x] or x == peers):
            label = '极强'
        elif (source[x] or x == peers) and main[x]:
            label = '偏强' if x == season or core.SHENG_WX[season] == x or len(main[x]) >= 2 else '有根'
        elif not source[x] and x != peers:
            sparse = len(main[x]) <= 1 and len(hidden[x]) <= 2
            label = '极弱' if sparse and x != season and core.SHENG_WX[season] != x else '有气不透'
        else:
            label = '有根' if hidden[x] else '透而少根'
        density[x] = label
    return {'五行对应': mapping, '月令本气': month + '中' + HIDDEN[month][0] + chart.ss(HIDDEN[month][0]),
            '得令': season_support, '得地': outside_month, '同气根': roots, '印比透干': helpers, '克泄耗透干': drain,
            '得势': len(helpers) >= 2, '五行态势': density, '扶抑': balance, '调候': climate,
            '取用前提': reading, '喜用': favorable, '忌': avoid}


def _relations(links):
    return [core.relation_text(r) for r in links]


def _bond_titles(links):
    """仅为合冲章拟题。六合兼破保留在事实中，避免为同一组柱重复开题。"""
    names = {core.GAN_HE: '相合', core.LIUHE: '相合', core.CHONG: '相冲'}
    result = []
    for r in links:
        if r.type in names:
            result.append('与'.join(m.pos + m.char for m in r.members) + names[r.type])
        elif r.type in (core.SANHE, core.SANHUI):
            result.append(core.relation_text(r).split('(')[0])
    if not any(r.type == core.CHONG for r in links):
        result.append('本命局无地支相冲')
    return result


def _flow(chart, gz, context, position):
    g, z = gz
    links = core.external_relations(core.ext_members(position, gz), context)
    day = chart.day_gz[0]
    hits = [m for r in links if r.type == core.CHONG for m in r.members if m.pos != position]
    data = {
        '干支': gz, '天干': g + WX[g] + chart.ss(g),
        '地支本气': z + WX[z] + chart.ss(HIDDEN[z][0]),
        '藏干': [h + chart.ss(h) for h in HIDDEN[z]],
        '作用': _relations(links), '日主在运支' if position == '大运' else '日主在岁支': _phase(day, z),
    }
    if z in NOBLE[GAN.index(day)]:
        data['天乙贵人'] = z
    return data, hits


def _finance(chart, strength, stars):
    wx = strength['五行对应']['财']
    zhi = [p[1] for p in chart.pillars]
    exposed = [s for s in ('正财', '偏财') if stars[s]['透']]
    hidden = [s for s in ('正财', '偏财') if stars[s]['藏']]
    channels = []
    for pos, (g, z) in zip(core.PILLAR_POS, chart.pillars):
        if chart.ss(g) in ('食神', '伤官'):
            for h in HIDDEN[z]:
                if WX[h] == wx:
                    channels.append(pos + g + chart.ss(g) + '生同支' + z + '中' + h + chart.ss(h))
    return {'财星五行': wx, '财透': exposed, '财藏': hidden, '同柱生财': channels,
            '四库所见': [z for z in zhi if z in '辰戌丑未'], '财库': VAULTS[wx],
            '原局有财库': VAULTS[wx] in zhi}


def _years(chart, at, strength):
    """流年只给候选及其理由。干支本气并看，不能把整步大运的常驻作用反复加在流年。"""
    first = core.liunian_year_of(at)
    result = []
    by_group = strength['五行对应']
    money = by_group['财']
    has_money = any(money == WX[h] for g, z in chart.pillars for h in (g, *HIDDEN[z]))
    favorable, avoid = strength['喜用'], strength['忌']
    strong = strength['扶抑'] == '身强'
    background = core.yuanju_members(chart)
    for year in range(first, first + 10):
        gz = core.year_ganzhi(year)
        gan, zhi = gz
        for seg in core.year_segments(chart, year):
            if seg.end <= at:
                continue
            dy = seg.dayun
            context = background + (core.ext_members('大运', dy.gz) if dy else [])
            entry, hits = _flow(chart, gz, context, '流年')
            entry.update({'年': year, '当段大运': dy.gz if dy else '无', '始': core.timestamp(seg.start),
                          '止前': core.timestamp(seg.end)})
            top, bottom = WX[gan], WX[HIDDEN[zhi][0]]
            opportunity, caution, detail = [], [], []
            if strength['扶抑'] == '身弱':
                # 财多身弱的命局看印比能否扶身承财，不能套用身强遇比劫即争财。
                if top in favorable and bottom in favorable:
                    opportunity.append('印比扶身，原有财源较易承接' if has_money else '印比扶身，先增进技艺与协作能力')
                if money in (top, bottom) and top in avoid and bottom in avoid:
                    caution.append('身弱财临，克泄耗并见，需衡量垫资与承接能力')
                if top == bottom == by_group['官杀']:
                    caution.append('官杀并临，职责与偿付压力易加重')
                if money in (top, bottom) and not caution:
                    detail.append('财星临岁，兼看印比扶身')
            elif money in (top, bottom) and top in favorable and bottom in favorable:
                if strong and {top, bottom} <= {money, by_group['官杀']}:
                    opportunity.append('身强能任财，干支均财' if top == bottom else '身强能任财，财与官杀相配')
                else:
                    detail.append('喜用并临，检视财源与承接')
            elif money in (top, bottom):
                detail.append('财星临岁，另辨承接')
            if hits:
                locations = '、'.join(m.pos + m.char for m in hits)
                financial = [m for m in hits if any(WX[h] == money for h in HIDDEN[m.char])]
                if financial:
                    caution.append('冲动藏财支' + '、'.join(m.pos + m.char for m in financial))
                elif len([m for m in hits if m.pos in core.PILLAR_POS]) > 1:
                    caution.append('一支冲动原局多柱' + locations)
                else:
                    detail.append('冲动' + locations + '，兼看支出')
            if strong and by_group['比劫'] in avoid and strength['五行态势'][by_group['比劫']] in ('极强', '偏强'):
                if by_group['比劫'] in (top, bottom):
                    caution.append('比劫临岁，留意同辈分利')
                if bottom == by_group['印']:
                    caution.append('岁支印生比劫')
            if zhi == VAULTS[money]:
                detail.append('岁支临财库')
            entry.update({'财运机遇依据': opportunity, '避险依据': caution, '兼看': detail})
            result.append(entry)
    return result


def _marriage(chart):
    z = chart.day_gz[1]
    mate = next(b for b in ZHI if core.LIUHE in core.zhi_types(z, b))
    return {'夫妻宫': z, '配偶星': ['正财', '偏财'] if chart.is_male else ['正官', '七杀'],
            '六合': mate + ANIMALS[ZHI.index(mate)], '三合另两支': [q + ANIMALS[ZHI.index(q)] for q in _trine(z)[0] if q != z],
            '夫妻宫藏干': [h + chart.ss(h) for h in HIDDEN[z]]}


def build(chart: core.Chart, at: datetime):
    if at < chart.birth.standard:
        raise core.InputError('查询日期早于出生日期')
    if len(chart.dayun) != 10:
        raise core.InputError('大运报告需要连续十步大运')
    pillars, stars = _positions(chart)
    strength = _strength(chart)
    background = core.yuanju_members(chart)
    cycles = []
    for dy in chart.dayun:
        row, _ = _flow(chart, dy.gz, background, '大运')
        row.update({'步': dy.index, '虚岁': [core.nominal_age(chart.birth.standard, dy.start),
                                         core.nominal_age(chart.birth.standard, dy.end) - 1],
                    '起': core.timestamp(dy.start), '止前': core.timestamp(dy.end),
                    '位置': '当前' if dy.contains(at) else '已过' if dy.end <= at else '将行'})
        cycles.append(row)
    repeat = [a + b + x + '伏吟' for (a, x), (b, y) in combinations(zip(core.PILLAR_POS, chart.pillars), 2) if x == y]
    links = core.internal_relations(chart)
    return {
        '性别': chart.gender, '周岁': core.age_between(chart.birth.standard, at)[0], '查询北京时间': core.timestamp(at),
        '四柱': pillars, '日主': chart.day_gz[0] + WX[chart.day_gz[0]], '十神分布': stars,
        '旬空': _voids(chart), '整柱伏吟': repeat, '原局关系': _relations(links), '合冲分题': _bond_titles(links),
        '神煞落柱': _stars(chart), '日干天乙支': NOBLE[GAN.index(chart.day_gz[0])],
        '财星与财库': _finance(chart, strength, stars), '姻缘': _marriage(chart),
        '大运方向': chart.direction, '十步大运': cycles,
        '扶抑调候候选': strength, '流年及财运候选': _years(chart, at, strength),
        '方位取象': DIRECTIONS, '行业取象': INDUSTRIES,
    }
