"""Independent RSS择优 plugin for MoviePilot Neo, default disabled."""
import os
import threading
from apscheduler.triggers.cron import CronTrigger
from app.log import logger
from app.plugins import _PluginBase
from app.schemas.types import SystemConfigKey
from .backend import NeoBackend, check_configured_paths
from .config import normalize
from .runtime import Runtime
from .ui import make_form, make_page, normalize_poster_url


class RssSelect(_PluginBase):
    plugin_name = 'RSS优选订阅'
    plugin_desc = '多RSS按作品季集与整季终版择优，支持极致画质/P5、整季跨档与蓝光洗版、观察模式与Neo原生界面。'
    plugin_icon = 'https://raw.githubusercontent.com/Ebichuu/neo-rss-select/main/icons/rssselect.png'
    plugin_version = '0.3.9'
    plugin_author = 'Ebichuu'
    author_url = 'https://github.com/Ebichuu/neo-rss-select'
    plugin_config_prefix = 'rssselect_'
    plugin_order = 19
    auth_level = 1
    _enabled = False

    def init_plugin(self, config=None):
        self._config = normalize(config)
        CronTrigger.from_crontab(self._config['cron'])
        self._enabled = self._config['enabled']
        if not hasattr(self, '_scan_lock'):
            self._scan_lock = threading.Lock()
        if not hasattr(self, '_poster_warm_lock'):
            self._poster_warm_lock = threading.Lock()

    def get_state(self):
        return self._enabled

    @staticmethod
    def get_command():
        return []

    def get_api(self):
        return [
            {
                'path': '/reset',
                'endpoint': self.api_reset_work,
                'methods': ['POST'],
                'summary': '重置或忽略待核验作品状态',
                'description': '将处于 unknown 或 failed 的作品重置为等待择优，或人工标记为已处理。',
            },
            {
                'path': '/filter',
                'endpoint': self.api_set_filter,
                'methods': ['GET', 'POST'],
                'auth': 'bear',
                'summary': '切换最近提交筛选条件',
                'description': '按规格、多版PK、站点或作品名筛选插件数据页的最近提交列表。',
            },
        ]

    def api_reset_work(self, work_key: str = '', action: str = 'retry'):
        cfg = getattr(self, '_config', normalize({}))
        if not work_key or action not in ('retry', 'dismiss'):
            return {'success': False, 'message': '参数无效'}
        ok = Runtime(self.get_data_path() / 'state', cfg, None).reset_work(work_key, action=action)
        return {'success': ok, 'work_key': work_key, 'action': action}

    def api_set_filter(self, spec: str = '', site: str = '', title: str = '', expand: str = ''):
        allowed_specs = ('', 'all', '2160p', 'dvhdr', 'high', 'pk', '1080p', 'pack')
        spec_val = spec if spec in allowed_specs else 'all'
        if spec_val == '':
            spec_val = 'all'
        site_val = str(site or '').strip()[:40]
        if site_val == 'all':
            site_val = ''
        title_val = str(title or '').strip()[:80]
        if title_val == 'all':
            title_val = ''
        expand_val = str(expand or '').strip().lower() in ('1', 'true', 'yes', 'on')
        state = {'spec': spec_val, 'site': site_val, 'title': title_val, 'expand': expand_val}
        self.save_data('ui_filter', state)
        return {'success': True, **state}

    def get_service(self):
        if not self._enabled:
            return []
        return [
            {
                'id': 'RssSelect',
                'name': 'RSS优选订阅扫描',
                'trigger': CronTrigger.from_crontab(self._config['cron']),
                'func': self.scan,
                'kwargs': {},
            }
        ]

    def _site_icon_map(self):
        icons = {}
        try:
            from app.db.siteicon_oper import SiteIconOper
            rows = SiteIconOper().list() if hasattr(SiteIconOper(), 'list') else []
            for row in rows or []:
                dom = str(getattr(row, 'domain', '') or '').strip().lower()
                b64 = str(getattr(row, 'base64', '') or '').strip()
                if dom and b64:
                    icons[dom] = b64 if b64.startswith('data:image/') else f'data:image/png;base64,{b64}'
            if icons:
                return icons
        except Exception:
            pass
        try:
            from app.db import SessionFactory
            from app.db.models.siteicon import SiteIcon
            with SessionFactory() as db:
                for row in db.query(SiteIcon).all():
                    dom = str(getattr(row, 'domain', '') or '').strip().lower()
                    b64 = str(getattr(row, 'base64', '') or '').strip()
                    if dom and b64:
                        icons[dom] = b64 if b64.startswith('data:image/') else f'data:image/png;base64,{b64}'
        except Exception:
            pass
        return icons

    def _options(self):
        from urllib.parse import urlsplit
        from app.db.site_oper import SiteOper
        icon_map = self._site_icon_map()
        sites = []
        for s in SiteOper().list():
            dom = str(getattr(s, 'domain', '') or '').strip().lower()
            if not dom and getattr(s, 'url', None):
                dom = str(urlsplit(s.url).hostname or '').lower()
            entry = {'title': s.name, 'value': s.id}
            icon = icon_map.get(dom)
            if not icon and dom:
                # Try root domain fallback when site URL uses www.
                bare = dom[4:] if dom.startswith('www.') else dom
                icon = icon_map.get(bare)
            if icon:
                entry['icon'] = icon
            sites.append(entry)
        groups = self.systemconfig.get(SystemConfigKey.UserFilterRuleGroups) or []
        return sites, [{'title': g['name'], 'value': g['name']} for g in groups]

    def get_form(self):
        sites, groups = self._options()
        cfg = dict(getattr(self, '_config', normalize({})))
        cfg.pop('feeds', None)
        return make_form(cfg, sites, groups)

    def _poster_map(self):
        by_tmdb = {}
        by_title = {}
        try:
            from app.db import SessionFactory
            from app.db.models.downloadhistory import DownloadHistory
            with SessionFactory() as db:
                rows = (
                    db.query(
                        DownloadHistory.tmdbid,
                        DownloadHistory.title,
                        DownloadHistory.poster,
                        DownloadHistory.image,
                    )
                    .order_by(DownloadHistory.id.desc())
                    .limit(1000)
                    .all()
                )
                for tmdbid, title, poster, image in rows:
                    img = str(poster or image or '').strip()
                    if not img:
                        continue
                    if tmdbid and int(tmdbid) not in by_tmdb:
                        by_tmdb[int(tmdbid)] = img
                    t = str(title or '').strip()
                    if t and t not in by_title:
                        by_title[t] = img
        except Exception:
            pass
        return by_tmdb, by_title

    def _warm_poster_cache(self, raw_urls, *, limit=16):
        """Pre-warm Neo's own disk image cache via sync ImageHelper (immune to stuck async httpx pool)."""
        if os.environ.get('RSSSELECT_ISOLATED_SMOKE') == '1':
            return
        urls = []
        seen = set()
        for raw in raw_urls or ():
            norm = normalize_poster_url(raw)
            if norm and norm not in seen:
                seen.add(norm)
                urls.append(norm)
        if not urls:
            return
        try:
            from app.helper.image import ImageHelper
            ih = ImageHelper()
            fetched = 0
            for url in urls:
                if fetched >= limit:
                    break
                try:
                    cache_path = ih._prepare_cache_path(url)
                    if ih.file_cache.get(cache_path, region='images'):
                        continue
                    ih.fetch_image_with_mime_type(url=url, proxy=None, use_cache=True)
                    fetched += 1
                except Exception:
                    continue
        except Exception:
            pass

    def _schedule_poster_warm(self, snapshot, *, limit=16):
        if os.environ.get('RSSSELECT_ISOLATED_SMOKE') == '1':
            return
        urls = []
        for bucket, cap in (('waiting', 16), ('downloads', 24), ('observed', 8)):
            for row in (snapshot.get(bucket) or [])[:cap]:
                if row.get('poster'):
                    urls.append(row['poster'])
        if not urls:
            return
        if not hasattr(self, '_poster_warm_lock'):
            self._poster_warm_lock = threading.Lock()
        if not self._poster_warm_lock.acquire(blocking=False):
            return

        def _worker():
            try:
                self._warm_poster_cache(urls, limit=limit)
            finally:
                self._poster_warm_lock.release()

        threading.Thread(target=_worker, name='rssselect-poster-warm', daemon=True).start()

    def get_page(self):
        sites, _ = self._options()
        cfg = getattr(self, '_config', normalize({}))
        runtime = Runtime(self.get_data_path() / 'state', cfg, None)
        snapshot = runtime.snapshot()
        by_tmdb, by_title = self._poster_map()
        if by_tmdb or by_title:
            for bucket in ('downloads', 'waiting', 'observed'):
                for row in snapshot.get(bucket) or []:
                    if row.get('poster'):
                        continue
                    tid = row.get('tmdbid')
                    found = by_tmdb.get(int(tid)) if tid else None
                    if not found:
                        found = by_title.get(str(row.get('title') or '').strip())
                    if found:
                        row['poster'] = found
        self._schedule_poster_warm(snapshot, limit=20)
        path_issues = check_configured_paths(cfg)
        if path_issues:
            snapshot['issues'] = [*path_issues, *snapshot['issues']][:100]
        last = self.get_data('last_error')
        if last:
            snapshot['issues'].insert(0, {'title': '本轮扫描未完成', 'reason': last})
        ui_filter = self.get_data('ui_filter')
        if isinstance(ui_filter, dict):
            snapshot['active_filter'] = ui_filter
        return make_page(snapshot, cfg, sites)

    def scan(self):
        if not self._enabled or not self._scan_lock.acquire(blocking=False):
            return
        try:
            snapshot = Runtime(self.get_data_path() / 'state', self._config, NeoBackend(self, self._config)).run()
            self.save_data('last_error', '')
            self.save_data('last_totals', snapshot['totals'])
            self._schedule_poster_warm(snapshot, limit=12)
            logger.info('RSS优选订阅扫描完成；统计：%s', snapshot['totals'])
        except Exception as error:
            # Full exception messages can contain signed URLs. Do not log them.
            self.save_data('last_error', type(error).__name__)
            logger.error('RSS优选订阅扫描未完成：%s', type(error).__name__)
        finally:
            self._scan_lock.release()

    def stop_service(self):
        # Do not release in-flight claims, clear state, or force a downloader retry.
        self._enabled = False
