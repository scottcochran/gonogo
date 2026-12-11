"""test_registry.py: the registry loader reads what is there and refuses what is wrong.

Two kinds of test. The first reads the registry as committed and checks only
what must hold of any catalogue, so adding a source does not break a test.
The second writes small registries of its own, one fault at a time.
"""

import dataclasses
import datetime
from pathlib import Path

import pytest
import yaml

from agents.sources.registry import (
    Access,
    Coverage,
    Licence,
    Limits,
    Owner,
    Rate,
    Reading,
    Registry,
    RegistryError,
    Source,
    load_registry,
)

ASKED = """\
id: test-alerts
name: Test alerts
link: https://alerts.example/
owner:
  name: Test Office
  type: government
tier: 1
domains: [weather]
facilities: []
coverage:
  countries: [US, PR]
max_age_hours: 1
link_only: false
licence:
  terms: https://alerts.example/terms
  read: "2026-12-10"
  store: true
  redistribute: false
  attribution: Test Office
  conditions:
    - Say where it came from.
access:
  adapter: geojson
  addresses:
    - https://api.alerts.example/alerts/active
  hosts: [api.alerts.example]
  area: states
limits:
  stated: true
  requests: 10
  seconds: 1
  page: https://alerts.example/limits
"""

ACCESS = ASKED[ASKED.index("access:") : ASKED.index("limits:")]
LIMITS = ASKED[ASKED.index("limits:") :]

LINK_ONLY = """\
id: test-notices
name: Test notices
link: https://notices.example/
owner:
  name: Test Agency
  type: intergovernmental
tier: 2
domains: [health]
facilities: []
max_age_hours: 24
link_only: true
link_only_because: no-area
"""


def write(directory: Path, text: str, name: str | None = None) -> None:
    """Write one entry, named after its id unless a name is given."""
    identifier = yaml.safe_load(text)["id"]
    (directory / (name or f"{identifier}.yaml")).write_text(text, encoding="utf-8")


def refused(directory: Path, schema: Path) -> tuple[str, ...]:
    """The problems the loader names when it refuses a registry."""
    with pytest.raises(RegistryError) as raised:
        load_registry(directory, schema)
    return raised.value.problems


# The registry as committed.


def test_every_file_is_one_source_named_after_its_id(registry: Registry, repository: Path) -> None:
    files = sorted(path.stem for path in (repository / "sources").glob("*.yaml"))
    assert files, "sources/ holds no file"
    assert list(registry) == files
    assert all(registry[identifier].id == identifier for identifier in registry)


def test_policy_reads_the_same_attributes(registry: Registry, repository: Path) -> None:
    """The bundle's copy is generated from sources/. If it and this loader
    disagree, policy judges one catalogue and the app asks another."""
    generated = repository / "policy" / "bundle" / "gonogo" / "registry" / "data.yaml"
    copy = yaml.safe_load(generated.read_text(encoding="utf-8"))["sources"]
    read = {
        source.id: {
            "tier": source.tier,
            "domains": list(source.domains),
            "facilities": list(source.facilities),
            "max_age_hours": source.max_age_hours,
            "link_only": source.link_only,
        }
        for source in registry.values()
    }
    assert read == copy


def test_asked_and_link_only_split_the_registry(registry: Registry) -> None:
    asked = {source.id for source in registry.asked()}
    link_only = {source.id for source in registry.link_only()}
    assert asked and link_only
    assert asked.isdisjoint(link_only)
    assert asked | link_only == set(registry)


def test_an_asked_source_says_where_it_speaks_and_may_be_stored(registry: Registry) -> None:
    for source in registry.asked():
        assert source.coverage is not None, source.id
        assert source.link_only_because is None, source.id
        assert source.licence is not None, source.id
        assert source.licence.reading is not None, source.id
        assert source.licence.reading.store, source.id


def test_a_link_only_source_says_why_and_lists_no_facility(registry: Registry) -> None:
    for source in registry.link_only():
        assert source.link_only_because is not None, source.id
        assert source.facilities == (), source.id


