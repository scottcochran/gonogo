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
    Band,
    BoxNames,
    Coverage,
    FieldMap,
    KeyName,
    Level,
    Licence,
    Limits,
    OutlineNames,
    Owner,
    Query,
    Rate,
    Reading,
    RecentNames,
    Registry,
    RegistryError,
    Source,
    TimeField,
    Values,
    WindowNames,
    ZoneNames,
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

QUERY = """\
  query:
    fixed:
      format: geojson
    box:
      west: minlon
      south: minlat
      east: maxlon
      north: maxlat
    window:
      start: from
      end: to
"""

MAPPING = """\
mapping:
  nothing: no-features
  area: geometry
  name:
    field: place
  kind:
    value: alert
  domain:
    value: weather
  category:
    value: Met
  severity:
    field: level
    bands:
      - below: 2
        is: Minor
      - below: 4.5
        is: Severe
      - is: Extreme
  urgency:
    value: Immediate
  certainty:
    field: status
    table:
      confirmed: Observed
      forecast: Likely
  response:
    value: Monitor
  headline:
    field: title
  link:
    field: url
  issued:
    field: sent
    time: epoch-ms
  expires:
    field: ends
    time: epoch-ms
"""

# An entry an adapter can read: it is asked by box, says what its parameters
# are called, and says how its records become findings.
READ = ASKED.replace("  area: states\n", "  area: box\n" + QUERY) + MAPPING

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


