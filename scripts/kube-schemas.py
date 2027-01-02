# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "pyyaml==6.0.3",
# ]
# ///
"""kube-schemas.py: gather the schemas kubeconform checks rendered charts with.

check.sh checks every chart against Kubernetes' schemas and the operators'
own (ADR 0013). This script puts both kinds of schema in one local folder, so
kubeconform reads only files and never the network.

  crds <out-dir> <chart.tgz | rendered.yaml>...
      Read the CRDs in an upstream chart: those in its archive's crds/, or
      those a chart renders from its templates, as External Secrets does.
      Each version of each CRD becomes <out>/<group>/<kind>_<version>.json,
      the kind in lower case. They come from the pinned chart itself, so a
      resource is checked against the release that will serve it, and from
      no third-party catalogue.

  kubernetes <out-dir> <kubernetes version> <catalogue commit> <rendered.yaml>...
      Fetch the schema of each Kubernetes kind the rendered files use, from
      kubeconform's catalogue at the pinned commit, as
      <out>/<kind><suffix>.json. A kind whose group has a CRD schema in
      <out> is an operator's, and is skipped; so is a CustomResourceDefinition
      itself, which the catalogue has no schema for. kubeconform's own fetching asks for every
      file at once, and raw.githubusercontent.com refuses a CI runner that
      does, so here they are asked one at a time, with retries that wait
      longer each time. A file already in .tools/downloads at that commit is
      not asked again.

The schemas from CRDs are made strict, as kubeconform's openapi2jsonschema
does: an object that lists its properties takes no others, unless the CRD
says it keeps unknown fields. A misspelt field is then an error, not a field
the operator quietly drops. An int-or-string field takes either. The
catalogue's files are its strict ones already.

kubeconform then reads them with -skip CustomResourceDefinition and
  -schema-location '<out>/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json'
  -schema-location '<out>/{{.ResourceKind}}{{.KindSuffix}}.json'

Usage:
  uv run --locked --script scripts/kube-schemas.py crds <out-dir> <chart.tgz | rendered.yaml>...
  uv run --locked --script scripts/kube-schemas.py kubernetes <out-dir> <version> <commit> <rendered.yaml>...
"""

from __future__ import annotations

import json
import pathlib
import shutil
import sys
import tarfile
import time
import urllib.error
import urllib.request
from typing import Any

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
CATALOGUE = "https://raw.githubusercontent.com/yannh/kubernetes-json-schema"
TRIES = 6


def strict(node: Any, close: bool = True) -> Any:
    """Close every object that lists its properties, in place.

    It follows the schema's own keywords, not every mapping in it: under
    "properties" the keys are field names, and a CRD may have a field named
    "properties" (External Secrets' does), which is not a schema keyword. A
    branch of oneOf, anyOf, allOf or not is a constraint on the object
    around it, often naming one field to require it (Strimzi's
    trustedCertificates), so it is left open; its fields are still closed.
    """
    if not isinstance(node, dict):
        return node
    if node.pop("x-kubernetes-int-or-string", False):
        node.pop("type", None)
        node["oneOf"] = [{"type": "string"}, {"type": "integer"}]
    keeps_unknown = node.get("x-kubernetes-preserve-unknown-fields", False)
    if close and "properties" in node and "additionalProperties" not in node and not keeps_unknown:
        node["additionalProperties"] = False
    for field in node.get("properties", {}).values():
        strict(field)
    for keyword in ("items", "additionalProperties"):
        child = node.get(keyword)
        if isinstance(child, list):
            for value in child:
                strict(value)
        else:
            strict(child)
    strict(node.get("not"), close=False)
    for keyword in ("allOf", "anyOf", "oneOf"):
        for value in node.get(keyword, []):
            strict(value, close=False)
    return node


