"""Small credential-safe RSS 2 parser: does not fetch URLs or log input."""
import hashlib
import xml.etree.ElementTree as ET
from urllib.parse import urlsplit
MAX_FEED_BYTES=4*1024*1024

def parse_rss(content,expected_host):
    if not isinstance(content,bytes) or len(content)>MAX_FEED_BYTES:
        raise ValueError('RSS响应大小或类型无效')
    if b'<!DOCTYPE' in content.upper() or b'<!ENTITY' in content.upper():
        raise ValueError('RSS不允许DTD或实体声明')
    try:
        root=ET.fromstring(content)
    except ET.ParseError:
        raise ValueError('站点未返回有效RSS，可能限流或认证失效') from None
    if root.tag!='rss':
        raise ValueError('目前仅支持RSS 2，不支持HTML或Atom')
    if root.find('channel') is None:
        raise ValueError('站点未返回有效RSS频道，可能限流或认证失效')
    rows=[]
    for node in root.findall('./channel/item'):
        title=(node.findtext('title') or '').strip();enclosure=node.find('enclosure')
        if not title or enclosure is None:continue
        url=enclosure.get('url','');parts=urlsplit(url)
        if parts.scheme not in ('http','https') or parts.hostname!=expected_host or parts.username or parts.password:
            raise ValueError('下载地址与选定站点域名不符')
        link=node.findtext('link') or ''
        iid=node.findtext('guid') or link or url
        try:size=int(enclosure.get('length') or 0)
        except ValueError:size=0
        rows.append({'id':hashlib.sha256(iid.encode()).hexdigest(),'title':title,'description':node.findtext('description') or '', 'url':url,'page_url':link,'size':max(0,size)})
    return rows