def test_a_source_that_is_read_says_what_its_parameters_are_called(registry: Registry) -> None:
    read = registry.read()
    assert read, "no source is read"
    for source in read:
        assert source.access is not None, source.id
        assert source.access.query is not None, source.id
        assert source.mapping is not None, source.id
        assert source.mapping.domain in source.domains, source.id
        # A feature service names the parameter for a box itself, and answers in pages.
        named = source.access.area == "box" and source.access.adapter != "arcgis"
        assert (source.access.query.box is not None) == named, source.id
        assert (source.access.query.page_size is not None) == (source.access.adapter == "arcgis"), source.id
        listed = source.access.adapter in ("json", "xml") and source.mapping.nothing not in ("never", "all-quiet")
        assert (source.mapping.records is not None) == listed, source.id
        assert (source.access.query.countries is not None) == (source.access.area == "countries"), source.id
        sites = source.access.area == "sites"
        assert (source.access.query.sites is not None) == sites, source.id
        assert (source.mapping.area == "site") == sites, source.id
        assert (source.coverage is not None and source.coverage.kind == "sites") == sites, source.id
        assert (source.mapping.code_list is not None) == (source.mapping.area == "country"), source.id
        assert (source.mapping.root is not None) == (source.access.adapter == "xml"), source.id
        if source.mapping.area == "coverage":
            assert source.coverage is not None, source.id
            assert source.coverage.kind == "countries", source.id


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
            query=None,
        ),
        limits=Limits(rate=Rate(requests=10, seconds=1, page="https://alerts.example/limits")),
        mapping=None,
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
    write(
        tmp_path, ASKED.replace("  area: states\n", "  area: states\n  key: {name: TEST_API_KEY, header: X-Api-Key}\n")
    )
    access = load_registry(tmp_path, source_schema)["test-alerts"].access
    assert access is not None
    assert access.key == KeyName(name="TEST_API_KEY", header="X-Api-Key", parameter=None)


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
            "  area: states\n  key: {name: s3cr3t-value, header: X-Api-Key}\n",
            "test-alerts.yaml: /access/key/name: 's3cr3t-value' does not match",
            id="a key where its name belongs",
        ),
        pytest.param(
            "  area: states\n",
            "  area: states\n  key: {name: DATABASE_PASSWORD, header: X-Api-Key}\n",
            "test-alerts.yaml: /access/key/name: 'DATABASE_PASSWORD' does not match",
            id="another secret named as the key",
        ),
        pytest.param(
            "  area: states\n",
            "  area: states\n  key: {name: ANTHROPIC_API_KEY, header: X-Api-Key}\n",
            "test-alerts.yaml: /access/key/name: 'ANTHROPIC_API_KEY' should not be valid under",
            id="the model's key named as the source's",
        ),
        pytest.param(
            "  area: states\n",
            "  area: states\n  key: {name: TEST_API_KEY}\n",
            "test-alerts.yaml: /access/key: {'name': 'TEST_API_KEY'} is not valid under any of the given schemas",
            id="a key that does not say how it is sent",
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


# How a source is asked and read: the parameters and the mapping.


def test_the_parameters_and_the_mapping_are_read_whole(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, READ)
    registry = load_registry(tmp_path, source_schema)
    source = registry["test-alerts"]
    assert registry.read() == (source,)
    assert source.access is not None
    assert source.access.area == "box"
    assert source.access.query == Query(
        fixed={"format": "geojson"},
        box=BoxNames(west="minlon", south="minlat", east="maxlon", north="maxlat"),
        window=WindowNames(start="from", end="to"),
        page_size=None,
        countries=None,
        zones=None,
    )
    assert source.mapping == FieldMap(
        nothing="no-features",
        area="geometry",
        name="place",
        kind=Level(value="alert", field=None, table=None, bands=None),
        domain="weather",
        category="Met",
        severity=Level(
            value=None,
            field="level",
            table=None,
            bands=(Band(below=2, level="Minor"), Band(below=4.5, level="Severe"), Band(below=None, level="Extreme")),
        ),
        urgency=Level(value="Immediate", field=None, table=None, bands=None),
        certainty=Level(value=None, field="status", table={"confirmed": "Observed", "forecast": "Likely"}, bands=None),
        response=Level(value="Monitor", field=None, table=None, bands=None),
        headline="title",
        link="url",
        issued=TimeField(field="sent", format="epoch-ms"),
        effective=None,
        expires=TimeField(field="ends", format="epoch-ms"),
        records=None,
        mapper=None,
        code=None,
        code_list=None,
        zones=None,
        root=None,
    )


def test_a_source_with_no_mapping_is_asked_and_not_yet_read(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, ASKED)
    registry = load_registry(tmp_path, source_schema)
    assert registry.read() == ()
    assert registry["test-alerts"].mapping is None


def test_a_source_asked_about_no_area_names_no_box(tmp_path: Path, source_schema: Path) -> None:
    box = QUERY[QUERY.index("    box:") : QUERY.index("    window:")]
    write(tmp_path, READ.replace("  area: box\n", "  area: none\n").replace(box, ""))
    access = load_registry(tmp_path, source_schema)["test-alerts"].access
    assert access is not None
    assert access.query == Query(
        fixed={"format": "geojson"},
        box=None,
        window=WindowNames(start="from", end="to"),
        page_size=None,
        countries=None,
        zones=None,
    )


def test_the_parts_that_may_be_left_out_are_read_as_none(tmp_path: Path, source_schema: Path) -> None:
    name = "  name:\n    field: place\n"
    issued = "  issued:\n    field: sent\n    time: epoch-ms\n"
    expires = "  expires:\n    field: ends\n    time: epoch-ms\n"
    window = QUERY[QUERY.index("    window:") :]
    text = READ
    for part in (name, issued, expires, window):
        assert part in text
        text = text.replace(part, "")
    write(tmp_path, text)
    source = load_registry(tmp_path, source_schema)["test-alerts"]
    assert source.access is not None
    assert source.access.query is not None
    assert source.access.query.window is None
    assert source.mapping is not None
    assert (source.mapping.name, source.mapping.issued, source.mapping.effective, source.mapping.expires) == (
        None,
        None,
        None,
        None,
    )


def test_a_mapping_cannot_be_changed_after_it_is_read(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, READ)
    source = load_registry(tmp_path, source_schema)["test-alerts"]
    assert source.access is not None
    assert source.access.query is not None
    assert source.mapping is not None
    assert source.mapping.certainty.table is not None
    with pytest.raises(TypeError):
        source.access.query.fixed["format"] = "csv"  # type: ignore[index]
    with pytest.raises(TypeError):
        source.mapping.certainty.table["rumoured"] = "Observed"  # type: ignore[index]
    with pytest.raises(dataclasses.FrozenInstanceError):
        source.mapping.domain = "advisories"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        pytest.param(
            "      - below: 4.5\n",
            "      - below: 1\n",
            "test-alerts.yaml: /mapping/severity/bands: the bounds must rise",
            id="a band below the one before it",
        ),
        pytest.param(
            "      - below: 4.5\n",
            "      - below: 2\n",
            "test-alerts.yaml: /mapping/severity/bands: the bounds must rise",
            id="a band no number can fall in",
        ),
        pytest.param(
            "      - below: 2\n        is: Minor\n",
            "      - is: Minor\n",
            "test-alerts.yaml: /mapping/severity/bands: only the last band may have no bound",
            id="a band after the one that takes every number",
        ),
        pytest.param(
            MAPPING[MAPPING.index("    bands:") : MAPPING.index("  urgency:")],
            "    bands: []\n",
            "test-alerts.yaml: /mapping/severity/bands: [] should be non-empty",
            id="no band",
        ),
        pytest.param(
            "    value: weather\n",
            "    value: health\n",
            "test-alerts.yaml: /mapping/domain: health is not a domain the source serves",
            id="a domain the source does not serve",
        ),
        pytest.param(
            QUERY,
            "",
            "test-alerts.yaml: /access: 'query' is a required property",
            id="a mapping and no parameters",
        ),
        pytest.param(
            QUERY[QUERY.index("    box:") : QUERY.index("    window:")],
            "",
            "test-alerts.yaml: /access/query: 'box' is a required property",
            id="asked by box, and no names for the box",
        ),
        pytest.param(
            "  area: box\n",
            "  area: none\n",
            "test-alerts.yaml: /access/query: False schema does not allow {'west': 'minlon'",
            id="names for a box, and not asked by box",
        ),
        pytest.param(
            "      format: geojson\n",
            "      format: 7\n",
            "test-alerts.yaml: /access/query/fixed/format: 7 is not of type 'string'",
            id="a fixed value that is not text",
        ),
        pytest.param(
            "      west: minlon\n",
            '      west: "min lon"\n',
            "test-alerts.yaml: /access/query/box/west: 'min lon' does not match",
            id="a parameter name with a space",
        ),
        pytest.param(
            "        is: Severe\n",
            "        is: Dire\n",
            "test-alerts.yaml: /mapping/severity/bands/1/is: 'Dire' is not one of "
            "['Minor', 'Moderate', 'Severe', 'Extreme', 'Unknown']",
            id="a band whose level is not on the scale",
        ),
        pytest.param(
            "      forecast: Likely\n",
            "      forecast: Maybe\n",
            "test-alerts.yaml: /mapping/certainty/table/forecast: 'Maybe' is not one of "
            "['Unlikely', 'Possible', 'Likely', 'Observed', 'Unknown']",
            id="a row whose level is not on the scale",
        ),
        pytest.param(
            "    value: Immediate\n",
            "    value: Soon\n",
            "test-alerts.yaml: /mapping/urgency/value: 'Soon' is not one of "
            "['Past', 'Future', 'Expected', 'Immediate', 'Unknown']",
            id="a fixed level that is not on the scale",
        ),
        pytest.param(
            "    value: alert\n",
            "    value: rumour\n",
            "test-alerts.yaml: /mapping/kind/value: 'rumour' is not one of",
            id="a kind that does not exist",
        ),
        pytest.param(
            "  urgency:\n    value: Immediate\n",
            "  urgency:\n    value: Immediate\n    field: when\n",
            "test-alerts.yaml: /mapping/urgency: {'value': 'Immediate', 'field': 'when'} is not valid",
            id="a level filled two ways",
        ),
        pytest.param(
            "    table:\n      confirmed: Observed\n      forecast: Likely\n",
            "",
            "test-alerts.yaml: /mapping/certainty: {'field': 'status'} is not valid",
            id="a field with no table and no bands",
        ),
        pytest.param(
            "  headline:\n    field: title\n",
            "",
            "test-alerts.yaml: /mapping: 'headline' is a required property",
            id="no headline",
        ),
        pytest.param(
            "    field: title\n",
            "    field: properties.title\n",
            "test-alerts.yaml: /mapping/headline/field: 'properties.title' does not match",
            id="a field that is a path",
        ),
        pytest.param(
            "    field: ends\n    time: epoch-ms\n",
            "    field: ends\n    time: rfc-822\n",
            "test-alerts.yaml: /mapping/expires/time: 'rfc-822' is not one of "
            "['epoch-ms', 'rfc3339', 'utc-slashes', 'utc-plain']",
            id="a way of writing a time no adapter reads",
        ),
        pytest.param(
            "  nothing: no-features\n",
            "  nothing: no-records\n",
            "test-alerts.yaml: /mapping/nothing: 'no-records' is not one of ['no-features', 'all-quiet']",
            id="a way of saying nothing that is another pattern's",
        ),
        pytest.param(
            "  area: geometry\n",
            "  area: geometry\n  records: alerts\n",
            "test-alerts.yaml: /mapping: False schema does not allow 'alerts'",
            id="a list of records named for a feature collection",
        ),
        pytest.param(
            "  area: geometry\n",
            "  area: geometry\n  mapper: us-made-up\n",
            "test-alerts.yaml: /mapping/mapper: 'us-made-up' is not one of",
            id="a mapper that does not exist",
        ),
        pytest.param(
            "    window:\n",
            "    page:\n      size: 100\n    window:\n",
            "test-alerts.yaml: /access/query: False schema does not allow {'size': 100}",
            id="a page size for a pattern that does not page",
        ),
        pytest.param(
            "  area: geometry\n",
            "  area: county-codes\n",
            "test-alerts.yaml: /mapping/area: 'county-codes' is not one of "
            "['geometry', 'country', 'coverage', 'zones', 'outlines', 'tile', 'site']",
            id="a resolver that does not exist",
        ),
        pytest.param(
            "  response:\n",
            "  colour:\n    value: red\n  response:\n",
            "test-alerts.yaml: /mapping: Additional properties are not allowed ('colour' was unexpected)",
            id="a part a finding does not have",
        ),
    ],
)
def test_one_fault_in_how_it_is_read_refuses_the_registry(
    tmp_path: Path, source_schema: Path, old: str, new: str, problem: str
) -> None:
    assert READ.count(old) == 1
    (tmp_path / "test-alerts.yaml").write_text(READ.replace(old, new), encoding="utf-8")
    problems = refused(tmp_path, source_schema)
    assert len(problems) == 1, problems
    assert problems[0].startswith(problem), problems[0]


