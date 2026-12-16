"""SPEC §11.5: citation validation, markdown sanitization and streamed answer extraction."""

from __future__ import annotations

import json

import pytest

from codeatlas.ai.citations import (
    NOT_ESTABLISHED,
    ContextChunk,
    map_citation_ids,
    sanitize_markdown,
    validate_answer,
    validate_claim,
)
from codeatlas.ai.schemas import AnswerOut, ClaimOut
from codeatlas.ai.stream_json import AnswerTextExtractor

CTX = {
    "C1": ContextChunk(
        id="C1",
        path="shop/pricing.py",
        start_line=6,
        end_line=8,
        symbol="shop.pricing.apply_discount",
        commit="abc123",
        lines={
            6: "def apply_discount(amount: float) -> float:",
            7: '    """Apply the store-wide discount."""',
            8: "    return round(amount * (1 - DISCOUNT), 2)",
        },
    ),
    "C2": ContextChunk(
        id="C2",
        path="shop/services.py",
        start_line=10,
        end_line=12,
        symbol=None,
        commit="abc123",
        lines={10: "class OrderService:", 11: "    def place(self, order):", 12: "        pass"},
    ),
}


def answer(*claims: ClaimOut, insufficient: bool = False, md: str = "Answer.") -> AnswerOut:
    return AnswerOut(answer_markdown=md, claims=list(claims), insufficient_evidence=insufficient)


def validate(out: AnswerOut) -> object:
    return validate_answer(out, CTX, searched=["q"], provider="mock", model="m", cached=False)


def test_supported_claim_maps_and_narrows_citation() -> None:
    result = validate(
        answer(
            ClaimOut(text="`round` is applied to the result", kind="repository", citations=["C1"])
        )
    )
    claim = result.claims[0]  # type: ignore[attr-defined]
    assert claim.validation == "supported"
    cit = claim.citations[0]
    assert (cit.path, cit.start_line, cit.end_line) == ("shop/pricing.py", 8, 8)
    assert cit.symbol == "shop.pricing.apply_discount"
    assert cit.commit == "abc123"
    assert result.insufficient_evidence is False  # type: ignore[attr-defined]
    assert result.validation.supported == 1  # type: ignore[attr-defined]


def test_fabricated_citation_is_removed_and_flagged_unsupported() -> None:
    result = validate(
        answer(
            ClaimOut(text="Orders are emailed", kind="repository", citations=["C99"]),
            md="Orders are emailed [C99] and priced [C1].",
        )
    )
    claim = result.claims[0]  # type: ignore[attr-defined]
    assert claim.validation == "unsupported"
    assert claim.citations == []
    assert any("C99" in n for n in claim.validation_notes)
    assert "[C99]" not in result.answer_markdown  # type: ignore[attr-defined]
    assert "[C1]" in result.answer_markdown  # type: ignore[attr-defined]
    assert result.validation.removed_citation_ids == ["C99"]  # type: ignore[attr-defined]
    # No claim survived validation: the answer says the source does not establish it.
    assert result.insufficient_evidence is True  # type: ignore[attr-defined]
    assert result.missing == NOT_ESTABLISHED  # type: ignore[attr-defined]


def test_mixed_valid_and_unknown_ids_keep_the_valid_one() -> None:
    result = validate(
        answer(
            ClaimOut(text="`OrderService` places orders", kind="repository", citations=["C2", "C7"])
        )
    )
    claim = result.claims[0]  # type: ignore[attr-defined]
    assert claim.validation == "unsupported"
    assert result.insufficient_evidence  # type: ignore[attr-defined]
    assert [c.id for c in claim.citations] == ["C2"]
    assert "C7" in result.validation.removed_citation_ids  # type: ignore[attr-defined]


def test_out_of_range_lines_are_clamped() -> None:
    result = validate(
        answer(ClaimOut(text="the discount is applied", kind="repository", citations=["C1:2-40"]))
    )
    claim = result.claims[0]  # type: ignore[attr-defined]
    cit = claim.citations[0]
    assert (cit.start_line, cit.end_line) == (6, 8)
    assert any("clamped" in n for n in claim.validation_notes)
    inside = validate(
        answer(ClaimOut(text="the docstring", kind="repository", citations=["[C1:L7]"]))
    )
    assert inside.claims[0].citations[0].start_line == 7  # type: ignore[attr-defined]


