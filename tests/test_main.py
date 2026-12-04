import subprocess
import sys

import pytest

from semestralni_prace.text_ui.ui import main  # nebo semestralni_prace.main


def test_main_help_prints_title(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    assert "Lokální vyhledávač dokumentů" in capsys.readouterr().out


def test_main_without_command_fails(capsys):
    with pytest.raises(SystemExit) as exc:
        main([])
    assert exc.value.code == 2
    assert "command" in capsys.readouterr().err


def test_python_m_runs():
    r = subprocess.run(
        [sys.executable, "-m", "semestralni_prace", "--help"],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert r.returncode == 0
    assert "index" in r.stdout
