"""Pure Neo/Vuetify UI builders for RSS优选订阅 (RssSelect).

No network, storage, runtime validation, or Neo imports belong in this module.
"""
from copy import deepcopy
import re


POLICIES = [
    {'title': '自动分类', 'value': 'auto'},
    {'title': '日番 · 来源优先', 'value': 'anime'},
    {'title': '国漫 · 画质优先', 'value': 'donghua'},
    {'title': '剧集 · 分类规则', 'value': 'series'},
]
WRAP = {'overflowWrap': 'anywhere', 'wordBreak': 'break-word', 'whiteSpace': 'normal'}
SURFACE = {'border': '1px solid var(--mp-border-card)',
           'background': 'rgb(var(--v-theme-surface))'}


def _node(component, *, text=None, props=None, content=None):
    node = {'component': component}
    if text is not None:
        node['text'] = str(text)
    if props is not None:
        node['props'] = props
    if content is not None:
        node['content'] = content
    return node


def _text(text, classes='text-body-2', tag='div'):
    return _node(tag, text=text, props={'class': classes, 'style': dict(WRAP)})


def _field(model, label, helper='', *, component='VTextField', cols=12, md=12, **props):
    control = _node(component, props={
        'model': model, 'label': label, 'variant': 'outlined',
        'density': 'comfortable', 'hide-details': 'auto', **props,
    })
    children = [control]
    if helper:
        children.append(_text(helper, 'text-caption text-medium-emphasis mt-2'))
    return _node('VCol', props={'cols': cols, 'md': md, 'class': 'py-3'}, content=children)


def _row(fields):
    return _node('VRow', props={'class': 'mt-1 mb-1'}, content=fields)


def _surface(children, classes='mb-4'):
    return _node('VCard', props={'rounded': 'lg', 'elevation': 0,
                                'class': classes, 'style': dict(SURFACE)}, content=children)


def _heading(title, icon):
    return _node('div', props={'class': 'mp-settings-section-title d-flex align-center ga-2'},
                 content=[_node('VIcon', props={'icon': icon, 'size': 18}),
                          _node('span', text=title, props={'style': dict(WRAP)})])


