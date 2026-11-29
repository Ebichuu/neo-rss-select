"""Pure Neo/Vuetify UI builders for RSS优选订阅 (RssSelect).

No network, storage, runtime validation, or Neo imports belong in this module.
"""
from copy import deepcopy
import re


POLICIES = [
    {'title': '自动分类', 'value': 'auto'},
    {'title': '日番 · 来源优先', 'value': 'anime'},
    {'title': '国漫 · 画质优先', 'value': 'donghua'},
    {'title': '国产剧 · 真高码4K', 'value': 'cn_drama'},
    {'title': '剧集 · 分类规则', 'value': 'series'},
    {'title': '综艺 · 4K正片', 'value': 'variety'},
]
WRAP = {'overflowWrap': 'anywhere', 'wordBreak': 'break-word', 'whiteSpace': 'normal'}
SURFACE = {
    'border': '1px solid var(--mp-border-card)',
    'background': 'rgb(var(--v-theme-surface))',
}

_SOURCE_MAP = {
    'CR': 'CR',
    'CRUNCHYROLL': 'CR',
    'AMZN': 'AMZN',
    'NF': 'NF',
    'NETFLIX': 'NF',
    'LINETV': 'LINETV',
    'BAHA': 'Baha',
    'VIU': 'Viu',
    'FRIDAY': 'friDay',
    'DSNP': 'DSNP',
    'HMAX': 'MAX',
    'MAX': 'MAX',
    'ATVP': 'ATV',
    'ATV': 'ATV',
    'YK': 'YK',
    'YOUKU': 'YK',
    'TX': 'TX',
    'TENCENT': 'TX',
    'IQIYI': 'iQIYI',
    'BILIBILI': 'Bilibili',
    'MGTV': 'MGTV',
}

_NON_GROUP_TOKENS = frozenset({
    'CR', 'LINETV', 'BAHA', 'VIU', 'FRIDAY', 'AMZN', 'NF', 'DSNP', 'MAX', 'HMAX', 'ATV',
    'YK', 'TX', 'IQIYI', 'BILIBILI', 'MGTV', 'WEB-DL', 'WEBRIP', 'WEB', 'REMUX', 'BLURAY',
    'HDR', 'DV', 'HQ', 'EDR', 'HLG', 'SDRE', 'HEVC', 'AVC', 'FLAC', 'ATMOS', 'TRUEHD', 'OPUS',
    '60FPS', '50FPS', '10BIT', '8BIT',
})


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
        'model': model,
        'label': label,
        'variant': 'outlined',
        'density': 'comfortable',
        'hide-details': 'auto',
        **props,
    })
    children = [control]
    if helper:
        children.append(_text(helper, 'text-caption text-medium-emphasis mt-2'))
    return _node('VCol', props={'cols': cols, 'md': md, 'class': 'py-3'}, content=children)


def _row(fields):
    return _node('VRow', props={'class': 'mt-1 mb-1'}, content=fields)


def _surface(children, classes='mb-4'):
    return _node('VCard', props={
        'rounded': 'lg',
        'elevation': 0,
        'class': classes,
        'style': dict(SURFACE),
    }, content=children)


def _heading(title, icon):
    return _node('div', props={'class': 'mp-settings-section-title d-flex align-center ga-2'}, content=[
        _node('VIcon', props={'icon': icon, 'size': 18}),
        _node('span', text=title, props={'style': dict(WRAP)}),
    ])


def _panel(title, children):
    return _node('VExpansionPanel', props={
        'title': title,
        'elevation': 0,
        'rounded': 'lg',
        'style': dict(SURFACE),
    }, content=[
        _node('VExpansionPanelText', content=children),
    ])


def _chip(text):
    return _node('VChip', text=text, props={
        'size': 'default',
        'variant': 'tonal',
        'class': 'text-body-2 font-weight-bold',
        'style': {'maxWidth': '100%', **WRAP},
    })


