"""MoviePilot Neo adapter. Network and downloads exist only behind this boundary."""
import inspect
import ipaddress
import re
import socket
import time
from urllib.parse import urlsplit
from .config import PATH_KEYS, validate_url
from .features import extract_features, is_variety_extra
from .feedparse import _host_allowed, parse_rss
from .identity import explain_scope, valid_scope, year_conflict


class Held(ValueError):
    """A safe, human-readable reason without credentials."""


class HeldPermanent(Held):
    """Deterministic skip that should not be re-recognized on every poll."""


class HeldTemporary(Held):
    """Transient hold (e.g. TMDB not updated yet) eligible for backed-off retry."""


class SubmitRejected(Held):
    """Definite pre-submit rejection guaranteed never to have reached the downloader."""


class SubmitUnknown(Held):
    """Safe human-readable detail when submit outcome cannot be confirmed."""


def validate_configured_save_path(path, category=''):
    """Validate a configured save path against Neo's download directory allowlist when available."""
    if not path:
        return None
    try:
        from app.helper.directory import DirectoryHelper, validate_download_save_path
    except Exception:
        return path
    try:
        dirs = DirectoryHelper().get_download_dirs()
    except Exception:
        dirs = None
    if dirs == []:
        # Fresh/unconfigured Neo instance (e.g. isolated smoke container); defer to Neo defaults.
        return path
    try:
        return validate_download_save_path(path)
    except ValueError as err:
        prefix = f'分类「{category}」' if category else ''
        raise SubmitRejected(f'{prefix}{err}（{path}）') from None


_PRE_DOWNLOAD_REJECT_HINTS = (
    '保存路径',
    '允许的下载目录',
    '下载被事件取消',
)


def check_configured_paths(config):
    """Return safe diagnostic issues for any configured category path outside Neo's allowlist."""
    cfg = config or {}
    issues = []
    for category, key in PATH_KEYS.items():
        raw = str(cfg.get(key) or '').strip()
        if not raw:
            continue
        try:
            validate_configured_save_path(raw, category=category)
        except SubmitRejected as err:
            issues.append({
                'title': f'分类下载路径配置异常：{category}',
                'reason': f'{err}；请在 Neo「设定 → 目录」添加允许下载目录或修改插件路径',
            })
    return issues


