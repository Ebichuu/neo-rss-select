# RSS Select：独立离线选择核心

`plugins.v2/rssselect/core.py` 只依赖 Python 标准库（Python 3.9+），不导入 Neo、不联网、不解析 RSS、不读取环境凭据，也不迁移任何旧插件/生产状态。此实现由需求和离线测试重新编写，未复制原插件实现。

## 公开 API

```python
Candidate(
    item_id: str,
    tmdb_id: int | None,
    season: int | None,
    episode: int | None,
    tmdb_reliable: bool = False,
    episode_valid: bool = False,
    kind: str = "anime",       # "anime" | "donghua" | "live_action"
    source: str = "",          # 精确规范值 "CR", "LINETV", "Baha"；其他字符串为中性来源
    resolution: int = 0,        # 如 2160、1080；使用数字，不传字符串
    neo_priority: float = 0,   # 数值越大越优先；调用方将 Neo 排序结果转换成此方向
    payload: dict = {},        # JSON 可序列化的私有提交参数，不应传模型实例
)
Candidate.work_key -> str | None
FeedPoll(feed_id: str, items: list[Candidate], ok: bool = True)
Claim(work_key: str, token: str, candidate: Candidate)
Store(path, *, wait_anime=1800, wait_donghua=3600, wait_series=3600,
      source_order=("CR", "LINETV", "Baha"))
Store.is_initialized(feed_id) -> bool
Store.fresh_ids(feed_id, item_ids) -> set[str]
Store.ingest_batch(polls: list[FeedPoll], *, now: float) -> None
Store.claim_ready(*, now: float, active_feeds=None) -> list[Claim]
Store.record_outcome(claim: Claim, outcome: str, *, now: float) -> bool
Store.public_report() -> list[dict]
```

上面联合类型是文档表示法；实现通过 postponed annotations 兼容 Python 3.9。`payload` 的默认值由 `default_factory` 独立创建，不共享可变字典。每次数据库操作单独创建/关闭连接，无需 `close()`。

### 标识与验证：必须明确通过，不猜测

- 只有 `tmdb_reliable is True` 且 `episode_valid is True`，并且 TMDB、季、集都是严格正整数（不接受 bool、数字字符串、0、None）才生成 `tv:{tmdb_id}:{season}:{episode}`。
- `episode_valid` **由调用方对权威季集数据验证后提供**。默认 False；核心不会把文件名判断当成 TMDB 校验。
- `LINETV S03E10` 若不存在必须传 `episode_valid=False`，不能猜测换算成 `CR S01E34`。无效候选既不能创建工作项，也不能替换有效候选。
- 目前只支持单集电视条目；季 0 特别篇、整季、多集包不在此 API 范围内，应由适配器拒绝。未知 `kind` 也不入选。
- 相同 TMDB+规范季集跨 feed 归并；不同季集绝不归并。`item_id` 必须是 feed 内稳定的条目标识，不应每轮生成新 ID。
- 调用方负责使同一 work 的 `kind` 一致；工作项分类以首个合格候选为准。

### 排序与等待

所有等待从合格新条目的持久化 `first_seen` 开始；后续候选、重启不会重置。

| 分类 | 等待 | 排序（在调用方已经筛选为可用的候选中） |
| --- | --- | --- |
| anime | 有 CR 时立即，否则 1800 秒 | CR > LINETV > Baha > 其他中性来源 |
| donghua | 默认3600秒，包括CR；可配置 | 分辨率降序（2160 > 1080），同分辨率先比较Neo规则优先级，再稳定打破平局 |
| live_action | 3600 秒，包括 CR | `neo_priority` 降序，不使用来源顺序覆盖 Neo 优先级 |

中性来源不会被白名单排除；同排序值按 `item_id` 稳定打破平局。调用方负责质量、语言、字幕、资源类型、订阅、媒体库检查等资格过滤。没有媒体库副作用或网络查询。

### 配置、启停与等待

等待秒数和三源顺序由`Store`初始化参数显式传入；UI保存的分钟数由Runtime转换为秒。改等待不会重置first_seen，不重开submitted/unknown。`claim_ready(active_feeds=[...])`只从当前启用RSS的候选选择；传空列表不提交任何历史pending。省略该参数仅为离线核心调用兼容。

`is_initialized`和`fresh_ids`用于在媒体识别之前过滤基线条目，避免每轮扫描都重新识别历史资源。两者不修改去重事实。

## 一轮扫描的集成顺序

1. 抓取**所有 feed** 并完成识别、验证、资格检查，构造本轮 `FeedPoll` 列表。一个 feed 一轮只放一个 poll；稳定 `feed_id` 推荐使用内部配置 ID，而非可能变化的带密钥 URL。
2. 完整成功的 feed 设置 `ok=True`；抓取失败、解析失败、结果不完整时必须设置 `ok=False`，**不能伪装成成功空列表**。失败 poll 不建立基线、不标记任何 item seen。
3. 调用一次 `store.ingest_batch(all_polls, now=timestamp)`。先摄入整个批次，**不要每摄入一个 feed 就 claim**，否则先到的 LINETV 可能与后一个 feed 的 CR 错开。
4. 再调用一次 `store.claim_ready(now=timestamp)`。返回之前数据库已经原子地把这些 work 标记为 `unknown` 并递增 attempts；然后才能调用外部提交接口。
5. 对每个 Claim 完成外部提交后调用 `record_outcome()`：
   - `"success"`：已确认提交，变为 `submitted`，永久不自动重试。
   - `"unknown"`：超时、断链、异常、API 未能明确说明是否提交，保持 `unknown`，永久不自动重试。
   - `"failure"`：**明确证实未提交**，变为 `failed`；失败时间至少过 1800 秒才允许重试，最多额外 2 次，即 attempts 上限 3。
