"""The ssi_quant catalogue agrees with the code, the spec and the golden answers (ADR-038)."""
from __future__ import annotations

import gzip
import json
import math
import re
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest import mock

from scripts.ssi_quant import backtest, candles, cdl, features, glossary, portfolio, registry as q, risk, ta
from scripts.ssi_quant.data import SSIData, load

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = q.GOLDEN_DIR
# Files outside the library allowed to import it without changing an entry's
# stage: tools that capture or check the golden answers, not scoring code.
NON_PRODUCTION_IMPORTERS = {"scripts/capture_vnstock_quant_golden.py"}
# ADR-040: production reaches the library through this one module, driven by
# config/ssi_features.json; no other production file may import it.
PRODUCTION_IMPORTERS = {"scripts/ssi_feature_engine.py"}


def golden(name: str):
    with gzip.open(GOLDEN / f"{name}.json.gz", "rt", encoding="utf-8") as handle:
        return json.load(handle)


def same(a, b) -> bool:
    if a is None or b is None:
        return a is b
    if isinstance(a, float) and math.isnan(a):
        return isinstance(b, float) and math.isnan(b)
    return a == b


class CatalogFile(unittest.TestCase):
    def test_catalog_file_is_current(self) -> None:
        """foundation/quant/catalog.json is exactly what the registry builds now."""
        on_disk = q.CATALOG_PATH.read_text(encoding="utf-8")
        self.assertEqual(on_disk, q.catalog_text(), "run: python -m scripts.ssi_quant catalog --write")

    def test_totals_add_up(self) -> None:
        payload = q.build_catalog()
        entries = payload["entries"]
        self.assertEqual(payload["totals"]["entries"], len(entries))
        self.assertEqual(len({item["id"] for item in entries}), len(entries))
        for group in payload["groups"]:
            parts = group["implemented"] + group["partial"] + group["planned"] + group["not_needed"]
            self.assertEqual(parts, group["entries"], group["key"])
        self.assertEqual(sum(payload["totals"][status] for status in q.STATUS_LABELS), len(entries))
        self.assertEqual(sum(payload["totals"][f"parity_{status}"] for status in q.PARITY_LABELS), len(entries))
        self.assertEqual(payload["totals"]["reference_total"], 422)

    def test_reference_totals_match_manifest(self) -> None:
        build = json.loads((GOLDEN / "manifest.json").read_text(encoding="utf-8"))["build_info"]
        for group, (total, source) in q.REFERENCE_TOTALS.items():
            if source.startswith("manifest build_info."):
                self.assertEqual(build[source.split(".", 1)[1]], total, group)
        self.assertEqual(len(golden("candles")["ACB"]["scan_raw"]["columns"]), q.REFERENCE_TOTALS["cdl"][0])
        self.assertEqual(len([k for k in golden("candles")["ACB"] if k != "scan_raw"]), q.REFERENCE_TOTALS["candles"][0])


class SpecAgreement(unittest.TestCase):
    def test_every_entry_has_a_definition_and_a_live_anchor(self) -> None:
        headings: dict[str, set[str]] = {}
        for item in q.catalog():
            self.assertTrue(item.get("summary"), item["id"])
            if item["status"] in ("planned", "not_needed"):
                continue
            self.assertIn("spec", item, item["id"])
            file, anchor = item["spec"].split("#", 1)
            if file not in headings:
                text = (ROOT / file).read_text(encoding="utf-8")
                headings[file] = {q._slug(line.lstrip("#").strip()) for line in text.splitlines() if line.startswith("#")}
            self.assertIn(anchor, headings[file], item["id"])

    def test_code_and_registry_cover_the_same_functions(self) -> None:
        self.assertEqual(sorted(q.ids("ta")), sorted(f"ta.{name}" for name in ta.INDICATORS))
        self.assertEqual(sorted(q.ids("cdl")), sorted(f"cdl.{code}" for code in cdl.CODES))
        self.assertEqual(sorted(q.ids("candles")), sorted(f"candles.{name}" for name in candles.FUNCTIONS))
        self.assertEqual(sorted(q.ids("features")), sorted(f"features.{name}" for name in [*features.CARD, *features.EXTRA]))
        self.assertEqual(len(q.ids("fa")), 114)
        public_risk = {name for name in q._public(risk)}
        self.assertEqual({i.split(".", 1)[1] for i in q.ids("risk")}, public_risk)
        public_portfolio = {name for name in q._public(portfolio)} - q.PORTFOLIO_HELPERS
        implemented = {i.split(".", 1)[1] for i in q.ids("portfolio") if q.entry(i).status == "implemented"}
        self.assertEqual(implemented, public_portfolio)

    def test_params_are_the_code_defaults(self) -> None:
        import inspect
        for entry_id in q.ids("ta"):
            item = q.entry(entry_id)
            signature = inspect.signature(ta.INDICATORS[item.name]).parameters
            for param in item.params:
                self.assertEqual(signature[param.name].default, param.default, entry_id)

    def test_candlestick_table(self) -> None:
        """Direction column agrees with every golden signal; candle count ≤ candles the code reads."""
        payload = golden("candles")
        signs: dict[str, set[int]] = {code: set() for code in cdl.CODES}
        for per in payload.values():
            scan = per["scan_raw"]  # {"columns": [...], "values": {code: [signal per bar]}}
            for column in scan["columns"]:
                signs[column].update(int(math.copysign(1, v)) for v in scan["values"][column] if v)
        allowed = {"tăng": {1}, "giảm": {-1}, "nhận diện": {1}, "hai chiều": {1, -1}}
        for entry_id in q.ids("cdl"):
            item = q.describe(entry_id)
            code, direction, count = item["name"], item["extra"]["direction"], item["extra"]["candles"]
            self.assertIn(direction, allowed, code)
            self.assertLessEqual(signs[code], allowed[direction], code)
            self.assertLessEqual(count, cdl.CANDLES[code], code)
        self.assertGreater(sum(len(s) for s in signs.values()), 61)


