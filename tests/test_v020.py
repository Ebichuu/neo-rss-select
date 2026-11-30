"""Regression tests for v0.2.0: features, subtitle split, extreme quality scoring, season packs, BluRay upgrade & Dry-Run."""
import importlib.util
import pathlib
import sqlite3
import sys
import tempfile
import types
import unittest
from types import SimpleNamespace as NS

ROOT = pathlib.Path(__file__).resolve().parents[1] / 'plugins.v2/rssselect'
PKG_NAME = 'v020_test_plugin'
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


class FeedparseAndFeaturesTests(unittest.TestCase):
    def test_nested_bracket_subtitle_split_and_pubdate(self):
        fp = load_mod('feedparse')
        xml = (
            b'<rss version="2.0"><channel>'
            b'<item>'
            b'<title><![CDATA[Food Wars Shokugeki no Soma S03 2017 1080p BluRay Remux AVC FLAC 2.0 2Audio-AnimeF@ADE'
            b'[\xe9\xa3\x9f\xe6\x88\x9f\xe4\xb9\x8b\xe7\x81\xb5 \xe7\xac\xac\xe4\xb8\x89\xe5\xad\xa3 [01-24Fin] [\xe7\xae\x80\xe7\xb9\x81\xe5\xad\x97\xe5\xb9\x95] [\xe6\x97\xa5|\xe5\x9b\xbd\xe9\x85\x8d]]]]></title>'
            b'<description><![CDATA[  ]]></description>'
            b'<enclosure url="https://dl.audiences.me/download.php?id=1" length="154672512000"/>'
            b'<guid>g1</guid>'
            b'<pubDate>Mon, 30 Nov 2026 00:52:14 +0800</pubDate>'
            b'</item>'
            b'</channel></rss>'
        )
        rows = fp.parse_rss(xml, 'audiences.me', allow_subdomains=True)
        self.assertEqual(len(rows), 1)
        self.assertEqual(
            rows[0]['title'],
            'Food Wars Shokugeki no Soma S03 2017 1080p BluRay Remux AVC FLAC 2.0 2Audio-AnimeF@ADE',
        )
        self.assertEqual(rows[0]['description'], '食戟之灵 第三季 [01-24Fin] [简繁字幕] [日|国配]')
        self.assertIsNotNone(rows[0]['published_at'])

    def test_leading_group_tag_is_not_stripped_as_subtitle(self):
        fp = load_mod('feedparse')
        title, sub = fp.split_title_subtitle('[AnimeS@ADWeb] Show S01E01 1080p CR')
        self.assertEqual(title, '[AnimeS@ADWeb] Show S01E01 1080p CR')
        self.assertEqual(sub, '')

    def test_hh_subtitle_overrides_html_description_and_edr_scoring(self):
        fp = load_mod('feedparse')
        feat = load_mod('features')
        idmod = load_mod('identity')
        ui = load_mod('ui')

        xml = (
            b'<rss version="2.0"><channel><item>'
            b'<title><![CDATA[Sword & Silence S01 2026 2160p NF WEB-DL H.265 AAC2.0-HHWEB'
            b'[\xe5\xa4\xa7\xe7\x8e\x8b\xe6\x96\x87\xe6\xad\xa6 | \xe7\xac\xac06\xe9\x9b\x86 | 4K]]]></title>'
            b'<description><![CDATA[<img src="https://img.example/poster.jpg"/> full html]]></description>'
            b'<enclosure url="https://hhanclub.net/download.php?id=1" length="5755256000"/>'
            b'<guid>hh1</guid>'
            b'</item></channel></rss>'
        )
        rows = fp.parse_rss(xml, 'hhanclub.net')
        self.assertEqual(rows[0]['title'], 'Sword & Silence S01 2026 2160p NF WEB-DL H.265 AAC2.0-HHWEB')
        self.assertEqual(rows[0]['description'], '大王文武 | 第06集 | 4K')

        # EDR high-bitrate detection & UI badge
        edr_title = 'Ting Shui Zai Chang Ge S02 2025 2160p WEB-DL H.265 EDR AAC2.0-HHWEB'
        f = feat.extract_features(edr_title, 4 * 1024**3)
        self.assertTrue(f['edr'])
        self.assertTrue(f['hq'])
        specs, _ = ui._resource_parts(edr_title)
        self.assertIn('EDR', specs)
        self.assertIn('HHWEB', specs)

        # Variety spin-off filter protects mainline episodes
        self.assertTrue(feat.is_variety_extra('Happy Homeland S02E01 Opening 2026 2160p MGTV WEB-DL-ADWeb', '超前营业第01期'))
        self.assertTrue(feat.is_variety_extra('Forever by Your Side S02E02 Egg 2026 1080p TX WEB-DL-ADWeb', '超前彩蛋第02期'))
        self.assertFalse(feat.is_variety_extra('Only You S2026E65 2010 2160p WEB-DL H265 AAC-ADWeb', '非你莫属 正片 第65期'))

        # Separate season-pack vs rolling range-pack control
        self.assertEqual(idmod.parse_scope([1], [], allow_season_pack=True, allow_range_pack=False), ('season', 1, None, None))
        self.assertIsNone(idmod.parse_scope([1], [1, 2, 3, 4, 5], allow_season_pack=True, allow_range_pack=False))
        self.assertEqual(idmod.parse_scope([1], [1, 2, 3, 4, 5], allow_season_pack=True, allow_range_pack=True), ('range', 1, 1, 5))

    def test_per_feed_tags_and_collapsible_rss_panels(self):
        cfg_mod = load_mod('config')
        be = load_mod('backend')
        ui = load_mod('ui')

        norm = cfg_mod.normalize({
            'feed_count': 2,
            'feed_0_url': 'https://a.example/rss', 'feed_0_site': 1, 'feed_0_name': '主站A', 'feed_0_tags': 'AUD',
            'feed_1_url': 'https://b.example/rss', 'feed_1_site': 2, 'feed_1_name': '副站B', 'feed_1_tags': '',
            'tags': 'RSSSELECT', 'pack_tags': 'PACK',
        })
        self.assertEqual(norm['feeds'][0]['tags'], 'AUD')
        self.assertEqual(norm['feeds'][1]['tags'], '')

        b = object.__new__(be.NeoBackend)
        b.config = norm
        self.assertEqual(b._resolve_tags({'scope_type': 'episode', 'feed': {'tags': 'AUD'}}), 'AUD')
        self.assertEqual(b._resolve_tags({'scope_type': 'season', 'feed': {'tags': 'AUD'}}), 'AUD,PACK')
        self.assertEqual(b._resolve_tags({'scope_type': 'episode', 'feed': {'tags': ''}}), 'RSSSELECT')
        self.assertEqual(b._resolve_tags({'scope_type': 'season', 'feed': {'tags': ''}}), 'PACK')

        form, defaults = ui.make_form({
            'feed_count': 1, 'feed_0_url': 'https://a.example/rss', 'feed_0_site': 1,
            'feed_0_name': '主站A', 'feed_0_tags': 'AUD',
        }, [{'title': '站点A', 'value': 1, 'icon': 'data:image/png;base64,AAAA'}], [])
        self.assertEqual(defaults['feed_0_tags'], 'AUD')
        self.assertEqual(defaults['feed_1_tags'], '')
        encoded = str(form)
        self.assertIn('主站A', encoded)
        self.assertIn('AUD', encoded)
        self.assertIn('来源标签', encoded)
        self.assertIn('data:image/png;base64,AAAA', encoded)

        # HHWEB same-title single-episode seeding task must NOT block full season pack
        b.download = NS(
            list_torrents=lambda **k: [NS(title='Sword & Silence S01 2026 2160p NF WEB-DL H.265-HHWEB',
                                          hash='a' * 40, downloader='qb', size=5 * 1024**3)],
        )
        b.context = lambda p: NS(meta_info=NS(name='Sword & Silence'), media_info=NS(title='Sword & Silence'))
        self.assertFalse(b.exists({
            'scope_type': 'season', 'season': 1, 'size': 50 * 1024**3,
            'item': {'title': 'Sword & Silence S01 2026 2160p NF WEB-DL H.265-HHWEB', 'size': 50 * 1024**3},
        }))
        self.assertTrue(b.exists({
            'scope_type': 'season', 'season': 1, 'size': 5 * 1024**3,
            'item': {'title': 'Sword & Silence S01 2026 2160p NF WEB-DL H.265-HHWEB', 'size': 5 * 1024**3},
        }))

    def test_features_spaced_codec_and_audiences_tags(self):
        feat = load_mod('features')
        f1 = feat.extract_features('The Remarried Empress S01 2026 2160p DSNP WEB-DL DV H 265 DDP5 1-ADWeb', 59 * 1024**3)
        self.assertEqual(f1['resolution'], 2160)
        self.assertEqual(f1['platform'], 'DSNP')
        self.assertEqual(f1['hdr_tier'], 4)
        self.assertEqual(f1['codec_rank'], 2)
        self.assertEqual(f1['audio_rank'], 3)
        self.assertEqual(f1['group'], 'ADWeb')
        self.assertTrue(f1['official'])

        f2 = feat.extract_features('Still A Family S01E21 2026 2160p TX WEB-DL H265 HDR 60FPS DDP5.1-ADWeb', 4800 * 1024**2)
        self.assertEqual(f2['platform'], 'TX')
        self.assertTrue(f2['fps60'])
        self.assertEqual(f2['hdr_tier'], 2)

        f3 = feat.extract_features('Food Wars S03 2017 1080p BluRay Remux AVC FLAC 2.0 2Audio-AnimeF@ADE', 144 * 1024**3)
        self.assertEqual(f3['medium'], 'bd_remux')
        self.assertEqual(f3['audio_rank'], 5)
        self.assertTrue(f3['official'])


