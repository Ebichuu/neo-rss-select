"""MoviePilot Neo adapter. Network and downloads exist only behind this boundary."""
import hashlib,ipaddress,re,socket,time
from urllib.parse import urlsplit
from .config import PATH_KEYS,validate_url
from .feedparse import parse_rss
from .identity import single_episode,valid_episode

class Held(ValueError):
    """A safe, human-readable reason without credentials."""

class NeoBackend:
    def __init__(self,plugin,config):
        from app.chain.download import DownloadChain
        self.plugin=plugin;self.config=config;self.download=DownloadChain();self.contexts={};self.episode_cache={}

    def site(self,site_id):
        from app.db.site_oper import SiteOper
        row=SiteOper().get(site_id)
        if row is None:raise Held('所选站点不存在，请先在Neo配置站点')
        return row.to_dict() if hasattr(row,'to_dict') else {k:getattr(row,k,None) for k in ('id','name','domain','url','cookie','ua')}

    def fetch(self,feed):
        import requests
        site=self.site(feed['site_id']);host=validate_url(feed['url']);sitehost=urlsplit(site.get('url') or 'https://'+str(site.get('domain',''))).hostname
        if host!=sitehost:raise Held('RSS域名与所选站点不符')
        # Reject public-looking hostnames that resolve into a LAN/loopback address.
        resolved=socket.getaddrinfo(host,None,type=socket.SOCK_STREAM)
        if not resolved or any(not ipaddress.ip_address(r[4][0]).is_global for r in resolved):raise Held('RSS域名解析到非公网地址，已拒绝')
        headers={'User-Agent':site.get('ua') or 'Mozilla/5.0'}
        if site.get('cookie'):headers['Cookie']=site['cookie']
        s=requests.Session();s.trust_env=False
        with s.get(feed['url'],headers=headers,timeout=(10,25),allow_redirects=False,stream=True) as r:
            if r.status_code!=200:raise Held('RSS请求未成功，HTTP '+str(r.status_code))
            chunks=[];size=0
            for chunk in r.iter_content(65536):
                size+=len(chunk)
                if size>4*1024*1024:raise Held('RSS响应过大，已停止读取')
                chunks.append(chunk)
        return parse_rss(b''.join(chunks),host)

    def recognize(self,item,feed,*,_with_context=False):
        from app.chain.media import MediaChain
        from app.chain.tmdb import TmdbChain
        from app.core.metainfo import MetaInfo
        from app.core.context import Context,TorrentInfo
        from app.schemas.types import MediaType
        meta=MetaInfo(title=item['title'],subtitle=item.get('description'))
        pair=single_episode(meta.season_list,meta.episode_list)
        if pair is None:raise Held('整季/多集包暂缓：需核对完整覆盖范围')
        media=MediaChain().recognize_by_meta(meta,obtain_images=False)
        if not media or not media.tmdb_id or media.type!=MediaType.TV:raise Held('未可靠识别到电视剧作品身份')
        media=MediaChain().supplement_tmdb_info(media,meta);season,episode=pair;cache_key=(media.tmdb_id,season)
        if cache_key not in self.episode_cache:self.episode_cache[cache_key]=TmdbChain().tmdb_episodes(tmdbid=media.tmdb_id,season=season)
        if not valid_episode(self.episode_cache[cache_key],season,episode):raise Held('TMDB无此季集或元数据查询未确认；需核对篇章映射')
        category=media.category
        if category not in PATH_KEYS:raise Held('分类未覆盖：'+str(category))
        policy=feed['policy']
        if (policy=='anime' and category!='日番') or (policy=='donghua' and category!='国漫') or (policy=='series' and category in ('日番','国漫','欧美漫')):raise Held('不符合此RSS选择的媒体类别')
        site=self.site(feed['site_id']);torrent=TorrentInfo(title=item['title'],description=item.get('description'),size=item.get('size',0),enclosure=item['url'],page_url=item.get('page_url',''),site=site['id'],site_name=site['name'],site_cookie=site.get('cookie'),site_ua=site.get('ua'))
        # Reuse Neo rules, not a second unpublished whitelist. Category groups may not exist.
        groups=feed.get('rules') or ['电视剧收藏前置',category]
        if not self.plugin.chain.filter_torrents(rule_groups=groups,torrent_list=[torrent],mediainfo=media):raise Held('Neo优先级准入规则未通过')
        context=Context(meta_info=meta,media_info=media,torrent_info=torrent)
        payload={'item':item,'feed':{k:feed[k] for k in ('id','site_id','name','policy','rules')},'tmdbid':int(media.tmdb_id),'season':season,'episode':episode,'category':category,'title':media.title,'site':site['name']}
        source_match=re.search(r'(?i)(?<![A-Za-z])(?:CR|CRUNCHYROLL|LINETV|BAHA)(?![A-Za-z])',item['title']);source=source_match.group().upper() if source_match else 'OTHER';source='CR' if source=='CRUNCHYROLL' else source
        resolution=2160 if re.search(r'(?i)\b(?:2160p|4k)\b',item['title']) else 1080 if re.search(r'(?i)\b1080p\b',item['title']) else 0
        if category=='国漫' and resolution<1080:raise Held('国漫未达到1080p/2160p准入')
        result={'tmdbid':int(media.tmdb_id),'season':season,'episode':episode,'episode_valid':True,'source':source,'category':'anime' if category=='日番' else 'donghua' if category=='国漫' else 'series','resolution':resolution,'neo_priority':int(torrent.pri_order or 0),'title':item['title'],'payload':payload}
        return (result,context) if _with_context else result

    def context(self,payload):
        # Validate persisted candidates once and submit that exact validated Context.
        result,context=self.recognize(payload['item'],payload['feed'],_with_context=True)
        if (result['tmdbid'],result['season'],result['episode'])!=(payload['tmdbid'],payload['season'],payload['episode']):raise Held('候选身份发生变化，已停止提交')
        return context

    def exists(self,payload):
        context=self.context(payload)
        exists=self.download.media_exists(context.media_info,raise_on_query_failure=True)
        if exists and payload['episode'] in (exists.seasons or {}).get(payload['season'],[]):return True
        # Check current downloader facts too; old submission history is not current inventory.
        tasks=self.download.list_torrents(downloader=self.config['downloader'] or None,include_all_tags=True)
        if tasks is None:raise Held('无法确认下载器当前任务')
        from app.core.metainfo import MetaInfo
        norm=lambda x:re.sub(r'[^\w]','',str(x or '')).casefold()
        names={norm(context.meta_info.name),norm(context.media_info.title)}-{''}
        coverage_unknown=False
        for task in tasks:
            meta=MetaInfo(title=task.title or '')
            # Only exact title normalization and explicit episode coverage; never season-only pack.
            if norm(meta.name) not in names or meta.begin_season!=payload['season']:
                continue
            if payload['episode'] in (meta.episode_list or []):return True
            if not meta.episode_list:
                files=self.download.torrent_files(tid=task.hash,downloader=task.downloader)
                if not files:
                    coverage_unknown=True;continue
                media_seen=False
                for row in files:
                    name=row.get('name','') if isinstance(row,dict) else getattr(row,'name','')
                    if not isinstance(name,str) or not name:
                        coverage_unknown=True;continue
                    suffix=name.rsplit('.',1)[-1].lower()
                    if suffix in ('nfo','txt','srt','ass','ssa','sub','idx','vtt','jpg','jpeg','png','webp','sfv'):continue
                    if suffix not in ('mkv','mp4','m4v','avi','mov','wmv','ts','m2ts','mts','mpg','mpeg','vob','webm','flv','rmvb','iso'):
                        coverage_unknown=True;continue
                    media_seen=True
                    try:fm=MetaInfo(title=name.rsplit('/',1)[-1])
                    except Exception:
                        coverage_unknown=True;continue
                    episodes=fm.episode_list or []
                    if type(fm.begin_season) is not int or fm.begin_season<=0 or not episodes or any(type(e) is not int or e<=0 for e in episodes):
                        coverage_unknown=True;continue
                    if fm.begin_season==payload['season'] and payload['episode'] in episodes:return True
                if not media_seen:coverage_unknown=True
        if coverage_unknown:raise Held('已有关联下载任务，但文件覆盖范围未确认')
        return False

    def submit(self,payload):
        context=self.context(payload);path=self.config.get(PATH_KEYS[payload['category']]) or None
        did=self.download.download_single(context=context,downloader=self.config['downloader'] or None,save_path=path,label=self.config['tags'],username='RSS优选订阅',source='RssSelect')
        if not did:return None
        tasks=self.download.list_torrents(hashs=[str(did)],downloader=self.config['downloader'] or None,include_all_tags=True)
        if not tasks or not any(str(t.hash).lower()==str(did).lower() for t in tasks):return None
        return str(did)