def test_a_source_that_is_not_asked_cannot_be_read(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, ASKED.replace(ACCESS, "").replace(LIMITS, "") + MAPPING)
    assert refused(tmp_path, source_schema) == ("test-alerts.yaml: /: 'access' is a dependency of 'mapping'",)


def test_a_link_only_source_cannot_be_read(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, LINK_ONLY + MAPPING.replace("value: weather", "value: health"))
    needs_access, forbidden = refused(tmp_path, source_schema)
    assert needs_access == "test-notices.yaml: /: 'access' is a dependency of 'mapping'"
    assert forbidden.startswith("test-notices.yaml: /: False schema does not allow {'nothing': 'no-features'")


# The other two patterns: a feature service, and JSON of the source's own shape.

SERVICE = (
    READ.replace("  adapter: geojson\n", "  adapter: arcgis\n")
    .replace(QUERY[QUERY.index("    box:") :], "    page:\n      size: 200\n")
    .replace("  link:\n    field: url\n", "")
    .replace("  area: geometry\n", "  area: geometry\n  mapper: us-nifc-wildfires\n")
)
OWN_SHAPE = (
    READ.replace("  adapter: geojson\n", "  adapter: json\n")
    .replace("  nothing: no-features\n", "  nothing: no-records\n")
    .replace("  area: geometry\n", "  area: geometry\n  records: alerts\n")
    .replace("    time: epoch-ms\n  expires:", "    time: rfc3339\n  expires:")
)
COUNTRIES = OWN_SHAPE.replace(
    "  area: geometry\n", "  area: country\n  code:\n    field: iso\n    list: iso-3166-1-alpha-2\n"
)
BY_COUNTRY = (
    COUNTRIES.replace(
        "  area: box\n" + QUERY, "  area: countries\n  query:\n    countries:\n      list: gov-uk-names\n"
    )
    .replace("  nothing: no-records\n", "  nothing: never\n")
    .replace("  records: alerts\n", "")
    .replace("    list: iso-3166-1-alpha-2\n", "    list: gov-uk-names\n")
)