class ScoringAndUpgradeTests(unittest.TestCase):
    def setUp(self):
        self.core = load_mod('core')
        self.feat = load_mod('features')
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = pathlib.Path(self.temp.name) / 'state.sqlite'

    def mk(self, item_id, title, size_mb, *, kind, scope_type='episode', season=1, episode=1, episode_end=None, pri=1):
        f = self.feat.extract_features(title, int(size_mb * 1024 * 1024))
        return self.core.Candidate(
            item_id=item_id, tmdb_id=100, season=season, episode=episode,
            tmdb_reliable=True, episode_valid=True, kind=kind,
            source=f['source'], resolution=f['resolution'], neo_priority=pri,
            payload={'title': '作品', 'season': season, 'episode': episode, 'episode_end': episode_end,
                     'scope_type': scope_type, 'item': {'title': title, 'size': f['size']}, 'feed': {'name': '主站'}, 'site': 'Audiences'},
            scope_type=scope_type, episode_end=episode_end, size=f['size'],
            medium=f['medium'], hdr_tier=f['hdr_tier'], hq=f['hq'], fps60=f['fps60'],
            sdre=f['sdre'], codec_rank=f['codec_rank'], audio_rank=f['audio_rank'],
            official=f['official'], platform=f['platform'],
        )

    def test_youku_6_versions_prefers_hq_dv_and_early_stops(self):
        store = self.core.Store(self.db, wait_cn=3600)
        store.ingest_batch([self.core.FeedPoll('f', [])], now=0)
        cands = [
            self.mk('1', 'Show S01E09 2026 1080p YK WEB-DL H264 AAC-ADWeb', 240, kind='cn_drama'),
            self.mk('2', 'Show S01E09 2026 2160p YK WEB-DL H265 AAC-ADWeb', 510, kind='cn_drama'),
            self.mk('3', 'Show S01E09 2026 2160p YK WEB-DL H265 HDR AAC-ADWeb', 420, kind='cn_drama'),
            self.mk('4', 'Show S01E09 2026 2160p YK HQ WEB-DL H265 AAC-ADWeb', 4820, kind='cn_drama'),
            self.mk('5', 'Show S01E09 2026 2160p YK HQ WEB-DL H265 HDR AAC-ADWeb', 4630, kind='cn_drama'),
            self.mk('6', 'Show S01E09 2026 2160p YK HQ WEB-DL H265 DV AAC-ADWeb', 4730, kind='cn_drama'),
        ]
        # Before HQ arrives, low-bitrate HDR 4K must wait
        store.ingest_batch([self.core.FeedPoll('f', cands[:3])], now=100)
        self.assertEqual(store.claim_ready(now=1000), [])
        # When HQ DV arrives, early-stop selects it immediately
        store.ingest_batch([self.core.FeedPoll('f', cands[3:])], now=2500)
        claims = store.claim_ready(now=2500)
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0].candidate.item_id, '6')

    def test_tencent_60fps_hdr_beats_normal_dv_and_early_stops(self):
        store = self.core.Store(self.db, wait_cn=3600)
        store.ingest_batch([self.core.FeedPoll('f', [])], now=0)
        cands = [
            self.mk('1', 'Still A Family S01E21 2026 1080p TX WEB-DL H265 AAC-ADWeb', 295, kind='cn_drama'),
            self.mk('2', 'Still A Family S01E21 2026 2160p TX WEB-DL H265 DV DDP5.1-ADWeb', 2860, kind='cn_drama'),
            self.mk('3', 'Still A Family S01E21 2026 2160p TX WEB-DL H265 DDP5.1-ADWeb', 1430, kind='cn_drama'),
            self.mk('4', 'Still A Family S01E21 2026 2160p TX WEB-DL H265 HDR 60FPS DDP5.1-ADWeb', 4800, kind='cn_drama'),
        ]
        store.ingest_batch([self.core.FeedPoll('f', cands[:3])], now=100)
        self.assertEqual(store.claim_ready(now=400), [])
        store.ingest_batch([self.core.FeedPoll('f', [cands[3]])], now=650)
        claims = store.claim_ready(now=650)
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0].candidate.item_id, '4')

    def test_bilibili_donghua_prefers_hdr_over_native_h264_over_sdre(self):
        store = self.core.Store(self.db, wait_donghua=900)
        store.ingest_batch([self.core.FeedPoll('f', [])], now=0)
        cands = [
            self.mk('1', 'Show S01E111 2024 1080p Bilibili WEB-DL H264 AAC-ADWeb', 1050, kind='donghua'),
            self.mk('2', 'Show S01E111 2024 2160p Bilibili WEB-DL SDRE H264 AAC-ADWeb', 2900, kind='donghua'),
            self.mk('3', 'Show S01E111 2024 2160p Bilibili WEB-DL H264 AAC-ADWeb', 2830, kind='donghua'),
            self.mk('4', 'Show S01E111 2024 2160p Bilibili WEB-DL HDR H265 AAC-ADWeb', 1910, kind='donghua'),
        ]
        store.ingest_batch([self.core.FeedPoll('f', cands)], now=100)
        # Early confirm 5 minutes (300s)
        self.assertEqual(store.claim_ready(now=399), [])
        claims = store.claim_ready(now=400)
        self.assertEqual(claims[0].candidate.item_id, '4')

    def test_season_pack_selection_and_bluray_remux_upgrade(self):
        store = self.core.Store(self.db, wait_pack=1200, allow_bluray_upgrade=True)
        store.ingest_batch([self.core.FeedPoll('f', [])], now=0)
        web_packs = [
            self.mk('w1', 'The Remarried Empress S01 2026 1080p DSNP WEB-DL H 264 DDP5 1-ADWeb', 18520,
                    kind='live_action', scope_type='season', episode=None),
            self.mk('w2', 'The Remarried Empress S01 2026 2160p DSNP WEB-DL HDR H 265 DDP5 1-ADWeb', 49200,
                    kind='live_action', scope_type='season', episode=None),
            self.mk('w3', 'The Remarried Empress S01 2026 2160p DSNP WEB-DL DV H 265 DDP5 1-ADWeb', 59280,
                    kind='live_action', scope_type='season', episode=None),
        ]
        store.ingest_batch([self.core.FeedPoll('f', web_packs)], now=100)
        self.assertEqual(store.claim_ready(now=399), [])
        claims = store.claim_ready(now=400)
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0].candidate.item_id, 'w3')
        self.assertFalse(claims[0].is_upgrade)
        self.assertTrue(store.record_outcome(claims[0], 'success', now=401))

        # Later a BluRay Remux arrives -> auto reopens for upgrade!
        remux = self.mk('r1', 'The Remarried Empress S01 2026 1080p BluRay Remux AVC FLAC 2.0-AnimeF@ADE', 144000,
                        kind='live_action', scope_type='season', episode=None)
        store.ingest_batch([self.core.FeedPoll('f', [remux])], now=10000)
        claims2 = store.claim_ready(now=10300)
        self.assertEqual(len(claims2), 1)
        self.assertEqual(claims2[0].candidate.item_id, 'r1')
        self.assertTrue(claims2[0].is_upgrade)
        self.assertTrue(store.record_outcome(claims2[0], 'success', now=10301))

        # A lower BluRay Encode arrives after REMUX -> must NOT reopen
        enc = self.mk('e1', 'The Remarried Empress S01 2026 1080p BluRay x265 10bit FLAC 2.0-ADE', 20000,
                      kind='live_action', scope_type='season', episode=None)
        store.ingest_batch([self.core.FeedPoll('f', [enc])], now=20000)
        self.assertEqual(store.claim_ready(now=99999), [])

    def test_v1_schema_migrates_cleanly_to_v2(self):
        db = sqlite3.connect(self.db)
        try:
            db.executescript(
                "CREATE TABLE feeds (feed_hash TEXT PRIMARY KEY);"
                "CREATE TABLE seen (feed_hash TEXT NOT NULL, item_hash TEXT NOT NULL, PRIMARY KEY(feed_hash, item_hash));"
                "CREATE TABLE works (work_key TEXT PRIMARY KEY, kind TEXT NOT NULL, first_seen REAL NOT NULL, "
                "state TEXT NOT NULL DEFAULT 'waiting', attempts INTEGER NOT NULL DEFAULT 0, retry_after REAL, token TEXT, chosen TEXT);"
                "CREATE TABLE candidates (work_key TEXT NOT NULL, feed_hash TEXT NOT NULL, item_hash TEXT NOT NULL, data TEXT NOT NULL, "
                "PRIMARY KEY(work_key, feed_hash, item_hash));"
                "INSERT INTO works(work_key,kind,first_seen,state) VALUES('tv:9:1:1','anime',50,'submitted');"
                "PRAGMA user_version=1;"
            )
            db.commit()
        finally:
            db.close()
        store = self.core.Store(self.db)
        rep = store.public_report()
        self.assertEqual(len(rep), 1)
        self.assertEqual(rep[0]['work_key'], 'tv:9:1:1')
        self.assertEqual(rep[0]['state'], 'submitted')
        db2 = sqlite3.connect(self.db)
        try:
            self.assertEqual(db2.execute("PRAGMA user_version").fetchone()[0], 3)
        finally:
            db2.close()


