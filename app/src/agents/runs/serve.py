"""serve.py: the whole app on one machine (ADR 0009, 0044).

  python -m agents serve [--host 127.0.0.1] [--port 8000]

One process runs the api, the worker and the exporter. Between them is a queue in memory,
standing in for the run-requests topic; their events go to a read model in
memory, standing in for the run-events topic and Postgres. Policy is the
pinned OPA, started here on the built bundle and checked for its digest and
contract version before anything is served (ADR 0026, 0027). The graph's
checkpoints are kept in SQLite, so a run waiting for its plan survives a
restart; its events and token do not, since they are in memory. Runs older
than the retention period policy gives are deleted at start and then every
hour (ADR 0046).

It reads:

  GONOGO_POLICY_BUILT   the directory scripts/build-policy.sh wrote. Required
  GONOGO_CHECKPOINTS    the SQLite file. Default ~/.local/state/gonogo/
                        checkpoints.sqlite. Never inside the repository: it
                        holds users' plans
  GONOGO_DOWNLOADS      the folder download packs are kept in. Default
                        ~/.local/state/gonogo/downloads. Never inside the
                        repository, for the same reason
  GONOGO_BASEMAP        the map's basemap, cut by scripts/get-basemap.sh.
                        Optional; never inside the repository
  GONOGO_ROUTES         the folder of roads scripts/build-routes.sh wrote. With
                        it the router runs beside OPA, and the app offers a
                        way between places (ADR 0024). Optional; it needs
                        the dependency group "router", and is never inside
                        the repository
  GONOGO_NAMES          the place names scripts/build-names.sh wrote. With
                        them a place can be looked up by name (ADR 0054).
                        Optional; never inside the repository
  MODEL_PROVIDER ...    what models/claude.py reads (ADR 0011)
  SOURCES_LIVE          1 to ask the live sources, with SOURCES_CONTACT set.
                        Otherwise the sources answer from the recordings
                        (ADR 0045)

It listens on the loopback address unless told otherwise. Uvicorn's access
log is off: it would write each client's network address, which is never
logged (ADR 0034).
"""

import argparse
import asyncio
import contextlib
import os
import sys
from collections.abc import Mapping
from pathlib import Path

import uvicorn
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from agents.graph.build import graph
from agents.graph.services import About, Adapters, Documents, Services, fetcher, sources_client
from agents.models.claude import from_environment
from agents.models.roles import Shapes
from agents.names.gazetteer import Gazetteer
from agents.policy.client import CONTRACT, Policy, Unavailable
from agents.policy.local import LocalOPA
from agents.routes.client import Router
from agents.routes.local import LocalRouter
from agents.runs.access import Counts, Tokens
from agents.runs.api import Runs, create
from agents.runs.events import Events
from agents.runs.exporter import Exporter
from agents.runs.packs import Packs
from agents.runs.readmodel import ReadModel
from agents.runs.retention import keep_sweeping
from agents.runs.worker import Request, Worker
from agents.sources.clock import utc_now
from agents.sources.outlines import Outlines, load_outlines
from agents.sources.registry import load_registry

# The repository this module is in: app/src/agents/runs/serve.py.
ROOT = Path(__file__).resolve().parents[4]
CLOUD = "local"
VERSION = "0.0.0"


def checkpoints(environment: Mapping[str, str]) -> Path:
    """Where the checkpoints are kept: never in the repository."""
    named = environment.get("GONOGO_CHECKPOINTS")
    path = Path(named) if named else Path.home() / ".local" / "state" / "gonogo" / "checkpoints.sqlite"
    path = path.expanduser().resolve()
    if ROOT in path.parents:
        raise ValueError(f"{path} is inside the repository; checkpoints hold users' plans")
    return path


def downloads(environment: Mapping[str, str]) -> Path:
    """Where download packs are kept: never in the repository."""
    named = environment.get("GONOGO_DOWNLOADS")
    path = Path(named) if named else Path.home() / ".local" / "state" / "gonogo" / "downloads"
    path = path.expanduser().resolve()
    if path == ROOT or ROOT in path.parents:
        raise ValueError(f"{path} is inside the repository; download packs hold users' plans")
    return path


def basemap(environment: Mapping[str, str]) -> Path | None:
    """The basemap file the map reads, from GONOGO_BASEMAP, or None. It is
    data for this machine, cut by scripts/get-basemap.sh, and never inside
    the repository."""
    given = environment.get("GONOGO_BASEMAP")
    if not given:
        sys.stderr.write("GONOGO_BASEMAP is not set: the map has no basemap (scripts/get-basemap.sh)\n")
        return None
    path = Path(given).expanduser().resolve()
    if ROOT in path.parents:
        raise SystemExit("GONOGO_BASEMAP must be outside the repository")
    return path


