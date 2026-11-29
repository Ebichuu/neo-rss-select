"""Validate public configuration without printing RSS credentials."""
import hashlib,ipaddress,pathlib
from urllib.parse import urlsplit
PATH_KEYS={'日番':'path_anime','国漫':'path_donghua','国产剧':'path_cn','日韩剧':'path_asia','欧美剧':'path_west','港台剧':'path_hk','综艺':'path_variety','纪录片':'path_documentary','欧美漫':'path_animation'}
def validate_url(url):
    try:p=urlsplit(url)
    except ValueError:raise ValueError('RSS地址格式无效') from None
    if p.scheme not in ('http','https') or not p.hostname or p.username or p.password or p.fragment:raise ValueError('RSS需为公共HTTP(S)地址，不允许内嵌账号')
    host=p.hostname.lower()
    if host=='localhost' or host.endswith('.local'):raise ValueError('不支持本地RSS地址')
    try:ip=ipaddress.ip_address(host)
    except ValueError:return host
    if not ip.is_global:raise ValueError('不支持内网RSS地址')
    return host

def normalize(config):
    d=dict(config or {});d['enabled']=bool(d.get('enabled',False));d['cron']=d.get('cron') or '*/5 * * * *';d['downloader']=d.get('downloader') or '';d['tags']=d.get('tags') or 'RSSSELECT'
    fields=d['cron'].split()
    if len(fields)!=5:raise ValueError('轮询计划需为五段Cron')
    minute=fields[0]
    if minute=='*':raise ValueError('RSS轮询至少间隔2分钟')
    if minute.startswith('*/'):
        try:step=int(minute[2:])
        except ValueError:raise ValueError('无效轮询分钟间隔') from None
        if not 2<=step<=30:raise ValueError('轮询分钟间隔需在2至30之间')
    elif not minute.isdigit() or not 0<=int(minute)<60:
        raise ValueError('分钟字段只支持固定分钟或每N分钟')
    for key,default in (('wait_anime',30),('wait_donghua',60),('wait_series',60)):
        try:d[key]=int(d.get(key,default))
        except (TypeError,ValueError):raise ValueError('等待时间须为整数分钟') from None
        if not 0<=d[key]<=1440:raise ValueError('等待时间需在0至1440分钟')
    order=[x.strip().upper() for x in str(d.get('source_order') or 'CR > LINETV > Baha').split('>')]
    if sorted(order)!=['BAHA','CR','LINETV']:raise ValueError('来源顺序必须包含CR、LINETV和Baha各一次')
    d['source_order']=' > '.join('Baha' if x=='BAHA' else x for x in order)
    for key in PATH_KEYS.values():
        path=str(d.get(key) or '').strip()
        if path and (not pathlib.PurePosixPath(path).is_absolute() or '..' in pathlib.PurePosixPath(path).parts):raise ValueError('下载路径须为绝对路径，不能含上级跳转')
        d[key]=path
    try:count=int(d.get('feed_count',1))
    except (TypeError,ValueError):raise ValueError('RSS数量无效') from None
    if not 0<=count<=30:raise ValueError('RSS最多30条')
    feeds=[];seen=set()
    for i in range(count):
        p=f'feed_{i}_';url=str(d.get(p+'url') or '').strip()
        if not url:continue
        host=validate_url(url);sid=int(d.get(p+'site') or 0);policy=d.get(p+'policy') or 'auto';rules=d.get(p+'rules') or []
        if sid<=0 or policy not in ('auto','anime','donghua','series'):raise ValueError('请选择已配置站点与优选策略')
        if not isinstance(rules,list) or any(not isinstance(r,str) for r in rules):raise ValueError('规则组必须为选项列表')
        if url in seen:raise ValueError('同一RSS不可重复添加')
        seen.add(url);feeds.append({'id':hashlib.sha256((str(sid)+'\n'+url).encode()).hexdigest()[:24],'scope':hashlib.sha256((str(sid)+'\n'+url).encode()).hexdigest()[:24],'url':url,'host':host,'site_id':sid,'name':str(d.get(p+'name') or f'RSS {i+1}'),'enabled':bool(d.get(p+'enabled',True)),'policy':policy,'rules':rules})
    d['feeds']=feeds
    return d
