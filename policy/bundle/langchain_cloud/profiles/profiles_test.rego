package langchain_cloud.profiles_test

import data.langchain_cloud.profiles
import data.langchain_cloud.registry
import data.langchain_cloud.vocabulary

# Every cell of every profile's requirement table, written out a second time
# (ADR 0040). A row is [requirement, sources, min_tier, max_age_hours]. The
# tests below do not take their expected values from the data, so a change to
# a table breaks them and must be made here in the same commit.
# cells_test.rego checks that this table and the data name the same cells.
expected_requirements := {
	"travel": {
		"advisories": {
			"near": [
				["expected", ["uk-fcdo-travel-advice"], 2, 24],
				["expected", ["ca-travel-advice"], 2, 24],
			],
			"far": [
				["expected", ["uk-fcdo-travel-advice"], 2, 24],
				["expected", ["ca-travel-advice"], 2, 24],
			],
		},
		"weather": {
			"near": [
				["required", ["us-nws-alerts"], 1, 1],
				["required", ["us-nws-forecast"], 1, 6],
				["expected", ["us-nhc-outlooks"], 1, 6],
			],
			"far": [
				["optional", ["us-nws-alerts"], 1, 1],
				["optional", ["us-nws-forecast"], 1, 6],
				["optional", ["us-nhc-outlooks"], 1, 6],
			],
		},
		"hazards": {
			"near": [
				["required", ["us-usgs-earthquakes"], 1, 1],
				["required", ["us-nifc-wildfires"], 1, 6],
				["expected", ["us-nws-river-gauges"], 1, 3],
				["expected", ["us-airnow"], 1, 3],
				["expected", ["gdacs-alerts"], 2, 3],
			],
			"far": [
				["expected", ["us-usgs-earthquakes"], 1, 1],
				["expected", ["us-nifc-wildfires"], 1, 6],
				["optional", ["us-nws-river-gauges"], 1, 3],
				["optional", ["gdacs-alerts"], 2, 3],
			],
		},
		"access-and-traffic": {
			"near": [
				["expected", ["us-mn-work-zones", "us-wa-work-zones", "us-wi-work-zones"], 1, 6],
				["expected", ["us-nps-alerts"], 1, 6],
			],
			"far": [
				["expected", ["us-mn-work-zones", "us-wa-work-zones", "us-wi-work-zones"], 1, 6],
				["expected", ["us-nps-alerts"], 1, 6],
			],
		},
		"health": {
			"near": [
				["required", ["us-cdc-health-alerts"], 1, 24],
				["expected", ["us-airnow"], 1, 3],
			],
			"far": [["expected", ["us-cdc-health-alerts"], 1, 24]],
		},
		"security": {
			"near": [["required", ["us-dhs-ntas"], 1, 24]],
			"far": [["required", ["us-dhs-ntas"], 1, 24]],
		},
		"seasonal-and-historical": {
			"near": [
				["expected", ["us-usgs-earthquake-history"], 1, 720],
				["expected", ["us-nifc-fire-history"], 1, 720],
				["optional", ["us-fema-disaster-declarations"], 1, 720],
			],
			"far": [["one-of", ["us-usgs-earthquake-history", "us-nifc-fire-history", "us-fema-disaster-declarations"], 1, 720]],
		},
	},
	"camping": {
		"advisories": {
			"near": [
				["expected", ["uk-fcdo-travel-advice"], 2, 24],
				["expected", ["ca-travel-advice"], 2, 24],
			],
			"far": [
				["expected", ["uk-fcdo-travel-advice"], 2, 24],
				["expected", ["ca-travel-advice"], 2, 24],
			],
		},
		"weather": {
			"near": [
				["required", ["us-nws-alerts"], 1, 1],
				["required", ["us-nws-forecast"], 1, 6],
				["expected", ["us-nhc-outlooks"], 1, 6],
			],
			"far": [
				["optional", ["us-nws-alerts"], 1, 1],
				["optional", ["us-nws-forecast"], 1, 6],
				["optional", ["us-nhc-outlooks"], 1, 6],
			],
		},
		"hazards": {
			"near": [
				["required", ["us-usgs-earthquakes"], 1, 1],
				["required", ["us-nifc-wildfires"], 1, 6],
				["required", ["us-nws-river-gauges"], 1, 3],
				["expected", ["us-airnow"], 1, 3],
				["expected", ["gdacs-alerts"], 2, 3],
			],
			"far": [
				["expected", ["us-usgs-earthquakes"], 1, 1],
				["expected", ["us-nifc-wildfires"], 1, 6],
				["expected", ["us-nws-river-gauges"], 1, 3],
				["optional", ["gdacs-alerts"], 2, 3],
			],
		},
		"access-and-traffic": {
			"near": [
				["expected", ["us-nps-alerts"], 1, 6],
				["expected", ["us-mn-work-zones", "us-wa-work-zones", "us-wi-work-zones"], 1, 6],
			],
			"far": [
				["expected", ["us-nps-alerts"], 1, 6],
				["expected", ["us-mn-work-zones", "us-wa-work-zones", "us-wi-work-zones"], 1, 6],
			],
		},
		"health": {
			"near": [
				["required", ["us-cdc-health-alerts"], 1, 24],
				["expected", ["us-airnow"], 1, 3],
			],
			"far": [["expected", ["us-cdc-health-alerts"], 1, 24]],
		},
		"security": {
			"near": [["required", ["us-dhs-ntas"], 1, 24]],
			"far": [["required", ["us-dhs-ntas"], 1, 24]],
		},
		"seasonal-and-historical": {
			"near": [
				["expected", ["us-usgs-earthquake-history"], 1, 720],
				["expected", ["us-nifc-fire-history"], 1, 720],
				["expected", ["us-fema-disaster-declarations"], 1, 720],
			],
			"far": [
				["required", ["us-usgs-earthquake-history"], 1, 720],
				["required", ["us-nifc-fire-history"], 1, 720],
				["expected", ["us-fema-disaster-declarations"], 1, 720],
			],
		},
	},
	"event": {
		"advisories": {
			"near": [
				["expected", ["uk-fcdo-travel-advice"], 2, 24],
				["expected", ["ca-travel-advice"], 2, 24],
			],
			"far": [
				["expected", ["uk-fcdo-travel-advice"], 2, 24],
				["expected", ["ca-travel-advice"], 2, 24],
			],
		},
		"weather": {
			"near": [
				["required", ["us-nws-alerts"], 1, 1],
				["required", ["us-nws-forecast"], 1, 6],
				["expected", ["us-nhc-outlooks"], 1, 6],
			],
			"far": [
				["optional", ["us-nws-alerts"], 1, 1],
				["optional", ["us-nws-forecast"], 1, 6],
				["optional", ["us-nhc-outlooks"], 1, 6],
			],
		},
		"hazards": {
			"near": [
				["required", ["us-usgs-earthquakes"], 1, 1],
				["expected", ["us-nifc-wildfires"], 1, 6],
				["expected", ["us-nws-river-gauges"], 1, 3],
				["expected", ["us-airnow"], 1, 3],
				["expected", ["gdacs-alerts"], 2, 3],
			],
			"far": [
				["expected", ["us-usgs-earthquakes"], 1, 1],
				["optional", ["us-nifc-wildfires"], 1, 6],
				["optional", ["gdacs-alerts"], 2, 3],
			],
		},
		"access-and-traffic": {
			"near": [
				["expected", ["us-mn-work-zones", "us-wa-work-zones", "us-wi-work-zones"], 1, 6],
				["expected", ["us-nps-alerts"], 1, 6],
			],
			"far": [
				["expected", ["us-mn-work-zones", "us-wa-work-zones", "us-wi-work-zones"], 1, 6],
				["expected", ["us-nps-alerts"], 1, 6],
			],
		},
		"health": {
			"near": [
				["required", ["us-cdc-health-alerts"], 1, 24],
				["required", ["us-airnow"], 1, 3],
			],
			"far": [["expected", ["us-cdc-health-alerts"], 1, 24]],
		},
		"security": {
			"near": [["required", ["us-dhs-ntas"], 1, 12]],
			"far": [["required", ["us-dhs-ntas"], 1, 24]],
		},
		"seasonal-and-historical": {
			"near": [
				["expected", ["us-usgs-earthquake-history"], 1, 720],
				["expected", ["us-nifc-fire-history"], 1, 720],
				["optional", ["us-fema-disaster-declarations"], 1, 720],
			],
			"far": [["one-of", ["us-usgs-earthquake-history", "us-nifc-fire-history", "us-fema-disaster-declarations"], 1, 720]],
		},
	},
	"mission": {
		"advisories": {
			"near": [
				["expected", ["uk-fcdo-travel-advice"], 2, 24],
				["expected", ["ca-travel-advice"], 2, 24],
			],
			"far": [
				["expected", ["uk-fcdo-travel-advice"], 2, 24],
				["expected", ["ca-travel-advice"], 2, 24],
			],
		},
		"weather": {
			"near": [
				["required", ["us-nws-alerts"], 1, 1],
				["required", ["us-nws-forecast"], 1, 6],
				["expected", ["us-nhc-outlooks"], 1, 6],
			],
			"far": [
				["expected", ["us-nws-alerts"], 1, 1],
				["expected", ["us-nws-forecast"], 1, 6],
				["optional", ["us-nhc-outlooks"], 1, 6],
			],
		},
		"hazards": {
			"near": [
				["required", ["us-usgs-earthquakes"], 1, 1],
				["required", ["us-nifc-wildfires"], 1, 6],
				["required", ["us-nws-river-gauges"], 1, 3],
				["required", ["us-airnow"], 1, 3],
				["expected", ["gdacs-alerts"], 2, 3],
			],
			"far": [
				["expected", ["us-usgs-earthquakes"], 1, 1],
				["expected", ["us-nifc-wildfires"], 1, 6],
				["expected", ["us-nws-river-gauges"], 1, 3],
				["optional", ["gdacs-alerts"], 2, 3],
			],
		},
		"access-and-traffic": {
			"near": [
				["expected", ["us-mn-work-zones", "us-wa-work-zones", "us-wi-work-zones"], 1, 6],
				["expected", ["us-nps-alerts"], 1, 6],
			],
			"far": [
				["expected", ["us-mn-work-zones", "us-wa-work-zones", "us-wi-work-zones"], 1, 6],
				["expected", ["us-nps-alerts"], 1, 6],
			],
		},
		"health": {
			"near": [
				["required", ["us-cdc-health-alerts"], 1, 24],
				["expected", ["us-airnow"], 1, 3],
			],
			"far": [["expected", ["us-cdc-health-alerts"], 1, 24]],
		},
		"security": {
			"near": [["required", ["us-dhs-ntas"], 1, 12]],
			"far": [["required", ["us-dhs-ntas"], 1, 24]],
		},
		"seasonal-and-historical": {
			"near": [
				["expected", ["us-usgs-earthquake-history"], 1, 720],
				["expected", ["us-nifc-fire-history"], 1, 720],
				["expected", ["us-fema-disaster-declarations"], 1, 720],
			],
			"far": [
				["required", ["us-usgs-earthquake-history"], 1, 720],
				["required", ["us-nifc-fire-history"], 1, 720],
				["required", ["us-fema-disaster-declarations"], 1, 720],
			],
		},
	},
	"emergency-response": {
		"advisories": {
			"near": [
				["expected", ["uk-fcdo-travel-advice"], 2, 24],
				["expected", ["ca-travel-advice"], 2, 24],
			],
			"far": [
				["expected", ["uk-fcdo-travel-advice"], 2, 24],
				["expected", ["ca-travel-advice"], 2, 24],
			],
		},
		"weather": {
			"near": [
				["required", ["us-nws-alerts"], 1, 1],
				["required", ["us-nws-forecast"], 1, 3],
				["expected", ["us-nhc-outlooks"], 1, 3],
			],
			"far": [
				["expected", ["us-nws-alerts"], 1, 1],
				["expected", ["us-nws-forecast"], 1, 6],
				["expected", ["us-nhc-outlooks"], 1, 6],
			],
		},
		"hazards": {
			"near": [
				["required", ["us-usgs-earthquakes"], 1, 1],
				["required", ["us-nifc-wildfires"], 1, 3],
				["required", ["us-nws-river-gauges"], 1, 3],
				["required", ["us-airnow"], 1, 3],
				["required", ["gdacs-alerts"], 2, 3],
			],
			"far": [
				["expected", ["us-usgs-earthquakes"], 1, 1],
				["expected", ["us-nifc-wildfires"], 1, 6],
				["expected", ["us-nws-river-gauges"], 1, 3],
				["expected", ["gdacs-alerts"], 2, 3],
			],
		},
		"access-and-traffic": {
			"near": [
				["expected", ["us-mn-work-zones", "us-wa-work-zones", "us-wi-work-zones"], 1, 3],
				["expected", ["us-nps-alerts"], 1, 3],
			],
			"far": [
				["expected", ["us-mn-work-zones", "us-wa-work-zones", "us-wi-work-zones"], 1, 6],
				["expected", ["us-nps-alerts"], 1, 6],
			],
		},
		"health": {
			"near": [
				["required", ["us-cdc-health-alerts"], 1, 12],
				["required", ["us-airnow"], 1, 3],
			],
			"far": [["expected", ["us-cdc-health-alerts"], 1, 24]],
		},
		"security": {
			"near": [["required", ["us-dhs-ntas"], 1, 6]],
			"far": [["required", ["us-dhs-ntas"], 1, 24]],
		},
		"seasonal-and-historical": {
			"near": [
				["expected", ["us-usgs-earthquake-history"], 1, 720],
				["expected", ["us-nifc-fire-history"], 1, 720],
				["expected", ["us-fema-disaster-declarations"], 1, 720],
			],
			"far": [
				["required", ["us-usgs-earthquake-history"], 1, 720],
				["required", ["us-nifc-fire-history"], 1, 720],
				["required", ["us-fema-disaster-declarations"], 1, 720],
			],
		},
	},
}

