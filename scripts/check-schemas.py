# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "jsonschema==4.26.0",
#     "rfc3339-validator==0.1.4",
# ]
# ///
"""check-schemas.py: hold the JSON Schemas to account.

The plan, the finding and the briefing are contracts between the app, the
policy and the web app (ADR 0017, 0019, 0020). A schema that quietly accepts
too much is worse than none, and a schema can lose a rule without any valid
document noticing. So this script checks the schemas themselves, then proves
on examples that each rule still rejects what it should.

Each policy decision point also has two schemas, for what it is asked and
what it answers (ADR 0026), in policy/schemas/decisions. They are held to the
same strictness, and the golden cases in policy/testdata are checked against
them.

Usage:
  uv run --locked --script scripts/check-schemas.py --data <dir>/data.json

<dir>/data.json is the policy bundle's data as OPA built it, written by
scripts/build-policy.sh. scripts/check.sh runs both.

Checks, in order:
  1. Every schema is valid draft 2020-12, is named and identified to match
     its path, and refers only to schemas in this repository.
  2. Every schema is strict: an object allows no undeclared key, an array
     says what it holds, and only formats this script enforces are used.
  3. Every list of names (enum or const) equals the policy vocabulary's list,
     or says which outside standard fixes it.
  4. Every valid example passes. A definition inside a schema may have
     examples of its own, in a directory named after it: a finding that is
     not yet placed is the finding schema's "candidate" (ADR 0022). They are
     held to checks 4, 5 and 6 as a schema's own are.
  5. Every invalid case is rejected, by the rule it names, at the place it
     names, and by nothing else. A case is one valid example with one change,
     so it cannot be rejected for an unrelated reason or fail to parse.
  6. Every required key, in every schema, is removed by some case. A key that
     stops being required then fails a case; a new one needs a case.
  7. Every decision point the vocabulary names has rules, an input schema
     and an output schema, and no other directory of schemas exists.
     Each is strict and names its lists as in 2 and 3, and stands alone: no
     "$id", and no "$ref" to another file, because OPA reads these schemas
     too and cannot follow one.
  8. Every golden case is {input, decision}. Its decision passes the output
     schema. Its decision is the point's default exactly when its input fails
     the input schema: the default is the answer to what should never have
     been asked, and to nothing else. Each point has a case of each kind.
  9. A golden answer has exactly the keys its kind of answer has. The output
     schema rejects it with any one of its keys taken away, and with any one
     key added that another golden answer of the point has: the default with
     a judged answer's key, a refusal with an admitted plan's. No golden case
     has any of those shapes, so no golden case would notice the schema
     losing the rule that forbids one.
 10. Every source a valid example names is in the policy registry (ADR
     0021): the source of a finding, a line of the source ledger, the source
     of a facility, the sources of a shortfall or a run event. It is checked
     with the valid examples, in step 4.
 11. No event schema has room for free text (ADR 0039). An event crosses
     clouds, so nothing a user wrote may be in one. Every string in a schema
     under app/schemas/events, and every string one of them refers to, is a
     fixed name (enum or const) or a pattern anchored at both ends. Common's
     "text", which allows any words, is refused there.

The versions above are pinned, with hashes, in check-schemas.py.lock. To move
them, edit the list and run: uv lock --script scripts/check-schemas.py
"""

import argparse
import copy
import json
import pathlib
import re
import sys

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import SchemaError
from referencing import Registry, Resource
from referencing.exceptions import Unresolvable

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCHEMAS = ROOT / "app" / "schemas"
EVENTS = SCHEMAS / "events"
DECISIONS = ROOT / "policy" / "schemas" / "decisions"
FIXTURES = ROOT / "policy" / "testdata" / "fixtures"
RULES = ROOT / "policy" / "bundle" / "gonogo"
DRAFT = "https://json-schema.org/draft/2020-12/schema"
FILE_NAME = re.compile(r"^(?P<name>[a-z][a-z0-9-]*)\.v(?P<version>[1-9][0-9]*)\.schema\.json$")
ENFORCED_FORMATS = {"date", "date-time"}

# Where a keyword's value holds further schemas, and in what shape.
ONE = {"not", "if", "then", "else", "items", "contains", "additionalProperties", "propertyNames",
       "unevaluatedItems", "unevaluatedProperties"}
