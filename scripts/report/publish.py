"""将已校验的同一份文字排为离线长页、Markdown 和可打印的分篇/合订本。"""

from __future__ import annotations

import struct
import warnings
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from .. import render_pdf
from . import CLOSINGS, NOTICE, TITLES
from .edition import ROOT, Invalid, replace_file
from .icons import icon
from .layout import age_title, outline

CSS = ROOT / 'templates' / 'report.css'
LISTS = {'good', 'warn', 'tips', 'exam'}
SUBJECT = '命主'


def _block(b, obj, f):
    title = escape(b.title)
    if b.key.startswith('time'):
        prefix, suffix = title.rsplit('，', 1)
        title = prefix + '，<span class="pair">' + suffix + '</span>'
    if b.style == 'group':
        return f'<h3 class="group">{title}</h3>'
    value = obj[b.key]
    items = [escape(t) for t in (value if b.count != 1 else [value])]
    content = ''.join('<p>' + s + '</p>' for s in items)
    if b.style in ('now', 'cycle'):
        row = f['十步大运'][int(b.key.removeprefix('cycle')) - 1]
        tag = '<small>（当前大运）</small>' if b.style == 'now' else ''
        chars = ','.join(row['干支'])
        return (f'<div class="cycle {b.style if tag else "other"}"><h3>{age_title(row)}{tag}</h3>'
                f'<strong>{chars}</strong>{content}</div>')
    if b.style == 'line':
        return f'<p class="short"><b>{title}：</b>{items[0]}</p>'
    if b.style in LISTS or b.style == 'tags':
        listing = '<ul>' + ''.join(f'<li>{t}</li>' for t in items) + '</ul>'
        if b.style == 'tags':
            return f'<div class="card tags"><h4>{title}：</h4>{listing}</div>'
        return f'<div class="list {b.style}"><h3>{icon(b.style)}{title}</h3>{listing}</div>'
    if b.style in ('plus', 'minus', 'sub'):
        return f'<div class="card {b.style}"><h4>{title}</h4>{content}</div>'
    heading = f'<h3>{title}</h3>' if title else ''
    return f'<div class="{b.style}">{heading}{content}</div>'


def _pillars(f):
    return ' '.join(p['干支'] for p in f['四柱'].values())


def article(key, f, obj):
    header = (f'<header><h1>{TITLES[key]}</h1><div class="identity"><div>{SUBJECT}</div>'
              f'<div class="pillars">{_pillars(f)}</div></div></header>')
    parts = [f'<article id="{key}" class="{key}">', header]
    for ch in outline(key, f):
        parts.append(f'<section><div class="heading">{icon(ch.icon)}<div><h2>{ch.title}</h2>'
                     f'<p>{ch.note}</p></div></div><div class="rule"><b></b></div>')
        parts.extend(_block(b, obj, f) for b in ch.blocks)
        parts.append('</section>')
    parts.append(f'<footer><em>{CLOSINGS[key]}</em><small>{NOTICE}</small></footer></article>')
    return '\n'.join(parts)


def document(title, articles):
    nav = ''
    if len(articles) > 1:
        links = ''.join(f'<a class="{k}" href="#{k}">{TITLES[k][:-4]}</a>' for k in articles)
        nav = f'<nav aria-label="报告目录">{links}</nav>'
    return ('<!doctype html>\n<html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{escape(title)}</title><style>{CSS.read_text(encoding="utf8")}</style></head>'
            f'<body>{nav}<main>' + '\n'.join(articles.values()) + '</main></body></html>\n')


def markdown(key, f, obj):
    parts = ['# ' + TITLES[key], SUBJECT, _pillars(f)]
    for ch in outline(key, f):
        parts += ['## ' + ch.title, ch.note]
        for b in ch.blocks:
            if b.style == 'group':
                parts.append('### ' + b.title)
                continue
            if b.style == 'line':
                parts.append('**' + b.title + '：**' + escape(obj[b.key]))
                continue
            if b.title:
                prefix = '#### ' if b.style in ('sub', 'plus', 'minus', 'tags') else '### '
                parts.append(prefix + b.title + ('（当前大运）' if b.style == 'now' else ''))
            value = obj[b.key]
            if b.style in LISTS or b.style == 'tags':
                parts.append('\n'.join('- ' + escape(t) for t in value))
            else:
                parts.extend(escape(s) for s in (value if b.count != 1 else [value]))
    parts.extend([CLOSINGS[key], NOTICE])
    return '\n\n'.join(parts) + '\n'