def make_form(config, sites, rule_groups):
    """Return (native nodes, flat defaults); keep one empty trailing RSS slot."""
    defaults = deepcopy(dict(config or {}))
    try:
        count = max(0, min(30, int(defaults.get('feed_count', 0))))
    except (TypeError, ValueError):
        count = 0
    at_capacity = count == 30 and bool(str(defaults.get(f'feed_{count - 1}_url') or '').strip())
    if count < 30 and (not count or str(defaults.get(f'feed_{count - 1}_url') or '').strip()):
        count += 1
    defaults['feed_count'] = count

    nodes = [
        _surface([
            _node('VCardTitle', props={'class': 'py-3 px-4'}, content=[
                _heading('运行设置', 'mdi-tune'),
            ]),
            _node('VDivider'),
            _node('VCardText', content=[
                _row([
                    _field('enabled', '启用插件', component='VSwitch'),
                    _field('dry_run', '仅观察模式', '开启后只择优展示，不提交下载器，适合首次验证规则。', component='VSwitch'),
                ]),
                _text('按轮询计划聚合 RSS 候选，支持单集择优、整季终版与蓝光跨代洗版。',
                      'text-caption text-medium-emphasis'),
            ]),
        ]),
        _heading('RSS 来源', 'mdi-rss'),
        _text('所有来源默认折叠，点击展开编辑。展开「添加 RSS」填写后保存；清空地址删除。',
              'text-caption text-medium-emphasis mb-3'),
    ]
    if at_capacity:
        nodes.append(_text('最多 30 条 RSS；清空已有地址后保存，可释放位置。',
                           'text-caption text-medium-emphasis mb-3'))

    policy_labels = {p['value']: p['title'].split(' · ')[0] for p in POLICIES}
    feed_panels = []
    for i in range(count):
        prefix = f'feed_{i}_'
        for key, value in {
            'url': '', 'site': None, 'enabled': True, 'name': '',
            'policy': 'auto', 'tags': '', 'rules': [],
        }.items():
            defaults.setdefault(prefix + key, deepcopy(value))
        empty = not str(defaults[prefix + 'url'] or '').strip()
        site_name = next(
            (str(s['title']) for s in sites or [] if str(s.get('value')) == str(defaults[prefix + 'site'])),
            '',
        )
        title = '添加 RSS' if empty else (defaults[prefix + 'name'] or site_name or f'RSS {i + 1}')
        fields = [_row([
            _field(prefix + 'enabled', '启用此来源', component='VSwitch'),
            _field(prefix + 'name', '显示名称', '可选；仅用于识别此来源。'),
            _field(prefix + 'url', 'RSS 地址', '含私密密钥，请勿截图或分享。',
                   component='VTextarea', rows=2, autoGrow=True),
            _field(prefix + 'site', '站点', '使用 Neo 已配置的站点。',
                   component='VSelect', items=deepcopy(sites or [])),
            _field(prefix + 'policy', '优选策略', '自动分类或固定日番、国漫、国产剧、剧集、综艺策略。',
                   component='VSelect', items=deepcopy(POLICIES)),
            _field(prefix + 'tags', '来源标签', '可选；区分不同站点任务（如 AUD、HH），留空沿用全局任务标签。'),
            _field(prefix + 'rules', '附加规则组', '可选；留空沿用 Neo 分类规则。',
                   component='VSelect', items=deepcopy(rule_groups or []),
                   multiple=True, chips=True, closableChips=True),
        ])]
        if empty:
            panel_title = [
                _node('VIcon', props={'icon': 'mdi-plus', 'size': 18, 'class': 'mr-2'}),
                _text(title, 'text-body-2 font-weight-medium'),
            ]
        else:
            p_badge = policy_labels.get(defaults[prefix + 'policy'], '自动分类')
            f_tags = str(defaults[prefix + 'tags'] or '').strip()
            panel_title = [
                _node('div', props={'class': 'd-flex align-center flex-wrap ga-2'}, content=[
                    _node('VIcon', props={'icon': 'mdi-rss', 'size': 18}),
                    _text(title, 'text-body-2 font-weight-medium'),
                    _node('VChip', text=p_badge, props={'size': 'small', 'variant': 'tonal'}),
                    *([_node('VChip', text=f_tags, props={'size': 'small', 'variant': 'tonal'})] if f_tags else []),
                    _node('VChip', text='已启用' if defaults[prefix + 'enabled'] else '已停用',
                          props={'size': 'small', 'variant': 'tonal'}),
                ]),
            ]
        feed_panels.append(_node('VExpansionPanel', props={
            'elevation': 0, 'rounded': 'lg', 'style': dict(SURFACE),
        }, content=[
            _node('VExpansionPanelTitle', content=panel_title),
            _node('VExpansionPanelText', content=fields),
        ]))
    if feed_panels:
        nodes.append(_node('VExpansionPanels', props={
            'class': 'mb-4', 'variant': 'accordion', 'elevation': 0,
        }, content=feed_panels))

    advanced_defaults = {
        'enabled': False,
        'dry_run': False,
        'wait_anime': 30,
        'wait_donghua': 60,
        'wait_cn': 60,
        'wait_series': 60,
        'wait_pack': 20,
        'max_age_days': 7,
        'allow_season_pack': True,
        'allow_range_pack': False,
        'allow_bluray_upgrade': True,
        'skip_variety_extras': True,
        'allow_subdomains': False,
        'follow_proxy': False,
        'source_order': 'CR > LINETV > Baha',
        'cron': '*/5 * * * *',
        'downloader': '',
        'tags': 'RSSSELECT',
        'pack_tags': '',
    }
    paths = [
        ('path_anime', '日番目录'),
        ('path_donghua', '国漫目录'),
        ('path_cn', '国产剧目录'),
        ('path_asia', '日韩剧目录'),
        ('path_west', '欧美剧目录'),
        ('path_hk', '港台剧目录'),
        ('path_variety', '综艺目录'),
        ('path_documentary', '纪录片目录'),
        ('path_animation', '欧美漫目录'),
    ]
    for key, value in advanced_defaults.items():
        defaults.setdefault(key, value)
    for key, _ in paths:
        defaults.setdefault(key, '')

    nodes.append(_node('VExpansionPanels', props={'class': 'mt-2', 'variant': 'accordion'}, content=[
        _panel('优选与洗版', [_row([
            _field('source_order', '来源顺序', '日番：用 > 分隔，支持 CR、AMZN、NF、LINETV、Baha、Viu。'),
            _field('allow_season_pack', '接收整季包', '开启后以完结整季包为终版，与同季多版择一。', component='VSwitch'),
            _field('allow_range_pack', '接收多集包', '默认关闭，避免 HHWEB 等站点滚动累计多集包重复下载。', component='VSwitch'),
            _field('allow_bluray_upgrade', '蓝光洗版', '已收 WEB-DL 整季后，遇 REMUX / BluRay 自动洗版。', component='VSwitch'),
            _field('skip_variety_extras', '过滤综艺衍生', '默认开启，跳过超前营业、彩蛋、纯享、花絮等，防止占用正片。', component='VSwitch'),
            _field('max_age_days', '新种时效', '仅处理近 N 天内发布的新种（0 表示不限）。', type='number', min=0, max=365),
            _field('wait_anime', '日番等待', '单位：分钟；首选来源立即提交。', type='number', min=0, max=1440),
            _field('wait_donghua', '国漫等待', '单位：分钟；命中 2160p HDR/DV 满 5 分钟提前提交。', type='number', min=0, max=1440),
            _field('wait_cn', '国产剧等待', '单位：分钟；优酷 HQ+DV / 腾讯 HDR 60FPS / 爱奇艺 DV 立即提交。', type='number', min=0, max=1440),
            _field('wait_series', '剧集等待', '单位：分钟；命中 2160p DV/DV+HDR 立即提交。', type='number', min=0, max=1440),
            _field('wait_pack', '整季等待', '单位：分钟；整季/多集包同批择优窗口。', type='number', min=0, max=1440),
        ])]),
        _panel('轮询与下载', [_row([
            _field('cron', '轮询计划', 'Cron 表达式，默认每 5 分钟。'),
            _field('downloader', '下载器', '填写 Neo 中已配置的下载器名称；留空用默认。'),
            _field('tags', '默认任务标签', '来源未单独设置标签时使用的兜底标签。'),
            _field('pack_tags', '整季附加标签', '可选；整季/洗版包自动追加的标签（与来源标签合并）。'),
            _field('allow_subdomains', '允许子域', '允许 RSS 与站点使用同根域子域名（如 rss. / dl.）。', component='VSwitch'),
            _field('follow_proxy', '跟随代理', '拉取 RSS 时使用 Neo 或环境配置的代理。', component='VSwitch'),
        ])]),
        _panel('分类下载路径', [
            _text('可选；留空沿用 Neo 配置。路径变更不会移动已有任务。',
                  'text-caption text-medium-emphasis mb-2'),
            _row([_field(key, label) for key, label in paths]),
        ]),
    ]))
    return nodes, defaults


