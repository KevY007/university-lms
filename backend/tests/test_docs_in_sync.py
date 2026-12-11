"""docs/api.md and docs/data-model.md are generated from the code; fail when they drift.

Fix a failure with:  cd backend && uv run python scripts/gen_api_docs.py
"""
import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "gen_api_docs.py"


def _generator():
    spec = importlib.util.spec_from_file_location("gen_api_docs", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["gen_api_docs"] = module
    spec.loader.exec_module(module)
    return module


def _check(doc_path: Path, expected: str):
    if not doc_path.exists():
        pytest.skip(f"{doc_path.name} not present (running from the backend directory alone, e.g. in the Docker image)")
    actual = doc_path.read_text(encoding="utf-8")  # universal newlines: CRLF checkouts compare equal
    assert actual == expected, (
        f"{doc_path.name} is out of date. Regenerate it: cd backend && uv run python scripts/gen_api_docs.py"
    )


def test_api_doc_in_sync():
    from app.main import app

    gen = _generator()
    _check(gen.API_DOC, gen.render_api_markdown(app))


def test_data_model_doc_in_sync():
    from app.main import app  # noqa: F401  (registers every model on Base.metadata)

    gen = _generator()
    _check(gen.MODEL_DOC, gen.render_data_model_markdown())