MANY = {"allOf", "anyOf", "oneOf", "prefixItems"}
NAMED = {"properties", "$defs", "patternProperties", "dependentSchemas"}
# A schema under one of these is a test, not a rule: a key it "requires" is a
# condition being asked about.
TESTS = {"if", "not", "contains"}

problems = []


def problem(where, message):
    problems.append(f"{where}: {message}")


def relative(path):
    return path.relative_to(ROOT).as_posix()


def walk(schema, pointer="", test=False):
    """Yield (pointer, subschema, is_a_test) for every schema in a document."""
    if not isinstance(schema, dict):
        return
    yield pointer, schema, test
    for keyword, value in schema.items():
        inner = test or keyword in TESTS
        here = f"{pointer}/{keyword}"
        if keyword in ONE:
            yield from walk(value, here, inner)
        elif keyword in MANY:
            for index, item in enumerate(value):
                yield from walk(item, f"{here}/{index}", inner)
        elif keyword in NAMED:
            for name, item in value.items():
                yield from walk(item, f"{here}/{name}", inner)


def tokens(pointer):
    if pointer == "":
        return []
    if not pointer.startswith("/"):
        raise ValueError(f"not a JSON pointer: {pointer!r}")
    return [t.replace("~1", "/").replace("~0", "~") for t in pointer[1:].split("/")]


def step(node, token):
    return node[int(token)] if isinstance(node, list) else node[token]


def remove(document, pointer):
    *parents, last = tokens(pointer)
    node = document
    for token in parents:
        node = step(node, token)
    del node[int(last) if isinstance(node, list) else last]


def put(document, pointer, value):
    """Set the value at a pointer. A last token of "-" appends to a list."""
    *parents, last = tokens(pointer)
    node = document
    for token in parents:
        node = step(node, token)
    if isinstance(node, list):
        if last == "-":
            node.append(value)
        else:
            node[int(last)] = value
    else:
        node[last] = value


def vocabulary(data, path):
    """The list a vocabulary path names, or None. A scale is its order, then
    the levels that have no rank."""
    node = data
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    if isinstance(node, dict) and set(node) == {"order", "unranked"}:
        return node["order"] + node["unranked"]
    return node if isinstance(node, list) else None


def leaves(error):
    """An error and every error beneath it."""
    yield error
    for inner in error.context or []:
        yield from leaves(inner)


def named_sources(document):
    """Yield every source id a document names (check 10).

    A source is named four ways: {"source": {"id": ...}} on a finding,
    {"source": "..."} on a facility or a condition, {"sources": [{"id":
    ...}]} in the briefing's ledger, and {"sources": ["..."]} in a shortfall
    or a run event. A CloudEvent's own "source" names the producer, not a
    source of findings (ADR 0008), and is passed over.
    """
    if isinstance(document, dict):
        event = "specversion" in document
        for key, value in document.items():
            if key == "source" and isinstance(value, str) and not event:
                yield value
            elif key == "source" and isinstance(value, dict) and isinstance(value.get("id"), str):
                yield value["id"]
            elif key == "sources" and isinstance(value, list):
                for item in value:
                    if isinstance(item, str):
                        yield item
                    elif isinstance(item, dict) and isinstance(item.get("id"), str):
                        yield item["id"]
            yield from named_sources(value)
    elif isinstance(document, list):
        for item in document:
            yield from named_sources(item)


def fixed_string(schema):
    """Whether a string schema allows only fixed names or one anchored
    pattern: no room for words a user wrote."""
    if "enum" in schema or "const" in schema:
        return True
    pattern = schema.get("pattern")
    return isinstance(pattern, str) and pattern.startswith("^") and pattern.endswith("$")


def no_free_text(path, schema, resolver):
    """Check 11 on one event schema, and on what it refers to."""
    for pointer, sub, _ in walk(schema):
        where = f"{relative(path)}#{pointer}"
        if "$ref" in sub:
            try:
                target = resolver.lookup(sub["$ref"]).contents
            except Unresolvable:
                continue  # Reported by check 2.
            if target.get("type") == "string" and not fixed_string(target):
                problem(where, f"an event may not refer to free text: {sub['$ref']} (ADR 0039)")
        kind = sub.get("type")
        if (kind == "string" or (isinstance(kind, list) and "string" in kind)) and not fixed_string(sub):
            problem(where, "an event's string must be a fixed name or an anchored pattern (ADR 0039)")


