from app.knowledge.repository import (DEPARTMENTS, DISEASES, HOSPITALS, RED_FLAGS, SYMPTOMS, get_doctors,
                                       validate_integrity)


def test_169_departments():
    assert len(DEPARTMENTS) == 169
    assert len({d["id"] for d in DEPARTMENTS}) == 169


def test_integrity_clean():
    assert validate_integrity() == []


def test_scale():
    assert len(SYMPTOMS) >= 150
    assert len(DISEASES) >= 100
    assert len(RED_FLAGS) >= 20
    assert len(get_doctors()) >= 65
    assert len(HOSPITALS) == 16
    assert {h["tier"] for h in HOSPITALS} == {"community", "secondary", "tertiary", "specialty"}


def test_every_disease_has_education():
    for d in DISEASES.values():
        assert d["overview"] and d["care"] and d["medication"] and d["icd10"]