def make_form(config, sites, rule_groups):
    """Return (native nodes, flat defaults); keep one empty trailing RSS slot."""
    defaults = deepcopy(dict(config or {}))
    try:
        count = max(0, min(30, int(defaults.get('feed_count', 0))))
    except (TypeError, ValueError):
        count = 0
    # A blank slot remains the add affordance across repeated save/reopen cycles.
    at_capacity = count == 30 and bool(str(defaults.get(f'feed_{count - 1}_url') or '').strip())
    if count < 30 and (not count or str(defaults.get(f'feed_{count - 1}_url') or '').strip()):
        count += 1
    defaults['feed_count'] = count
    nodes = [
        _heading('运行设置', 'mdi-tune'),
        _surface([_node('VCardText', content=[
            _row([_field('enabled', '启用插件', component='VSwitch')]),
            _text('按轮询计划检查 RSS，并为同一集选择合适版本。',
                  'text-caption text-medium-emphasis'),
        ])]),
        _heading('RSS 来源', 'mdi-rss'),
        _text('展开「添加 RSS」填写后保存。清空地址删除；关闭开关停用。',
              'text-caption text-medium-emphasis mb-3'),
    ]
    if at_capacity:
        nodes.append(_text('最多 30 条 RSS；清空已有地址后保存，可释放位置。',
                           'text-caption text-medium-emphasis mb-3'))
    for i in range(count):
        prefix = f'feed_{i}_'
        for key, value in {'url': '', 'site': None, 'enabled': True, 'name': '',
                           'policy': 'auto', 'rules': []}.items():
            defaults.setdefault(prefix + key, deepcopy(value))
        empty = not str(defaults[prefix + 'url'] or '').strip()
        site_name = next((str(s['title']) for s in sites or []
                          if str(s.get('value')) == str(defaults[prefix + 'site'])), '')
        title = '添加 RSS' if empty else (defaults[prefix + 'name'] or site_name or f'RSS {i + 1}')
        fields = [_row([
            _field(prefix + 'enabled', '启用此来源', component='VSwitch'),
            _field(prefix + 'name', '显示名称', '可选；仅用于识别此来源。'),
            _field(prefix + 'url', 'RSS 地址', '含私密密钥，请勿截图或分享。',
                   component='VTextarea', rows=2, autoGrow=True),
            _field(prefix + 'site', '站点', '使用 Neo 已配置的站点。',
                   component='VSelect', items=deepcopy(sites or [])),
            _field(prefix + 'policy', '优选策略', '自动分类或固定日番、国漫、剧集策略。',
                   component='VSelect', items=deepcopy(POLICIES)),
            _field(prefix + 'rules', '附加规则组', '可选；留空沿用 Neo 分类规则。',
                   component='VSelect', items=deepcopy(rule_groups or []),
                   multiple=True, chips=True, closableChips=True),
        ])]
        if empty:
            nodes.append(_node('VExpansionPanels', props={
                'class': 'mb-4', 'variant': 'accordion', 'elevation': 0,
            }, content=[_node('VExpansionPanel', props={'elevation': 0, 'rounded': 'lg',
                                                     'style': dict(SURFACE)}, content=[
                _node('VExpansionPanelTitle', content=[
                    _node('VIcon', props={'icon': 'mdi-plus', 'size': 18, 'class': 'mr-2'}),
                    _text(title, 'text-body-2 font-weight-medium'),
                ]),
                _node('VExpansionPanelText', content=fields),
            ])]))
        else:
            nodes.append(_surface([
                _node('VCardTitle', props={'class': 'py-3 px-4'}, content=[
                    _heading(title, 'mdi-rss'),
                ]),
                _node('VDivider'),
                _node('VCardText', content=fields),
            ]))
    advanced_defaults = {
        'enabled': False, 'wait_anime': 30, 'wait_donghua': 60, 'wait_series': 60,
        'source_order': 'CR > LINETV > Baha', 'cron': '*/5 * * * *',
        'downloader': '', 'tags': 'RSSSELECT',
    }
    paths = [('path_anime', '日番目录'), ('path_donghua', '国漫目录'),
             ('path_cn', '国产剧目录'), ('path_asia', '日韩剧目录'),
             ('path_west', '欧美剧目录'), ('path_hk', '港台剧目录'),
             ('path_variety', '综艺目录'), ('path_documentary', '纪录片目录'),
             ('path_animation', '欧美漫目录')]
    for key, value in advanced_defaults.items():
        defaults.setdefault(key, value)
    for key, _ in paths:
        defaults.setdefault(key, '')
    nodes.append(_node('VExpansionPanels', props={'class': 'mt-2', 'variant': 'accordion'}, content=[
        _panel('优选与运行', [_row([
            _field('source_order', '来源顺序', '日番：用 > 分隔；首选来源可立即提交。', md=12),
            _field('wait_anime', '日番等待', '单位：分钟。', type='number', min=0, max=1440, md=12),
            _field('wait_donghua', '国漫等待', '单位：分钟。', type='number', min=0, max=1440, md=12),
            _field('wait_series', '剧集等待', '单位：分钟。', type='number', min=0, max=1440, md=12),
            _field('cron', '轮询计划', 'Cron 表达式，默认每 5 分钟。', md=12),
            _field('downloader', '下载器', '填写 Neo 中已配置的下载器名称。'),
            _field('tags', '任务标签', '提交下载时使用的标签。'),
        ])]),
        _panel('分类下载路径', [
            _text('可选；留空沿用 Neo 配置。路径变更不会移动已有任务。',
                  'text-caption text-medium-emphasis mb-2'),
            _row([_field(key, label, md=12) for key, label in paths]),
        ]),
    ]))
    return nodes, defaults


def _panel(title, children):
    return _node('VExpansionPanel', props={'title': title, 'elevation': 0,
                                            'rounded': 'lg', 'style': dict(SURFACE)}, content=[
        _node('VExpansionPanelText', content=children),
    ])


def _chip(text):
    return _node('VChip', text=text, props={
        'size': 'default', 'variant': 'tonal',
        'class': 'text-body-2 font-weight-bold', 'style': {'maxWidth': '100%', **WRAP},
    })