class Glossary(unittest.TestCase):
    """ADR-057: every function has a common name and a plain definition, and nothing in the glossary is left over."""

    def test_every_entry_has_a_name_and_a_plain_definition(self) -> None:
        entries, words = q.catalog(), glossary.load()
        self.assertEqual(set(words.terms), {item["id"] for item in entries})
        self.assertEqual(set(words.groups), set(q.GROUP_LABEL))
        for item in entries:
            for key, longest in (("title", 60), ("title_en", 65), ("plain", 200), ("reading", 200)):
                text = item.get(key, "")
                self.assertTrue(text, f"{item['id']}: thiếu {key}")
                self.assertLessEqual(len(text), longest, f"{item['id']}: {key} dài {len(text)} ký tự")
                self.assertNotIn("`", text, f"{item['id']}: {key} là lời thường, không phải công thức")
            self.assertNotEqual(item["title"], item["name"], item["id"])
        titles = [(item["group"], item["title"].casefold()) for item in entries]
        self.assertEqual(sorted({t for t in titles if titles.count(t) > 1}), [])
        # Candlestick names stay in candles.md §2.1; a second copy here could disagree.
        self.assertEqual([key for key, term in words.terms.items() if term.title and key.startswith("cdl.")], [])

    def test_params_inputs_and_columns_are_explained(self) -> None:
        for item in q.catalog():
            for param in item.get("params", []):
                self.assertTrue(param.get("label"), f"{item['id']}: tham số {param['name']}")
            self.assertEqual(set(item.get("inputs", [])), set(item.get("input_labels", {})), item["id"])
            if item.get("unit"):
                self.assertIn(item["unit"], q.UNIT_LABELS, item["id"])
            if len(item.get("outputs", [])) > 1:
                for column in item["outputs"]:
                    self.assertTrue(column.get("label"), f"{item['id']}: cột {column['name']}")

    def test_no_label_is_left_over(self) -> None:
        """A row for a removed parameter, column or symbol fails here instead of staying unread."""
        entries, words = q.catalog(), glossary.load()

        def used(table, names) -> set[str]:
            out = set()
            for item in entries:
                for name in names(item):
                    keys = (f"{item['id']}:{name}", f"{item['group']}:{name}", name)
                    out.add(next(key for key in keys if key in table))
            return out

        self.assertEqual(set(words.params), used(words.params, lambda item: [p["name"] for p in item.get("params", [])]))
        self.assertEqual(set(words.inputs), used(words.inputs, lambda item: item.get("inputs", [])))
        shown = {(item["id"], column.get("label")) for item in entries for column in item.get("outputs", [])}
        self.assertEqual([key for key, text in words.outputs.items() if (key.split(":")[0], text) not in shown], [])
        by_id = {item["id"]: item for item in entries}
        for row in words.symbols:
            for scope in row.scopes:
                if scope in q.GROUP_LABEL:
                    self.assertTrue(any(item["group"] == scope and item.get("symbols", {}).get(row.text) == row.meaning
                                        for item in entries), f"{scope}: {row.text} không có trong công thức nào")
                else:
                    self.assertIn(scope, by_id, row.text)
                    for part in row.text.split("…"):
                        self.assertIn(part, by_id[scope]["summary"], f"{scope}: {row.text}")

    def test_rarity_words_match_the_golden_scan(self) -> None:
        """"Hiếm gặp" = at most 5 signals, "Rất hay gặp" = over 10% of the sessions of the golden scan."""
        counts, sessions = dict.fromkeys(cdl.CODES, 0), 0
        for per in golden("candles").values():
            values = per["scan_raw"]["values"]
            sessions += len(next(iter(values.values())))
            for code, series in values.items():
                counts[code] += sum(1 for v in series if v)
        for code, count in counts.items():
            text = glossary.load().terms[f"cdl.{code}"]
            words = f"{text.plain} {text.reading}"
            self.assertEqual("Hiếm gặp" in words, count <= 5, f"{code}: {count}/{sessions}")
            self.assertEqual("Rất hay gặp" in words, count > 0.1 * sessions, f"{code}: {count}/{sessions}")

    def test_symbols_are_read_as_whole_words(self) -> None:
        self.assertEqual(glossary._position("EV", "`EV_OPERATING / EBITDA`"), -1)
        self.assertEqual(glossary._position("CASH", "`DAILY_CASH_EXPENDITURES`"), -1)
        self.assertEqual(glossary._position("EMA", "`EMA_fast − EMA_slow`"), 1)
        self.assertEqual(glossary._position("H", "`2H − L`"), 2)
        self.assertEqual(glossary._position("DA", "`EBITDA + ttm(DA)`"), 14)
        rsi = q.describe("ta.rsi")["symbols"]
        self.assertEqual(list(rsi), ["RMA", "U", "n", "D"])

    def test_wording_never_reaches_a_calculation(self) -> None:
        with mock.patch.object(glossary, "load", side_effect=OSError("glossary.md missing")):
            self.assertIsNotNone(q.compute("ta.rsi", q.sample_bars())["RSI_14"][-1])


