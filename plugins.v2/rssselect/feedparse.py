"""Small credential-safe RSS 2 parser: does not fetch URLs or log input."""
from email.utils import parsedate_to_datetime
import hashlib
import re
import xml.etree.ElementTree as ET
from urllib.parse import urlsplit

MAX_FEED_BYTES = 4 * 1024 * 1024


def split_title_subtitle(raw_title):
    """Split NexusPHP/Audiences 'ReleaseTitle[Subtitle ... [nested]]' via bracket balance.

    Never strips leading [Group] tags or plain titles without a trailing subtitle block.
    """
    text = str(raw_title or '').strip()
    if not text.endswith(']'):
        return text, ''
    depth = 0
    open_idx = -1
    for idx in range(len(text) - 1, -1, -1):
        ch = text[idx]
        if ch == ']':
            depth += 1
        elif ch == '[':
            depth -= 1
            if depth == 0:
                open_idx = idx
                break
    if open_idx <= 0:
        return text, ''
    main = text[:open_idx].strip()
    sub = text[open_idx + 1:-1].strip()
    if not main or not sub:
        return text, ''
    # Recognize NexusPHP seamless suffix '...-Group[subtitle]' or CJK/descriptive subtitle.
    seamless = not text[open_idx - 1].isspace()
    has_cjk = bool(re.search(r'[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]', sub))
    if not seamless and not has_cjk:
        return text, ''
    if re.fullmatch(r'[\d\s\-~]+', sub):
        return text, ''
    return main, sub


def _host_allowed(actual, expected, allow_subdomains=False):
    if not actual or not expected:
        return False
    actual = actual.lower()
    expected = expected.lower()
    if actual == expected:
        return True
    if not allow_subdomains:
        return False
    return actual.endswith('.' + expected) or expected.endswith('.' + actual)


def _parse_pubdate(raw):
    if not raw:
        return None
    try:
        dt = parsedate_to_datetime(raw.strip())
    except (TypeError, ValueError, IndexError):
        return None
    if dt is None or dt.tzinfo is None:
        return None
    return dt.timestamp()


def parse_rss(content, expected_host, *, allow_subdomains=False):
    if not isinstance(content, bytes) or len(content) > MAX_FEED_BYTES:
        raise ValueError('RSS响应大小或类型无效')
    if b'<!DOCTYPE' in content.upper() or b'<!ENTITY' in content.upper():
        raise ValueError('RSS不允许DTD或实体声明')
    try:
        root = ET.fromstring(content)
    except ET.ParseError:
        raise ValueError('站点未返回有效RSS，可能限流或认证失效') from None
    if root.tag != 'rss':
        raise ValueError('目前仅支持RSS 2，不支持HTML或Atom')
    if root.find('channel') is None:
        raise ValueError('站点未返回有效RSS频道，可能限流或认证失效')
    rows = []
    for node in root.findall('./channel/item'):
        raw_title = (node.findtext('title') or '').strip()
        enclosure = node.find('enclosure')
        if not raw_title or enclosure is None:
            continue
        url = enclosure.get('url', '')
        parts = urlsplit(url)
        if (parts.scheme not in ('http', 'https')
                or not _host_allowed(parts.hostname, expected_host, allow_subdomains=allow_subdomains)
                or parts.username or parts.password):
            raise ValueError('下载地址与选定站点域名不符')
        title, extracted_sub = split_title_subtitle(raw_title)
        desc = (node.findtext('description') or '').strip()
        if extracted_sub:
            # Prefer explicit NexusPHP [subtitle] over full HTML torrent description.
            desc = extracted_sub
        link = node.findtext('link') or ''
        iid = node.findtext('guid') or link or url
        try:
            size = int(enclosure.get('length') or 0)
        except ValueError:
            size = 0
        rows.append({
            'id': hashlib.sha256(iid.encode()).hexdigest(),
            'title': title,
            'description': desc,
            'url': url,
            'page_url': link,
            'size': max(0, size),
            'published_at': _parse_pubdate(node.findtext('pubDate')),
        })
    return rows
