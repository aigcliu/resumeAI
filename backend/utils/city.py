"""简历文件名解析工具 — 从文件名中识别城市、校招编号等信息"""

import re
from pathlib import Path

COMMON_CITIES = [
    "北京", "上海", "广州", "深圳", "杭州", "成都", "南京", "武汉", "西安", "苏州",
    "天津", "重庆", "长沙", "郑州", "青岛", "大连", "宁波", "厦门", "无锡", "合肥",
    "济南", "福州", "哈尔滨", "沈阳", "长春", "昆明", "南宁", "贵阳", "南昌", "太原",
    "石家庄", "海口", "三亚", "兰州", "银川", "西宁", "乌鲁木齐", "呼和浩特", "拉萨",
    "佛山", "东莞", "珠海", "中山", "温州", "绍兴", "嘉兴", "金华", "湖州", "台州",
    "徐州", "扬州", "南通", "镇江", "泰州", "盐城", "淮安", "连云港", "宿迁",
    "芜湖", "蚌埠", "马鞍山", "安庆", "黄山", "滁州", "阜阳", "宿州", "六安",
    "莆田", "三明", "南平", "龙岩", "宁德", "漳州", "泉州",
    "九江", "赣州", "吉安", "宜春", "抚州", "上饶", "景德镇", "萍乡",
    "襄阳", "宜昌", "荆州", "荆门", "黄冈", "孝感", "咸宁", "鄂州", "随州", "黄石", "十堰",
    "绵阳", "德阳", "南充", "泸州", "达州", "广安", "广元", "内江", "乐山", "自贡", "宜宾",
    "遵义", "大理", "丽江", "曲靖", "昭通", "玉溪", "普洱", "临沧",
    "常州",
]

# 预编译城市匹配正则（按城市名长度倒序，优先匹配长名称）
_CITY_PATTERN = re.compile(
    r'(?:^|[_＿\-])(' + '|'.join(sorted(COMMON_CITIES, key=len, reverse=True)) + r')(?:[_＿\-]|$)'
)


def extract_city_from_filename(filename: str) -> str:
    """从简历文件名中提取城市，支持下划线分隔格式（如：岗位_城市_姓名.pdf）"""
    if not filename:
        return ""
    name = Path(filename).stem
    # 先尝试正则匹配（处理 _ 分隔的格式）
    m = _CITY_PATTERN.search(name)
    if m:
        return m.group(1)
    # 再尝试简单分割匹配
    parts = re.split(r'[＿_\-]', name)
    for part in parts:
        part = part.strip()
        if part in COMMON_CITIES:
            return part
    return ""


# 校招简历编号：文件名开头的字母+数字编号，如
# "C03165544-王浩然-【仅分配用】2027校园招聘-深圳-大模型算法工程师（基座研发方向）-...pdf"
_CANDIDATE_NO_PATTERN = re.compile(r'^([A-Za-z]\d{5,})(?=[＿_\-])')


def extract_candidate_no_from_filename(filename: str) -> str:
    """从简历文件名中提取校招编号（全局唯一），非校招命名则返回空字符串"""
    if not filename:
        return ""
    m = _CANDIDATE_NO_PATTERN.match(Path(filename).stem.strip())
    return m.group(1).upper() if m else ""


# 中文姓名：2-4 个汉字（复姓最长如"欧阳娜娜"），排除城市名等噪声段
_CN_NAME_PATTERN = re.compile(r'^[\u4e00-\u9fa5]{2,4}$')
# 文件名里常见的非姓名片段，避免误当成姓名
_NAME_STOPWORDS = {"未知", "简历", "原始简历", "个人简历", "校园招聘", "社会招聘", "仅分配用"}


def extract_name_from_filename(filename: str) -> str:
    """从简历文件名中提取候选人姓名

    校招简历正文常被匿名化（姓名只出现在文件名里），LLM 提不到姓名时用此兜底。
    支持 "编号-姓名-其他信息.pdf"（编号紧邻姓名）与 "岗位_城市_姓名.pdf"（姓名在末段）。
    """
    if not filename:
        return ""
    stem = Path(filename).stem.strip()
    parts = [p.strip() for p in re.split(r'[＿_\-]', stem) if p.strip()]
    if not parts:
        return ""

    def _is_name(seg: str) -> bool:
        return (
            bool(_CN_NAME_PATTERN.match(seg))
            and seg not in _NAME_STOPWORDS
            and seg not in COMMON_CITIES
        )

    # 校招格式：编号后紧跟姓名
    if extract_candidate_no_from_filename(filename) and len(parts) >= 2 and _is_name(parts[1]):
        return parts[1]

    # 其他格式：姓名通常在最后一段
    if _is_name(parts[-1]):
        return parts[-1]
    return ""
