"""recorder.py: record a source's response, and play recordings back.

Recorded responses are the tests' sources (ADR 0022, 0040). The tests never
call a source: they hand the client a transport that answers from recordings.

A recording is two files, named for the source and the case:

  <directory>/<source id>/<name>.body        the body, byte for byte
  <directory>/<source id>/<name>.meta.json   the address, the parameters,
                                             the status, the content type
                                             and when it was recorded

The body is kept as it arrived, in a file of its own, so that its hash is
the hash the evidence store would give it and no editor reformats it.

A recording holds no request header and no key (ADR 0022). The contact
address is a header, so it is never in one.

A recording is committed only where the source's licence allows
redistribution (ADR 0021). record() refuses a source whose licence does not.
Such a source is tested on a response written by hand in the same shape.

To record, from app/, with SOURCES_CONTACT set:

  uv run python -m agents.sources.recorder us-usgs-earthquakes quakes \\
      --box -121,32,-114,37 --start 2026-11-27T00:00:00Z --end 2026-12-11T00:00:00Z

It asks through the source's own adapter, so every request is one the app
would send, and keeps each response the answer took: one, or as many as the
source needs. One is kept under the name given, and several under the name
and a number, in the order they arrived. An answer the adapter cannot read
is not kept.

A facility source lists places, and is asked about everywhere within some
distance of a point, a distance for each kind (ADR 0050):

  uv run python -m agents.sources.recorder us-usgs-structures leadville \\
      --near -106.3907,39.1528 --km hospital=100,station=50

A source of the past is asked with --box, --start and --end, the dates of a
plan, and counted by the numbers in the policy bundle (ADR 0051).
"""

import argparse
import asyncio
import datetime
import json
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Self

import httpx
import yaml

from agents.envelope import within
from agents.sources import facilities, history
from agents.sources.adapters.choose import adapter_for
from agents.sources.answer import Answer
from agents.sources.client import Client, Response
from agents.sources.clock import stamp
from agents.sources.facilities import Listed
from agents.sources.fetch import Fetcher
from agents.sources.outlines import Outlines, load_outlines
from agents.sources.question import Window
from agents.sources.reached import NotReached
from agents.sources.registry import Access, Source, load_registry
from agents.sources.stores import MemoryCache, MemoryEvidence


@dataclass(frozen=True, slots=True)
class Recording:
    source: str
    name: str
    address: str
    parameters: Mapping[str, str]
    status: int
    content_type: str
    recorded: datetime.datetime
    body: bytes