def test_a_source_asked_by_country_names_the_list_of_its_names_for_them(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, BY_COUNTRY)
    source = load_registry(tmp_path, source_schema)["test-alerts"]
    assert source.access is not None
    assert source.access.area == "countries"
    assert source.access.query == Query(
        fixed={}, box=None, window=None, page_size=None, countries="gov-uk-names", zones=None
    )
    assert source.mapping is not None
    assert (source.mapping.nothing, source.mapping.records) == ("never", None)
    assert (source.mapping.code, source.mapping.code_list) == ("iso", "gov-uk-names")


ZONED = (
    READ.replace(
        "  area: box\n" + QUERY,
        "  area: zones\n  query:\n    zones:\n      parameter: area\n      address: https://api.alerts.example/zones\n",
    )
    .replace("  area: geometry\n", "  area: zones\n  zones:\n    field: zones\n")
    .replace(
        "  response:\n    value: Monitor\n", "  response:\n    field: response\n    table:\n      Evacuate: Evacuate\n"
    )
)


def test_a_source_asked_by_zones_names_its_parameter_and_where_a_zone_is_fetched(
    tmp_path: Path, source_schema: Path
) -> None:
    write(tmp_path, ZONED)
    source = load_registry(tmp_path, source_schema)["test-alerts"]
    assert source.access is not None
    assert source.access.area == "zones"
    assert source.access.query is not None
    assert source.access.query.zones == ZoneNames(parameter="area", address="https://api.alerts.example/zones")
    assert source.mapping is not None
    assert (source.mapping.area, source.mapping.zones) == ("zones", "zones")
    assert source.mapping.response == Level(value=None, field="response", table={"Evacuate": "Evacuate"}, bands=None)


