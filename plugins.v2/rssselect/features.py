"""Shared media release feature extraction for scoring and UI display.

Pure standard library; safe to import standalone without MoviePilot Neo.
"""
from __future__ import annotations

import re

MEDIUM_RANKS = {
    'uhd_remux': 50,
    'uhd_bluray': 45,
    'bd_remux': 40,
    'bd_encode': 30,
    'webdl': 20,
    'other': 10,
}

_PLATFORM_PATTERNS = (
    ('CR', r'(?<![A-Za-z0-9])(?:CR|CRUNCHYROLL)(?![A-Za-z0-9])'),
    ('AMZN', r'(?<![A-Za-z0-9])AMZN(?![A-Za-z0-9])'),
    ('NF', r'(?<![A-Za-z0-9])(?:NF|NETFLIX)(?![A-Za-z0-9])'),
    ('LINETV', r'(?<![A-Za-z0-9])LINETV(?![A-Za-z0-9])'),
    ('Baha', r'(?<![A-Za-z0-9])BAHA(?![A-Za-z0-9])'),
    ('Viu', r'(?<![A-Za-z0-9])VIU(?![A-Za-z0-9])'),
    ('friDay', r'(?<![A-Za-z0-9])FRIDAY(?![A-Za-z0-9])'),
    ('DSNP', r'(?<![A-Za-z0-9])DSNP(?![A-Za-z0-9])'),
    ('MAX', r'(?<![A-Za-z0-9])(?:HMAX|MAX)(?![A-Za-z0-9])'),
    ('ATV', r'(?<![A-Za-z0-9])(?:ATVP|ATV)(?![A-Za-z0-9])'),
    ('YK', r'(?<![A-Za-z0-9])(?:YK|YOUKU)(?![A-Za-z0-9])'),
    ('TX', r'(?<![A-Za-z0-9])(?:TX|TENCENT|WETV)(?![A-Za-z0-9])'),
    ('iQIYI', r'(?<![A-Za-z0-9])(?:IQIYI|IQ)(?![A-Za-z0-9])'),
    ('Bilibili', r'(?<![A-Za-z0-9])(?:BILIBILI|B-GLOBAL|BGLOBAL)(?![A-Za-z0-9])'),
    ('MGTV', r'(?<![A-Za-z0-9])MGTV(?![A-Za-z0-9])'),
)

_NON_GROUP_TOKENS = frozenset({
    'CR', 'LINETV', 'BAHA', 'VIU', 'FRIDAY', 'AMZN', 'NF', 'DSNP', 'MAX', 'HMAX', 'ATV',
    'YK', 'TX', 'IQIYI', 'BILIBILI', 'MGTV', 'WEB-DL', 'WEBRIP', 'WEB', 'REMUX', 'BLURAY',
    'HDR', 'DV', 'HQ', 'EDR', 'HFR', 'HLG', 'SDRE', 'HEVC', 'AVC', 'AV1', 'FLAC', 'ATMOS', 'TRUEHD', 'OPUS',
    '60FPS', '50FPS', '10BIT', '8BIT',
})

_NON_GROUP_RE = re.compile(
    r'(?i)(?:HDR10\+?|DOVI|EDR|HFR|AV1|DDP?A?[\d .]*|AAC[\d .]*|DTS(?:-?HD)?|TRUEHD|ATMOS|FLAC[\d .]*|'
    r'OPUS[\d .]*|(?:4320|2160|1080|720|480)[pi]|[xh][ .]?26[45]|(?:60|50)FPS|10BIT|2AUDIO(?:S)?)',
)