def _resource_parts(name):
    specs = []
    resolution = re.search(r'(?i)\b(4320p|2160p|1080[pi]|720p|480p)\b', name)
    if resolution:
        specs.append(resolution.group().lower())
    if re.search(r'(?i)\bDV\b|\bDOVI\b|\bDolby[ ._-]*Vision\b', name):
        specs.append('DV')
    hdr = re.search(r'(?i)\bHDR10\+|\bHDR10\b|\bHDR\b', name)
    if hdr:
        specs.append(hdr.group().upper())
    if re.search(r'(?i)\bHQ\b', name):
        specs.append('HQ')
    source = re.search(r'(?i)\b(CR|LINETV|Baha)\b', name)
    source_name = {'CR': 'CR', 'LINETV': 'LINETV', 'BAHA': 'Baha'}.get(
        source.group().upper(), '') if source else ''
    # Only an explicit terminal -GROUP (with release evidence), or a leading
    # [GROUP] followed by whitespace, qualifies. Never infer groups from source.
    cleaned = re.sub(r'(?i)\.(?:mkv|mp4|torrent)$', '', name).strip()
    group_match = re.search(r'-([A-Za-z][A-Za-z0-9@._]{1,63})(?:\])?$', cleaned)
    group = ''
    if group_match and re.search(r'(?i)\b(?:x26[45]|[hH][ .]?26[45]|HEVC|AVC|WEB[ ._-]?DL|BluRay)\b',
                                 cleaned[:group_match.start()]):
        group = group_match.group(1)
    if not group:
        leading = re.match(r'^\[([A-Za-z][A-Za-z0-9@._-]{1,63})\]\s+', cleaned)
        if leading:
            group = leading.group(1)
    if (group.upper() in {'CR', 'LINETV', 'BAHA', 'WEB-DL', 'WEBRIP', 'HDR', 'DV', 'HQ', 'HEVC', 'AVC'}
            or re.fullmatch(r'(?i)(?:HDR10\+?|DOVI|DDP?[\d.]*|AAC[\d.]*|DTS(?:-?HD)?|'
                            r'(?:4320|2160|1080|720|480)[pi]|[xh][ .]?26[45])', group)):
        group = ''
    if group:
        specs.append(group)
    return specs, source_name


def _download_card(row, sites):
    name = str(row.get('resource_name') or row.get('version') or '')
    specs, source = _resource_parts(name)
    episode = str(row.get('season') or '') + str(row.get('episode') or '')
    site = row.get('site_name') or row.get('site') or next(
        (s.get('title', '') for s in sites or [] if str(s.get('value')) == str(row.get('site_id'))), '')
    status = {'submitted': '已提交', 'pending': '等待择优', 'claimed': '正在核验',
              'unknown': '结果待确认', 'failed': '待重试'}.get(row.get('status', 'submitted'), '已处理')
    return _surface([
        _node('VCardTitle', props={'class': 'd-flex align-center flex-wrap ga-2 px-0 pt-0 mb-2'}, content=[
            _node('h3', text=row.get('title') or '未命名作品', props={
                'class': 'ma-0', 'style': {'fontSize': '15px', 'fontWeight': 600, **WRAP},
            }),
            *([_node('VChip', text=episode, props={'size': 'small', 'variant': 'tonal'})] if episode else []),
        ]),
        _node('div', props={'class': 'rssselect-specs d-flex flex-wrap ga-2 mb-3'},
              content=[_chip(s) for s in specs]),
        *([_text('来源 · ' + source, 'text-body-2 text-medium-emphasis mb-2')] if source else []),
        _text(status, 'text-caption text-medium-emphasis mb-1'),
        _text(' · '.join(str(x) for x in [row.get('date'), site] if x),
              'text-caption text-medium-emphasis mb-2'),
        _node('details', props={'class': 'mt-2'}, content=[
            _text('完整资源名', 'text-caption text-medium-emphasis', 'summary'),
            _text(name, 'text-body-2 mt-2'),
        ]),
    ], 'rssselect-download-card pa-4 mb-3')


