"""Hypothesis records and the run's refutation memory."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import List, Optional

#: The run's refutation memory — one row per refuted claim text, the most recent
#: :data:`REFUTED_LIMIT` distinct texts kept. Written beside the ledger.
REFUTED_FILE = "refuted.json"


REFUTED_LIMIT = 10


REFUTED_REASON = "sign"


def _signed_delta(metric, incumbent_metric, direction) -> Optional[float]:
    """The candidate's movement: positive when it beats the incumbent."""
    if metric is None or incumbent_metric is None:
        return None
    if direction == "lower":
        return float(incumbent_metric) - float(metric)
    if direction == "higher":
        return float(metric) - float(incumbent_metric)
    return None


def _sign_match(predict, delta) -> Optional[bool]:
    """Did the realised movement carry the predicted sign?

    ``None`` when either side is unmeasured or zero: a prediction of zero, or a
    movement of zero, has no sign to agree with, so nothing is scored.
    """
    if predict is None or delta is None:
        return None
    if float(predict) == 0 or float(delta) == 0:
        return None
    return (float(predict) > 0) == (float(delta) > 0)


def _hypothesis_record(
    claim: Optional[dict], metric, incumbent_metric, direction: str
) -> Optional[dict]:
    """The claim beside the result: what was predicted, and whether it held.

    A trial that stated no claim records ``None`` — a missing claim is reported
    as missing, never as a wrong one.
    """
    if claim is None:
        return None
    matched = _sign_match(
        claim.get("predict"), _signed_delta(metric, incumbent_metric, direction)
    )
    return {
        "text": claim.get("text") or "",
        "predict": claim.get("predict"),
        "falsified_if": claim.get("falsified_if"),
        "sign_match": matched,
        "calibration": "n/a" if matched is None else "sign",
    }


def _refuted_path(cfg) -> Path:
    return Path(cfg.state_dir) / REFUTED_FILE


def _read_refuted(path: Path) -> List[dict]:
    """The refutation memory; absent or unreadable reads as an empty one."""
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [
        row
        for row in (rows if isinstance(rows, list) else ())
        if isinstance(row, dict) and isinstance(row.get("text"), str)
    ]


def _record_refutation(cfg, text: str) -> None:
    """Remember a refuted claim: one row per text, counted, last ten distinct.

    The write is a temporary file renamed over the old one, so a reader never
    sees half a memory. A memory that cannot be written does not kill the run:
    the ledger is the record of truth, and this file is a hint.
    """
    path = _refuted_path(cfg)
    rows = _read_refuted(path)
    for row in rows:
        if row["text"] == text:
            row["count"] = int(row.get("count") or 0) + 1
            break
    else:
        rows.append({"text": text, "reason": REFUTED_REASON, "count": 1})
    rows = rows[-REFUTED_LIMIT:]
    tmp = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(
            json.dumps(rows, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        os.replace(tmp, path)
    except OSError:
        pass


def _record_settled_claim(cfg, event: dict) -> None:
    """Append a refutation for a settled trial whose result opposed its claim.

    Only a *recorded* event reaches here, and only a settled one carries a
    claim, so ``agent_error``, ``crash`` and ``guard_failed`` can neither append
    nor increment: a dead agent refuted nothing.
    """
    record = event.get("hypothesis")
    if not isinstance(record, dict):
        return
    if record.get("sign_match") is not False:
        return
    _record_refutation(cfg, str(record.get("text") or ""))
