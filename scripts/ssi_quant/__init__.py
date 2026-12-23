"""SSI quant framework (ADR-035): SSI's own calculation library.

Standard library only, like the rest of the SSI runtime (ADR-028): no
vnstock, no pandas, no numpy. Every function here is written from public
standards (TA-Lib, original papers, the CFA curriculum) and from the
definitions in ``foundation/quant/spec``; vnstock_quant 1.3.0 is used only as
an outside reference, through the golden answers frozen in
``foundation/quant/golden`` while the sponsor licence lasts.

Series are plain lists of ``float | None``; ``None`` marks a value that is
not defined yet (warm-up) or not computable (missing input).
"""
from __future__ import annotations

FRAMEWORK_VERSION = "ssi-quant-0.1.0"
REFERENCE_PACKAGE = "vnstock_quant"
REFERENCE_VERSION = "1.3.0"
