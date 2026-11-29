"""Independent RSS择优 plugin for MoviePilot Neo, default disabled."""
import threading
from apscheduler.triggers.cron import CronTrigger
from app.log import logger
from app.plugins import _PluginBase
from app.schemas.types import SystemConfigKey
from .backend import NeoBackend
from .config import normalize
from .runtime import Runtime
from .ui import make_form, make_page


class RssSelect(_PluginBase):
    plugin_name = 'RSS优选订阅'
    plugin_desc = '多RSS按作品季集与整季终版择优，支持极致画质/P5、蓝光洗版、观察模式与Neo原生界面。'
    plugin_icon = 'https://raw.githubusercontent.com/Ebichuu/neo-rss-select/main/icons/rssselect.png'
    plugin_version = '0.2.1'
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
            }
        ]

    def api_reset_work(self, work_key: str = '', action: str = 'retry'):
        cfg = getattr(self, '_config', normalize({}))
        if not work_key or action not in ('retry', 'dismiss'):
            return {'success': False, 'message': '参数无效'}
        ok = Runtime(self.get_data_path() / 'state', cfg, None).reset_work(work_key, action=action)
        return {'success': ok, 'work_key': work_key, 'action': action}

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

    def _options(self):
        from app.db.site_oper import SiteOper
        sites = [{'title': s.name, 'value': s.id} for s in SiteOper().list()]
        groups = self.systemconfig.get(SystemConfigKey.UserFilterRuleGroups) or []
        return sites, [{'title': g['name'], 'value': g['name']} for g in groups]

    def get_form(self):
        sites, groups = self._options()
        cfg = dict(getattr(self, '_config', normalize({})))
        cfg.pop('feeds', None)
        return make_form(cfg, sites, groups)

    def get_page(self):
        sites, _ = self._options()
        cfg = getattr(self, '_config', normalize({}))
        runtime = Runtime(self.get_data_path() / 'state', cfg, None)
        snapshot = runtime.snapshot()
        last = self.get_data('last_error')
        if last:
            snapshot['issues'].insert(0, {'title': '本轮扫描未完成', 'reason': last})
        return make_page(snapshot, cfg, sites)

    def scan(self):
        if not self._enabled or not self._scan_lock.acquire(blocking=False):
            return
        try:
            snapshot = Runtime(self.get_data_path() / 'state', self._config, NeoBackend(self, self._config)).run()
            self.save_data('last_error', '')
            self.save_data('last_totals', snapshot['totals'])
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