def test_only_a_source_that_is_asked_says_how(registry: Registry) -> None:
    for source in registry.link_only():
        assert source.access is None, source.id
        assert source.limits is None, source.id
    for source in registry.asked():
        assert (source.access is None) == (source.limits is None), source.id


def test_every_address_is_on_a_host_the_entry_lists(registry: Registry) -> None:
    """The loader refuses one that is not. This reads the committed files
    again, by a second route, so a fault in that check does not pass unseen."""
    for source in registry.asked():
        if source.access is None:
            continue
        for address in source.access.addresses:
            assert address.startswith("https://"), source.id
            host = address.removeprefix("https://").split("/", 1)[0]
            assert host in source.access.hosts, f"{source.id}: {address}"


def test_a_source_with_no_access_is_asked_and_is_the_only_kind_left_out(registry: Registry) -> None:
    without = registry.without_access()
    assert all(not source.link_only and source.access is None for source in without)
    assert {source.id for source in registry.asked() if source.access is not None}.isdisjoint(
        source.id for source in without
    )


# One entry, read whole.


def test_an_asked_entry_is_read_whole(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, ASKED)
    assert load_registry(tmp_path, source_schema)["test-alerts"] == Source(
        id="test-alerts",
        name="Test alerts",
        link="https://alerts.example/",
        owner=Owner(name="Test Office", type="government"),
        tier=1,
        domains=("weather",),
        facilities=(),
        max_age_hours=1,
        link_only=False,
        link_only_because=None,
        coverage=Coverage(kind="countries", codes=("US", "PR")),
        licence=Licence(
            terms="https://alerts.example/terms",
            reading=Reading(
                read=datetime.date(2026, 12, 10),
                store=True,
                redistribute=False,
                attribution="Test Office",
                conditions=("Say where it came from.",),
            ),
        ),
        access=Access(
            adapter="geojson",
            addresses=("https://api.alerts.example/alerts/active",),
            hosts=("api.alerts.example",),
            area="states",
            key=None,
        ),
        limits=Limits(rate=Rate(requests=10, seconds=1, page="https://alerts.example/limits")),
    )


def test_a_link_only_entry_may_have_no_coverage_and_no_licence(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, LINK_ONLY)
    source = load_registry(tmp_path, source_schema)["test-notices"]
    assert source.link_only
    assert source.link_only_because == "no-area"
    assert source.coverage is None
    assert source.licence is None
    assert source.access is None
    assert source.limits is None


def test_terms_nobody_has_read_have_no_reading(tmp_path: Path, source_schema: Path) -> None:
    unread = LINK_ONLY.replace("no-area", "terms") + "licence:\n  terms: https://notices.example/terms\n"
    write(tmp_path, unread)
    source = load_registry(tmp_path, source_schema)["test-notices"]
    assert source.licence == Licence(terms="https://notices.example/terms", reading=None)


def test_a_reading_with_no_conditions_has_none(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, ASKED.replace("  conditions:\n    - Say where it came from.\n", ""))
    licence = load_registry(tmp_path, source_schema)["test-alerts"].licence
    assert licence is not None
    assert licence.reading is not None
    assert licence.reading.conditions == ()


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ("coverage: global\n", Coverage(kind="global", codes=())),
        ("coverage:\n  countries: [US, PR]\n", Coverage(kind="countries", codes=("US", "PR"))),
        ("coverage:\n  states: [US-WA, US-MN]\n", Coverage(kind="states", codes=("US-WA", "US-MN"))),
        ("coverage:\n  world_except: [GB]\n", Coverage(kind="world_except", codes=("GB",))),
    ],
)
def test_each_form_of_coverage_is_read(tmp_path: Path, source_schema: Path, written: str, expected: Coverage) -> None:
    write(tmp_path, ASKED.replace("coverage:\n  countries: [US, PR]\n", written))
    assert load_registry(tmp_path, source_schema)["test-alerts"].coverage == expected


# How a source is asked.


