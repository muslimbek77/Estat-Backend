from types import SimpleNamespace

from apps.forms.constants import FormVersionStatus
from apps.forms.models.forms import Form


def test_version_for_returns_latest_non_draft_version_without_requiring_order():
    versions = [
        SimpleNamespace(year=2025, status=FormVersionStatus.DRAFT.value),
        SimpleNamespace(year=2023, status=FormVersionStatus.PUBLISHED.value),
        SimpleNamespace(year=2026, status=FormVersionStatus.ARCHIVED.value),
        SimpleNamespace(year=2024, status=FormVersionStatus.ARCHIVED.value),
    ]
    form = SimpleNamespace(versions=versions)

    assert Form.version_for(form, 2025) is versions[3]
    assert Form.version_for(form, 2022) is None
