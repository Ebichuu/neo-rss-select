"""Pure Neo/Vuetify UI builders for RSS优选订阅 (RssSelect).

No network, storage, runtime validation, or Neo imports belong in this module.
"""
from copy import deepcopy
import re
from urllib.parse import quote, urlsplit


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
MONO = {
    'fontFamily': 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace',
    'fontSize': '12px',
    'lineHeight': '1.55',
    'opacity': '0.88',
    **WRAP,
}
SUBTLE_READABLE = {'opacity': '0.84', **WRAP}
DETAILS_STYLE = {
    'borderTop': '1px solid var(--mp-border-card)',
    'paddingTop': '10px',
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
    'HDR', 'DV', 'HQ', 'EDR', 'HFR', 'HLG', 'SDRE', 'HEVC', 'AVC', 'AV1', 'FLAC', 'ATMOS', 'TRUEHD', 'OPUS',
    '60FPS', '50FPS', '10BIT', '8BIT',
})

_PRIMARY_SPECS = frozenset({'REMUX', 'BluRay', '4320p', '2160p'})
_HIGHLIGHT_SPECS = frozenset({'DV', 'HDR10+', 'HDR10', 'HDR', 'HLG', 'HQ', 'EDR', 'HFR', '60FPS', '50FPS'})
_AUDIO_SPECS = frozenset({'Atmos', 'FLAC'})


def _node(component, *, text=None, props=None, content=None, events=None):
    node = {'component': component}
    if text is not None:
        node['text'] = str(text)
    if props is not None:
        node['props'] = props
    if content is not None:
        node['content'] = content
    if events is not None:
        node['events'] = events
    return node


def _text(text, classes='text-body-2', tag='div', style=None):
    merged = dict(WRAP)
    if style:
        merged.update(style)
    return _node(tag, text=text, props={'class': classes, 'style': merged})


def _field(model, label, helper='', *, component='VTextField', cols=12, md=12, **props):
    if component == 'VSwitch':
        control = _node(component, props={
            'model': model,
            'label': label,
            'color': 'primary',
            'inset': True,
            'density': 'compact',
            'hide-details': 'auto',
            **props,
        })
        children = [control]
        if helper:
            children.append(_text(helper, 'text-caption text-medium-emphasis mt-1'))
        return _node('VCol', props={'cols': cols, 'md': md, 'class': 'py-2'}, content=children)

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
    return _node('VCol', props={'cols': cols, 'md': md, 'class': 'py-2'}, content=children)


def _row(fields, classes='mt-1 mb-1'):
    return _node('VRow', props={'class': classes}, content=fields)


def _surface(children, classes='mb-4'):
    return _node('VCard', props={
        'rounded': 'lg',
        'elevation': 0,
        'class': classes,
        'style': dict(SURFACE),
    }, content=children)


def _page_icon(name, *, size=18, color=None):
    props = {'size': size}
    if color:
        props['color'] = color
    return _node('VIcon', text=name, props=props)


def _heading(title, icon, color=None, *, page_mode=False):
    if page_mode:
        icon_node = _page_icon(icon, size=18, color=color)
    else:
        icon_props = {'icon': icon, 'size': 18}
        if color:
            icon_props['color'] = color
        icon_node = _node('VIcon', props=icon_props)
    return _node('div', props={'class': 'mp-settings-section-title d-flex align-center ga-2'}, content=[
        icon_node,
        _node('span', text=title, props={'style': dict(WRAP)}),
    ])


def _panel(title, children, *, icon=None, subtitle=''):
    if icon or subtitle:
        title_content = [
            _node('div', props={'class': 'd-flex align-center flex-wrap ga-2 w-100 pr-2'}, content=[
                *([_node('VIcon', props={'icon': icon, 'size': 18, 'color': 'primary'})] if icon else []),
                _text(title, 'text-body-2 font-weight-semibold'),
                *([_text(subtitle, 'text-caption text-medium-emphasis ms-auto')] if subtitle else []),
            ]),
        ]
        return _node('VExpansionPanel', props={
            'elevation': 0,
            'rounded': 'lg',
            'style': dict(SURFACE),
        }, content=[
            _node('VExpansionPanelTitle', content=title_content),
            _node('VExpansionPanelText', content=children),
        ])
    return _node('VExpansionPanel', props={
        'title': title,
        'elevation': 0,
        'rounded': 'lg',
        'style': dict(SURFACE),
    }, content=[
        _node('VExpansionPanelText', content=children),
    ])


def _spec_chip(text, *, is_group=False):
    if is_group:
        props = {
            'size': 'default',
            'variant': 'outlined',
            'class': 'text-body-2 font-weight-medium',
            'style': {'maxWidth': '100%', **WRAP},
        }
    elif text in _HIGHLIGHT_SPECS:
        props = {
            'size': 'default',
            'variant': 'tonal',
            'color': 'warning',
            'class': 'text-body-2 font-weight-bold',
            'style': {'maxWidth': '100%', **WRAP},
        }
    elif text in _PRIMARY_SPECS:
        props = {
            'size': 'default',
            'variant': 'tonal',
            'color': 'primary',
            'class': 'text-body-2 font-weight-bold',
            'style': {'maxWidth': '100%', **WRAP},
        }
    elif text in _AUDIO_SPECS:
        props = {
            'size': 'default',
            'variant': 'tonal',
            'color': 'info',
            'class': 'text-body-2 font-weight-bold',
            'style': {'maxWidth': '100%', **WRAP},
        }
    else:
        props = {
            'size': 'default',
            'variant': 'tonal',
            'class': 'text-body-2 font-weight-bold',
            'style': {'maxWidth': '100%', **WRAP},
        }
    return _node('VChip', text=text, props=props)


_POSTER_HOST_SUFFIXES = (
    'image.tmdb.org',
    'media.themoviedb.org',
    'tmdb.org',
    'doubanio.com',
    'lain.bgm.tv',
    'thetvdb.com',
    'tvdb.com',
)
_TMDB_POSTER_PATH_RE = re.compile(r'^/t/p/(?:original|w\d+)/[A-Za-z0-9_.-]+\.(?:jpg|jpeg|png|webp)$', re.I)
_BARE_POSTER_PATH_RE = re.compile(r'^/[A-Za-z0-9_.-]+\.(?:jpg|jpeg|png|webp)$', re.I)


