"""The arena's record chain — every record seals the one before it.

A scoreboard is a JSON file, and a JSON file is a claim: nothing in it says
which record came before it, or which rules priced the round it describes. An
edit after settlement reads exactly like the round, and "which rules was this
played under" has no answer at all. This module is the seal, not the record. It
links a record to its predecessor, hashes the rules in force, folds a closed
list into one Merkle root and re-walks the chain to name the first place the
story stops hanging together.

Four choices a reader of this file needs, because each one is a refusal:

* ``prev_sha256`` is inside the hashed text. A seal that excluded itself could
  be re-pointed after the fact without changing any other byte, so editing
  either the link or the payload now breaks the link it belongs to as well as
  the one after it.
* The bytes hashed are canonical JSON — sorted keys, compact separators, UTF-8
  without escaping — so a hash depends on what a record says, not how a writer
  laid it out. A re-indented record is the same record.
* ``rules_sha256`` is taken over the *parsed* rules object, so a whitespace-only
  edit is not a rule change while moving one value is. What changes the hash is
  what changes play.
* A closed chain ends with a close record carrying the count, the Merkle root
  of the records it covers and — when the builder was given one — the digest of
  the rules preset they were played under. The links alone cannot protect the
  tail — nothing follows the last record to disagree with it — so a truncated
  tail is caught by the close's own count and root, and a chain that lost its
  close is truncated too.

The chain proves no more than its own consistency. Whoever edits a payload can
re-seal every link, recompute the close's count and root, and ``verify`` will
pass the result: a self-consistent forgery is still self-consistent. Catching
that needs a digest kept outside the record — the close root published where
the writer cannot rewrite it, passed here as ``expected_root``, or a rebuild
from the sources the chain claims to summarise, which is what ``play.py chain
--check`` does. ``expected_rules_sha256`` is the same anchor for the preset.

Pure by construction: stdlib only, no file, process, clock or environment
access, so a chain verifies the same way on every machine.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping, Sequence

#: The kind a closing record carries: the one record nothing follows.
CLOSE = "close"


def canonical(value: Any) -> str:
    """The one text two parties can agree a hash over: sorted, compact, UTF-8.

    Sorted keys make a hash independent of the writer's key order, and the
    compact separators make it independent of indentation, so two records that
    say the same thing hash the same.
    """
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )


def sha256_text(text: str) -> str:
    """The sha256 of one UTF-8 string, as 64 lowercase hex characters."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def record_sha256(record: Mapping[str, Any]) -> str:
    """A record's own hash, over its canonical text and its link field.

    ``prev_sha256`` is inside the hashed text deliberately: a seal that
    excluded itself could be re-pointed without touching the record, and the
    re-pointed seal would still hash as the hash it claimed.
    """
    return sha256_text(canonical(dict(record)))


def rules_sha256(rules_obj: Any) -> str:
    """The rules in force: sha256 over the PARSED rules object's canonical text.

    Parsed rather than read as source, so re-indenting a rules file is not a
    rule change while moving one value is. ``play.py`` passes the example's
    parsed ``GAME`` dict; a live game would pass the object its referee loads.
    """
    return sha256_text(canonical(rules_obj))


def link(
    record: Mapping[str, Any], prev_sha256: str | None = None
) -> tuple[dict[str, Any], str]:
    """A copy of ``record`` sealed to its predecessor, and its digest.

    ``prev_sha256`` is ``None`` for the first record of a chain, and that null
    is the only place a null is legal. The caller's mapping is untouched: a
    record already carrying a link is re-sealed, not trusted.
    """
    sealed = dict(record)
    sealed["prev_sha256"] = prev_sha256
    return sealed, record_sha256(sealed)


def _leaf(value: Any) -> bytes:
    """A sha256 digest's 32 raw bytes, refusing anything that is not one."""
    if not isinstance(value, str):
        raise ValueError(f"{value!r} is not a sha256 hex digest")
    try:
        raw = bytes.fromhex(value)
    except ValueError as exc:
        raise ValueError(f"{value!r} is not a sha256 hex digest") from exc
    if len(raw) != 32:
        raise ValueError(f"{value!r} is not a sha256 hex digest")
    return raw


def merkle_root(digests: Sequence[str]) -> str:
    """The root of a binary Merkle tree whose leaves are the record hashes.

    Leaves keep their order, so the same records in a different order have a
    different root. An odd node is paired with itself, which makes three leaves
    ``H(H(a, b), H(c, c))`` and a single leaf its own root. An empty list is the
    root of no bytes, ``sha256(b"")``, so "nothing to fold" is still a root a
    close can carry.
    """
    level = [_leaf(value) for value in digests]
    if not level:
        return hashlib.sha256(b"").hexdigest()
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        level = [
            hashlib.sha256(level[index] + level[index + 1]).digest()
            for index in range(0, len(level), 2)
        ]
    return level[0].hex()


