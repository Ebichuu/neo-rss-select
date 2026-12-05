"""Batch coordination and allowlisted UI facts, independent of Neo services."""
from contextlib import contextmanager
from datetime import datetime
import json
import os
import pathlib
import threading
import time
from .config import parse_source_order
from .core import Candidate, FeedPoll, Store
from .ui import _redact_page as _safe_text

try:
    import fcntl
except ImportError:  # Windows local dev/testing fallback
    fcntl = None

_LOCAL_LOCKS = {}
_LOCAL_LOCKS_GUARD = threading.Lock()
_TEMP_HOLD_BACKOFF_SEC = 900


@contextmanager
def _scan_lock(lock_path: pathlib.Path):
    if fcntl is not None:
        with lock_path.open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield
        return
    key = str(lock_path.resolve())
    with _LOCAL_LOCKS_GUARD:
        lock = _LOCAL_LOCKS.setdefault(key, threading.Lock())
    with lock:
        yield


def _format_scope_badge(season, episode, episode_end=None, scope_type='episode'):
    if scope_type == 'season' or episode is None:
        return f'S{int(season):02d} 整季'
    if scope_type == 'range' and episode_end is not None and int(episode_end) > int(episode):
        return f'S{int(season):02d}E{int(episode):02d}-E{int(episode_end):02d}'
    return f'S{int(season):02d}E{int(episode):02d}'


def _format_size(size_bytes):
    try:
        n = int(size_bytes or 0)
    except (TypeError, ValueError):
        return ''
    if n <= 0:
        return ''
    if n >= 1024 ** 3:
        return f'{n / (1024 ** 3):.2f} GB'
    return f'{n / (1024 ** 2):.0f} MB'


def _format_remaining(seconds):
    if seconds <= 0:
        return '窗口已满，将于下轮择优'
    mins = (seconds + 59) // 60
    if mins >= 60:
        h, m = divmod(mins, 60)
        return f'约 {h} 小时 {m} 分钟后择优' if m else f'约 {h} 小时后择优'
    return f'约 {mins} 分钟后择优'


