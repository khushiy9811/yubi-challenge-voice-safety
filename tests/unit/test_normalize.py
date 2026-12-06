import pytest

from voiceaudit.normalize.numbers import digit_runs, find_amounts, words_to_number
from voiceaudit.normalize.text import normalize_text


@pytest.mark.parametrize("phrase,expected", [
    ("forty five thousand two hundred", 45200),
    ("4.5 lakh", 450000),
    ("paintalis hazaar", 45000),
    ("45k", 45000),
    ("two lakh fifty thousand", 250000),
    ("one crore", 10000000),
])
def test_words_to_number(phrase, expected):
    assert words_to_number(phrase) == expected


def test_find_amounts_spans_and_values():
    found = find_amounts("you owe rs 45,231.50 and emi is 4100")
    values = [v for v, _, _ in found]
    assert 45231.5 in values and 4100.0 in values
    for _, s, e in found:
        assert 0 <= s < e


def test_digit_runs_spoken():
    runs = digit_runs("my account is one two three four five six seven eight")
    assert runs and runs[0][0] == "12345678"


def test_normalize_fillers_and_spelled():
    assert normalize_text("Umm my a a d h a a r") == "my aadhaar"
    assert normalize_text("HELLO   World") == "hello world"
