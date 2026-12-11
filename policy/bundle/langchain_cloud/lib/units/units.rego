package langchain_cloud.lib.units

# Units, written once. Tables hold whole numbers with the unit in the key
# (max_age_hours, max_distance_km). Facts arrive in the units the briefing
# uses: times as text, distances in metres.

# One hour, in the nanoseconds that time.parse_rfc3339_ns returns.
hour_ns := 3600000000000

# One day of 24 hours, in the same nanoseconds.
day_ns := 24 * hour_ns

# One kilometre, in metres.
km_m := 1000
