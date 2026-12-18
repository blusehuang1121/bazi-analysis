"""独立核对十神、藏干和成稿中的明确判断。运行 python -m unittest discover -s tests。"""

from datetime import timedelta
import unittest

from lunar_python import EightChar
from lunar_python.util import LunarUtil

from scripts.report import TITLES, claims, core, edition, facts, layout


def sample(date='1995-04-16 15:25', gender='女'):
    return facts.build(core.build_chart(core.resolve_birth_time(date), gender), core.parse_as_of('2026-12-17'))


def ten_god(day, stem):
    """按木火土金水相生次序推导，阴阳相同在前、相异在后。"""
    groups = [('比肩', '劫财'), ('食神', '伤官'), ('偏财', '正财'), ('七杀', '正官'), ('偏印', '正印')]
    index = '甲乙丙丁戊己庚辛壬癸'.index
    offset = index(stem) // 2 - index(day) // 2
    return groups[offset % 5][(index(day) - index(stem)) % 2]


def errors_for(f, text, key='wealth'):
    errors = []
    edition._check_facts(key, f, text, errors)
    return errors


class TenGodTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        start = core.parse_clock('2001-01-02 02:30')
        samples = [sample(core.timestamp(start + timedelta(days=n))) for n in range(10)]
        cls.charts = {f['日主'][0]: f for f in samples}
        cls.ding = sample()

    def test_independent_tables_and_positions(self):
        self.assertEqual(set(self.charts), set('甲乙丙丁戊己庚辛壬癸'))
        starts = dict(zip('甲乙丙丁戊己庚辛壬癸', '亥午寅酉寅酉巳子申卯'))
        for z in core.ZHI12:
            self.assertEqual(core.ZHI_CANGGAN[z], LunarUtil.ZHI_HIDE_GAN[z])
            self.assertEqual(core.WX_MAP[z], LunarUtil.WU_XING_ZHI[z])
        for day, f in self.charts.items():
            self.assertEqual(core.WX_MAP[day], LunarUtil.WU_XING_GAN[day])
            for g in core.GAN10:
                expected = ten_god(day, g)
                self.assertEqual(expected, LunarUtil.SHI_SHEN[day + g], (day, g))
                self.assertEqual(expected, core.SST_TABLE[day][g], (day, g))
                self.assertEqual(f['十神分布'][expected]['干'], g + LunarUtil.WU_XING_GAN[g])
            for z in core.ZHI12:
                distance = core.ZHI12.index(z) - core.ZHI12.index(starts[day])
                direction = 1 if day in '甲丙戊庚壬' else -1
                expected = EightChar.CHANG_SHENG[(direction * distance) % 12]
                self.assertEqual(facts._phase(day, z), expected, (day, z))

    def test_reported_phrase_all_topics(self):
        self.assertEqual(list(claims.identities('乙木偏印为丁火所喜')),
                         [('乙木', None, '偏印', False, '乙木偏印')])
        self.assertEqual(list(claims.identities('偏印为丁火所喜')), [])
        for key in TITLES:
            for text in ('乙木偏印为丁火所喜', '【乙木】【偏印】为【丁火】所喜',
                         '乙木偏印是丁火的喜神', '乙木（偏印）为丁火日主所用',
                         '偏印为丁火所喜', '正财是丁火日主所忌', '乙木是丁火的偏印',
                         '甲木是丁火的正印', '丁火之偏印为乙木', '丁火的正印', '丁火日主的偏印',
                         '乙木为丁火偏印', '乙木为日主偏印', '偏印乙木为丁火所用', '乙木为丁火所喜的偏印',
                         '乙木，是丁火的偏印', '甲木见乙木为劫财', '丁火以乙木为偏印', '正财为甲子年所引动',
                         '偏印为己所用，求偏财辛苦。', '偏印乃丁火喜用之神。',
                         '偏印乙木，正印甲木。正官壬水七杀癸水。', '乙木并非正印，而是偏印。'):
                self.assertEqual(errors_for(self.ding, text, key), [], (key, text))
            for text in ('丁火是偏印', '丁火偏印', '偏印为丁火', '偏印是丁火',
                         '丁火为正印', '丁火日主的偏印为甲木', '偏印为甲',
                         '乙木为丁火之正印', '乙金偏印为丁火所喜', '乙木并非偏印', '偏印甲木的力量',
                         '甲木是丁火偏印', '甲木为日主偏印', '乙木是丁火所喜的正印', '丁火以甲木为偏印'):
                self.assertTrue(errors_for(self.ding, text, key), (key, text))
        for text in ('乙木正印为丁火所喜', '乙木是丁火的正印', '丁火的正印是乙木',
                     '乙木（正印）为丁火所用', '乙木为丁火之正印，甲木为正印。'):
            errors = errors_for(self.ding, text)
            self.assertEqual(len(errors), 1, (text, errors))
            self.assertIn('乙木偏印', errors[0])
            self.assertNotIn('丁火比肩', errors[0])

    def test_not_skipping_the_rest_of_a_sentence(self):
        for text in ('乙木偏印为丁火所喜，辛金为正财。', '乙木偏印为丁火所喜。丁火为偏印。',
                     '乙木偏印为丁火所喜，甲木偏印为丁火所用。', '偏印为丁火所喜，正印为乙木。',
                     '乙木偏印为丁火所喜，偏印为丁火。', '乙木偏印，甲木正印，庚金偏财。'):
            self.assertEqual(len(errors_for(self.ding, text)), 1, text)

    def test_passive_and_possessive_sentences(self):
        for text in ('丁火为乙木偏印所生', '日主为乙木偏印所生', '日主为甲木所生',
                     '丁火为癸水七杀所制', '年干为丁火所喜', '年干为庚金所合',
                     '乙木为日主带来生扶', '乙木为日主提供生机', '七杀为己所用'):
            self.assertEqual(errors_for(self.ding, text), [], text)
        for text in ('日主为乙木正印所生', '丁火为乙木正印所生', '丁火为乙木正印生扶'):
            errors = errors_for(self.ding, text)
            self.assertEqual(len(errors), 1, (text, errors))
            self.assertIn('乙木偏印', errors[0])

    def test_preference_is_separate_from_identity(self):
        strong = next(f for f in self.charts.values() if f['扶抑调候候选']['扶抑'] == '身强')
        for f, good, bad in ((self.ding, '喜', '忌'), (strong, '忌', '喜')):
            term = f['十神分布']['偏印']['干'] + '偏印'
            for choice in (good, bad):
                sentence = f'{term}为{f["日主"]}所{choice}'
                errors, notes = [], []
                edition._check_facts('wealth', f, sentence, errors, notes)
                self.assertEqual(errors, [])
                self.assertEqual(len(notes), int(choice == bad), sentence)
        self.assertFalse(list(claims.preference_notes('甲木偏印为丙火所忌', self.ding)))

    def test_every_day_stem_and_every_label(self):
        # 同一组句型既放入正确标签，也依次放入其余九个错误标签。
        patterns = ('{h}{s}', '{s}为{h}', '{h}{s}为{d}所喜', '{h}{s}为{d}所忌',
                    '{h}是{d}的{s}', '{d}的{s}为{h}', '{h}为{d}之{s}', '{h}（{s}）',
                    '{s}为{g}', '{d}日主的{s}是{h}', '{h}为{d}{s}', '{h}为日主{s}',
                    '{s}{h}为{d}所用', '{d}以{h}为{s}', '{h}为{d}所喜的{s}')
        for day, f in self.charts.items():
            dm = f['日主']
            for stem in core.GAN10:
                target = stem + LunarUtil.WU_XING_GAN[stem]
                god = ten_god(day, stem)
                for label in core.SS_GROUP:
                    for pattern in patterns:
                        sentence = pattern.format(h=target, s=label, d=dm, g=stem)
                        errors = []
                        claims.check_identities(claims.normalize(sentence), day, errors)
                        if label == god:
                            self.assertEqual(errors, [], (dm, sentence))
                        else:
                            self.assertEqual(len(errors), 1, (dm, sentence, errors))
                            self.assertIn(target + god, errors[0], (dm, sentence, errors))

    def test_branch_labels_use_main_hidden_stem(self):
        for day, f in self.charts.items():
            for branch, hidden in LunarUtil.ZHI_HIDE_GAN.items():
                main = ten_god(day, hidden[0])
                for god in core.SS_GROUP:
                    text = branch + LunarUtil.WU_XING_ZHI[branch] + god
                    errors = []
                    claims.check_storage(text, f, errors)
                    self.assertEqual(not errors, god == main, (day, text, main, errors))


class FactClaimTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = sample()

    def compare(self, valid, invalid, key='wealth'):
        for t in valid:
            self.assertEqual(errors_for(self.f, t, key), [], t)
        for t in invalid:
            self.assertTrue(errors_for(self.f, t, key), t)

    def test_identity_and_pillars(self):
        self.compare(
            ['月柱为庚辰，日柱丁丑。', '丁火为日主，年干乙木偏印。', '时支申金，月干正财。',
             '乙木为日主所喜，年支未见火根。', '时支未必受冲，夫妻宫亦非子女宫。', '月支辰与日支丑相破。'],
            ['日主丁木', '日主为甲木', '壬水为日主', '月柱乙巳', '日柱丁子', '月干辛金', '时支亥水',
             '月干正印', '年支亥火', '时干为正财'])

    def test_hidden_stems_and_layers_all_branches(self):
        for z, hidden in LunarUtil.ZHI_HIDE_GAN.items():
            self.assertEqual(errors_for(self.f, z + '中藏' + '、'.join(hidden)), [])
            for i, layer in enumerate(('本气', '中气', '余气')):
                for g in core.GAN10:
                    ok = i < len(hidden) and g == hidden[i]
                    for text in (f'{z}中{layer}为{g}', f'{z}{layer}是{ten_god("丁", g)}',
                                 f'{z}中以{g}{core.WX_MAP[g]}为{layer}'):
                        self.assertEqual(not errors_for(self.f, text), ok, text)
            for g in core.GAN10:
                text = f'{z}中藏{g}'
                self.assertEqual(not errors_for(self.f, text), g in hidden, text)
        self.compare(
            ['丑中藏己、癸、辛', '丑藏己癸辛', '丑中本气为己土，余气辛金。', '时支藏庚、壬、戊。',
             '丑土本气为食神。', '丑中藏己土食神、癸水七杀和辛金偏财。', '丑中藏辛，庚金透干。',
             '日支未藏丁火。', '日支不藏正财。', '丑中藏干为己、癸、辛。', '原局未藏丁火。', '原局藏偏财。',
             '戊土伤官坐申金正财。', '申中壬水正官。', '丑土为七杀所制。'],
            ['丑中本气为辛', '丑中藏己、癸、壬', '丑中藏己癸壬', '丑土本气为偏财',
             '丑中以癸为本气', '申中藏庚金正财、壬水正官与甲木正印。', '时支藏丁火',
             '丑中藏辛水', '月支本气为戊木', '丑中余气辛火', '日支未藏辛金', '时支不藏庚',
             '原局未藏偏财', '命局中藏丁火', '申金偏财', '申火正财', '丑土为七杀'])

    def test_exposed_stems_are_distinct_from_hidden_and_luck(self):
        self.compare(
            ['原局正财明透。', '原局辛金偏财不透干。', '原局偏财未透干，辛酉大运偏财透出。',
             '原局中年干乙木偏印透出。', '命局中正财庚金透干。', '四柱中伤官透干。'],
            ['原局偏财明透', '原局辛金偏财透出', '原局辛偏财明透', '原局偏财辛金透干',
             '原局偏财辛透干', '命局辛金透干', '原局乙木未透干', '原局正偏财双透'])

    def test_calendar_and_current_luck(self):
        self.compare(
            ['2026年丙午，2031辛亥年交入甲申大运。', '辛亥年（2031年）', '目前癸未大运。',
             '眼下丙午、接着丁未。', '2026年癸未大运', '2026年丁未月', '当前行癸未大运。',
             '乙酉运偏财较旺。', '甲申大运，正印透出。', '2031辛亥年偏财透干。'],
            ['当前行甲申大运', '目前甲申大运', '正在走甲申大运', '当前大运为乙酉',
             '现行大运是甲申', '2026年丁未', '2026年（丁未）', '丁未年（2026年）', '2026丁未年',
             '乙酉运偏财透干。', '2031辛亥年正财透干。'])

    def test_wealth_and_strength_across_all_topics(self):
        for key in TITLES:
            self.compare(['原局身弱，喜印比扶身。', '以金为财星，财库在丑。', '日主坐在财库之上。',
                          '本造身强身弱需结合全局。', '财星为火所克。', '财库在戌运受冲。', '财库在未来受冲。'],
                         ['此造身强', '日主偏强', '财星五行属火', '以木为财星', '财库在未',
                          '原局不带财库', '日支不坐财库'], key)
        other = sample('2001-01-06 02:30', '男')
        self.assertNotEqual(other['四柱']['日柱']['干支'][1], other['财星与财库']['财库'])
        self.assertTrue(errors_for(other, '日坐财库。'))

    def test_marriage(self):
        self.compare(
            ['夫妻宫在日支丑土，女命取官杀。', '配偶星为正官。', '男命取财星，女命取官杀。'],
            ['夫妻宫为未', '夫妻宫在月支', '本造为男命。', '配偶星为正财。'], 'marriage')

    def test_absolute_claims_and_negation(self):
        self.compare(['不保证收益。', '不能保证收益。', '并非稳赚。', '不可承诺稳赚。', '谨防所谓的“包赚”。',
                      '有财星不代表稳赚。', '不能说必然离婚。'],
                     ['保证收益。', '一定稳赚。', '不能保证收益，但下次稳赚。', '必然离婚。', '【待】'])
        self.compare(['此运宜谨慎。'], ['您此运应谨慎。', '你要多留心。'], 'dayun')


class FieldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = sample()

    def errors(self, topic, name, text):
        b = next(b for b in layout.fields(layout.outline(topic, self.f)) if b.key == name)
        errors = []
        edition._audit_field(topic, self.f, b, [text], errors)
        return errors

    def test_both_lists_are_checked(self):
        self.assertFalse(self.errors('career', 'favor', '喜用【木、火】，忌【金、水、土】。'))
        self.assertTrue(self.errors('career', 'favor', '喜木火，忌木火。'))
        self.assertTrue(self.errors('wealth', 'favor', '木、火、土'))
        self.assertTrue(self.errors('wealth', 'avoid_line', '金、土'))

    def test_age_and_double_appearance(self):
        self.assertFalse(self.errors('wealth', 'time1', '27岁至36岁行癸未大运，30岁至32岁尤重基础。'))
        self.assertTrue(self.errors('wealth', 'time1', '28岁至37岁行癸未大运。'))
        self.assertTrue(self.errors('wealth', 'time1', '癸未大运，年龄28岁至35岁。'))
        self.assertTrue(self.errors('wealth', 'time1', '癸未大运，正偏财双透。'))
        self.assertFalse(self.errors('wealth', 'time1', '癸未大运，正偏财并未双透。'))
        self.assertFalse(self.errors('wealth', 'time1', '癸未大运，并非正偏财双透。'))
        self.assertFalse(self.errors('dayun', 'cycle1', '辛巳大运，运干辛金与原局庚金相见，正偏财双透。'))
        self.assertFalse(self.errors('wealth', 'gain1', '2031辛亥年，辛金出干，正偏财同透。'))
        self.assertTrue(self.errors('wealth', 'gain1', '2030庚戌年，正偏财同透。'))
        self.assertTrue(self.errors('wealth', 'care1', '2030、2031两年，正偏财双透。'))

    def test_cycle_stem_and_branch(self):
        for field in ('time1', 'gain1', 'care1'):
            header = '癸未大运，'
            for text in ('运干癸水为七杀，运支未土。', '运支本气己土，七杀坐食神。', '前运正官坐比肩。'):
                self.assertFalse(self.errors('career', field, header + text), text)
            for text in ('运干甲木', '运支辰土', '运支本气丁火', '干支同为七杀', '正官坐偏财',
                         '干支一气皆为七杀', '运干是正官', '干支同气为食神'):
                self.assertTrue(self.errors('career', field, header + text), text)
        self.assertFalse(self.errors('dayun', 'cycle9', '己丑大运，干支皆为食神。'))
        self.assertTrue(self.errors('dayun', 'cycle9', '己丑大运，干支皆为正官。'))

    def test_date_ranges_and_signs(self):
        self.assertFalse(self.errors('wealth', 'dates', '2028戊申至2032壬子，2034甲寅。'))
        for dates in ('2032至2034年', '2032壬子年至2034甲寅年', '2032–2034年', '2032至2027年'):
            self.assertTrue(self.errors('wealth', 'dates', dates), dates)
        self.assertFalse(self.errors('marriage', 'animals', '子鼠、巳蛇、酉鸡'))
        self.assertTrue(self.errors('marriage', 'animals', '子鸡、巳鼠、酉蛇'))
        self.assertTrue(self.errors('marriage', 'animals', '属鼠、属蛇'))


if __name__ == '__main__':
    unittest.main()
