"""python -m scripts.yuxu prepare | generate | check | render"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from urllib import error, parse, request

from . import TITLES, core, edition, facts


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise edition.Invalid('拒绝转发包含命盘和密钥的请求，请直接指定最终地址')


def complete(endpoint, model, secret, messages):
    """只调用用户明确指定的 Chat Completions 地址。非本机服务必须使用 HTTPS。"""
    url = parse.urlsplit(endpoint)
    if (not url.hostname or url.username or url.password or url.query or url.fragment or
            not (url.scheme == 'https' or url.scheme == 'http' and url.hostname in ('localhost', '127.0.0.1', '::1'))):
        raise edition.Invalid('模型地址应为 HTTPS 或本机 HTTP，且不能在地址中带凭据')
    payload = {'model': model, 'messages': messages, 'stream': False,
               'response_format': {'type': 'json_object'}}
    headers = {'Content-Type': 'application/json'}
    if secret:
        headers['Authorization'] = 'Bearer ' + secret
    data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    req = request.Request(endpoint, data=data, headers=headers, method='POST')
    try:
        with request.build_opener(NoRedirect()).open(req, timeout=360) as resp:
            packet = edition.parse(resp.read().decode('utf8'))
        first = packet['choices'][0]
        if first.get('finish_reason') == 'length':
            raise edition.Invalid('模型输出被截断，请提高服务端输出长度后续写')
        content = first['message']['content']
        if not isinstance(content, str):
            raise edition.Invalid('模型没有返回文字正文')
        return content
    except error.HTTPError as exc:
        raise edition.Invalid(f'模型服务返回 HTTP {exc.code}，已通过的专题保留') from exc
    except (KeyError, TypeError, IndexError, error.URLError, TimeoutError) as exc:
        raise edition.Invalid(f'服务不可用或返回格式错误（{type(exc).__name__}）') from exc


def generate(folder, m, f, args):
    secret = os.environ.get(args.key_env)
    if not secret and parse.urlsplit(args.endpoint).hostname not in ('localhost', '127.0.0.1', '::1'):
        raise edition.Invalid('未配置 ' + args.key_env + ' 环境变量')
    for key, token in m['jobs'].items():
        target = folder / 'replies' / (key + '.json')
        if target.exists():
            edition.check(key, f, token, edition.load(target))
            continue
        messages = edition.load(folder / 'requests' / (key + '.json'))
        for attempt in range(args.repairs + 1):
            answer = complete(args.endpoint, args.model, secret, messages)
            try:
                obj = edition.parse(answer)
                edition.check(key, f, token, obj)
            except edition.Invalid as exc:
                if attempt == args.repairs:
                    raise
                messages += [{'role': 'assistant', 'content': answer},
                             {'role': 'user', 'content': f'校验未通过，{exc}。修正后重新输出完整 JSON。'}]
            else:
                edition.save(target, obj)
                print('已校验', TITLES[key], flush=True)
                break


def parser():
    p = argparse.ArgumentParser(description='由四柱事实、六篇独立提示词生成玉虚宫式中文报告')
    sub = p.add_subparsers(dest='command', required=True)
    a = sub.add_parser('prepare', help='离线排盘，输出各篇写作请求')
    a.add_argument('-d', '--date', required=True, help='出生北京时间，YYYY-MM-DD HH:MM')
    a.add_argument('-g', '--gender', required=True, choices=['男', '女'])
    a.add_argument('-l', '--location', help='城市名，省略经度和城市时不校正真太阳时')
    a.add_argument('--longitude', type=float)
    a.add_argument('--dst', choices=['clock', 'standard'])
    a.add_argument('--as-of', help='查询北京时间，缺省取当前')
    a.add_argument('--only', default='全部', help='专题名，以逗号分隔')
    a.add_argument('-o', '--out', dest='folder', type=Path, required=True)
    for key, help_text in [('check', '核对全部正文'), ('render', '导出网页版、Markdown 及可选 PDF'),
                           ('generate', '发送各篇命盘与提示词到明确指定的模型服务并导出')]:
        b = sub.add_parser(key, help=help_text)
        b.add_argument('folder', type=Path)
        if key == 'generate':
            b.add_argument('--endpoint', required=True, help='完整的 Chat Completions URL')
            b.add_argument('--model', required=True)
            b.add_argument('--key-env', default='YUXU_API_KEY', help='密钥环境变量名')
            b.add_argument('--repairs', type=int, choices=range(4), default=1, help='失败时允许的改稿次数')
        if key != 'check':
            b.add_argument('--pdf', action='store_true', help='同时导出 PDF')
            b.add_argument('--images', action='store_true', help='同时导出各篇高清 PNG 长图')
            b.add_argument('--browser', help='本机 Chrome 或 Edge 可执行文件路径')
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    folder = args.folder.resolve()
    try:
        if args.command == 'prepare':
            birth = core.resolve_birth_time(args.date, args.location, args.longitude, args.dst)
            for note in birth.warnings:
                print(note, file=sys.stderr)
            chart = core.build_chart(birth, args.gender)
            f = facts.build(chart, core.parse_as_of(args.as_of))
            m = edition.prepare(folder, f, edition.modules(args.only))
            print('四柱', ' '.join(chart.pillars), '查询北京时间', f['查询北京时间'])
            print('已生成', len(m['jobs']), '份写作请求，尚未撰写正文', folder / 'requests')
            return 0
        m, f = edition.open_book(folder)
        if args.command == 'generate':
            generate(folder, m, f, args)
        replies, audit = edition.read_replies(folder, m, f)
        edition.save(folder / 'audit.json', audit)
        for key, stats in audit.items():
            print(TITLES[key], stats['栏目'], '栏', stats['正文字符'], '字', '，'.join(stats['复核提示']) or '通过')
        if args.command != 'check':
            from .publish import publish
            print('已导出', publish(folder, f, replies, pdf=args.pdf, browser=args.browser, images=args.images))
        return 0
    except (ValueError, OSError) as exc:
        print('未完成，' + str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
