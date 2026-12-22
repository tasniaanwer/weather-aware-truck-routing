# Weather-aware truck routing

**Live app:** https://weather-aware-truck-routing-two-blue.vercel.app

Enter an origin, destination, departure time and load. The app finds three truck routes, checks
the forecast at each checkpoint for the time the truck gets there, and recommends one.

It works anywhere trucks can drive: every service it uses covers the whole world. Figures show in
miles and pounds or in kilometres and kilograms, at the driver's choice. The risk rules are always
applied in the brief's own units: mph, inches per hour and pounds.

React, TypeScript and MapLibre on the front; Django REST Framework behind. No API keys, no database.

## Run it

Needs Python 3.12+ and Node 22+. Use two terminals.

```bash
cd backend
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
DJANGO_DEBUG=1 .venv/bin/python manage.py runserver   # PowerShell: $env:DJANGO_DEBUG=1 first
```

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173, with /api sent to Django
```

Tests: `DJANGO_DEBUG=1 python manage.py test` in `backend`, `npm test` in `frontend`. They use no network.

## Deploy

**Vercel.** Import this repository; `vercel.json` does the rest, with no settings to change.
The React build is served as static files and `/api/*` goes to one Python function
(`api/index.py`) running Django.

**Render or any Docker host.** The Dockerfile builds the frontend and serves it from Django, so
there is one service. On Render, choose New > Blueprint and pick this repository; `render.yaml`
does the rest. Elsewhere, set `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS`.

## How it works

1. **Places** (`places.py`). Photon finds cities and addresses in any country. If it is down,
   Open-Meteo's town search takes over. Postcodes of 4 to 6 digits use Open-Meteo first, because
   Photon misplaces many; one code can name towns in several countries.
2. **Routes** (`route_options.py`). Valhalla's truck profile gives up to three routes, using gross
   weight (load plus 35,000 lb). If it gives fewer, the app tries detours through a highway to
   either side. It drops options that share over 85% of the road, double back, or take over 1.6
   times the fastest. The public server refuses legs above 1,500 km, so longer trips follow an OSRM
   line and are truck-routed leg by leg. A town centre is often a square trucks cannot enter, so
   the search for a road then widens to 1.5 km. A road mapped as closed to trucks is used only
   when there is no other way, and the route card then carries a warning. Routes are named by
   their road numbers (I-80, A 9, N1, BR-116), leaving out international numbers laid over them
   (E 15, AH2), or by the names of their longest roads where few roads are numbered.
3. **Checkpoints** (`planner.py`). One at mile 0, one every 10, 25 or 50 miles, one at the end. ETAs
   come from the time of each road step, not an average speed.
4. **Weather** (`open_meteo.py`). Wind is interpolated to the ETA. Rain and snow are hourly totals,
   so the hour being driven is used. Missing data is an error, never "Low".
5. **Risk** (`risk.py`). The table and load rules from the brief. The worst condition sets the level.
   Levels are judged on the same rounded figures the driver sees.
6. **Recommendation** (`recommend.py`). Fewest Severe miles, then High miles, then average risk
   (Low 0 to No Travel 4, weighted by miles), then time.
7. **Heatmap** (`corridor.py`, `heat.ts`). Up to 230 points around the routes, 49 hours each, loaded
   once. The browser shades between points and hours, so the slider makes no requests.

## Choices where the brief was open

- **Shared edges**, such as 0.25 in/hr, take the higher level. Exactly 1.00 in/hr of rain is Severe.
- **No Travel** outranks Severe. A route with any No Travel stretch loses to any route without one.
  If all three have one, nothing is recommended.
- **Wind** means sustained wind. Gusts are not scored, but gusts of 45 mph or more
  are called out on the route card.
- **Departure** is local time at the origin. Each ETA is in the timezone of its checkpoint.
- **The slider** starts at departure, and a marker shows where the truck would be.
- **Units.** The brief's units are the default where the browser is set to the US; elsewhere
  kilometres and kilograms. The choice only changes what is shown, never the scoring.

## Limits

- ETAs are driving time only. Rest stops and hours-of-service rules are not included.
- The departure must be within about 10 days.
- Free weather access allows 600 locations a minute, so a trip is capped at 360 checkpoints.
  Coast to coast needs 50-mile spacing. Several large trips within a minute can also reach it;
  the app then asks the driver to wait a minute. Trips across a continent, such as Dhaka to
  London, are turned away at once and should be planned in parts.
- Road data is OpenStreetMap's: very good in North America, Europe and most cities, thinner on
  rural roads in parts of Asia, Africa and South America. Trips across the sea have no route.
- Truck access comes from OpenStreetMap tags, which are strict in places. Around New York the
  router avoids the Goethals and George Washington bridges and goes the long way round.
- Some short or single-road trips have fewer than three sensible routes. The app says so instead
  of padding the list.
- The routing services are public demo servers. Use hosted or paid ones in production.

Data: OpenStreetMap contributors, GeoNames, Valhalla, OSRM, Photon, Open-Meteo, OpenFreeMap.