class GoldenAgreement(unittest.TestCase):
    def test_known_differences_are_the_ones_the_parity_test_allows(self) -> None:
        from tests import test_ssi_quant_parity as parity_test
        expected = set()
        for (group, _symbol, item), _allowed in parity_test.KNOWN_DIFFERENCES.items():
            name = item.split("/")[0] if group == "ta" else re.sub(r"_\d+$", "", item.split("/")[-1])
            expected.add(f"{group}.{name}")
        expected |= {f"features.{feature}" for _symbol, feature, _window, _column in parity_test.PROFILE_DIFFERENCES}
        if backtest.UNMATCHED:
            expected.add("backtest.analyze_trades")
        mine = {item["id"] for item in q.catalog() if item["parity"]["status"] == "known_diff" and item["group"] != "fa"}
        self.assertEqual(mine, expected)
        fa_known = {item["name"] for item in q.catalog(group="fa") if item["parity"]["status"] == "known_diff"}
        self.assertLessEqual(parity_test.FA_TAX_RATIOS | parity_test.FA_OPENING_BALANCE_RATIOS, fa_known)
        self.assertEqual(len(fa_known), 14)

    def test_every_golden_answer_is_claimed(self) -> None:
        ignored = {
            "risk": {"n", "returns_first_date", "returns_last_date"},
            "backtest": {"signals"},
        }
        for group in q.GROUP_LABEL:
            claimed = {answer for item in q.catalog(group=group) for answer in item["parity"].get("answers", [])}
            orphans = set(q.golden_answers(group)) - claimed - ignored.get(group, set())
            if group == "features":  # columns are <feature>_<window>
                orphans = {column for column in orphans if not any(column.startswith(f"{name}_") or column == name
                                                                   for name in [*features.CARD, *features.EXTRA])}
            self.assertEqual(orphans, set(), group)

    def test_matched_entries_have_answers(self) -> None:
        for item in q.catalog():
            if item["parity"]["status"] in ("matched", "known_diff"):
                self.assertTrue(item["parity"]["answers"], item["id"])