def test_an_asked_entry_may_have_no_access_yet(tmp_path: Path, source_schema: Path) -> None:
    """Nobody has found where to ask it. It is read, and named as left out."""
    write(tmp_path, ASKED.replace(ACCESS, "").replace(LIMITS, ""))
    registry = load_registry(tmp_path, source_schema)
    source = registry["test-alerts"]
    assert source.access is None
    assert source.limits is None
    assert registry.without_access() == (source,)


def test_an_entry_with_access_is_not_left_out(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, ASKED)
    assert load_registry(tmp_path, source_schema).without_access() == ()


def test_a_limit_nobody_states_has_no_rate(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, ASKED.replace(LIMITS, "limits:\n  stated: false\n"))
    assert load_registry(tmp_path, source_schema)["test-alerts"].limits == Limits(rate=None)


def test_a_key_is_read_as_its_name(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, ASKED.replace("  area: states\n", "  area: states\n  key: TEST_API_KEY\n"))
    access = load_registry(tmp_path, source_schema)["test-alerts"].access
    assert access is not None
    assert access.key == "TEST_API_KEY"


def test_layers_are_read_in_the_order_written(tmp_path: Path, source_schema: Path) -> None:
    """One address for each layer. A host with no address is allowed: a
    further request the answer needs may go there."""
    layers = (
        "  addresses:\n"
        "    - https://maps.alerts.example/service/2\n"
        "    - https://maps.alerts.example/service/1\n"
        "  hosts: [maps.alerts.example, outlines.alerts.example]\n"
    )
    old = "  addresses:\n    - https://api.alerts.example/alerts/active\n  hosts: [api.alerts.example]\n"
    assert old in ASKED
    write(tmp_path, ASKED.replace(old, layers))
    access = load_registry(tmp_path, source_schema)["test-alerts"].access
    assert access is not None
    assert access.addresses == ("https://maps.alerts.example/service/2", "https://maps.alerts.example/service/1")
    assert access.hosts == ("maps.alerts.example", "outlines.alerts.example")


# The registry as a whole.


def test_sources_are_in_the_order_of_their_ids(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, LINK_ONLY)
    write(tmp_path, ASKED)
    registry = load_registry(tmp_path, source_schema)
    assert list(registry) == ["test-alerts", "test-notices"]
    assert [source.id for source in registry.asked()] == ["test-alerts"]
    assert [source.id for source in registry.link_only()] == ["test-notices"]
    assert len(registry) == 2


def test_only_yaml_files_are_sources(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, ASKED)
    (tmp_path / "README.md").write_text("# sources\n", encoding="utf-8")
    assert list(load_registry(tmp_path, source_schema)) == ["test-alerts"]


def test_a_source_that_is_not_there_is_an_error_not_an_empty_answer(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, ASKED)
    registry = load_registry(tmp_path, source_schema)
    with pytest.raises(KeyError):
        registry["test-notices"]
    assert "test-notices" not in registry


def test_a_source_cannot_be_changed_after_it_is_read(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, ASKED)
    source = load_registry(tmp_path, source_schema)["test-alerts"]
    with pytest.raises(dataclasses.FrozenInstanceError):
        source.tier = 4  # type: ignore[misc]


