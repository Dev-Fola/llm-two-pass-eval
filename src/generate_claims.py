"""Generate synthetic insurance-claim estimate pairs with known discrepancies.

Each claim has a contractor estimate and an adjuster estimate for the same job.
The adjuster estimate is a copy of the contractor's with planted changes:
missing line items, reduced quantities, lower unit prices, and occasionally an
item only the adjuster included. Because every change is planted, the correct
answer (ground truth) is known exactly, so model output can be scored
automatically.

All data is fictional.
"""
from __future__ import annotations

import argparse
import json
import random
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

# (code, description, unit, typical_qty_range, typical_unit_price_range)
CATALOG = [
    ("WTR-EXT", "Water extraction from floor", "SF", (200, 1800), (0.85, 1.40)),
    ("WTR-DHU", "Dehumidifier, per 24 hr period", "EA", (4, 18), (68.00, 92.00)),
    ("WTR-AMV", "Air mover, per 24 hr period", "EA", (12, 60), (24.00, 36.00)),
    ("WTR-ANT", "Apply antimicrobial agent", "SF", (200, 1800), (0.24, 0.45)),
    ("WTR-MON", "Moisture monitoring, per day", "DA", (3, 6), (55.00, 85.00)),
    ("DRY-RMV", "Remove drywall, wet, up to 2 ft", "LF", (40, 260), (2.10, 3.60)),
    ("DRY-INS", "Install drywall, 1/2 in, hung and taped", "SF", (120, 900), (2.25, 3.40)),
    ("DRY-TXT", "Texture drywall, light orange peel", "SF", (120, 900), (0.55, 0.95)),
    ("PNT-WAL", "Paint walls, two coats", "SF", (300, 2400), (0.95, 1.45)),
    ("PNT-TRM", "Paint baseboard trim", "LF", (60, 400), (1.20, 1.90)),
    ("BSB-RMV", "Remove baseboard", "LF", (60, 400), (0.55, 0.95)),
    ("BSB-INS", "Install baseboard, 3-1/4 in MDF", "LF", (60, 400), (2.80, 4.20)),
    ("FLR-RMV", "Remove carpet and pad", "SF", (150, 1200), (0.45, 0.80)),
    ("FLR-LVP", "Install luxury vinyl plank", "SF", (150, 1200), (4.90, 7.20)),
    ("FLR-UND", "Install underlayment", "SF", (150, 1200), (0.60, 1.10)),
    ("INS-RMV", "Remove wet insulation", "SF", (40, 400), (0.70, 1.10)),
    ("INS-BAT", "Install batt insulation, R-13", "SF", (40, 400), (0.95, 1.45)),
    ("CAB-DTC", "Detach and reset base cabinets", "LF", (6, 24), (38.00, 62.00)),
    ("CTN-MSK", "Containment barrier, poly", "SF", (60, 300), (0.75, 1.30)),
    ("DMP-HAL", "Debris haul-off, per load", "EA", (1, 4), (165.00, 245.00)),
    ("CLN-FIN", "Final cleaning, construction", "SF", (300, 2000), (0.18, 0.32)),
    ("CON-MOV", "Contents move out and reset", "HR", (2, 10), (45.00, 70.00)),
    ("ELC-OUT", "Detach and reset outlets", "EA", (4, 20), (14.00, 24.00)),
    ("DOR-CAS", "Remove and replace door casing", "LF", (16, 80), (3.10, 4.80)),
]

ADJUSTER_ONLY_POOL = [
    ("SUP-FEE", "Supervision fee", "HR", (1, 4), (55.00, 75.00)),
    ("EQP-DEC", "Equipment decontamination", "EA", (1, 3), (40.00, 65.00)),
]


def _money(x: float) -> float:
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def line_amount(item: dict) -> float:
    """Quantity x unit price, rounded to cents (half up). The single source of truth."""
    amt = Decimal(str(item["qty"])) * Decimal(str(item["unit_price"]))
    return float(amt.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def make_claim(rng: random.Random, claim_id: str) -> dict:
    n_items = rng.randint(14, 22)
    picks = rng.sample(CATALOG, n_items)
    contractor = []
    for code, desc, unit, (qlo, qhi), (plo, phi) in picks:
        qty = rng.randint(qlo, qhi) if unit in ("EA", "DA", "HR") else _money(rng.uniform(qlo, qhi))
        price = _money(rng.uniform(plo, phi))
        contractor.append({"code": code, "description": desc, "unit": unit,
                           "qty": qty, "unit_price": price})

    adjuster = [dict(i) for i in contractor]
    codes = [i["code"] for i in contractor]
    shuffled = codes[:]
    rng.shuffle(shuffled)

    n_missing = rng.randint(1, 3)
    n_qty = rng.randint(1, 3)
    n_price = rng.randint(0, 2)
    missing = set(shuffled[:n_missing])
    qty_cut = set(shuffled[n_missing:n_missing + n_qty])
    price_cut = set(shuffled[n_missing + n_qty:n_missing + n_qty + n_price])

    for item in adjuster:
        if item["code"] in qty_cut:
            factor = rng.uniform(0.45, 0.85)
            item["qty"] = max(1, round(item["qty"] * factor)) if item["unit"] in ("EA", "DA", "HR") \
                else _money(item["qty"] * factor)
        if item["code"] in price_cut:
            item["unit_price"] = _money(item["unit_price"] * rng.uniform(0.70, 0.90))
    adjuster = [i for i in adjuster if i["code"] not in missing]

    adjuster_only = None
    if rng.random() < 0.3:
        code, desc, unit, (qlo, qhi), (plo, phi) = rng.choice(ADJUSTER_ONLY_POOL)
        adjuster_only = {"code": code, "description": desc, "unit": unit,
                         "qty": rng.randint(qlo, qhi), "unit_price": _money(rng.uniform(plo, phi))}
        adjuster.append(adjuster_only)

    rng.shuffle(adjuster)  # adjusters rarely list items in the same order

    expected = []
    c_by = {i["code"]: i for i in contractor}
    a_by = {i["code"]: i for i in adjuster}
    for code in sorted(set(c_by) | set(a_by)):
        c_amt = line_amount(c_by[code]) if code in c_by else 0.0
        a_amt = line_amount(a_by[code]) if code in a_by else 0.0
        if abs(c_amt - a_amt) < 0.005:
            continue
        if code not in a_by:
            kind = "missing"
        elif code not in c_by:
            kind = "adjuster_only"
        elif code in qty_cut and code in price_cut:
            kind = "quantity_and_price"
        elif code in qty_cut:
            kind = "quantity"
        else:
            kind = "price"
        expected.append({"code": code, "type": kind, "contractor_amount": c_amt,
                         "adjuster_amount": a_amt, "difference": _money(Decimal(str(c_amt)) - Decimal(str(a_amt)))})

    return {
        "claim_id": claim_id,
        "contractor_estimate": contractor,
        "adjuster_estimate": adjuster,
        "ground_truth": {
            "discrepancies": expected,
            "total_difference": _money(sum(Decimal(str(d["difference"])) for d in expected)),
        },
    }


def generate(n: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    return [make_claim(rng, f"CLM-{i + 1:03d}") for i in range(n)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=25)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--out", default="data/claims.json")
    args = ap.parse_args()
    claims = generate(args.n, args.seed)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(claims, indent=2))
    n_disc = sum(len(c["ground_truth"]["discrepancies"]) for c in claims)
    print(f"Wrote {len(claims)} claims with {n_disc} planted discrepancies to {args.out}")


if __name__ == "__main__":
    main()
