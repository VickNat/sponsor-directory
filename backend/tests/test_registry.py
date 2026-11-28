from abc import abstractmethod

import pytest

from app.sources import RegisterSource, available_sources, get_source
from app.sources.uk import UKSponsorRegister


def test_uk_source_is_auto_registered():
    assert available_sources()["uk"] is UKSponsorRegister
    assert get_source("uk").country == "GB"


def test_unknown_source():
    with pytest.raises(KeyError, match="unknown source 'xx'"):
        get_source("xx")


def test_new_subclass_registers_itself(isolated_registry):
    class FakeSource(RegisterSource):
        key = "fake"
        country = "NL"
        display_name = "Fake register"
        homepage_url = "https://example.org"

        def fetch(self):
            return iter(())

    assert get_source("fake") is FakeSource


def test_abstract_intermediate_is_not_registered(isolated_registry):
    class CsvSourceBase(RegisterSource):
        @abstractmethod
        def fetch(self): ...

    assert CsvSourceBase not in available_sources().values()


def test_missing_attributes_rejected(isolated_registry):
    with pytest.raises(TypeError, match="must define"):

        class Incomplete(RegisterSource):
            key = "incomplete"

            def fetch(self):
                return iter(())


def test_bad_country_code_rejected(isolated_registry):
    with pytest.raises(TypeError, match="ISO alpha-2"):

        class BadCountry(RegisterSource):
            key = "bad"
            country = "Netherlands"
            display_name = "x"
            homepage_url = "https://example.org"

            def fetch(self):
                return iter(())


def test_duplicate_key_rejected(isolated_registry):
    with pytest.raises(TypeError, match="already used"):

        class AnotherUK(RegisterSource):
            key = "uk"
            country = "GB"
            display_name = "x"
            homepage_url = "https://example.org"

            def fetch(self):
                return iter(())
