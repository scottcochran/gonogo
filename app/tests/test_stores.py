"""test_stores.py: evidence is kept under its hash, and a cache key is the
whole request and nothing else (ADR 0022)."""

import hashlib

from agents.sources.client import Response
from agents.sources.stores import Evidence, MemoryCache, MemoryEvidence, cache_key
from support import START, run


def test_evidence_is_kept_under_the_source_and_the_hash_of_the_body() -> None:
    store = MemoryEvidence("s3://gonogo-evidence-aws/")
    body = b'{"type":"FeatureCollection","features":[]}'
    digest = hashlib.sha256(body).hexdigest()
    evidence = run(store.put("us-usgs-earthquakes", body, "json"))
    assert evidence == Evidence(sha256=digest, location=f"s3://gonogo-evidence-aws/us-usgs-earthquakes/{digest}.json")
    assert store.kept == {evidence.location: body}


def test_the_same_body_is_kept_once_and_another_body_beside_it() -> None:
    store = MemoryEvidence("gs://gonogo-evidence-gcp")
    first = run(store.put("test-alerts", b"one", "json"))
    again = run(store.put("test-alerts", b"one", "json"))
    other = run(store.put("test-alerts", b"two", "json"))
    assert first == again
    assert other.location != first.location
    assert len(store.kept) == 2


def test_the_same_question_is_one_key_however_it_is_written() -> None:
    address = "https://api.alerts.example/alerts"
    one = cache_key("test-alerts", address, {"area": "CO", "limit": "5"})
    two = cache_key("test-alerts", address, {"limit": "5", "area": "CO"})
    assert one == two


def test_no_two_questions_share_a_key() -> None:
    address = "https://api.alerts.example/alerts"
    keys = {
        cache_key("test-alerts", address, {"area": "CO"}),
        cache_key("test-alerts", address, {"area": "WY"}),
        cache_key("test-alerts", address, {"area": "CO", "limit": "5"}),
        cache_key("test-alerts", address + "/active", {"area": "CO"}),
        cache_key("test-notices", address, {"area": "CO"}),
        # A value that holds what would join two parameters is still one value.
        cache_key("test-alerts", address, {"area": "CO&limit=5"}),
        cache_key("test-alerts", address, {"area": 'CO"],["limit","5'}),
    }
    assert len(keys) == 7


def test_a_cache_keeps_a_response_until_it_is_replaced_or_dropped() -> None:
    cache = MemoryCache()
    first = Response(body=b"one", content_type="application/json", fetched=START)
    second = Response(body=b"two", content_type="application/json", fetched=START)

    async def work() -> None:
        assert await cache.get("k") is None
        await cache.put("k", first)
        assert await cache.get("k") == first
        await cache.put("k", second)
        assert await cache.get("k") == second
        await cache.drop("k")
        assert await cache.get("k") is None
        await cache.drop("k")

    run(work())