class Usage(unittest.TestCase):
    def test_production_reaches_the_library_only_through_the_feature_spec(self) -> None:
        """ADR-040: one production importer, and each entry's stage is the one
        config/ssi_features.json gives it (production > shadow > research)."""
        self.assertLessEqual(set(q.library_importers()), NON_PRODUCTION_IMPORTERS | PRODUCTION_IMPORTERS)
        spec = json.loads((ROOT / "config" / "ssi_features.json").read_text(encoding="utf-8"))
        expected: dict[str, str] = {}
        for field in spec["fields"]:
            if expected.get(field["entry"]) != "production":
                expected[field["entry"]] = field["stage"]
        for item in q.catalog():
            self.assertEqual(item["usage"]["stage"], expected.get(item["id"], "research"), item["id"])
        production = {item["id"] for item in q.catalog() if item["usage"]["stage"] == "production"}
        self.assertEqual(production, {entry for entry, stage in expected.items() if stage == "production"})
        for item in q.catalog():
            for field in item["usage"].get("production_fields") or []:
                self.assertTrue((ROOT / field["file"]).exists(), field)

    def test_gen6_and_production_links_point_at_real_code(self) -> None:
        calls = q.gen6_calls()
        if q.GEN6_SOURCE.exists():  # Gen 6 is due to be retired; then nothing is listed
            self.assertEqual(calls["ta"], {"ema", "rsi", "atr", "obv"})
            self.assertEqual(len(calls["fa"]), 6)
        else:
            self.assertEqual(calls, {"ta": frozenset(), "fa": frozenset()})
        source = q.PRODUCTION_FEATURES.read_text(encoding="utf-8")
        for entry_id, fields in q.PRODUCTION_FIELDS.items():
            q.entry(entry_id)
            for field, _note in fields:
                self.assertIn(f'"{field}"', source, field)