def lint(path, schema, resolver, data, required):
    """Checks 2 and 3 on one schema: strictness and names. Also notes where
    every required key is."""
    for pointer, sub, test in walk(schema):
        where = f"{relative(path)}#{pointer}"
        if sub.get("type") == "object" and sub.get("additionalProperties") is not False:
            problem(where, 'an object must set "additionalProperties": false')
        if sub.get("type") == "array" and "items" not in sub and "prefixItems" not in sub:
            problem(where, 'an array must say what it holds, with "items"')
        if "format" in sub and sub["format"] not in ENFORCED_FORMATS:
            problem(where, f'the format {sub["format"]!r} is not enforced; use a pattern')
        if "$ref" in sub:
            try:
                resolver.lookup(sub["$ref"])
            except Unresolvable:
                problem(where, f'"$ref" does not resolve: {sub["$ref"]}')

        names = sub.get("enum") if "enum" in sub else None
        if names is None and isinstance(sub.get("const"), str):
            names = [sub["const"]]
        listed, fixed = sub.get("x-vocabulary"), sub.get("x-fixed-by")
        if names is None:
            if listed is not None or fixed is not None:
                problem(where, "x-vocabulary and x-fixed-by belong beside an enum or a const")
        elif (listed is None) == (fixed is None):
            problem(where, "a list of names needs x-vocabulary or x-fixed-by, and not both")
        elif listed is not None:
            expected = vocabulary(data, listed)
            if expected is None:
                problem(where, f"the policy data has no list at {listed}")
            elif "enum" in sub and names != expected:
                problem(where, f"the enum differs from {listed}: {names} is not {expected}")
            elif "enum" not in sub and names[0] not in expected:
                problem(where, f"{names[0]!r} is not in {listed}: {expected}")
        elif not isinstance(fixed, str) or not fixed.strip():
            problem(where, "x-fixed-by must name the standard that fixes the list")

        if not test:
            for key in sub.get("required", []):
                required[(id(sub), key)] = f"{where}/required: {key}"


