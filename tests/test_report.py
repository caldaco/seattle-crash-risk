"""The README must match the result files, so no number can be edited by hand or go stale."""
from src.config import ROOT
from src.report import render


def test_readme_is_generated_from_results():
    assert (ROOT / "README.md").read_text() == render()