class Compute(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        inputs = golden("inputs")
        cls.bars = inputs["bars"]["HPG"]
        bench = dict(zip(inputs["benchmark"]["dates"], inputs["benchmark"]["close"]))
        cls.benchmark = [bench.get(day) for day in cls.bars["time"]]

    def test_same_answer_as_the_module(self) -> None:
        bars, bench = self.bars, self.benchmark
        self.assertEqual(q.compute("ta.rsi", bars, length=21), ta.compute("rsi", bars, length=21))
        self.assertEqual(q.compute("ta.rs_line", bars, benchmark=bench), ta.compute("rs_line", bars, benchmark=bench))
        self.assertEqual(q.compute("ta.vwap", bars), ta.compute("vwap", bars, dates=bars["time"]))
        self.assertEqual(q.compute("cdl.CDL_ENGULFING", bars), {"CDL_ENGULFING": cdl.pattern("CDL_ENGULFING", bars)})
        self.assertEqual(q.compute("candles.nr7", bars), candles.nr7(bars))
        feature = q.compute("features.beta", bars, bench, window=63)
        self.assertEqual(list(feature), ["beta_63"])
        self.assertEqual(feature["beta_63"], features.feature("beta", 63, bars, bench))
        r = risk.returns(bars["close"])
        self.assertEqual(q.compute("risk.sharpe_ratio", r, rf=0.03), risk.sharpe_ratio(r, rf=0.03))
        cov = [[0.04, 0.01], [0.01, 0.09]]
        self.assertEqual(q.compute("portfolio.min_variance", cov), portfolio.min_variance(cov))
        many = q.compute_many(bars, ["ta.ema", ("ta.ema", {"length": 50})])
        self.assertEqual(list(many), ["ta.ema", "ta.ema(length=50)"])
        self.assertEqual(many["ta.ema(length=50)"], ta.compute("ema", bars, length=50))

    def test_every_public_parameter_of_a_ta_function_can_be_set(self) -> None:
        """``d`` (%D smoothing of stoch and stochrsi) used to be mistaken for the data argument and refused."""
        import inspect
        for name, function in ta.INDICATORS.items():
            with_default = {p.name for p in inspect.signature(function).parameters.values() if p.default is not p.empty}
            self.assertEqual({param.name for param in q.entry(f"ta.{name}").params}, with_default - q.TA_PLUMBING, name)
        for name in ("stoch", "stochrsi"):
            changed = q.compute(f"ta.{name}", self.bars, d=5)
            self.assertEqual(changed, ta.compute(name, self.bars, d=5))
            self.assertNotEqual(list(changed), list(q.compute(f"ta.{name}", self.bars)))

    def test_typed_errors(self) -> None:
        cases = [
            (lambda: q.compute("ta.rsii", self.bars), q.UNKNOWN),
            (lambda: q.compute("ta.rsi", self.bars, lenght=3), q.PARAM),
            (lambda: q.compute("backtest.monte_carlo", self.bars), q.NOT_IMPLEMENTED),
            (lambda: q.compute("prices.from_vnstock", self.bars), q.NOT_IMPLEMENTED),
            (lambda: q.compute("risk.beta", [0.01, 0.02]), q.INPUT),
            (lambda: q.catalog(group="nope"), q.UNKNOWN),
        ]
        for call, code in cases:
            with self.assertRaises(q.QuantError) as caught:
                call()
            self.assertEqual(caught.exception.code, code)
            self.assertTrue(caught.exception.action)
        with self.assertRaises(q.QuantError) as caught:
            q.entry("ta.rsii")
        self.assertIn("ta.rsi", caught.exception.message)

    def test_outputs_and_first_bars(self) -> None:
        rsi = q.describe("ta.rsi")
        self.assertEqual(rsi["outputs"], [{"name": "RSI_14", "first": 14}])
        self.assertEqual(q.describe("features.momentum_12_1")["outputs"][0]["name"], "momentum_12_1")
        self.assertEqual(q.describe("cdl.CDL_DOJI")["extra"]["lookback"], cdl.lookback("CDL_DOJI"))

    def test_data_roles(self) -> None:
        data = SSIData(symbol="TST", release_id="20260101T000000Z-00000000", bars=self.bars, benchmark=self.benchmark)
        self.assertEqual(q.compute("ta.rsi", data), ta.compute("rsi", self.bars))
        r, m = data.paired_returns()
        self.assertEqual(q.compute("risk.beta", data), risk.beta(r, m))
        self.assertEqual(q.compute("risk.annual_volatility", data), risk.annual_volatility(risk.returns(self.bars["close"])))
        with self.assertRaises(q.QuantError) as caught:
            q.compute("portfolio.min_variance", data)
        self.assertEqual(caught.exception.code, q.INPUT)
        with self.assertRaises(q.QuantError):
            data.book  # no release behind a hand-built SSIData


class SSIDataLoader(unittest.TestCase):
    def test_load_from_a_raw_release(self) -> None:
        from scripts import ssi_direct_collector as collector
        from tests.test_ssi_raw_features import TEMP_ROOT, FeatureTransport
        config = {
            "schema_version": 1, "namespace": "ssi-independent-raw", "sources": {},
            "market_history_calendar_days": 800, "flow_history_calendar_days": 45,
            "minimum_ohlcv_symbols": 1, "max_workers": 1, "universe": ["FPT"],
        }
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            manifest = collector.collect_release(
                config, FeatureTransport(), root, cadence="weekly", signal_date=date(2026, 11, 25),
                created_at=datetime(2026, 11, 25, 4, 30, tzinfo=timezone.utc),
            )
            data = load("fpt", release=manifest["release_id"], raw_root=root)
            self.assertEqual((data.symbol, data.release_id), ("FPT", manifest["release_id"]))
            self.assertGreaterEqual(len(data.bars["time"]), 200)
            self.assertEqual(len(data.benchmark), len(data.bars["time"]))
            self.assertEqual(data.bars["value"][-1], data.bars["close"][-1] * data.bars["volume"][-1] * 1000)
            self.assertEqual(q.compute("ta.rsi", data), ta.compute("rsi", data.bars))
            # The fixture's statements carry no FHSC lines, so the book is empty but the
            # call path (newest release with statements, template, ratios) runs.
            self.assertIsInstance(q.compute("fa.RT_PRT_ROE", data), list)
            self.assertEqual(data.statement_releases, {endpoint: manifest["release_id"] for endpoint in (
                "balance_sheet", "income_statement", "cash_flow", "income_statement_annual", "cash_flow_annual")})
            self.assertEqual(data.template, "dn")
            cut = data.bars["time"][-10]
            earlier = load("FPT", release=manifest["release_id"], raw_root=root, as_of=cut)
            self.assertEqual(earlier.last_date, cut)
            for bad in ({"symbol": "fp t"}, {"symbol": "FPT", "as_of": "25/11/2026"}, {"symbol": "FPT", "release": "latest"}):
                with self.assertRaises(q.QuantError) as caught:
                    load(raw_root=root, **bad)
                self.assertEqual(caught.exception.code, q.PARAM)
            with self.assertRaises(q.QuantError) as caught:
                load("VNM", release=manifest["release_id"], raw_root=root)
            self.assertEqual(caught.exception.code, q.INPUT)


if __name__ == "__main__":
    unittest.main()
