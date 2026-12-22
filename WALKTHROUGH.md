# Loom walkthrough, about 7 minutes

Before recording, run the trip once so the results are cached.

**0:00 The problem.** A forecast for the departure time is wrong by the time the truck is 500 miles
away. This app checks the weather at each point for the hour the truck arrives.

**0:30 Plan a trip.** Enter a trip over 40,000 lb. Read out the recommendation and its reason.
Compare the three cards: time, distance, risk strip. Select each route on the map.
Choose Edit trip to bring the form back. Switch to km · kg to show the same plan in metric units,
and mention that any country works, for example Dhaka to Chittagong.

**2:00 Checkpoints.** Hover over one and read its ETA, wind, rain, snow and level. Point out the
timezone change in the table.

**2:45 Heatmap.** Press play. The weather and the truck marker move together. Switch between wind,
rain and snow.

**3:45 Risk rules.** Open `risk.py`. Show the thresholds and how a heavy load shifts the wind
bounds. Show the tests at each edge.

**4:45 Recommendation.** Open `recommend.py`. The sort key is the brief's order, with No Travel first.

**5:30 Routing.** Open `route_options.py`. Explain how a third route is found when the engine returns
fewer, and how near-copies are rejected.

**6:15 Performance.** Open `heat.ts`. Geometry is worked out once, so each slider step is one pass
over flat arrays.

**6:45 Limits.** No rest stops, and public routing servers. Say what you would change first.