def texts(source: pathlib.Path) -> list[str]:
    """The YAML a source holds: a chart archive's crds/, or a rendered file."""
    if source.suffix != ".tgz":
        return [source.read_text(encoding="utf-8")]
    found = []
    with tarfile.open(source) as archive:
        for member in archive.getmembers():
            parts = pathlib.PurePosixPath(member.name).parts
            if len(parts) == 3 and parts[1] == "crds" and member.isfile():
                found.append(archive.extractfile(member).read().decode("utf-8"))  # type: ignore[union-attr]
    return found


def crds(out: pathlib.Path, sources: list[pathlib.Path]) -> int:
    for source in sources:
        written = 0
        for text in texts(source):
            for document in yaml.safe_load_all(text):
                if not document or document.get("kind") != "CustomResourceDefinition":
                    continue
                spec = document["spec"]
                group = spec["group"]
                kind = spec["names"]["kind"].lower()
                for version in spec["versions"]:
                    schema = version.get("schema", {}).get("openAPIV3Schema")
                    if schema is None:
                        print(f"{kind} {version['name']} has no schema", file=sys.stderr)
                        return 1
                    target = out / group / f"{kind}_{version['name']}.json"
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(json.dumps(strict(schema), indent=1, sort_keys=True) + "\n", encoding="utf-8")
                    written += 1
        if written == 0:
            print(f"{source} holds no CRD", file=sys.stderr)
            return 1
        print(f"{written} schemas from {source.name}")
    return 0


def schema_name(api_version: str, kind: str) -> str:
    """The catalogue's file name, as kubeconform's {{.ResourceKind}}{{.KindSuffix}}."""
    group, _, version = api_version.rpartition("/")
    suffix = f"-{group.split('.')[0]}-{version}" if group else f"-{version}"
    return f"{kind.lower()}{suffix}.json"


def ask(url: str) -> bytes:
    for attempt in range(TRIES):
        request = urllib.request.Request(url, headers={"User-Agent": "gonogo-check/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=30) as answer:
                return answer.read()
        except urllib.error.HTTPError as error:
            if error.code == 404:
                raise
            last: Exception = error
        except (urllib.error.URLError, TimeoutError) as error:
            last = error
        time.sleep(2**attempt)
    raise RuntimeError(f"{url}: gave up after {TRIES} tries: {last}")


def kubernetes(out: pathlib.Path, version: str, commit: str, rendered: list[pathlib.Path]) -> int:
    names: set[str] = set()
    for path in rendered:
        documents = list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
        # A List is opened and its items checked, as kubeconform does.
        while documents:
            document = documents.pop()
            if not document:
                continue
            if document.get("kind") == "List":
                documents.extend(document.get("items") or [])
                continue
            api_version, kind = document.get("apiVersion", ""), document.get("kind", "")
            group = api_version.rpartition("/")[0]
            if kind == "CustomResourceDefinition" or (group and (out / group).is_dir()):
                continue
            names.add(schema_name(api_version, kind))
    folder = f"v{version}-standalone-strict"
    kept = ROOT / ".tools" / "downloads" / "kubernetes-json-schema" / commit / folder
    kept.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    fetched = 0
    for name in sorted(names):
        if not (kept / name).is_file():
            try:
                body = ask(f"{CATALOGUE}/{commit}/{folder}/{name}")
            except urllib.error.HTTPError as error:
                print(f"{name}: the catalogue has no schema for this kind ({error.code})", file=sys.stderr)
                return 1
            json.loads(body)
            (kept / name).write_bytes(body)
            fetched += 1
        shutil.copyfile(kept / name, out / name)
    print(f"{len(names)} Kubernetes schemas, {fetched} fetched")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) >= 3 and args[0] == "crds":
        sys.exit(crds(pathlib.Path(args[1]), [pathlib.Path(a) for a in args[2:]]))
    if len(args) >= 5 and args[0] == "kubernetes":
        sys.exit(kubernetes(pathlib.Path(args[1]), args[2], args[3], [pathlib.Path(a) for a in args[4:]]))
    sys.exit(__doc__)
