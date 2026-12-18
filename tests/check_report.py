"""抽查不同日干、性别与时辰的命盘事实、栏目和成稿校验。使用合成句子，不调用模型。"""

from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
import sys

from lunar_python.util import LunarUtil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.report import TITLES, claims, core, edition, facts, layout  # noqa: E402


def verify_positions(chart, data):
    """从历法库的十神与藏干表重建每项位置，避免只比较条数或复用排盘的查表函数。"""
    day, seat = chart.day_gz
    stems = LunarUtil.WU_XING_GAN
    gods = {g: LunarUtil.SHI_SHEN[day + g] for g in core.GAN10}
    positions = {s: {'干': g + stems[g], '透': [], '藏': []} for g, s in gods.items()}
    for pos, (g, z) in zip('年月日时', chart.pillars):
        if pos != '日':
            positions[gods[g]]['透'].append(pos + '干' + g)
        hidden = LunarUtil.ZHI_HIDE_GAN[z]
        for layer, h in zip(('本气', '中气', '余气'), hidden):
            positions[gods[h]]['藏'].append(pos + '支' + z + layer + h)
        pillar = data['四柱'][pos + '柱']
        assert pillar['天干'] == ('日主' if pos == '日' else gods[g])
        assert pillar['藏干依次'] == [h + stems[h] + gods[h] for h in hidden]
    assert data['十神分布'] == positions
    money = dict(zip('木火土金水', '土金水木火'))[stems[day]]
    vault = dict(zip('木火土金水', '未戌辰丑辰'))[money]
    finance = data['财星与财库']
    assert finance['财星五行'] == money and finance['财库'] == vault
    assert finance['原局有财库'] == any(z == vault for g, z in chart.pillars)
    for state in ('透', '藏'):
        assert finance['财' + state] == [s for s in ('正财', '偏财') if positions[s][state]]
    assert data['姻缘']['夫妻宫'] == seat
    assert data['姻缘']['配偶星'] == (['正财', '偏财'] if chart.gender == '男' else ['正官', '七杀'])
    return gods


def verify_claims(data, key, stem, gods):
    wx = LunarUtil.WU_XING_GAN[stem]
    god = gods[stem]
    other = next(s for s in gods.values() if s != god)
    like = '喜' if wx in data['扶抑调候候选']['喜用'] else '忌'
    sentence = f'{stem}{wx}{god}为{data["日主"]}所{like}。'
    errors = []
    edition._check_facts(key, data, sentence, errors)
    assert not errors, (key, sentence, errors)
    edition._check_facts(key, data, sentence.replace(god, other), errors)
    assert len(errors) == 1 and stem + wx + god in errors[0], (key, sentence, errors)


def run():
    coverage, balances = Counter(), Counter()
    groups = set()
    at = datetime(2026, 12, 17)
    for i in range(300):
        # 37 日与六十甲子互质。跨过节气、子时与不同日干。
        dt = datetime(1992, 1, 5) + timedelta(days=37 * i, hours=(7 * i + i // 60) % 24,
                                            minutes=i * 13 % 60)
        for gen in ('男', '女'):
            chart = core.build_chart(core.resolve_birth_time(core.timestamp(dt)), gen, 10)
            data = facts.build(chart, at)
            flow, birth = data['流年及财运候选'], chart.birth.standard
            dm = chart.day_gz[0]
            gods = verify_positions(chart, data)
            groups.add((dm, gen))
            balances[data['扶抑调候候选']['扶抑']] += 1
            assert len(set(x['年'] for x in flow)) == 10
            for index, seg in enumerate(flow):
                start, end = core.parse_clock(seg['始']), core.parse_clock(seg['止前'])
                assert start < end and end > at
                dy = chart.dayun_at(max(start, birth))
                assert (dy.gz if dy else '无') == seg['当段大运']
                if index:
                    assert flow[index - 1]['止前'] == seg['始']
                assert LunarUtil.JIA_ZI[(seg['年'] - 1984) % 60] == seg['干支']
                assert seg['天干'][2:] == gods[seg['干支'][0]]
                assert seg['地支本气'][2:] == gods[LunarUtil.ZHI_HIDE_GAN[seg['干支'][1]][0]]
            assert sum(d['位置'] == '当前' for d in data['十步大运']) == int(chart.dayun_at(at) is not None)
            for row in data['十步大运']:
                g, z = row['干支']
                main = LunarUtil.ZHI_HIDE_GAN[z][0]
                sentence = f'{g}{z}大运，运干{g}，运支{z}，{gods[g]}坐{gods[main]}。'
                errors = []
                claims.check_cycle(sentence, data, row, errors)
                assert not errors, (dm, sentence, errors)
                other = next(s for s in gods.values() if s != gods[main])
                claims.check_cycle(sentence.replace('坐' + gods[main], '坐' + other), data, row, errors)
                assert len(errors) == 1, (dm, sentence, errors)
                coverage['cycle_pairs'] += 1
            for index, key in enumerate(TITLES):
                verify_claims(data, key, core.GAN10[(i // 10 + index) % 10], gods)
                coverage['identity_pairs'] += 1
                blocks = layout.fields(layout.outline(key, data))
                assert len(blocks) == len({b.key for b in blocks})
                assert all(b.count > 0 and b.size > 0 for b in blocks)
                token, messages = edition.request(key, data)
                info = edition.parse(messages[1]['content'])
                assert info['_chart'] == token and info['命盘'] == data
                coverage['requests'] += 1
            coverage['charts'] += 1
            coverage['segments'] += len(flow)
            coverage['switches'] += len(flow) - 10
            coverage['no_money'] += int(not (data['财星与财库']['财透'] or data['财星与财库']['财藏']))
            if coverage['charts'] % 100 == 0:
                print(dict(coverage), flush=True)
    assert len(groups) == 20
    print(dict(balances), '日干与性别组合', len(groups))


if __name__ == '__main__':
    run()