def _resource_parts(name):
    specs = []
    if re.search(r'(?i)\bREMUX\b', name):
        specs.append('REMUX')
    elif re.search(r'(?i)\b(?:UHD[ ._-]?Blu-?Ray|Blu-?Ray|BDRip)\b', name):
        specs.append('BluRay')
    resolution = re.search(r'(?i)\b(4320p|2160p|4k|1080[pi]|720p|480p)\b', name)
    if resolution:
        tok = resolution.group().lower()
        specs.append('2160p' if tok == '4k' else tok)
    if re.search(r'(?i)\bDV\b|\bDOVI\b|\bDolby[ ._-]*Vision\b', name):
        specs.append('DV')
    hdr = re.search(r'(?i)\bHDR10\+|\bHDR10\b|\bHDR\b', name)
    if hdr:
        specs.append(hdr.group().upper())
    elif re.search(r'(?i)\bHLG\b', name):
        specs.append('HLG')
    if re.search(r'(?i)\bHQ\b', name):
        specs.append('HQ')
    if re.search(r'(?i)\bEDR\b', name):
        specs.append('EDR')
    fps = re.search(r'(?i)\b(60fps|50fps)\b', name)
    if fps:
        specs.append(fps.group(1).upper())
    if re.search(r'(?i)\b(?:Atmos|DDPA)\b', name):
        specs.append('Atmos')
    elif re.search(r'(?i)\bFLAC\b', name):
        specs.append('FLAC')

    source = re.search(
        r'(?i)(?<![A-Za-z0-9])(CR|CRUNCHYROLL|AMZN|NF|NETFLIX|LINETV|Baha|Viu|friDay|DSNP|HMAX|MAX|ATVP|ATV|YK|YOUKU|TX|TENCENT|iQIYI|Bilibili|MGTV)(?![A-Za-z0-9])',
        name,
    )
    source_name = _SOURCE_MAP.get(source.group(1).upper(), '') if source else ''

    # Only an explicit terminal -GROUP (with release evidence), or a leading
    # [GROUP] followed by whitespace, qualifies. Never infer groups from source.
    cleaned = re.sub(r'(?i)\.(?:mkv|mp4|torrent)$', '', name).strip()
    group_match = re.search(r'-([A-Za-z0-9][A-Za-z0-9@._\u00b2\u00b3]{1,63})(?:\])?$', cleaned)
    group = ''
    if group_match and re.search(
        r'(?i)\b(?:x26[45]|[hH][ .]?26[45]|HEVC|AVC|WEB[ ._-]?DL|Blu-?Ray|REMUX|AAC|FLAC|OPUS|DDP|DTS|TrueHD)\b',
        cleaned[:group_match.start()],
    ):
        group = group_match.group(1)
    if not group:
        leading = re.match(r'^\[([A-Za-z][A-Za-z0-9@._-]{1,63})\]\s+', cleaned)
        if leading:
            group = leading.group(1)
    if (
        group.upper() in _NON_GROUP_TOKENS
        or re.fullmatch(
            r'(?i)(?:HDR10\+?|DOVI|DDP?A?[\d .]*|AAC[\d .]*|DTS(?:-?HD)?|TRUEHD|ATMOS|FLAC[\d .]*|'
            r'OPUS[\d .]*|(?:4320|2160|1080|720|480)[pi]|[xh][ .]?26[45]|(?:60|50)FPS|10BIT|2AUDIO(?:S)?)',
            group,
        )
    ):
        group = ''
    if group:
        specs.append(group)
    return specs, source_name