def test_weak_unverified_and_general_claims() -> None:
    result = validate(
        answer(
            ClaimOut(text="`send_email` is called", kind="repository", citations=["C1"]),
            ClaimOut(text="Discounts are cached", kind="repository", citations=[]),
            ClaimOut(text="Rounding avoids float noise", kind="general", citations=[]),
        )
    )
    weak, unverified, general = result.claims  # type: ignore[attr-defined]
    assert weak.validation == "weakly_supported"
    assert "`send_email`" in weak.validation_notes[0]
    assert unverified.validation == "unverified"
    assert general.validation == "general"
    assert "General programming knowledge" in general.validation_notes
    stats = result.validation  # type: ignore[attr-defined]
    assert (stats.weakly_supported, stats.unverified, stats.general, stats.claims) == (1, 1, 1, 3)
    assert result.insufficient_evidence is False  # type: ignore[attr-defined]


def test_cited_path_counts_as_lexical_support() -> None:
    result = validate(
        answer(ClaimOut(text="Pricing lives in `pricing.py`", kind="repository", citations=["C1"]))
    )
    assert result.claims[0].validation == "supported"  # type: ignore[attr-defined]


def test_model_reported_insufficient_evidence() -> None:
    out = AnswerOut(
        answer_markdown="Not shown.",
        claims=[],
        insufficient_evidence=True,
        missing="No retry policy appears in the excerpts.",
    )
    result = validate(out)
    assert result.insufficient_evidence is True  # type: ignore[attr-defined]
    assert result.missing == "No retry policy appears in the excerpts."  # type: ignore[attr-defined]


def test_markdown_sanitization() -> None:
    text = (
        "See ![x](https://evil.example/leak?d=secret) and [docs](https://example.com) "
        "and [click](javascript:alert(1)) <javascript:alert(2)> data:text/html,<b>"
    )
    clean, removed = sanitize_markdown(text, ["C1"])
    assert "evil.example" not in clean
    assert "![" not in clean
    assert "[docs](https://example.com)" in clean
    assert "javascript:" not in clean.lower()
    assert "data:" not in clean
    assert removed == []


def test_map_citation_ids() -> None:
    cits = map_citation_ids(["C2", "C5"], CTX)
    assert [c.id for c in cits] == ["C2"]


@pytest.mark.parametrize("size", [1, 3, 7, 50])
def test_answer_text_extractor_streams_decoded_text(size: int) -> None:
    payload = json.dumps(
        {
            "answer_markdown": 'Line "one"\nLine \\two\\ café \U0001f600 end',
            "claims": [],
        }
    )
    extractor = AnswerTextExtractor()
    out = "".join(extractor.feed(payload[i : i + size]) for i in range(0, len(payload), size))
    assert out == 'Line "one"\nLine \\two\\ café \U0001f600 end'
    assert extractor.done
    assert extractor.raw == payload


def test_answer_text_extractor_without_answer_field() -> None:
    extractor = AnswerTextExtractor()
    assert extractor.feed('{"claims": []}') == ""
    assert not extractor.done


def test_lexical_support_uses_the_final_range_and_whole_identifiers() -> None:

    ctx = {"C1": ContextChunk("C1", "helper.py", 1, 2, None, None, {1: "other()", 2: "helper()"})}
    for identifier, cid in (("helper", "C1:1"), ("help", "C1:2")):
        claim, _ = validate_claim(
            ClaimOut(text=f"Calls `{identifier}`", kind="repository", citations=[cid]), ctx
        )
        assert claim.validation == "weakly_supported"


def test_unreasonably_large_citation_is_rejected_without_integer_conversion() -> None:

    raw = ClaimOut.model_construct(
        text="Observed.", kind="repository", citations=["C1:" + "9" * 5000]
    )
    claim, removed = validate_claim(raw, CTX)
    assert claim.validation == "unsupported"
    assert removed
