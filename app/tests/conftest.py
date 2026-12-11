"""conftest.py: what every test may ask for.

The tests read the repository's own files: the registry in sources/, its
schema, the schemas in app/schemas, the recordings beside the tests. These
fixtures say where they are, so no test builds a path of its own.
"""

from pathlib import Path

import pytest

from agents.sources.registry import Registry, load_registry
from support import Checker


@pytest.fixture(scope="session")
def repository() -> Path:
    """The root of the repository."""
    root = Path(__file__).resolve().parents[2]
    assert (root / "CLAUDE.md").is_file(), f"{root} is not the repository root"
    return root


@pytest.fixture(scope="session")
def source_schema(repository: Path) -> Path:
    return repository / "schema" / "source.schema.json"


@pytest.fixture(scope="session")
def registry(repository: Path, source_schema: Path) -> Registry:
    """The registry as committed."""
    return load_registry(repository / "sources", source_schema)


@pytest.fixture(scope="session")
def recordings(repository: Path) -> Path:
    """Where the recorded responses are (ADR 0022)."""
    return repository / "app" / "tests" / "recordings"


@pytest.fixture(scope="session")
def checker(repository: Path) -> Checker:
    """Checks a document against one of the app's schemas."""
    return Checker(repository)
