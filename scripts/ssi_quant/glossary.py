"""Names and plain-language definitions of the library (ADR-057).

The words live in ``foundation/quant/spec/glossary.md``: a common name, the
international name, what the function measures, how people usually read it, and
the meaning of every parameter, input, output column and formula symbol.

Display text only. The file is read when a catalogue entry is described, never
when a function is computed, so production cannot fail because of a wording.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Mapping

PATH = Path(__file__).resolve().parents[2] / "foundation" / "quant" / "spec" / "glossary.md"


@dataclass(frozen=True)
class Term:
    title: str
    title_en: str
    plain: str
    reading: str


@dataclass(frozen=True)
class Symbol:
    text: str
    scopes: tuple[str, ...]  # group keys or entry ids
    meaning: str


@dataclass(frozen=True)
class Glossary:
    groups: dict[str, str] = field(default_factory=dict)
    terms: dict[str, Term] = field(default_factory=dict)
    params: dict[str, str] = field(default_factory=dict)
    inputs: dict[str, str] = field(default_factory=dict)
    outputs: dict[str, str] = field(default_factory=dict)
    symbols: list[Symbol] = field(default_factory=list)


def cells(line: str) -> list[str]:
    """Split a markdown table row on ``|`` outside inline code."""
    out, cell, code = [], [], False
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|"):
        body = body[:-1]
    for ch in body:
        if ch == "`":
            code = not code
        if ch == "|" and not code:
            out.append("".join(cell).strip())
            cell = []
        else:
            cell.append(ch)
    out.append("".join(cell).strip())
    return out


def _codes(cell: str) -> list[str]:
    return re.findall(r"`([^`]+)`", cell)


def _add(table: dict, key: str, value: object, line: int) -> None:
    if key in table:
        raise ValueError(f"glossary.md:{line}: {key} xuất hiện hai lần")
    table[key] = value


def parse(text: str) -> Glossary:
    """Every table of the glossary; the first header cell says what a table holds."""
    out = Glossary()
    labels = {"Tham số": out.params, "Đầu vào": out.inputs, "Cột": out.outputs}
    lines, header = text.splitlines(), None
    for i, line in enumerate(lines):
        if not line.startswith("|"):
            header = None
            continue
        row = cells(line)
        if header is None:
            if i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|$", lines[i + 1].strip()):
                header = row
            continue
        if set("".join(row)) <= set("-: "):
            continue
        if len(row) != len(header):
            raise ValueError(f"glossary.md:{i + 1}: {len(row)} ô, bảng có {len(header)} cột")
        kind, values = header[0], dict(zip(header, row))
        for key in _codes(row[0]):
            if kind == "Nhóm":
                _add(out.groups, key, row[1], i + 1)
            elif kind == "Mã":
                _add(out.terms, key, Term(values.get("Tên", ""), values["Tên quốc tế"], values["Là gì"], values["Cách đọc"]), i + 1)
            elif kind == "Ký hiệu":
                out.symbols.append(Symbol(key, tuple(_codes(row[1])), row[2]))
            elif kind in labels:
                _add(labels[kind], key, row[1], i + 1)
    return out


@lru_cache(maxsize=1)
def load() -> Glossary:
    return parse(PATH.read_text(encoding="utf-8"))


def label(table: Mapping[str, str], entry_id: str, name: str) -> str | None:
    """The most specific wording: ``ta.stoch:k``, then ``ta:k``, then ``k``."""
    group = entry_id.split(".", 1)[0]
    return next((table[key] for key in (f"{entry_id}:{name}", f"{group}:{name}", name) if key in table), None)


def output_label(entry_id: str, column: str) -> str | None:
    """Meaning of an output column; keys leave out the parameter suffix (``BBL`` for ``BBL_14_2.0``)."""
    best, best_length = None, -1
    for key, text in load().outputs.items():
        owner, _, name = key.partition(":")
        if owner != entry_id or len(name) <= best_length:
            continue
        pattern = ".+?".join(re.escape(part) for part in name.split("*"))
        if re.match(rf"{pattern}(_|$)", column):
            best, best_length = text, len(name)
    return best


def _position(symbol: str, text: str) -> int:
    """Where ``symbol`` stands on its own in ``text`` (-1: nowhere).

    A digit in front is a factor (``2H``). ``EV`` does not match inside
    ``EV_OPERATING``, but does match in ``EMA_fast`` and ``C_{t−1}``."""
    if "…" in symbol:
        return text.find(symbol.split("…")[0])
    start = text.find(symbol)
    while start >= 0:
        end = start + len(symbol)
        before, after = text[:start], text[end:]
        glued = before[-1:].isalpha() or after[:1].isalpha() or after[:1] in tuple("0123456789")
        longer = len(symbol) > 1 and (re.search(r"[A-ZĐ]_$", before) or re.match(r"_[A-ZĐ]", after))
        if not glued and not longer:
            return start
        start = text.find(symbol, start + 1)
    return -1


def symbols(entry_id: str, formula: str) -> dict[str, str]:
    """Symbols used in a formula and their meaning, in reading order.

    A row that names the entry always applies and wins over a row for the whole
    group. A one-letter symbol only counts inside `` `code` ``."""
    group = entry_id.split(".", 1)[0]
    code = "`".join(part if i % 2 else " " * len(part) for i, part in enumerate(formula.split("`")))
    found: dict[str, tuple[int, str]] = {}
    for row in load().symbols:
        if entry_id in row.scopes:
            place = min((formula.find(part) for part in row.text.split("…") if part in formula), default=len(formula))
            found[row.text] = (place, row.meaning)
    for row in load().symbols:
        if group in row.scopes and row.text not in found:
            place = _position(row.text, code if len(row.text) == 1 else formula)
            if place >= 0:
                found[row.text] = (place, row.meaning)
    return {text: meaning for text, (_, meaning) in sorted(found.items(), key=lambda item: item[1][0])}
