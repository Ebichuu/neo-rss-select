"""Stdlib-only UI schema tests; no Neo services or credentials required."""
import importlib.util
import json
from pathlib import Path
import unittest

UI_PATH = Path(__file__).resolve().parents[1] / 'plugins.v2/rssselect/ui.py'


def walk(value):
    if isinstance(value, dict):
        if 'component' in value:
            yield value
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def texts(value):
    return [str(n['text']) for n in walk(value) if 'text' in n]


class UITest(unittest.TestCase):
    def ui(self):
        self.assertTrue(UI_PATH.is_file(), 'UI module must exist')
        spec = importlib.util.spec_from_file_location('rssselect_ui', UI_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_form_has_native_spaced_feeds_and_real_add_slot(self):
        config = {'feed_count': 1, 'feed_0_url': 'https://invalid.test/rss?key=secret',
                  'feed_0_site': 7, 'feed_0_name': '日番'}
        original = json.dumps(config, sort_keys=True)
        nodes, defaults = self.ui().make_form(config, [{'title': '合成站点', 'value': 7}], [])
        self.assertEqual(json.dumps(config, sort_keys=True), original)
        self.assertEqual(defaults['feed_count'], 2)
        self.assertEqual(defaults['feed_1_url'], '')
        self.assertEqual(defaults['feed_0_site'], 7)
        self.assertIn('添加 RSS', texts(nodes))
        self.assertTrue(any(n['component'] == 'VRow' for n in walk(nodes)))
        self.assertTrue(any(n['component'] == 'VCol' for n in walk(nodes)))
        self.assertFalse(any(n['component'] == 'VBtn' for n in walk(nodes)))
        controls = [n['props'] for n in walk(nodes) if n['component'] in ('VTextField', 'VTextarea', 'VSelect')]
        self.assertTrue(controls)
        for props in controls:
            self.assertLessEqual(len(props['label']), 10)
            self.assertEqual(props['variant'], 'outlined')
            self.assertEqual(props['density'], 'comfortable')
            self.assertEqual(props['hide-details'], 'auto')
        site = next(p for p in controls if p['model'] == 'feed_0_site')
        self.assertEqual(site['items'], [{'title': '合成站点', 'value': 7}])

    def test_advanced_fields_are_collapsed_with_explicit_portable_defaults(self):
        ui = self.ui()
        nodes, defaults = ui.make_form({'feed_count': 1, 'feed_0_url': ''}, [], [])
        self.assertEqual(defaults['feed_count'], 1, 'do not grow empty slots')
        self.assertEqual(defaults['wait_anime'], 30)
        self.assertEqual(defaults['wait_donghua'], 60)
        self.assertEqual(defaults['wait_series'], 60)
        self.assertEqual(defaults['source_order'], 'CR > LINETV > Baha')
        self.assertEqual(defaults['cron'], '*/5 * * * *')
        self.assertEqual(defaults['downloader'], '')
        self.assertEqual(defaults['tags'], 'RSSSELECT')
        panels = [n for n in walk(nodes) if n['component'] == 'VExpansionPanels']
        self.assertTrue(panels)
        advanced_models = {n.get('props', {}).get('model') for n in walk(panels)}
        self.assertTrue({'cron', 'wait_anime', 'wait_donghua', 'wait_series', 'source_order',
                         'downloader', 'tags', 'path_anime', 'path_donghua', 'path_cn',
                         'path_asia', 'path_west', 'path_hk', 'path_variety',
                         'path_documentary', 'path_animation'} <= advanced_models)
        self.assertFalse(any(p.get('props', {}).get('modelValue') for p in panels))
        self.assertTrue(all(value == '' for key, value in defaults.items() if key.startswith('path_')))
        _, preserved = ui.make_form({'cron': '0 * * * *', 'path_anime': '/custom'}, [], [])
        self.assertEqual(preserved['cron'], '0 * * * *')
        self.assertEqual(preserved['path_anime'], '/custom')

    def test_page_prioritizes_specs_preserves_groups_and_separates_sources(self):
        ui = self.ui()
        resource = 'Synthetic Show S01E02 2160p CR WEB-DL DV HDR10+ HQ H.265-AnimeS@ADWeb'
        nodes = ui.make_page({'downloads': [{'title': '合成作品', 'season': 'S01', 'episode': 'E02',
                                             'resource_name': resource, 'site_id': 7,
                                             'date': '2026-01-01', 'status': 'submitted'}],
                              'totals': {'downloads': 321, 'pending': 12}}, {},
                             [{'title': '合成站点', 'value': 7}])
        card = next(n for n in walk(nodes) if 'rssselect-download-card' in n.get('props', {}).get('class', ''))
        self.assertEqual(texts(card)[0:2], ['合成作品', 'S01E02'])
        specs = next(n for n in walk(card) if n.get('props', {}).get('class', '').startswith('rssselect-specs'))
        self.assertEqual(texts(specs), ['2160p', 'DV', 'HDR10+', 'HQ', 'AnimeS@ADWeb'])
        for chip in walk(specs):
            if chip['component'] == 'VChip':
                self.assertEqual(chip['props']['size'], 'default',
                                 'Neo typography keeps technical specs strong without oversized chips')
        self.assertIn('来源 · CR', texts(card))
        self.assertIn('合成站点', ' '.join(texts(card)))
        status = next(n for n in walk(card) if n.get('text') == '已提交')
        self.assertNotIn('color', status.get('props', {}))
        details = next(n for n in walk(card) if n['component'] == 'details')
        self.assertFalse(details.get('props', {}).get('open', False))
        self.assertIn(resource, texts(details))
        self.assertIn('321', texts(nodes))
        self.assertIn('12', texts(nodes))
        self.assertFalse(any(n['component'] == 'VDataTable' for n in walk(nodes)))

    def test_specs_are_independent_and_unknown_groups_are_omitted(self):
        ui = self.ui()
        fixtures = [
            ('Show 2160p CR WEB-DL DV H.265-AnimeS@ADWeb', ['2160p', 'DV', 'AnimeS@ADWeb'], 'CR'),
            ('Show 1080p LINETV WEB-DL HDR10 H.265-ADWeb', ['1080p', 'HDR10', 'ADWeb'], 'LINETV'),
            ('Show.2160p.CR.WEB-DL.DV.H.265-AnimeS@ADWeb.mkv', ['2160p', 'DV', 'AnimeS@ADWeb'], 'CR'),
            ('Show 2160p Baha HQ', ['2160p', 'HQ'], 'Baha'),
            ('[AnimeS@ADWeb] Show 1080p CR', ['1080p', 'AnimeS@ADWeb'], 'CR'),
            ('Show 1080p WEB-DL.DDP5.1.H.265', ['1080p'], ''),
            ('Show 1080p WEB-DL H.265-CR', ['1080p'], 'CR'),
            ('Show-Unknown', [], ''),
            ('Show 1080p Dolby.Vision H.265', ['1080p', 'DV'], ''),
        ]
        for name, expected_specs, expected_source in fixtures:
            with self.subTest(name=name):
                nodes = ui.make_page({'downloads': [{'title': '合成', 'resource_name': name}]}, {}, [])
                spec = next(n for n in walk(nodes) if n.get('props', {}).get('class', '').startswith('rssselect-specs'))
                self.assertEqual(texts(spec), expected_specs)
                source_texts = [s for s in texts(nodes) if s.startswith('来源 · ')]
                self.assertEqual(source_texts, ['来源 · ' + expected_source] if expected_source else [])

    def test_page_uses_only_provided_totals_and_collapses_after_eight(self):
        ui = self.ui()
        rows = [{'title': '合成' + str(i), 'resource_name': 'Show 1080p CR'} for i in range(17)]
        nodes = ui.make_page({'downloads': rows, 'totals': {'downloads': 99}}, {}, [])
        cards = [n for n in nodes if 'rssselect-download-card' in n.get('props', {}).get('class', '')]
        self.assertEqual(len(cards), 8)
        all_cards = [n for n in walk(nodes) if 'rssselect-download-card' in n.get('props', {}).get('class', '')]
        self.assertEqual(len(all_cards), 17)
        panels = [n for n in walk(nodes) if n['component'] == 'VExpansionPanel']
        self.assertEqual(len(panels), 1)
        self.assertIn('更早提交记录 · 其余 9 条', str(panels[0]))
        self.assertIn('99', texts(nodes))
        empty = ui.make_page({}, {}, [])
        self.assertNotIn('0', texts(empty), 'unknown totals are not zero')
        self.assertNotIn('提交记录', texts(empty))

    def test_page_never_exposes_links_keys_or_unknown_snapshot_fields(self):
        ui = self.ui()
        private_url = 'https://invalid.test/rss?passkey=TOPSECRET'
        nodes = ui.make_page({'downloads': [{'title': '作品 ' + private_url,
                                            'resource_name': 'Show 2160p CR passkey=TOPSECRET',
                                            'url': private_url, 'api_key': 'DO_NOT_RENDER'}],
                              'raw_error': private_url},
                             {'feed_0_url': private_url, 'api_key': 'DO_NOT_RENDER'}, [])
        encoded = json.dumps(nodes, ensure_ascii=False)
        self.assertNotIn('TOPSECRET', encoded)
        self.assertNotIn('DO_NOT_RENDER', encoded)
        self.assertNotIn('https://', encoded)
        self.assertNotIn('http://', encoded)
        self.assertNotIn('#', encoded, 'use theme tokens, no fixed hex colours')
        self.assertNotIn('innerHTML', encoded)
        json.dumps(ui.make_form({}, [], [])[0])

    def test_diagnostics_are_collapsed_and_use_allowlisted_fields(self):
        nodes = self.ui().make_page({
            'waiting': [{'title': '等待作品', 'episode': 'S01E02', 'remaining': '12 分钟', 'feed': '日番'}],
            'issues': [{'title': '暂缓作品', 'reason': '多集包暂缓', 'feed': '剧集', 'url': 'https://private.test'}],
            'history': [{'title': '历史作品', 'status': 'submitted', 'resource_name': 'Show 2160p CR'}],
        }, {}, [])
        self.assertIn('等待作品', texts(nodes))
        self.assertIn('12 分钟', texts(nodes))
        panels = [n for n in walk(nodes) if n['component'] == 'VExpansionPanel']
        self.assertTrue(any('暂缓' in n.get('props', {}).get('title', '') for n in panels))
        self.assertTrue(any('历史' in n.get('props', {}).get('title', '') for n in panels))
        self.assertNotIn('https://private.test', json.dumps(nodes))
        self.assertIn('多集包暂缓', texts(nodes))

    def test_technical_metadata_is_not_a_release_group(self):
        ui = self.ui()
        for suffix in ('HDR10', 'HDR10+', 'DDP5.1', 'DTS', 'HEVC', '1080p'):
            nodes = ui.make_page({'downloads': [{'resource_name': 'Show 2160p WEB-DL H.265-' + suffix}]}, {}, [])
            spec = next(n for n in walk(nodes) if n.get('props', {}).get('class', '').startswith('rssselect-specs'))
            self.assertEqual(len(texts(spec)), len(set(texts(spec))), 'no duplicate technical badges')
            self.assertNotIn('DDP5.1', texts(spec))
            self.assertNotIn('DTS', texts(spec))
            self.assertNotIn('HEVC', texts(spec))
            self.assertNotIn('1080p', texts(spec))

    def test_form_uses_native_surface_sections_full_width_and_collapsed_add(self):
        nodes, defaults = self.ui().make_form(
            {'feed_count': 1, 'feed_0_url': 'https://invalid.test/rss'}, [], [])
        self.assertNotIn('RSS优选订阅', texts(nodes))
        self.assertIn('运行设置', texts(nodes))
        self.assertIn('RSS 来源', texts(nodes))
        for col in (n for n in walk(nodes) if n['component'] == 'VCol'):
            self.assertEqual(col['props']['cols'], 12)
            self.assertEqual(col['props']['md'], 12, 'Neo responsive inputs need full dialog width')
        cards = [n for n in walk(nodes) if n['component'] == 'VCard']
        self.assertTrue(cards)
        for card in cards:
            self.assertEqual(card['props']['elevation'], 0)
            self.assertEqual(card['props']['style']['border'], '1px solid var(--mp-border-card)')
            self.assertEqual(card['props']['style']['background'], 'rgb(var(--v-theme-surface))')
        self.assertTrue(any(n['component'] == 'VDivider' for n in walk(nodes)))
        self.assertTrue(any(n['component'] == 'VCardTitle' for n in walk(nodes)))
        self.assertTrue(any(n['component'] == 'VCardText' for n in walk(nodes)))
        add = next(n for n in walk(nodes) if n['component'] == 'VExpansionPanel'
                   and '添加 RSS' in texts(n))
        self.assertIn('feed_1_url', {n.get('props', {}).get('model') for n in walk(add)})
        self.assertFalse(add.get('props', {}).get('modelValue'))
        self.assertEqual(defaults['feed_1_enabled'], True)
        for panel in (n for n in walk(nodes) if n['component'] == 'VExpansionPanel'):
            self.assertEqual(panel.get('props', {}).get('elevation'), 0)
            self.assertEqual(panel['props']['style']['border'], '1px solid var(--mp-border-card)')
        for heading in (n for n in walk(nodes)
                        if 'mp-settings-section-title' in n.get('props', {}).get('class', '')):
            self.assertFalse(any('text-body-' in n.get('props', {}).get('class', '')
                                 for n in walk(heading)), 'inherit native section typography')

    def test_page_has_compact_native_status_summary_and_subdued_empty_state(self):
        ui = self.ui()
        nodes = ui.make_page({'totals': {'feeds_enabled': 7, 'downloads': 321,
                                         'pending': 12, 'attention': 3}}, {'enabled': True}, [])
        self.assertNotIn('RSS优选订阅', texts(nodes))
        self.assertIn('运行状态', texts(nodes))
        self.assertIn('已启用', texts(nodes))
        self.assertIn('已停用', texts(ui.make_page({}, {'enabled': False}, [])))
        for count in ('7', '321', '12', '3'):
            self.assertIn(count, texts(nodes))
        self.assertTrue(any(n['component'] == 'VIcon' for n in walk(nodes)))
        self.assertTrue(any(n['component'] == 'VCardText' for n in walk(nodes)))
        for card in (n for n in walk(nodes) if n['component'] == 'VCard'):
            self.assertEqual(card['props']['elevation'], 0)
            self.assertEqual(card['props']['style']['border'], '1px solid var(--mp-border-card)')
        download = ui.make_page({'downloads': [{'title': '作品', 'season': 'S01',
                                                'episode': 'E01', 'resource_name': 'Show 2160p DV'}]}, {}, [])
        title = next(n for n in walk(download) if n.get('text') == '作品')
        self.assertEqual(title['props']['style']['fontSize'], '15px')
        self.assertEqual(title['props']['style']['fontWeight'], 600)
        episode = next(n for n in walk(download) if n.get('text') == 'S01E01')
        self.assertEqual(episode['component'], 'VChip')
        self.assertEqual(episode['props']['size'], 'small')

    def test_form_capacity_never_emits_invalid_feed_count(self):
        config = {'feed_count': 30, **{f'feed_{i}_url': f'https://invalid.test/{i}' for i in range(30)}}
        nodes, defaults = self.ui().make_form(config, [], [])
        self.assertEqual(defaults['feed_count'], 30)
        self.assertNotIn('feed_30_url', defaults)
        self.assertTrue(any('30 条' in s for s in texts(nodes)))


if __name__ == '__main__':
    unittest.main()
