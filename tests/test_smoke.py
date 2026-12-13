"""Minimal smoke tests for the Partner Bot application package."""

import sys

import app


def test_application_package_imports() -> None:
    """The intended `app` package is importable."""
    assert app.__name__ == "app"


def test_runtime_is_python_313() -> None:
    """The project environment runs on the supported Python 3.13 line."""
    assert sys.version_info[:2] == (3, 13)