test_each_requirement_cell_is_as_expected[note] if {
	some profile, domains in expected_requirements
	some domain, bands in domains
	some band, expected in bands
	note := sprintf("%s/%s/%s", [profile, domain, band])
	actual := [[row.requirement, row.sources, row.min_tier, row.max_age_hours] |
		some row in profiles[profile].requirements[domain][band]
	]
	actual == expected
}

# ---- The tables and the registry agree ----------------------------------------
#
# These read the shipped tables. They hold whatever the values are.

# Every row of every table, with the place it sits and one of its sources.
uses contains use if {
	some profile, tables in profiles
	some domain, bands in tables.requirements
	some band, rows in bands
	some row in rows
	some source in row.sources
	use := {"profile": profile, "domain": domain, "band": band, "row": row, "source": source}
}

test_the_tables_have_rows if {
	count(uses) > 0
}

test_every_source_a_table_names_is_in_the_registry if {
	named := {use.source | some use in uses}
	named - object.keys(registry.sources) == set()
}

# A source nobody asks is a line in the registry that no test would miss.
test_every_source_that_can_be_asked_is_named_by_some_table if {
	askable := {id |
		some id, entry in registry.sources
		entry.link_only == false
		count(entry.domains) > 0
	}
	count(askable) > 0
	askable - {use.source | some use in uses} == set()
}

