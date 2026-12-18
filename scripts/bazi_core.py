"""四柱、大运、流年分段和干支关系的基础公式。

公历输入按北京时间解释。年柱、月柱和起运以北京标准时间与节气比较。
提供经度时，日柱与时柱使用真太阳时。零时换日，晚子时按当天日干起时。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from itertools import combinations

try:
    from lunar_python import Solar
except ImportError as exc:  # 不自动安装：依赖版本需锁定
    raise ImportError('缺少依赖 lunar_python（已验证版本 1.4.8）。请先运行：pip install -r requirements.txt') from exc

BEIJING_TZ = timezone(timedelta(hours=8))


class InputError(ValueError):
    """输入不合法，或需要用户补充信息才能继续（不做猜测）。"""


# ============ 基础表 ============
GAN10 = ['甲', '乙', '丙', '丁', '戊', '己', '庚', '辛', '壬', '癸']
ZHI12 = ['子', '丑', '寅', '卯', '辰', '巳', '午', '未', '申', '酉', '戌', '亥']
JIAZI = [GAN10[i % 10] + ZHI12[i % 12] for i in range(60)]
YANG_GAN = {'甲', '丙', '戊', '庚', '壬'}
PILLAR_POS = ['年柱', '月柱', '日柱', '时柱']

# 五鼠遁：日干 → 子时天干
WUSHUDUN = {
    '甲': '甲', '己': '甲', '乙': '丙', '庚': '丙', '丙': '戊', '辛': '戊',
    '丁': '庚', '壬': '庚', '戊': '壬', '癸': '壬',
}

WX_MAP = {
    '甲': '木', '乙': '木', '丙': '火', '丁': '火', '戊': '土', '己': '土',
    '庚': '金', '辛': '金', '壬': '水', '癸': '水',
    '寅': '木', '卯': '木', '巳': '火', '午': '火',
    '辰': '土', '戌': '土', '丑': '土', '未': '土',
    '申': '金', '酉': '金', '亥': '水', '子': '水',
}

ZHI_CANGGAN = {
    '子': ['癸'], '丑': ['己', '癸', '辛'], '寅': ['甲', '丙', '戊'], '卯': ['乙'],
    '辰': ['戊', '乙', '癸'], '巳': ['丙', '庚', '戊'], '午': ['丁', '己'],
    '未': ['己', '丁', '乙'], '申': ['庚', '壬', '戊'], '酉': ['辛'],
    '戌': ['戊', '辛', '丁'], '亥': ['壬', '甲'],
}

QI_LAYERS = ('本气', '中气', '余气')

SST_TABLE = {
    '甲': {'甲': '比肩', '乙': '劫财', '丙': '食神', '丁': '伤官', '戊': '偏财', '己': '正财', '庚': '七杀', '辛': '正官', '壬': '偏印', '癸': '正印'},
    '乙': {'甲': '劫财', '乙': '比肩', '丙': '伤官', '丁': '食神', '戊': '正财', '己': '偏财', '庚': '正官', '辛': '七杀', '壬': '正印', '癸': '偏印'},
    '丙': {'甲': '偏印', '乙': '正印', '丙': '比肩', '丁': '劫财', '戊': '食神', '己': '伤官', '庚': '偏财', '辛': '正财', '壬': '七杀', '癸': '正官'},
    '丁': {'甲': '正印', '乙': '偏印', '丙': '劫财', '丁': '比肩', '戊': '伤官', '己': '食神', '庚': '正财', '辛': '偏财', '壬': '正官', '癸': '七杀'},
    '戊': {'甲': '七杀', '乙': '正官', '丙': '偏印', '丁': '正印', '戊': '比肩', '己': '劫财', '庚': '食神', '辛': '伤官', '壬': '偏财', '癸': '正财'},
    '己': {'甲': '正官', '乙': '七杀', '丙': '正印', '丁': '偏印', '戊': '劫财', '己': '比肩', '庚': '伤官', '辛': '食神', '壬': '正财', '癸': '偏财'},
    '庚': {'甲': '偏财', '乙': '正财', '丙': '七杀', '丁': '正官', '戊': '偏印', '己': '正印', '庚': '比肩', '辛': '劫财', '壬': '食神', '癸': '伤官'},
    '辛': {'甲': '正财', '乙': '偏财', '丙': '正官', '丁': '七杀', '戊': '正印', '己': '偏印', '庚': '劫财', '辛': '比肩', '壬': '伤官', '癸': '食神'},
    '壬': {'甲': '食神', '乙': '伤官', '丙': '偏财', '丁': '正财', '戊': '七杀', '己': '正官', '庚': '偏印', '辛': '正印', '壬': '比肩', '癸': '劫财'},
    '癸': {'甲': '伤官', '乙': '食神', '丙': '正财', '丁': '偏财', '戊': '正官', '己': '七杀', '庚': '正印', '辛': '偏印', '壬': '劫财', '癸': '比肩'},
}

# ============ 城市经度表（地级市政府驻地近似值，°E）============
CITY_LONGITUDE = {
    "北京": 116.4, "上海": 121.5, "天津": 117.2, "重庆": 106.5,
    "石家庄": 114.5, "太原": 112.5, "呼和浩特": 111.7, "沈阳": 123.4,
    "长春": 125.3, "哈尔滨": 126.6, "南京": 118.8, "杭州": 120.2,
    "合肥": 117.3, "福州": 119.3, "南昌": 115.9, "济南": 117.0,
    "郑州": 113.7, "武汉": 114.3, "长沙": 113.0, "广州": 113.3,
    "南宁": 108.4, "海口": 110.3, "成都": 104.1, "贵阳": 106.7,
    "昆明": 102.7, "拉萨": 91.1, "西安": 108.9, "兰州": 103.8,
    "西宁": 101.8, "银川": 106.3, "乌鲁木齐": 87.6, "台北": 121.5,
    "香港": 114.2, "澳门": 113.5, "深圳": 114.1, "苏州": 120.6,
    "无锡": 120.3, "宁波": 121.6, "温州": 120.7, "厦门": 118.1,
    "青岛": 120.4, "大连": 121.6, "唐山": 118.2, "保定": 115.5,
    "邯郸": 114.5, "包头": 110.0, "鞍山": 123.0, "丹东": 124.4,
    "齐齐哈尔": 123.9, "牡丹江": 129.6, "大庆": 125.0, "扬州": 119.4,
    "徐州": 117.2, "盐城": 120.1, "镇江": 119.4, "嘉兴": 120.8,
    "绍兴": 120.6, "金华": 119.6, "台州": 121.4, "芜湖": 118.4,
    "蚌埠": 117.4, "泉州": 118.6, "漳州": 117.6, "九江": 115.9,
    "赣州": 114.9, "潍坊": 119.1, "烟台": 121.4, "济宁": 116.6,
    "洛阳": 112.5, "开封": 114.3, "新乡": 113.9, "宜昌": 111.3,
    "襄阳": 112.1, "株洲": 113.1, "湘潭": 112.9, "衡阳": 112.6,
    "岳阳": 113.1, "常德": 111.7, "佛山": 113.1, "东莞": 113.7,
    "中山": 113.4, "珠海": 113.6, "汕头": 116.7, "湛江": 110.4,
    "桂林": 110.3, "柳州": 109.4, "三亚": 109.5, "绵阳": 104.7,
    "德阳": 104.4, "宜宾": 104.6, "遵义": 106.9, "丽江": 100.2,
    "大理": 100.2, "咸阳": 108.7, "宝鸡": 107.1, "天水": 105.7,
    # 2026-09 补充
    "梅州": 116.1, "潮州": 116.6, "揭阳": 116.4, "汕尾": 115.4,
    "惠州": 114.4, "河源": 114.7, "韶关": 113.6, "清远": 113.1,
    "肇庆": 112.5, "江门": 113.1, "阳江": 112.0, "茂名": 110.9,
    "云浮": 112.0, "榆林": 109.7, "延安": 109.5, "汉中": 107.0,
    "喀什": 76.0, "克拉玛依": 84.9, "伊宁": 81.3, "海拉尔": 119.8,
    "赤峰": 118.9, "鄂尔多斯": 109.8, "林芝": 94.4,
}
CHINA_LONGITUDE_RANGE = (73.0, 136.0)

# ============ 中国夏令时（1986–1991）============
# 来源：IANA tz 数据库 Asia/Shanghai（测试中与 zoneinfo 交叉核对）。
# 每段为北京标准时间区间 [开始, 结束)：开始日 02:00 标准时拨快到 03:00；结束日 02:00 夏令时（=01:00 标准时）拨回。
CN_DST_PERIODS = [
    (datetime(1986, 5, 4, 2), datetime(1986, 9, 14, 1)),
    (datetime(1987, 4, 12, 2), datetime(1987, 9, 13, 1)),
    (datetime(1988, 4, 17, 2), datetime(1988, 9, 11, 1)),
    (datetime(1989, 4, 16, 2), datetime(1989, 9, 17, 1)),
    (datetime(1990, 4, 15, 2), datetime(1990, 9, 16, 1)),
    (datetime(1991, 4, 14, 2), datetime(1991, 9, 15, 1)),
]
# 中文资料多记 1988 年 4 月 10 日开始，与 IANA 的 4 月 17 日不一致：这一段按"有分歧"处理
CN_DST_DISPUTED = [(datetime(1988, 4, 10, 2), datetime(1988, 4, 17, 2))]


# ============ 时间换算 ============
def equation_of_time_minutes(d: date) -> float:
    """均时差近似公式（Spencer 1971 简化版），一年内约 -14 ~ +16 分钟。"""
    n = (d - date(d.year, 1, 1)).days + 1
    b = math.radians(360.0 * (n - 81) / 365.0)
    return 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)


def timestamp(value: datetime) -> str:
    """报告中保留实际存在的秒数，整分时省略秒。"""
    return value.strftime('%Y-%m-%d %H:%M:%S' if value.second else '%Y-%m-%d %H:%M')


def parse_clock(text: str) -> datetime:
    for fmt in ('%Y-%m-%d %H:%M', '%Y-%m-%d %H:%M:%S'):
        try:
            return datetime.strptime(text.strip(), fmt)
        except ValueError:
            pass
    raise InputError(f'出生时间格式不对，应为 "YYYY-MM-DD HH:MM"（公历、北京时间），收到 "{text}"')


def parse_as_of(text: str | None) -> datetime:
    if not text:
        return datetime.now(BEIJING_TZ).replace(tzinfo=None, microsecond=0)
    for fmt in ('%Y-%m-%d', '%Y-%m-%d %H:%M', '%Y-%m-%d %H:%M:%S'):
        try:
            return datetime.strptime(text.strip(), fmt)
        except ValueError:
            pass
    raise InputError(f'--as-of 格式不对，应为 "YYYY-MM-DD" 或 "YYYY-MM-DD HH:MM"（北京时间），收到 "{text}"')


def dst_status(clock: datetime) -> str:
    """判断北京钟面时间与夏令时的关系：none / in_dst / nonexistent / ambiguous / disputed。"""
    for start, end in CN_DST_PERIODS:
        # 钟面上：开始日 02:00–03:00 不存在；结束日 01:00–02:00 出现两次
        if start <= clock < start + timedelta(hours=1):
            return 'nonexistent'
        if end <= clock < end + timedelta(hours=1):
            return 'ambiguous'
        if start + timedelta(hours=1) <= clock < end:
            return 'in_dst'
    for start, end in CN_DST_DISPUTED:
        if start <= clock < end:
            return 'disputed'
    return 'none'


@dataclass
class BirthTime:
    clock: datetime                 # 用户输入的钟面时间
    standard: datetime              # 北京标准时间（UTC+8，已处理夏令时）
    dst_note: str                   # 夏令时处理说明
    longitude: float | None         # 用于校正的经度；None = 未校正
    location_label: str
    longitude_minutes: float        # 经度时差（地方平太阳时 − 北京标准时间）
    eot_minutes: float              # 均时差
    warnings: list = field(default_factory=list)

    @property
    def corrected(self) -> bool:
        return self.longitude is not None

    @property
    def total_minutes(self) -> float:
        return self.longitude_minutes + self.eot_minutes if self.corrected else 0.0

    @property
    def local_mean(self) -> datetime | None:
        return self.standard + timedelta(minutes=self.longitude_minutes) if self.corrected else None

    @property
    def true_solar(self) -> datetime | None:
        return self.standard + timedelta(minutes=self.total_minutes) if self.corrected else None

    @property
    def chart_time(self) -> datetime:
        """日柱、时柱所用的时间：真太阳时；未提供出生地时为北京标准时间。"""
        return self.true_solar if self.corrected else self.standard

    def to_chart(self, standard_dt: datetime) -> datetime:
        return standard_dt + timedelta(minutes=self.total_minutes)

    def to_standard(self, chart_dt: datetime) -> datetime:
        return chart_dt - timedelta(minutes=self.total_minutes)


def resolve_birth_time(clock_text: str, location: str | None = None, longitude: float | None = None,
                       dst: str | None = None) -> BirthTime:
    clock = parse_clock(clock_text)
    warnings = []

    status = dst_status(clock)
    if status == 'none':
        standard = clock
        dst_note = '不涉及夏令时'
        if dst:
            warnings.append(f'该时间不在 1986–1991 夏令时期间，--dst {dst} 已忽略')
    else:
        if dst not in ('clock', 'standard'):
            hint = {
                'in_dst': '落在中国夏令时期间（1986–1991）',
                'disputed': '落在 1988 年夏令时开始日期有分歧的一周内（中文资料 4 月 10 日 / IANA 4 月 17 日）',
                'ambiguous': '落在夏令时结束日重复出现的一小时内',
                'nonexistent': '落在夏令时开始日被跳过的一小时内（该钟面时间不存在）',
            }[status]
            raise InputError(
                f'出生时间 {clock:%Y-%m-%d %H:%M} {hint}，无法判断记录的是夏令时钟面还是标准时间。'
                '请确认后加参数：--dst clock（记录的是当时钟表时间，脚本会减 1 小时）'
                '或 --dst standard（记录的已经是标准北京时间）。')
        if status == 'nonexistent' and dst == 'clock':
            raise InputError(f'{clock:%Y-%m-%d %H:%M} 在夏令时开始日的钟面上不存在，请核对出生时间。')
        if dst == 'clock':
            standard = clock - timedelta(hours=1)
            dst_note = '按夏令时钟面处理，已减 1 小时换算为北京标准时间'
        else:
            standard = clock
            dst_note = '按用户声明：输入已是北京标准时间（未做夏令时换算）'

    if longitude is not None:
        if not isinstance(longitude, (int, float)) or not math.isfinite(longitude) or not -180 <= longitude <= 180:
            raise InputError(f'经度不合法：{longitude}（应为 -180 ~ 180 之间的有限数值，东经为正）')
        lng = float(longitude)
        label = f'{location}（经度 {lng}°E，手动指定）' if location else f'经度 {lng}°E'
    elif location:
        if location not in CITY_LONGITUDE:
            raise InputError(
                f'出生地「{location}」不在内置经度表中，不能静默跳过经度校正。'
                '请查询经度后用 --longitude 传入（县级可用所在地级市经度，误差通常 < 2 分钟）；'
                '若确实无法获得经度，去掉 -l，按北京标准时间排盘（不做真太阳时校正）。')
        lng = CITY_LONGITUDE[location]
        label = f'{location}（经度 {lng}°E，内置表）'
    else:
        lng = None
        label = '未提供（按北京标准时间排盘，不做真太阳时校正）'

    if lng is not None and not CHINA_LONGITUDE_RANGE[0] <= lng <= CHINA_LONGITUDE_RANGE[1]:
        warnings.append(f'经度 {lng}° 超出中国范围：输入时间必须已换算为北京时间（UTC+8），否则排盘无效')

    lng_min = (lng - 120.0) * 4 if lng is not None else 0.0
    eot = equation_of_time_minutes(standard.date()) if lng is not None else 0.0
    return BirthTime(clock=clock, standard=standard, dst_note=dst_note, longitude=lng,
                     location_label=label, longitude_minutes=lng_min, eot_minutes=eot, warnings=warnings)


# ============ lunar_python 封装 ============
def solar_of(dt: datetime):
    return Solar.fromYmdHms(dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second)


def dt_of(solar) -> datetime:
    return datetime(solar.getYear(), solar.getMonth(), solar.getDay(),
                    solar.getHour(), solar.getMinute(), solar.getSecond())


def year_month_pillars(standard_dt: datetime) -> tuple[str, str]:
    """年柱、月柱：北京标准时刻与节气时刻比较（lunar_python 的节气时刻为北京时间）。"""
    ec = solar_of(standard_dt).getLunar().getEightChar()
    return ec.getYear(), ec.getMonth()


def day_pillar(d: date) -> str:
    """某公历日的日柱（取当日正午，避开晚子时流派设置）。"""
    return Solar.fromYmdHms(d.year, d.month, d.day, 12, 0, 0).getLunar().getEightChar().getDay()


def hour_branch(hour: int) -> str:
    return ZHI12[((hour + 1) // 2) % 12]


def hour_pillar(day_gan: str, branch: str) -> str:
    """五鼠遁起时干。晚子时按当天日干起子时。"""
    zi = GAN10.index(WUSHUDUN[day_gan])
    return GAN10[(zi + ZHI12.index(branch)) % 10] + branch


def day_hour_pillars(chart_dt: datetime) -> tuple[str, str]:
    """日柱、时柱：00:00 换日；23:00–23:59 晚子时日柱不换日，时柱按当天日干起子时。"""
    dp = day_pillar(chart_dt.date())
    return dp, hour_pillar(dp[0], hour_branch(chart_dt.hour))


def lichun(year: int) -> datetime:
    return dt_of(Solar.fromYmd(year, 3, 1).getLunar().getJieQiTable()['立春'])


def liunian_year_of(dt: datetime) -> int:
    """流年年份口径：以立春精确时刻分界。"""
    return dt.year if dt >= lichun(dt.year) else dt.year - 1


def year_ganzhi(year: int) -> str:
    """流年年份 → 干支（公元 4 年为甲子；该年份指立春到次年立春）。"""
    return JIAZI[(year - 4) % 60]


# ============ 起盘 ============
@dataclass
class DaYun:
    index: int                      # 1 起
    gz: str
    start: datetime                 # 北京标准时间，左闭
    end: datetime                   # 右开（下一步交运时刻）
    start_age: tuple                # (年, 月, 日) 交运时的实际年龄

    def contains(self, dt: datetime) -> bool:
        return self.start <= dt < self.end


@dataclass
class Chart:
    birth: BirthTime
    gender: str
    year_gz: str
    month_gz: str
    day_gz: str
    time_gz: str
    direction: str
    yun_start: datetime
    yun_offset: tuple               # (年, 月, 日, 时) lunar_python 起运差
    dayun: list

    @property
    def is_male(self) -> bool:
        return self.gender == '男'

    @property
    def pillars(self) -> list:
        return [self.year_gz, self.month_gz, self.day_gz, self.time_gz]

    @property
    def is_late_zi(self) -> bool:
        return self.birth.chart_time.hour == 23

    def ss(self, gan: str) -> str:
        return SST_TABLE[self.day_gz[0]].get(gan, '?')

    def dayun_at(self, dt: datetime):
        return next((d for d in self.dayun if d.contains(dt)), None)


def build_chart(birth: BirthTime, gender: str, n_dayun: int = 10) -> Chart:
    if gender not in ('男', '女'):
        raise InputError('性别只能是 男 或 女')
    year_gz, month_gz = year_month_pillars(birth.standard)
    day_gz, time_gz = day_hour_pillars(birth.chart_time)

    ec = solar_of(birth.standard).getLunar().getEightChar()
    is_male = gender == '男'
    yun = ec.getYun(1 if is_male else 0)
    start_solar = yun.getStartSolar()
    offset = (yun.getStartYear(), yun.getStartMonth(), yun.getStartDay(), yun.getStartHour())
    direction = '顺行' if yun.isForward() else '逆行'

    names = [d.getGanZhi() for d in yun.getDaYun(n_dayun + 1)[1:]]
    dayun = []
    for i, gz in enumerate(names):
        start = dt_of(start_solar.nextYear(10 * i))
        end = dt_of(start_solar.nextYear(10 * (i + 1)))
        dayun.append(DaYun(index=i + 1, gz=gz, start=start, end=end,
                           start_age=(offset[0] + 10 * i, offset[1], offset[2])))
    return Chart(birth=birth, gender=gender, year_gz=year_gz, month_gz=month_gz, day_gz=day_gz,
                 time_gz=time_gz, direction=direction, yun_start=dt_of(start_solar),
                 yun_offset=offset, dayun=dayun)


def age_between(birth: datetime, when: datetime) -> tuple[int, int]:
    """实际年龄（年, 月）。"""
    months = (when.year - birth.year) * 12 + (when.month - birth.month)
    if (when.day, when.time()) < (birth.day, birth.time()):
        months -= 1
    return months // 12, months % 12


def nominal_age(birth_std: datetime, when: datetime) -> int:
    """虚岁：按农历年（春节）计。"""
    return solar_of(when).getLunar().getYear() - solar_of(birth_std).getLunar().getYear() + 1


# 十神与五行
SS_GROUP = {'比肩': '比劫', '劫财': '比劫', '食神': '食伤', '伤官': '食伤', '偏财': '财', '正财': '财',
            '七杀': '官杀', '正官': '官杀', '偏印': '印', '正印': '印'}
WX_ORDER = '木火土金水'


# 干支关系
GAN_HE, GAN_KE, GAN_FUYIN = 'GAN_HE', 'GAN_KE', 'GAN_FUYIN'
LIUHE, CHONG, HAI, PO, XING, ZIXING, FUYIN, BANHE, GONG = (
    'LIUHE', 'CHONG', 'HAI', 'PO', 'XING', 'ZIXING', 'FUYIN', 'BANHE', 'GONG')
SANHE, SANHUI, SANXING = 'SANHE', 'SANHUI', 'SANXING'

REL_LABEL = {
    GAN_HE: '合', GAN_KE: '剋', GAN_FUYIN: '伏吟',
    LIUHE: '合', CHONG: '冲', HAI: '害', PO: '破', XING: '刑', ZIXING: '自刑', FUYIN: '伏吟',
    BANHE: '半合', GONG: '拱', SANHE: '三合', SANHUI: '三会', SANXING: '三刑',
}

_GAN_HE_TABLE = {frozenset('甲己'): '土', frozenset('乙庚'): '金', frozenset('丙辛'): '水',
                 frozenset('丁壬'): '木', frozenset('戊癸'): '火'}
_KE_WX = {'木': '土', '土': '水', '水': '火', '火': '金', '金': '木'}     # 我剋
SHENG_WX = {'木': '火', '火': '土', '土': '金', '金': '水', '水': '木'}   # 我生（日主 → 食伤五行）
GAN_KE_MAP = {g: {h for h in GAN10 if _KE_WX[WX_MAP[g]] == WX_MAP[h]} for g in GAN10}

_LIUHE_TABLE = {frozenset('子丑'): '土', frozenset('寅亥'): '木', frozenset('卯戌'): '火',
                frozenset('辰酉'): '金', frozenset('巳申'): '水', frozenset('午未'): None}  # 午未化土/化火有分歧
_CHONG_SET = {frozenset(p) for p in ('子午', '丑未', '寅申', '卯酉', '辰戌', '巳亥')}
_HAI_SET = {frozenset(p) for p in ('子未', '丑午', '寅巳', '卯辰', '申亥', '酉戌')}
_PO_SET = {frozenset(p) for p in ('子酉', '午卯', '巳申', '寅亥', '辰丑', '戌未')}
_XING_PAIR_SET = {frozenset('子卯')}
_ZIXING_SET = set('辰午酉亥')
SANHE_GROUPS = [('申子辰', '水', '子'), ('亥卯未', '木', '卯'), ('寅午戌', '火', '午'), ('巳酉丑', '金', '酉')]
SANHUI_GROUPS = [('寅卯辰', '木'), ('巳午未', '火'), ('申酉戌', '金'), ('亥子丑', '水')]
SANXING_GROUPS = ['寅巳申', '丑戌未']


@dataclass(frozen=True)
class Member:
    pos: str        # 年柱/月柱/日柱/时柱/大运/流年/流月
    kind: str       # 干 / 支
    char: str


@dataclass(frozen=True)
class Relation:
    type: str
    members: tuple      # GAN_KE：members[0] 剋 members[1]
    element: str | None = None

    @property
    def positions(self) -> set:
        return {m.pos for m in self.members}


def gan_pair_relations(a: Member, b: Member) -> list:
    out = []
    if a.char == b.char:
        return [Relation(GAN_FUYIN, (a, b))]
    pair = frozenset((a.char, b.char))
    if pair in _GAN_HE_TABLE:
        out.append(Relation(GAN_HE, (a, b), _GAN_HE_TABLE[pair]))
    if b.char in GAN_KE_MAP[a.char]:
        out.append(Relation(GAN_KE, (a, b)))
    if a.char in GAN_KE_MAP[b.char]:
        out.append(Relation(GAN_KE, (b, a)))
    return out


def zhi_pair_relations(a: Member, b: Member) -> list:
    if a.char == b.char:
        return [Relation(ZIXING if a.char in _ZIXING_SET else FUYIN, (a, b))]
    pair = frozenset((a.char, b.char))
    out = []
    if pair in _CHONG_SET:
        out.append(Relation(CHONG, (a, b)))
    if pair in _LIUHE_TABLE:
        out.append(Relation(LIUHE, (a, b), _LIUHE_TABLE[pair]))
    if pair in _HAI_SET:
        out.append(Relation(HAI, (a, b)))
    if pair in _PO_SET:
        out.append(Relation(PO, (a, b)))
    if pair in _XING_PAIR_SET:
        out.append(Relation(XING, (a, b)))
    for chars, wx, center in SANHE_GROUPS:
        if pair <= set(chars):
            out.append(Relation(BANHE if center in pair else GONG, (a, b), wx))
            break
    return out


def zhi_types(z1: str, z2: str) -> set:
    return {r.type for r in zhi_pair_relations(Member('', '支', z1), Member('', '支', z2))}


def branch_structures(members: list, required: set | None = None) -> list:
    """三合、三会、三刑。required 给定时只返回"必须有这些位置参与才成立"的结构（新触发），
    原局或既有背景已完整存在的结构不重复报告。"""
    groups = ([(SANHE, chars, wx) for chars, wx, _ in SANHE_GROUPS]
              + [(SANHUI, chars, wx) for chars, wx in SANHUI_GROUPS]
              + [(SANXING, chars, None) for chars in SANXING_GROUPS])
    out = []
    for rtype, chars, wx in groups:
        involved = tuple(m for m in members if m.kind == '支' and m.char in chars)
        if {m.char for m in involved} != set(chars):
            continue
        if required:
            base = {m.char for m in involved if m.pos not in required}
            if base == set(chars):
                continue
        out.append(Relation(rtype, involved, wx))
    return out


def relation_text(rel: Relation, anchor: set | None = None) -> str:
    """展示文字。anchor：外来位置（流年/大运/流月），两两关系以"原局位置+干/支:"作前缀。"""
    if rel.type in (SANHE, SANHUI, SANXING):
        present = {m.char for m in rel.members}
        chars = next(c for c in [g[0] for g in SANHE_GROUPS] + [g[0] for g in SANHUI_GROUPS] + SANXING_GROUPS
                     if set(c) == present)
        name = {SANHE: f'三合{rel.element}局', SANHUI: f'三会{rel.element}方', SANXING: '三刑'}[rel.type]
        parts = '+'.join(f'{m.pos}{m.char}' for m in rel.members)
        return f'{chars}{name}({parts})'
    a, b = rel.members
    if rel.type == GAN_KE:
        core = f'{a.char}剋{b.char}'
    else:
        core = f'{a.char}{b.char}{REL_LABEL[rel.type]}'
        if rel.element and rel.type in (GAN_HE, LIUHE, BANHE, GONG):
            core += f'({rel.element})'
    if anchor:
        others = [m for m in rel.members if m.pos not in anchor]
        if len(others) == 1:
            return f'{others[0].pos}{others[0].kind}:{core}'
    return f'{a.pos}{a.kind}-{b.pos}{b.kind}:{core}'


def yuanju_members(chart: Chart) -> list:
    out = []
    for pos, gz in zip(PILLAR_POS, chart.pillars):
        out += [Member(pos, '干', gz[0]), Member(pos, '支', gz[1])]
    return out


def ext_members(pos: str, gz: str) -> list:
    return [Member(pos, '干', gz[0]), Member(pos, '支', gz[1])]


def pair_relations(a: Member, b: Member) -> list:
    if a.kind != b.kind:
        return []
    return gan_pair_relations(a, b) if a.kind == '干' else zhi_pair_relations(a, b)


def internal_relations(chart: Chart) -> list:
    """原局内部：四柱两两（含不相邻）+ 原局已成的多支结构。"""
    ms = yuanju_members(chart)
    out = []
    for a, b in combinations(ms, 2):
        if a.pos != b.pos:
            out += pair_relations(a, b)
    return out + branch_structures(ms)


def external_relations(new: list, context: list) -> list:
    """新进来的干支（大运/流年/流月）与背景（原局及已在场的岁运）之间的两两关系，以及需要新干支参与才成立的多支结构。"""
    out = []
    for n in new:
        for c in context:
            out += pair_relations(n, c)
    required = {m.pos for m in new}
    return out + branch_structures(context + new, required)


# 以立春分界，交运当年按实际交运时刻分段。
@dataclass
class YearSegment:
    dayun: DaYun | None
    start: datetime
    end: datetime


def year_segments(chart: Chart, year: int) -> list:
    start, end = lichun(year), lichun(year + 1)
    cuts = sorted({start, end} | {t for d in chart.dayun for t in (d.start, d.end) if start < t < end})
    return [YearSegment(chart.dayun_at(a), a, b) for a, b in zip(cuts, cuts[1:])]
