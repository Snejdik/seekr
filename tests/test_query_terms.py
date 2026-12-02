from semestralni_prace.query.nodes import And, Not, Or, Phrase, Term
from semestralni_prace.query.terms import positive_terms


def test_single_term():
    assert positive_terms(Term("python")) == ["python"]


def test_phrase_gives_its_words():
    assert positive_terms(Phrase(("python", "generator"))) == ["python", "generator"]


def test_and_keeps_query_order():
    tree = And((Term("python"), Term("iterator")))
    assert positive_terms(tree) == ["python", "iterator"]


def test_negated_terms_are_skipped():
    tree = And((Term("python"), Not(Term("java"))))
    assert positive_terms(tree) == ["python"]


def test_negated_phrase_is_skipped():
    tree = And((Term("python"), Not(Phrase(("a", "b")))))
    assert positive_terms(tree) == ["python"]


def test_or_collects_all_branches():
    # java -python OR generator
    tree = Or((And((Term("java"), Not(Term("python")))), Term("generator")))
    assert positive_terms(tree) == ["java", "generator"]


def test_duplicates_are_removed():
    tree = And((Term("python"), Phrase(("python", "generator"))))
    assert positive_terms(tree) == ["python", "generator"]


def test_word_negated_in_one_branch_but_positive_in_another_is_kept():
    # python -java OR java
    tree = Or((And((Term("python"), Not(Term("java")))), Term("java")))
    assert positive_terms(tree) == ["python", "java"]