POINTS = (
    READ.replace("  area: box\n" + QUERY, "  area: point\n  query:\n    point:\n      follow: forecast\n")
    .replace("  nothing: no-features\n", "  nothing: all-quiet\n")
    .replace(
        "  area: geometry\n",
        "  area: tile\n  layout: us-nws-forecast\n  quiet:\n    field: condition\n    values: [skc, few]\n",
    )
    .replace("  expires:\n", "  effective:\n    field: starts\n    time: epoch-ms\n  expires:\n")
)
DRAWN = READ.replace(
    "  area: box\n" + QUERY,
    "  area: none\n"
    "  query:\n"
    "    recent:\n"
    "      start: fromDate\n"
    "      end: toDate\n"
    "      days: 14\n"
    "    outlines:\n"
    "      address: https://api.alerts.example/outline\n"
    "      without:\n"
    "        field: Class\n"
    "        values: [Everywhere]\n",
).replace("  area: geometry\n", "  area: outlines\n  outline:\n    field: shape\n")


def test_a_source_asked_at_points_says_what_to_follow_and_what_is_quiet(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, POINTS)
    source = load_registry(tmp_path, source_schema)["test-alerts"]
    assert source.access is not None
    assert source.access.area == "point"
    assert source.access.query is not None
    assert source.access.query.follow == "forecast"
    assert source.mapping is not None
    assert (source.mapping.area, source.mapping.nothing, source.mapping.layout) == (
        "tile",
        "all-quiet",
        "us-nws-forecast",
    )
    assert source.mapping.quiet == Values(field="condition", values=frozenset({"skc", "few"}))
    assert source.mapping.quiet.holds({"condition": "skc"})
    assert not source.mapping.quiet.holds({"condition": "snow"})
    assert not source.mapping.quiet.holds({})