def main():
    parser = argparse.ArgumentParser(description="Check the JSON Schemas in app/schemas and policy/schemas/decisions.")
    parser.add_argument("--data", required=True, type=pathlib.Path,
                        help="the built policy data, from scripts/build-policy.sh")
    args = parser.parse_args()
    data = json.loads(args.data.read_text(encoding="utf-8"))["gonogo"]

    # A format is only enforced when its checker is installed. Without this,
    # a missing dependency would switch the check off without a sound.
    formats = FormatChecker()
    missing = ENFORCED_FORMATS - set(formats.checkers)
    if missing:
        sys.exit(f"no checker installed for the formats: {sorted(missing)}")

    # 1. Load, name and identify.
    schemas = {}  # $id -> (path, schema)
    for path in sorted(SCHEMAS.rglob("*.schema.json")):
        where = relative(path)
        match = FILE_NAME.match(path.name)
        if not match:
            problem(where, "name it <name>.v<N>.schema.json")
            continue
        schema = json.loads(path.read_text(encoding="utf-8"))
        expected = f"urn:gonogo:schema:{match['name']}:v{match['version']}"
        if schema.get("$schema") != DRAFT:
            problem(where, f'"$schema" must be {DRAFT}')
        if schema.get("$id") != expected:
            problem(where, f'"$id" must be {expected}')
            continue
        try:
            Draft202012Validator.check_schema(schema)
        except SchemaError as error:
            problem(where, f"not a valid schema: {error.message}")
            continue
        schemas[expected] = (path, schema)
    if not schemas:
        sys.exit("no schemas found in app/schemas")
    by_directory = {}
    for path, _ in schemas.values():
        by_directory.setdefault(path.parent, []).append(path)
    for directory, paths in by_directory.items():
        if len(paths) > 1 and len({FILE_NAME.match(p.name)["name"] for p in paths}) > 1:
            problem(relative(directory), "one schema per directory, so its examples have one owner")

    registry = Registry().with_resources(
        (identifier, Resource.from_contents(schema)) for identifier, (_, schema) in schemas.items()
    )

    # 2 and 3. Strictness and names. Also note where every required key is.
    required = {}  # (id of the subschema, key) -> where it is written
    for identifier, (path, schema) in schemas.items():
        lint(path, schema, registry.resolver(base_uri=identifier), data, required)
        # 11. No free text in an event.
        if EVENTS in path.parents:
            no_free_text(path, schema, registry.resolver(base_uri=identifier))
    if problems:
        return

    # 4. Valid examples.
    validators = []  # [(validator, the directory of its examples)]
    examples = cases = 0
    registered, named = set(data["registry"]["sources"]), set()
    for identifier, (path, schema) in schemas.items():
        directory = path.parent / "examples" / f"v{FILE_NAME.match(path.name)['version']}"
        if schema.get("not") == {}:
            if directory.exists():
                problem(relative(directory), "this schema is not a document type; it has no examples")
            continue
        validators.append((Draft202012Validator(schema, registry=registry, format_checker=formats), directory))
        # A directory beside "valid" holds the examples of the definition it
        # is named after.
        for inner in sorted(entry for entry in directory.glob("*") if entry.is_dir() and entry.name != "valid"):
            if inner.name not in schema.get("$defs", {}):
                problem(relative(inner), f"{path.name} has no definition named {inner.name}")
                continue
            definition = {"$ref": f"{identifier}#/$defs/{inner.name}"}
            validators.append((Draft202012Validator(definition, registry=registry, format_checker=formats), inner))
    for validator, directory in validators:
        valid = sorted((directory / "valid").glob("*.json"))
        if not valid:
            problem(relative(directory / "valid"), "no valid example")
        for example in valid:
            examples += 1
            document = json.loads(example.read_text(encoding="utf-8"))
            for error in validator.iter_errors(document):
                problem(relative(example), f"/{'/'.join(map(str, error.absolute_path))}: {error.message}")
            # 10. An example names only sources the registry has.
            for source in sorted(set(named_sources(document))):
                named.add(source)
                if source not in registered:
                    problem(relative(example), f"names the source {source!r}, which is not in the registry")
    if not named:
        problem(relative(SCHEMAS), "no valid example names a source, so check 10 checked nothing")
    if problems:
        return

    # 5. Invalid cases.
    covered = set()
    for validator, directory in validators:
        listing = directory / "invalid.json"
        if not listing.exists():
            problem(relative(listing), "no invalid cases")
            continue
        seen = set()
        for case in json.loads(listing.read_text(encoding="utf-8")):
            cases += 1
            where = f"{relative(listing)}: {case.get('name', '(unnamed)')}"
            extra = set(case) - {"name", "why", "base", "remove", "set", "rejects", "at"}
            lacking = {"name", "base", "rejects", "at"} - set(case)
            if extra or lacking:
                problem(where, f"unknown keys {sorted(extra)}, missing keys {sorted(lacking)}")
                continue
            if case["name"] in seen:
                problem(where, "two cases share this name")
            seen.add(case["name"])
            base = json.loads((directory / "valid" / case["base"]).read_text(encoding="utf-8"))
            document = copy.deepcopy(base)
            try:
                for pointer in case.get("remove", []):
                    remove(document, pointer)
                for pointer, value in case.get("set", {}).items():
                    if pointer == "":
                        document = copy.deepcopy(value)
                    else:
                        put(document, pointer, value)
            except (KeyError, IndexError, ValueError, TypeError) as error:
                problem(where, f"the change does not apply to {case['base']}: {error!r}")
                continue
            if document == base:
                problem(where, "the change leaves the example as it was")
                continue
            errors = list(validator.iter_errors(document))
            found = {(str(e.validator), "/".join(map(str, e.absolute_path))) for e in errors}
            wanted = {(keyword, "/".join(tokens(case["at"]))) for keyword in case["rejects"]}
            if not errors:
                problem(where, "accepted, and it must be rejected")
            elif found != wanted:
                problem(where, f"rejected by {sorted(found)}, expected {sorted(wanted)}")
            for error in errors:
                for leaf in leaves(error):
                    if leaf.validator == "required":
                        for key in leaf.validator_value:
                            if key not in leaf.instance:
                                covered.add((id(leaf.schema), key))
    if problems:
        return

    # 6. Every required key has a case.
    for key, where in sorted(required.items(), key=lambda item: item[1]):
        if key not in covered:
            problem(where, "no invalid case removes this required key")
    if problems:
        return

    print(f"{len(schemas)} schemas, {examples} valid examples, {cases} invalid cases, "
          f"{len(required)} required keys each with a case, "
          f"{len(named)} sources named and all registered")

    decisions(data, formats)