class RuntimeDryRunAndResetTests(unittest.TestCase):
    def test_dry_run_observes_without_submitting_and_reset_recovers_unknown(self):
        rt = load_mod('runtime')
        be = load_mod('backend')
        ui = load_mod('ui')

        class StubBackend:
            def __init__(self):
                self.items = {}
                self.sent = []
                self.calls = 0

            def fetch(self, feed):
                return self.items.get(feed['id'], [])

            def recognize(self, item, feed):
                self.calls += 1
                if item.get('reject'):
                    raise be.HeldPermanent('电影跳过')
                return {
                    'tmdbid': 77, 'season': 1, 'episode': 8, 'episode_end': 8, 'scope_type': 'episode',
                    'episode_valid': True, 'source': item['source'], 'platform': item['source'],
                    'category': 'anime', 'resolution': 1080, 'size': item.get('size', 0),
                    'medium': 'webdl', 'hdr_tier': 1, 'hq': False, 'fps60': False, 'sdre': False,
                    'codec_rank': 1, 'audio_rank': 1, 'official': True, 'neo_priority': 1,
                    'title': item['title'],
                    'payload': {'title': '龙珠超', 'season': 1, 'episode': 8, 'scope_type': 'episode',
                                'site': 'Audiences', 'feed': {'name': '主站'}, 'item': item, 'size': item.get('size', 0)},
                }

            def exists(self, p):
                return False

            def submit(self, p):
                self.sent.append(p)
                return None  # simulate unknown

        feeds = [{'id': 'f1', 'enabled': True, 'name': '主站'}]
        with tempfile.TemporaryDirectory() as d:
            b = StubBackend()
            cfg = {'feeds': feeds, 'dry_run': True, 'source_order': 'CR > AMZN > NF > LINETV > Baha > Viu'}
            r = rt.Runtime(d, cfg, b)
            r.run(now=0)
            b.items['f1'] = [
                {'id': 'bad1', 'title': 'Movie 2026', 'reject': True},
                {'id': 'baha', 'title': 'Dragon Ball S01E08 1080p Baha WEB-DL x264 AAC-AnimeS@ADWeb', 'source': 'Baha', 'size': 400_000_000},
                {'id': 'cr', 'title': 'Dragon Ball S01E08 1080p CR WEB-DL H264 AAC-AnimeS@ADWeb', 'source': 'CR', 'size': 900_000_000},
            ]
            snap = r.run(now=10)
            self.assertEqual(b.sent, [])
            self.assertEqual(len(snap['observed']), 1)
            self.assertEqual(snap['observed'][0]['competing'], 2)
            self.assertEqual(len(snap['observed'][0]['losers']), 1)
            # Permanent reject should not be re-recognized on next poll
            prev_calls = b.calls
            r.run(now=20)
            self.assertEqual(b.calls, prev_calls)

            # UI renders observation section cleanly
            page = ui.make_page(snap, {'enabled': True, 'dry_run': True}, [])
            self.assertIn('观察命中', str(page))
            self.assertIn('仅观察模式', str(page))

            # Switch off dry_run -> triggers unknown -> reset_work recovers it
            cfg['dry_run'] = False
            r2 = rt.Runtime(d, cfg, b)
            r2.run(now=30)
            self.assertEqual(r2.store.public_report()[0]['state'], 'unknown')
            self.assertTrue(r2.reset_work('tv:77:1:8', action='retry', now=31))
            self.assertEqual(r2.store.public_report()[0]['state'], 'waiting')


if __name__ == '__main__':
    unittest.main()
