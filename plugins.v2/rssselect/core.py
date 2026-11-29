"""Offline RSS episode selection; no Neo imports or network operations."""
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

SCHEMA_VERSION = 1
KINDS = frozenset({"anime", "donghua", "live_action"})
SOURCE_ORDER = {"CR": 0, "LINETV": 1, "Baha": 2}
MAX_ATTEMPTS = 3  # initial submission plus at most two definite-failure retries
RETRY_SECONDS = 1800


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

    @property
    def work_key(self):
        values = (self.tmdb_id, self.season, self.episode)
        if (self.tmdb_reliable is not True or self.episode_valid is not True
                or any(type(v) is not int or v <= 0 for v in values)):
            return None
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


def _digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _source_rank(candidate):
    return SOURCE_ORDER.get(candidate.source, 3)


def _choose(kind, candidates):
    if kind == "donghua":
        chosen = min(candidates, key=lambda c: (-c.resolution, _source_rank(c), c.item_id))
        return chosen, 3600
    if kind == "live_action":
        return min(candidates, key=lambda c: (-c.neo_priority, c.item_id)), 3600
    chosen = min(candidates, key=lambda c: (_source_rank(c), c.item_id))
    return chosen, 0 if chosen.source == "CR" else 1800


class Store:
    """Private standalone SQLite state. Every operation owns its connection."""

    def __init__(self, path, *, wait_anime=1800, wait_donghua=3600, wait_series=3600, source_order=('CR', 'LINETV', 'Baha')):
        waits = (wait_anime, wait_donghua, wait_series)
        if any(type(x) is not int or not 0 <= x <= 86400 for x in waits):
            raise ValueError('invalid selection wait')
        if len(source_order) != 3 or set(source_order) != set(SOURCE_ORDER):
            raise ValueError('invalid source order')
        self.waits = dict(zip(('anime', 'donghua', 'live_action'), waits))
        self.source_order = {source: rank for rank, source in enumerate(source_order)}
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        os.close(fd)
        os.chmod(self.path, 0o600)
        with self._transaction() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, SCHEMA_VERSION):
                raise ValueError("unsupported RSS selection schema")
            tables = {row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            expected = {"feeds", "seen", "works", "candidates"}
            if (version == 0 and tables) or (version == SCHEMA_VERSION and tables != expected):
                raise ValueError("foreign RSS selection schema")
            schema = '''
                CREATE TABLE IF NOT EXISTS feeds (feed_hash TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS seen (
                    feed_hash TEXT NOT NULL, item_hash TEXT NOT NULL,
                    PRIMARY KEY(feed_hash, item_hash));
                CREATE TABLE IF NOT EXISTS works (
                    work_key TEXT PRIMARY KEY, kind TEXT NOT NULL,
                    first_seen REAL NOT NULL, state TEXT NOT NULL DEFAULT 'waiting',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    retry_after REAL, token TEXT, chosen TEXT);
                CREATE TABLE IF NOT EXISTS candidates (
                    work_key TEXT NOT NULL, feed_hash TEXT NOT NULL,
                    item_hash TEXT NOT NULL, data TEXT NOT NULL,
                    PRIMARY KEY(work_key, feed_hash, item_hash));
                PRAGMA user_version=1;
            '''
            # executescript() implicitly commits: execute statements separately so
            # schema initialization also remains inside BEGIN IMMEDIATE.
            for statement in schema.split(";"):
                if statement.strip():
                    db.execute(statement)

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
            return bool(db.execute('SELECT 1 FROM feeds WHERE feed_hash=?', (_digest(feed_id),)).fetchone())

    def fresh_ids(self, feed_id, item_ids):
        with self._transaction() as db:
            known = {row[0] for row in db.execute('SELECT item_hash FROM seen WHERE feed_hash=?', (_digest(feed_id),))}
        return {iid for iid in item_ids if _digest(iid) not in known}

    def _choose(self, kind, candidates):
        source_rank = lambda c: self.source_order.get(c.source, 3)
        if kind == 'donghua':
            selected = min(candidates, key=lambda c: (-c.resolution, -c.neo_priority, source_rank(c), c.item_id))
        elif kind == 'live_action':
            selected = min(candidates, key=lambda c: (-c.neo_priority, c.item_id))
        else:
            selected = min(candidates, key=lambda c: (source_rank(c), -c.neo_priority, c.item_id))
        delay = 0 if kind == 'anime' and source_rank(selected) == 0 else self.waits[kind]
        return selected, delay

    def ingest_batch(self, polls, *, now):
        """Persist all successful feeds in one transaction before selection."""
        with self._transaction() as db:
            for poll in polls:
                if not poll.ok:
                    continue
                feed = _digest(poll.feed_id)
                baseline = not db.execute(
                    "SELECT 1 FROM feeds WHERE feed_hash=?", (feed,)).fetchone()
                for candidate in poll.items:
                    item = _digest(candidate.item_id)
                    fresh = db.execute("INSERT OR IGNORE INTO seen VALUES (?, ?)",
                                       (feed, item)).rowcount
                    key = candidate.work_key
                    if baseline or not fresh or key is None or candidate.kind not in KINDS:
                        continue
                    db.execute("INSERT OR IGNORE INTO works(work_key,kind,first_seen) VALUES(?,?,?)",
                               (key, candidate.kind, now))
                    db.execute("INSERT OR IGNORE INTO candidates VALUES(?,?,?,?)",
                               (key, feed, item, json.dumps(asdict(candidate))))
                db.execute("INSERT OR IGNORE INTO feeds VALUES(?)", (feed,))

    def claim_ready(self, *, now, active_feeds=None):
        """Reserve ready episodes only from currently enabled feeds."""
        allowed = None if active_feeds is None else {_digest(f) for f in active_feeds}
        claims = []
        with self._transaction() as db:
            works = db.execute(
                "SELECT * FROM works WHERE state='waiting' OR "
                "(state='failed' AND attempts<? AND retry_after<=?) ORDER BY work_key",
                (MAX_ATTEMPTS, now)).fetchall()
            for work in works:
                rows = db.execute("SELECT feed_hash,data FROM candidates WHERE work_key=?", (work["work_key"],))
                candidates = [Candidate(**json.loads(row['data'])) for row in rows if allowed is None or row['feed_hash'] in allowed]
                if not candidates:
                    continue
                chosen, delay = self._choose(work["kind"], candidates)
                if now - work["first_seen"] < delay:
                    continue
                token = uuid.uuid4().hex
                db.execute(
                    "UPDATE works SET state='unknown', attempts=attempts+1, token=?, chosen=? WHERE work_key=?",
                    (token, json.dumps(asdict(chosen)), work["work_key"]))
                claims.append(Claim(work["work_key"], token, chosen))
        return claims

    def record_outcome(self, claim, outcome, *, now):
        """Finalize matching claim; failure means definitely not submitted."""
        if outcome not in {"success", "unknown", "failure"}:
            raise ValueError("outcome must be success, unknown or failure")
        with self._transaction() as db:
            state = {"success": "submitted", "unknown": "unknown", "failure": "failed"}[outcome]
            retry_after = now + RETRY_SECONDS if outcome == "failure" else None
            return bool(db.execute(
                "UPDATE works SET state=?, retry_after=?, token=NULL "
                "WHERE work_key=? AND token=? AND state='unknown'",
                (state, retry_after, claim.work_key, claim.token)).rowcount)

    def public_report(self):
        """Allowlisted identity/status only: never return item/feed IDs or payload."""
        with self._transaction() as db:
            return [dict(row) for row in db.execute(
                "SELECT work_key, first_seen, state, attempts FROM works ORDER BY work_key")]