# What is refused. Each case is the asked entry with one fault.


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        pytest.param("tier: 1", "tier: 9", "test-alerts.yaml: /tier: 9 is not one of", id="a tier off the scale"),
        pytest.param(
            "max_age_hours: 1",
            "max_age_hours: 1\nscore: 7",
            "test-alerts.yaml: /: Additional properties are not allowed",
            id="a key the schema does not declare",
        ),
        pytest.param(
            "coverage:\n  countries: [US, PR]\n",
            "",
            "test-alerts.yaml: /: 'coverage' is a required property",
            id="asked, with no coverage",
        ),
        pytest.param(
            "store: true",
            "store: false",
            "test-alerts.yaml: /licence/store: True was expected",
            id="asked, though its results may not be stored",
        ),
        pytest.param(
            'read: "2026-12-10"',
            "read: 2026-12-10",
            "test-alerts.yaml: /licence/read: datetime.date(2026, 12, 10) is not of type 'string'",
            id="a date not in quotes",
        ),
        pytest.param(
            'read: "2026-12-10"',
            'read: "2026-02-30"',
            "test-alerts.yaml: /licence/read: day is out of range for month",
            id="a day on no calendar",
        ),
        pytest.param(
            "max_age_hours: 1",
            "max_age_hours: 1\ntier: 4",
            "test-alerts.yaml: not readable as YAML: the key 'tier' is written twice",
            id="a key written twice",
        ),
        pytest.param(
            "  type: government",
            "  type: government\n  name: Another Office",
            "test-alerts.yaml: not readable as YAML: the key 'name' is written twice",
            id="a key written twice, one level down",
        ),
        pytest.param(
            "domains: [weather]", "domains: [weather", "test-alerts.yaml: not readable as YAML", id="not YAML"
        ),
    ],
)
def test_one_fault_refuses_the_registry(tmp_path: Path, source_schema: Path, old: str, new: str, problem: str) -> None:
    assert old in ASKED
    write(tmp_path, LINK_ONLY)
    (tmp_path / "test-alerts.yaml").write_text(ASKED.replace(old, new), encoding="utf-8")
    problems = refused(tmp_path, source_schema)
    assert len(problems) == 1
    assert problems[0].startswith(problem), problems[0]


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        pytest.param(
            "hosts: [api.alerts.example]",
            "hosts: [alerts.example]",
            "test-alerts.yaml: /access/addresses: https://api.alerts.example/alerts/active is on "
            "api.alerts.example, which is not one of the hosts",
            id="an address on a host that is not listed",
        ),
        pytest.param(LIMITS, "", "test-alerts.yaml: /: 'limits' is a dependency of 'access'", id="access, no limits"),
        pytest.param(ACCESS, "", "test-alerts.yaml: /: 'access' is a dependency of 'limits'", id="limits, no access"),
        pytest.param(
            "/alerts/active\n",
            "/alerts/active?area=CO\n",
            "test-alerts.yaml: /access/addresses/0: 'https://api.alerts.example/alerts/active?area=CO' does not match",
            id="an address with a query",
        ),
        pytest.param(
            "- https://api.alerts.example",
            "- http://api.alerts.example",
            "test-alerts.yaml: /access/addresses/0: 'http://api.alerts.example/alerts/active' does not match",
            id="an address without TLS",
        ),
        pytest.param(
            "hosts: [api.alerts.example]",
            "hosts: [API.alerts.example]",
            "test-alerts.yaml: /access/hosts/0: 'API.alerts.example' does not match",
            id="a host not in lower case",
        ),
        pytest.param(
            "adapter: geojson",
            "adapter: scrape",
            "test-alerts.yaml: /access/adapter: 'scrape' is not one of",
            id="an adapter that does not exist",
        ),
        pytest.param(
            "area: states",
            "area: nearby",
            "test-alerts.yaml: /access/area: 'nearby' is not one of",
            id="a way of asking about an area that does not exist",
        ),
        pytest.param(
            "  area: states\n",
            "  area: states\n  key: s3cr3t-value\n",
            "test-alerts.yaml: /access/key: 's3cr3t-value' does not match",
            id="a key where its name belongs",
        ),
        pytest.param(
            "  page: https://alerts.example/limits\n",
            "",
            "test-alerts.yaml: /limits: {'stated': True, 'requests': 10, 'seconds': 1} is not valid",
            id="a stated limit with no page",
        ),
        pytest.param(
            "stated: true",
            "stated: false",
            "test-alerts.yaml: /limits: {'stated': False, 'requests': 10,",
            id="a number nobody states",
        ),
    ],
)
def test_one_fault_in_how_it_is_asked_refuses_the_registry(
    tmp_path: Path, source_schema: Path, old: str, new: str, problem: str
) -> None:
    assert old in ASKED
    (tmp_path / "test-alerts.yaml").write_text(ASKED.replace(old, new), encoding="utf-8")
    problems = refused(tmp_path, source_schema)
    assert len(problems) == 1, problems
    assert problems[0].startswith(problem), problems[0]