def normalize_poster_url(raw):
    """Validate and normalize a public poster URL to Neo's native w500 cache key."""
    text = str(raw or '').strip()
    if not text:
        return ''
    if _BARE_POSTER_PATH_RE.fullmatch(text):
        return 'https://image.tmdb.org/t/p/w500' + text
    parts = urlsplit(text)
    if parts.scheme != 'https' or not parts.hostname or parts.query or parts.fragment or parts.username or parts.password:
        return ''
    host = parts.hostname.lower()
    path = parts.path or ''
    host_ok = any(host == h or host.endswith('.' + h) for h in _POSTER_HOST_SUFFIXES)
    tmdb_mirror_ok = bool(_TMDB_POSTER_PATH_RE.fullmatch(path))
    if not (host_ok or tmdb_mirror_ok):
        return ''
    if not re.search(r'\.(?:jpg|jpeg|png|webp)$', path, re.I):
        return ''
    return re.sub(r'/t/p/original/', '/t/p/w500/', text, flags=re.I)


def _poster_src(raw):
    text = str(raw or '').strip()
    if not text:
        return ''
    if text.startswith('data:image/'):
        return text
    if text.startswith('/api/v1/system/') and 'http://' not in text.lower() and 'https://' not in text.lower():
        return text
    norm = normalize_poster_url(text)
    if not norm:
        return ''
    host = (urlsplit(norm).hostname or '').lower()
    proxy_flag = '0' if host.endswith('doubanio.com') else '1'
    return f'/api/v1/system/img/{proxy_flag}?imgurl=' + quote(norm, safe='') + '&cache=true'


def _poster_node(raw_poster, *, width=48, height=70):
    src = _poster_src(raw_poster)
    if not src:
        return None
    return _node('div', props={
        'style': {
            'width': f'{width}px',
            'height': f'{height}px',
            'flexShrink': 0,
            'borderRadius': '6px',
            'overflow': 'hidden',
            'border': '1px solid var(--mp-border-card)',
            'background': 'rgba(var(--v-theme-on-surface), 0.06)',
        },
    }, content=[
        _node('VImg', props={
            'src': src,
            'width': width,
            'height': height,
            'cover': True,
        }),
    ])