def test_a_source_that_draws_its_records_elsewhere_says_where(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, DRAWN)
    source = load_registry(tmp_path, source_schema)["test-alerts"]
    assert source.access is not None
    assert source.access.query is not None
    assert source.access.query.recent == RecentNames(start="fromDate", end="toDate", days=14)
    assert source.access.query.outlines == OutlineNames(
        address="https://api.alerts.example/outline",
        without=Values(field="Class", values=frozenset({"Everywhere"})),
    )
    assert source.mapping is not None
    assert (source.mapping.area, source.mapping.outline) == ("outlines", "shape")


FEED = (
    OWN_SHAPE.replace("  adapter: json\n", "  adapter: xml\n")
    .replace("  area: geometry\n  records: alerts\n", "  area: coverage\n  root: alerts\n  records: alert\n")
    .replace("    field: ends\n    time: epoch-ms\n", "    field: ends\n    time: utc-slashes\n")
)


def test_a_feed_names_its_outermost_element_and_its_record(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, FEED)
    mapping = load_registry(tmp_path, source_schema)["test-alerts"].mapping
    assert mapping is not None
    assert (mapping.root, mapping.records, mapping.nothing) == ("alerts", "alert", "no-records")
    assert mapping.expires == TimeField(field="ends", format="utc-slashes")


def test_a_record_may_be_placed_by_the_whole_of_a_coverage_that_lists_countries(
    tmp_path: Path, source_schema: Path
) -> None:
    write(tmp_path, FEED)
    source = load_registry(tmp_path, source_schema)["test-alerts"]
    assert source.mapping is not None
    assert source.mapping.area == "coverage"
    assert source.coverage == Coverage(kind="countries", codes=("US", "PR"))


def test_a_feature_service_gives_a_page_size_and_names_no_box(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, SERVICE)
    source = load_registry(tmp_path, source_schema)["test-alerts"]
    assert source.access is not None
    assert source.access.query == Query(
        fixed={"format": "geojson"}, box=None, window=None, page_size=200, countries=None, zones=None
    )
    assert source.mapping is not None
    assert (source.mapping.mapper, source.mapping.records) == ("us-nifc-wildfires", None)


def test_a_mapping_with_no_field_for_the_link_has_none(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, SERVICE)
    mapping = load_registry(tmp_path, source_schema)["test-alerts"].mapping
    assert mapping is not None
    assert mapping.link is None


def test_json_of_the_sources_own_shape_names_its_list_of_records(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, OWN_SHAPE)
    mapping = load_registry(tmp_path, source_schema)["test-alerts"].mapping
    assert mapping is not None
    assert (mapping.records, mapping.nothing, mapping.mapper) == ("alerts", "no-records", None)
    assert mapping.issued == TimeField(field="sent", format="rfc3339")


def test_a_record_placed_by_a_country_names_the_field_that_holds_its_code(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, COUNTRIES)
    mapping = load_registry(tmp_path, source_schema)["test-alerts"].mapping
    assert mapping is not None
    assert (mapping.area, mapping.code) == ("country", "iso")


def test_a_source_that_sends_no_parameters_says_so_with_an_empty_query(tmp_path: Path, source_schema: Path) -> None:
    write(tmp_path, READ.replace("  area: box\n" + QUERY, "  area: none\n  query: {}\n"))
    access = load_registry(tmp_path, source_schema)["test-alerts"].access
    assert access is not None
    assert access.query == Query(fixed={}, box=None, window=None, page_size=None, countries=None, zones=None)


