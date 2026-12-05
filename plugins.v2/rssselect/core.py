"""Offline RSS episode & season-pack selection; no Neo imports or network operations."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from typing import Any
import uuid

SCHEMA_VERSION = 3
KINDS = frozenset({"anime", "donghua", "cn_drama", "live_action"})
SCOPE_TYPES = frozenset({"episode", "range", "season"})
BASE_SOURCES = frozenset({"CR", "LINETV", "Baha"})
ALL_ANIME_SOURCES = frozenset({"CR", "AMZN", "NF", "LINETV", "Baha", "Viu"})
SOURCE_ORDER = {"CR": 0, "LINETV": 1, "Baha": 2}
MEDIUM_RANKS = {
    "uhd_remux": 50,
    "uhd_bluray": 45,
    "bd_remux": 40,
    "bd_encode": 30,
    "webdl": 20,
    "other": 10,
}
HIGH_SERIES_PLATFORMS = frozenset({"NF", "DSNP", "AMZN", "MAX", "ATV", "FRIDAY"})
LOW_SERIES_PLATFORMS = frozenset({"VIU"})
MAX_ATTEMPTS = 3  # initial submission plus at most two definite-failure retries
RETRY_SECONDS = 1800
EARLY_CONFIRM_SECONDS = 300
VIU_EXTRA_WAIT_SECONDS = 2400  # extra 40m grace for low-bitrate Viu 1080p series releases


@dataclass(frozen=True)
class Candidate:
    item_id: str
    tmdb_id: int | None
    season: int | None
    episode: int | None
    tmdb_reliable: bool = False
    episode_valid: bool = False
    kind: str = "anime"
    source: str = ""
    resolution: int = 0
    neo_priority: float = 0
    payload: dict[str, Any] = field(default_factory=dict, repr=False)
    scope_type: str = "episode"
    episode_end: int | None = None
    size: int = 0
    medium: str = "webdl"
    hdr_tier: int = 1
    hq: bool = False
    fps60: bool = False
    sdre: bool = False
    codec_rank: int = 0
    audio_rank: int = 0
    official: bool = False
    platform: str = ""

    @property
    def work_key(self):
        if self.tmdb_reliable is not True or self.episode_valid is not True:
            return None
        if self.scope_type not in SCOPE_TYPES:
            return None
        if type(self.tmdb_id) is not int or self.tmdb_id <= 0:
            return None
        if type(self.season) is not int or self.season <= 0:
            return None
        if self.scope_type == "season":
            return f"tv:{self.tmdb_id}:{self.season}:season"
        if type(self.episode) is not int or self.episode <= 0:
            return None
        if self.scope_type == "range":
            if type(self.episode_end) is not int or self.episode_end <= self.episode:
                return None
            return f"tv:{self.tmdb_id}:{self.season}:{self.episode}-{self.episode_end}"
        return f"tv:{self.tmdb_id}:{self.season}:{self.episode}"


@dataclass(frozen=True)
class FeedPoll:
    feed_id: str
    items: list[Candidate]
    ok: bool = True


@dataclass(frozen=True)
class Claim:
    work_key: str
    token: str
    candidate: Candidate = field(repr=False)
    is_upgrade: bool = False
    competing_count: int = 1
    losers: tuple[Candidate, ...] = field(default=(), repr=False)


def _digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _medium_rank(candidate: Candidate) -> int:
    return MEDIUM_RANKS.get(candidate.medium, 20)


def _pack_upgrade_tier(candidate: Candidate) -> int:
    """Monotonic upgrade tier for season/range packs (WEB cross-tier + BluRay/REMUX).

    Scale: medium_rank * 100 + resolution_band * 10 + dynamic_range_band
      - WEB-DL 1080p SDR: 2010, 1080p HDR: 2013, 1080p DV: 2015
      - WEB-DL 2160p SDR: 2020, 2160p HDR/HLG: 2023, 2160p HDR10+: 2024, 2160p DV: 2025, DV+HDR: 2026
      - BluRay Encode: 3010..3026, BluRay REMUX: 4010..4026, UHD BluRay: 4520..4526, UHD REMUX: 5020..5026
    """
    mrank = _medium_rank(candidate)
    res_band = 2 if candidate.resolution >= 2160 else (1 if candidate.resolution >= 1080 else 0)
    hdr = int(candidate.hdr_tier or 1)
    if hdr >= 5:
        dr_band = 6
    elif hdr >= 4:
        dr_band = 5
    elif hdr >= 3:
        dr_band = 4
    elif hdr >= 2:
        dr_band = 3
    else:
        dr_band = 0
    return mrank * 100 + res_band * 10 + dr_band


def _effective_best_tier(work) -> int:
    """Normalize persisted best_tier, seamlessly lifting legacy pre-v0.3.5 rows (10..50)."""
    raw = int(work["best_tier"] or 0)
    if raw <= 0:
        return 0
    if raw >= 100:
        return raw
    chosen_raw = work["chosen"]
    if chosen_raw:
        try:
            return max(raw * 100, _pack_upgrade_tier(_load_candidate(chosen_raw)))
        except Exception:
            pass
    return raw * 100


def _cn_tier(candidate: Candidate) -> int:
    plat = (candidate.platform or candidate.source or "").upper()
    if candidate.resolution >= 2160:
        if plat == "YK":
            return 4 if candidate.hq else 2
        if plat == "TX":
            if candidate.fps60 and candidate.hdr_tier >= 2:
                return 4
            if candidate.hdr_tier >= 4:
                return 3
            return 2
        return 4 if candidate.hdr_tier >= 2 else 2
    if candidate.resolution >= 1080:
        return 1 if candidate.hq else 0
    return -1


def _donghua_tier(candidate: Candidate) -> int:
    if candidate.resolution >= 2160:
        if candidate.hdr_tier >= 4:
            return 5
        if candidate.hdr_tier >= 2:
            return 4
        if candidate.codec_rank == 1 and not candidate.sdre:
            return 3
        if candidate.sdre:
            return 2
        return 1
    return 0


def _series_platform_tier(candidate: Candidate) -> int:
    plat = (candidate.platform or candidate.source or "").upper()
    if plat in HIGH_SERIES_PLATFORMS:
        return 2
    if plat in LOW_SERIES_PLATFORMS:
        return 0
    return 1


def _load_candidate(raw: str) -> Candidate:
    data = json.loads(raw)
    valid = {f for f in Candidate.__dataclass_fields__}
    return Candidate(**{k: v for k, v in data.items() if k in valid})


class Store:
    """Private standalone SQLite state. Every operation owns its connection."""

    def __init__(
        self,
        path,
        *,
        wait_anime=1800,
        wait_donghua=3600,
        wait_cn=3600,
        wait_series=3600,
        wait_pack=1200,
        source_order=("CR", "LINETV", "Baha"),
        allow_bluray_upgrade=True,
    ):
        waits = (wait_anime, wait_donghua, wait_cn, wait_series, wait_pack)
        if any(type(x) is not int or not 0 <= x <= 86400 for x in waits):
            raise ValueError("invalid selection wait")
        normalized_order = tuple(source_order)
        if (
            len(normalized_order) != len(set(normalized_order))
            or not BASE_SOURCES.issubset(set(normalized_order))
            or not set(normalized_order).issubset(ALL_ANIME_SOURCES)
        ):
            raise ValueError("invalid source order")
        self.waits = {
            "anime": wait_anime,
            "donghua": wait_donghua,
            "cn_drama": wait_cn,
            "live_action": wait_series,
        }
        self.wait_pack = wait_pack
        self.allow_bluray_upgrade = bool(allow_bluray_upgrade)
        self.source_order = {source: rank for rank, source in enumerate(normalized_order)}
        # Top-tier fast sources: first entry always immediate; if AMZN/NF are placed
        # ahead of LINETV in an extended order, treat them as immediate top tier too.
        linetv_rank = self.source_order["LINETV"]
        self.fast_anime_sources = {
            s for s, r in self.source_order.items()
            if r == 0 or (len(normalized_order) > 3 and s in {"CR", "AMZN", "NF"} and r < linetv_rank)
        }
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        os.close(fd)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass
        with self._transaction() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1, 2, SCHEMA_VERSION):
                raise ValueError("unsupported RSS selection schema")
            tables = {
                row[0]
                for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                )
            }
            expected_v1 = {"feeds", "seen", "works", "candidates"}
            expected_v2 = {"feeds", "seen", "works", "candidates", "ignored"}
            if version == 0 and tables:
                raise ValueError("foreign RSS selection schema")
            if version == 1 and tables != expected_v1:
                raise ValueError("foreign RSS selection schema")
            if version in (2, SCHEMA_VERSION) and tables != expected_v2:
                raise ValueError("foreign RSS selection schema")
            if version == 0:
                schema = """
                    CREATE TABLE IF NOT EXISTS feeds (feed_hash TEXT PRIMARY KEY);
                    CREATE TABLE IF NOT EXISTS seen (
                        feed_hash TEXT NOT NULL, item_hash TEXT NOT NULL,
                        PRIMARY KEY(feed_hash, item_hash));
                    CREATE TABLE IF NOT EXISTS works (
                        work_key TEXT PRIMARY KEY, kind TEXT NOT NULL,
                        scope_type TEXT NOT NULL DEFAULT 'episode',
                        first_seen REAL NOT NULL, state TEXT NOT NULL DEFAULT 'waiting',
                        attempts INTEGER NOT NULL DEFAULT 0,
                        retry_after REAL, token TEXT, chosen TEXT,
                        best_tier INTEGER NOT NULL DEFAULT 0);
                    CREATE TABLE IF NOT EXISTS candidates (
                        work_key TEXT NOT NULL, feed_hash TEXT NOT NULL,
                        item_hash TEXT NOT NULL, data TEXT NOT NULL,
                        PRIMARY KEY(work_key, feed_hash, item_hash));
                    CREATE TABLE IF NOT EXISTS ignored (
                        feed_hash TEXT NOT NULL, item_hash TEXT NOT NULL,
                        until REAL, reason TEXT NOT NULL DEFAULT '',
                        title TEXT NOT NULL DEFAULT '',
                        feed_name TEXT NOT NULL DEFAULT '',
                        updated_at REAL NOT NULL DEFAULT 0,
                        PRIMARY KEY(feed_hash, item_hash));
                    PRAGMA user_version=3;
                """
                for statement in schema.split(";"):
                    if statement.strip():
                        db.execute(statement)
            else:
                if version == 1:
                    cols = {row[1] for row in db.execute("PRAGMA table_info(works)")}
                    if "scope_type" not in cols:
                        db.execute("ALTER TABLE works ADD COLUMN scope_type TEXT NOT NULL DEFAULT 'episode'")
                    if "best_tier" not in cols:
                        db.execute("ALTER TABLE works ADD COLUMN best_tier INTEGER NOT NULL DEFAULT 0")
                    db.execute(
                        "CREATE TABLE IF NOT EXISTS ignored ("
                        "feed_hash TEXT NOT NULL, item_hash TEXT NOT NULL, "
                        "until REAL, reason TEXT NOT NULL DEFAULT '', "
                        "title TEXT NOT NULL DEFAULT '', "
                        "feed_name TEXT NOT NULL DEFAULT '', "
                        "updated_at REAL NOT NULL DEFAULT 0, "
                        "PRIMARY KEY(feed_hash, item_hash))"
                    )
                if version in (1, 2):
                    icols = {row[1] for row in db.execute("PRAGMA table_info(ignored)")}
                    if "title" not in icols:
                        db.execute("ALTER TABLE ignored ADD COLUMN title TEXT NOT NULL DEFAULT ''")
                    if "feed_name" not in icols:
                        db.execute("ALTER TABLE ignored ADD COLUMN feed_name TEXT NOT NULL DEFAULT ''")
                    if "updated_at" not in icols:
                        db.execute("ALTER TABLE ignored ADD COLUMN updated_at REAL NOT NULL DEFAULT 0")
                    db.execute("PRAGMA user_version=3")

    @contextmanager
    def _transaction(self):
        db = sqlite3.connect(str(self.path), timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def is_initialized(self, feed_id):
        with self._transaction() as db:
            return bool(db.execute("SELECT 1 FROM feeds WHERE feed_hash=?", (_digest(feed_id),)).fetchone())

    def fresh_ids(self, feed_id, item_ids, *, now=None):
        feed_hash = _digest(feed_id)
        with self._transaction() as db:
            known = {row[0] for row in db.execute("SELECT item_hash FROM seen WHERE feed_hash=?", (feed_hash,))}
            ignored_rows = db.execute("SELECT item_hash, until FROM ignored WHERE feed_hash=?", (feed_hash,)).fetchall()
            for row in ignored_rows:
                until = row["until"]
                if until is None or (now is not None and now < until):
                    known.add(row["item_hash"])
        return {iid for iid in item_ids if _digest(iid) not in known}

    def mark_ignored(self, feed_id, item_id, *, until=None, reason="", title="", feed_name="", now=None):
        """Record deterministic reject (until=None) or temporary hold backoff (until=epoch)."""
        ts = float(now) if now is not None else 0.0
        with self._transaction() as db:
            db.execute(
                "INSERT OR REPLACE INTO ignored(feed_hash, item_hash, until, reason, title, feed_name, updated_at) "
                "VALUES(?,?,?,?,?,?,?)",
                (
                    _digest(feed_id),
                    _digest(item_id),
                    until,
                    str(reason or "")[:120],
                    str(title or "")[:160],
                    str(feed_name or "")[:60],
                    ts,
                ),
            )

    def clear_ignored_by_reason(self, fragments):
        """Delete permanent ignored rows matching given reason substrings (leaves seen/works intact)."""
        patterns = [f"%{frag}%" for frag in (fragments or ()) if frag]
        if not patterns:
            return 0
        removed = 0
        with self._transaction() as db:
            for pat in patterns:
                removed += db.execute(
                    "DELETE FROM ignored WHERE until IS NULL AND reason LIKE ?",
                    (pat,),
                ).rowcount
        return removed

    def recent_ignored(self, limit=50):
        """Return safe redacted audit trail of recent skipped/backed-off items (no URLs/hashes)."""
        with self._transaction() as db:
            rows = db.execute(
                "SELECT title, feed_name, reason, until, updated_at FROM ignored "
                "ORDER BY updated_at DESC LIMIT ?",
                (max(1, int(limit)),),
            ).fetchall()
            return [
                {
                    "title": row["title"] or "未记录标题",
                    "feed": row["feed_name"] or "",
                    "reason": row["reason"] or "已跳过",
                    "temporary": row["until"] is not None,
                    "updated_at": row["updated_at"],
                }
                for row in rows
            ]

    def _source_rank(self, candidate: Candidate) -> int:
        return self.source_order.get(candidate.source, len(self.source_order))

    def _rank_key(self, kind: str, candidate: Candidate):
        mrank = _medium_rank(candidate)
        srank = self._source_rank(candidate)
        official = 1 if candidate.official else 0
        if kind == "anime":
            return (
                -mrank,
                srank,
                -official,
                -candidate.codec_rank,
                -candidate.audio_rank,
                -candidate.neo_priority,
                -candidate.size,
                candidate.item_id,
            )
        if kind == "cn_drama":
            return (
                -mrank,
                -_cn_tier(candidate),
                -candidate.hdr_tier,
                -(1 if candidate.fps60 else 0),
                -(1 if candidate.hq else 0),
                -official,
                -candidate.audio_rank,
                -candidate.neo_priority,
                -candidate.size,
                candidate.item_id,
            )
        if kind == "donghua":
            return (
                -mrank,
                -candidate.resolution,
                -_donghua_tier(candidate),
                -candidate.neo_priority,
                -candidate.audio_rank,
                -candidate.size,
                srank,
                candidate.item_id,
            )
        # live_action / series / variety
        return (
            -mrank,
            -candidate.resolution,
            -candidate.hdr_tier,
            -(1 if candidate.hq else 0),
            -candidate.neo_priority,
            -_series_platform_tier(candidate),
            -official,
            -candidate.audio_rank,
            -candidate.size,
            candidate.item_id,
        )

    def _delay(self, kind: str, chosen: Candidate) -> int:
        mrank = _medium_rank(chosen)
        if chosen.scope_type in ("season", "range"):
            wait = self.wait_pack
            plat = (chosen.platform or chosen.source or "").upper()
            top_pack = (
                mrank >= 40
                or (chosen.resolution >= 2160 and chosen.hdr_tier >= 4)
                or (plat == "YK" and chosen.resolution >= 2160 and chosen.hq and chosen.hdr_tier >= 4)
                or (plat == "TX" and chosen.resolution >= 2160 and chosen.fps60 and chosen.hdr_tier >= 2)
            )
            return min(EARLY_CONFIRM_SECONDS, wait) if top_pack else wait

        wait = self.waits[kind]
        if kind == "anime":
            if mrank >= 40:
                return min(EARLY_CONFIRM_SECONDS, wait)
            return 0 if chosen.source in self.fast_anime_sources else wait

        if kind == "cn_drama":
            plat = (chosen.platform or chosen.source or "").upper()
            is_top = (
                mrank >= 40
                or (plat == "YK" and chosen.resolution >= 2160 and chosen.hq and chosen.hdr_tier >= 4)
                or (plat == "TX" and chosen.resolution >= 2160 and chosen.fps60 and chosen.hdr_tier >= 2)
                or (plat not in ("YK", "TX") and chosen.resolution >= 2160 and chosen.hdr_tier >= 4)
            )
            return 0 if is_top else wait

        if kind == "donghua":
            if mrank >= 40 or (chosen.resolution >= 2160 and chosen.hdr_tier >= 2):
                return min(EARLY_CONFIRM_SECONDS, wait)
            return wait

        # live_action / series
        if mrank >= 40 or (chosen.resolution >= 2160 and chosen.hdr_tier >= 4):
            return 0
        plat = (chosen.platform or chosen.source or "").upper()
        if wait > 0 and plat in LOW_SERIES_PLATFORMS and chosen.resolution < 2160 and mrank <= 20:
            return min(86400, wait + VIU_EXTRA_WAIT_SECONDS)
        return wait

    def _choose(self, kind: str, candidates: list[Candidate]):
        selected = min(candidates, key=lambda c: self._rank_key(kind, c))
        return selected, self._delay(kind, selected)

    def ingest_batch(self, polls, *, now):
        """Persist all successful feeds in one transaction before selection."""
        with self._transaction() as db:
            for poll in polls:
                if not poll.ok:
                    continue
                feed = _digest(poll.feed_id)
                baseline = not db.execute("SELECT 1 FROM feeds WHERE feed_hash=?", (feed,)).fetchone()
                for candidate in poll.items:
                    item = _digest(candidate.item_id)
                    fresh = db.execute("INSERT OR IGNORE INTO seen VALUES (?, ?)", (feed, item)).rowcount
                    db.execute("DELETE FROM ignored WHERE feed_hash=? AND item_hash=?", (feed, item))
                    key = candidate.work_key
                    if baseline or not fresh or key is None or candidate.kind not in KINDS:
                        continue
                    existing = db.execute(
                        "SELECT state, best_tier, scope_type, chosen FROM works WHERE work_key=?", (key,)
                    ).fetchone()
                    if existing is None:
                        db.execute(
                            "INSERT INTO works(work_key,kind,scope_type,first_seen) VALUES(?,?,?,?)",
                            (key, candidate.kind, candidate.scope_type, now),
                        )
                    elif (
                        self.allow_bluray_upgrade
                        and candidate.scope_type in ("season", "range")
                        and existing["state"] == "submitted"
                        and _pack_upgrade_tier(candidate) > _effective_best_tier(existing)
                    ):
                        # Higher-tier season/range pack (WEB cross-tier or BluRay/REMUX) upgrades earlier pack.
                        db.execute("DELETE FROM candidates WHERE work_key=?", (key,))
                        db.execute(
                            "UPDATE works SET kind=?, scope_type=?, first_seen=?, state='waiting', "
                            "attempts=0, retry_after=NULL, token=NULL WHERE work_key=?",
                            (candidate.kind, candidate.scope_type, now, key),
                        )
                    db.execute(
                        "INSERT OR IGNORE INTO candidates VALUES(?,?,?,?)",
                        (key, feed, item, json.dumps(asdict(candidate))),
                    )
                db.execute("INSERT OR IGNORE INTO feeds VALUES(?)", (feed,))

    @staticmethod
    def _season_prefix(work_key: str) -> str | None:
        parts = str(work_key or "").split(":")
        if len(parts) >= 3 and parts[0] == "tv":
            return f"tv:{parts[1]}:{parts[2]}:"
        return None

    def _ready_entries(self, db, *, now, active_feeds=None):
        allowed = None if active_feeds is None else {_digest(f) for f in active_feeds}
        # Cross-scope safety: if any episode/pack in a (tmdb_id, season) is in 'unknown'
        # state, freeze other pending submissions in that same season until resolved.
        unknown_rows = db.execute("SELECT work_key FROM works WHERE state='unknown'").fetchall()
        blocked_seasons = {
            prefix for row in unknown_rows if (prefix := self._season_prefix(row["work_key"])) is not None
        }
        works = db.execute(
            "SELECT * FROM works WHERE state='waiting' OR "
            "(state='failed' AND attempts<? AND retry_after<=?) ORDER BY work_key",
            (MAX_ATTEMPTS, now),
        ).fetchall()
        ready = []
        for work in works:
            if self._season_prefix(work["work_key"]) in blocked_seasons:
                continue
            rows = db.execute("SELECT feed_hash,data FROM candidates WHERE work_key=?", (work["work_key"],))
            candidates = [
                _load_candidate(row["data"])
                for row in rows
                if allowed is None or row["feed_hash"] in allowed
            ]
            best_tier = _effective_best_tier(work)
            if best_tier > 0:
                if not self.allow_bluray_upgrade:
                    continue
                # Never downgrade-resubmit if an upgraded feed was disabled during the wait window.
                candidates = [c for c in candidates if _pack_upgrade_tier(c) > best_tier]
            if not candidates:
                continue
            chosen, delay = self._choose(work["kind"], candidates)
            if now - work["first_seen"] < delay:
                continue
            ranked = sorted(candidates, key=lambda c: self._rank_key(work["kind"], c))
            ready.append((work, chosen, ranked))
        return ready

    def claim_ready(self, *, now, active_feeds=None):
        """Reserve ready episodes/packs only from currently enabled feeds."""
        claims = []
        with self._transaction() as db:
            for work, chosen, ranked in self._ready_entries(db, now=now, active_feeds=active_feeds):
                token = uuid.uuid4().hex
                best_tier = _effective_best_tier(work)
                is_upgrade = bool(best_tier > 0 and _pack_upgrade_tier(chosen) > best_tier)
                db.execute(
                    "UPDATE works SET state='unknown', attempts=attempts+1, token=?, chosen=? WHERE work_key=?",
                    (token, json.dumps(asdict(chosen)), work["work_key"]),
                )
                claims.append(
                    Claim(
                        work["work_key"],
                        token,
                        chosen,
                        is_upgrade=is_upgrade,
                        competing_count=len(ranked),
                        losers=tuple(ranked[1:]),
                    )
                )
        return claims

    def preview_ready(self, *, now, active_feeds=None):
        """Dry-run evaluation: returns ready winners and losers without mutating work state."""
        previews = []
        with self._transaction() as db:
            for work, chosen, ranked in self._ready_entries(db, now=now, active_feeds=active_feeds):
                best_tier = _effective_best_tier(work)
                is_upgrade = bool(best_tier > 0 and _pack_upgrade_tier(chosen) > best_tier)
                previews.append({
                    "work_key": work["work_key"],
                    "kind": work["kind"],
                    "scope_type": work["scope_type"],
                    "winner": chosen,
                    "losers": ranked[1:],
                    "is_upgrade": is_upgrade,
                })
        return previews

    def record_outcome(self, claim, outcome, *, now):
        """Finalize matching claim; failure means definitely not submitted."""
        if outcome not in {"success", "unknown", "failure"}:
            raise ValueError("outcome must be success, unknown or failure")
        with self._transaction() as db:
            state = {"success": "submitted", "unknown": "unknown", "failure": "failed"}[outcome]
            retry_after = now + RETRY_SECONDS if outcome == "failure" else None
            if outcome == "success":
                tier = _pack_upgrade_tier(claim.candidate)
                return bool(
                    db.execute(
                        "UPDATE works SET state=?, retry_after=NULL, token=NULL, "
                        "best_tier=CASE WHEN ?>best_tier THEN ? ELSE best_tier END "
                        "WHERE work_key=? AND token=? AND state='unknown'",
                        (state, tier, tier, claim.work_key, claim.token),
                    ).rowcount
                )
            return bool(
                db.execute(
                    "UPDATE works SET state=?, retry_after=?, token=NULL "
                    "WHERE work_key=? AND token=? AND state='unknown'",
                    (state, retry_after, claim.work_key, claim.token),
                ).rowcount
            )

    def reset_work(self, work_key: str, *, action: str = "retry", now: float | None = None) -> bool:
        """Manual operator recovery for stuck 'unknown' or 'failed' works."""
        if action not in {"retry", "dismiss"}:
            raise ValueError("action must be retry or dismiss")
        with self._transaction() as db:
            if action == "retry":
                return bool(
                    db.execute(
                        "UPDATE works SET state='waiting', attempts=0, retry_after=NULL, token=NULL "
                        "WHERE work_key=? AND state IN ('unknown', 'failed')",
                        (work_key,),
                    ).rowcount
                )
            return bool(
                db.execute(
                    "UPDATE works SET state='submitted', retry_after=NULL, token=NULL "
                    "WHERE work_key=? AND state IN ('unknown', 'failed')",
                    (work_key,),
                ).rowcount
            )

    def public_report(self):
        """Allowlisted identity/status only: never return item/feed IDs or payload."""
        with self._transaction() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT work_key, first_seen, state, attempts FROM works ORDER BY work_key"
                )
            ]

    def submitted_chosen_meta(self):
        """Return safe title/resource metadata from works.chosen for submitted season/range packs."""
        meta = {}
        with self._transaction() as db:
            rows = db.execute(
                "SELECT work_key, scope_type, chosen FROM works "
                "WHERE state='submitted' AND scope_type IN ('season', 'range') AND chosen IS NOT NULL"
            ).fetchall()
            for row in rows:
                try:
                    cand = _load_candidate(row["chosen"])
                except Exception:
                    continue
                payload = cand.payload if isinstance(cand.payload, dict) else {}
                item = payload.get("item") if isinstance(payload.get("item"), dict) else {}
                meta[row["work_key"]] = {
                    "title": str(payload.get("title") or ""),
                    "resource_name": str(item.get("title") or ""),
                    "season": cand.season,
                    "episode": cand.episode,
                    "episode_end": cand.episode_end,
                    "scope_type": cand.scope_type,
                }
        return meta

    def waiting_details(self, *, now, active_feeds=None):
        """Return safe scheduling details for currently waiting works (countdown + PK roster)."""
        allowed = None if active_feeds is None else {_digest(f) for f in active_feeds}
        details = {}
        with self._transaction() as db:
            works = db.execute("SELECT * FROM works WHERE state='waiting' ORDER BY first_seen DESC").fetchall()
            for work in works:
                rows = db.execute("SELECT feed_hash,data FROM candidates WHERE work_key=?", (work["work_key"],))
                candidates = [
                    _load_candidate(row["data"])
                    for row in rows
                    if allowed is None or row["feed_hash"] in allowed
                ]
                if not candidates:
                    continue
                ranked = sorted(candidates, key=lambda c: self._rank_key(work["kind"], c))
                chosen = ranked[0]
                delay = self._delay(work["kind"], chosen)
                remaining_sec = max(0, int((work["first_seen"] + delay) - now))
                details[work["work_key"]] = {
                    "remaining_sec": remaining_sec,
                    "scope_type": work["scope_type"],
                    "leader": chosen,
                    "candidates": ranked,
                }
        return details