def roads(environment: Mapping[str, str]) -> LocalRouter | None:
    """The router, on the roads at GONOGO_ROUTES, or None. Roads that were
    named and cannot be served stop the start: a user who asked for them
    should not find out from a screen that lacks them."""
    given = environment.get("GONOGO_ROUTES")
    if not given:
        sys.stderr.write("GONOGO_ROUTES is not set: ways are drawn by hand (scripts/build-routes.sh)\n")
        return None
    folder = Path(given).expanduser().resolve()
    if ROOT in folder.parents:
        raise SystemExit("GONOGO_ROUTES must be outside the repository")
    try:
        return LocalRouter(folder)
    except FileNotFoundError as error:
        raise SystemExit(str(error)) from error


def names(environment: Mapping[str, str]) -> Gazetteer | None:
    """The place names at GONOGO_NAMES, or None. As with the roads, a file
    that was named and cannot be read stops the start."""
    given = environment.get("GONOGO_NAMES")
    if not given:
        sys.stderr.write("GONOGO_NAMES is not set: places are marked by hand (scripts/build-names.sh)\n")
        return None
    path = Path(given).expanduser().resolve()
    if ROOT in path.parents:
        raise SystemExit("GONOGO_NAMES must be outside the repository")
    try:
        return Gazetteer(path)
    except (FileNotFoundError, ValueError) as error:
        raise SystemExit(str(error)) from error


def outlines() -> Outlines:
    shapes = ROOT / "sources" / "shapes"
    files = ("countries", "nws-forecast-zones", "nws-fire-zones", "nws-counties", "nps-parks")
    return load_outlines([shapes / f"{name}.geojson" for name in files], {"gov-uk-names": shapes / "gov-uk-names.yaml"})


async def serve(host: str, port: int, environment: Mapping[str, str]) -> None:
    built = environment.get("GONOGO_POLICY_BUILT")
    if not built:
        raise SystemExit("set GONOGO_POLICY_BUILT to the directory scripts/build-policy.sh wrote")
    built_path = Path(built)
    digest = (built_path / "digest").read_text(encoding="utf-8").strip()
    store = checkpoints(environment)
    store.parent.mkdir(parents=True, exist_ok=True)
    schemas = ROOT / "app" / "schemas"
    held = outlines()
    async with contextlib.AsyncExitStack() as stack:
        opa = stack.enter_context(
            LocalOPA(ROOT / ".tools" / "bin" / "opa", built_path / "bundle.tar.gz", ROOT / "policy" / "system")
        )
        policy = await stack.enter_async_context(Policy(opa.address, ROOT / "policy" / "schemas" / "decisions"))
        await policy.check(digest)
        try:
            days = await policy.retention()
        except Unavailable as error:
            raise SystemExit(f"policy gives no retention period: {error}") from error
        gazetteer = names(environment)
        if gazetteer is not None:
            stack.enter_context(gazetteer)
        local = roads(environment)
        router = None
        if local is not None:
            stack.enter_context(local)
            router = await stack.enter_async_context(Router(local.address, local.data_date, covers=local.covers))
        client = await stack.enter_async_context(sources_client(environment, ROOT / "app" / "tests" / "recordings"))
        saver = await stack.enter_async_context(AsyncSqliteSaver.from_conn_string(str(store)))
        documents = Documents(schemas)
        services = Services(
            policy=policy,
            model=from_environment(environment, Shapes(schemas)),
            asker=Adapters(fetcher(client), held),
            registry=load_registry(ROOT / "sources", ROOT / "schema" / "source.schema.json"),
            outlines=held,
            documents=documents,
            about=About(cloud=CLOUD, version=VERSION, digest=digest, contract=CONTRACT),
            router=router,
        )
        app = graph(saver, environment)
        queue: asyncio.Queue[Request] = asyncio.Queue()
        read_model = ReadModel()
        counts = Counts(utc_now)
        worker = Worker(app, services, Events(documents, CLOUD, "worker", utc_now), read_model.add, counts)
        tiles = basemap(environment)
        packs = Packs(downloads(environment))
        exporter = Exporter(app, services, packs, counts, days, tiles)
        runs = Runs(app, queue, read_model, Tokens(), counts, CLOUD, packs, router, gazetteer)
        api = create(runs, ROOT / "web", tiles)
        working = asyncio.create_task(worker.serve(queue))
        exporting = asyncio.create_task(exporter.serve())
        sweeping = asyncio.create_task(keep_sweeping(runs, days, utc_now))
        try:
            await uvicorn.Server(uvicorn.Config(api, host=host, port=port, access_log=False)).serve()
        finally:
            working.cancel()
            exporting.cancel()
            sweeping.cancel()


def main(arguments: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m agents", description="Run the gonogo app on this machine.")
    commands = parser.add_subparsers(dest="command", required=True)
    serving = commands.add_parser("serve", help="run the api and the worker in one process")
    serving.add_argument("--host", default="127.0.0.1")
    serving.add_argument("--port", type=int, default=8000)
    given = parser.parse_args(arguments)
    asyncio.run(serve(given.host, given.port, os.environ))