6. `record_outcome()` 返回 False 表示 claim token 已过时或已完成，不应再次提交；非法 outcome 抛 ValueError。

适配器应串行协调同一扫描的摄入/选择，避免另一扫描在当前批次摄入之前提前 claim；数据库保证单次 batch 原子性与多进程 claim 排他性，但不会等待尚未开始的抓取。

```python
# 通过实际插件包导入 core，或离线脚本使用 importlib 按路径加载。
store = Store(private_data_dir / "rssselect.sqlite")
store.ingest_batch(all_feed_polls, now=scan_timestamp)
for claim in store.claim_ready(now=scan_timestamp):
    # 在此之前已 claim；不要在 claim 之前调用提交接口。
    try:
        outcome = submit_with_explicit_outcome(claim.candidate.payload)
    except Exception:
        outcome = "unknown"   # 不能把模糊异常当作 definite failure
    store.record_outcome(claim, outcome, now=completion_timestamp())
public_status = store.public_report()
```

上述 `submit_with_explicit_outcome`、`completion_timestamp` 是适配器函数，不是核心 API。`now` 使用同一时间基准的 Unix 秒，支持测试中注入合成时间。媒体库检查由适配器负责，最好在摄入前筛掉已存在条目；不要 claim 后决定什么也不做而又期望自动重试。

### 基线

每个 feed **首次成功 poll** 只建立基线、记录该次的 item SHA-256，不下载历史、不创建等待项。首次成功空列表也会建立空基线。之后仅新 item 进入候选；已见条目不会因为重启、重复轮询或后来改了识别结果而重新进入。新加入的 feed 仍先建立自己的基线，不绕过防历史下载保护。基线不保存原始 item ID 或 payload。

### 崩溃语义和重试

外部提交与 SQLite 无法组成同一分布式事务，因此实现选择保守的 at-most-once-uncertain 语义：claim 后、提交前崩溃也会留下 `unknown`，不能自动重发。丢失回调的 `unknown` 同理。若需要恢复，必须由人工/适配器独立核实，核心没有自动过期、租约抢占或旧状态导入 API。

已完成回调清空 token；重复回调、旧重试 token、成功后的失败回调均不能改写状态。失败重试可以从同一 work 的全部候选中重新择优，但跨 feed 的新候选不会复活 `submitted`/`unknown`，也不会增加重试上限。

## SQLite schema v1 与私密数据

- `PRAGMA user_version=1`；只有全新空库或已有 v1 核心库可打开。未知版本、其他已有表的无版本库会被拒绝，避免误导入旧插件/生产状态。调用方必须传入插件自己的新私有数据路径。
- `feeds(feed_hash PK)`：已完成首轮成功基线的 feed。
- `seen(feed_hash, item_hash, PK(feed_hash,item_hash))`：feed 和 item ID 的 SHA-256。
- `works(work_key PK, kind, first_seen, state, attempts, retry_after, token, chosen)`：状态机；chosen 为最后一次 claim 的私有候选 JSON。
- `candidates(work_key, feed_hash, item_hash, data, PK(work_key,feed_hash,item_hash))`：私有候选 JSON，包括提交 payload。
- 初始化、摄入、claim、回调均使用 `BEGIN IMMEDIATE`。没有 `executescript()` 导致的隐式提前提交。异常回滚整个摄入批次，seen 也回滚。
- DB 在创建时设为 **0600**，重新打开也收紧权限。请放入可信用户拥有的私有目录，不要放到其他用户可修改的目录或不可信符号链接路径。
- payload **明文存储在私有 DB**，不是加密保险库；不要公开 DB、备份、SQLite sidecar、Claim 或 Candidate 完整内容。
- `public_report()` 严格只含 `work_key`, `first_seen`, `state`, `attempts`，不含标题、feed/item ID、URL、payload、提交 token、错误消息。UI/公共报告必须只使用此 API；不要直接序列化 Candidate、FeedPoll 或数据库行。

## 测试

```sh
python3 -m unittest discover -s tests -p test_core.py -v
```

测试通过 `importlib.util.spec_from_file_location` 加载 `core.py`，不触发插件 `__init__`/Neo 导入。真实临时 SQLite、显式合成条目/时间，无凭据、无网络，覆盖错误季集拒绝、批次跨源选择、等待边界、重启 first_seen、基线和失败 poll、明确失败重试上限、未知状态不重试、隐私、schema 拒绝、事务回滚，并启动 6 个独立 Python 子进程竞争同一 work 验证只有一次 claim。
