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

It asks the source once, through the same client and the same request as the
adapter. So far it records sources of the "geojson" pattern.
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

import httpx

from agents.sources.adapters import geojson
from agents.sources.client import Client
from agents.sources.clock import stamp
from agents.sources.question import Window
from agents.sources.registry import Source, load_registry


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


def replay(recordings: Iterable[Recording]) -> httpx.MockTransport:
    """A transport that answers from recordings, and from nothing else.

    A request is matched by its address and its parameters, exactly. One that
    matches no recording is a fault in the test, and raises.
    """
    held = {(recording.address, tuple(sorted(recording.parameters.items()))): recording for recording in recordings}

    def answer(request: httpx.Request) -> httpx.Response:
        address = str(request.url.copy_with(query=None))
        asked = (address, tuple(sorted(request.url.params.multi_items())))
        if asked not in held:
            raise LookupError(f"no recording answers {request.url}")
        recording = held[asked]
        return httpx.Response(
            recording.status, content=recording.body, headers={"content-type": recording.content_type}
        )

    return httpx.MockTransport(answer)


async def record(source: Source, name: str, client: Client, address: str, parameters: Mapping[str, str]) -> Recording:
    """Ask a source once and return the recording. Refuses a source whose
    licence does not allow its results to be passed on."""
    reading = source.licence.reading if source.licence is not None else None
    if reading is None or not reading.redistribute:
        raise PermissionError(f"{source.id}: its licence does not allow a recording to be committed (ADR 0021)")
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


async def _main(arguments: argparse.Namespace) -> None:
    registry = load_registry(arguments.sources, arguments.schema)
    source = registry[arguments.source]
    window = Window(start=_time(arguments.start), end=_time(arguments.end))
    address, parameters = geojson.request(source, _envelope(arguments.box), window)
    async with Client.from_environment() as client:
        recording = await record(source, arguments.name, client, address, parameters)
    write(arguments.out, recording)
    sys.stdout.write(f"recorded {len(recording.body)} bytes as {arguments.out / source.id / arguments.name}.body\n")


def main() -> None:
    root = Path(__file__).resolve().parents[4]
    parser = argparse.ArgumentParser(description="Record one response of a source, for the tests.")
    parser.add_argument("source", help="the source's id in the registry")
    parser.add_argument("name", help="a name for the case, such as quakes")
    parser.add_argument("--box", required=True, help="west,south,east,north in degrees")
    parser.add_argument("--start", required=True, help="the start of the time asked about, as 2026-12-01T00:00:00Z")
    parser.add_argument("--end", required=True, help="its end, in the same form")
    parser.add_argument("--sources", type=Path, default=root / "sources")
    parser.add_argument("--schema", type=Path, default=root / "schema" / "source.schema.json")
    parser.add_argument("--out", type=Path, default=root / "app" / "tests" / "recordings")
    asyncio.run(_main(parser.parse_args()))


if __name__ == "__main__":
    main()
