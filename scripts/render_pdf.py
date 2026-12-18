"""用本机 Edge 或 Chrome 打印报告网页。"""

import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

BROWSER_CANDIDATES = [
    # Windows
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
    r'C:\Program Files\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
    os.path.expandvars(r'%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe'),
    # macOS
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
]
BROWSER_NAMES = ['msedge', 'google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'microsoft-edge']


def find_browser(explicit=None):
    if explicit:
        return explicit if Path(explicit).exists() else None
    for p in BROWSER_CANDIDATES:
        if p and Path(p).exists():
            return p
    for name in BROWSER_NAMES:
        found = shutil.which(name)
        if found:
            return found
    return None


def _pdf_signature(pdf_path):
    p = Path(pdf_path)
    if not p.exists():
        return None
    st = p.stat()
    return (st.st_mtime_ns, st.st_size)


def print_to_pdf(browser, html_path, pdf_path, wait_seconds=90):
    # 启动器有时先于打印进程退出。等待文件更新且大小稳定，避免读到旧文件或半份 PDF。
    before = _pdf_signature(pdf_path)
    user_data = tempfile.mkdtemp(prefix='bazi_pdf_')
    try:
        cmd = [
            browser, '--headless=new', '--disable-gpu', '--no-first-run',
            '--no-default-browser-check', f'--user-data-dir={user_data}',
            '--no-pdf-header-footer', f'--print-to-pdf={pdf_path}',
            Path(html_path).resolve().as_uri(),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                                errors='replace', timeout=180)
        deadline = time.monotonic() + wait_seconds
        last = None
        while time.monotonic() < deadline:
            sig = _pdf_signature(pdf_path)
            if sig and sig != before and sig[1] > 0:
                if sig == last:
                    return
                last = sig
            time.sleep(1)
    except subprocess.TimeoutExpired as exc:
        raise OSError('浏览器打印超时，未更新成品') from exc
    finally:
        shutil.rmtree(user_data, ignore_errors=True)
    raise OSError(f'错误：浏览器没有生成新的 PDF（等待 {wait_seconds} 秒）。\n{result.stderr[-1500:]}')
