"""Synthetic, offline core tests; load by spec without importing Neo."""
import importlib.util
import sys
import unittest
from pathlib import Path

CORE_PATH = Path(__file__).resolve().parents[1] / "plugins.v2/rssselect/core.py"


def load_core():
    spec = importlib.util.spec_from_file_location("rssselect_test_core", CORE_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class IdentityTests(unittest.TestCase):
    def test_identity_requires_explicit_reliable_tmdb_and_valid_episode(self):
        self.assertTrue(CORE_PATH.exists(), "standalone selection core is missing")
        core = load_core()
        good = dict(item_id="synthetic-cr", tmdb_id=123, season=1, episode=34,
                    tmdb_reliable=True, episode_valid=True, kind="anime", source="CR")
        self.assertEqual(core.Candidate(**good).work_key, "tv:123:1:34")
        for change in ({"episode_valid": False, "season": 3, "episode": 10},
                       {"episode_valid": None}, {"tmdb_reliable": False},
                       {"tmdb_id": None}, {"tmdb_id": 0}, {"season": None},
                       {"episode": 0}, {"season": True}, {"episode": "34"}):
            with self.subTest(change=change):
                self.assertIsNone(core.Candidate(**(good | change)).work_key)


class StoreTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.core = load_core()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "state.sqlite"

    def candidate(self, item_id="new", **changes):
        fields = dict(item_id=item_id, tmdb_id=123, season=1, episode=34,
                      tmdb_reliable=True, episode_valid=True, kind="anime", source="CR")
        return self.core.Candidate(**(fields | changes))

    def test_batch_coalesces_feeds_before_atomic_claim_and_invalid_never_maps(self):
        store = self.core.Store(self.db)
        store.ingest_batch([self.core.FeedPoll("a", []), self.core.FeedPoll("b", [])], now=0)
        store.ingest_batch([
            self.core.FeedPoll("a", [self.candidate("line", source="LINETV"),
                                     self.candidate("wrong", source="LINETV", season=3,
                                                    episode=10, episode_valid=False)]),
            self.core.FeedPoll("b", [self.candidate("cr", source="CR")]),
        ], now=100)
        self.assertTrue(hasattr(store, "claim_ready"), "atomic claim API is missing")
        claims = store.claim_ready(now=100)
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0].candidate.item_id, "cr")
        self.assertEqual(claims[0].work_key, "tv:123:1:34")
        self.assertEqual(store.public_report()[0]["state"], "unknown")
        self.assertEqual(self.core.Store(self.db).claim_ready(now=99999), [])

    def test_anime_fallback_waits_30_minutes_and_keeps_first_seen_after_restart(self):
        store = self.core.Store(self.db)
        store.ingest_batch([self.core.FeedPoll("a", [])], now=0)
        store.ingest_batch([self.core.FeedPoll("a", [self.candidate(source="Baha")])], now=100)
        self.assertEqual(store.claim_ready(now=1899), [])
        store = self.core.Store(self.db)
        store.ingest_batch([self.core.FeedPoll("a", [self.candidate("line", source="LINETV")])], now=1000)
        self.assertEqual(store.public_report()[0]["first_seen"], 100)
        claims = store.claim_ready(now=1900)
        self.assertEqual(claims[0].candidate.source, "LINETV")

    def test_donghua_waits_hour_and_prefers_2160_including_neutral_sources(self):
        store = self.core.Store(self.db)
        store.ingest_batch([self.core.FeedPoll("a", [])], now=0)
        store.ingest_batch([self.core.FeedPoll("a", [
            self.candidate("cr", kind="donghua", source="CR", resolution=1080),
            self.candidate("neutral", kind="donghua", source="Other", resolution=2160),
        ])], now=100)
        self.assertEqual(store.claim_ready(now=3699), [])
        self.assertEqual(store.claim_ready(now=3700)[0].candidate.item_id, "neutral")

    def test_live_action_uses_neo_priority_not_source_after_one_hour(self):
        store = self.core.Store(self.db)
        store.ingest_batch([self.core.FeedPoll("a", [])], now=0)
        store.ingest_batch([self.core.FeedPoll("a", [
            self.candidate("cr", kind="live_action", source="CR", neo_priority=1),
            self.candidate("neutral", kind="live_action", source="Other", neo_priority=99),
        ])], now=100)
        self.assertEqual(store.claim_ready(now=3699), [])
        self.assertEqual(store.claim_ready(now=3700)[0].candidate.item_id, "neutral")

    def test_success_callback_permanently_blocks_cross_feed_resubmission(self):
        store = self.core.Store(self.db)
        store.ingest_batch([self.core.FeedPoll("a", []), self.core.FeedPoll("b", [])], now=0)
        store.ingest_batch([self.core.FeedPoll("a", [self.candidate()])], now=100)
        claim = store.claim_ready(now=100)[0]
        self.assertTrue(hasattr(store, "record_outcome"), "outcome callback API is missing")
        self.assertTrue(store.record_outcome(claim, "success", now=101))
        store.ingest_batch([self.core.FeedPoll("b", [self.candidate("alternate")])], now=200)
        self.assertEqual(store.claim_ready(now=99999), [])
        self.assertEqual(store.public_report()[0]["state"], "submitted")
        self.assertFalse(store.record_outcome(claim, "failure", now=100000))

    def test_unknown_callback_never_retries_and_rejects_late_failure(self):
        store = self.core.Store(self.db)
        store.ingest_batch([self.core.FeedPoll("a", [])], now=0)
        store.ingest_batch([self.core.FeedPoll("a", [self.candidate()])], now=100)
        claim = store.claim_ready(now=100)[0]
        self.assertTrue(store.record_outcome(claim, "unknown", now=101))
        self.assertEqual(store.public_report()[0]["state"], "unknown")
        self.assertEqual(self.core.Store(self.db).claim_ready(now=99999), [])
        self.assertFalse(store.record_outcome(claim, "failure", now=100000))

    def test_definite_failure_retries_twice_only_after_1800_seconds(self):
        store = self.core.Store(self.db)
        store.ingest_batch([self.core.FeedPoll("a", [])], now=0)
        store.ingest_batch([self.core.FeedPoll("a", [self.candidate()])], now=100)
        claim = store.claim_ready(now=100)[0]
        for attempt, clock in enumerate((101, 1902, 3703), start=1):
            self.assertTrue(store.record_outcome(claim, "failure", now=clock))
            self.assertEqual(store.public_report()[0]["state"], "failed")
            store = self.core.Store(self.db)
            self.assertEqual(store.claim_ready(now=clock + 1799), [])
            ready = store.claim_ready(now=clock + 1800)
            if attempt < 3:
                self.assertEqual(len(ready), 1)
                self.assertFalse(store.record_outcome(claim, "success", now=clock + 1800))
                claim = ready[0]
            else:
                self.assertEqual(ready, [])
        self.assertEqual(store.public_report()[0]["attempts"], 3)
        self.assertEqual(store.claim_ready(now=9999999), [])

    def test_unknown_schema_version_is_rejected_without_modification(self):
        import sqlite3
        with sqlite3.connect(self.db) as db:
            db.execute("PRAGMA user_version=99")
        with self.assertRaisesRegex(ValueError, "schema"):
            self.core.Store(self.db)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 99)

    def test_foreign_unversioned_database_is_not_imported(self):
        import sqlite3
        with sqlite3.connect(self.db) as db:
            db.execute("CREATE TABLE production_state(secret TEXT)")
        with self.assertRaisesRegex(ValueError, "schema"):
            self.core.Store(self.db)

    def test_private_database_and_hash_only_baseline_public_report_allowlist(self):
        import hashlib
        import json
        import sqlite3
        import stat
        feed = "https://feed.invalid/?token=synthetic-secret"
        item = "https://item.invalid/?key=synthetic-secret"
        store = self.core.Store(self.db)
        store.ingest_batch([self.core.FeedPoll(feed, [self.candidate(item)])], now=0)
        with sqlite3.connect(self.db) as db:
            seen = db.execute("SELECT feed_hash,item_hash FROM seen").fetchone()
            self.assertEqual(seen, (hashlib.sha256(feed.encode()).hexdigest(),
                                    hashlib.sha256(item.encode()).hexdigest()))
        secret_payload = {"url": "https://download.invalid/?token=private-synthetic"}
        store.ingest_batch([self.core.FeedPoll(feed, [self.candidate("new-secret", payload=secret_payload)])], now=10)
        self.assertEqual(stat.S_IMODE(self.db.stat().st_mode), 0o600)
        report = store.public_report()
        self.assertEqual(set(report[0]), {"work_key", "state", "attempts", "first_seen"})
        self.assertNotIn("secret", json.dumps(report))
        with sqlite3.connect(self.db) as db:
            self.assertIn("private-synthetic", db.execute("SELECT data FROM candidates").fetchone()[0])

    def test_feed_failure_on_later_poll_does_not_mark_item_seen(self):
        store = self.core.Store(self.db)
        store.ingest_batch([self.core.FeedPoll("a", [])], now=0)
        poll = self.core.FeedPoll("a", [self.candidate()], ok=False)
        store.ingest_batch([poll], now=10)
        store.ingest_batch([self.core.FeedPoll("a", [self.candidate()])], now=20)
        self.assertEqual(store.public_report()[0]["first_seen"], 20)

    def test_subprocess_workers_only_one_claim_for_same_episode(self):
        import subprocess
        store = self.core.Store(self.db)
        store.ingest_batch([self.core.FeedPoll("a", [])], now=0)
        store.ingest_batch([self.core.FeedPoll("a", [self.candidate()])], now=100)
        script = '''import importlib.util,sys
spec=importlib.util.spec_from_file_location("worker_core",sys.argv[1])
m=importlib.util.module_from_spec(spec); sys.modules[spec.name]=m; spec.loader.exec_module(m)
s=m.Store(sys.argv[2]); sys.stdin.readline(); print(len(s.claim_ready(now=100)))
'''
        processes = [subprocess.Popen([sys.executable, "-c", script, str(CORE_PATH), str(self.db)],
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                     for _ in range(6)]
        for process in processes:
            process.stdin.write("go\n")
            process.stdin.flush()
        results = []
        for process in processes:
            out, err = process.communicate(timeout=30)
            self.assertEqual(process.returncode, 0, err)
            self.assertEqual(err, "")
            results.append(int(out.strip()))
        self.assertEqual(sum(results), 1)
        self.assertEqual(store.public_report()[0]["attempts"], 1)

    def test_unknown_kind_fails_closed_instead_of_creating_work(self):
        store = self.core.Store(self.db)
        store.ingest_batch([self.core.FeedPoll("a", [])], now=0)
        store.ingest_batch([self.core.FeedPoll("a", [self.candidate(kind="unrecognised")])], now=100)
        self.assertEqual(store.public_report(), [])
        self.assertEqual(store.claim_ready(now=99999), [])

    def test_unrecognised_outcome_is_rejected_without_mutating_claim(self):
        store = self.core.Store(self.db)
        store.ingest_batch([self.core.FeedPoll("a", [])], now=0)
        store.ingest_batch([self.core.FeedPoll("a", [self.candidate()])], now=100)
        claim = store.claim_ready(now=100)[0]
        with self.assertRaises(ValueError):
            store.record_outcome(claim, "timeout-string-not-outcome", now=101)
        self.assertEqual(store.public_report()[0]["state"], "unknown")
        self.assertTrue(store.record_outcome(claim, "unknown", now=102))

    def test_invalid_episode_alone_never_creates_canonical_or_guessed_work(self):
        store = self.core.Store(self.db)
        store.ingest_batch([self.core.FeedPoll("a", [])], now=0)
        store.ingest_batch([self.core.FeedPoll("a", [self.candidate(
            "line-invalid", source="LINETV", season=3, episode=10, episode_valid=False)])], now=100)
        self.assertEqual(store.public_report(), [])
        self.assertEqual(store.claim_ready(now=99999), [])

    def test_neutral_anime_source_is_eligible_after_fallback_window(self):
        store = self.core.Store(self.db)
        store.ingest_batch([self.core.FeedPoll("a", [])], now=0)
        store.ingest_batch([self.core.FeedPoll("a", [self.candidate(source="Other")])], now=100)
        self.assertEqual(store.claim_ready(now=1899), [])
        self.assertEqual(store.claim_ready(now=1900)[0].candidate.source, "Other")

    def test_serialization_failure_rolls_back_seen_and_entire_batch(self):
        store = self.core.Store(self.db)
        store.ingest_batch([self.core.FeedPoll("a", []), self.core.FeedPoll("b", [])], now=0)
        with self.assertRaises(TypeError):
            store.ingest_batch([
                self.core.FeedPoll("a", [self.candidate("good")]),
                self.core.FeedPoll("b", [self.candidate("bad", payload={"not_json": object()})]),
            ], now=100)
        self.assertEqual(store.public_report(), [])
        store.ingest_batch([self.core.FeedPoll("a", [self.candidate("good")])], now=200)
        self.assertEqual(store.public_report()[0]["first_seen"], 200)

    def test_first_successful_poll_only_baselines_and_failure_marks_nothing(self):
        self.assertTrue(hasattr(self.core, "Store"), "persistent store is missing")
        store = self.core.Store(self.db)
        old = self.candidate("historic")
        store.ingest_batch([self.core.FeedPoll("feed-a", [old], ok=False)], now=10)
        store.ingest_batch([self.core.FeedPoll("feed-a", [old])], now=20)
        self.assertEqual(store.public_report(), [])
        store = self.core.Store(self.db)
        store.ingest_batch([self.core.FeedPoll("feed-a", [old, self.candidate()])], now=30)
        report = store.public_report()
        self.assertEqual(len(report), 1)
        self.assertEqual(report[0]["first_seen"], 30)
        self.assertEqual(report[0]["work_key"], "tv:123:1:34")


if __name__ == "__main__":
    unittest.main()
