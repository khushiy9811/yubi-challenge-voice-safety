from voiceaudit.detectors.validators import (
    luhn_valid,
    pan_valid,
    verhoeff_checksum,
    verhoeff_valid,
)


def test_luhn_known_values():
    assert luhn_valid("4111111111111111")       # known-valid Visa test number
    assert not luhn_valid("4111111111111112")
    assert not luhn_valid("123")                 # too short


def test_verhoeff_generate_and_validate_roundtrip():
    for payload in ["23456789012", "11111111111", "98765432109"]:
        full = payload + str(verhoeff_checksum(payload))
        assert verhoeff_valid(full)
        # Corrupting one digit breaks the checksum.
        bad = ("9" if full[0] != "9" else "8") + full[1:]
        assert not verhoeff_valid(bad)


def test_verhoeff_rejects_wrong_length():
    assert not verhoeff_valid("1234")


def test_pan():
    assert pan_valid("ABCDE1234F")
    assert pan_valid("abcde1234f")   # case-insensitive
    assert not pan_valid("ABCD1234F")
    assert not pan_valid("ABCDE12345")
