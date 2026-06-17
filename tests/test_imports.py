from __future__ import annotations

from tabit_to_gp.diagnostics import Diagnostic
from tabit_to_gp.gp.writer import write_gp
from tabit_to_gp.tbt.parser import parse_tbt


def test_stub_modules_are_importable() -> None:
    assert Diagnostic(code="BOOTSTRAP", message="ok").code == "BOOTSTRAP"
    assert callable(parse_tbt)
    assert callable(write_gp)
