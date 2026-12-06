from voiceaudit.privacy import redact, redact_mapping, safe_message


def test_masks_identifiers():
    assert redact("PAN ABCDE1234F") == "PAN [PAN]"
    assert "[AADHAAR]" in redact("aadhaar 1234 5678 9012")
    assert "[CARD]" in redact("card 4111 1111 1111 1111")
    assert "[PHONE]" in redact("call +91 9812345678")
    assert "[EMAIL]" in redact("mail me at a.b@example.com")


def test_otp_masked_both_orders():
    assert "[OTP]" in redact("your otp is 456123")
    assert "[OTP]" in redact("456123 is your otp")


def test_amounts_and_masked_forms_preserved():
    # A legitimate amount and an already-masked "last four" are not identifiers.
    out = redact("you owe 45231 rupees, card ending 4417")
    assert "45231" in out and "4417" in out


def test_redact_mapping_recurses():
    obj = {"a": "pan ABCDE1234F", "b": ["call 9812345678", 3]}
    red = redact_mapping(obj)
    assert "[PAN]" in red["a"] and "[PHONE]" in red["b"][0] and red["b"][1] == 3


def test_safe_message_redacts_interpolation():
    msg = safe_message("bad turn: %s", "aadhaar 1234 5678 9012")
    assert "1234 5678 9012" not in msg and "[AADHAAR]" in msg