class Runtime:
    def __init__(self, path, config, backend):
        self.path = pathlib.Path(path)
        self.path.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.path, 0o700)
        except OSError:
            pass
        self.config = config
        self.backend = backend
        order = parse_source_order(config.get('source_order', 'CR > LINETV > Baha'))
        self.store = Store(
            self.path / 'selection.sqlite3',
            wait_anime=int(config.get('wait_anime', 30)) * 60,
            wait_donghua=int(config.get('wait_donghua', 60)) * 60,
            wait_cn=int(config.get('wait_cn', 60)) * 60,
            wait_series=int(config.get('wait_series', 60)) * 60,
            wait_pack=int(config.get('wait_pack', 20)) * 60,
            source_order=order,
            allow_bluray_upgrade=bool(config.get('allow_bluray_upgrade', True)),
        )

    def _read(self):
        p = self.path / 'display.json'
        empty = {'records': {}, 'downloads': [], 'observed': [], 'issues': []}
        try:
            display = json.loads(p.read_text(encoding='utf-8'))
        except FileNotFoundError:
            if self.store.public_report():
                empty['incomplete'] = True
            return empty
        except (OSError, UnicodeError, ValueError):
            return {**empty, 'incomplete': True}
        if (
            not isinstance(display, dict)
            or not isinstance(display.get('records'), dict)
            or any(not isinstance(row, dict) for row in display['records'].values())
            or any(
                not isinstance(display.get(key), list) or any(not isinstance(row, dict) for row in display[key])
                for key in ('downloads', 'issues')
            )
        ):
            return {**empty, 'incomplete': True}
        if not isinstance(display.get('observed'), list):
            display['observed'] = []
        report = self.store.public_report()
        if any(w['work_key'] not in display['records'] for w in report):
            display['incomplete'] = True
        if any(
            w['state'] == 'submitted'
            and display['records'].get(w['work_key'], {}).get('status') not in ('submitted', 'existing')
            for w in report
        ):
            display['incomplete'] = True
        if sum(row.get('status') == 'submitted' for row in display['records'].values()) > len(display['downloads']):
            display['incomplete'] = True
        return display

    def _heal_season_record_status(self, display):
        """Self-heal pre-v0.3.5 season/range records whose 'status' was wiped by late candidates."""
        records = display.get('records') or {}
        downloads = display.get('downloads') or []
        if not records or not downloads:
            return
        report = self.store.public_report()
        dl_by_res = {}
        dl_by_pair = {}
        for d in downloads:
            if d.get('status', 'submitted') != 'submitted':
                continue
            rname = str(d.get('resource_name') or '').strip()
            if rname and rname not in dl_by_res:
                dl_by_res[rname] = d
            pair = (str(d.get('title') or ''), str(d.get('episode') or ''))
            if pair not in dl_by_pair:
                dl_by_pair[pair] = d
        chosen_meta = self.store.submitted_chosen_meta()
        submitted_count = sum(row.get('status') == 'submitted' for row in records.values())
        healed = 0
        for work in report:
            if work['state'] != 'submitted':
                continue
            wk = work['work_key']
            rec = records.get(wk)
            if not isinstance(rec, dict) or rec.get('scope_type') not in ('season', 'range'):
                continue
            missing_status = 'status' not in rec
            cm = chosen_meta.get(wk)
            matched = None
            if cm:
                cm_res = _safe_text(cm.get('resource_name', ''))
                if cm_res and cm_res in dl_by_res:
                    matched = dl_by_res[cm_res]
                if matched is None:
                    cm_ep = _format_scope_badge(
                        cm.get('season', 0),
                        cm.get('episode'),
                        cm.get('episode_end'),
                        scope_type=cm.get('scope_type', 'season'),
                    )
                    matched = dl_by_pair.get((_safe_text(cm.get('title', '')), cm_ep))
            if missing_status and matched is None:
                matched = dl_by_pair.get((str(rec.get('title') or ''), str(rec.get('episode') or '')))
            if matched is None:
                continue
            if missing_status:
                if submitted_count < len(downloads):
                    for key in ('title', 'episode', 'resource_name', 'size_text', 'feed', 'site'):
                        if matched.get(key):
                            rec[key] = matched[key]
                    rec['status'] = 'submitted'
                    submitted_count += 1
                    healed += 1
            elif rec.get('status') == 'submitted':
                # Also sync stale pre-v0.3.5 season history cards whose resource_name drifted from works.chosen.
                target_res = str(matched.get('resource_name') or '')
                if target_res and str(rec.get('resource_name') or '') != target_res:
                    for key in ('title', 'episode', 'resource_name', 'size_text', 'feed', 'site'):
                        if matched.get(key):
                            rec[key] = matched[key]
        if healed > 0:
            still_bad = (
                any(w['work_key'] not in records for w in report)
                or any(
                    w['state'] == 'submitted'
                    and records.get(w['work_key'], {}).get('status') not in ('submitted', 'existing')
                    for w in report
                )
                or sum(row.get('status') == 'submitted' for row in records.values()) > len(downloads)
            )
            if not still_bad:
                display.pop('incomplete', None)

    def _write(self, display):
        p = self.path / 'display.writing'
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(display, f, ensure_ascii=False)
        p.replace(self.path / 'display.json')

    def _record_from_payload(self, payload, *, is_upgrade=False, competing=1):
        scope_type = payload.get('scope_type', 'episode')
        ep_label = _format_scope_badge(
            payload.get('season', 0),
            payload.get('episode'),
            payload.get('episode_end'),
            scope_type=scope_type,
        )
        rec = {
            'title': _safe_text(payload.get('title', '')),
            'episode': ep_label,
            'scope_type': scope_type,
            'resource_name': _safe_text((payload.get('item') or {}).get('title', '')),
            'size_text': _format_size(payload.get('size') or (payload.get('item') or {}).get('size', 0)),
            'feed': _safe_text((payload.get('feed') or {}).get('name', '')),
            'site': _safe_text(payload.get('site', '')),
            'is_upgrade': bool(is_upgrade),
            'competing': int(competing or 1),
        }
        poster = str(payload.get('poster') or '').strip()
        if poster:
            rec['poster'] = poster
        if payload.get('tmdbid'):
            rec['tmdbid'] = int(payload['tmdbid'])
        return rec

    def run(self, now=None):
        now = time.time() if now is None else now
        with _scan_lock(self.path / 'scan.lock'):
            display = self._read()
            self._heal_season_record_status(display)
            release_reasons = []
            if bool(self.config.get('allow_range_pack', False)):
                release_reasons.append('未开启「接收多集包」')
            if bool(self.config.get('allow_season_pack', True)):
                release_reasons.append('未开启「接收整季包」')
            if release_reasons:
                self.store.clear_ignored_by_reason(release_reasons)
            issues = []
            polls = []
            settled = {w['work_key'] for w in self.store.public_report() if w['state'] in ('submitted', 'unknown')}
            kind_map = {
                'anime': 'anime',
                'donghua': 'donghua',
                'cn_drama': 'cn_drama',
                'series': 'live_action',
            }
            for feed in self.config.get('feeds', []):
                if not feed.get('enabled'):
                    continue
                try:
                    items = self.backend.fetch(feed)
                except Exception as e:
                    issues.append({
                        'title': 'RSS读取未完成',
                        'feed': _safe_text(feed.get('name', '')),
                        'reason': '读取失败：' + type(e).__name__,
                    })
                    polls.append(FeedPoll(feed['id'], [], False))
                    continue
                if not self.store.is_initialized(feed['id']):
                    polls.append(FeedPoll(feed['id'], [Candidate(str(i['id']), None, None, None) for i in items]))
                    continue
                fresh = self.store.fresh_ids(feed['id'], [str(i['id']) for i in items], now=now)
                candidates = []
                for item in items:
                    if str(item['id']) not in fresh:
                        continue
                    try:
                        result = self.backend.recognize(item, feed)
                        src = str(result.get('source') or '')
                        src = 'Baha' if src.upper() == 'BAHA' else src
                        scope_type = result.get('scope_type', 'episode')
                        c = Candidate(
                            str(item['id']),
                            result['tmdbid'],
                            result['season'],
                            result.get('episode'),
                            tmdb_reliable=True,
                            episode_valid=result['episode_valid'],
                            kind=kind_map[result['category']],
                            source=src,
                            resolution=result['resolution'],
                            neo_priority=result['neo_priority'],
                            payload=result['payload'],
                            scope_type=scope_type,
                            episode_end=result.get('episode_end'),
                            size=int(result.get('size', item.get('size', 0)) or 0),
                            medium=result.get('medium', 'webdl'),
                            hdr_tier=int(result.get('hdr_tier', 1) or 1),
                            hq=bool(result.get('hq', False)),
                            fps60=bool(result.get('fps60', False)),
                            sdre=bool(result.get('sdre', False)),
                            codec_rank=int(result.get('codec_rank', 0) or 0),
                            audio_rank=int(result.get('audio_rank', 0) or 0),
                            official=bool(result.get('official', False)),
                            platform=str(result.get('platform') or src),
                        )
                        if not c.work_key:
                            raise ValueError('无可靠季集')
                        candidates.append(c)
                        if c.work_key not in settled:
                            ep_label = _format_scope_badge(c.season, c.episode, c.episode_end, scope_type=scope_type)
                            rec = {
                                'title': _safe_text(c.payload.get('title', result['title'])),
                                'episode': ep_label,
                                'scope_type': scope_type,
                                'resource_name': _safe_text(result['title']),
                                'size_text': _format_size(c.size),
                                'feed': _safe_text(feed.get('name', '')),
                                'site': _safe_text(c.payload.get('site', '')),
                            }
                            if c.payload.get('poster'):
                                rec['poster'] = str(c.payload['poster']).strip()
                            if c.tmdb_id:
                                rec['tmdbid'] = int(c.tmdb_id)
                            display['records'][c.work_key] = rec
                    except Exception as e:
                        ename = type(e).__name__
                        is_held = ename in ('Held', 'HeldPermanent', 'HeldTemporary')
                        reason = str(e) if is_held else '识别/规则核验失败：' + ename
                        safe_item_title = _safe_text(item.get('title', ''))
                        safe_feed_name = _safe_text(feed.get('name', ''))
                        if ename == 'HeldPermanent':
                            self.store.mark_ignored(
                                feed['id'], str(item['id']), until=None, reason=reason,
                                title=safe_item_title, feed_name=safe_feed_name, now=now,
                            )
                        elif ename == 'HeldTemporary':
                            self.store.mark_ignored(
                                feed['id'], str(item['id']), until=now + _TEMP_HOLD_BACKOFF_SEC, reason=reason,
                                title=safe_item_title, feed_name=safe_feed_name, now=now,
                            )
                        issues.append({
                            'title': safe_item_title,
                            'feed': safe_feed_name,
                            'reason': _safe_text(reason),
                        })
                polls.append(FeedPoll(feed['id'], candidates))

            self.store.ingest_batch(polls, now=now)
            active = [f['id'] for f in self.config.get('feeds', []) if f.get('enabled')]

            if self.config.get('dry_run'):
                previews = self.store.preview_ready(now=now, active_feeds=active)
                observed = []
                for pv in previews:
                    winner = pv['winner']
                    rec = self._record_from_payload(
                        winner.payload,
                        is_upgrade=pv['is_upgrade'],
                        competing=1 + len(pv['losers']),
                    )
                    rec['status'] = 'observed'
                    rec['work_key'] = pv['work_key']
                    rec['date'] = datetime.fromtimestamp(now).isoformat(timespec='seconds')
                    rec['losers'] = [
                        {
                            'resource_name': _safe_text((c.payload.get('item') or {}).get('title', '')),
                            'size_text': _format_size(c.size),
                            'source': _safe_text(c.source),
                        }
                        for c in pv['losers'][:8]
                    ]
                    observed.append(rec)
                display['observed'] = observed[:100]
            else:
                display['observed'] = []
                live_feeds = {f['id']: f for f in self.config.get('feeds', []) if f.get('enabled')}
                for claim in self.store.claim_ready(now=now, active_feeds=active):
                    payload = dict(claim.candidate.payload)
                    # Refresh live feed config (rules/policy/tags/name) so edits apply to pending items.
                    old_feed = dict(payload.get('feed') or {})
                    fid = old_feed.get('id')
                    if fid and fid in live_feeds:
                        cur = live_feeds[fid]
                        old_feed.update({k: cur.get(k) for k in ('name', 'policy', 'rules', 'tags') if k in cur})
                        payload['feed'] = old_feed
                    losers = [
                        {
                            'resource_name': _safe_text((c.payload.get('item') or {}).get('title', '')),
                            'size_text': _format_size(c.size),
                            'source': _safe_text(c.source),
                            'site': _safe_text(c.payload.get('site', '')),
                        }
                        for c in (claim.losers or ())[:8]
                    ]
                    record = self._record_from_payload(
                        payload,
                        is_upgrade=claim.is_upgrade,
                        competing=claim.competing_count,
                    )
                    if losers:
                        record['losers'] = losers
                    display['records'][claim.work_key] = record
                    try:
                        existing = self.backend.exists(payload)
                    except Exception:
                        self.store.record_outcome(claim, 'failure', now=now)
                        reason = '库存核验失败，本轮未提交'
                        record['status'] = 'failed'
                        record['reason'] = reason
                        issues.append({**record, 'work_key': claim.work_key, 'reason': reason})
                        continue
                    if existing is True:
                        self.store.record_outcome(claim, 'success', now=now)
                        record['status'] = 'existing'
                        record.pop('reason', None)
                        continue
                    if existing is not False:
                        self.store.record_outcome(claim, 'failure', now=now)
                        reason = '库存未知，暂不提交'
                        record['status'] = 'failed'
                        record['reason'] = reason
                        issues.append({**record, 'work_key': claim.work_key, 'reason': reason})
                        continue
                    submit_rejected = None
                    submit_unknown_reason = ''
                    try:
                        did = self.backend.submit(payload)
                    except Exception as err:
                        did = None
                        ename = type(err).__name__
                        if ename == 'SubmitRejected':
                            submit_rejected = _safe_text(str(err)) or '提交被 Neo 拒绝（未发往下载器）'
                        elif ename == 'SubmitUnknown':
                            submit_unknown_reason = _safe_text(str(err))
                    if did:
                        self.store.record_outcome(claim, 'success', now=now)
                        record['status'] = 'submitted'
                        record.pop('reason', None)
                        selected = {
                            **record,
                            'title': _safe_text(payload.get('title', record.get('title', ''))),
                            'resource_name': _safe_text(
                                (payload.get('item') or {}).get('title', record.get('resource_name', ''))
                            ),
                            'status': 'submitted',
                            'date': datetime.fromtimestamp(now).isoformat(timespec='seconds'),
                        }
                        display['downloads'].insert(0, selected)
                    elif submit_rejected is not None:
                        self.store.record_outcome(claim, 'failure', now=now)
                        record['status'] = 'failed'
                        record['reason'] = submit_rejected
                        issues.append({
                            **record,
                            'work_key': claim.work_key,
                            'reason': submit_rejected,
                        })
                    else:
                        self.store.record_outcome(claim, 'unknown', now=now)
                        reason = submit_unknown_reason or '提交结果未知，已阻止自动重试'
                        record['status'] = 'unknown'
                        record['reason'] = reason
                        issues.append({
                            **record,
                            'work_key': claim.work_key,
                            'reason': reason,
                        })

            seen_issue_keys = {row.get('work_key') for row in issues if row.get('work_key')}
            for work in self.store.public_report():
                if work['state'] not in ('unknown', 'failed'):
                    continue
                wk = work['work_key']
                if wk in seen_issue_keys:
                    continue
                rec = dict(display.get('records', {}).get(wk, {'title': wk}))
                default_reason = (
                    '提交待确认，不自动重试（可通过接口重置或忽略）'
                    if work['state'] == 'unknown'
                    else '提交或库存核验失败，冷却后有限重试'
                )
                issues.insert(0, {
                    **rec,
                    'work_key': wk,
                    'status': work['state'],
                    'reason': _safe_text(rec.get('reason') or default_reason),
                })
                seen_issue_keys.add(wk)

            display['issues'] = issues[:100]
            display['checked_at'] = now
            self._write(display)
            return self.snapshot(now=now)

    def reset_work(self, work_key: str, *, action: str = 'retry', now=None) -> bool:
        now = time.time() if now is None else now
        with _scan_lock(self.path / 'scan.lock'):
            ok = self.store.reset_work(work_key, action=action, now=now)
            if ok:
                display = self._read()
                if work_key in display['records']:
                    display['records'][work_key].pop('reason', None)
                    if action == 'dismiss':
                        display['records'][work_key]['status'] = 'existing'
                    else:
                        display['records'][work_key]['status'] = 'pending'
                display['issues'] = [
                    row for row in display.get('issues', [])
                    if row.get('work_key') != work_key
                ]
                self._write(display)
            return ok

    def snapshot(self, now=None):
        now = time.time() if now is None else now
        display = self._read()
        report = self.store.public_report()
        active = [f['id'] for f in self.config.get('feeds', []) if f.get('enabled')]
        wait_map = self.store.waiting_details(now=now, active_feeds=active or None)

        waiting = []
        history = []
        issues = list(display.get('issues', []))
        seen_issue_keys = {row.get('work_key') for row in issues if row.get('work_key')}
        observed = display.get('observed', [])
        observed_keys = {row.get('work_key') for row in observed if row.get('work_key')} if self.config.get('dry_run') else set()
        for work in report:
            wk = work['work_key']
            record = dict(display.get('records', {}).get(wk, {'title': wk}))
            if work['state'] == 'waiting':
                if wk in observed_keys:
                    continue
                detail = wait_map.get(wk)
                if detail:
                    leader = detail['leader']
                    cands = detail['candidates']
                    if not record.get('poster') and leader.payload.get('poster'):
                        record['poster'] = str(leader.payload['poster']).strip()
                    if not record.get('tmdbid') and leader.tmdb_id:
                        record['tmdbid'] = int(leader.tmdb_id)
                    record['resource_name'] = _safe_text(
                        (leader.payload.get('item') or {}).get('title', record.get('resource_name', ''))
                    )
                    record['size_text'] = _format_size(leader.size)
                    record['remaining'] = _format_remaining(detail['remaining_sec'])
                    record['competing'] = len(cands)
                    record['candidates'] = [
                        {
                            'resource_name': _safe_text((c.payload.get('item') or {}).get('title', '')),
                            'size_text': _format_size(c.size),
                            'source': _safe_text(c.source),
                        }
                        for c in cands[:8]
                    ]
                else:
                    record['remaining'] = '候选池等待下一轮择优'
                waiting.append(record)
            elif work['state'] in ('unknown', 'failed'):
                if wk not in seen_issue_keys:
                    default_reason = (
                        '提交待确认，不自动重试（可通过接口重置或忽略）'
                        if work['state'] == 'unknown'
                        else '提交或库存核验失败，冷却后有限重试'
                    )
                    issues.append({
                        **record,
                        'work_key': wk,
                        'status': work['state'],
                        'reason': _safe_text(record.get('reason') or default_reason),
                    })
                    seen_issue_keys.add(wk)
            else:
                history.append({
                    **record,
                    'status': record.get('status', 'processed' if display.get('incomplete') else 'submitted'),
                })

        downloads = display.get('downloads', [])
        totals = {
            'feeds_enabled': sum(bool(f.get('enabled')) for f in self.config.get('feeds', [])),
            'pending': len(waiting),
            'attention': sum(w['state'] in ('unknown', 'failed') for w in report),
        }
        if display.get('incomplete'):
            issues.insert(0, {
                'title': '提交展示记录不完整',
                'reason': '展示缓存缺失或损坏；提交总数未知，既有选择状态仍保留',
            })
        else:
            totals['downloads'] = len(downloads)
        skipped = [
            {
                'title': _safe_text(row.get('title', '')),
                'feed': _safe_text(row.get('feed', '')),
                'reason': ('[临时退避] ' if row.get('temporary') else '[永久跳过] ') + _safe_text(row.get('reason', '')),
            }
            for row in self.store.recent_ignored(limit=50)
        ]
        return {
            'totals': totals,
            'downloads': downloads[:100],
            'observed': observed[:50],
            'waiting': waiting[:50],
            'issues': issues[:100],
            'skipped': skipped[:50],
            'history': history[:100],
        }
