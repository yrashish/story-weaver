"""Loads a portfolio JSON file and derives everything the scene needs.

This is deliberately the only module that knows about the input schema: the
Blender code downstream works with Holding/District objects, so pointing the
renderer at a different data source means writing a new loader, not rewiring
the scene.
"""

import json
from dataclasses import dataclass, field


@dataclass
class Flag:
    type: str
    severity: str


@dataclass
class Holding:
    id: str
    label: str
    name: str
    district: str
    value: float
    invested: float
    return_pct: float
    benchmark_return_pct: float
    expense_ratio: float = 0.0
    flags: list = field(default_factory=list)

    @property
    def excess_return(self):
        """Percentage points of return above (or below) the benchmark."""
        return self.return_pct - self.benchmark_return_pct

    @property
    def gain(self):
        return self.value - self.invested

    @property
    def worst_flag(self):
        """The most severe health-check flag, or None."""
        order = {"high": 3, "medium": 2, "low": 1}
        return max(self.flags, key=lambda f: order.get(f.severity, 0), default=None)


@dataclass
class District:
    id: str
    label: str
    holdings: list = field(default_factory=list)

    @property
    def value(self):
        return sum(h.value for h in self.holdings)


@dataclass
class Overlap:
    a: str
    b: str
    score: float


@dataclass
class Portfolio:
    name: str
    as_of: str
    currency: str
    districts: list
    overlaps: list

    @property
    def holdings(self):
        return [h for d in self.districts for h in d.holdings]

    @property
    def value(self):
        return sum(h.value for h in self.holdings)

    @property
    def invested(self):
        return sum(h.invested for h in self.holdings)

    @property
    def gain_pct(self):
        return (self.value - self.invested) / self.invested * 100 if self.invested else 0.0

    def weight(self, holding):
        return holding.value / self.value if self.value else 0.0

    def find(self, holding_id):
        return next((h for h in self.holdings if h.id == holding_id), None)


def load(path):
    with open(path) as fh:
        raw = json.load(fh)

    by_id = {}
    for spec in raw.get("districts", []):
        by_id[spec["id"]] = District(id=spec["id"], label=spec.get("label", spec["id"]))

    for h in raw["holdings"]:
        district_id = h["district"]
        # Tolerate holdings that name a district the header never declared.
        if district_id not in by_id:
            by_id[district_id] = District(id=district_id, label=district_id.upper())
        by_id[district_id].holdings.append(Holding(
            id=h["id"],
            label=h.get("label", h["id"])[:12],
            name=h.get("name", h["id"]),
            district=district_id,
            value=float(h["value"]),
            invested=float(h.get("invested", h["value"])),
            return_pct=float(h.get("return_pct", 0.0)),
            benchmark_return_pct=float(h.get("benchmark_return_pct", h.get("return_pct", 0.0))),
            expense_ratio=float(h.get("expense_ratio", 0.0) or 0.0),
            flags=[Flag(f["type"], f.get("severity", "low")) for f in h.get("flags", [])],
        ))

    districts = [d for d in by_id.values() if d.holdings]
    for d in districts:
        d.holdings.sort(key=lambda h: h.value, reverse=True)
    districts.sort(key=lambda d: d.value, reverse=True)

    known = {h.id for d in districts for h in d.holdings}
    overlaps = [
        Overlap(o["a"], o["b"], float(o["score"]))
        for o in raw.get("overlaps", [])
        if o["a"] in known and o["b"] in known and o["a"] != o["b"]
    ]

    return Portfolio(
        name=raw.get("portfolio_name", "Portfolio"),
        as_of=raw.get("as_of", ""),
        currency=raw.get("currency", "INR"),
        districts=districts,
        overlaps=overlaps,
    )


def format_money(amount, currency="INR"):
    """Compact money for on-screen labels (lakh/crore for INR)."""
    if currency == "INR":
        if amount >= 1e7:
            return f"INR {amount / 1e7:.2f} Cr"
        if amount >= 1e5:
            return f"INR {amount / 1e5:.2f} L"
        return f"INR {amount:,.0f}"
    symbol = {"USD": "$", "EUR": "E", "GBP": "GBP "}.get(currency, currency + " ")
    if amount >= 1e6:
        return f"{symbol}{amount / 1e6:.2f}M"
    if amount >= 1e3:
        return f"{symbol}{amount / 1e3:.1f}K"
    return f"{symbol}{amount:,.0f}"
