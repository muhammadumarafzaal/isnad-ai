import pytest

from isnad.ingest.grades import CONSENSUS_GRADER, Grade, canonical, consensus, flags, normalise


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Sahih", Grade.SAHIH),
        ("Sahih Lighairihi", Grade.SAHIH),
        ("Sahih Muslim (1480)", Grade.SAHIH),
        ("Sahih - Agreed Upon", Grade.SAHIH),
        ("Hasan Sahih", Grade.HASAN),  # conservative: lower bound
        ("Isnaad Hasan", Grade.HASAN),
        ("Daif", Grade.DAIF),
        ("Daif Isnaad", Grade.DAIF),
        ("Very Daif", Grade.VERY_DAIF),
        ("Daif Munkar", Grade.VERY_DAIF),
        ("Shadh", Grade.VERY_DAIF),
        ("Mawdu", Grade.MAWDU),
        ("Batil", Grade.MAWDU),
        ("Mursal", Grade.UNKNOWN),
    ],
)
def test_canonical(raw, expected):
    assert canonical(raw) is expected


def test_flags():
    assert flags("Mauquf Sahih") == ["mauquf"]
    assert set(flags("Sahih Isnaad Maqtu")) == {"maqtu", "isnad_only"}


def test_consensus_majority_and_conservative_tie():
    assert consensus([Grade.SAHIH, Grade.SAHIH, Grade.DAIF]) is Grade.SAHIH
    assert consensus([Grade.SAHIH, Grade.DAIF]) is Grade.DAIF
    assert consensus([Grade.UNKNOWN]) is Grade.UNKNOWN


def test_sahihayn_consensus_and_placeholder_dropped():
    entries, overall = normalise("bukhari", [])
    assert overall is Grade.SAHIH and entries[0]["grader"] == CONSENSUS_GRADER
    entries, overall = normalise("tirmidhi", [{"name": "Al-Albani", "grade": "-"}])
    assert entries == [] and overall is Grade.UNKNOWN
