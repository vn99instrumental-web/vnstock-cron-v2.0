import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_dashboard_serving_local as serving_local
import eval_forward_ic
from build_dashboard_serving_local import _buy_robustness, _full_ledger, _latest_day_rows, _latest_runs, _today_signal
from sync_supabase import build_run_rows


class ServingProjectionTests(unittest.TestCase):
    def test_preserves_gen6_indicators_at_serving_boundary(self):
        expected = {
            "adx": 26.0, "supertrend": 95.0, "s_trend_st": 4.0,
            "s_ff_net": None, "s_of_phasefix": None, "s_prop_5d": None,
            "s_insider": None, "s_depth_wall": None, "s_cf_core": 1.5,
        }
        row = {
            "symbol": "FPT", "scoring_version": "v6.4.18",
            "pipeline_generation": 6, "market_source": "SSI",
            "signal_date": "2026-11-13", "decision": "BUY",
            "score_trade": 25.0, "snap_time": "10:00", "price": 100.0,
            "proprietary_net_5d": 7_500_000_000.0,
            "proprietary_flow_status": "available",
            "proprietary_source": "FHSC_CACHE",
            "insider_buy_count": 2,
            "insider_sell_count": 1,
            "insider_deal_status": "available",
            "order_book_source": "FHSC_SESSION_CACHE",
            "order_book_observed_source": "FHSC",
            "depth_bid_price": 100.0, "depth_bid_volume": 120_000,
            "depth_ask_price": 100.5, "depth_ask_volume": 80_000,
            "depth_bid_ask_ratio": 1.5,
            "depth_status": "live_scored", "depth_average_trade_size": 1_000,
            "order_book_bid_price": 100.0, "order_book_bid_volume": 50_000,
            "order_book_ask_price": 100.5, "order_book_ask_volume": 40_000,
            "growth_revenue_yoy": 0.25, "growth_profit_yoy": 0.4,
            "growth_effective_yoy": 0.25, "growth_input_count": 2,
            "growth_period": "2026-Q3",
            "market_regime": "UPTREND", "vnindex_close": 1_650.0,
            "vnindex_ema20": 1_620.0, "vnindex_ema50": 1_600.0,
            "order_flow_source": "SSI_OHLCV_PHASE_VOLUME",
            **expected,
        }

        projected = _today_signal(row, None)

        for key, value in expected.items():
            self.assertEqual(projected[key], value, key)

        breakdown = projected["breakdown"]
        self.assertEqual(breakdown["proprietary_net_5d"], 7_500_000_000.0)
        self.assertEqual(breakdown["proprietary_flow_status"], "available")
        self.assertEqual(breakdown["proprietary_source"], "FHSC_CACHE")
        self.assertEqual(breakdown["insider_buy_count"], 2)
        self.assertEqual(breakdown["insider_deal_status"], "available")
        self.assertEqual(breakdown["order_book_source"], "FHSC_SESSION_CACHE")
        self.assertEqual(breakdown["depth_bid_volume"], 120_000)
        self.assertEqual(breakdown["depth_ask_volume"], 80_000)
        self.assertEqual(breakdown["depth_bid_ask_ratio"], 1.5)
        self.assertEqual(breakdown["depth_status"], "live_scored")
        self.assertEqual(breakdown["order_book_observed_source"], "FHSC")
        self.assertEqual(breakdown["depth_average_trade_size"], 1_000)
        self.assertEqual(breakdown["order_book_bid_volume"], 50_000)
        self.assertEqual(breakdown["order_book_ask_volume"], 40_000)
        self.assertEqual(breakdown["growth_revenue_yoy"], 0.25)
        self.assertEqual(breakdown["growth_profit_yoy"], 0.4)
        self.assertEqual(breakdown["growth_effective_yoy"], 0.25)
        self.assertEqual(breakdown["growth_input_count"], 2)
        self.assertEqual(breakdown["growth_period"], "2026-Q3")
        self.assertEqual(breakdown["market_regime"], "UPTREND")
        self.assertEqual(breakdown["vnindex_close"], 1_650.0)
        self.assertEqual(breakdown["order_flow_source"], "SSI_OHLCV_PHASE_VOLUME")

    def test_gen6_run_uses_actual_execution_timestamp_and_kind(self):
        rows = build_run_rows([
            {
                "symbol": "FPT", "signal_date": "2026-11-17", "snap_time": "16:54",
                "scoring_version": "v6.4.18", "decision": "BUY",
                "snapshot_at": "2026-11-17T16:54:20+07:00",
                "run_kind": "postmarket",
            }
        ])

        self.assertEqual(rows[0]["kind"], "postmarket")
        self.assertEqual(rows[0]["started_at"], "2026-11-17T16:54:20+07:00")

    def test_timestamped_run_replaces_legacy_synthetic_eod_marker(self):
        rows = [
            {
                "symbol": "FPT", "signal_date": "2026-11-17", "snap_time": "23:59",
                "scoring_version": "v6.4.18", "decision": "BUY",
            },
            {
                "symbol": "FPT", "signal_date": "2026-11-17", "snap_time": "16:54",
                "scoring_version": "v6.4.18", "decision": "BUY",
                "snapshot_at": "2026-11-17T16:54:20+07:00",
            },
        ]
        _, latest = _latest_runs(rows, ["v6.4.18"])
        self.assertEqual(latest["v6.4.18"][0]["snap_time"], "16:54")
        day = _latest_day_rows(rows, ["v6.4.18"])
        self.assertEqual([row["snap_time"] for row in day["v6.4.18"]], ["16:54"])

    @staticmethod
    def _batch(snap_time, release=None, symbols=("FPT", "ACB"), ff_net=1.0, day="2026-12-21"):
        return [
            {
                "symbol": symbol, "signal_date": day, "snap_time": snap_time,
                "scoring_version": "v6.4.18", "decision": "BUY",
                "snapshot_at": f"{day}T{snap_time}:00+07:00",
                "s_ff_net": ff_net,
                **({"raw_release_id": release} if release else {}),
            }
            for symbol in symbols
        ]

    def test_newest_native_batch_wins_over_older_richer_batch(self):
        # 21/12: the 10:55 batch had 99 ff_net vs 90 at 14:36; the dashboard
        # must still serve 14:36 instead of freezing on the morning batch.
        rows = self._batch("10:55", ff_net=1.0) + self._batch("14:36", ff_net=None)
        selected = _latest_day_rows(rows, ["v6.4.18"])["v6.4.18"]
        self.assertEqual({row["snap_time"] for row in selected}, {"14:36"})

    def test_shared_ssi_observation_wins_over_later_native_batch(self):
        release = "20261221T072708Z-4aa48cfd"
        rows = self._batch("14:36", ff_net=1.0) + self._batch("14:25", release=release, ff_net=None)
        selected = _latest_day_rows(rows, ["v6.4.18"])["v6.4.18"]
        self.assertEqual({row["snap_time"] for row in selected}, {"14:25"})
        self.assertEqual({row["raw_release_id"] for row in selected}, {release})

    def test_newest_shared_observation_wins_among_shared_batches(self):
        rows = (
            self._batch("13:25", release="20261221T062650Z-6e730f61")
            + self._batch("14:25", release="20261221T072708Z-4aa48cfd", symbols=("FPT",))
        )
        selected = _latest_day_rows(rows, ["v6.4.18"])["v6.4.18"]
        self.assertEqual({row["raw_release_id"] for row in selected}, {"20261221T072708Z-4aa48cfd"})

    def test_native_batch_is_served_when_the_day_has_no_shared_release(self):
        rows = (
            self._batch("14:25", release="20261218T072708Z-aaaaaaaa", day="2026-12-18")
            + self._batch("14:36", day="2026-12-21")
        )
        selected = _latest_day_rows(rows, ["v6.4.18"])["v6.4.18"]
        self.assertEqual({(row["signal_date"], row["snap_time"]) for row in selected}, {("2026-12-21", "14:36")})

    def test_mixed_offset_timestamps_compare_as_instants(self):
        rows = self._batch("14:25", release="20261221T062650Z-6e730f61")
        for row in rows:
            row["snapshot_at"] = "2026-12-21T07:25:00Z"  # 14:25 ICT
        later = self._batch("14:24", release="20261221T072708Z-4aa48cfd")
        selected = _latest_day_rows(rows + later, ["v6.4.18"])["v6.4.18"]
        self.assertEqual({row["raw_release_id"] for row in selected}, {"20261221T062650Z-6e730f61"})

    def test_daily_rerun_on_a_later_release_wins_the_same_15h_stamp(self):
        # 22/12: the early daily (release 114711Z) and the re-run after the
        # ADR-029 merge (release 143200Z) are both stamped 15:00. Gen 6 must
        # serve the later release, as SSI does, whichever order the ledger has.
        early = self._batch("15:00", release="20261222T114711Z-6086b1c3", day="2026-12-22")
        rerun = self._batch("15:00", release="20261222T143200Z-062ea9c3", day="2026-12-22")
        for rows in (early + rerun, rerun + early):
            selected = _latest_day_rows(rows, ["v6.4.18"])["v6.4.18"]
            self.assertEqual({row["raw_release_id"] for row in selected}, {"20261222T143200Z-062ea9c3"})
            self.assertEqual(len(selected), 2)

    def test_buy_robustness_counts_a_rerun_snap_once_and_uses_the_later_list(self):
        early = self._batch("15:00", release="20261222T114711Z-6086b1c3", day="2026-12-22", symbols=("FPT", "BSI"))
        rerun = self._batch("15:00", release="20261222T143200Z-062ea9c3", day="2026-12-22", symbols=("FPT", "BSI"))
        for row in rerun:
            if row["symbol"] == "BSI":
                row["decision"] = "NEUTRAL"
        morning = self._batch("14:25", release="20261222T072720Z-2535f89b", day="2026-12-22", symbols=("FPT",))
        result = {item["symbol"]: item for item in _buy_robustness("v6.4.18", morning + early + rerun)}
        self.assertEqual(set(result), {"FPT"})
        self.assertEqual(result["FPT"]["buy_snaps_today"], 2)
        self.assertEqual(result["FPT"]["total_snaps_today"], 2)

    def test_history_keeps_the_newest_evaluation_whatever_order_the_disk_lists_files(self):
        # A prediction of late November is evaluated again in December, so it is in
        # both month files. History showed no 5- and 10-day return whenever the
        # runner listed November last (17-24/12/2026).
        row = {"pred_id": "p1", "scoring_version": "v6.4.18", "lens": "trade"}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old, new = root / "2026-11.jsonl", root / "2026-12.jsonl"
            old.write_text(json.dumps({**row, "n_bars": 1, "ret_10d": None}) + "\n", encoding="utf-8")
            new.write_text(json.dumps({**row, "n_bars": 20, "ret_10d": 2.05}) + "\n", encoding="utf-8")
            for listed in ([str(old), str(new)], [str(new), str(old)]):
                with mock.patch.object(eval_forward_ic.glob, "glob", return_value=listed):
                    rows = _full_ledger([str(root / "*.jsonl")], {"v6.4.18"}, outcomes=True)
                self.assertEqual([(item["n_bars"], item["ret_10d"]) for item in rows], [(20, 2.05)])

    def test_builds_from_the_ledger_alone_when_no_previous_release_exists(self):
        # ADR-053: output/serving/current left the repository, so every production
        # checkout starts without it. A second run, which finds the first one's
        # release, has to publish the same signals, history and charts.
        rows = self._batch("14:25", release="20261222T072720Z-2535f89b", day="2026-12-22", symbols=("FPT", "BSI"))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            ledger = root / "output" / "history" / "vnstock6" / "predictions" / "2026-12.jsonl"
            ledger.parent.mkdir(parents=True)
            ledger.write_text("".join(json.dumps({**row, "pred_id": row["symbol"]}) + "\n" for row in rows), encoding="utf-8")
            serving = root / "output" / "serving"
            with mock.patch.multiple(serving_local, ROOT=root, SERVING_ROOT=serving, CURRENT=serving / "current",
                                     PUBLISHED_GEN6=serving / "vnstock6" / "current"):
                published = []
                for _ in range(2):
                    current = serving_local.build(["v6.4.18"], False, False)
                    published.append({
                        path.relative_to(current).as_posix(): json.loads(path.read_text(encoding="utf-8"))
                        for path in current.rglob("*.json") if path.name not in ("manifest.json", "metadata.json")
                    })
        first, second = published
        self.assertEqual({row["symbol"] for row in first["today/v6.4.18.json"]["signals"]}, {"FPT", "BSI"})
        self.assertEqual(first["history/v6.4.18.json"]["count"], 2)
        self.assertIn("charts/v6.4.18/FPT.json", first)
        self.assertEqual(first, second)

    def test_later_release_does_not_beat_a_newer_observation(self):
        newer = self._batch("15:00", release="20261222T114711Z-6086b1c3", day="2026-12-22")
        later_release = self._batch("14:25", release="20261222T143200Z-062ea9c3", day="2026-12-22")
        selected = _latest_day_rows(later_release + newer, ["v6.4.18"])["v6.4.18"]
        self.assertEqual({row["snap_time"] for row in selected}, {"15:00"})

if __name__ == "__main__":
    unittest.main()
