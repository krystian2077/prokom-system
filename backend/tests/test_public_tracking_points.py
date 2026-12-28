"""/track tells which salon the client chose; the notes that carry the choice stay private."""
from types import SimpleNamespace

import pytest

from apps.repairs.services.public_tracking import _point_keys


def _repair(notes="", delivery="in_person", ret="in_person"):
    return SimpleNamespace(client_notes=notes, delivery_method=delivery, return_method=ret, return_address=None)


@pytest.mark.parametrize(
    ("repair", "expected"),
    [
        (_repair("Punkt przyjęcia: Zakopane\n\nprywatna notatka"), ("zakopane", "zakopane")),
        (_repair("Punkt przyjęcia: Rabka-Zdrój\nPunkt odbioru: Zakopane"), ("rabka", "zakopane")),
        (_repair("Wysyłka na adres: Rabka-Zdrój", "courier", "courier"), ("rabka", None)),
        (_repair("Punkt przyjęcia: Kraków"), (None, None)),
        (_repair(""), (None, None)),
        (_repair(None), (None, None)),
    ],
)
def test_point_keys(repair, expected):
    keys = _point_keys(repair)
    assert (keys["arrival"], keys["pickup"]) == expected
    assert set(keys) == {"arrival", "pickup"}
