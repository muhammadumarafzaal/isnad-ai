from isnad.api.security import create_access_token, decode_access_token, hash_password, verify_password
from isnad.rag.guardrails import check_input, cited_ids, enforce_citations


def test_password_hash_roundtrip():
    h = hash_password("correct horse battery")
    assert h.startswith("$argon2id$")
    assert verify_password("correct horse battery", h)
    assert not verify_password("wrong", h)
    assert not verify_password("x", None)


def test_access_token_roundtrip_and_tamper():
    tok = create_access_token("user-1", "user")
    assert decode_access_token(tok)["sub"] == "user-1"
    assert decode_access_token(tok[:-2] + "xx") is None
    assert decode_access_token("not-a-jwt") is None


def test_citations_only_retrieved_ids_survive():
    answer = "Patience [[bukhari:1302]] and [[muslim:918]]; invented [[bukhari:99999]]."
    clean, valid, removed = enforce_citations(answer, {"bukhari:1302", "muslim:918"})
    assert valid == ["bukhari:1302", "muslim:918"]
    assert removed == ["bukhari:99999"]
    assert "99999" not in clean


def test_cited_ids_handles_decimal_numbers_and_dedupes():
    assert cited_ids("[[tirmidhi:391.2]] [[tirmidhi:391.2]] [[nasai:5]]") == ["tirmidhi:391.2", "nasai:5"]


def test_input_limits_without_network():
    assert check_input("   ")[:2] == (False, "empty")
    assert check_input("a" * 2001)[:2] == (False, "too_long")


def test_reconcile_lang_uses_script():
    from isnad.rag.agent import reconcile_lang

    assert reconcile_lang("Muskurana sadqa hai, kya yeh hadees hai?", "ur") == "roman_ur"
    assert reconcile_lang("What did the Prophet say about patience?", "en") == "en"
    assert reconcile_lang("والدین کے ساتھ حسن سلوک کے بارے میں حدیث", "ar") == "ur"
    assert reconcile_lang("ما فضل الصدقة في السر؟", "ar") == "ar"
    assert reconcile_lang("ما فضل الصدقة في السر؟", "en") == "ar"