def make_page(snapshot, config, sites):
    """Build read-only cards from an allowlisted snapshot; no config URLs shown."""
    snapshot = snapshot or {}
    totals = snapshot.get('totals') or {}
    nodes = [_node('div', props={'class': 'd-flex align-center flex-wrap ga-2 mb-3'}, content=[
        _heading('运行状态', 'mdi-rss'),
        _node('VChip', text='已启用' if (config or {}).get('enabled') else '已停用',
              props={'size': 'small', 'variant': 'tonal'}),
    ])]
    stats = []
    for key, label, icon in [('feeds_enabled', '启用 RSS', 'mdi-rss'),
                             ('downloads', '提交记录', 'mdi-tray-arrow-down'),
                             ('pending', '等待择优', 'mdi-clock-outline'),
                             ('attention', '待核验', 'mdi-help-circle-outline')]:
        if key in totals:
            stats.append(_node('VCol', props={'cols': 6, 'md': 3, 'class': 'py-1'}, content=[
                _surface([_node('VCardText', props={'class': 'pa-3'}, content=[
                    _node('div', props={'class': 'd-flex align-center ga-2 mb-1 text-medium-emphasis'}, content=[
                        _node('VIcon', props={'icon': icon, 'size': 18}),
                        _text(label, 'text-caption'),
                    ]),
                    _text(totals[key], 'text-h6 font-weight-bold'),
                ])], 'h-100'),
            ]))
    if stats:
        nodes.append(_row(stats))
    nodes.extend([
        _heading('最近提交', 'mdi-tray-arrow-down'),
        _text('仅表示已提交下载，不代表下载完成、入库或可播放。',
              'text-caption text-medium-emphasis mb-4'),
    ])
    downloads = snapshot.get('downloads') or []
    nodes.extend(_download_card(r, sites) for r in downloads[:8])
    if not downloads:
        nodes.append(_surface([_node('VCardText', props={
            'class': 'd-flex align-center justify-center ga-2 py-6 text-medium-emphasis',
        }, content=[
            _node('VIcon', props={'icon': 'mdi-inbox-outline', 'size': 22}),
            _text('暂无提交记录', 'text-body-2'),
        ])]))
    if len(downloads) > 8:
        nodes.append(_node('VExpansionPanels', props={'class': 'mt-3'}, content=[
            _panel(f'更早记录 · {start + 1}–{min(start + 8, len(downloads))}',
                   [_download_card(r, sites) for r in downloads[start:start + 8]])
            for start in range(8, len(downloads), 8)
        ]))
    waiting = snapshot.get('waiting') or []
    if waiting:
        nodes.append(_text('等待择优', 'text-subtitle-1 font-weight-bold mt-4 mb-3', 'h3'))
        for row in waiting:
            nodes.append(_surface([
                _text(row.get('title') or '待识别作品', 'text-subtitle-1 font-weight-medium'),
                _text(row.get('episode') or '', 'text-body-2 mt-1'),
                _text(row.get('remaining') or '等待下轮检查', 'text-body-2 mt-2'),
                _text(row.get('feed') or '', 'text-caption text-medium-emphasis mt-1'),
            ], 'pa-4 mb-3'))
    diagnostic_panels = []
    for key, heading in [('issues', '暂缓 / 需留意'), ('history', '已处理历史')]:
        records = snapshot.get(key) or []
        if records:
            diagnostic_panels.append(_panel(heading + ' · 已载入 ' + str(len(records)) + ' 条', [
                _surface([
                    _text(row.get('title') or '待识别作品', 'text-body-1 font-weight-medium'),
                    _text(row.get('feed') or '', 'text-caption text-medium-emphasis mt-1'),
                    _text(row.get('reason') or {
                        'submitted': '已提交', 'pending': '等待择优', 'unknown': '结果待确认',
                        'claimed': '正在核验', 'failed': '待重试',
                    }.get(row.get('status'), '已处理'), 'text-body-2 mt-2'),
                ], 'pa-3 mb-3') for row in records
            ]))
    if diagnostic_panels:
        nodes.append(_node('VExpansionPanels', props={'class': 'mt-4'}, content=diagnostic_panels))
    return _redact_page(nodes)


def _redact_page(value):
    """Defence in depth for upstream names/errors accidentally containing secrets."""
    if isinstance(value, list):
        return [_redact_page(item) for item in value]
    if isinstance(value, dict):
        return {key: _redact_page(item) for key, item in value.items()}
    if isinstance(value, str):
        value = re.sub(r'(?i)(?:https?://|magnet:\?)[^\s<>\"\']+', '〔链接已隐藏〕', value)
        value = re.sub(r'(?i)\b(?:passkey|api[_-]?key|access[_-]?token|token|secret|authorization)'
                       r'\s*[=:]\s*[^\s,;]+', '〔密钥已隐藏〕', value)
    return value