def _download_card(row, sites):
    name = str(row.get('resource_name') or row.get('version') or '')
    specs, source = _resource_parts(name)
    episode = str(row.get('season') or '') + str(row.get('episode') or '')
    site = row.get('site_name') or row.get('site') or next(
        (s.get('title', '') for s in sites or [] if str(s.get('value')) == str(row.get('site_id'))),
        '',
    )
    status = {
        'submitted': '已提交',
        'observed': '观察命中（未下载）',
        'pending': '等待择优',
        'claimed': '正在核验',
        'unknown': '结果待确认',
        'failed': '待重试',
    }.get(row.get('status', 'submitted'), '已处理')

    title_children = [
        _node('h3', text=row.get('title') or '未命名作品', props={
            'class': 'ma-0', 'style': {'fontSize': '15px', 'fontWeight': 600, **WRAP},
        }),
    ]
    if episode:
        title_children.append(_node('VChip', text=episode, props={'size': 'small', 'variant': 'tonal'}))
    if row.get('is_upgrade'):
        title_children.append(_node('VChip', text='洗版', props={'size': 'small', 'variant': 'tonal'}))

    meta_parts = [row.get('date'), site, row.get('size_text')]
    if int(row.get('competing') or 0) > 1:
        meta_parts.append(f"{int(row['competing'])} 版择一")

    card_children = [
        _node('VCardTitle', props={'class': 'd-flex align-center flex-wrap ga-2 px-0 pt-0 mb-2'},
              content=title_children),
        _node('div', props={'class': 'rssselect-specs d-flex flex-wrap ga-2 mb-3'},
              content=[_chip(s) for s in specs]),
        *([_text('来源 · ' + source, 'text-body-2 text-medium-emphasis mb-2')] if source else []),
        _text(status, 'text-caption text-medium-emphasis mb-1'),
        _text(' · '.join(str(x) for x in meta_parts if x),
              'text-caption text-medium-emphasis mb-2'),
        _node('details', props={'class': 'mt-2'}, content=[
            _text('完整资源名', 'text-caption text-medium-emphasis', 'summary'),
            _text(name, 'text-body-2 mt-2'),
        ]),
    ]
    losers = row.get('losers') or []
    if losers:
        card_children.append(_node('details', props={'class': 'mt-2'}, content=[
            _text(f'同池淘汰候选 · {len(losers)} 条', 'text-caption text-medium-emphasis', 'summary'),
            *[
                _text(
                    ' · '.join(str(x) for x in [l.get('size_text'), l.get('resource_name')] if x),
                    'text-caption text-medium-emphasis mt-1',
                )
                for l in losers
            ],
        ]))
    return _surface(card_children, 'rssselect-download-card pa-4 mb-3')


