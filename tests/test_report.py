"""新体例的公式、编排与服务协议测试。合成填充段只用于测试接口，不是报告示例。"""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts.pack_skill import pack
from scripts.report import core, edition, facts, layout, publish, TITLES
from scripts.report import __main__ as cli


AT = core.parse_as_of('2026-12-17')


def chart(date='1995-04-16 15:25', gender='女'):
    return core.build_chart(core.resolve_birth_time(date), gender, 10)


def fixture(key, f):
    token, _ = edition.request(key, f)
    obj = {'_chart': token}
    for b in layout.fields(layout.outline(key, f)):
        values = []
        for i in range(b.count):
            mark = b.key + chr(65 + i)
            if b.key.startswith(('time', 'cycle')):
                mark += b.title.split('，')[-1][:2]
            if b.key == 'animals':
                mar = f['姻缘']
                mark += mar['六合'] + ''.join(mar['三合另两支'])
            if b.style == 'line':
                v = '忌' if b.key == 'avoid_line' else '喜用'
                mark = '、'.join(f['扶抑调候候选'][v])
            elif b.style != 'tags':
                mark += '文' * (b.size - len(mark))
            values.append(mark)
        obj[b.key] = values[0] if b.count == 1 else values
    return obj


class FactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chart = chart()
        cls.f = facts.build(cls.chart, AT)

    def test_only_formula_layer(self):
        for name in ('qi_entries', 'day_master_support', 'group_score', 'detect_key_signals',
                     'build_year_row', 'verify_events'):
            self.assertFalse(hasattr(core, name), name)
        self.assertEqual(self.f, facts.build(self.chart, AT))

    def test_real_calendar_separate_storage_and_visible(self):
        self.assertEqual(self.chart.pillars, ['乙亥', '庚辰', '丁丑', '戊申'])
        self.assertEqual(self.f['十神分布']['正财']['透'], ['月干庚'])
        self.assertEqual(self.f['十神分布']['偏财']['藏'], ['日支丑余气辛'])
        self.assertEqual(self.f['十神分布']['比肩']['透'], [])
        self.assertEqual(self.f['财星与财库']['财库'], '丑')
        self.assertEqual(self.f['财星与财库']['四库所见'], ['辰', '丑'])
        self.assertTrue(self.f['财星与财库']['原局有财库'])
        self.assertEqual(self.f['财星与财库']['同柱生财'], ['时柱戊伤官生同支申中庚正财'])

    def test_ten_day_masters_phases_and_stars(self):
        first = core.parse_clock('2001-01-02 02:30')
        seen = set()
        for n in range(10):
            c = chart(core.timestamp(first + timedelta(days=n)), '男')
            dm = c.day_gz[0]
            seen.add(dm)
            self.assertEqual(facts._phase(dm, facts.LunarUtil.LU[dm]), '临官')
            self.assertEqual(len({facts._phase(dm, z) for z in core.ZHI12}), 12)
            self.assertEqual(set(facts._stars(c)), set(core.PILLAR_POS))
            pillars, ten = facts._positions(c)
            self.assertEqual(sum(len(s['透']) for s in ten.values()), 3)
            self.assertEqual(len(ten), 10)
            for pos, gz in zip(core.PILLAR_POS, c.pillars):
                self.assertEqual([v[0] for v in pillars[pos]['藏干依次']], list(core.ZHI_CANGGAN[gz[1]]))
        self.assertEqual(seen, set(core.GAN10))
        self.assertEqual(facts._phase('癸', '丑'), '冠带')
        self.assertEqual(facts._phase('癸', '亥'), '帝旺')

    def test_both_void_anchors_point_to_hour(self):
        for ref in ('年柱', '日柱'):
            self.assertEqual(self.f['旬空'][ref], {'旬空': '申酉', '落位': ['时支申']})
        self.assertEqual(self.f['姻缘']['配偶星'], ['正官', '七杀'])
        self.assertEqual(self.f['姻缘']['三合另两支'], ['巳蛇', '酉鸡'])
        self.assertEqual(facts._marriage(chart(gender='男'))['配偶星'], ['正财', '偏财'])

    def test_repeat_branch_not_deduplicated(self):
        c = chart('2001-01-02 02:30', '男')
        bonds = facts._bond_titles(core.internal_relations(c))
        self.assertIn('月柱子与日柱丑相合', bonds)
        self.assertIn('月柱子与时柱丑相合', bonds)
        self.assertIn('本命局无地支相冲', bonds)
        c = chart('2001-01-08 02:30', '男')
        self.assertEqual(facts._bond_titles(core.internal_relations(c)),
                         ['月柱丑与日柱未相冲', '日柱未与时柱丑相冲'])

    def test_absent_money_and_doubt(self):
        c = chart('2001-01-09 02:30', '男')
        strength = facts._strength(c)
        money = facts._finance(c, strength, facts._positions(c)[1])
        self.assertFalse(money['财透'] or money['财藏'] or money['同柱生财'])
        self.assertEqual(money['财库'], '戌')
        self.assertFalse(money['原局有财库'])
        self.assertIn('待辨', strength['扶抑'])
        self.assertIn('暂按', strength['取用前提'])

    def test_strong_and_weak_opportunity_reasons_differ(self):
        self.assertEqual(self.f['扶抑调候候选']['扶抑'], '身弱')
        by_year = {r['年']: r for r in self.f['流年及财运候选']}
        self.assertIn('印比扶身', by_year[2026]['财运机遇依据'][0])
        self.assertIn('身弱财临', by_year[2029]['避险依据'][0])
        self.assertTrue(by_year[2034]['财运机遇依据'] and by_year[2034]['避险依据'])
        f = facts.build(chart('2001-01-06 02:30', '男'), AT)
        self.assertEqual(f['扶抑调候候选']['扶抑'], '身强')
        self.assertFalse(any('印比扶身' in ''.join(r['财运机遇依据']) for r in f['流年及财运候选']))

    def test_switch_and_spring_boundaries(self):
        at = self.chart.dayun[3].start
        parts = [r for r in self.f['流年及财运候选'] if r['年'] == at.year]
        self.assertEqual([r['当段大运'] for r in parts], ['癸未', '甲申'])
        self.assertEqual(parts[0]['止前'], core.timestamp(at))
        self.assertEqual(parts[1]['始'], parts[0]['止前'])
        for delta, expected in ((-1, '癸未'), (0, '甲申'), (1, '甲申')):
            f = facts.build(self.chart, at + timedelta(seconds=delta))
            self.assertEqual([r['干支'] for r in f['十步大运'] if r['位置'] == '当前'], [expected])
            self.assertEqual(f['流年及财运候选'][0]['当段大运'], expected)
        for delta, year in ((-1, 2026), (0, 2027)):
            t = core.lichun(2027) + timedelta(seconds=delta)
            self.assertEqual(facts.build(self.chart, t)['流年及财运候选'][0]['年'], year)

    def test_unstarted_and_final_cycles(self):
        cases = [(self.chart.birth.standard, 3, 0), (self.chart.dayun[-1].start, 1, 1),
                 (self.chart.dayun[-1].end, 0, 0)]
        for t, count, now in cases:
            f = facts.build(self.chart, t)
            blocks = layout.fields(layout.outline('wealth', f))
            self.assertEqual(sum(b.key.startswith('time') for b in blocks), count)
            self.assertEqual(sum(b.style == 'now' for b in layout.fields(layout.outline('dayun', f))), now)
        with self.assertRaises(core.InputError):
            facts.build(self.chart, self.chart.birth.standard - timedelta(seconds=1))

    def test_no_guess_on_insufficient_cycle_count(self):
        c = chart()
        c.dayun.pop()
        with self.assertRaises(core.InputError):
            facts.build(c, AT)


class EditionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = facts.build(chart(), AT)

    def setUp(self):
        storage = TemporaryDirectory()
        self.addCleanup(storage.cleanup)
        self.root = Path(storage.name)

    def test_six_distinct_requests_with_shared_facts(self):
        m = edition.prepare(self.root, self.f, list(TITLES))
        self.assertEqual(set(m), {'version', 'facts_id', 'jobs'})
        self.assertEqual(len(set(m['jobs'].values())), 6)
        self.assertEqual(edition.open_book(self.root), (m, self.f))
        for key, token in m['jobs'].items():
            req = edition.load(self.root / 'requests' / (key + '.json'))
            self.assertEqual([i['role'] for i in req], ['system', 'user'])
            self.assertIn('正文不写姓名、网名或账号', req[0]['content'])
            body = json.loads(req[1]['content'])
            self.assertEqual(body['_chart'], token)
            self.assertEqual(body['命盘'], self.f)
            self.assertEqual(body['篇名'], TITLES[key])
            self.assertNotIn('name', body)
            self.assertNotIn('1995-04-16', str(req))
        with self.assertRaises(edition.Invalid):
            edition.prepare(self.root, self.f, ['career'])

    def test_request_without_legacy_source_or_examples(self):
        source = edition.ROOT / 'scripts'
        scripts = self.root / 'scripts'
        scripts.mkdir()
        for mod in ('bazi_core.py', 'render_pdf.py'):
            shutil.copy(source / mod, scripts)
        shutil.copytree(source / 'report', scripts / 'report', ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copytree(edition.PROMPTS, self.root / 'prompts/report')
        result = subprocess.run([sys.executable, '-m', 'scripts.report', 'prepare',
                                 '-d', '1995-04-16 15:25', '-g', '女', '--as-of', '2026-12-17',
                                 '-o', 'batch'], cwd=self.root, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        m, f = edition.open_book(self.root / 'batch')
        self.assertEqual(len(m['jobs']), 6)
        self.assertEqual(f, self.f)

    def test_changed_facts_or_messages_fail_closed(self):
        edition.prepare(self.root, self.f, ['career'])
        target = self.root / 'facts.json'
        f = edition.load(target)
        f['性别'] = '男'
        edition.save(target, f)
        with self.assertRaisesRegex(edition.Invalid, '指纹'):
            edition.open_book(self.root)
        edition.save(target, self.f)
        edition.save(self.root / 'requests/career.json', [])
        with self.assertRaisesRegex(edition.Invalid, '变动'):
            edition.open_book(self.root)

    def test_temporary_windows_file_lock(self):
        source, target = self.root / 'temporary', self.root / 'facts.json'
        error = PermissionError('temporary')
        error.winerror = 5
        with patch.object(Path, 'replace', side_effect=[error, None]) as rename:
            with patch.object(edition, 'sleep') as delay:
                edition.replace_file(source, target)
        self.assertEqual(rename.call_count, 2)
        delay.assert_called_once()
        with patch.object(Path, 'replace', side_effect=PermissionError('permanent')):
            with self.assertRaises(PermissionError):
                edition.replace_file(source, target)

    def test_titles_card_counts_and_distinct_voices(self):
        self.assertEqual(TITLES['marriage'], '姻缘分析报告')
        for key, expected in [('overall', 6), ('dayun', 1), ('career', 5), ('study', 5),
                              ('marriage', 5), ('wealth', 5)]:
            chapters = layout.outline(key, self.f)
            self.assertEqual(len(chapters), expected)
            blocks = layout.fields(chapters)
            self.assertEqual(len({b.key for b in blocks}), len(blocks))
            times = [b for b in blocks if b.key.startswith('time')]
            self.assertEqual(len(times), dict(wealth=3, career=3, marriage=2, study=2).get(key, 0))
            for b in times:
                self.assertEqual(b.title.startswith('【'), key == 'wealth')
            if key == 'dayun':
                self.assertEqual(len(blocks), 10)
                self.assertEqual([b.style for b in blocks].count('now'), 1)
                self.assertGreater(blocks[2].size, 2 * blocks[0].size)

    def test_no_case_markers_in_instructions(self):
        for p in edition.PROMPTS.glob('*.md'):
            text = p.read_text(encoding='utf8')
            self.assertNotRegex(text, r'\d{4}')
            for forbidden in [*core.JIAZI, 'SKILL.md', '命主档案']:
                self.assertNotIn(forbidden, text)

    def test_portable_package_has_only_used_formulas(self):
        target = pack(self.root / 'test.skill')
        with ZipFile(target) as z:
            engine = z.read('bazi-analysis/scripts/bazi_core.py').decode('utf8')
            for name in ('QI_WEIGHTS', 'detect_key_signals', 'verify_events', 'score_events', 'S_REVIEW'):
                self.assertNotIn(name, engine)
            for name in z.namelist():
                self.assertNotRegex(name, r'命主档案|/tests/|/replies/|/reports/|/bazi_(profile|wealth)')
            z.extractall(self.root)
        result = subprocess.run([sys.executable, '-m', 'scripts.report', 'prepare',
                                 '-d', '1995-04-16 15:25', '-g', '女', '--as-of', '2026-12-17',
                                 '-o', 'trial'], cwd=self.root / 'bazi-analysis', capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        m, f = edition.open_book(self.root / 'bazi-analysis/trial')
        self.assertEqual(f, self.f)
        self.assertEqual(list(m['jobs']), list(TITLES))

    def test_hour_change_alters_report_and_rejects_other_draft(self):
        f = facts.build(chart('1995-04-16 13:25'), AT)
        self.assertNotEqual(f['四柱']['时柱'], self.f['四柱']['时柱'])
        self.assertNotEqual(f['财星与财库']['同柱生财'], self.f['财星与财库']['同柱生财'])
        token, _ = edition.request('wealth', self.f)
        with self.assertRaisesRegex(edition.Invalid, '_chart'):
            edition.check('wealth', self.f, token, fixture('wealth', f))

    def test_input_markers(self):
        self.assertEqual(edition.modules('财运,婚姻、姻缘'), ['wealth', 'marriage'])
        with self.assertRaises(edition.Invalid):
            edition.modules('资料')
        with self.assertRaisesRegex(edition.Invalid, '重复键'):
            edition.parse('{"k":1,"k":2}')
        with self.assertRaises(edition.Invalid):
            edition.prepare(self.root, self.f, [])

    def test_rejects_wrong_facts_counts_and_overbroad_year_range(self):
        good = fixture('wealth', self.f)
        changes = [
            ('_chart', 'wrong'), ('source', '原局辛金正财透干'), ('source', '财星为木'),
            ('source', '日主为癸水'), ('source', '月柱乙巳'), ('source', '申中藏丁'),
            ('source', '日主身强'), ('source', '财库为戌'), ('source', '原局偏财辛金明透'),
            ('source', '2029庚午年'), ('source', '当前行乙酉大运'), ('source', '丑本气正印'),
            ('source', '【待】'), ('source', '】反了【'), ('source', '承诺稳赚'),
            ('dates', '2032至2034年'), ('dates', '2033年'), ('dates', '2026年'),
            ('time1', ['重复']), ('time1', ['癸未大运36岁至45岁' + '文' * 80, '任' * 80]),
            ('industries', ['教育'] * 12), ('steps', []), ('favor', '金、水'), ('avoid_line', '木、火')]
        for field, change in changes:
            with self.subTest(field=field, change=change):
                draft = deepcopy(good)
                if isinstance(change, str) and field in ('source', 'dates'):
                    change += draft[field]
                draft[field] = change
                with self.assertRaises(edition.Invalid):
                    edition.check('wealth', self.f, good['_chart'], draft)
        good['other'] = ''
        del good['work']
        with self.assertRaisesRegex(edition.Invalid, '缺少'):
            edition.check('wealth', self.f, good['_chart'], good)

    def test_rejects_wrong_sex_and_mismatched_cycle(self):
        for key, slot, fragment in [('marriage', 'palace', '男命'), ('marriage', 'wish', '夫妻宫在亥'),
                                    ('dayun', 'cycle2', '您')]:
            obj = fixture(key, self.f)
            obj[slot] = fragment + obj[slot]
            with self.assertRaises(edition.Invalid):
                edition.check(key, self.f, obj['_chart'], obj)
        obj = fixture('dayun', self.f)
        obj['cycle2'] = '五' * 170
        with self.assertRaisesRegex(edition.Invalid, '点明'):
            edition.check('dayun', self.f, obj['_chart'], obj)

    def test_ten_god_reference_and_error_location_in_complete_drafts(self):
        for topic, slot in [('overall', 'base'), ('dayun', 'cycle1'), ('career', 'self'),
                            ('study', 'self'), ('marriage', 'self'), ('wealth', 'source')]:
            with self.subTest(topic=topic):
                draft = fixture(topic, self.f)
                draft[slot] = '乙木偏印为丁火所喜。' + draft[slot]
                edition.check(topic, self.f, draft['_chart'], draft)
                draft[slot] = draft[slot].replace('乙木偏印', '乙木正印')
                with self.assertRaisesRegex(edition.Invalid, slot + ' 十神不符.*乙木偏印') as exc:
                    edition.check(topic, self.f, draft['_chart'], draft)
                self.assertNotIn('丁火比肩', str(exc.exception))
        draft = fixture('wealth', self.f)
        draft['time1'][1] += '乙木偏印为丁火所喜，丁火是偏印。'
        with self.assertRaisesRegex(edition.Invalid, 'time1 第2项 十神不符.*丁火比肩'):
            edition.check('wealth', self.f, draft['_chart'], draft)
        draft = fixture('wealth', self.f)
        draft['time1'][1] += '乙木偏印为丁火所忌。'
        audit = edition.check('wealth', self.f, draft['_chart'], draft)
        self.assertTrue(any('time1 第2项' in n and '取喜用木、火' in n for n in audit['复核提示']))

    def test_end_to_end_anonymous_headers_and_escape(self):
        m = edition.prepare(self.root, self.f, list(TITLES))
        for key in TITLES:
            obj = fixture(key, self.f)
            if key == 'wealth':
                obj['source'] += '甲&乙'
            edition.save(self.root / 'replies' / (key + '.json'), obj)
        replies, audit = edition.read_replies(self.root, m, self.f)
        self.assertEqual(audit['wealth']['段及条目'], 62)
        out = publish.publish(self.root, self.f, replies)
        self.assertEqual(len(list(out.glob('*.html'))), 7)
        self.assertEqual(len(list(out.glob('*.md'))), 7)
        page = (out / '八字分析报告合订本.html').read_text(encoding='utf8')
        md = (out / '八字分析报告合订本.md').read_text(encoding='utf8')
        self.assertIn('甲&amp;乙', page)
        self.assertIn('甲&amp;乙', md)
        self.assertEqual(page.count('<div class="identity"><div>命主</div>'), 6)
        self.assertEqual(md.count('\n\n命主\n\n'), 6)
        self.assertEqual(page.count('当前大运）'), 1)
        self.assertEqual(page.count('<article '), 6)
        self.assertEqual(page.count('<footer>'), 6)
        self.assertNotIn('_chart', page + md)
        for key, title in TITLES.items():
            self.assertIn('href="#' + key + '"', page)
            self.assertIn('# ' + title + '\n\n命主\n\n', md)
            self.assertIn('<div class="identity"><div>命主</div>', (out / (title + '.html')).read_text(encoding='utf8'))

    def test_render_old_batch_ignores_stored_nickname(self):
        m = edition.prepare(self.root, self.f, ['wealth'])
        m['name'] = '试排用网名'
        edition.save(self.root / 'manifest.json', m)
        edition.save(self.root / 'replies/wealth.json', fixture('wealth', self.f))
        with redirect_stdout(StringIO()):
            self.assertEqual(cli.main(['render', str(self.root)]), 0)
        for path in (self.root / '成品').iterdir():
            text = path.read_text(encoding='utf8')
            self.assertNotIn(m['name'], text)
            self.assertIn('命主', text)

    def test_cli_failure_does_not_publish(self):
        edition.prepare(self.root, self.f, ['career'])
        capture = StringIO()
        with redirect_stderr(capture):
            result = cli.main(['render', str(self.root)])
        self.assertEqual(result, 2)
        self.assertIn('career.json', capture.getvalue())
        self.assertFalse((self.root / '成品').exists())

    def test_no_unapproved_url_or_plain_remote_http(self):
        for address in ['http://example.invalid', 'ftp://127.0.0.1/chat',
                        'https://user:secret@example.invalid', 'https://example.invalid/?key=secret']:
            with self.assertRaises(edition.Invalid):
                cli.complete(address, 'fixture', '', [])

    def test_local_chat_protocol_repair_and_resume(self):
        seen = []
        packet = fixture('study', self.f)
        m = edition.prepare(self.root, self.f, ['study'])
        edition.save(self.root / 'manifest.json', {**m, 'name': 'private_name'})

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['content-length'])))
                seen.append(body)
                answer = '{}' if len(seen) == 1 else json.dumps(packet, ensure_ascii=False)
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                reply = {'choices': [{'message': {'content': answer}, 'finish_reason': 'stop'}]}
                self.wfile.write(json.dumps(reply).encode('utf8'))

        with HTTPServer(('127.0.0.1', 0), Handler) as server:
            th = threading.Thread(target=server.serve_forever, daemon=True)
            th.start()
            try:
                endpoint = f'http://127.0.0.1:{server.server_port}/v1/chat/completions'
                args = ['generate', str(self.root), '--endpoint', endpoint, '--model', 'fixture',
                        '--key-env', 'NONEXISTENT_TEST_KEY']
                with redirect_stdout(StringIO()):
                    self.assertEqual(cli.main(args), 0)
                    self.assertEqual(cli.main(args), 0)
            finally:
                server.shutdown()
                th.join()
        self.assertEqual(len(seen), 2)
        self.assertEqual([len(x['messages']) for x in seen], [2, 4])
        self.assertEqual(seen[0]['response_format'], {'type': 'json_object'})
        self.assertNotIn('private_name', str(seen))
        self.assertTrue((self.root / '成品/学业分析报告.html').exists())


if __name__ == '__main__':
    unittest.main()
