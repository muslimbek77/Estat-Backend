from datetime import date
from types import SimpleNamespace

from apps.forms.models.forms import FormSchedule


def test_schedule_is_open_through_deadline_and_closed_after_it():
    schedule = SimpleNamespace(
        is_open=True,
        opens_on=date(2026, 12, 1),
        deadline=date(2026, 12, 15),
    )

    assert FormSchedule.is_accepting(schedule, date(2026, 11, 30)) is False
    assert FormSchedule.is_accepting(schedule, date(2026, 12, 1)) is True
    assert FormSchedule.is_accepting(schedule, date(2026, 12, 15)) is True
    assert FormSchedule.is_accepting(schedule, date(2026, 12, 16)) is False


def test_schedule_without_deadline_stays_open_until_manually_closed():
    schedule = SimpleNamespace(is_open=True, opens_on=None, deadline=None)
    closed_schedule = SimpleNamespace(is_open=False, opens_on=None, deadline=None)

    assert FormSchedule.is_accepting(schedule, date(2030, 1, 1)) is True
    assert FormSchedule.is_accepting(closed_schedule, date(2030, 1, 1)) is False