def _waiting_card(row):
    name = str(row.get('resource_name') or '')
    specs, source = _resource_parts(name) if name else ([], '')
    episode = str(row.get('episode') or '')
    title_children = [
        _node('h3', text=row.get('title') or '待识别作品', props={
            'class': 'ma-0', 'style': {'fontSize': '15px', 'fontWeight': 600, **WRAP},
        }),
    ]
    if episode:
        title_children.append(_node('VChip', text=episode, props={'size': 'small', 'variant': 'tonal'}))
    if int(row.get('competing') or 0) > 1:
        title_children.append(_node('VChip', text=f"{int(row['competing'])} 版PK",
                                    props={'size': 'small', 'variant': 'tonal'}))

    children = [
        _node('VCardTitle', props={'class': 'd-flex align-center flex-wrap ga-2 px-0 pt-0 mb-2'},
              content=title_children),
    ]
    if specs:
        children.append(_node('div', props={'class': 'rssselect-specs d-flex flex-wrap ga-2 mb-2'},
                              content=[_chip(s) for s in specs]))
    children.append(_text(row.get('remaining') or '等待下轮检查', 'text-body-2 mt-1'))
    sub_info = ' · '.join(str(x) for x in [
        ('当前领先：' + source) if source else '',
        row.get('size_text'),
        row.get('feed'),
    ] if x)
    if sub_info:
        children.append(_text(sub_info, 'text-caption text-medium-emphasis mt-1'))

    cands = row.get('candidates') or []
    if len(cands) > 1:
        children.append(_node('details', props={'class': 'mt-2'}, content=[
            _text(f'查看候选池 · {len(cands)} 条', 'text-caption text-medium-emphasis', 'summary'),
            *[
                _text(
                    f'{idx}. ' + ' · '.join(str(x) for x in [c.get('size_text'), c.get('resource_name')] if x),
                    'text-caption text-medium-emphasis mt-1',
                )
                for idx, c in enumerate(cands, 1)
            ],
        ]))
    return _surface(children, 'pa-4 mb-3')