# A link-only source is never asked, so no row may name it (ADR 0029).
test_no_table_names_a_link_only_source if {
	link_only := {id | some id, entry in registry.sources; entry.link_only == true}
	count(link_only) > 0
	link_only & {use.source | some use in uses} == set()
}

test_a_source_is_named_only_under_a_domain_it_serves if {
	wrong := {[use.profile, use.domain, use.band, use.source] |
		some use in uses
		serves := {domain | some domain in registry.sources[use.source].domains}
		not use.domain in serves
	}
	wrong == set()
}

# A row whose source has too little authority could never be met.
test_a_source_has_the_authority_its_row_asks_for if {
	wrong := {[use.profile, use.domain, use.band, use.source] |
		some use in uses
		registry.sources[use.source].tier > use.row.min_tier
	}
	wrong == set()
}

# A row may be stricter about age than the registry, never looser.
test_a_row_is_never_looser_about_age_than_the_registry if {
	wrong := {[use.profile, use.domain, use.band, use.source] |
		some use in uses
		use.row.max_age_hours > registry.sources[use.source].max_age_hours
	}
	wrong == set()
}

test_every_row_has_a_requirement_the_vocabulary_knows if {
	names := {use.row.requirement | some use in uses}
	names - {name | some name in vocabulary.requirements} == set()
}
