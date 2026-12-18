"""生成整体、大运、事业、学业、姻缘和财运分析报告。"""

from .. import bazi_core as core

TITLES = {
    'overall': '整体分析报告', 'dayun': '大运分析报告', 'career': '事业分析报告',
    'study': '学业分析报告', 'marriage': '姻缘分析报告', 'wealth': '财运分析报告',
}
CLOSINGS = {
    'overall': '命由天定，运由己造', 'dayun': '时运轮转，把握当下',
    'career': '祝您事业有成，财源广进', 'study': '愿您的求学之路，步步高升',
    'marriage': '愿您的爱情之路，繁花似锦', 'wealth': '愿您财运亨通，金玉满堂',
}
NOTICE = '免责声明：以上内容均由AI生成，仅供娱乐参考，无任何现实指导意义'