def write(directory: Path, recording: Recording) -> None:
    """Write a recording as its two files."""
    folder = directory / recording.source
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{recording.name}.body").write_bytes(recording.body)
    meta = {
        "address": recording.address,
        "parameters": dict(sorted(recording.parameters.items())),
        "status": recording.status,
        "content_type": recording.content_type,
        "recorded": stamp(recording.recorded),
    }
    (folder / f"{recording.name}.meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


def load(directory: Path, source: str, name: str) -> Recording:
    """Read one recording."""
    folder = directory / source
    meta = json.loads((folder / f"{name}.meta.json").read_text(encoding="utf-8"))
    return Recording(
        source=source,
        name=name,
        address=meta["address"],
        parameters=MappingProxyType(dict(meta["parameters"])),
        status=meta["status"],
        content_type=meta["content_type"],
        recorded=datetime.datetime.strptime(meta["recorded"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.UTC),
        body=(folder / f"{name}.body").read_bytes(),
    )


def load_all(directory: Path) -> tuple[Recording, ...]:
    """Every recording under a directory, in the order of source and name."""
    return tuple(
        load(directory, meta.parent.name, meta.name.removesuffix(".meta.json"))
        for meta in sorted(directory.glob("*/*.meta.json"))
    )


def replay(recordings: Iterable[Recording], without: frozenset[str] = frozenset()) -> httpx.MockTransport:
    """A transport that answers from recordings, and from nothing else.

    A request is matched by its address and its parameters, exactly. One that
    matches no recording is a fault in the test, and raises. `without` names
    the parameters that carry a key: a recording never holds one.
    """
    held = {(recording.address, tuple(sorted(recording.parameters.items()))): recording for recording in recordings}

    def answer(request: httpx.Request) -> httpx.Response:
        address = str(request.url.copy_with(query=None))
        asked = (address, tuple(sorted(one for one in request.url.params.multi_items() if one[0] not in without)))
        if asked not in held:
            raise LookupError(f"no recording answers {request.url}")
        recording = held[asked]
        return httpx.Response(
            recording.status, content=recording.body, headers={"content-type": recording.content_type}
        )

    return httpx.MockTransport(answer)


class NotingClient(Client):
    """A client that keeps each whole answer it was given."""

    noted: list[tuple[str, Mapping[str, str], Response]]

    async def __aenter__(self) -> Self:
        self.noted = []
        return await super().__aenter__()

    async def get(self, access: Access, address: str, parameters: Mapping[str, str]) -> Response:
        response = await super().get(access, address, parameters)
        self.noted.append((address, dict(parameters), response))
        return response


def _may_be_recorded(source: Source) -> None:
    reading = source.licence.reading if source.licence is not None else None
    if reading is None or not reading.redistribute:
        raise PermissionError(f"{source.id}: its licence does not allow a recording to be committed (ADR 0021)")


async def record_answer(
    source: Source,
    name: str,
    client: NotingClient,
    envelope: Mapping[str, Any],
    window: Window,
    outlines: Outlines,
    numbers: Mapping[str, Any] | None = None,
) -> tuple[Answer, tuple[Recording, ...]]:
    """Ask a source about an envelope through its adapter, and return the
    answer and every response it took. Refuses a source whose licence does
    not allow its results to be passed on, before anything is sent. Raises
    NotReached if the adapter could not read the answer. `numbers` are what
    a source of the past is counted by."""
    _may_be_recorded(source)
    fetcher = Fetcher(client, MemoryCache(), MemoryEvidence("s3://not-kept"))
    if source.history is not None:
        answer = await history.ask(fetcher, source, envelope, window, numbers or {}, outlines)
    else:
        answer = await adapter_for(source, fetcher, outlines).ask(source, envelope, window)
    if not answer.reached:
        raise NotReached(f"{source.id}: {answer.problem}")
    return answer, _kept(source, name, client)


async def record_places(
    source: Source, name: str, client: NotingClient, areas: Mapping[str, Mapping[str, Any]]
) -> tuple[Listed, tuple[Recording, ...]]:
    """Ask a facility source for the places of each kind in that kind's
    area, and return its list and every response it took. Refuses and
    raises as record_answer does."""
    _may_be_recorded(source)
    fetcher = Fetcher(client, MemoryCache(), MemoryEvidence("s3://not-kept"))
    listed = await facilities.ask(fetcher, source, areas)
    if not listed.reached:
        raise NotReached(f"{source.id}: {listed.problem}")
    return listed, _kept(source, name, client)


def _kept(source: Source, name: str, client: NotingClient) -> tuple[Recording, ...]:
    """Every response an answer took, in the order they arrived."""
    several = len(client.noted) > 1
    return tuple(
        Recording(
            source=source.id,
            name=f"{name}-{number}" if several else name,
            address=address,
            parameters=MappingProxyType(dict(parameters)),
            status=200,
            content_type=response.content_type,
            recorded=response.fetched,
            body=response.body,
        )
        for number, (address, parameters, response) in enumerate(client.noted, 1)
    )


async def record(source: Source, name: str, client: Client, address: str, parameters: Mapping[str, str]) -> Recording:
    """Ask a source once and return the recording. Refuses a source whose
    licence does not allow its results to be passed on."""
    _may_be_recorded(source)
    if source.access is None:
        raise ValueError(f"{source.id}: the entry does not say how it is asked")
    response = await client.get(source.access, address, parameters)
    return Recording(
        source=source.id,
        name=name,
        address=address,
        parameters=MappingProxyType(dict(parameters)),
        status=200,
        content_type=response.content_type,
        recorded=response.fetched,
        body=response.body,
    )


def _time(text: str) -> datetime.datetime:
    return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.UTC)


def _envelope(box: str) -> dict[str, object]:
    """The box, as the polygon an envelope would be."""
    west, south, east, north = (float(part) for part in box.split(","))
    ring = [[west, south], [east, south], [east, north], [west, north], [west, south]]
    return {"type": "Polygon", "coordinates": [ring]}


def _areas(near: str, km: str) -> dict[str, dict[str, Any]]:
    """Everywhere within each kind's distance of a point."""
    longitude, latitude = (float(part) for part in near.split(","))
    plan = {"destination": [{"geometry": {"type": "Point", "coordinates": [longitude, latitude]}}]}
    reach = dict(part.split("=") for part in km.split(","))
    return {kind: within(plan, float(distance) * 1000.0) for kind, distance in reach.items()}


async def _main(arguments: argparse.Namespace) -> None:
    registry = load_registry(arguments.sources, arguments.schema)
    source = registry[arguments.source]
    if source.listing is not None:
        if not (arguments.near and arguments.km):
            raise SystemExit(f"{source.id} lists facilities: give --near and --km")
        async with NotingClient.from_environment() as client:
            listed, kept = await record_places(source, arguments.name, client, _areas(arguments.near, arguments.km))
        _write(arguments.out, source, kept)
        sys.stdout.write(f"{len(listed.places)} places\n")
        return
    if not (arguments.box and arguments.start and arguments.end):
        raise SystemExit(f"{source.id} reports hazards: give --box, --start and --end")
    window = Window(start=_time(arguments.start), end=_time(arguments.end))
    shapes = arguments.sources / "shapes"
    outlines = load_outlines(sorted(shapes.glob("*.geojson")), {"gov-uk-names": shapes / "gov-uk-names.yaml"})
    numbers = yaml.safe_load(arguments.baselines.read_text(encoding="utf-8"))
    async with NotingClient.from_environment() as client:
        answer, kept = await record_answer(
            source, arguments.name, client, _envelope(arguments.box), window, outlines, numbers
        )
    _write(arguments.out, source, kept)
    sys.stdout.write("the source reported nothing\n" if answer.nothing else f"{len(answer.findings)} findings\n")


def _write(out: Path, source: Source, kept: Iterable[Recording]) -> None:
    for recording in kept:
        write(out, recording)
        sys.stdout.write(f"recorded {len(recording.body)} bytes as {out / source.id / recording.name}.body\n")


def main() -> None:
    root = Path(__file__).resolve().parents[4]
    parser = argparse.ArgumentParser(description="Record one response of a source, for the tests.")
    parser.add_argument("source", help="the source's id in the registry")
    parser.add_argument("name", help="a name for the case, such as quakes")
    parser.add_argument("--box", help="west,south,east,north in degrees")
    parser.add_argument("--start", help="the start of the time asked about, as 2026-12-01T00:00:00Z")
    parser.add_argument("--end", help="its end, in the same form")
    parser.add_argument("--near", help="for a facility source: longitude,latitude in degrees")
    parser.add_argument("--km", help="for a facility source: how far to look for each kind, as hospital=100,station=50")
    parser.add_argument("--sources", type=Path, default=root / "sources")
    parser.add_argument("--schema", type=Path, default=root / "schema" / "source.schema.json")
    parser.add_argument("--baselines", type=Path, default=root / "policy/bundle/gonogo/baselines/data.yaml")
    parser.add_argument("--out", type=Path, default=root / "app" / "tests" / "recordings")
    asyncio.run(_main(parser.parse_args()))


if __name__ == "__main__":
    main()