@pytest.mark.parametrize(
    ("text", "old", "new", "problems"),
    [
        pytest.param(
            SERVICE,
            "    page:\n      size: 200\n",
            "",
            ["/access/query: 'page' is a required property"],
            id="a feature service with no page size",
        ),
        pytest.param(
            SERVICE,
            "      size: 200\n",
            "      size: 0\n",
            ["/access/query/page/size: 0 is less than the minimum of 1"],
            id="a page of no records",
        ),
        pytest.param(
            SERVICE,
            "    page:\n",
            QUERY[QUERY.index("    box:") : QUERY.index("    window:")] + "    page:\n",
            ["/access/query: False schema does not allow {'west': 'minlon'"],
            id="a feature service with names for a box",
        ),
        pytest.param(
            OWN_SHAPE,
            "  records: alerts\n",
            "",
            ["/mapping: 'records' is a required property"],
            id="json with no name for its list of records",
        ),
        pytest.param(
            OWN_SHAPE,
            "  nothing: no-records\n",
            "  nothing: no-features\n",
            ["/mapping/nothing: 'no-features' is not one of ['no-records', 'never', 'all-quiet']"],
            id="json that says nothing as a feature collection does",
        ),
        pytest.param(
            COUNTRIES,
            "  code:\n    field: iso\n    list: iso-3166-1-alpha-2\n",
            "",
            ["/mapping: 'code' is a required property"],
            id="placed by a country, and no field for its code",
        ),
        pytest.param(
            COUNTRIES,
            "    list: iso-3166-1-alpha-2\n",
            "    list: fips-10-4\n",
            ["/mapping/code/list: 'fips-10-4' is not one of ['iso-3166-1-alpha-2', 'gov-uk-names']"],
            id="a code list with no outlines",
        ),
        pytest.param(
            COUNTRIES,
            "  area: country\n",
            "  area: geometry\n",
            ["/mapping: False schema does not allow {'field': 'iso'"],
            id="a code for a record that draws itself",
        ),
        pytest.param(
            OWN_SHAPE,
            "  records: alerts\n",
            "  records: data.alerts\n",
            ["/mapping/records: 'data.alerts' does not match"],
            id="a list of records inside another property",
        ),
        pytest.param(
            ZONED,
            "  query:\n    zones:\n      parameter: area\n      address: https://api.alerts.example/zones\n",
            "  query: {}\n",
            ["/access/query: 'zones' is a required property"],
            id="asked by zones, and no parameter for them",
        ),
        pytest.param(
            ZONED,
            "      address: https://api.alerts.example/zones\n",
            "      address: https://api.alerts.example/zones/\n",
            ["/access/query/zones/address: 'https://api.alerts.example/zones/' does not match"],
            id="an address for zones that ends in a slash",
        ),
        pytest.param(
            READ,
            "    window:\n",
            "    zones:\n      parameter: area\n      address: https://api.alerts.example/zones\n    window:\n",
            ["/access/query: False schema does not allow {'parameter': 'area'"],
            id="zones for a source asked by a box",
        ),
        pytest.param(
            ZONED,
            "  zones:\n    field: zones\n",
            "",
            ["/mapping: 'zones' is a required property"],
            id="placed by zones, and no field for them",
        ),
        pytest.param(
            READ,
            "  area: geometry\n",
            "  area: geometry\n  zones:\n    field: zones\n",
            ["/mapping: False schema does not allow {'field': 'zones'}"],
            id="a field for zones for a record that draws itself",
        ),
        pytest.param(
            ZONED,
            "      Evacuate: Evacuate\n",
            "      Evacuate: Leave\n",
            ["/mapping/response/table/Evacuate: 'Leave' is not one of"],
            id="a response that is not on the list",
        ),
        pytest.param(
            ZONED,
            "    table:\n      Evacuate: Evacuate\n",
            "",
            ["/mapping/response: {'field': 'response'} is not valid"],
            id="a response from a field with no table",
        ),
        pytest.param(
            ZONED,
            "      Evacuate: Evacuate\n",
            "      Evacuate: Unknown\n",
            ["/mapping/response/table/Evacuate: 'Unknown' is not one of"],
            id="a response of Unknown, which the list does not have",
        ),
        pytest.param(
            BY_COUNTRY,
            "  query:\n    countries:\n      list: gov-uk-names\n",
            "  query: {}\n",
            ["/access/query: 'countries' is a required property"],
            id="asked by country, and no list of names",
        ),
        pytest.param(
            BY_COUNTRY,
            "      list: gov-uk-names\n",
            "      list: fips-10-4\n",
            ["/access/query/countries/list: 'fips-10-4' is not one of ['gov-uk-names']"],
            id="asked by country, by a list nobody keeps",
        ),
        pytest.param(
            OWN_SHAPE,
            "    window:\n",
            "    countries:\n      list: gov-uk-names\n    window:\n",
            ["/access/query: False schema does not allow {'list': 'gov-uk-names'}"],
            id="a list of names for a source asked by a box",
        ),
        pytest.param(
            BY_COUNTRY,
            "  nothing: never\n",
            "  nothing: never\n  records: alerts\n",
            ["/mapping: False schema does not allow 'alerts'"],
            id="a list of records in an answer that is one record",
        ),
        pytest.param(
            READ,
            "  nothing: no-features\n",
            "  nothing: never\n",
            ["/mapping/nothing: 'never' is not one of ['no-features', 'all-quiet']"],
            id="a feature collection that never says nothing",
        ),
        pytest.param(
            FEED,
            "  root: alerts\n",
            "",
            ["/mapping: 'root' is a required property"],
            id="a feed with no name for its outermost element",
        ),
        pytest.param(
            FEED,
            "  records: alert\n",
            "",
            ["/mapping: 'records' is a required property"],
            id="a feed with no name for a record",
        ),
        pytest.param(
            OWN_SHAPE,
            "  records: alerts\n",
            "  records: alerts\n  root: answer\n",
            ["/mapping: False schema does not allow 'answer'"],
            id="an outermost element for a pattern that has none",
        ),
        pytest.param(
            POINTS,
            "    point:\n      follow: forecast\n",
            "    fixed:\n      units: us\n",
            ["/access/query: 'point' is a required property"],
            id="points with nothing to follow",
        ),
        pytest.param(
            POINTS,
            "  quiet:\n    field: condition\n    values: [skc, few]\n",
            "",
            ["/mapping: 'quiet' is a required property"],
            id="a forecast with nothing quiet",
        ),
        pytest.param(
            POINTS,
            "  area: tile\n",
            "  area: geometry\n",
            ["/mapping/area: 'tile' was expected"],
            id="a forecast placed by its own outline",
        ),
        pytest.param(
            READ,
            "  area: geometry\n",
            "  area: tile\n",
            ["/mapping/area: 'tile' should not be valid under"],
            id="a square for a source not asked at points",
        ),
        pytest.param(
            READ,
            "  nothing: no-features\n",
            "  nothing: all-quiet\n",
            ["/mapping/nothing: 'all-quiet' should not be valid under"],
            id="quiet records in a source not asked at points",
        ),
        pytest.param(
            DRAWN,
            "  outline:\n    field: shape\n",
            "",
            ["/mapping: 'outline' is a required property"],
            id="outlines with no field that holds the address",
        ),
        pytest.param(
            DRAWN,
            "      days: 14\n",
            "      days: 0\n",
            ["/access/query/recent/days: 0 is less than the minimum of 1"],
            id="no recent days",
        ),
        pytest.param(
            FEED,
            "  root: alerts\n",
            "  root: ntas:alerts\n",
            ["/mapping/root: 'ntas:alerts' does not match"],
            id="an outermost element with a prefix",
        ),
        pytest.param(
            FEED,
            "coverage:\n  countries: [US, PR]\n",
            "coverage: global\n",
            ["/coverage: 'global' is not of type 'object'"],
            id="placed by a coverage that is everywhere",
        ),
        pytest.param(
            FEED,
            "coverage:\n  countries: [US, PR]\n",
            "coverage:\n  world_except: [US]\n",
            ["/coverage: 'countries' is a required property"],
            id="placed by a coverage that is the rest of the world",
        ),
    ],
)
def test_one_fault_in_another_pattern_refuses_the_registry(
    tmp_path: Path, source_schema: Path, text: str, old: str, new: str, problems: list[str]
) -> None:
    assert text.count(old) == 1
    (tmp_path / "test-alerts.yaml").write_text(text.replace(old, new), encoding="utf-8")
    found = refused(tmp_path, source_schema)
    assert len(found) == len(problems), found
    for one, problem in zip(found, problems, strict=True):
        assert one.startswith(f"test-alerts.yaml: {problem}"), one