_VARIETY_EXTRA_TITLE_RE = re.compile(
    r'(?i)\b(?:Opening|Egg|Extra|Bonus|Behind|Trailer|Preview|Teaser|Making|BTS|'
    r'Coming|Documentary|Spin-?off|Highlights?|Recap|Unseen|Vlog)\b'
)
_VARIETY_POST_EP_EXTRA_RE = re.compile(
    r'(?i)\bS\d{1,4}E\d{1,4}\s+(?:Diary|Islander|Pure|Plus|Member|VIP|Special|'
    r'Coming|Documentary|Backstage|Aftershow|Cut)\b'
)
_VARIETY_EXTRA_SUB_RE = re.compile(
    r'超前营业|超前企划|超前彩蛋|彩蛋|纯享版?|花絮|陪看版?|先导片?|衍生版?|幕后|未播|'
    r'加更版?|加长版?|精编版?|精选版?|会员版|抢先看|片花|直拍|发布会|'
    r'音乐人来了|全纪实|番外篇?|看片会|岛民可见'
)


def is_variety_extra(title: str, subtitle: str = '') -> bool:
    """Detect non-mainline variety spin-offs/extras so they never claim mainline episode keys."""
    t = str(title or '')
    s = str(subtitle or '')
    if _VARIETY_POST_EP_EXTRA_RE.search(t) or _VARIETY_EXTRA_TITLE_RE.search(t):
        return True
    if _VARIETY_EXTRA_SUB_RE.search(t) or _VARIETY_EXTRA_SUB_RE.search(s):
        return True
    return False

_OFFICIAL_GROUP_RE = re.compile(r'(?i)(?:^|@)(?:ADWeb|ADE|Audies|ADAudio)$')


def extract_group(name: str) -> str:
    """Extract an explicit release group; never infer groups from platforms or codecs."""
    cleaned = re.sub(r'(?i)\.(?:mkv|mp4|torrent)$', '', str(name or '')).strip()
    group = ''
    group_match = re.search(r'-([A-Za-z0-9][A-Za-z0-9@._\u00b2\u00b3]{1,63})(?:\])?$', cleaned)
    if group_match and re.search(
        r'(?i)(?:\b(?:x26[45]|[hH][ .]?26[45]|HEVC|AVC|WEB[ ._-]?DL|Blu-?Ray|REMUX|AAC|FLAC|OPUS|DDP|DTS|TrueHD)\b)',
        cleaned[:group_match.start()],
    ):
        group = group_match.group(1)
    if not group:
        leading = re.match(r'^\[([A-Za-z][A-Za-z0-9@._-]{1,63})\]\s+', cleaned)
        if leading:
            group = leading.group(1)
    if not group:
        return ''
    if group.upper() in _NON_GROUP_TOKENS or _NON_GROUP_RE.fullmatch(group):
        return ''
    return group


