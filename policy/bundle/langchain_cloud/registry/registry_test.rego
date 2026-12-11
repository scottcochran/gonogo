package langchain_cloud.registry_test

import data.langchain_cloud.registry

# Every source in the registry, written out a second time (ADR 0040):
# id: [tier, domains, facilities, max_age_hours, link_only]. These tests do not take
# their expected values from the data, so a change to the data breaks them.
# cells_test.rego checks that this table and the data name the same sources.
expected_registry := {
	"us-state-travel-advisories": [1, ["advisories", "security"], [], 24, true],
	"uk-fcdo-travel-advice": [2, ["advisories"], [], 24, false],
	"ca-travel-advice": [2, ["advisories"], [], 24, false],
	"us-nws-alerts": [1, ["weather"], [], 1, false],
	"us-nws-forecast": [1, ["weather"], [], 6, false],
	"us-nhc-outlooks": [1, ["weather"], [], 6, false],
	"us-usgs-earthquakes": [1, ["hazards"], [], 1, false],
	"us-nws-river-gauges": [1, ["hazards"], [], 3, false],
	"us-nifc-wildfires": [1, ["hazards"], [], 6, false],
	"us-airnow": [1, ["hazards", "health"], [], 3, false],
	"gdacs-alerts": [2, ["hazards"], [], 3, false],
	"us-avalanche-forecasts": [1, ["hazards"], [], 24, true],
	"us-nps-alerts": [1, ["access-and-traffic"], [], 6, false],
	"us-mn-work-zones": [1, ["access-and-traffic"], [], 6, false],
	"us-wa-work-zones": [1, ["access-and-traffic"], [], 6, false],
	"us-wi-work-zones": [1, ["access-and-traffic"], [], 6, false],
	"us-fhwa-road-conditions": [2, ["access-and-traffic"], [], 6, true],
	"us-cdc-health-alerts": [1, ["health"], [], 24, false],
	"us-cdc-travel-notices": [1, ["health"], [], 24, true],
	"who-outbreak-news": [2, ["health"], [], 24, true],
	"us-dhs-ntas": [1, ["security"], [], 24, false],
	"us-usgs-earthquake-history": [1, ["seasonal-and-historical"], [], 720, false],
	"us-nifc-fire-history": [1, ["seasonal-and-historical"], [], 720, false],
	"us-fema-disaster-declarations": [1, ["seasonal-and-historical"], [], 720, false],
	"us-noaa-storm-events": [1, ["seasonal-and-historical"], [], 720, true],
	"us-ncei-climate-normals": [1, ["seasonal-and-historical"], [], 720, true],
	"us-cms-hospitals": [1, [], ["hospital"], 720, false],
	"us-fema-open-shelters": [1, [], ["shelter"], 6, false],
	"us-usgs-structures": [2, [], ["station"], 720, false],
	"osm-facilities": [4, [], ["hospital", "shelter", "station"], 720, false],
}

test_each_source_is_as_expected[id] if {
	some id, expected in expected_registry
	entry := registry.sources[id]
	[entry.tier, entry.domains, entry.facilities, entry.max_age_hours, entry.link_only] == expected
}

# A source that serves no domain and lists no facility has no use. This reads
# the shipped registry and holds whatever its values are.
test_every_source_serves_a_domain_or_lists_a_facility if {
	idle := {id |
		some id, entry in registry.sources
		count(entry.domains) == 0
		count(entry.facilities) == 0
	}
	idle == set()
}

test_every_facility_a_source_lists_is_one_the_vocabulary_knows if {
	listed := {kind |
		some entry in registry.sources
		some kind in entry.facilities
	}
	count(listed) > 0
	listed - {kind | some kind in data.langchain_cloud.vocabulary.facilities} == set()
}
