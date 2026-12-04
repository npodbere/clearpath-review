"""Cleanup before matching: rules see plain text, highlights map back to the original."""

from app.rules.text import normalize


def test_normalize_maps_every_character_back():
    norm = normalize("A​  b’c")
    assert norm.text == "A b'c"
    assert norm.positions == (0, 2, 4, 5, 6)


def test_invisible_characters_are_dropped():
    assert normalize("guaran​teed­ ﻿approval⁠").text == "guaranteed approval"


def test_whitespace_runs_become_one_space_or_one_line_break():
    assert normalize("a  \t b").text == "a b"
    assert normalize("a  \n\n  b").text == "a\nb"


def test_quotes_and_dashes_become_plain():
    assert normalize("“don’t” — pre‐approved").text == "\"don't\" - pre-approved"


def test_span_maps_back_including_inner_but_not_trailing_invisible_characters():
    copy = "x guaran​teed​ y"
    norm = normalize(copy)
    start = norm.text.index("guaranteed")
    o_start, o_end = norm.original_span(start, start + len("guaranteed"))
    assert copy[o_start:o_end] == "guaran​teed"
