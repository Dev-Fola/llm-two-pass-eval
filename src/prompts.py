"""Prompts for the drafter (pass 1) and the auditor (pass 2)."""
from __future__ import annotations

SCHEMA = """{
  "discrepancies": [
    {
      "code": "<line item code>",
      "type": "missing (in contractor estimate only) | adjuster_only (in adjuster estimate only) | quantity | price | quantity_and_price",
      "contractor_amount": <number, contractor qty x unit price, 0 if absent>,
      "adjuster_amount": <number, adjuster qty x unit price, 0 if absent>,
      "difference": <number, contractor_amount minus adjuster_amount>
    }
  ],
  "total_difference": <number, sum of all differences>
}"""


def render_estimate(items: list[dict]) -> str:
    lines = ["CODE | DESCRIPTION | UNIT | QTY | UNIT PRICE"]
    for i in items:
        lines.append(f"{i['code']} | {i['description']} | {i['unit']} | {i['qty']} | {i['unit_price']:.2f}")
    return "\n".join(lines)


def draft_prompt(claim: dict) -> str:
    return f"""You are a senior insurance claims consultant reviewing a property damage claim.

Compare the CONTRACTOR estimate with the ADJUSTER estimate line by line, matching
items by CODE (the two lists are in different orders). Report every line item
whose dollar amount differs between the two estimates. A line amount is
quantity x unit price, rounded to the nearest cent.

Rules:
- Use only figures that appear in the estimates. Never invent items or numbers.
- Do not report items whose amounts are identical.
- Return ONLY valid JSON matching this schema:
{SCHEMA}

CONTRACTOR ESTIMATE
{render_estimate(claim['contractor_estimate'])}

ADJUSTER ESTIMATE
{render_estimate(claim['adjuster_estimate'])}
"""


def audit_prompt(claim: dict, draft_json: str) -> str:
    return f"""You are a senior insurance claims auditor. A junior analyst compared the two
estimates below and produced the DRAFT. Your job is to find and fix its mistakes.

Check the draft against the source estimates:
1. Recompute every line amount (quantity x unit price) and every difference yourself.
2. Remove any reported item that is not actually different, or does not exist.
3. Add any differing item the draft missed. Match items by CODE.
4. Correct each item's type.
5. Recompute total_difference as the exact sum of the corrected differences.

Return ONLY the corrected, final JSON in the same schema:
{SCHEMA}

CONTRACTOR ESTIMATE
{render_estimate(claim['contractor_estimate'])}

ADJUSTER ESTIMATE
{render_estimate(claim['adjuster_estimate'])}

DRAFT
{draft_json}
"""