def build(
    payloads: Sequence[Mapping[str, Any]],
    rules_sha256: str | None = None,
) -> list[dict[str, Any]]:
    """Seal ``payloads`` in order and close the chain over them.

    One call builds the whole list ``verify`` reads: each payload linked to the
    record before it, then a close carrying the count and the Merkle root of
    everything it covers. ``rules_sha256``, when given, rides on the close as
    the digest of the preset the records were played under; absent, the close
    makes no claim about the rules rather than claiming a null one. The close
    is a record like any other — linked, and hashed with its own fields inside
    — so a close edited to match a shorter chain still has to hash to the
    digest its predecessor's successor expects.
    """
    records: list[dict[str, Any]] = []
    previous: str | None = None
    for payload in payloads:
        sealed, previous = link(payload, previous)
        records.append(sealed)
    close_fields: dict[str, Any] = {
        "kind": CLOSE,
        "count": len(records),
        "merkle_root": merkle_root(
            [record_sha256(record) for record in records]
        ),
    }
    if rules_sha256 is not None:
        close_fields["rules_sha256"] = rules_sha256
    close, _ = link(close_fields, previous)
    records.append(close)
    return records


def verify(
    records: Sequence[Mapping[str, Any]],
    *,
    expected_root: str | None = None,
    expected_rules_sha256: str | None = None,
) -> str | None:
    """Walk a chain; ``None`` when it holds, else the first break and why.

    Every record is checked in order: a record that is not an object, or whose
    payload cannot be canonical JSON, is a break; a close anywhere but the end
    is a break; and a ``prev_sha256`` that is absent or is not the
    predecessor's digest is a break — which is how an edited record, a deleted
    one and a reordered pair are all named, at the first index where the story
    stops hanging together. The first record's link is null and nothing else's
    may be. A ``prev_sha256`` that only differs from the recorded one re-points
    the link and is caught the same way.

    The tail is checked last and differently. A chain with no close is
    truncated, and a close whose ``count`` or ``merkle_root`` does not cover the
    records before it is a tail that was shortened or edited. The message always
    names an index: the record carrying the fault, or the position where a
    missing close belongs.

    ``expected_root`` and ``expected_rules_sha256`` are anchors a caller who
    kept a copy outside the record can supply: the close's Merkle root and the
    preset digest a published record carries. They are the only thing that
    catches a payload edited and re-sealed consistently — without them this
    walk accepts any chain that agrees with itself.
    """
    records = list(records)
    if not records:
        return "index 0: the chain is empty; a closed chain ends with a close"
    hashes: list[str] = []
    previous: str | None = None
    for index, record in enumerate(records):
        if not isinstance(record, Mapping):
            return f"index {index}: a chain record is a JSON object"
        if record.get("kind") == CLOSE and index != len(records) - 1:
            return f"index {index}: a close ends the chain"
        if "prev_sha256" not in record or record["prev_sha256"] != previous:
            if index == 0:
                return (
                    "index 0: the first record's prev_sha256 must be null, "
                    f"not {record.get('prev_sha256')!r}"
                )
            return (
                f"index {index}: prev_sha256 does not seal index {index - 1}"
            )
        try:
            previous = record_sha256(record)
        except (TypeError, ValueError) as exc:
            return f"index {index}: the record is not canonical JSON ({exc})"
        hashes.append(previous)
    close = records[-1]
    if close.get("kind") != CLOSE:
        return (
            f"index {len(records)}: the chain ends without a close; its tail "
            "is truncated"
        )
    count = close.get("count")
    if not isinstance(count, int) or isinstance(count, bool):
        return (
            f"index {len(records) - 1}: the close counts {count!r} records, "
            "not a whole number"
        )
    if count != len(records) - 1:
        return (
            f"index {len(records) - 1}: the close counts {count} records, the "
            f"chain holds {len(records) - 1}"
        )
    root = close.get("merkle_root")
    if root != merkle_root(hashes[:-1]):
        return (
            f"index {len(records) - 1}: merkle_root does not cover the "
            f"{len(records) - 1} records it closes"
        )
    if expected_root is not None and root != expected_root:
        return (
            f"index {len(records) - 1}: merkle_root does not match the "
            "published digest; the chain was re-sealed"
        )
    if (
        expected_rules_sha256 is not None
        and close.get("rules_sha256") != expected_rules_sha256
    ):
        return (
            f"index {len(records) - 1}: rules_sha256 does not match the "
            "rules in force"
        )
    return None
