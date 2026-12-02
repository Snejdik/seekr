"""Testy pro BM25 algoritmus."""

from __future__ import annotations

import math

import pytest

from semestralni_prace.ranking.bm25 import bm25_score, compute_idf, rank_documents
from semestralni_prace.ranking.errors import RankingError


def test_bm25_against_manual_calculation() -> None:
    """Overi BM25 vypocet a poradi oproti rucne spocitanym hodnotam na 3 "dokumentech"."""
    doc_term_freqs = {
        "d1.txt": {"kočka": 1, "leze": 1, "dírou": 1},
        "d2.txt": {"pes": 2, "leze": 1, "oknem": 1},
        "d3.txt": {"kočka": 1, "a": 1, "pes": 1},
    }
    doc_lengths = {"d1.txt": 3, "d2.txt": 4, "d3.txt": 3}
    doc_freqs = {"kočka": 2, "leze": 2, "dírou": 1, "pes": 2, "oknem": 1, "a": 1}
    avg_dl = 10 / 3

    results = rank_documents(
        query_terms=["pes"],
        candidate_paths=["d1.txt", "d2.txt", "d3.txt"],
        doc_term_freqs=doc_term_freqs,
        doc_freqs=doc_freqs,
        doc_lengths=doc_lengths,
        avg_doc_length=avg_dl,
        total_docs=3,
    )

    assert [r.path for r in results] == ["d2.txt", "d3.txt", "d1.txt"]

    expected_idf = math.log(1.0 + 1.5 / 2.5)
    expected_d2 = expected_idf * (5.0 / 3.725)
    expected_d3 = expected_idf * (2.5 / 2.3875)

    assert results[0].score == pytest.approx(expected_d2, rel=1e-6)
    assert results[1].score == pytest.approx(expected_d3, rel=1e-6)
    assert results[2].score == 0.0


def test_rank_documents_tie_breaking_is_stable() -> None:
    """V pripade rovnosti skore se dokumenty seradi abecedne podle cesty."""
    doc_term_freqs = {
        "c.txt": {"python": 1},
        "a.txt": {"python": 1},
        "b.txt": {"python": 1},
    }
    doc_lengths = {"a.txt": 5, "b.txt": 5, "c.txt": 5}
    doc_freqs = {"python": 3}

    results = rank_documents(
        query_terms=["python"],
        candidate_paths=["c.txt", "a.txt", "b.txt"],
        doc_term_freqs=doc_term_freqs,
        doc_freqs=doc_freqs,
        doc_lengths=doc_lengths,
        avg_doc_length=5.0,
        total_docs=3,
    )

    assert [r.path for r in results] == ["a.txt", "b.txt", "c.txt"]
    assert results[0].score == results[1].score == results[2].score


@pytest.mark.parametrize(
    ("k1", "b"),
    [
        (-0.1, 0.75),
        (1.5, -0.01),
        (1.5, 1.01),
    ],
)
def test_bm25_invalid_parameters_raise_ranking_error(k1: float, b: float) -> None:
    """Test pro neplatne parametry k1 a b."""
    with pytest.raises(RankingError):
        bm25_score(
            query_terms=["pes"],
            term_freqs={"pes": 1},
            doc_freqs={"pes": 1},
            doc_length=5,
            avg_doc_length=5.0,
            total_docs=1,
            k1=k1,
            b=b,
        )


def test_bm25_empty_edge_cases() -> None:
    """Edge pripady: prazdny dotaz, prazdny index nebo nulova delka dokumentu."""
    assert compute_idf(total_docs=0, docs_with_term=0) == 0.0
    assert (
        bm25_score(
            query_terms=[],
            term_freqs={"pes": 2},
            doc_freqs={"pes": 1},
            doc_length=5,
            avg_doc_length=5.0,
            total_docs=1,
        )
        == 0.0
    )