def _site_icon_node(icon_src, *, size=20, fallback_icon='mdi-rss', fallback_color=None):
    if isinstance(icon_src, str) and icon_src.startswith('data:image/'):
        return _node('VAvatar', props={
            'size': size,
            'rounded': 'sm',
            'style': {
                'flexShrink': 0,
                'background': 'rgba(255, 255, 255, 0.92)',
                'padding': '2px',
            },
        }, content=[
            _node('VImg', props={'src': icon_src, 'cover': False}),
        ])
    icon_props = {'icon': fallback_icon, 'size': min(18, size)}
    if fallback_color:
        icon_props['color'] = fallback_color
    return _node('VIcon', props=icon_props)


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
            _node('VCardTitle', props={'class': 'd-flex align-center justify-space-between py-3 px-4'}, content=[
                _heading('运行设置', 'mdi-tune', color='primary'),
                _node('VChip', text='v0.3.9', props={'size': 'x-small', 'variant': 'tonal'}),
            ]),
            _node('VDivider'),
            _node('VCardText', props={'class': 'px-4 py-3'}, content=[
                _row([
                    _field('enabled', '启用插件', '开启后按轮询计划检查所有已启用 RSS，并对同集/同季做下载前择优。', component='VSwitch'),
                    _field('dry_run', '仅观察模式', '只聚合择优并展示结果与淘汰明细，不提交下载器；适合新规则上线前验货。', component='VSwitch'),
                ], classes='my-0'),
                _node('VAlert', props={
                    'type': 'info',
                    'variant': 'tonal',
                    'density': 'compact',
                    'rounded': 'lg',
                    'class': 'mt-3 text-caption',
                }, text='新增或修改 RSS 地址后，首轮仅建存量基线不补历史；择优仅比较等待窗口内新入池候选，不回查历史旧种。'),
            ]),
        ]),
        _node('div', props={'class': 'd-flex align-center justify-space-between mb-2 mt-4'}, content=[
            _heading('RSS 来源', 'mdi-rss', color='primary'),
            _text('启停仅由插件内开关控制（关闭 Neo 站点不会停用对应 RSS）', 'text-caption text-medium-emphasis'),
        ]),
    ]
    if at_capacity:
        nodes.append(_text('最多 30 条 RSS；清空已有地址后保存，可释放位置。',
                           'text-caption text-medium-emphasis mb-2'))

    policy_labels = {p['value']: p['title'].split(' · ')[0] for p in POLICIES}
    site_items = [{'title': s['title'], 'value': s['value']} for s in (sites or [])]
    add_panels = []
    for i in range(count):
        prefix = f'feed_{i}_'
        for key, value in {
            'url': '', 'site': None, 'enabled': True, 'name': '',
            'policy': 'auto', 'tags': '', 'rules': [],
        }.items():
            defaults.setdefault(prefix + key, deepcopy(value))
        empty = not str(defaults[prefix + 'url'] or '').strip()
        site_row = next(
            (s for s in sites or [] if str(s.get('value')) == str(defaults[prefix + 'site'])),
            None,
        )
        site_name = str(site_row['title']) if site_row else ''
        site_icon = str(site_row.get('icon') or '') if site_row else ''
        title = '添加 RSS' if empty else (defaults[prefix + 'name'] or site_name or f'RSS {i + 1}')
        common_fields = [
            _field(prefix + 'name', '显示名称', '可选；用于卡片与日志识别。',
                   **{'prepend-inner-icon': 'mdi-label-outline'}),
            _field(prefix + 'url', 'RSS 地址', '含私密密钥，请勿截图或分享；支持带 [副标题] 的链接。',
                   component='VTextarea', rows=2, autoGrow=True,
                   **{'prepend-inner-icon': 'mdi-link-variant'}),
            _field(prefix + 'site', '站点', '选择已在 Neo 配置好的对应站点。',
                   component='VSelect', items=deepcopy(site_items),
                   **{'prepend-inner-icon': 'mdi-web'}),
            _field(prefix + 'policy', '优选策略', '综合源选「自动分类」，单品类源可固定策略。',
                   component='VSelect', items=deepcopy(POLICIES),
                   **{'prepend-inner-icon': 'mdi-auto-fix'}),
            _field(prefix + 'tags', '来源标签', '可选；区分不同站点任务（如 AUD、HH），留空沿用全局默认标签。',
                   **{'prepend-inner-icon': 'mdi-tag-outline'}),
            _field(prefix + 'rules', '附加规则组', '可选；留空沿用 Neo 分类规则组。',
                   component='VSelect', items=deepcopy(rule_groups or []),
                   multiple=True, chips=True, closableChips=True,
                   **{'prepend-inner-icon': 'mdi-filter-variant'}),
        ]
        if empty:
            add_fields = [_row([_field(prefix + 'enabled', '启用此来源', component='VSwitch'), *common_fields])]
            add_panels.append(_node('VExpansionPanel', props={
                'elevation': 0, 'rounded': 'lg', 'style': dict(SURFACE),
            }, content=[
                _node('VExpansionPanelTitle', content=[
                    _node('div', props={'class': 'd-flex align-center ga-2'}, content=[
                        _node('VIcon', props={'icon': 'mdi-plus-circle-outline', 'size': 18, 'color': 'primary'}),
                        _text(title, 'text-body-2 font-weight-medium'),
                        _text('点击展开新增一条订阅源', 'text-caption text-medium-emphasis'),
                    ]),
                ]),
                _node('VExpansionPanelText', content=add_fields),
            ]))
        else:
            p_badge = policy_labels.get(defaults[prefix + 'policy'], '自动分类')
            f_tags = str(defaults[prefix + 'tags'] or '').strip()
            is_on = bool(defaults[prefix + 'enabled'])
            nodes.append(_surface([
                _node('div', props={'class': 'd-flex align-center justify-space-between flex-wrap ga-2 px-4 py-3'}, content=[
                    _node('div', props={'class': 'd-flex align-center flex-wrap ga-2'}, content=[
                        _site_icon_node(site_icon, size=22, fallback_icon='mdi-rss',
                                        fallback_color='primary' if is_on else None),
                        _text(title, 'text-body-2 font-weight-semibold'),
                        _node('VChip', text=p_badge, props={'size': 'x-small', 'variant': 'tonal'}),
                        *([_node('VChip', text=f_tags, props={
                            'size': 'x-small', 'variant': 'tonal', 'color': 'info',
                        })] if f_tags else []),
                    ]),
                    _node('VSwitch', props={
                        'model': prefix + 'enabled',
                        'color': 'primary',
                        'inset': True,
                        'density': 'compact',
                        'hide-details': True,
                        'style': {'flexShrink': 0},
                    }),
                ]),
                _node('VExpansionPanels', props={'variant': 'accordion', 'elevation': 0}, content=[
                    _node('VExpansionPanel', props={
                        'elevation': 0, 'style': dict(SURFACE),
                    }, content=[
                        _node('VExpansionPanelTitle', props={'class': 'py-2 text-caption text-medium-emphasis'}, content=[
                            _text('展开编辑地址、站点与规则', 'text-caption text-medium-emphasis'),
                        ]),
                        _node('VExpansionPanelText', content=[_row(common_fields)]),
                    ]),
                ]),
            ], 'mb-3'))
    if add_panels:
        nodes.append(_node('VExpansionPanels', props={
            'class': 'mb-4', 'variant': 'accordion', 'elevation': 0,
        }, content=add_panels))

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

    nodes.append(_node('div', props={'class': 'd-flex align-center justify-space-between mb-2 mt-4'}, content=[
        _heading('高级策略与下载', 'mdi-tune-vertical', color='primary'),
        _text('按需展开微调', 'text-caption text-medium-emphasis'),
    ]))
    nodes.append(_node('VExpansionPanels', props={'class': 'mt-1', 'variant': 'accordion', 'elevation': 0}, content=[
        _panel('优选与洗版', [_row([
            _field('source_order', '来源顺序', '日番平台优先级，用 > 分隔（支持 CR / AMZN / NF / LINETV / Baha / Viu）。',
                   **{'prepend-inner-icon': 'mdi-sort-ascending'}),
            _field('allow_season_pack', '接收整季包', '仅接收完结整季包（无分集号）；连载多集包（如第01-03集）由下方「接收多集包」控制。', component='VSwitch'),
            _field('allow_range_pack', '接收多集包', '默认关闭；开启后接收连载期多集范围包（如 E01-E03），多集包与单集分池统计，易重复占位。', component='VSwitch'),
            _field('allow_bluray_upgrade', '整季洗版', '已有整季时，遇更高规格整季（1080p→2160p、SDR→HDR/DV、WEB→BluRay/REMUX）自动洗版。', component='VSwitch'),
            _field('skip_variety_extras', '过滤综艺衍生', '默认开启，跳过超前营业、彩蛋、纯享、花絮等，防止占用正片。', component='VSwitch'),
            _field('max_age_days', '新种时效', '仅过滤早于 N 天的旧种（不回查历史旧高档；0 表示不限）。', type='number', min=0, max=365,
                   **{'prepend-inner-icon': 'mdi-calendar-range'}),
            _field('wait_anime', '日番等待', '单位：分钟；首选源（如 CR）立即提交。', type='number', min=0, max=1440,
                   **{'prepend-inner-icon': 'mdi-timer-outline'}),
            _field('wait_donghua', '国漫等待', '单位：分钟；命中 2160p HDR/DV 满 5 分钟提前提交。', type='number', min=0, max=1440,
                   **{'prepend-inner-icon': 'mdi-timer-outline'}),
            _field('wait_cn', '国产剧等待', '单位：分钟；优酷 HQ+DV / 腾讯 HDR 60FPS / 爱奇艺 DV 立即提交。', type='number', min=0, max=1440,
                   **{'prepend-inner-icon': 'mdi-timer-outline'}),
            _field('wait_series', '剧集等待', '单位：分钟；命中 2160p DV / DV+HDR 立即提交。', type='number', min=0, max=1440,
                   **{'prepend-inner-icon': 'mdi-timer-outline'}),
            _field('wait_pack', '整季等待', '单位：分钟；整季/多集包同批择优窗口。', type='number', min=0, max=1440,
                   **{'prepend-inner-icon': 'mdi-timer-outline'}),
        ])], icon='mdi-tune-variant', subtitle='来源顺序 · 等待窗口 · 洗版开关'),
        _panel('轮询与下载', [_row([
            _field('cron', '轮询计划', 'Cron 表达式，默认每 5 分钟（最低间隔 2 分钟）。',
                   **{'prepend-inner-icon': 'mdi-calendar-clock'}),
            _field('downloader', '下载器', '填写 Neo 已配置的下载器名称；留空使用默认下载器。',
                   **{'prepend-inner-icon': 'mdi-download-outline'}),
            _field('tags', '默认任务标签', '来源未单独设置标签时使用的兜底标签。',
                   **{'prepend-inner-icon': 'mdi-tag-outline'}),
            _field('pack_tags', '整季附加标签', '可选；整季/洗版包自动追加的标签（与来源标签自动合并）。',
                   **{'prepend-inner-icon': 'mdi-tag-plus-outline'}),
            _field('allow_subdomains', '允许子域', '允许 RSS 与站点使用同根域子域名（如 rss. / dl.）。', component='VSwitch'),
            _field('follow_proxy', '跟随代理', '拉取 RSS 时使用 Neo 或环境配置的代理。', component='VSwitch'),
        ])], icon='mdi-download-network-outline', subtitle='Cron · 下载器 · 标签与代理'),
        _panel('分类下载路径', [
            _text('可选；留空沿用 Neo 配置。路径变更不会移动已有任务。',
                  'text-caption text-medium-emphasis mb-2'),
            _row([_field(key, label, **{'prepend-inner-icon': 'mdi-folder-outline'}) for key, label in paths]),
        ], icon='mdi-folder-multiple-outline', subtitle='9 个分类目录（留空沿用 Neo）'),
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
    if re.search(r'(?i)\bHFR\b', name):
        specs.append('HFR')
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
            r'(?i)(?:HDR10\+?|DOVI|EDR|HFR|AV1|DDP?A?[\d .]*|AAC[\d .]*|DTS(?:-?HD)?|TRUEHD|ATMOS|FLAC[\d .]*|'
            r'OPUS[\d .]*|(?:4320|2160|1080|720|480)[pi]|[xh][ .]?26[45]|(?:60|50)FPS|10BIT|2AUDIO(?:S)?)',
            group,
        )
    ):
        group = ''
    if group:
        specs.append(group)
    return specs, source_name


def _spec_chips(name):
    specs, source = _resource_parts(name)
    # Identify whether the trailing spec is a release group (not a known technical badge)
    known_tech = _PRIMARY_SPECS | _HIGHLIGHT_SPECS | _AUDIO_SPECS | {'1080p', '1080i', '720p', '480p'}
    chips = [
        _spec_chip(s, is_group=(idx == len(specs) - 1 and s not in known_tech))
        for idx, s in enumerate(specs)
    ]
    return chips, source


def _format_display_date(raw):
    text = str(raw or '').strip()
    if not text:
        return ''
    if 'T' in text:
        text = text.replace('T', ' ')
        if len(text) == 19 and text.endswith(':00'):
            text = text[:16]
    return text


def _download_card(row, sites):
    name = str(row.get('resource_name') or row.get('version') or '')
    chips, source = _spec_chips(name)
    episode = str(row.get('season') or '') + str(row.get('episode') or '')
    site_row = next(
        (
            s for s in sites or []
            if (row.get('site_id') is not None and str(s.get('value')) == str(row.get('site_id')))
            or (row.get('site') and str(s.get('title')) == str(row.get('site')))
            or (row.get('site_name') and str(s.get('title')) == str(row.get('site_name')))
        ),
        None,
    )
    site = row.get('site_name') or row.get('site') or (site_row.get('title', '') if site_row else '')
    site_icon = str(site_row.get('icon') or '') if site_row else ''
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
        title_children.append(_node('VChip', text='蓝光洗版', props={
            'size': 'small', 'variant': 'tonal', 'color': 'warning',
        }))
    if source:
        title_children.append(_node('div', props={'class': 'd-flex align-center ga-1 text-body-2 text-medium-emphasis'}, content=[
            _page_icon('mdi-play-circle-outline', size=15),
            _text('来源 · ' + source, 'text-body-2 text-medium-emphasis', tag='span'),
        ]))

    poster_node = _poster_node(row.get('poster'), width=48, height=70)
    left_body = _node('div', props={'style': {'flex': '1 1 240px', 'minWidth': '0'}}, content=[
        _node('VCardTitle', props={'class': 'd-flex align-center flex-wrap ga-2 px-0 pt-0 pb-0 mb-2'},
              content=title_children),
        _node('div', props={'class': 'rssselect-specs d-flex flex-wrap ga-2'}, content=chips),
    ])
    left_zone = (
        _node('div', props={
            'class': 'd-flex align-start ga-3',
            'style': {'flex': '1 1 320px', 'minWidth': '0'},
        }, content=[poster_node, left_body])
        if poster_node is not None
        else left_body
    )

    size_text = str(row.get('size_text') or '').strip()
    competing = int(row.get('competing') or 0)
    date_text = _format_display_date(row.get('date'))

    right_top = []
    if size_text:
        right_top.append(_text(size_text, 'font-weight-semibold', tag='span', style={'fontSize': '14px'}))
    if competing > 1:
        right_top.append(_node('VChip', text=f'{competing} 版择一', props={
            'size': 'x-small', 'variant': 'tonal', 'color': 'success',
        }))
    right_top.append(_text(status, 'text-caption', tag='span', style=SUBTLE_READABLE))

    right_bottom_parts = [x for x in (site, date_text) if x]
    right_bottom = []
    if site_icon:
        right_bottom.append(_site_icon_node(site_icon, size=18))
    if right_bottom_parts:
        right_bottom.append(_text(' · '.join(str(x) for x in right_bottom_parts),
                                  'text-caption', tag='span', style=SUBTLE_READABLE))

    right_zone = _node('div', props={
        'class': 'd-flex flex-column align-end ga-1',
        'style': {'flex': '0 1 auto', 'marginLeft': 'auto', 'textAlign': 'right'},
    }, content=[
        _node('div', props={'class': 'd-flex align-center justify-end flex-wrap ga-2'}, content=right_top),
        *([_node('div', props={'class': 'd-flex align-center justify-end flex-wrap ga-2'}, content=right_bottom)]
          if right_bottom else []),
    ])

    card_children = [
        _node('div', props={'class': 'd-flex align-start justify-space-between flex-wrap ga-3 mb-2'}, content=[
            left_zone,
            right_zone,
        ]),
        _node('details', props={'class': 'mt-2', 'style': dict(DETAILS_STYLE)}, content=[
            _text('完整资源名', 'text-caption', 'summary', style={'cursor': 'pointer', **SUBTLE_READABLE}),
            _text(name, 'mt-2', style=MONO),
        ]),
    ]
    losers = row.get('losers') or []
    if losers:
        card_children.append(_node('details', props={'class': 'mt-2', 'style': dict(DETAILS_STYLE)}, content=[
            _text(f'同池淘汰候选 · {len(losers)} 条', 'text-caption', 'summary',
                  style={'cursor': 'pointer', **SUBTLE_READABLE}),
            *[
                _text(
                    ' · '.join(str(x) for x in [l.get('site'), l.get('size_text'), l.get('resource_name')] if x),
                    'mt-1',
                    style=MONO,
                )
                for l in losers
            ],
        ]))
    return _surface(card_children, 'rssselect-download-card py-3 px-4 mb-3')


def _waiting_row(row):
    name = str(row.get('resource_name') or '')
    chips, source = _spec_chips(name) if name else ([], '')
    episode = str(row.get('episode') or '')
    title_children = [
        _node('h3', text=row.get('title') or '待识别作品', props={
            'class': 'ma-0', 'style': {'fontSize': '15px', 'fontWeight': 600, **WRAP},
        }),
    ]
    if episode:
        title_children.append(_node('VChip', text=episode, props={'size': 'small', 'variant': 'tonal'}))
    if int(row.get('competing') or 0) > 1:
        title_children.append(_node('VChip', text=f"{int(row['competing'])} 版PK", props={
            'size': 'small', 'variant': 'tonal', 'color': 'info',
        }))

    poster_node = _poster_node(row.get('poster'), width=42, height=60)
    left_body = _node('div', props={'style': {'flex': '1 1 220px', 'minWidth': '0'}}, content=[
        _node('div', props={'class': 'd-flex align-center flex-wrap ga-2 mb-1'}, content=title_children),
        *([_node('div', props={'class': 'rssselect-specs d-flex flex-wrap ga-2 mt-1'}, content=chips)] if chips else []),
    ])
    left_zone = (
        _node('div', props={
            'class': 'd-flex align-start ga-3',
            'style': {'flex': '1 1 300px', 'minWidth': '0'},
        }, content=[poster_node, left_body])
        if poster_node is not None
        else left_body
    )

    sub_info = ' · '.join(str(x) for x in [
        ('当前领先：' + source) if source else '',
        row.get('size_text'),
        row.get('feed'),
    ] if x)
    right_zone = _node('div', props={
        'class': 'd-flex flex-column align-end ga-1',
        'style': {'flex': '0 1 auto', 'marginLeft': 'auto', 'textAlign': 'right'},
    }, content=[
        _node('div', props={'class': 'd-flex align-center justify-end ga-1'}, content=[
            _page_icon('mdi-timer-sand', size=15, color='info'),
            _text(row.get('remaining') or '等待下轮检查', 'text-body-2 font-weight-medium', tag='span'),
        ]),
        *([_text(sub_info, 'text-caption', style=SUBTLE_READABLE)] if sub_info else []),
    ])

    children = [
        _node('div', props={'class': 'd-flex align-start justify-space-between flex-wrap ga-3'}, content=[
            left_zone,
            right_zone,
        ]),
    ]

    cands = row.get('candidates') or []
    if len(cands) > 1:
        children.append(_node('details', props={'class': 'mt-2', 'style': dict(DETAILS_STYLE)}, content=[
            _text(f'查看候选池 · {len(cands)} 条', 'text-caption', 'summary',
                  style={'cursor': 'pointer', **SUBTLE_READABLE}),
            *[
                _text(
                    f'{idx}. ' + ' · '.join(str(x) for x in [c.get('size_text'), c.get('resource_name')] if x),
                    'mt-1',
                    style=MONO,
                )
                for idx, c in enumerate(cands, 1)
            ],
        ]))
    return _node('div', props={'class': 'py-3 px-4'}, content=children)


def _waiting_section(waiting):
    body = []
    for idx, row in enumerate(waiting):
        if idx > 0:
            body.append(_node('VDivider'))
        body.append(_waiting_row(row))
    body_style = {'maxHeight': '440px', 'overflowY': 'auto', 'overflowX': 'hidden'} if len(waiting) > 4 else {}
    return _surface([
        _node('VCardTitle', props={'class': 'd-flex align-center justify-space-between flex-wrap ga-2 py-3 px-4'}, content=[
            _heading('等待择优', 'mdi-clock-outline', color='info', page_mode=True),
            _node('VChip', text=f'进行中 · {len(waiting)} 条', props={
                'size': 'small', 'variant': 'tonal', 'color': 'info',
            }),
        ]),
        _node('VDivider'),
        _node('div', props={'style': body_style} if body_style else {}, content=body),
    ], 'mb-4')


def _diagnostic_list(records):
    rows = []
    status_labels = {
        'submitted': ('已提交', 'success'),
        'existing': ('库中已有', None),
        'pending': ('等待择优', 'info'),
        'unknown': ('结果待确认', 'warning'),
        'claimed': ('正在核验', 'info'),
        'failed': ('待重试', 'error'),
    }
    for idx, row in enumerate(records):
        if idx > 0:
            rows.append(_node('VDivider'))
        reason = row.get('reason')
        st_label, st_color = status_labels.get(row.get('status'), ('已处理', None))
        meta = ' · '.join(str(x) for x in [row.get('episode'), row.get('feed'), row.get('work_key')] if x)
        top = [
            _text(row.get('title') or '待识别作品', 'text-body-2 font-weight-semibold', tag='span'),
        ]
        if not reason:
            top.append(_node('VChip', text=st_label, props={
                'size': 'x-small',
                'variant': 'tonal',
                **({'color': st_color} if st_color else {}),
            }))
        item_children = [
            _node('div', props={'class': 'd-flex align-center justify-space-between flex-wrap ga-2'}, content=top),
        ]
        if meta:
            item_children.append(_text(meta, 'text-caption mt-1', style=SUBTLE_READABLE))
        if reason:
            item_children.append(_text(reason, 'text-caption mt-1', style=SUBTLE_READABLE))
        elif row.get('resource_name'):
            item_children.append(_text(row['resource_name'], 'mt-1', style=MONO))
        rows.append(_node('div', props={'class': 'py-2 px-1'}, content=item_children))
    return _node('div', props={
        'style': {'maxHeight': '460px', 'overflowY': 'auto', 'overflowX': 'hidden', 'paddingRight': '4px'},
    }, content=rows)


def _spec_stats(rows):
    total = len(rows)
    if total == 0:
        return None
    n_4k = n_dv = n_hdr = n_dvhdr = n_high = n_1080 = n_pack = n_pk = saved = 0
    for row in rows:
        name = str(row.get('resource_name') or row.get('version') or '')
        specs, _ = _resource_parts(name)
        sset = set(specs)
        if '2160p' in sset or '4320p' in sset:
            n_4k += 1
        elif '1080p' in sset:
            n_1080 += 1
        has_dv = 'DV' in sset
        has_hdr = bool(sset & {'HDR', 'HDR10', 'HDR10+', 'HLG'})
        if has_dv:
            n_dv += 1
        if has_hdr:
            n_hdr += 1
        if has_dv or has_hdr:
            n_dvhdr += 1
        if sset & {'HQ', 'EDR', '60FPS', '50FPS', 'HFR'}:
            n_high += 1
        if row.get('scope_type') in ('season', 'range') or row.get('is_upgrade') or (sset & {'REMUX', 'BluRay'}):
            n_pack += 1
        comp = int(row.get('competing') or 1)
        if comp > 1:
            n_pk += 1
            saved += comp - 1
    pct = lambda n: round(n * 100.0 / total, 1)
    return {
        'total': total,
        'n_4k': n_4k, 'p_4k': pct(n_4k),
        'n_dv': n_dv, 'n_hdr': n_hdr, 'n_dvhdr': n_dvhdr, 'p_dvhdr': pct(n_dvhdr),
        'n_high': n_high, 'p_high': pct(n_high),
        'n_1080': n_1080, 'n_pack': n_pack,
        'n_pk': n_pk, 'saved': saved,
    }


def _spec_stats_card(rows):
    st = _spec_stats(rows)
    if not st:
        return None
    metrics = [
        ('2160p 命中率', f"{st['p_4k']:.1f}%", f"{st['n_4k']} / {st['total']} 条", st['p_4k'], 'primary'),
        ('DV / HDR 命中', f"{st['p_dvhdr']:.1f}%", f"DV {st['n_dv']} · HDR {st['n_hdr']}", st['p_dvhdr'], 'warning'),
        ('高码 / 高帧率', f"{st['p_high']:.1f}%", f"{st['n_high']} / {st['total']} 条", st['p_high'], 'info'),
        ('多版择优拦截', f"省 {st['saved']} 版", f"{st['n_pk']} 次多版 PK", min(100.0, st['n_pk'] * 100.0 / st['total']), 'success'),
    ]
    cols = []
    for title, value, detail, progress, color in metrics:
        cols.append(_node('VCol', props={'cols': 6, 'md': 3, 'class': 'py-2'}, content=[
            _text(title, 'text-caption', style=SUBTLE_READABLE),
            _text(value, 'font-weight-bold mt-1', style={'fontSize': '18px', 'lineHeight': '1.2'}),
            _node('VProgressLinear', props={
                'model-value': progress,
                'color': color,
                'height': 6,
                'rounded': True,
                'class': 'my-2',
            }),
            _text(detail, 'text-caption', style=SUBTLE_READABLE),
        ]))
    return _surface([
        _node('VCardTitle', props={'class': 'd-flex align-center justify-space-between py-3 px-4'}, content=[
            _heading('画质规格统计', 'mdi-chart-bar', color='primary', page_mode=True),
            _text(f"基于已载入 {st['total']} 条提交", 'text-caption', style=SUBTLE_READABLE),
        ]),
        _node('VDivider'),
        _node('VCardText', props={'class': 'px-4 py-2'}, content=[_row(cols, classes='my-0')]),
    ], 'mb-4')


def _matches_filter(row, spec_key, site_filter, sites, title_filter=''):
    name = str(row.get('resource_name') or row.get('version') or '')
    specs, _ = _resource_parts(name)
    sset = set(specs)
    if title_filter and str(row.get('title') or '').strip() != title_filter:
        return False
    if site_filter:
        row_site = row.get('site_name') or row.get('site') or next(
            (s.get('title', '') for s in sites or [] if str(s.get('value')) == str(row.get('site_id'))),
            '',
        )
        if str(row_site) != site_filter:
            return False
    if spec_key == '2160p':
        return '2160p' in sset or '4320p' in sset
    if spec_key == 'dvhdr':
        return bool(sset & {'DV', 'HDR', 'HDR10', 'HDR10+', 'HLG'})
    if spec_key == 'high':
        return bool(sset & {'HQ', 'EDR', '60FPS', '50FPS', 'HFR'})
    if spec_key == 'pk':
        return int(row.get('competing') or 1) > 1
    if spec_key == '1080p':
        return '1080p' in sset and '2160p' not in sset
    if spec_key == 'pack':
        return row.get('scope_type') in ('season', 'range') or bool(row.get('is_upgrade')) or bool(sset & {'REMUX', 'BluRay'})
    return True


def _filter_params(spec, site, title, expand):
    return {
        'spec': spec or 'all',
        'site': site or 'all',
        'title': title or 'all',
        'expand': '1' if expand else '0',
    }


def _filter_bar(downloads, active_filter, sites):
    cur_spec = str((active_filter or {}).get('spec') or 'all')
    cur_site = str((active_filter or {}).get('site') or '')
    cur_title = str((active_filter or {}).get('title') or '')
    cur_expand = bool((active_filter or {}).get('expand', False))

    spec_options = [
        ('all', '全部'),
        ('2160p', '2160p'),
        ('dvhdr', 'DV / HDR'),
        ('high', '高码 / 60FPS'),
        ('pk', '多版PK'),
        ('1080p', '1080p'),
    ]
    if any(_matches_filter(r, 'pack', '', sites) for r in downloads):
        spec_options.append(('pack', '整季 / 蓝光'))

    spec_chips = [
        _text('规格', 'text-caption font-weight-medium', tag='span',
              style={'minWidth': '32px', **SUBTLE_READABLE}),
    ]
    for key, label in spec_options:
        active = cur_spec == key and not cur_title
        spec_chips.append(_node('VChip', text=label, props={
            'size': 'small',
            'variant': 'flat' if active else 'tonal',
            **({'color': 'primary'} if active else {}),
            'style': {'cursor': 'pointer'},
        }, events={
            'click': {
                'api': 'plugin/RssSelect/filter',
                'method': 'get',
                'params': _filter_params(key, cur_site, '' if key == 'all' else cur_title, cur_expand),
            },
        }))

    row1_children = [
        _node('div', props={'class': 'd-flex align-center flex-wrap ga-2'}, content=spec_chips),
    ]
    if len(downloads) > 8:
        row1_children.append(_node('VChip', text='恢复折叠' if cur_expand else f'展开全部 ({len(downloads)})', props={
            'size': 'small',
            'variant': 'flat' if cur_expand else 'outlined',
            **({'color': 'primary'} if cur_expand else {}),
            'style': {'cursor': 'pointer', 'whiteSpace': 'nowrap', 'flexShrink': 0},
        }, events={
            'click': {
                'api': 'plugin/RssSelect/filter',
                'method': 'get',
                'params': _filter_params(cur_spec, cur_site, cur_title, not cur_expand),
            },
        }))

    rows = [
        _node('div', props={'class': 'd-flex align-center justify-space-between flex-wrap ga-2'}, content=row1_children),
    ]

    site_names = []
    for r in downloads:
        sn = r.get('site_name') or r.get('site') or next(
            (s.get('title', '') for s in sites or [] if str(s.get('value')) == str(r.get('site_id'))),
            '',
        )
        if sn and sn not in site_names:
            site_names.append(str(sn))

    if len(site_names) > 1 or cur_title:
        row2_chips = []
        if len(site_names) > 1:
            row2_chips.append(_text('站点', 'text-caption font-weight-medium', tag='span',
                                    style={'minWidth': '32px', **SUBTLE_READABLE}))
            for s_key, s_label in [('', '全部站点'), *[(s, s) for s in site_names]]:
                active = cur_site == s_key
                row2_chips.append(_node('VChip', text=s_label, props={
                    'size': 'small',
                    'variant': 'flat' if active else 'tonal',
                    **({'color': 'info'} if active else {}),
                    'style': {'cursor': 'pointer'},
                }, events={
                    'click': {
                        'api': 'plugin/RssSelect/filter',
                        'method': 'get',
                        'params': _filter_params(cur_spec, s_key, cur_title, cur_expand),
                    },
                }))
        if cur_title:
            row2_chips.append(_node('VChip', text=f'作品：{cur_title} ×', props={
                'size': 'small',
                'variant': 'flat',
                'color': 'warning',
                'style': {'cursor': 'pointer'},
            }, events={
                'click': {
                    'api': 'plugin/RssSelect/filter',
                    'method': 'get',
                    'params': _filter_params(cur_spec, cur_site, '', cur_expand),
                },
            }))
        rows.append(_node('div', props={'class': 'd-flex align-center flex-wrap ga-2 mt-2'}, content=row2_chips))

    title_counts = {}
    for r in downloads:
        t = str(r.get('title') or '').strip()
        if t:
            title_counts[t] = title_counts.get(t, 0) + 1

    if len(title_counts) > 1:
        sorted_titles = sorted(title_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:40]
        def _short_title(name, cnt):
            shown = (name[:22] + '…') if len(name) > 23 else name
            return f'{shown} ({cnt})' if cnt > 1 else shown

        title_chips = [
            _node('VChip', text='全部作品', props={
                'size': 'small',
                'variant': 'flat' if not cur_title else 'tonal',
                **({'color': 'primary'} if not cur_title else {}),
                'style': {'cursor': 'pointer', 'maxWidth': '100%'},
            }, events={
                'click': {
                    'api': 'plugin/RssSelect/filter',
                    'method': 'get',
                    'params': _filter_params(cur_spec, cur_site, '', cur_expand),
                },
            }),
            *[
                _node('VChip', text=_short_title(t, cnt), props={
                    'size': 'small',
                    'variant': 'flat' if cur_title == t else 'tonal',
                    **({'color': 'warning'} if cur_title == t else {}),
                    'style': {'cursor': 'pointer', 'maxWidth': '100%', 'overflow': 'hidden'},
                }, events={
                    'click': {
                        'api': 'plugin/RssSelect/filter',
                        'method': 'get',
                        'params': _filter_params(cur_spec, cur_site, t, cur_expand),
                    },
                })
                for t, cnt in sorted_titles
            ],
        ]
        summary_text = (
            f'按作品筛选 · 最近 {len(downloads)} 条含 {len(title_counts)} 部'
            + (f'（显示前 {len(sorted_titles)} 部，其余可点「展开全部」用 Ctrl+F 搜索）'
               if len(title_counts) > len(sorted_titles)
               else '（点选即过滤，或点「展开全部」配合 Ctrl+F 搜索）')
        )
        rows.append(_node('VDivider', props={'class': 'my-2'}))
        rows.append(_node('details', props={'style': {'paddingTop': '2px'}}, content=[
            _text(
                summary_text,
                'text-caption',
                'summary',
                style={'cursor': 'pointer', 'lineHeight': '1.6', **SUBTLE_READABLE},
            ),
            _node('div', props={
                'class': 'd-flex align-center flex-wrap ga-2 mt-2',
                'style': {'maxHeight': '144px', 'overflowY': 'auto', 'overflowX': 'hidden', 'paddingRight': '4px'},
            }, content=title_chips),
        ]))
    return _surface(rows, 'py-3 px-4 mb-3')


def make_page(snapshot, config, sites):
    """Build read-only cards from an allowlisted snapshot; no config URLs shown."""
    snapshot = snapshot or {}
    totals = snapshot.get('totals') or {}
    cfg = config or {}
    is_enabled = bool(cfg.get('enabled'))
    header_items = [
        _heading('运行状态', 'mdi-rss', color='primary', page_mode=True),
        _node('VChip', text='已启用' if is_enabled else '已停用', props={
            'size': 'small',
            'variant': 'tonal',
            **({'color': 'success'} if is_enabled else {}),
        }),
    ]
    if cfg.get('dry_run'):
        header_items.append(_node('VChip', text='仅观察模式', props={
            'size': 'small', 'variant': 'tonal', 'color': 'warning',
        }))
    nodes = [_node('div', props={'class': 'd-flex align-center flex-wrap ga-2 mb-3'}, content=header_items)]

    stats = []
    for key, label, icon, color in [
        ('feeds_enabled', '启用 RSS', 'mdi-rss', 'primary'),
        ('downloads', '提交记录', 'mdi-tray-arrow-down', 'success'),
        ('pending', '等待择优', 'mdi-clock-outline', 'info'),
        ('attention', '待核验', 'mdi-alert-circle-outline', 'warning'),
    ]:
        if key in totals:
            stats.append(_node('VCol', props={'cols': 6, 'md': 3, 'class': 'py-1'}, content=[
                _surface([_node('VCardText', props={'class': 'pa-3'}, content=[
                    _node('div', props={'class': 'd-flex align-center ga-2 mb-2 text-medium-emphasis'}, content=[
                        _page_icon(icon, size=18, color=color),
                        _text(label, 'text-caption'),
                    ]),
                    _text(totals[key], 'font-weight-bold', style={'fontSize': '22px', 'lineHeight': '1.2'}),
                ])], 'h-100'),
            ]))
    if stats:
        nodes.append(_row(stats, classes='mb-3'))

    downloads = snapshot.get('downloads') or []
    observed = snapshot.get('observed') or []
    stats_source = downloads if downloads else observed
    spec_card = _spec_stats_card(stats_source)
    if spec_card is not None:
        nodes.append(spec_card)

    waiting = snapshot.get('waiting') or []
    if waiting:
        nodes.append(_waiting_section(waiting))

    if observed:
        nodes.extend([
            _node('div', props={'class': 'mt-4 mb-1'}, content=[
                _heading('观察命中', 'mdi-eye-outline', color='warning', page_mode=True),
            ]),
            _text('仅观察模式：以下为窗口期胜出版本与同池淘汰对比，未提交下载器。',
                  'text-caption mb-3', style=SUBTLE_READABLE),
        ])
        nodes.extend(_download_card(r, sites) for r in observed[:8])

    active_filter = snapshot.get('active_filter') or {}
    cur_spec = str(active_filter.get('spec') or 'all')
    cur_site = str(active_filter.get('site') or '')
    cur_title = str(active_filter.get('title') or '')
    cur_expand = bool(active_filter.get('expand', False))
    has_active_filter = cur_spec != 'all' or bool(cur_site) or bool(cur_title)
    filtered_downloads = (
        [r for r in downloads if _matches_filter(r, cur_spec, cur_site, sites, cur_title)]
        if has_active_filter
        else downloads
    )

    nodes.extend([
        _node('div', props={'class': 'd-flex align-center justify-space-between flex-wrap ga-2 mt-4 mb-1'}, content=[
            _heading('最近提交', 'mdi-tray-arrow-down', color='success', page_mode=True),
            *([_text(f'筛选命中 {len(filtered_downloads)} / {len(downloads)} 条',
                     'text-caption', style=SUBTLE_READABLE)] if has_active_filter and downloads else []),
        ]),
        _text('仅表示已提交下载（只比较等待窗口内新入池候选，不回查历史旧种，窗口外晚到不追洗单集）。',
              'text-caption mb-3', style=SUBTLE_READABLE),
    ])
    if downloads:
        nodes.append(_filter_bar(downloads, active_filter, sites))
    visible_limit = len(filtered_downloads) if cur_expand else 8
    nodes.extend(_download_card(r, sites) for r in filtered_downloads[:visible_limit])
    if not downloads:
        nodes.append(_surface([_node('VCardText', props={
            'class': 'd-flex align-center justify-center ga-2 py-6 text-medium-emphasis',
        }, content=[
            _page_icon('mdi-inbox-outline', size=22),
            _text('暂无提交记录', 'text-body-2'),
        ])]))
    elif not filtered_downloads:
        nodes.append(_surface([_node('VCardText', props={
            'class': 'd-flex align-center justify-center ga-2 py-5 text-medium-emphasis',
        }, content=[
            _page_icon('mdi-filter-off-outline', size=20),
            _text('当前筛选条件下暂无匹配记录，点击「全部」重置。', 'text-body-2'),
        ])]))
    collapsible_panels = []
    if not cur_expand and len(filtered_downloads) > 8:
        earlier = filtered_downloads[8:]
        collapsible_panels.append(_panel(
            f'更早提交记录 · 其余 {len(earlier)} 条',
            [
                _node('div', props={
                    'style': {'maxHeight': '560px', 'overflowY': 'auto', 'overflowX': 'hidden', 'paddingRight': '4px'},
                }, content=[_download_card(r, sites) for r in earlier]),
            ],
        ))

    for key, heading in [
        ('issues', '暂缓 / 需留意'),
        ('skipped', '近期跳过 / 过滤记录'),
        ('history', '已处理历史'),
    ]:
        records = snapshot.get(key) or []
        if records:
            collapsible_panels.append(_panel(
                heading + ' · 已载入 ' + str(len(records)) + ' 条',
                [_diagnostic_list(records)],
            ))
    if collapsible_panels:
        nodes.append(_node('VExpansionPanels', props={'class': 'mt-4', 'variant': 'accordion', 'elevation': 0},
                           content=collapsible_panels))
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
