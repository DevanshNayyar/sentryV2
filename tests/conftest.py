"""Shared pytest fixtures.

- `gold_fixture` — path to the PyYAML gold fixture directory (no DB needed).
- `neo4j_driver` — a live Neo4j driver for the graph/fact gates. The graph gates
  open per-database sessions off it (`driver.session(database=...)`) because the
  data plane is multiple physical databases (`sentry-system`, `sentry-reference`,
  ...), not one. It SKIPS cleanly when the driver is absent or no bolt connection
  is available, so the runnable subset (`pytest -m "not neo4j"`) is never turned
  red by missing infra (Doc 12 s2.2).
- `neo4j_session` — back-compat convenience: a session WITHOUT a named database
  (the server-default `neo4j` db). Graph gates that must assert against a specific
  store name its database explicitly via `neo4j_driver`; a session that does not
  name its database silently targets the empty default `neo4j` db and so passes
  vacuously (the false-green this fixture set was corrected to avoid).
"""
import os
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

# Physical database names (Doc 3; dash-separated). Overridable for non-default
# deployments, but the gates target these by default.
SYSTEM_DB = os.environ.get("SENTRY_SYSTEM_DB", "sentry-system")
REFERENCE_DB = os.environ.get("SENTRY_REFERENCE_DB", "sentry-reference")
VERSION_DB = os.environ.get("SENTRY_VERSION_DB", "sentry-version")


@pytest.fixture
def gold_fixture() -> Path:
    return REPO_ROOT / "fixtures" / "pyyaml_gold"


@pytest.fixture
def neo4j_driver():
    try:
        from neo4j import GraphDatabase
    except ImportError:
        pytest.skip("neo4j driver not installed (graph gate skipped)")

    uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    user = os.environ.get("NEO4J_USER", "neo4j")
    password = os.environ.get("NEO4J_PASSWORD", "sentry_admin_changeme")
    try:
        driver = GraphDatabase.driver(uri, auth=(user, password))
        driver.verify_connectivity()
    except Exception as exc:  # no stack up -> skip, do not fail
        pytest.skip(f"no Neo4j bolt connection ({exc.__class__.__name__}); graph gate skipped")

    try:
        yield driver
    finally:
        driver.close()


@pytest.fixture
def verdict_driver(neo4j_driver):
    """A driver authenticated as verdict_user — the deterministic verdict executor (P5).
    The flagship verdict reads sentry-system + sentry-reference (via the composite) and
    writes its ONE output, a Finding, into sentry-system through this role (the Wall:
    verdict_role may write only Finding + the two join edges, Doc 3 §7). Depends on
    `neo4j_driver` so it SKIPS cleanly when no bolt connection is present, and skips
    (not fails) if verdict_user is not yet provisioned — mirrors `collector_driver`."""
    from neo4j import GraphDatabase

    uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    user = os.environ.get("VERDICT_USER", "verdict_user")
    password = os.environ.get("VERDICT_PASSWORD", "verdict_pw_changeme")
    try:
        driver = GraphDatabase.driver(uri, auth=(user, password))
        driver.verify_connectivity()
    except Exception as exc:  # verdict_user not provisioned yet -> skip, do not fail
        pytest.skip(f"verdict_user not provisioned/reachable ({exc.__class__.__name__})")

    try:
        yield driver
    finally:
        driver.close()


@pytest.fixture
def neo4j_session(neo4j_driver):
    """A session on the server-default database (no `database=`). Retained for the
    pin/rbac gates that manage their own database targeting; new store-specific
    assertions should use `neo4j_driver` and name their database."""
    session = neo4j_driver.session()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def collector_driver(neo4j_driver):
    """A driver authenticated as collector_user — the system-graph fact writer (P2/S3).
    The framework's store layer writes ONLY through this role (the Wall, write side):
    collector_role has WRITE on sentry-system alone. Depends on `neo4j_driver` so it
    SKIPS cleanly when no bolt connection is present, and skips (not fails) if
    collector_user is not yet provisioned."""
    from neo4j import GraphDatabase

    uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    user = os.environ.get("COLLECTOR_USER", "collector_user")
    password = os.environ.get("COLLECTOR_PASSWORD", "collector_pw_changeme")
    try:
        driver = GraphDatabase.driver(uri, auth=(user, password))
        driver.verify_connectivity()
    except Exception as exc:  # collector_user not provisioned yet -> skip, do not fail
        pytest.skip(f"collector_user not provisioned/reachable ({exc.__class__.__name__})")

    try:
        yield driver
    finally:
        driver.close()