def extract_features(name: str, size: int = 0) -> dict:
    """Parse structured quality features from a clean release title and byte size."""
    text = str(name or '').strip()

    res_match = re.search(r'(?i)\b(4320p|2160p|4k|1080[pi]|720p|480p)\b', text)
    if res_match:
        token = res_match.group(1).lower()
        resolution = 2160 if token == '4k' else int(re.sub(r'[pi]$', '', token))
        res_label = '2160p' if token == '4k' else token
    else:
        resolution = 0
        res_label = ''

    has_remux = bool(re.search(r'(?i)\bREMUX\b', text))
    has_bluray = bool(re.search(r'(?i)\b(?:UHD[ ._-]?Blu-?Ray|Blu-?Ray|BDRip)\b', text))
    has_webdl = bool(re.search(r'(?i)\b(?:WEB[ ._-]?DL|WEB[ ._-]?Rip|WEB)\b', text))
    if has_remux:
        medium = 'uhd_remux' if resolution >= 2160 else 'bd_remux'
    elif has_bluray:
        medium = 'uhd_bluray' if resolution >= 2160 else 'bd_encode'
    elif has_webdl:
        medium = 'webdl'
    else:
        medium = 'other'

    dv = bool(re.search(r'(?i)\bDV\b|\bDOVI\b|\bDolby[ ._-]*Vision\b', text))
    hdr10p = bool(re.search(r'(?i)\bHDR10\+', text))
    hdr_match = re.search(r'(?i)\bHDR10\+|\bHDR10\b|\bHDR\b', text)
    hdr = bool(hdr_match)
    hdr_label = hdr_match.group().upper() if hdr_match else ''
    hlg = bool(re.search(r'(?i)\bHLG\b', text))

    if dv and (hdr or hdr10p):
        hdr_tier = 5
    elif dv:
        hdr_tier = 4
    elif hdr10p:
        hdr_tier = 3
    elif hdr or hlg:
        hdr_tier = 2
    else:
        hdr_tier = 1

    edr = bool(re.search(r'(?i)\bEDR\b', text))
    hq = bool(re.search(r'(?i)\bHQ\b', text)) or edr
    hfr = bool(re.search(r'(?i)\bHFR\b', text))
    fps60 = bool(re.search(r'(?i)\b(?:60fps|50fps)\b', text)) or hfr
    sdre = bool(re.search(r'(?i)\bSDRE\b', text))

    has_hevc = bool(re.search(r'(?i)\b(?:x265|H[ .]?265|HEVC)\b', text))
    has_avc = bool(re.search(r'(?i)\b(?:x264|H[ .]?264|AVC)\b', text))
    has_10bit = bool(re.search(r'(?i)\b10bit\b', text))
    if has_hevc and has_10bit:
        codec_rank = 3
    elif has_hevc:
        codec_rank = 2
    elif has_avc:
        codec_rank = 1
    else:
        codec_rank = 0

    has_truehd = bool(re.search(r'(?i)\bTrueHD\b', text))
    has_atmos = bool(re.search(r'(?i)\b(?:Atmos|DDPA)\b', text))
    has_dtshd = bool(re.search(r'(?i)\bDTS-?HD\b', text))
    has_flac = bool(re.search(r'(?i)\bFLAC\b', text))
    has_lpcm = bool(re.search(r'(?i)\bLPCM\b', text))
    has_ddp51 = bool(re.search(r'(?i)\bDDP?[ .]?5[ .]?1\b', text))
    has_dts = bool(re.search(r'(?i)\bDTS\b', text))
    has_ddp20 = bool(re.search(r'(?i)\bDDP?[ .]?2[ .]?0\b|\bAC3\b', text))
    has_aac = bool(re.search(r'(?i)\b(?:AAC|OPUS)\b', text))

    if has_truehd and has_atmos:
        audio_rank = 6
    elif has_truehd or has_dtshd or has_flac or has_lpcm:
        audio_rank = 5
    elif has_atmos:
        audio_rank = 4
    elif has_ddp51 or has_dts:
        audio_rank = 3
    elif has_ddp20:
        audio_rank = 2
    elif has_aac:
        audio_rank = 1
    else:
        audio_rank = 0

    platform = 'OTHER'
    for plat_name, pattern in _PLATFORM_PATTERNS:
        if re.search(r'(?i)' + pattern, text):
            platform = plat_name
            break

    group = extract_group(text)
    official = bool(group and _OFFICIAL_GROUP_RE.search(group))

    try:
        byte_size = max(0, int(size or 0))
    except (TypeError, ValueError):
        byte_size = 0

    return {
        'medium': medium,
        'medium_rank': MEDIUM_RANKS[medium],
        'resolution': resolution,
        'res_label': res_label,
        'platform': platform,
        'source': platform,
        'dv': dv,
        'hdr': hdr,
        'hdr10p': hdr10p,
        'hdr_label': hdr_label,
        'hlg': hlg,
        'hdr_tier': hdr_tier,
        'hq': hq,
        'edr': edr,
        'hfr': hfr,
        'fps60': fps60,
        'sdre': sdre,
        'codec_rank': codec_rank,
        'audio_rank': audio_rank,
        'has_atmos': has_atmos,
        'has_flac': has_flac,
        'has_truehd': has_truehd,
        'group': group,
        'official': official,
        'size': byte_size,
    }
