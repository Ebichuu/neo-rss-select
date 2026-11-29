# RSS优选订阅 · Neo 原生 UI

`plugins.v2/rssselect/ui.py` 只生成 Neo/Vuetify 动态 schema，插件类由父模块提供，名称为 **RSS优选订阅**、类名 **RssSelect**。不导入 Neo、不访问数据库或网络、不引入 JS、服务或第三方 Python 依赖；与原 `RssSubscribe` 独立。

## 接口与接线

```python
from .ui import make_form, make_page

# 在 RssSelect.get_form 中：
# return make_form(normalized_flat_config, site_items, rule_group_items)

# 在 RssSelect.get_page 中：
# return make_page(snapshot, normalized_flat_config, site_items)
```

- `make_form(config, sites, rule_groups) -> (list[dict], dict)`
- `make_page(snapshot, config, sites) -> list[dict]`
- `sites` 和 `rule_groups`：Neo 原生 `[{"title": "显示名", "value": 7}]` 选项；站点 value 保留原类型，显示名称用 title。
- 参数均不原地修改。UI 补默认值，不替代父模块的配置校验/规范化。父模块负责加载已有值、保存配置、去除空白 RSS、处理首次基线和删除/停用语义。

## 表单字段

平面字段为 `feed_count`、`feed_0_url` / `site` / `enabled` / `name` / `policy` / `rules`，后续索引相同。`rules` 为 Neo 规则组 value 列表；`policy` 为 `auto` / `anime` / `donghua` / `series`。

已有最后一项非空时，追加一张「添加 RSS」空白卡；最后一项已空时复用，避免每次重开增长。保存并重新打开才能继续添加，不渲染虚假新增按钮。无配置时提供一个空槽。达到 30 条时不再追加，并显示容量提示。站点无效时不猜测名称，只显示 RSS 序号；地址仅在配置表单中显示。

0.1.1按实际Neo设置页对齐：主题surface背景、12px圆角、轻边框、无阴影，原生小节标题与分隔线。所有字段在弹窗中统一单列，交给Neo的AppResponsiveInput显示标签与输入行，避免窄弹窗二次分栏挤压。运行开关单独分组，空白「添加 RSS」卡默认折叠；现有模型字段与保存语义不变。

默认值：

| 字段 | 默认 |
| --- | --- |
| `enabled` | `False` |
| `wait_anime` | `30` 分钟 |
| `wait_donghua` | `60` 分钟 |
| `wait_series` | `60` 分钟 |
| `source_order` | `CR > LINETV > Baha` |
| `cron` | `*/5 * * * *` |
| `downloader` | 空：沿用Neo默认下载器 |
| `tags` | `RSSSELECT` |
| `path_*` | 空字符串：沿用 Neo，无机器专属硬编码路径 |

路径控件：`path_anime`、`path_donghua`、`path_cn`、`path_asia`、`path_west`、`path_hk`、`path_variety`、`path_documentary`、`path_animation`。优选/定时/下载器和路径分别在默认折叠的原生 `VExpansionPanels` 中，API schema 中始终存在。

## Snapshot 契约

父模块负责提供**真实数据**；列表按最新优先排序。UI 不从列表长度推断全量统计，不查询任何运行时数据。所有字段可省略；省略统计则不显示该统计，不能用 0 冒充未知值。

```python
snapshot = {
    "totals": {
        "feeds_enabled": 2,
        "downloads": 321,  # 全量提交记录数，不是当前载入数量
        "pending": 12,
        "attention": 1,
    },
    "downloads": [{
        "title": "合成作品",
        "season": "S01",  # 已格式化的文本；也可将完整 S01E02 放在 episode
        "episode": "E02",
        "resource_name": "Synthetic S01E02 2160p CR WEB-DL DV HDR10+ HQ H.265-AnimeS@ADWeb",
        "site_id": 7,  # 用 sites 映射站点名
        "date": "2026-01-01 12:00",
        "status": "submitted",
    }],
    "waiting": [{"title": "合成作品", "episode": "S01E03", "remaining": "12 分钟", "feed": "日番"}],
    "issues": [{"title": "合成作品", "feed": "剧集", "reason": "多集包暂缓"}],
    "history": [{"title": "合成作品", "feed": "日番", "status": "submitted"}],
}
```

兼容字段：下载资源名可用 `version`；站点显示名可用 `site_name` 或 `site`。已知状态包括 `submitted` / `pending` / `claimed` / `unknown` / `failed`；未知状态中性显示「已处理」。原始 payload、URL、API key、未知 snapshot 字段都不直接输出。

## 页面层级与边界

1. 作品标题及季集。
2. 大号、高可读的分辨率 / DV / HDR / HQ / 发布组标签。
3. 来源单独一行，`CR` / `LINETV` / `Baha` **不是发布组**。
4. 中性提交状态；日期与站点放低层级。已提交不代表已下载或已入库。
5. 原生 `<details>` 折叠完整资源名；默认 8 条，更多记录按 8 条一组折叠。

DV 与 HDR 独立判断，DV 不自动产生 HDR；HDR10+ 保留 `+`。发布组仅提取有编码/封装证据的末尾 `-GROUP`，或开头 `[GROUP]`（后接空格），保留 `AnimeS@ADWeb` 原样。来源、音视频规格不得误作发布组；不确定则省略标签，不猜组名。此为资源名称标签，不是实测画质结论。

详情页采用字段白名单，并对展示文本内意外混入的 HTTP / magnet 链接和具名密钥赋值再次脱敏；不输出可点击资源链接，也不输出 config 内容。不能识别无字段名的任意秘密，因此父模块仍须只传入展示字段、不得传入凭据。

仅使用 Vuetify 语义类/tonal/outlined 和继承的主题色，不固定背景、前景色。弹性换行与 `overflowWrap:anywhere` 适应窄屏。使用显式卡片，不使用 Neo 中有空表风险的 `VDataTable headers/items`。

## 验证

```sh
python3 -m unittest discover -s tests -p test_ui.py -v
```

测试仅使用合成数据和 stdlib，覆盖字段短标签/布局/路径控件、明确默认值、空槽复用、标签独立性、发布组原样保留及保守省略、真实统计、8 条折叠、诊断折叠和 URL/密钥脱敏。真实 Neo 浏览器中的浅色/深色与移动端视觉验收仍需父模块完成集成后验证；本模块测试不能代替实际渲染截图。
