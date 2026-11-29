# RSS优选订阅 · MoviePilot Neo

独立插件 **RssSelect**，由 **Ebichuu** 维护；不是 jxxghp 的 `RssSubscribe`，不会覆盖原版插件。

## 核心能力（v0.2.x）

- **多站点聚合择优**：支持同时接入多条 RSS（如 Audiences + HHClub 双站互补），按站点、品类策略、每条独立来源标签与可选 Neo 规则组配置。
- **单集追更 → 整季终版 → 蓝光洗版**：
  - 单集按 `tv:{tmdb_id}:{season}:{episode}` 聚合候选，等待窗口内择一提交；
  - 完结整季包按 `tv:{tmdb_id}:{season}:season` 独立择一收官（保留官组终版字幕/压制修正），默认过滤滚动累计多集区间包（可按需开启）；
  - 已收 `WEB-DL` 整季后，遇更高代际 `BluRay Encode / REMUX` 自动跨代洗版。
- **极致画质 + Dolby Vision P5 打分与提前放行（Early-Stop）**：
  - **日番**：`REMUX > BluRay > WEB-DL`，来源支持 `CR > AMZN > NF > LINETV > Baha > Viu`，首选源零等待；
  - **国产剧**：识别优酷 `HQ`、腾讯 `HDR 60FPS`、爱奇艺/HH `DV / HDR / EDR` 高码，命中顶配立即提交；
  - **国漫**：`2160p DV > 2160p HDR > 2160p 原生高码 > SDRE > 普通 4K > 1080p`；
  - **欧美 / 韩 / 日 / 港台剧 / 综艺**：`REMUX > BluRay > 2160p (DV+HDR > DV > HDR10+ > HDR/HLG > EDR/HQ > SDR) > 1080p`，同档按音轨与文件体积决胜；综艺默认自动过滤超前营业/彩蛋/花絮/加更等非正片衍生碎片。
- **稳健解析与安全边界**：
  - 括号栈平衡拆分 NexusPHP `主标题[副标题]`（兼容嵌套方括号，优先于 HTML 简介）；
  - `<pubDate>` 新种时效过滤（默认 7 天）、确定性拒绝去重与临时暂缓退避重试；
  - 已提交与结果不明状态持久化在私有 SQLite，防止并发与重启重复提交，提供 `/reset` 人工解锁接口；
  - 内置 **仅观察模式（Dry-Run）**，先看真实命中与淘汰明细，确认无误再切正式下载；
  - 新增或变更 RSS 地址首轮只建立存量基线，不补历史；默认停用。

## 界面

使用 MoviePilot Neo 原生 Vuetify 动态组件与明暗自适应主题：

- 设置页默认折叠所有 RSS 来源（隐藏含密钥地址），折叠标题栏直接显示**对应 Neo 站点小图标**、名称、策略、来源标签与启停状态；
- 展示页用语义分层配色突出 **REMUX / BluRay / 2160p / DV / HDR / HQ / EDR / 60FPS / Atmos / FLAC / 制作组**，并实时展示「等待择优」剩余倒计时与候选池 PK 列表。

## 安装与使用

面向 **MoviePilot Neo v2.16.19+ / Python 3.11–3.12**：

1. 在 Neo 插件仓库配置中添加本仓库地址，在插件市场安装 **RSS优选订阅**（`RssSelect`）：
   ```text
   https://github.com/Ebichuu/neo-rss-select
   ```
2. 展开「添加 RSS」填入站点 RSS 地址（推荐在站点端开启 `只包含新种` + `[副标题]`），选择对应 Neo 站点与「来源标签」。
3. 在「运行设置」中先开启 **启用插件** + **仅观察模式** 观察 1~2 天，确认「观察命中」与「等待择优」符合预期后关闭仅观察模式即可正式接管。

## 开发验证

```sh
python3 -m unittest discover -s tests -v
python3 -m compileall -q plugins.v2
```

## 署名与许可证

独立实现，遵循 MoviePilot Neo 公开插件扩展机制。GPL-3.0-or-later，详见 `LICENSE`。
