from types import SimpleNamespace

from estat_common.i18n import LANGUAGES, localized


def make(**values):
    return SimpleNamespace(**{f'name_{lang}': values.get(lang) for lang in LANGUAGES})


def test_returns_requested_language():
    obj = make(uz='Yillik', cyr='Йиллик', ru='Годовой', kr='Jıllıq', en='Annual')
    assert [localized(obj, 'name', lang) for lang in LANGUAGES] == ['Yillik', 'Йиллик', 'Годовой', 'Jıllıq', 'Annual']


def test_empty_language_falls_back_to_uz():
    obj = make(uz='Yillik', ru='', en=None)
    assert localized(obj, 'name', 'ru') == 'Yillik'
    assert localized(obj, 'name', 'en') == 'Yillik'


def test_unknown_or_missing_language_is_uz():
    obj = make(uz='Yillik', ru='Годовой')
    assert localized(obj, 'name', 'de') == 'Yillik'
    assert localized(obj, 'name', None) == 'Yillik'
    assert localized(obj, 'name') == 'Yillik'
