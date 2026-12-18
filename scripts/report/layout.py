"""六份成稿的章节和段落约定。动态小标题只使用本盘实际出现的关系。"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

from . import core


@dataclass(frozen=True)
class Block:
    key: str
    title: str
    size: int
    style: str = 'text'
    count: int = 1

    def brief(self):
        if self.style == 'group':
            return {'分组标题': self.title}
        return {'键': self.key, '题': self.title or '无题综述', '每项约字': self.size,
                '格式': '字符串' if self.count == 1 else f'{self.count}个字符串的数组',
                '类型': {'text': '正文', 'lead': '综述卡', 'plus': '浅色卡', 'minus': '提醒卡',
                         'sub': '小卡', 'line': '短句', 'tags': '领域清单',
                         'good': '优势清单', 'warn': '注意清单', 'tips': '建议清单',
                         'exam': '备考清单', 'cycle': '大运卡', 'now': '当前大运卡'}[self.style]}


@dataclass(frozen=True)
class Chapter:
    title: str
    note: str
    icon: str
    blocks: list[Block]


def fields(chapters):
    return [b for ch in chapters for b in ch.blocks if b.key]


def age_title(row):
    lo, hi = row['虚岁']
    return f'{lo}岁 - {hi}岁'


def _keys(f):
    """先取透干，再按柱位补未透的主要藏干，防同一十神反复占用卡片。"""
    visible = {}
    for pos, p in f['四柱'].items():
        if p['天干'] != '日主':
            visible.setdefault(p['天干'], []).append(pos)
    cards = [s + '在' + '与'.join(p) for s, p in visible.items()]
    used = set(visible)
    for pillar in ('日柱', '时柱', '月柱', '年柱'):
        names = [h[2:] for h in f['四柱'][pillar]['藏干依次'] if h[2:] not in used]
        if names and (len(cards) < 4 or not any(core.SS_GROUP[n] in {core.SS_GROUP[u] for u in used} for n in names)):
            cards.append('与'.join(names) + '在' + pillar[0] + '支藏干')
            used.update(names)
    return cards


def _pairs(f):
    present = {s: p for s, p in f['十神分布'].items() if p['透'] or p['藏']}
    ordered = sorted(present, key=lambda s: (not present[s]['透'], -len(present[s]['藏'])))
    selected = {}
    for s in ordered:
        selected.setdefault(core.SS_GROUP[s], s)
    result = []
    for left, right in (('比劫', '食伤'), ('食伤', '官杀'), ('比劫', '财'), ('食伤', '财'),
                        ('官杀', '印'), ('印', '食伤'), ('印', '比劫'), ('财', '官杀'),
                        ('财', '印'), ('官杀', '比劫')):
        if left in selected and right in selected:
            choose = lambda group: '财星' if group == '财' else selected[group]
            result.append(choose(left) + '与' + choose(right))
    if not result:
        result = ['与'.join(p) for p in combinations(ordered, 2)] or [ordered[0] + '与日主']
    return result[:4]


def _star_titles(f):
    groups = [('羊刃', '血刃'), ('月德贵人', '金舆', '天乙贵人'),
              ('词馆', '文昌贵人', '驿马', '桃花'), ('福星贵人', '八专', '丧门'),
              ('孤辰', '亡神', '劫煞', '流霞')]
    titles = []
    for group in groups:
        by_location = {}
        for name in group:
            where = ''.join(pos for pos, stars in f['神煞落柱'].items() if name in stars)
            if where:
                by_location.setdefault(where, []).append(name.removesuffix('贵人'))
        for where, stars in by_location.items():
            titles.append(where + '神煞' + '与'.join(stars))
    return titles


B, C = Block, Chapter


def _overall(f):
    return [
        C('命盘基础分析', '生命格局的根本特质', 'scales', [
            B('base', '整体分析', 155, 'lead'), B('strength', '身强身弱分析', 340),
            B('use', '用神喜忌分析', 330)]),
        C('空亡分析', '命局中的特殊状态', 'moon', [B('void', '', 320, 'lead')]),
        C('冲合分析', '天干地支的相互作用', 'link', [
            B('bonds', '整体分析', 185, 'lead'),
            *[B(f'bond{i}', t, 120 if t.startswith('本命局无') else 160)
              for i, t in enumerate(f['合冲分题'], 1)]]),
        C('十神分析', '命格特质与性格密码', 'faces', [
            B('gods', '整体分析', 340, 'lead'), B('', '关键十神分析', 0, 'group'),
            *[B(f'god{i}', t, 185, 'sub') for i, t in enumerate(_keys(f), 1)],
            B('', '十神相互影响', 0, 'group'),
            *[B(f'pair{i}', t, 135, 'sub') for i, t in enumerate(_pairs(f), 1)]]),
        C('神煞分析', '命局中的特殊星曜', 'stars', [
            B('stars', '整体分析', 260, 'lead'),
            *[B(f'star{i}', t, 205) for i, t in enumerate(_star_titles(f), 1)]]),
        C('综合分析', '人生全景的深度解读', 'compass', [
            B('life', '', 230, 'lead'), B('character', '性格', 280), B('career', '事业', 330),
            B('wealth', '财运', 285), B('home', '家庭', 295), B('wellness', '健康', 350), B('study', '学业', 315)]),
    ]


def _dayun(f):
    cards = []
    upcoming = True
    for row in f['十步大运']:
        now = row['位置'] == '当前'
        next_one = row['位置'] == '将行' and upcoming
        if next_one:
            upcoming = False
        cards.append(B('cycle' + str(row['步']), age_title(row) + '，' + row['干支'],
                       345 if now else 210 if next_one else 165, 'now' if now else 'cycle'))
    return [C('大运全盘分析', '人生各阶段的运势流转', 'time', cards)]


def _timing(f, key):
    topic, count, paras, size, good, bad, length = {
        'wealth': ('财运', 3, 2, 115, '财运机遇', '财务挑战', 110),
        'career': ('事业', 3, 2, 88, '机遇分析', '挑战提醒', 90),
        'study': ('', 2, 1, 135, '学习机遇', '需要注意', 95),
        'marriage': ('', 2, 1, 180, '机遇', '挑战', 82),
    }[key]
    timeline = [d for d in f['十步大运'] if d['位置'] != '已过'][:count]
    blocks = []
    for i, row in enumerate(timeline, 1):
        label = f'当前大运{topic}分析' if row['位置'] == '当前' else f'未来关键大运{topic}前瞻'
        title = f"{label}({age_title(row)}，{row['干支']})"
        if key == 'wealth':
            title = f'【{title}】'
        blocks += [B(f'time{i}', title, size, 'text', paras),
                   B(f'gain{i}', good, length, 'plus'), B(f'care{i}', bad, length - 7, 'minus')]
    return blocks


def _choice(key):
    career = key == 'career'
    return [
        B('use', '喜用神：您的事业助推器' if career else '喜用神：您的财富增长引擎', 185),
        B('favor', '您的喜用神', 28 if career else 6, 'line'),
        B('trade', '您的黄金赛道（行业选择）' if career else '您的黄金赛道（旺财行业选择）', 125 if career else 145),
        B('industries', '推荐行业领域' if career else '推荐财富领域', 8, 'tags', 10 if career else 12),
        B('direction', '您的发展吉利方位' if career else '您的求财吉利方位', 130),
        B('people', '您的职场贵人画像' if career else '您的财富贵人画像', 200 if career else 230),
    ]


def _career(f):
    return [
        C('事业命格', '先天职场天赋与性格特质', 'target', [
            B('self', '日主特质（您的职场核心）', 115), B('gift', '核心优势', 180, 'plus'),
            B('weak', '需要注意', 145, 'minus'), B('palace', '事业宫（月柱的启示）', 135),
            B('potential', '潜力领域', 155, 'plus'), B('gods', '十神看职业倾向', 130),
            B('approach', '发展方向', 160, 'plus')]),
        C('职场沉浮', '事业发展时间线预测', 'graph', [
            B('pattern', '您的事业发展模式', 225, 'lead'), *_timing(f, 'career')]),
        C('事业攻略', '成功路径与策略指南', 'map', _choice('career')),
        C('财富密码', '财运潜力与赚钱模式', 'coin', [
            B('money', '命局财运总览', 170), B('income', '您的核心财富来源', 160),
            B('dates', '关键求财时机点', 165)]),
        C('行动蓝图', '具体可执行的成功策略', 'clipboard', [
            B('plan', '', 200, 'lead'), B('pros', '最应该发挥的核心优势', 36, 'good', 6),
            B('cons', '需要重点管理的职场弱点', 36, 'warn', 6),
            B('steps', '具体可执行的发展建议', 46, 'tips', 8)]),
    ]


def _study(f):
    return [
        C('学业特质', '学习天赋与性格分析', 'brain', [
            B('self', '日主特质（您的本质）', 130), B('gift', '学习优势', 200, 'plus'),
            B('weak', '需要改进', 110, 'minus'), B('palace', '文昌宫（您的学习潜力）', 120),
            B('style', '学习风格', 135, 'plus'), B('gods', '十神看学习态度', 140),
            B('attitude', '学习态度', 125, 'plus')]),
        C('学业历程', '各阶段学习发展轨迹', 'book', [
            B('pattern', '您的学习模式详解', 225, 'lead'), *_timing(f, 'study')]),
        C('学业优势', '天赋潜能深度挖掘', 'stars', [
            B('strength', '', 100, 'lead'), B('subjects', '优势学科领域', 145),
            B('ability', '学习能力特点', 110), B('exam', '考试运势分析', 130)]),
        C('最佳学习路径', '个性化学习方案指导', 'map', [
            B('path', '', 85, 'lead'), B('focus', '重点学科方向', 115),
            B('clock', '时间管理建议', 130), B('room', '学习环境建议', 125)]),
        C('学业成功秘诀', '全面提升学习效果', 'cup', [
            B('pros', '成功关键因素', 40, 'good', 4), B('cons', '需要关注的挑战', 40, 'warn', 3),
            B('steps', '学习策略建议', 40, 'tips', 4), B('prep', '考试准备要点', 40, 'exam', 4)]),
    ]


def _marriage(f):
    return [
        C('爱情DNA', '性格与感情观深度解析', 'hearts', [
            B('self', '日主特质（您的本质）', 115), B('gift', '优势特质', 150, 'plus'),
            B('weak', '需要注意', 155, 'minus'), B('palace', '夫妻宫（您的内心期盼）', 230),
            B('wish', '内心期盼', 175, 'plus'), B('gods', '十神看感情态度', 160),
            B('attitude', '感情态度', 175, 'plus')]),
        C('感情历程', '未来爱情故事时间线', 'book', [
            B('pattern', '您的感情模式详解', 250, 'lead'), *_timing(f, 'marriage')]),
        C('红线牵引', '与正缘的神秘连结', 'spark', [
            B('bond', '', 145, 'lead'), B('animals', '关键生肖匹配', 175),
            B('elements', '五行能量互动', 190), B('soul', '灵魂的共鸣点', 180)]),
        C('正缘描绘', '命定之人的详细画像', 'portrait', [
            B('mate', '', 120, 'lead'), B('looks', '外貌与气质特征', 135),
            B('heart', '性格与内心世界', 155), B('background', '背景与能力', 150),
            B('meet', '你们如何相遇', 200)]),
        C('婚后生活', '执子之手的幸福蓝图', 'home', [
            B('home', '婚后和谐度', 225), B('cons', '需要注意的方面', 38, 'warn', 7),
            B('pros', '幸福的源泉', 35, 'good', 6), B('steps', '幸福建议', 42, 'tips', 6)]),
    ]


def _wealth(f):
    return [
        C('先天财格', '天生的财富基因与赚钱特质', 'bank', [
            B('source', '财星分析（财富的源泉）', 180), B('regular', '正财分析', 105, 'plus'),
            B('extra', '偏财分析', 105, 'minus'), B('vault', '财库分析（储蓄与聚财能力）', 130),
            B('storage', '财库状态', 155, 'plus'), B('skills', '生财之道（食伤与比劫）', 140),
            B('work', '技能生财', 140, 'plus'), B('friends', '人脉生财', 125, 'minus')]),
        C('财运沉浮', '财富发展时间线预测', 'graph', [
            B('pattern', '您的财富涨落模式', 200, 'lead'), *_timing(f, 'wealth')]),
        C('财富攻略', '增财旺运的策略指南', 'map', _choice('wealth')),
        C('风险罗盘', '财务风险的识别与规避', 'compass', [
            B('avoid', '忌神：您的财富损耗源', 140), B('avoid_line', '需要避开的元素', 5, 'line'),
            B('traps', '常见的财务陷阱', 225), B('dates', '关键避险时机', 225)]),
        C('行动蓝图', '财富增长的具体实施方案', 'clipboard', [
            B('plan', '', 175, 'lead'), B('pros', '优势与机遇', 36, 'good', 5),
            B('cons', '挑战与规避', 31, 'warn', 6), B('steps', '行动建议', 55, 'tips', 8)]),
    ]


def outline(key, data):
    return {'overall': _overall, 'dayun': _dayun, 'career': _career,
            'study': _study, 'marriage': _marriage, 'wealth': _wealth}[key](data)
