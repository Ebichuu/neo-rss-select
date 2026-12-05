"""Regression tests for v0.3.0 production audit hardening."""
import importlib.util
import pathlib
import sqlite3
import sys
import tempfile
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1] / 'plugins.v2/rssselect'
PKG_NAME = 'v030_test_plugin'
if PKG_NAME not in sys.modules:
    pkg = types.ModuleType(PKG_NAME)
    pkg.__path__ = [str(ROOT)]
    sys.modules[PKG_NAME] = pkg


def load_mod(name):
    full = f'{PKG_NAME}.{name}'
    spec = importlib.util.spec_from_file_location(full, ROOT / f'{name}.py')
    mod = importlib.util.module_from_spec(spec)
    sys.modules[full] = mod
    spec.loader.exec_module(mod)
    return mod


class V030HardeningTests(unittest.TestCase):
    def setUp(self):
        self.core = load_mod('core')
        self.feat = load_mod('features')
        self.idmod = load_mod('identity')
        self.rt = load_mod('runtime')
        self.be = load_mod('backend')
        self.ui = load_mod('ui')
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = pathlib.Path(self.temp.name) / 'state.sqlite'

    def mk(self, item_id, title, size_mb, *, kind='live_action', scope_type='episode', season=1, episode=1, pri=1):
        f = self.feat.extract_features(title, int(size_mb * 1024 * 1024))
        return self.core.Candidate(
            item_id=item_id, tmdb_id=500, season=season, episode=episode,
            tmdb_reliable=True, episode_valid=True, kind=kind,
            source=f['source'], resolution=f['resolution'], neo_priority=pri,
            payload={'title': '剧目', 'season': season, 'episode': episode, 'scope_type': scope_type,
                     'item': {'title': title, 'size': f['size']}, 'feed': {'id': 'f1', 'name': '观众', 'tags': 'OLD'}, 'site': '观众'},
            scope_type=scope_type, size=f['size'], medium=f['medium'], hdr_tier=f['hdr_tier'],
            hq=f['hq'], fps60=f['fps60'], sdre=f['sdre'], codec_rank=f['codec_rank'],
            audio_rank=f['audio_rank'], official=f['official'], platform=f['platform'],
        )

    def test_cross_scope_unknown_freezes_same_season_until_reset(self):
        store = self.core.Store(self.db, wait_anime=0, wait_pack=0)
        store.ingest_batch([self.core.FeedPoll('f1', [])], now=0)
        ep = self.mk('ep1', 'Show S01E01 1080p CR WEB-DL-ADWeb', 900, kind='anime', scope_type='episode', episode=1)
        pack = self.mk('pk1', 'Show S01 1080p BluRay Remux-AnimeF@ADE', 50000, kind='anime', scope_type='season', episode=None)
        store.ingest_batch([self.core.FeedPoll('f1', [ep])], now=10)
        c1 = store.claim_ready(now=10)
        self.assertEqual(len(c1), 1)
        store.record_outcome(c1[0], 'unknown', now=11)

        # Now a season pack for the SAME (tmdb_id=500, season=1) arrives -> must be frozen!
        store.ingest_batch([self.core.FeedPoll('f1', [pack])], now=20)
        self.assertEqual(store.claim_ready(now=9999), [])

        # Once operator resolves the unknown episode, season pack unblocks
        self.assertTrue(store.reset_work(c1[0].work_key, action='dismiss', now=100))
        c2 = store.claim_ready(now=9999)
        self.assertEqual(len(c2), 1)
        self.assertEqual(c2[0].work_key, 'tv:500:1:season')

    def test_upgrade_never_downgrades_if_higher_feed_disabled(self):
        store = self.core.Store(self.db, wait_pack=600, allow_bluray_upgrade=True)
        store.ingest_batch([self.core.FeedPoll('web', []), self.core.FeedPoll('bd', [])], now=0)
        web_pack = self.mk('w1', 'Show S01 2026 2160p DSNP WEB-DL DV H265-ADWeb', 40000, scope_type='season', episode=None)
        store.ingest_batch([self.core.FeedPoll('web', [web_pack])], now=10)
        c1 = store.claim_ready(now=1000)
        self.assertEqual(len(c1), 1)
        store.record_outcome(c1[0], 'success', now=1001)

        # Higher-tier BluRay Remux arrives on 'bd' feed -> reopens waiting
        remux = self.mk('r1', 'Show S01 2026 1080p BluRay Remux AVC FLAC-AnimeF@ADE', 90000, scope_type='season', episode=None)
        store.ingest_batch([self.core.FeedPoll('bd', [remux])], now=2000)
        # Another low-tier WEB-DL arrives on 'web' feed while 'bd' gets disabled
        web2 = self.mk('w2', 'Show S01 2026 1080p WEB-DL H264-ADWeb', 15000, scope_type='season', episode=None)
        store.ingest_batch([self.core.FeedPoll('web', [web2])], now=2100)
        # With 'bd' disabled, 'web' candidate has medium_rank(20) <= best_tier(20) -> MUST NOT claim!
        self.assertEqual(store.claim_ready(now=99999, active_feeds=['web']), [])

    def test_viu_low_bitrate_series_gets_extra_grace_window(self):
        store = self.core.Store(self.db, wait_series=3000)  # 50m base
        store.ingest_batch([self.core.FeedPoll('f1', [])], now=0)
        viu = self.mk('v1', 'Hide and Seek S01E09 2026 1080p Viu WEB-DL H264 AAC-ADWeb', 800)
        store.ingest_batch([self.core.FeedPoll('f1', [viu])], now=100)
        # At +50m (3100), Viu must STILL wait (extra 40m grace = 5400s total)
        self.assertEqual(store.claim_ready(now=3100), [])
        # friDay arrives at +82m (5020) -> beats Viu and claims immediately after 50m base wait!
        friday = self.mk('f2', 'Hide and Seek S01E09 2026 1080p friDay WEB-DL H264 AAC-DramaS@ADWeb', 4200)
        store.ingest_batch([self.core.FeedPoll('f1', [friday])], now=5020)
        claims = store.claim_ready(now=5020)
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0].candidate.item_id, 'f2')
        self.assertEqual(len(claims[0].losers), 1)
        self.assertEqual(claims[0].losers[0].item_id, 'v1')

    def test_year_conflict_blocks_misidentified_show_but_allows_long_running(self):
        # Case 1: 2026《反诈对决》误认成 2023《反诈风暴》 -> MUST conflict
        eps_2023 = [{'season_number': 1, 'episode_number': 10, 'air_date': '2023-08-15'}]
        self.assertTrue(self.idmod.year_conflict(2026, 2023, eps_2023, ('episode', 1, 10, 10)))

        # Case 2: 2010《非你莫属》在 2026 年播 S2026E65 (标题标 2010，剧首播 2010) -> OK
        eps_2026 = [{'season_number': 2026, 'episode_number': 65, 'air_date': '2026-11-29'}]
        self.assertFalse(self.idmod.year_conflict(2010, 2010, eps_2026, ('episode', 2026, 65, 65)))

        # Case 3: 2020《凡人修仙传》在 2026 年播 S01E202，若标题标 2026 但该集 air_date 为 2026 -> OK
        eps_fr = [{'season_number': 1, 'episode_number': 202, 'air_date': '2026-11-28'}]
        self.assertFalse(self.idmod.year_conflict(2026, 2020, eps_fr, ('episode', 1, 202, 202)))

    def test_live_downloads_persist_losers_refresh_feed_config_and_audit_ignored(self):
        class StubBackend:
            def __init__(self):
                self.items = {}
                self.submitted = []

            def fetch(self, f):
                return self.items.get(f['id'], [])

            def recognize(self, item, feed):
                if item.get('bad'):
                    raise self.be_err('未识别到电视剧作品身份')
                f = self.feat_mod.extract_features(item['title'], item['size'])
                return {
                    'tmdbid': 900, 'season': 1, 'episode': 10, 'episode_end': 10, 'scope_type': 'episode',
                    'episode_valid': True, 'source': f['source'], 'platform': f['platform'],
                    'category': 'cn_drama', 'resolution': f['resolution'], 'size': f['size'],
                    'medium': f['medium'], 'hdr_tier': f['hdr_tier'], 'hq': f['hq'], 'fps60': f['fps60'],
                    'sdre': f['sdre'], 'codec_rank': f['codec_rank'], 'audio_rank': f['audio_rank'],
                    'official': f['official'], 'neo_priority': 1, 'title': item['title'],
                    'payload': {'title': '不为人知的故事', 'season': 1, 'episode': 10, 'scope_type': 'episode',
                                'site': '观众', 'feed': {'id': feed['id'], 'name': feed['name'], 'tags': feed.get('tags', '')},
                                'item': item, 'size': f['size']},
                }

            def exists(self, p):
                return False

            def submit(self, p):
                self.submitted.append(p)
                return 'a' * 40

        b = StubBackend()
        b.be_err = self.be.HeldPermanent
        b.feat_mod = self.feat
        with tempfile.TemporaryDirectory() as d:
            cfg = {'feeds': [{'id': 'f1', 'enabled': True, 'name': '观众', 'tags': 'OLD_TAG', 'policy': 'auto', 'rules': []}],
                   'wait_cn': 60, 'dry_run': False}
            r = self.rt.Runtime(d, cfg, b)
            r.run(now=0)
            b.items['f1'] = [
                {'id': 'bad', 'title': 'Unknown Short 2026', 'size': 100, 'bad': True},
                {'id': 'low', 'title': 'Show S01E10 2026 1080p YK WEB-DL H264 AAC-ADWeb', 'size': 240_000_000},
                {'id': 'hi', 'title': 'Show S01E10 2026 2160p YK HQ WEB-DL H265 DV AAC-ADWeb', 'size': 4_700_000_000},
            ]
            # Before claim, simulate user editing feed tag to NEW_TAG
            cfg['feeds'][0]['tags'] = 'NEW_TAG'
            snap = r.run(now=100)
            self.assertEqual(len(b.submitted), 1)
            self.assertEqual(b.submitted[0]['feed']['tags'], 'NEW_TAG')
            self.assertEqual(len(snap['downloads']), 1)
            self.assertEqual(len(snap['downloads'][0]['losers']), 1)
            self.assertIn('1080p YK', snap['downloads'][0]['losers'][0]['resource_name'])
            self.assertEqual(len(snap['skipped']), 1)
            self.assertIn('Unknown Short 2026', snap['skipped'][0]['title'])

            page = self.ui.make_page(snap, {'enabled': True}, [])
            encoded = str(page)
            self.assertIn('同池淘汰候选 · 1 条', encoded)
            self.assertIn('近期跳过 / 过滤记录', encoded)

    def test_hfr_feature_and_ui_icon_fixes(self):
        title = 'Blossom in Darkness S01 2026 2160p YK WEB-DL H.265 HFR AAC2.0-HHWEB'
        f = self.feat.extract_features(title, 3 * 1024**3)
        self.assertTrue(f['hfr'])
        self.assertTrue(f['fps60'])
        specs, _ = self.ui._resource_parts(title)
        self.assertIn('HFR', specs)

        form, _ = self.ui.make_form({}, [], [])
        self.assertNotIn('mdi-sliders-h', str(form))
        self.assertIn('mdi-tune-vertical', str(form))

    def test_v2_schema_migrates_to_v3(self):
        db = sqlite3.connect(self.db)
        try:
            db.executescript(
                "CREATE TABLE feeds (feed_hash TEXT PRIMARY KEY);"
                "CREATE TABLE seen (feed_hash TEXT NOT NULL, item_hash TEXT NOT NULL, PRIMARY KEY(feed_hash, item_hash));"
                "CREATE TABLE works (work_key TEXT PRIMARY KEY, kind TEXT NOT NULL, scope_type TEXT NOT NULL DEFAULT 'episode', "
                "first_seen REAL NOT NULL, state TEXT NOT NULL DEFAULT 'waiting', attempts INTEGER NOT NULL DEFAULT 0, "
                "retry_after REAL, token TEXT, chosen TEXT, best_tier INTEGER NOT NULL DEFAULT 0);"
                "CREATE TABLE candidates (work_key TEXT NOT NULL, feed_hash TEXT NOT NULL, item_hash TEXT NOT NULL, data TEXT NOT NULL, "
                "PRIMARY KEY(work_key, feed_hash, item_hash));"
                "CREATE TABLE ignored (feed_hash TEXT NOT NULL, item_hash TEXT NOT NULL, until REAL, reason TEXT NOT NULL DEFAULT '', "
                "PRIMARY KEY(feed_hash, item_hash));"
                "PRAGMA user_version=2;"
            )
            db.commit()
        finally:
            db.close()
        store = self.core.Store(self.db)
        store.mark_ignored('f', 'i', reason='test', title='Sample Title', feed_name='AUD', now=123)
        rec = store.recent_ignored(5)
        self.assertEqual(rec[0]['title'], 'Sample Title')
        self.assertEqual(rec[0]['feed'], 'AUD')

    def test_v031_upgrade_toggle_off_blocks_queued_upgrade_and_ui_stats_filter(self):
        # 1. Closing allow_bluray_upgrade mid-wait blocks queued upgrade claim
        store = self.core.Store(self.db, wait_pack=600, allow_bluray_upgrade=True)
        store.ingest_batch([self.core.FeedPoll('f1', [])], now=0)
        web = self.mk('w1', 'Show S01 2026 2160p DSNP WEB-DL DV H265-ADWeb', 40000, scope_type='season', episode=None)
        store.ingest_batch([self.core.FeedPoll('f1', [web])], now=10)
        c1 = store.claim_ready(now=1000)
        store.record_outcome(c1[0], 'success', now=1001)
        remux = self.mk('r1', 'Show S01 2026 1080p BluRay Remux AVC FLAC-AnimeF@ADE', 90000, scope_type='season', episode=None)
        store.ingest_batch([self.core.FeedPoll('f1', [remux])], now=2000)
        # User turns off allow_bluray_upgrade while remux is queued
        store_off = self.core.Store(self.db, wait_pack=600, allow_bluray_upgrade=False)
        self.assertEqual(store_off.claim_ready(now=99999), [])

        # 2. UI spec stats & quick filter chips
        downloads = [
            {'title': '剧A', 'episode': 'S01E01', 'site': '观众', 'competing': 4,
             'resource_name': 'ShowA S01E01 2026 2160p TX WEB-DL H265 HDR 60FPS-ADWeb'},
            {'title': '剧B', 'episode': 'S01E02', 'site': '观众', 'competing': 6,
             'resource_name': 'ShowB S01E02 2026 2160p YK HQ WEB-DL H265 DV-ADWeb'},
            {'title': '剧C', 'episode': 'S01E03', 'site': '憨憨', 'competing': 1,
             'resource_name': 'ShowC S01E03 2026 1080p Viu WEB-DL H264-HHWEB'},
        ]
        st = self.ui._spec_stats(downloads)
        self.assertEqual(st['n_4k'], 2)
        self.assertEqual(st['n_dv'], 1)
        self.assertEqual(st['n_hdr'], 1)
        self.assertEqual(st['n_high'], 2)
        self.assertEqual(st['saved'], 8)

        page_all = self.ui.make_page({'downloads': downloads}, {'enabled': True}, [])
        self.assertIn('画质规格统计', str(page_all))
        self.assertIn('省 8 版', str(page_all))
        self.assertIn('plugin/RssSelect/filter', str(page_all))

        page_1080 = self.ui.make_page(
            {'downloads': downloads, 'active_filter': {'spec': '1080p', 'site': '憨憨'}},
            {'enabled': True},
            [],
        )
        cards = [n for n in page_1080 if 'rssselect-download-card' in str(n.get('props', {}).get('class', ''))]
        self.assertEqual(len(cards), 1)
        self.assertIn('剧C', str(cards[0]))

        # 2b. Per-title filter & expand-all toggle
        page_title = self.ui.make_page(
            {'downloads': downloads, 'active_filter': {'spec': 'all', 'site': '', 'title': '剧B', 'expand': True}},
            {'enabled': True},
            [],
        )
        cards_b = [n for n in page_title if 'rssselect-download-card' in str(n.get('props', {}).get('class', ''))]
        self.assertEqual(len(cards_b), 1)
        self.assertIn('剧B', str(cards_b[0]))
        self.assertIn('作品：剧B ×', str(page_title))
        many = [{'title': f'剧{i}', 'episode': 'S01E01', 'resource_name': 'Show 2160p DV'} for i in range(12)]
        page_exp = self.ui.make_page({'downloads': many, 'active_filter': {'expand': True}}, {'enabled': True}, [])
        cards_exp = [n for n in page_exp if 'rssselect-download-card' in str(n.get('props', {}).get('class', ''))]
        self.assertEqual(len(cards_exp), 12)

        # 3. Outer switch in form is visible directly outside expansion panel
        form, _ = self.ui.make_form({
            'feed_count': 1, 'feed_0_url': 'https://a.example/rss', 'feed_0_site': 1, 'feed_0_name': '主站',
        }, [{'title': '观众', 'value': 1}], [])
        self.assertIn('展开编辑地址、站点与规则', str(form))

    def test_v033_submit_rejected_vs_unknown_and_persistent_issue_reasons(self):
        """Pre-submit path rejection records 'failed' with exact reason & survives later scans."""
        import json
        backend_mod = self.be

        class RejectThenFixBackend:
            def __init__(self, feat_mod):
                self.feat = feat_mod
                self.items = {}
                self.mode = 'reject_path'
                self.sent = []

            def fetch(self, feed):
                return self.items.get(feed['id'], [])

            def recognize(self, item, feed):
                feats = self.feat.extract_features(item['title'], item.get('size', 0))
                return {
                    'tmdbid': item['tmdbid'], 'season': 1, 'episode': item['ep'], 'episode_end': item['ep'],
                    'scope_type': 'episode', 'episode_valid': True,
                    'source': feats['source'], 'platform': feats['platform'],
                    'category': 'series', 'resolution': feats['resolution'],
                    'size': feats['size'], 'medium': feats['medium'],
                    'hdr_tier': feats['hdr_tier'], 'hq': feats['hq'],
                    'fps60': feats['fps60'], 'sdre': feats['sdre'],
                    'codec_rank': feats['codec_rank'], 'audio_rank': feats['audio_rank'],
                    'official': feats['official'], 'neo_priority': 1,
                    'title': item['title'],
                    'payload': {
                        'item': item, 'feed': dict(feed),
                        'tmdbid': item['tmdbid'], 'season': 1, 'episode': item['ep'], 'episode_end': item['ep'],
                        'scope_type': 'episode', 'category': '纪录片',
                        'title': '蓝色星球3', 'site': '憨憨', 'size': feats['size'], 'medium': feats['medium'],
                    },
                }

            def exists(self, payload):
                return False

            def submit(self, payload):
                if self.mode == 'reject_path':
                    raise backend_mod.SubmitRejected('分类「纪录片」保存路径不在允许的下载目录范围内（/vol02/20-其他）')
                if self.mode == 'unknown_detail':
                    raise backend_mod.SubmitUnknown('提交结果未知（下载器无响应），已阻止自动重试')
                self.sent.append(payload)
                return 'b' * 40

        b = RejectThenFixBackend(self.feat)
        cfg = {'feeds': [{'id': 'f1', 'enabled': True, 'name': 'HH', 'policy': 'auto', 'rules': [], 'tags': 'HH'}]}
        rt = self.rt.Runtime(self.temp.name, cfg, b)
        rt.run(now=0)

        # 1. Pre-submit path rejection -> state='failed' (NOT 'unknown'), exact reason persisted
        b.items = {'f1': [{'id': 'doc1', 'tmdbid': 208929, 'ep': 5, 'title': 'Blue Planet III S01E05 2160p DV-HHWEB', 'size': 3000}]}
        snap = rt.run(now=10)
        rep = {w['work_key']: w for w in rt.store.public_report()}
        self.assertEqual(rep['tv:208929:1:5']['state'], 'failed')
        self.assertTrue(any('保存路径不在允许的下载目录范围内' in i.get('reason', '') for i in snap['issues']))

        # 2. Subsequent empty scan MUST preserve active failed/unknown items in display.json['issues']
        rt.run(now=60)
        persisted = json.loads((pathlib.Path(self.temp.name) / 'display.json').read_text(encoding='utf-8'))
        self.assertTrue(any(
            i.get('work_key') == 'tv:208929:1:5' and '保存路径不在允许的下载目录范围内' in i.get('reason', '')
            for i in persisted['issues']
        ))

        # 3. Once user fixes the allowed path, bounded backoff retry (RETRY_SECONDS=1800) recovers cleanly!
        b.mode = 'ok'
        snap_ok = rt.run(now=2000)
        self.assertEqual(len(b.sent), 1)
        self.assertEqual(snap_ok['totals']['downloads'], 1)
        self.assertEqual(snap_ok['totals']['attention'], 0)

        # 4. Genuine SubmitUnknown stays frozen in 'unknown', persists across scans, and clears on dismiss
        b.mode = 'unknown_detail'
        b.items['f1'].append({'id': 'doc2', 'tmdbid': 208929, 'ep': 6, 'title': 'Blue Planet III S01E06 2160p DV-HHWEB', 'size': 3000})
        rt.run(now=3000)
        rt.run(now=3100)  # later empty scan
        persisted2 = json.loads((pathlib.Path(self.temp.name) / 'display.json').read_text(encoding='utf-8'))
        self.assertTrue(any(
            i.get('work_key') == 'tv:208929:1:6' and '下载器无响应' in i.get('reason', '')
            for i in persisted2['issues']
        ))
        self.assertTrue(rt.reset_work('tv:208929:1:6', action='dismiss', now=3200))
        persisted3 = json.loads((pathlib.Path(self.temp.name) / 'display.json').read_text(encoding='utf-8'))
        self.assertFalse(any(i.get('work_key') == 'tv:208929:1:6' for i in persisted3['issues']))

        # 5. NeoBackend.submit() inspects return_detail=True and classifies Neo path rejection as SubmitRejected
        class FakeDownload:
            def download_single(self, context, downloader=None, save_path=None, label=None,
                                username=None, source=None, return_detail=False):
                return (None, '保存路径不在允许的下载目录范围内') if return_detail else None

            def list_torrents(self, **kwargs):
                return []

        nb = object.__new__(backend_mod.NeoBackend)
        nb.config = {'downloader': '', 'tags': 'RSSSELECT', 'path_documentary': '/vol02/20-其他'}
        nb.download = FakeDownload()
        nb.context = lambda payload: object()
        with self.assertRaises(backend_mod.SubmitRejected) as ctx:
            nb.submit({'category': '纪录片', 'scope_type': 'episode', 'feed': {}})
        self.assertIn('保存路径不在允许的下载目录范围内', str(ctx.exception))

        # 6. AV1 is never misparsed as a release group
        self.assertEqual(self.feat.extract_group('Show S01 1080p BluRay OPUS-AV1'), '')

        # 7. v0.3.4: /filter API declares auth='bear', display date trims 'T'/':00', filter bar uses structured rows
        init_src = (ROOT / '__init__.py').read_text(encoding='utf-8')
        self.assertIn("'auth': 'bear'", init_src)
        self.assertEqual(self.ui._format_display_date('2026-12-01T15:10:00'), '2026-12-01 15:10')
        self.assertEqual(self.ui._format_display_date('2026-01-01'), '2026-01-01')
        page_bar = self.ui.make_page({
            'downloads': [
                {'title': '剧A', 'episode': 'S01E01', 'site': '观众', 'size_text': '12.34 GB',
                 'date': '2026-12-01T15:10:00', 'resource_name': 'ShowA S01E01 2160p DV-ADWeb'},
                {'title': '剧B', 'episode': 'S01E02', 'site': '憨憨', 'size_text': '1.20 GB',
                 'date': '2026-12-01T14:20:00', 'resource_name': 'ShowB S01E02 1080p-HHWEB'},
            ],
        }, {'enabled': True}, [])
        rendered = str(page_bar)
        self.assertIn('规格', rendered)
        self.assertIn('站点', rendered)
        self.assertIn('2026-12-01 15:10', rendered)

    def test_v035_web_pack_cross_tier_upgrade_legacy_compat_and_anti_downgrade(self):
        store = self.core.Store(self.db, wait_pack=600, allow_bluray_upgrade=True)
        store.ingest_batch([self.core.FeedPoll('f1', [])], now=0)

        # 1. Submit 1080p SDR WEB season pack
        w1080 = self.mk('p1', 'Happy Home S01 2026 1080p WEB-DL H264 AAC-HHWEB', 8000, scope_type='season', episode=None)
        store.ingest_batch([self.core.FeedPoll('f1', [w1080])], now=10)
        c1 = store.claim_ready(now=700)
        self.assertEqual(len(c1), 1)
        self.assertFalse(c1[0].is_upgrade)
        self.assertTrue(store.record_outcome(c1[0], 'success', now=701))

        # 2. Simulate legacy pre-v0.3.5 DB row where best_tier was raw medium_rank=20
        db = sqlite3.connect(self.db)
        try:
            db.execute("UPDATE works SET best_tier=20 WHERE work_key=?", (c1[0].work_key,))
            db.commit()
        finally:
            db.close()

        # 3. Same-tier 1080p SDR from another group must NOT reopen
        w1080_dup = self.mk('p2', 'Happy Home S01 2026 1080p WEB-DL H265 AAC-ADWeb', 9500, scope_type='season', episode=None)
        store.ingest_batch([self.core.FeedPoll('f1', [w1080_dup])], now=1000)
        self.assertEqual(store.claim_ready(now=5000), [])

        # 4. Higher-tier 2160p SDR WEB pack arrives -> MUST reopen & upgrade!
        w4k = self.mk('p3', 'Happy Home S01 2026 2160p WEB-DL H265 AAC-HHWEB', 31000, scope_type='season', episode=None)
        store.ingest_batch([self.core.FeedPoll('f1', [w4k])], now=6000)
        c2 = store.claim_ready(now=6700)
        self.assertEqual(len(c2), 1)
        self.assertEqual(c2[0].candidate.item_id, 'p3')
        self.assertTrue(c2[0].is_upgrade)
        self.assertTrue(store.record_outcome(c2[0], 'success', now=6701))

        # 5. Higher-tier 2160p HDR arrives -> upgrades; then 2160p DV arrives -> upgrades
        whdr = self.mk('p4', 'Happy Home S01 2026 2160p WEB-DL H265 HDR AAC-HHWEB', 60000, scope_type='season', episode=None)
        store.ingest_batch([self.core.FeedPoll('f1', [whdr])], now=10000)
        c3 = store.claim_ready(now=10700)
        self.assertEqual(len(c3), 1)
        self.assertEqual(c3[0].candidate.item_id, 'p4')
        self.assertTrue(c3[0].is_upgrade)
        self.assertTrue(store.record_outcome(c3[0], 'success', now=10701))

        wdv = self.mk('p5', 'Happy Home S01 2026 2160p WEB-DL H265 DV AAC-ADWeb', 55000, scope_type='season', episode=None)
        store.ingest_batch([self.core.FeedPoll('f1', [wdv])], now=15000)
        c4 = store.claim_ready(now=15400)  # top pack early confirm 300s
        self.assertEqual(len(c4), 1)
        self.assertEqual(c4[0].candidate.item_id, 'p5')
        self.assertTrue(c4[0].is_upgrade)
        self.assertTrue(store.record_outcome(c4[0], 'success', now=15401))

        # 6. Lower-tier 2160p HDR arriving after DV must NOT reopen
        whdr2 = self.mk('p6', 'Happy Home S01 2026 2160p WEB-DL H265 HDR DDP5.1-ADWeb', 65000, scope_type='season', episode=None)
        store.ingest_batch([self.core.FeedPoll('f1', [whdr2])], now=20000)
        self.assertEqual(store.claim_ready(now=99999), [])

        # 7. Single episodes must STILL never reopen on late higher WEB candidate
        ep1 = self.mk('e1', 'Happy Home S01E01 2026 1080p WEB-DL H264-ADWeb', 800, scope_type='episode', episode=1)
        store.ingest_batch([self.core.FeedPoll('f1', [ep1])], now=30000)
        ce = store.claim_ready(now=35000)
        self.assertEqual(len(ce), 1)
        self.assertTrue(store.record_outcome(ce[0], 'success', now=35001))
        ep2 = self.mk('e2', 'Happy Home S01E01 2026 2160p WEB-DL H265 DV-ADWeb', 4000, scope_type='episode', episode=1)
        store.ingest_batch([self.core.FeedPoll('f1', [ep2])], now=36000)
        self.assertEqual(store.claim_ready(now=99999), [])

    def test_v035_late_season_candidate_preserves_status_and_heals_incomplete(self):
        import json

        class PackBackend:
            def __init__(self, feat_mod):
                self.feat = feat_mod
                self.items = {}
                self.sent = []

            def fetch(self, f):
                return self.items.get(f['id'], [])

            def recognize(self, item, feed):
                f = self.feat.extract_features(item['title'], item['size'])
                return {
                    'tmdbid': 777, 'season': 1, 'episode': None, 'episode_end': None, 'scope_type': 'season',
                    'episode_valid': True, 'source': f['source'], 'platform': f['platform'],
                    'category': 'series', 'resolution': f['resolution'], 'size': f['size'],
                    'medium': f['medium'], 'hdr_tier': f['hdr_tier'], 'hq': f['hq'], 'fps60': f['fps60'],
                    'sdre': f['sdre'], 'codec_rank': f['codec_rank'], 'audio_rank': f['audio_rank'],
                    'official': f['official'], 'neo_priority': 1, 'title': item['title'],
                    'payload': {'title': '两京十五日', 'season': 1, 'episode': None, 'scope_type': 'season',
                                'site': '观众', 'feed': {'id': feed['id'], 'name': feed['name']}, 'item': item, 'size': f['size']},
                }

            def exists(self, p):
                return False

            def submit(self, p):
                self.sent.append(p)
                return 'b' * 40

        b = PackBackend(self.feat)
        cfg = {'feeds': [{'id': 'f1', 'enabled': True, 'name': '观众'}], 'wait_pack': 10, 'allow_bluray_upgrade': True}
        rt = self.rt.Runtime(self.temp.name, cfg, b)
        rt.run(now=0)
        b.items['f1'] = [{'id': 'dv1', 'title': 'Show S01 2026 2160p WEB-DL H265 DV-ADWeb', 'size': 50_000_000_000}]
        snap1 = rt.run(now=10)
        self.assertEqual(snap1['totals']['downloads'], 0)
        snap2 = rt.run(now=400)
        self.assertEqual(snap2['totals']['downloads'], 1)
        self.assertNotIn('提交展示记录不完整', str(snap2['issues']))

        # Late lower-tier WEB season pack arrives -> must NOT strip 'status' or flip incomplete!
        b.items['f1'].append({'id': 'sdr1', 'title': 'Show S01 2026 2160p WEB-DL H265-HHWEB', 'size': 30_000_000_000})
        snap3 = rt.run(now=1000)
        self.assertEqual(snap3['totals']['downloads'], 1)
        self.assertNotIn('提交展示记录不完整', str(snap3['issues']))

        # Simulate pre-v0.3.5 corrupted display.json where season record lost 'status' and flagged incomplete
        dp = pathlib.Path(self.temp.name) / 'display.json'
        corrupted = json.loads(dp.read_text(encoding='utf-8'))
        corrupted['records']['tv:777:1:season'].pop('status', None)
        corrupted['incomplete'] = True
        dp.write_text(json.dumps(corrupted, ensure_ascii=False), encoding='utf-8')
        snap_healed = rt.run(now=1200)
        self.assertEqual(snap_healed['totals']['downloads'], 1)
        self.assertNotIn('提交展示记录不完整', str(snap_healed['issues']))

    def test_v035_variety_extras_range_continuity_and_ui_filter_summary(self):
        # 1. Variety extras catch Coming / Documentary / 音乐人来了 / 全纪实
        self.assertTrue(self.feat.is_variety_extra('Melody Journey S03E04 Coming 2026 1080p iQIYI WEB-DL H264-ADWeb'))
        self.assertTrue(self.feat.is_variety_extra('Melody Journey S03E04 Documentary 2026 2160p iQIYI WEB-DL-ADWeb'))
        self.assertTrue(self.feat.is_variety_extra('Melody Journey S03E04 2026 1080p', '音乐人来了 第04期'))
        self.assertTrue(self.feat.is_variety_extra('Melody Journey S03E04 2026 1080p', '全纪实 第04期'))
        self.assertFalse(self.feat.is_variety_extra('Melody Journey S03E04 2026 2160p iQIYI WEB-DL H265-ADWeb', '第04期正片'))

        # 2. Range pack rejects non-contiguous episode list [7, 9] and checks middle episodes in valid_scope
        self.assertIsNone(self.idmod.parse_scope([1], [7, 9], allow_range_pack=True))
        self.assertEqual(self.idmod.parse_scope([1], [7, 8, 9], allow_range_pack=True), ('range', 1, 7, 9))
        eps_gap = [{'season_number': 1, 'episode_number': 7}, {'season_number': 1, 'episode_number': 9}]
        self.assertFalse(self.idmod.valid_scope(eps_gap, ('range', 1, 7, 9)))
        eps_full = [{'season_number': 1, 'episode_number': i} for i in (7, 8, 9)]
        self.assertTrue(self.idmod.valid_scope(eps_full, ('range', 1, 7, 9)))

        # 3. UI title filter summary clearly states 40-chip cap when >40 titles and truncates long titles
        many = [
            {'title': f'超级无敌长到可能会在窄屏溢出的剧集名称测试编号第{i}部', 'episode': 'S01E01',
             'resource_name': 'Show S01E01 2160p-ADWeb'}
            for i in range(45)
        ]
        page = self.ui.make_page({'downloads': many}, {'enabled': True}, [])
        rendered = str(page)
        self.assertIn('最近 45 条含 45 部（显示前 40 部', rendered)
        self.assertIn('…', rendered)
        self.assertIn("'whiteSpace': 'nowrap'", rendered)

    def test_v036_cross_translation_self_heal_and_variety_precision(self):
        import json

        # 1. Cross-translation self-heal: works.chosen + downloads have 《核潜密令》 2160p NF DV,
        #    while stale display.records was overwritten with 《三位一体：核灭边缘》 1080p ADWeb and lost 'status'.
        class PackBackend:
            def __init__(self, feat_mod):
                self.feat = feat_mod
                self.items = {}

            def fetch(self, f):
                return self.items.get(f['id'], [])

            def recognize(self, item, feed):
                f = self.feat.extract_features(item['title'], item['size'])
                return {
                    'tmdbid': 294607, 'season': 1, 'episode': None, 'episode_end': None, 'scope_type': 'season',
                    'episode_valid': True, 'source': f['source'], 'platform': f['platform'],
                    'category': 'series', 'resolution': f['resolution'], 'size': f['size'],
                    'medium': f['medium'], 'hdr_tier': f['hdr_tier'], 'hq': f['hq'], 'fps60': f['fps60'],
                    'sdre': f['sdre'], 'codec_rank': f['codec_rank'], 'audio_rank': f['audio_rank'],
                    'official': f['official'], 'neo_priority': 1, 'title': item['title'],
                    'payload': {'title': '核潜密令', 'season': 1, 'episode': None, 'scope_type': 'season',
                                'site': '憨憨', 'feed': {'id': feed['id'], 'name': feed['name']}, 'item': item, 'size': f['size']},
                }

            def exists(self, p):
                return False

            def submit(self, p):
                return 'c' * 40

        b = PackBackend(self.feat)
        cfg = {'feeds': [{'id': 'f1', 'enabled': True, 'name': '憨憨'}], 'wait_pack': 10, 'allow_bluray_upgrade': True}
        rt = self.rt.Runtime(self.temp.name, cfg, b)
        rt.run(now=0)
        b.items['f1'] = [{'id': 'hh1', 'title': 'Nuclear Sub S01 2026 2160p NF WEB-DL DV-HHWEB', 'size': 40_000_000_000}]
        rt.run(now=10)
        rt.run(now=400)

        dp = pathlib.Path(self.temp.name) / 'display.json'
        corrupted = json.loads(dp.read_text(encoding='utf-8'))
        corrupted['records']['tv:294607:1:season'] = {
            'title': '三位一体：核灭边缘',
            'episode': 'S01 整季',
            'scope_type': 'season',
            'resource_name': 'Trinity S01 2026 1080p WEB-DL-ADWeb',
            'size_text': '12.00 GB',
            'feed': '观众',
            'site': '观众',
        }
        corrupted['incomplete'] = True
        dp.write_text(json.dumps(corrupted, ensure_ascii=False), encoding='utf-8')

        snap = rt.run(now=1000)
        self.assertEqual(snap['totals']['downloads'], 1)
        self.assertNotIn('提交展示记录不完整', str(snap['issues']))
        healed = json.loads(dp.read_text(encoding='utf-8'))
        self.assertNotIn('incomplete', healed)
        self.assertEqual(healed['records']['tv:294607:1:season']['status'], 'submitted')
        self.assertEqual(healed['records']['tv:294607:1:season']['title'], '核潜密令')
        self.assertIn('2160p NF WEB-DL DV-HHWEB', healed['records']['tv:294607:1:season']['resource_name'])

        # 2. Variety precision: Yang Lan talk show NOT blocked; post-episode Diary / Islander blocked; show named Diary NOT blocked
        self.assertFalse(self.feat.is_variety_extra(
            'Yang Lan One On One S01 2026 1080p WEB-DL H.264 AAC-HHWEB',
            '杨澜访谈录2026 | 第02集 | 访谈对话 | 类型: 综艺',
        ))
        self.assertTrue(self.feat.is_variety_extra(
            'Love Wins All S02E07 Diary 2026 2160p WEB-DL H265 AAC-ADWeb',
            '偏爱之恋 第二季 日记 偏爱日记：甜蜜对视问答',
        ))
        self.assertTrue(self.feat.is_variety_extra(
            'Love Wins All S02E07 Islander 2026 2160p WEB-DL H265 AAC-ADWeb',
            '偏爱之恋 第二季 岛民 岛民可见：联欢会彩排',
        ))
        self.assertFalse(self.feat.is_variety_extra(
            'The Secret Diary S01E05 2026 2160p WEB-DL H265 AAC-ADWeb',
            '秘密日记 第05期正片',
        ))

    def test_v037_scope_reasons_ignored_release_history_sync_and_unified_ui(self):
        import json

        # 1. explain_scope splits policy-off vs multi-season vs gapped vs missing season
        sc1, r1 = self.idmod.explain_scope([1], [1, 2, 3], allow_season_pack=True, allow_range_pack=False)
        self.assertIsNone(sc1)
        self.assertIn('S01E01-E03 多集包', r1)
        self.assertIn('未开启「接收多集包」', r1)

        sc2, r2 = self.idmod.explain_scope([1], [], allow_season_pack=False, allow_range_pack=False)
        self.assertIsNone(sc2)
        self.assertIn('S01 整季', r2)
        self.assertIn('未开启「接收整季包」', r2)

        sc3, r3 = self.idmod.explain_scope([1, 2], [], allow_season_pack=True, allow_range_pack=True)
        self.assertIsNone(sc3)
        self.assertIn('多季合集', r3)

        sc4, r4 = self.idmod.explain_scope([1], [1, 3], allow_season_pack=True, allow_range_pack=True)
        self.assertIsNone(sc4)
        self.assertIn('集数不连续', r4)

        sc5, r5 = self.idmod.explain_scope([], [1], allow_season_pack=True, allow_range_pack=True)
        self.assertIsNone(sc5)
        self.assertIn('无法确认季号', r5)

        # 2. clear_ignored_by_reason releases only matching policy-off rows without touching other ignores
        store = self.core.Store(self.db)
        store.mark_ignored('f1', 'range1', until=None, reason=r1, title='火旺 S01E01-E03', feed_name='憨憨', now=10)
        store.mark_ignored('f1', 'other1', until=None, reason='未识别到电视剧作品身份', title='Other', feed_name='憨憨', now=11)
        self.assertEqual(store.clear_ignored_by_reason(['未开启「接收多集包」']), 1)
        rem = store.recent_ignored(10)
        self.assertEqual(len(rem), 1)
        self.assertEqual(rem[0]['title'], 'Other')

        # 3. Stale resource_name on already-submitted season history card syncs back to works.chosen
        class PackBackend:
            def __init__(self, feat_mod):
                self.feat = feat_mod
                self.items = {}

            def fetch(self, f):
                return self.items.get(f['id'], [])

            def recognize(self, item, feed):
                f = self.feat.extract_features(item['title'], item['size'])
                return {
                    'tmdbid': 888, 'season': 1, 'episode': None, 'episode_end': None, 'scope_type': 'season',
                    'episode_valid': True, 'source': f['source'], 'platform': f['platform'],
                    'category': 'series', 'resolution': f['resolution'], 'size': f['size'],
                    'medium': f['medium'], 'hdr_tier': f['hdr_tier'], 'hq': f['hq'], 'fps60': f['fps60'],
                    'sdre': f['sdre'], 'codec_rank': f['codec_rank'], 'audio_rank': f['audio_rank'],
                    'official': f['official'], 'neo_priority': 1, 'title': item['title'],
                    'payload': {'title': '骨鉴卿心', 'season': 1, 'episode': None, 'scope_type': 'season',
                                'site': '观众', 'feed': {'id': feed['id'], 'name': feed['name']}, 'item': item, 'size': f['size']},
                }

            def exists(self, p):
                return False

            def submit(self, p):
                return 'd' * 40

        b = PackBackend(self.feat)
        cfg = {'feeds': [{'id': 'f1', 'enabled': True, 'name': '观众'}], 'wait_pack': 1, 'allow_bluray_upgrade': True}
        rt = self.rt.Runtime(self.temp.name, cfg, b)
        rt.run(now=0)
        b.items['f1'] = [{'id': 'ad1', 'title': 'Bone S01 2026 2160p iQIYI WEB-DL DDP5.1-ADWeb', 'size': 30_000_000_000}]
        rt.run(now=10)
        snap_sub = rt.run(now=100)
        self.assertEqual(snap_sub['totals']['downloads'], 1)
        dp = pathlib.Path(self.temp.name) / 'display.json'
        drifted = json.loads(dp.read_text(encoding='utf-8'))
        drifted['records']['tv:888:1:season']['resource_name'] = 'Bone S01 2026 2160p IQ WEB-DL 2Audios-HHWEB'
        dp.write_text(json.dumps(drifted, ensure_ascii=False), encoding='utf-8')
        rt.run(now=200)
        fixed = json.loads(dp.read_text(encoding='utf-8'))
        self.assertIn('DDP5.1-ADWeb', fixed['records']['tv:888:1:season']['resource_name'])

        # 4. Unified UI: waiting renders in one card BEFORE 最近提交, and 更早提交记录 merges with bottom panels
        rows = [{'title': f'剧{i}', 'episode': f'S01E{i:02d}', 'resource_name': 'Show S01E01 2160p-ADWeb'} for i in range(15)]
        page = self.ui.make_page({
            'downloads': rows,
            'waiting': [{'title': '火旺', 'episode': 'S01E01', 'remaining': '15 分钟', 'resource_name': 'Show S01E01 2160p-ADWeb'}],
            'history': [{'title': '骨鉴卿心', 'status': 'submitted', 'resource_name': 'Bone S01 2160p-ADWeb'}],
        }, {'enabled': True}, [])
        rendered = str(page)
        self.assertLess(rendered.index('等待择优'), rendered.index('最近提交'))
        self.assertIn('进行中 · 1 条', rendered)
        self.assertIn('更早提交记录 · 其余 7 条', rendered)
        self.assertNotIn('更早记录 · 9–', rendered)

    def test_v038_mini_posters_proxied_and_private_urls_blocked(self):
        import json

        # 1. Valid TMDB / Douban / bare poster paths use Neo's native w500 cache key & /system/img proxy with cache=true
        s1 = self.ui._poster_src('https://image.tmdb.org/t/p/w500/abc123.jpg')
        self.assertTrue(s1.startswith('/api/v1/system/img/1?imgurl='))
        self.assertTrue(s1.endswith('&cache=true'))
        self.assertIn('w500%2Fabc123.jpg', s1)
        self.assertNotIn('https://', s1)

        s2 = self.ui._poster_src('/xyz789.jpg')
        self.assertIn('w500%2Fxyz789.jpg', s2)

        s3 = self.ui._poster_src('https://img1.doubanio.com/view/photo/s_ratio_poster/public/p123.jpg')
        self.assertTrue(s3.startswith('/api/v1/system/img/0?imgurl='))
        self.assertTrue(s3.endswith('&cache=true'))

        # 2. Private / RSS / query-string URLs are strictly rejected
        self.assertEqual(self.ui._poster_src('https://invalid.test/rss.jpg?passkey=TOPSECRET'), '')
        self.assertEqual(self.ui._poster_src('https://image.tmdb.org/t/p/w500/a.jpg?token=SECRET'), '')
        self.assertEqual(self.ui._poster_src('http://image.tmdb.org/t/p/w500/a.jpg'), '')

        # 3. Rendered download and waiting cards include VImg mini-posters with zero literal http(s)://
        page = self.ui.make_page({
            'downloads': [{
                'title': '火旺', 'episode': 'S01E01',
                'resource_name': 'Dao S01E01 2026 2160p TX WEB-DL H265-ADWeb',
                'poster': 'https://image.tmdb.org/t/p/original/huowang.jpg',
            }],
            'waiting': [{
                'title': '火旺', 'episode': 'S01E02', 'remaining': '15 分钟',
                'resource_name': 'Dao S01E02 2026 2160p TX WEB-DL H265-ADWeb',
                'poster': 'https://image.tmdb.org/t/p/w500/huowang.jpg',
            }],
        }, {'enabled': True}, [])
        encoded = json.dumps(page, ensure_ascii=False)
        self.assertIn('VImg', encoded)
        self.assertIn('w500%2Fhuowang.jpg', encoded)
        self.assertNotIn('https://', encoded)
        self.assertNotIn('http://', encoded)


if __name__ == '__main__':
    unittest.main()
