"""PRD 32. IDs: AC-LPD-020..024 — the record chain, without a subprocess.

``chain.py`` is not a package module, so it is loaded by path with
``importlib.util.spec_from_file_location``. The chain is pure: a list of plain
dicts in, a digest or a named break out, which is what makes a chain verify the
same way on every machine.
"""

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

CHAIN_PATH = (
    Path(__file__).resolve().parents[2]
    / "autoresearch"
    / "contract"
    / "examples"
    / "arena"
    / "chain.py"
)


def _load_chain():
    spec = importlib.util.spec_from_file_location("arena_chain_tests",
                                                  CHAIN_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


chain = _load_chain()


def _payloads():
    """Four settleable records: enough for an interior edit to be named."""
    return [
        {"kind": "round", "round": number, "payoff": [number, number]}
        for number in (1, 2, 3, 4)
    ]


def _hash(left, right):
    """`sha256(left || right)` over two raw digests, as hex."""
    return hashlib.sha256(left + right).hexdigest()


# --- AC-LPD-020 ---


def test_ac_lpd_020_canonical_is_key_order_independent():
    """AC-LPD-020: one dict's text does not depend on the order it was built.

    Nested objects are canonical too, so a record that nests a game dict hashes
    the same however the writer happened to insert its keys.
    """
    first = {"b": 2, "a": {"y": [1, 2], "x": "text"}}
    second = json.loads('{"a": {"x": "text", "y": [1, 2]}, "b": 2}')
    assert chain.canonical(first) == chain.canonical(second)
    assert chain.canonical(first) == '{"a":{"x":"text","y":[1,2]},"b":2}'
    assert chain.record_sha256(first) == chain.record_sha256(second)
    # A list is ordered: two lists of the same items differ.
    assert chain.canonical({"a": [1, 2]}) != chain.canonical({"a": [2, 1]})


# --- AC-LPD-021 ---


def test_ac_lpd_021_prev_sha256_is_inside_the_hash():
    """AC-LPD-021: the link is hashed, so re-pointing it changes the digest.

    The same payload sealed to two predecessors has two digests, and the digest
    is not the digest of the payload alone — editing either field breaks the
    link a successor would check.
    """
    payload = {"kind": "round", "round": 2, "payoff": [1.0, 1.0]}
    first, digest_first = chain.link(payload, None)
    second, digest_second = chain.link(payload, "0" * 64)
    assert first["prev_sha256"] is None and second["prev_sha256"] == "0" * 64
    assert digest_first == chain.record_sha256(first)
    assert digest_second == chain.record_sha256(second)
    assert digest_first != digest_second
    assert digest_first != chain.sha256_text(chain.canonical(payload))
    # Re-pointing a sealed record without re-sealing it breaks the digest too.
    repointed = dict(first, prev_sha256="f" * 64)
    assert chain.record_sha256(repointed) != digest_first
    # The caller's payload is untouched: sealing is a copy.
    assert "prev_sha256" not in payload


# --- AC-LPD-022 ---


def test_ac_lpd_022_rules_hash_ignores_layout_and_tracks_values():
    """AC-LPD-022: whitespace is not a rule change; a moved value is."""
    pretty = '{\n  "floor": 0.01,\n  "name": "iris"\n}\n'
    compact = '{"name":"iris",  "floor": 0.01}'
    assert chain.rules_sha256(json.loads(pretty)) == chain.rules_sha256(
        json.loads(compact))
    moved = json.loads(pretty)
    moved["floor"] = 0.02
    assert chain.rules_sha256(moved) != chain.rules_sha256(json.loads(pretty))
    renamed = json.loads(pretty)
    renamed["name"] = "iris-knn"
    assert chain.rules_sha256(renamed) != chain.rules_sha256(json.loads(pretty))


# --- AC-LPD-023 ---


def test_ac_lpd_023_merkle_root_is_deterministic_and_ordered():
    """AC-LPD-023: the same leaves fold alike; order is part of the root."""
    leaves = [chain.sha256_text(text) for text in ("a", "b", "c")]
    root = chain.merkle_root(leaves)
    assert root == chain.merkle_root(list(leaves))
    assert root != chain.merkle_root(list(reversed(leaves)))
    # Three leaves: the odd node is paired with itself.
    expected = _hash(
        bytes.fromhex(_hash(bytes.fromhex(leaves[0]),
                            bytes.fromhex(leaves[1]))),
        bytes.fromhex(_hash(bytes.fromhex(leaves[2]),
                            bytes.fromhex(leaves[2]))),
    )
    assert root == expected
    # A single leaf is its own root, and no leaves is the root of no bytes.
    assert chain.merkle_root([leaves[0]]) == leaves[0]
    assert chain.merkle_root([]) == hashlib.sha256(b"").hexdigest()


# --- AC-LPD-024 ---


def test_ac_lpd_024_an_intact_chain_verifies():
    """AC-LPD-024: a built chain verifies, and its close covers every record."""
    records = chain.build(_payloads())
    assert chain.verify(records) is None
    close = records[-1]
    assert close["kind"] == chain.CLOSE
    assert close["count"] == 4
    assert close["merkle_root"] == chain.merkle_root(
        [chain.record_sha256(record) for record in records[:-1]])
    # A close with a null link is the only legal null: the first record's.
    assert records[0]["prev_sha256"] is None


def test_ac_lpd_024_verify_names_the_first_break():
    """AC-LPD-024: edit, deletion, reorder, truncation all name an index."""
    records = chain.build(_payloads())

    edited = chain.build(_payloads())
    edited[1]["payoff"] = [99.0, 99.0]
    assert "index 2" in chain.verify(edited)

    deleted = chain.build(_payloads())
    del deleted[1]
    assert "index 1" in chain.verify(deleted)

    reordered = chain.build(_payloads())
    reordered[1], reordered[2] = reordered[2], reordered[1]
    assert "index 1" in chain.verify(reordered)

    truncated = chain.build(_payloads())
    assert "index 4" in chain.verify(truncated[:-1])
    assert "close" in chain.verify(truncated[:-1])

    # A tail shortened with its close: the last record is not a close.
    short = chain.build(_payloads())[:3]
    assert "index 3" in chain.verify(short)

    # The FIRST break wins: an edit at 1 is reported before an edit at 3.
    twice = chain.build(_payloads())
    twice[1]["payoff"] = [99.0, 99.0]
    twice[3]["payoff"] = [99.0, 99.0]
    assert "index 2" in chain.verify(twice)

    # An empty chain is refused, not read as intact.
    assert chain.verify([]) is not None


def test_ac_lpd_024_an_edited_close_count_is_named():
    """AC-LPD-024: the close's own count is a check, not a decoration.

    Nothing follows the close to disagree with it, so an edited ``count`` must
    be caught by the close itself — otherwise a chain could claim to cover a
    different number of records than it holds.
    """
    records = chain.build(_payloads())
    records[-1]["count"] = 3
    problem = chain.verify(records)
    assert problem is not None
    assert "index 4" in problem
    assert "counts 3" in problem


def test_ac_lpd_024_an_edited_tail_with_a_relinked_close_is_named():
    """AC-LPD-024: re-pointing the close's link does not hide an edited tail.

    The last data record is edited and the close is re-pointed at it, so every
    link holds. Only the close's Merkle root still covers the records that
    were there, which is what names the break.
    """
    records = chain.build(_payloads())
    records[-2]["payoff"] = [99.0, 99.0]
    records[-1]["prev_sha256"] = chain.record_sha256(records[-2])
    problem = chain.verify(records)
    assert problem is not None
    assert "index 4" in problem
    assert "merkle_root" in problem


def test_ac_lpd_024_a_non_canonical_record_is_named_not_raised():
    """AC-LPD-024: a record that cannot be canonical JSON is a break, not a
    traceback — ``verify`` reports, it never raises on bad input."""
    records = chain.build(_payloads())
    records[1]["payoff"] = {1, 2}
    problem = chain.verify(records)
    assert problem is not None
    assert "index 1" in problem
    assert "canonical JSON" in problem


def test_ac_lpd_024_a_non_null_first_link_is_named_without_index_minus_one():
    """AC-LPD-024: the first record's link is null, and a fault names index 0.

    The message must not talk about the record before the first one: there is
    none.
    """
    records = chain.build(_payloads())
    records[0]["prev_sha256"] = "0" * 64
    problem = chain.verify(records)
    assert problem is not None
    assert "index 0" in problem
    assert "index -1" not in problem
    assert "null" in problem


def test_ac_lpd_022_the_close_carries_the_rules_preset_hash():
    """AC-LPD-022: the close names the rules the records were played under.

    ``build`` takes the preset's digest and the close carries it, so a check
    can compare the rules in force; a chain built without a preset makes no
    such claim rather than claiming a null one.
    """
    digest = chain.rules_sha256({"floor": 0.01, "iteration_cap": 6})
    records = chain.build(_payloads(), rules_sha256=digest)
    assert records[-1]["rules_sha256"] == digest
    assert chain.verify(records) is None
    assert chain.verify(records, expected_rules_sha256=digest) is None
    moved = chain.rules_sha256({"floor": 0.02, "iteration_cap": 6})
    problem = chain.verify(records, expected_rules_sha256=moved)
    assert problem is not None
    assert "rules_sha256" in problem
    assert "index 4" in problem
    assert "rules_sha256" not in chain.build(_payloads())[-1]


def test_ac_lpd_024_a_resealed_chain_needs_an_anchor_to_be_caught():
    """AC-LPD-024: ``verify`` alone accepts a chain that re-seals itself.

    A writer who edits a payload and recomputes every link and the close's
    root produces a self-consistent chain. Only a digest kept outside the
    record — a published close root — tells it from the original; the
    rebuild in ``play.py chain --check`` is the other way to notice.
    """
    records = chain.build(_payloads())
    anchor = records[-1]["merkle_root"]
    records[1]["payoff"] = [99.0, 99.0]
    previous = None
    for record in records:
        record["prev_sha256"] = previous
        previous = chain.record_sha256(record)
    records[-1]["count"] = len(records) - 1
    records[-1]["merkle_root"] = chain.merkle_root(
        [chain.record_sha256(record) for record in records[:-1]])
    assert chain.verify(records) is None, "the attack is self-consistent"
    problem = chain.verify(records, expected_root=anchor)
    assert problem is not None
    assert "published" in problem