def decisions(data, formats):
    """Checks 7 and 8: the decision points' schemas and golden cases."""
    points = data["vocabulary"]["decision_points"]
    found = {}  # point -> {"input": validator, "output": validator}
    for path in sorted(DECISIONS.rglob("*.json")):
        where = relative(path)
        point = ".".join(path.parent.relative_to(DECISIONS).parts)
        if point not in points:
            problem(where, f"{point!r} is not a decision point: {points}")
            continue
        if path.stem not in ("input", "output"):
            problem(where, "a decision point has input.json and output.json, and nothing else")
            continue
        schema = json.loads(path.read_text(encoding="utf-8"))
        if schema.get("$schema") != DRAFT:
            problem(where, f'"$schema" must be {DRAFT}')
        if "$id" in schema:
            problem(where, 'no "$id": a decision schema stands alone')
        try:
            Draft202012Validator.check_schema(schema)
        except SchemaError as error:
            problem(where, f"not a valid schema: {error.message}")
            continue
        for pointer, sub, _ in walk(schema):
            if "$ref" in sub and not sub["$ref"].startswith("#/"):
                problem(f"{where}#{pointer}", f'"$ref" must stay in this file: {sub["$ref"]}')
        alone = Registry().with_resource("urn:this", Resource.from_contents(schema))
        lint(path, schema, alone.resolver(base_uri="urn:this"), data, {})
        found.setdefault(point, {})[path.stem] = Draft202012Validator(schema, format_checker=formats)
    for point in points:
        rules = RULES.joinpath(*point.split(".")).glob("*.rego")
        has_rules = any(not rule.name.endswith("_test.rego") for rule in rules)
        have = set(found.get(point, {}))
        if not has_rules:
            problem(relative(RULES.joinpath(*point.split("."))), f"the decision point {point} has no rules")
        if have != {"input", "output"}:
            problem(relative(DECISIONS.joinpath(*point.split("."))),
                    f"the decision point {point} needs input.json and output.json")
    if problems:
        return

    fixtures = 0
    for point, validators in found.items():
        default = f"{point}.default"
        directory = FIXTURES.joinpath(*point.split("."))
        kinds = set()
        answers = []  # [(where, decision)]
        for path in sorted(directory.glob("*/data.json")):
            fixtures += 1
            where = relative(path)
            case = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(case, dict) or set(case) != {"input", "decision"}:
                problem(where, "a golden case is {input, decision}")
                continue
            for error in validators["output"].iter_errors(case["decision"]):
                problem(where, f"decision /{'/'.join(map(str, error.absolute_path))}: {error.message}")
            rules = case["decision"].get("rules") if isinstance(case["decision"], dict) else None
            is_default = rules == [default]
            if not is_default and isinstance(rules, list) and default in rules:
                problem(where, f"{default} stands alone, or the answer is not the default")
            errors = list(validators["input"].iter_errors(case["input"]))
            if is_default and not errors:
                problem(where, f"the input is valid, and the answer is {default}: a rule has a gap")
            if not is_default:
                for error in errors:
                    problem(where, f"input /{'/'.join(map(str, error.absolute_path))}: {error.message}")
            kinds.add("default" if is_default else "judged")
            if isinstance(case["decision"], dict):
                answers.append((where, case["decision"]))
        if kinds != {"default", "judged"}:
            problem(relative(directory), "a decision point needs a golden case that is judged and one that is not")
            continue
        # Check 9. One value for each key, from the first answer that has it.
        lent = {}
        for where, answer in answers:
            for key, value in answer.items():
                lent.setdefault(key, value)
        for where, answer in answers:
            for key in answer:
                cut = {name: value for name, value in answer.items() if name != key}
                if validators["output"].is_valid(cut):
                    problem(where, f"the output schema accepts this answer without {key!r}")
            for key, value in lent.items():
                if key not in answer and validators["output"].is_valid(answer | {key: value}):
                    problem(where, f"the output schema accepts this answer with {key!r} added")
    if problems:
        return

    print(f"{len(found)} decision points with schemas, {fixtures} golden cases")


if __name__ == "__main__":
    main()
    if problems:
        for line in problems:
            print(line, file=sys.stderr)
        sys.exit(f"{len(problems)} problem(s) in the schemas")