class NeoBackend:
    def __init__(self, plugin, config):
        from app.chain.download import DownloadChain
        self.plugin = plugin
        self.config = config
        self.download = DownloadChain()
        self.contexts = {}
        self.episode_cache = {}

    def site(self, site_id):
        from app.db.site_oper import SiteOper
        row = SiteOper().get(site_id)
        if row is None:
            raise HeldTemporary('所选站点不存在，请先在Neo配置站点')
        return (
            row.to_dict()
            if hasattr(row, 'to_dict')
            else {k: getattr(row, k, None) for k in ('id', 'name', 'domain', 'url', 'cookie', 'ua')}
        )

    def fetch(self, feed):
        import requests
        site = self.site(feed['site_id'])
        host = validate_url(feed['url'])
        sitehost = urlsplit(site.get('url') or 'https://' + str(site.get('domain', ''))).hostname
        cfg = getattr(self, 'config', {}) or {}
        allow_sub = bool(cfg.get('allow_subdomains', False))
        if not _host_allowed(host, sitehost, allow_subdomains=allow_sub):
            raise Held('RSS域名与所选站点不符')
        resolved = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        if not resolved or any(not ipaddress.ip_address(r[4][0]).is_global for r in resolved):
            raise Held('RSS域名解析到非公网地址，已拒绝')
        headers = {'User-Agent': site.get('ua') or 'Mozilla/5.0'}
        if site.get('cookie'):
            headers['Cookie'] = site['cookie']
        s = requests.Session()
        s.trust_env = bool(cfg.get('follow_proxy', False))
        proxies = None
        if cfg.get('follow_proxy', False):
            try:
                from app.core.config import settings
                proxies = getattr(settings, 'PROXY', None) or None
            except Exception:
                proxies = None
        with s.get(
            feed['url'],
            headers=headers,
            proxies=proxies,
            timeout=(10, 25),
            allow_redirects=False,
            stream=True,
        ) as r:
            if r.status_code != 200:
                raise Held('RSS请求未成功，HTTP ' + str(r.status_code))
            chunks = []
            size = 0
            for chunk in r.iter_content(65536):
                size += len(chunk)
                if size > 4 * 1024 * 1024:
                    raise Held('RSS响应过大，已停止读取')
                chunks.append(chunk)
        return parse_rss(b''.join(chunks), host, allow_subdomains=allow_sub)

    def recognize(self, item, feed, *, _with_context=False, now=None):
        from app.chain.media import MediaChain
        from app.chain.tmdb import TmdbChain
        from app.core.context import Context, TorrentInfo
        from app.core.metainfo import MetaInfo
        from app.schemas.types import MediaType

        cfg = getattr(self, 'config', {}) or {}
        max_age_days = int(cfg.get('max_age_days', 0) or 0)
        published_at = item.get('published_at')
        if max_age_days > 0 and isinstance(published_at, (int, float)):
            ref_now = time.time() if now is None else now
            if ref_now - published_at > max_age_days * 86400:
                raise HeldPermanent(f'发布时间早于 {max_age_days} 天，已跳过旧种')

        meta = MetaInfo(title=item['title'], subtitle=item.get('description'))
        allow_pack = bool(cfg.get('allow_season_pack', True))
        allow_range = bool(cfg.get('allow_range_pack', False))
        scope, scope_reason = explain_scope(
            meta.season_list,
            meta.episode_list,
            allow_season_pack=allow_pack,
            allow_range_pack=allow_range,
        )
        if scope is None:
            raise HeldPermanent(scope_reason or '无法确认季号或季集范围，已跳过')
        scope_type, season, ep_start, ep_end = scope

        media = MediaChain().recognize_by_meta(meta, obtain_images=False)
        if not media or not media.tmdb_id or media.type != MediaType.TV:
            raise HeldPermanent('未识别到电视剧作品身份')
        media = MediaChain().supplement_tmdb_info(media, meta)

        category = media.category
        if category not in PATH_KEYS:
            raise HeldPermanent('分类未覆盖：' + str(category))
        if category == '综艺' and bool(cfg.get('skip_variety_extras', True)):
            if is_variety_extra(item['title'], item.get('description', '')):
                raise HeldPermanent('综艺衍生/花絮碎片，已跳过以防占用正片')

        cache_key = (media.tmdb_id, season)
        if cache_key not in self.episode_cache:
            self.episode_cache[cache_key] = TmdbChain().tmdb_episodes(tmdbid=media.tmdb_id, season=season)
        if not valid_scope(self.episode_cache[cache_key], scope):
            raise HeldTemporary('TMDB无此季集或元数据未更新，稍后重试')
        if year_conflict(getattr(meta, 'year', None), getattr(media, 'year', None), self.episode_cache[cache_key], scope):
            raise HeldTemporary(
                f'识别年份冲突（发行 {getattr(meta, "year", "")} vs TMDB {getattr(media, "year", "")}），暂缓待核对'
            )

        policy = feed['policy']
        if (
            (policy == 'anime' and category != '日番')
            or (policy == 'donghua' and category != '国漫')
            or (policy == 'cn_drama' and category != '国产剧')
            or (policy == 'variety' and category != '综艺')
            or (policy == 'series' and category in ('日番', '国漫', '欧美漫'))
        ):
            raise HeldPermanent('不符合此RSS选择的媒体类别')

        site = self.site(feed['site_id'])
        torrent = TorrentInfo(
            title=item['title'],
            description=item.get('description'),
            size=item.get('size', 0),
            enclosure=item['url'],
            page_url=item.get('page_url', ''),
            site=site['id'],
            site_name=site['name'],
            site_cookie=site.get('cookie'),
            site_ua=site.get('ua'),
        )
        groups = feed.get('rules') or []
        if groups:
            filtered = self.plugin.chain.filter_torrents(rule_groups=groups, torrent_list=[torrent], mediainfo=media)
            if not filtered:
                raise HeldPermanent('Neo优先级准入规则未通过')
            matched = filtered[0] if isinstance(filtered, (list, tuple)) and filtered else torrent
        else:
            # Optional category group check when user leaves rules blank; tolerate unconfigured groups.
            filtered = self.plugin.chain.filter_torrents(rule_groups=[category], torrent_list=[torrent], mediainfo=media)
            if not filtered:
                raise HeldPermanent('Neo优先级准入规则未通过')
            matched = filtered[0] if isinstance(filtered, (list, tuple)) and filtered else torrent

        feats = extract_features(item['title'], item.get('size', 0))
        if category == '国漫' and feats['resolution'] < 1080:
            raise HeldPermanent('国漫未达到1080p/2160p准入')

        poster = ''
        try:
            poster = str(media.get_poster_image() or getattr(media, 'poster_path', '') or '').strip()
        except Exception:
            poster = str(getattr(media, 'poster_path', '') or '').strip()

        context = Context(meta_info=meta, media_info=media, torrent_info=matched)
        payload = {
            'item': item,
            'feed': {k: feed.get(k) for k in ('id', 'site_id', 'name', 'policy', 'rules', 'tags')},
            'tmdbid': int(media.tmdb_id),
            'season': season,
            'episode': ep_start,
            'episode_end': ep_end,
            'scope_type': scope_type,
            'category': category,
            'title': media.title,
            'poster': poster,
            'site': site['name'],
            'size': feats['size'],
            'medium': feats['medium'],
        }
        kind_key = (
            'anime'
            if category == '日番'
            else 'donghua'
            if category == '国漫'
            else 'cn_drama'
            if category == '国产剧'
            else 'series'
        )
        result = {
            'tmdbid': int(media.tmdb_id),
            'season': season,
            'episode': ep_start,
            'episode_end': ep_end,
            'scope_type': scope_type,
            'episode_valid': True,
            'source': feats['source'],
            'platform': feats['platform'],
            'category': kind_key,
            'resolution': feats['resolution'],
            'size': feats['size'],
            'medium': feats['medium'],
            'hdr_tier': feats['hdr_tier'],
            'hq': feats['hq'],
            'fps60': feats['fps60'],
            'sdre': feats['sdre'],
            'codec_rank': feats['codec_rank'],
            'audio_rank': feats['audio_rank'],
            'official': feats['official'],
            'neo_priority': int(getattr(matched, 'pri_order', 0) or 0),
            'title': item['title'],
            'payload': payload,
        }
        return (result, context) if _with_context else result

    def _context_key(self, payload):
        item = payload.get('item') or {}
        return (
            str(item.get('id') or item.get('title') or ''),
            payload.get('tmdbid'),
            payload.get('season'),
            payload.get('episode'),
            payload.get('episode_end'),
            payload.get('scope_type', 'episode'),
        )

    def context(self, payload):
        # Validate persisted candidates once per backend instance and reuse that Context.
        cache = getattr(self, 'contexts', None)
        key = self._context_key(payload)
        if isinstance(cache, dict) and key in cache:
            return cache[key]
        result, context = self.recognize(payload['item'], payload['feed'], _with_context=True)
        expected = (
            payload['tmdbid'],
            payload['season'],
            payload.get('episode'),
            payload.get('episode_end', payload.get('episode') if payload.get('scope_type', 'episode') == 'episode' else None),
            payload.get('scope_type', 'episode'),
        )
        actual = (
            result['tmdbid'],
            result['season'],
            result['episode'],
            result['episode_end'],
            result['scope_type'],
        )
        if actual != expected:
            raise Held('候选身份发生变化，已停止提交')
        if isinstance(cache, dict):
            cache[key] = context
        return context

    def _title_names(self, context):
        norm = lambda x: re.sub(r'[^\w]', '', str(x or '')).casefold()
        media = context.media_info
        candidates = (
            getattr(context.meta_info, 'name', None),
            getattr(media, 'title', None),
            getattr(media, 'original_title', None),
            getattr(media, 'en_title', None),
        )
        names = {norm(x) for x in candidates} - {''}
        extra = getattr(media, 'names', None) or []
        if isinstance(extra, (list, tuple, set)):
            names |= {norm(x) for x in extra} - {''}
        return names

    def exists(self, payload):
        context = self.context(payload)
        scope_type = payload.get('scope_type', 'episode')
        # Season/range final packs supersede earlier single-episode catches;
        # deduplication across packs is handled by Store (work_key + best_tier).
        if scope_type in ('season', 'range'):
            tasks = self.download.list_torrents(
                downloader=self.config['downloader'] or None,
                include_all_tags=True,
            )
            if tasks is None:
                raise Held('无法确认下载器当前任务')
            target_title = re.sub(r'[^\w]', '', str((payload.get('item') or {}).get('title') or '')).casefold()
            target_size = int(payload.get('size') or (payload.get('item') or {}).get('size', 0) or 0)
            if target_title:
                for task in tasks:
                    if re.sub(r'[^\w]', '', str(task.title or '')).casefold() != target_title:
                        continue
                    # Guard against sites (e.g. HHWEB) whose single-episode and season-pack
                    # titles are identical: only treat as duplicate pack if size matches closely
                    # or the existing torrent actually contains multiple video files.
                    task_size = int(getattr(task, 'size', 0) or 0)
                    if target_size > 0 and task_size > 0:
                        ratio = min(task_size, target_size) / max(task_size, target_size)
                        if ratio < 0.75:
                            continue
                    elif hasattr(self.download, 'torrent_files'):
                        files = self.download.torrent_files(tid=task.hash, downloader=task.downloader) or []
                        video_cnt = sum(
                            1 for row in files
                            if (row.get('name', '') if isinstance(row, dict) else getattr(row, 'name', '')).rsplit('.', 1)[-1].lower()
                            in ('mkv', 'mp4', 'm4v', 'avi', 'mov', 'wmv', 'ts', 'm2ts', 'webm')
                        )
                        if video_cnt == 1:
                            continue
                    return True
            return False

        exists = self.download.media_exists(context.media_info, raise_on_query_failure=True)
        if exists and payload['episode'] in (exists.seasons or {}).get(payload['season'], []):
            return True
        tasks = self.download.list_torrents(
            downloader=self.config['downloader'] or None,
            include_all_tags=True,
        )
        if tasks is None:
            raise Held('无法确认下载器当前任务')
        from app.core.metainfo import MetaInfo
        norm = lambda x: re.sub(r'[^\w]', '', str(x or '')).casefold()
        names = self._title_names(context)
        coverage_unknown = False
        for task in tasks:
            meta = MetaInfo(title=task.title or '')
            if norm(meta.name) not in names or meta.begin_season != payload['season']:
                continue
            if payload['episode'] in (meta.episode_list or []):
                return True
            if not meta.episode_list:
                files = self.download.torrent_files(tid=task.hash, downloader=task.downloader)
                if not files:
                    coverage_unknown = True
                    continue
                media_seen = False
                for row in files:
                    name = row.get('name', '') if isinstance(row, dict) else getattr(row, 'name', '')
                    if not isinstance(name, str) or not name:
                        coverage_unknown = True
                        continue
                    suffix = name.rsplit('.', 1)[-1].lower()
                    if suffix in ('nfo', 'txt', 'srt', 'ass', 'ssa', 'sub', 'idx', 'vtt', 'jpg', 'jpeg', 'png', 'webp', 'sfv'):
                        continue
                    if suffix not in ('mkv', 'mp4', 'm4v', 'avi', 'mov', 'wmv', 'ts', 'm2ts', 'mts', 'mpg', 'mpeg', 'vob', 'webm', 'flv', 'rmvb', 'iso'):
                        coverage_unknown = True
                        continue
                    media_seen = True
                    try:
                        fm = MetaInfo(title=name.rsplit('/', 1)[-1])
                    except Exception:
                        coverage_unknown = True
                        continue
                    episodes = fm.episode_list or []
                    if (
                        type(fm.begin_season) is not int
                        or fm.begin_season <= 0
                        or not episodes
                        or any(type(e) is not int or e <= 0 for e in episodes)
                    ):
                        coverage_unknown = True
                        continue
                    if fm.begin_season == payload['season'] and payload['episode'] in episodes:
                        return True
                if not media_seen:
                    coverage_unknown = True
        if coverage_unknown:
            raise Held('已有关联下载任务，但文件覆盖范围未确认')
        return False

    def _resolve_tags(self, payload):
        scope_type = payload.get('scope_type', 'episode')
        feed_tags = str((payload.get('feed') or {}).get('tags') or '').strip()
        base_tags = feed_tags or str(self.config.get('tags') or 'RSSSELECT').strip() or 'RSSSELECT'
        if scope_type in ('season', 'range'):
            pack_tags = str(self.config.get('pack_tags') or '').strip()
            if pack_tags:
                if feed_tags:
                    parts = []
                    for token in (feed_tags + ',' + pack_tags).split(','):
                        tok = token.strip()
                        if tok and tok not in parts:
                            parts.append(tok)
                    return ','.join(parts)
                return pack_tags
        return base_tags

    def submit(self, payload):
        try:
            context = self.context(payload)
        except Held as err:
            raise SubmitRejected(str(err)) from None
        category = str(payload.get('category') or '')
        path = self.config.get(PATH_KEYS[category]) or None
        if path:
            path = validate_configured_save_path(path, category=category)
        label = self._resolve_tags(payload)
        kwargs = dict(
            context=context,
            downloader=self.config['downloader'] or None,
            save_path=path,
            label=label,
            username='RSS优选订阅',
            source='RssSelect',
        )
        supports_detail = False
        try:
            sig = inspect.signature(self.download.download_single)
            supports_detail = 'return_detail' in sig.parameters
        except (TypeError, ValueError):
            supports_detail = False
        if supports_detail:
            kwargs['return_detail'] = True
        raw = self.download.download_single(**kwargs)
        err_msg = ''
        if supports_detail and isinstance(raw, tuple) and len(raw) >= 2:
            did, err_msg = raw[0], str(raw[1] or '').strip()
        else:
            did = raw
        if not did:
            if err_msg:
                if any(hint in err_msg for hint in _PRE_DOWNLOAD_REJECT_HINTS):
                    prefix = f'分类「{category}」' if category else ''
                    path_hint = f'（{path}）' if path else ''
                    raise SubmitRejected(f'{prefix}{err_msg}{path_hint}')
                raise SubmitUnknown(f'提交结果未知（{err_msg}），已阻止自动重试')
            return None
        tasks = self.download.list_torrents(
            hashs=[str(did)],
            downloader=self.config['downloader'] or None,
            include_all_tags=True,
        )
        if not tasks or not any(str(t.hash).lower() == str(did).lower() for t in tasks):
            return None
        return str(did)
