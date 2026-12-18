"""抽查不同日干、性别与时辰的命盘事实和栏目。只校验算法及结构，不调用模型。"""

from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.report import TITLES, core, edition, facts, layout  # noqa: E402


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
                assert core.year_ganzhi(seg['年']) == seg['干支']
                assert seg['天干'][2:] == chart.ss(seg['干支'][0])
                assert seg['地支本气'][2:] == chart.ss(core.ZHI_CANGGAN[seg['干支'][1]][0])
            assert sum(d['位置'] == '当前' for d in data['十步大运']) == int(chart.dayun_at(at) is not None)
            distribution = data['十神分布']
            assert sum(len(v['透']) for v in distribution.values()) == 3
            assert sum(len(v['藏']) for v in distribution.values()) == sum(
                len(core.ZHI_CANGGAN[z]) for _, z in chart.pillars)
            for wx in ('正财', '偏财'):
                assert bool(distribution[wx]['透']) == (wx in data['财星与财库']['财透'])
                assert bool(distribution[wx]['藏']) == (wx in data['财星与财库']['财藏'])
            assert data['财星与财库']['原局有财库'] == any(
                z == data['财星与财库']['财库'] for g, z in chart.pillars)
            for key in TITLES:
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
