"""Serves generated fixture evidence in a disposable local test database."""

import os
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from footage_search.app import create_app
from fixture_data import FixtureEngine, seed


# Fixture captions encode verdicts for the fake evaluator.
os.environ["FOOTAGE_SEARCH_METHOD"] = "exhaustive"
fixture = TemporaryDirectory(prefix="footage-fixture-")
app = create_app(fixture.name, FixtureEngine(), worker=False)
with TestClient(app):
    seed(app.state.store, create_media=True)