def test_a_link_only_source_cannot_say_how_it_is_asked(tmp_path: Path, source_schema: Path) -> None:
    """One problem for each of the two. The validator names what it refused
    and not where, so the two are told apart by what they hold."""
    write(tmp_path, LINK_ONLY + ACCESS + LIMITS)
    access, limits = refused(tmp_path, source_schema)
    assert access.startswith("test-notices.yaml: /: False schema does not allow {'adapter': 'geojson'")
    assert limits.startswith("test-notices.yaml: /: False schema does not allow {'stated': True")


def test_a_misspelt_key_is_refused_twice_over(tmp_path: Path, source_schema: Path) -> None:
    """The key that is there is not declared, and the key that is meant is missing."""
    write(tmp_path, ASKED.replace("tier: 1", "teir: 1"))
    assert refused(tmp_path, source_schema) == (
        "test-alerts.yaml: /: Additional properties are not allowed ('teir' was unexpected)",
        "test-alerts.yaml: /: 'tier' is a required property",
    )


def test_a_file_that_is_a_list_is_refused(tmp_path: Path, source_schema: Path) -> None:
    (tmp_path / "test-alerts.yaml").write_text("- id: test-alerts\n", encoding="utf-8")
    (problem,) = refused(tmp_path, source_schema)
    assert problem.startswith("test-alerts.yaml: /: [{'id': 'test-alerts'}] is not of type 'object'")


def test_a_file_not_named_after_its_id_is_refused(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, ASKED, name="alerts.yaml")
    assert refused(tmp_path, source_schema) == (
        "alerts.yaml: the file of source test-alerts is named test-alerts.yaml",
    )


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("name: Test notices", "name: Test alerts", "test-notices.yaml: the same name as test-alerts: Test alerts"),
        (
            "link: https://notices.example/",
            "link: https://alerts.example/",
            "test-notices.yaml: the same link as test-alerts: https://alerts.example/",
        ),
    ],
)
def test_two_sources_cannot_share_a_name_or_a_link(
    tmp_path: Path, source_schema: Path, old: str, new: str, problem: str
) -> None:
    assert old in LINK_ONLY
    write(tmp_path, ASKED)
    write(tmp_path, LINK_ONLY.replace(old, new))
    assert refused(tmp_path, source_schema) == (problem,)


def test_every_problem_is_named_at_once(tmp_path: Path, source_schema: Path) -> None:
    """One good file does not rescue a registry, and the first bad file does
    not hide the second."""
    write(tmp_path, ASKED.replace("tier: 1", "tier: 9"))
    write(tmp_path, LINK_ONLY.replace("max_age_hours: 24", "max_age_hours: 0"))
    write(tmp_path, ASKED.replace("test-alerts", "test-forecast").replace("Test alerts", "Test forecast"))
    problems = refused(tmp_path, source_schema)
    assert [problem.split(":")[0] for problem in problems] == ["test-alerts.yaml", "test-notices.yaml"]


def test_a_registry_with_no_source_is_refused(tmp_path: Path, source_schema: Path) -> None:
    empty = tmp_path / "sources"
    empty.mkdir()
    assert refused(empty, source_schema) == ("sources: no source",)


def test_a_schema_that_cannot_be_used_refuses_everything(tmp_path: Path) -> None:
    write(tmp_path, ASKED)
    missing = tmp_path / "missing.schema.json"
    (problem,) = refused(tmp_path, missing)
    assert problem.startswith("missing.schema.json: not a usable schema")

    broken = tmp_path / "broken.schema.json"
    broken.write_text('{"type": "sometimes"}', encoding="utf-8")
    (problem,) = refused(tmp_path, broken)
    assert problem.startswith("broken.schema.json: not a usable schema")

    not_json = tmp_path / "text.schema.json"
    not_json.write_text("type: object", encoding="utf-8")
    (problem,) = refused(tmp_path, not_json)
    assert problem.startswith("text.schema.json: not a usable schema")
