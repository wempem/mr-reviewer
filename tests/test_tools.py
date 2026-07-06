# @tool wraps the function; `.original` exposes the raw callable for unit tests.
from agent_demo.tools.example_tools import calculate, word_count


def _raw(fn):
    return getattr(fn, "original", fn)


def test_word_count():
    assert _raw(word_count)("one two three") == 3


def test_calculate():
    assert _raw(calculate)("42 * (3 + 1) / 2") == 84.0
