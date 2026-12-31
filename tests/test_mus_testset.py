"""The generated `.mus` files of every release convert to what their cases say."""

from __future__ import annotations

import pytest
from mus_testset.cases import CASES
from mus_testset.check import KNOWN, KNOWN_NOTEPAD, converted, report


@pytest.mark.parametrize("name", CASES)
def test_a_generated_file_says_what_its_case_says(name: str) -> None:
    assert report([name], converted, KNOWN) == []


def test_known_differences_name_cases_that_exist() -> None:
    assert {name for name, _ in [*KNOWN, *KNOWN_NOTEPAD]} <= set(CASES)
