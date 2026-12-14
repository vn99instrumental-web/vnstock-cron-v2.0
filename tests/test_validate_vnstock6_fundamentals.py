"""Regression checks for the Gen6 BCTC cache and weekly refresh gate."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import validate_vnstock6_fundamentals as validator


class FundamentalValidationTest(unittest.TestCase):
    def check_cache(self, success: bool) -> None:
        with tempfile.TemporaryDirectory() as directory:
            cache_path = Path(directory) / "fundamental-factors.json"
            status_path = Path(directory) / "fundamental-status.json"
            cache_path.write_text(json.dumps({
                "source": "FHSC",
                "calculation_engine": "vnstock_quant+shared_input_normalization",
                "symbols": {"FPT": {"fundamental": 0.5}},
            }), encoding="utf-8")
            status_path.write_text(json.dumps({
                "cache_symbols": 1, "symbols_requested": 1,
                "counts": {"updated": int(success), "unchanged": 0,
                           "failed_preserved": int(not success)},
            }), encoding="utf-8")
            with patch.object(validator, "CACHE", cache_path), patch.object(
                validator, "STATUS", status_path
            ):
                if success:
                    validator.main()
                else:
                    with self.assertRaisesRegex(ValueError, "No Gen6 fundamentals refreshed"):
                        validator.main()

    def test_current_cache_provenance_is_valid(self):
        self.check_cache(True)

    def test_all_preserved_is_not_a_weekly_refresh(self):
        self.check_cache(False)


if __name__ == "__main__":
    unittest.main()