def _bookmarks(path, keys, f):
    """可选增强。按印出的实际位置定位，包含同名章节和十步大运。"""
    try:
        import pymupdf
    except ImportError:
        return
    targets = []
    for key in keys:
        targets.append((1, TITLES[key], TITLES[key]))
        for chapter in outline(key, f):
            targets.append((2, chapter.title, chapter.title))
        if key == 'dayun':
            for row in f['十步大运']:
                age = age_title(row)
                suffix = '（当前大运）' if row['位置'] == '当前' else ''
                targets.append((3, age, age + '，' + row['干支'] + suffix))
    with pymupdf.open(path) as doc:
        page, y = 0, -1
        toc = []
        for level, find, label in targets:
            while page < len(doc):
                hit = next((r for r in doc[page].search_for(find) if r.y0 > y), None)
                if hit is not None:
                    y = hit.y0
                    target = {'kind': pymupdf.LINK_GOTO, 'page': page,
                              'to': pymupdf.Point(0, max(0, y - 24)), 'zoom': 0}
                    toc.append([level, label, page + 1, target])
                    break
                page, y = page + 1, -1
            else:
                warnings.warn(f'{path.name} 中未找到“{find}”，请核对打印字体与章节。已保留原始打印件。')
                return
        doc.set_toc(toc, collapse=2)
        doc.saveIncr()


def _images(stage, keys):
    """用手机宽度和两倍像素密度截取分篇网页，避免把合订本目录和换页带入长图。"""
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError as exc:
        raise Invalid('长图需要安装 Playwright 与其 Chromium 浏览器') from exc
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={'width': 390, 'height': 860}, device_scale_factor=2)
            for key in keys:
                title = TITLES[key]
                page.goto((stage / (title + '.html')).as_uri())
                height = page.locator('body').evaluate('(body) => body.scrollHeight')
                data = page.screenshot(full_page=True, animations='disabled', type='png')
                width, pixels = struct.unpack('>II', data[16:24])
                if width != 780 or pixels < 2 * height:
                    raise Invalid(f'{title} 长图宽度异常或未截取完整')
                (stage / (title + '.png')).write_bytes(data)
            browser.close()
    except Error as exc:
        raise Invalid('长图导出失败，请检查 Playwright 的 Chromium 是否可用。' + str(exc)) from exc


def publish(folder, f, replies, *, pdf=False, browser=None, images=False):
    versions, pages = {}, {}
    for k, obj in replies.items():
        page = article(k, f, obj)
        pages[k] = page
        versions[TITLES[k]] = (document(TITLES[k], {k: page}), markdown(k, f, obj))
    if len(pages) > 1:
        title = '八字分析报告合订本'
        versions[title] = (document(title, pages), '\n---\n\n'.join(m for _, m in versions.values()))
    app = render_pdf.find_browser(browser) if pdf else None
    if pdf and not app:
        raise Invalid('未找到可打印 PDF 的浏览器，可通过 --browser 指定 Chrome 或 Edge')
    folder = Path(folder).resolve()
    output = folder / '成品'
    output.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=folder, prefix='print_') as d:
        stage = Path(d)
        for title, (html, md) in versions.items():
            html_path = stage / (title + '.html')
            html_path.write_text(html, encoding='utf8')
            (stage / (title + '.md')).write_text(md, encoding='utf8')
            if app:
                path = stage / (title + '.pdf')
                render_pdf.print_to_pdf(app, html_path, path)
                if not path.read_bytes().startswith(b'%PDF-'):
                    raise Invalid(f'{title} 打印结果无效')
                _bookmarks(path, [k for k in pages if title == TITLES[k]] or list(pages), f)
        if images:
            _images(stage, pages)
        for path in list(stage.iterdir()):
            replace_file(path, output / path.name)
    return output