def make_page(snapshot, config, sites):
    """Build read-only cards from an allowlisted snapshot; no config URLs shown."""
    snapshot = snapshot or {}
    totals = snapshot.get('totals') or {}
    cfg = config or {}
    header_items = [
        _heading('运行状态', 'mdi-rss'),
        _node('VChip', text='已启用' if cfg.get('enabled') else '已停用',
              props={'size': 'small', 'variant': 'tonal'}),
    ]
    if cfg.get('dry_run'):
        header_items.append(_node('VChip', text='仅观察模式', props={'size': 'small', 'variant': 'tonal'}))
    nodes = [_node('div', props={'class': 'd-flex align-center flex-wrap ga-2 mb-3'}, content=header_items)]

    stats = []
    for key, label, icon in [
        ('feeds_enabled', '启用 RSS', 'mdi-rss'),
        ('downloads', '提交记录', 'mdi-tray-arrow-down'),
        ('pending', '等待择优', 'mdi-clock-outline'),
        ('attention', '待核验', 'mdi-help-circle-outline'),
    ]:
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

    observed = snapshot.get('observed') or []
    if observed:
        nodes.extend([
            _heading('观察命中', 'mdi-eye-outline'),
            _text('当前为仅观察模式：以下为窗口期胜出版本与淘汰对比，未提交下载器。',
                  'text-caption text-medium-emphasis mb-3'),
        ])
        nodes.extend(_download_card(r, sites) for r in observed[:8])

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
            _panel(
                f'更早记录 · {start + 1}–{min(start + 8, len(downloads))}',
                [_download_card(r, sites) for r in downloads[start:start + 8]],
            )
            for start in range(8, len(downloads), 8)
        ]))

    waiting = snapshot.get('waiting') or []
    if waiting:
        nodes.append(_heading('等待择优', 'mdi-clock-outline'))
        nodes.extend(_waiting_card(row) for row in waiting)

    diagnostic_panels = []
    for key, heading in [('issues', '暂缓 / 需留意'), ('history', '已处理历史')]:
        records = snapshot.get(key) or []
        if records:
            diagnostic_panels.append(_panel(heading + ' · 已载入 ' + str(len(records)) + ' 条', [
                _surface([
                    _text(row.get('title') or '待识别作品', 'text-body-1 font-weight-medium'),
                    _text(' · '.join(str(x) for x in [row.get('episode'), row.get('feed'), row.get('work_key')] if x),
                          'text-caption text-medium-emphasis mt-1'),
                    _text(row.get('reason') or {
                        'submitted': '已提交',
                        'existing': '库中已有',
                        'pending': '等待择优',
                        'unknown': '结果待确认',
                        'claimed': '正在核验',
                        'failed': '待重试',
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
        value = re.sub(
            r'(?i)\b(?:passkey|rsskey|downhash|api[_-]?key|access[_-]?token|token|secret|authorization)'
            r'\s*[=:]\s*[^\s,;]+',
            '〔密钥已隐藏〕',
            value,
        )
    return value
