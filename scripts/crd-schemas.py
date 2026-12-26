# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "pyyaml==6.0.3",
# ]
# ///
"""crd-schemas.py: turn an operator's CRDs into schemas kubeconform reads.

kubeconform knows Kubernetes' own kinds, but not an operator's: a Kafka, a
KafkaNodePool or a KafkaTopic is checked only against the schema in the
operator's CustomResourceDefinition (ADR 0013). This script reads the CRDs
from the pinned chart archive itself, so the resources are checked against
the release that will serve them, and nothing is fetched from a third-party
catalogue.

Each version of each CRD becomes <out>/<group>/<kind>_<version>.json, the
kind in lower case, for kubeconform's
  -schema-location '<out>/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json'

The schemas are made strict, as kubeconform's own openapi2jsonschema does: an
object that lists its properties takes no others, unless the CRD says it keeps
unknown fields. A misspelt field is then an error, not a field the operator
quietly drops. An int-or-string field takes either.

Usage:
  uv run --locked --script scripts/crd-schemas.py <chart.tgz> <out-dir>
"""

from __future__ import annotations

import json
import pathlib
import sys
import tarfile
from typing import Any

import yaml


def strict(node: Any) -> Any:
    """Close every object that lists its properties, in place."""
    if isinstance(node, dict):
        if node.pop("x-kubernetes-int-or-string", False):
            node.pop("type", None)
            node["oneOf"] = [{"type": "string"}, {"type": "integer"}]
        keeps_unknown = node.get("x-kubernetes-preserve-unknown-fields", False)
        if "properties" in node and "additionalProperties" not in node and not keeps_unknown:
            node["additionalProperties"] = False
        for value in node.values():
            strict(value)
    elif isinstance(node, list):
        for value in node:
            strict(value)
    return node


def main(chart: pathlib.Path, out: pathlib.Path) -> int:
    written = 0
    with tarfile.open(chart) as archive:
        for member in archive.getmembers():
            parts = pathlib.PurePosixPath(member.name).parts
            if len(parts) != 3 or parts[1] != "crds" or not member.isfile():
                continue
            text = archive.extractfile(member).read().decode("utf-8")  # type: ignore[union-attr]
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
        print(f"{chart} holds no CRD", file=sys.stderr)
        return 1
    print(f"{written} schemas from {chart.name}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(main(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])))
