# Weather-Aware Truck Routing

**Live app:** <https://weather-three-ochre-64.vercel.app> · **Backend API:** <https://weather-truck-routing-api-qm66.onrender.com>

The backend is on a free plan that sleeps when idle, so the first trip can take an extra minute.

Plans up to three truck routes between two places, forecasts the weather each truck will meet at every checkpoint along the way, rates the risk at each checkpoint, and recommends the safest route.

![Three Chicago to Denver truck routes with checkpoints, a checkpoint popup and the weather heatmap](docs/screenshots/chicago-denver.jpg)

The start screen, before a trip is planned:

![Start screen with the trip form on the left and an empty map of the United States on the right](docs/screenshots/start-screen.webp)

- **Backend:** Django + Django REST Framework (`backend/`)
- **Frontend:** React + Vite + Leaflet (`frontend/`)
- **Routing and geocoding:** [TomTom Routing API](https://developer.tomtom.com/routing-api/documentation) (truck mode) and TomTom Search
- **Weather:** [Open-Meteo Forecast API](https://open-meteo.com/en/docs) (hourly, 16 days, no key)
- **Map:** Leaflet with OpenStreetMap tiles; `leaflet.heat` draws the corridor heatmap

The app does not compute routes itself. It has no database models; geocoding and forecast results are kept in Django's in-memory cache.

## Setup

Requirements: Python 3.10+ and Node 18+.

### 1. API key

Only TomTom needs a key. Open-Meteo is free and keyless.

1. Create a free account at <https://developer.tomtom.com/> and copy your API key from the dashboard. The free tier allows about 2,500 requests a day, and each trip uses 3: two geocodes and one route request.
2. Copy `.env.example` to `.env` in the repository root, and set the key:

   ```
   TOMTOM_API_KEY=your-key-here
   ```

Put the key in `.env` **only**. `.env` is ignored by git; `.env.example` is committed, so leave its key line empty. Restart the backend after changing `.env`.

Open-Meteo's free tier allows 600 calls a minute, 5,000 an hour and 10,000 a day, and is for non-commercial use. Each location in a batch appears to count as a call, so a long trip costs several hundred: Chicago → Denver with 10-mile checkpoints uses about 350 for the routes and 100 for the heatmap. **That is about 22 different trips a day, or 11 an hour.** When a limit is reached, the app says so and does not retry: "Weather limit reached for today. Try again tomorrow." (or the same for the hour). Both limits belong to your internet address, so other people on the same network can use them up too. Planning the same trip again within 3 hours, even with another load or another departure time on the same UTC days, mostly reuses cached forecasts. 25- or 50-mile checkpoints also use fewer calls.

### 2. Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py runserver 8000
```

There are no migrations to run.

### 3. Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The Vite dev server proxies `/api` to `http://127.0.0.1:8000`. Opening port 8000 directly only shows a short page with a link to the app. To use a backend somewhere else, set `VITE_API_BASE` (for example `VITE_API_BASE=https://api.example.com`) and add the frontend's origin to `CORS_ALLOWED_ORIGINS` in `.env`.

### 4. Tests

```powershell
cd backend
python manage.py test routing
```

The tests do not call TomTom or Open-Meteo. The API tests mock both services.

| File | Covers |
|---|---|
| `test_risk.py` | Every wind, rain and snow threshold boundary (just below and exactly at each bound), every load override including the exact-limit loads (30,000 and 40,000 lb are *not* "over"), and that the worst level wins |
| `test_ranking.py` | Each tie-break level in order, No Travel first, the all-routes-No-Travel case, float-noise safety |
| `test_sampling.py` | Checkpoint spacing, the destination checkpoint, segment lengths summing to the route length, ETA, nearest-hour rounding |
| `test_severe_weather.py` | Synthetic storms (wind 55 / 50 / 40 mph, heavy rain, heavy snow, exactly 1.00 in/hr rain and 3.0 in/hr snow) run from Open-Meteo-shaped JSON through to the API response, with every load rule, and the "every route is Not recommended" case |
| `test_simplify.py` | The 50 m tolerance, and that results are identical with and without simplification |
| `test_heatmap.py` | `GET /api/heatmap/`: one upstream request per trip and none when cached, no retry at the limit, 49 hours, slider labels that start at the departure time, padding, caching, load rules, errors |
| `test_api.py` | `/api/routes/` end to end, validation errors, the 16-day window, request parameters sent to TomTom and Open-Meteo |

The storm fixtures in `backend/routing/tests/fixtures/severe/` are synthetic and labelled that way. The other files in `fixtures/` are trimmed real responses.

## How it works

### Inputs

| Input | Notes |
|---|---|
| Origin and destination | Free text, geocoded with TomTom Search. A literal `lat, lon` also works and skips geocoding. |
| Departure | Entered in your browser's local time and sent to the backend as UTC. It must be no earlier than now (15 minutes of grace are allowed), and the whole trip must fit inside the 16-day forecast. Otherwise the request fails with a clear message. |
| Load (lb) | 0–200,000 lb. It is used for the load rules, and converted to kg (lb × 0.4536) as TomTom's `vehicleWeight`, so heavy loads can also change which roads TomTom picks. |
| Checkpoint interval | 10, 25 or 50 miles; default 10. Pick another interval and press **Plan routes** to recalculate the checkpoints and the recommendation. |

### Pipeline

1. **Geocode** origin and destination (TomTom Search, cached for 24 h).
2. **Route:** one TomTom request with `travelMode=truck`, `vehicleCommercial=true`, `vehicleWeight`, `maxAlternatives=2` and `departAt`. This returns up to 3 routes. If TomTom returns fewer, the app shows only those and says so. It never invents routes.
3. **Sample checkpoints** every N miles along each route's shape, plus one at the destination. Each checkpoint stands for the N miles *before* it. The last one stands for whatever remains, so the segment lengths add up to the route length.
4. **ETA** = departure + distance ÷ the route's average speed, where average speed = TomTom length ÷ TomTom travel time.
5. **Forecast:** all checkpoints of a route go to Open-Meteo in **one** batched POST request (`wind_speed_unit=mph`, `precipitation_unit=inch`). Each checkpoint uses the forecast hour nearest its ETA. Whole UTC days are fetched and cached for 3 h, so another departure time on the same days can reuse them.
6. **Classify** wind, rain and snow, apply the load rules, and take the worst of the three as the checkpoint's level.
7. **Rank** the routes (see below).
8. **Heatmap:** a grid of about 100 points over the routes' bounding box, padded by 10% (at least 0.25°) and rounded outward to 0.1°. The backend fetches hours +0 to +48 from departure for every point in **one** Open-Meteo request and returns the overall risk level per hour. The forecast is cached for 3 h by location and day, so reopening the same trip needs no new request and different routes or dates never share results. Restarting the backend clears the cache. The slider then redraws in the browser without calling the backend again.

### Weather fields

| Measure | Open-Meteo field | Unit |
|---|---|---|
| Wind | `wind_speed_10m` (sustained, 10 m above ground) | mph |
| Rain | `rain + showers` (large-scale + convective rain in the preceding hour) | in/hr |
| Snow | `snowfall` (snow depth that fell in the preceding hour) | in/hr |
| Gusts | `wind_gusts_10m`: shown in popups for information only, **not classified** | mph |

### Risk thresholds

All intervals are half-open: the lower bound is inclusive and the upper bound exclusive. Every value maps to exactly one level, so gaps in the written spec, such as 34.5 mph, have an answer: 34.5 mph is Moderate.

| Level (value) | Wind mph | Rain in/hr | Snow in/hr |
|---|---|---|---|
| Low (0) | < 25 | < 0.10 | < 0.5 |
| Moderate (1) | [25, 35) | [0.10, 0.25) | [0.5, 1.0) |
| High (2) | [35, 45) | [0.25, 0.50) | [1.0, 2.0) |
| Severe (3) | [45, 55) | [0.50, 1.00) | [2.0, 3.0) |
| No Travel (4) | ≥ 55 | ≥ 1.00 | ≥ 3.0 |

### Load overrides

These are applied after the threshold classification, and the worse level is kept:

| Wind | Load | Result |
|---|---|---|
| ≥ 55 mph | any | No Travel |
| [45, 55) mph | > 30,000 lb | No Travel |
| [35, 45) mph | > 40,000 lb | Severe |

"> 30,000" is strict: a load of exactly 30,000 lb is not overridden. The same applies at 40,000 lb. When an override raises a level, the checkpoint popup says which rule applied and what the level was before.

### How the recommendation works

Each route is summarised from its checkpoints. Every checkpoint adds its segment length to the miles of its level. The routes are then sorted by these keys; an earlier key always wins, and a later key only breaks ties:

1. **Fewest No Travel miles.** Any route with No Travel miles is labelled **Not recommended**.
2. **Fewest Severe miles.**
3. **Fewest High miles.**
4. **Lowest average risk:** the mile-weighted mean of checkpoint levels (0–4). The weighting means a short final segment counts less than a full one.
5. **Shortest travel time** (TomTom's estimate).

Miles are compared rounded to 0.01 mi and average risk to 4 decimals, so floating-point noise never decides a ranking. If every route has No Travel miles, the least-bad route by the same ordering is still highlighted, and a warning explains that no route is safe at this departure time.

All of this logic is pure Python with no I/O. It is split across `backend/routing/risk.py`, `ranking.py` and `sampling.py`.

## Decisions where the spec was ambiguous

| Question | Decision |
|---|---|
| Gaps between bands (e.g. 34.5 mph, exactly 1.00 in/hr rain, exactly 3.0 in/hr snow) | Half-open intervals throughout: 1.00 in/hr rain and 3.0 in/hr snow are No Travel. |
| Where No Travel fits in the ranking | Ranked first, ahead of Severe miles. Such routes are marked Not recommended. |
| Sustained wind or gusts | Sustained wind (`wind_speed_10m`) is classified; gusts are shown only. |
| What "rain" means | `rain + showers`. Open-Meteo reports convective showers separately, and leaving them out would under-count thunderstorms. |
| Which forecast hour a checkpoint uses | The hour nearest its ETA (half past rounds up). |
| Checkpoint placement | Every N miles, plus the destination. There is no checkpoint at the origin; the first checkpoint covers the first N miles. |
| Average risk | Weighted by segment miles. |
| 3 intervals at once or one at a time | One at a time, selected in the form (default 10). |
| Latest departure | The last checkpoint's forecast hour must be within Open-Meteo's 16 days (counted from 00:00 UTC today). |
| Precision of the rain sum | `rain + showers` is rounded to Open-Meteo's own 3 decimals before it is classified. Otherwise 0.01 + 0.09 comes out as 0.0999… in floating point and lands on the wrong side of the 0.10 boundary. |
| Earliest departure | Now, with 15 minutes of grace so that a form left open for a moment still works. |
| Heatmap time label | Departure + N hours, so +0 h always shows the departure time. Forecasts exist only on whole UTC hours, so the data shown is from the nearest one, at most 30 minutes away. |
| End of the heatmap slider | If the 16-day window ends before +48 h, the slider stops early and says so. |

## API

`POST /api/routes/`

```json
{ "origin": "Chicago, IL", "destination": "Denver, CO",
  "departure": "2026-12-15T14:00:00Z", "load_lb": 40000, "interval_miles": 10 }
```

The response has `routes[]`, each with `rank`, `recommended`, `summary` (miles per level, `avg_risk`, `interval_miles`, `not_recommended`), `geometry_simplified` (the route line the map draws) and `checkpoints[]`. Each checkpoint has `mile`, `segment_miles`, `eta`, `forecast_hour`, raw weather values, per-measure levels, `level` and `overrides`. The response also has `recommended_index`, `all_not_recommended`, `notices[]` and `bbox`.

`GET /api/heatmap/?south=…&west=…&north=…&east=…&departure=…&load_lb=…` takes the `bbox` from the routes response (padding is added by the backend) and returns `hours[]` (the slider's times: departure + 0 to 48 h) and `points[]`. Each point has `lat`, `lon` and `levels`, the overall risk level (0–4) for each hour.

Errors are returned as `{"error": "...", "fields": {...}}` with status 400 (bad input, a trip outside the forecast window, or no route found) or 502 (a third-party API failed, or the TomTom key is missing).

## Hosting

- **Backend on Render:** `render.yaml` holds the settings. `CORS_ALLOWED_ORIGINS` there is the frontend's address. Render asks for `TOMTOM_API_KEY`, which is never stored in the repository.
- **Frontend on Vercel:** set the root directory to `frontend` and `VITE_API_BASE` to the backend's address.

## API verification

Checked live on 2026-12-14 for a Chicago, IL → Denver, CO trip with a 40,000 lb load, departing about 2 hours ahead. Sample responses are in `backend/routing/tests/fixtures/`, with no key values in them; the route geometry is trimmed to the first 3 and last 3 points of each leg.

### TomTom Search: geocoding

`GET https://api.tomtom.com/search/2/geocode/{query}.json?key=…&limit=1` returned HTTP 200 with 1 result for each place.

| Field used | Shape | Example |
|---|---|---|
| `results[0].position.lat` / `.lon` | float | Chicago 41.883229, -87.632398 · Denver 39.738453, -104.984853 |
| `results[0].address.freeformAddress` | string | "Chicago, IL" · "Denver, CO" |

Each result also contains `summary{query, numResults, totalResults, …}`, plus `type`, `id`, `score`, `matchConfidence`, `viewport`, `boundingBox` and `dataSources`. The app doesn't use these.

### TomTom Routing: truck mode

`GET https://api.tomtom.com/routing/1/calculateRoute/{lat,lon}:{lat,lon}/json` with `travelMode=truck`, `vehicleCommercial=true`, `vehicleWeight=18144` (40,000 lb × 0.4536 kg), `maxAlternatives=2`, `routeType=fastest`, `departAt=<UTC>` returned HTTP 200 with **3 routes**. That is the full number requested, so nothing was missing for this trip.

| Route | Length | Travel time | Shape points |
|---|---|---|---|
| 1 (best) | 1,006.3 mi | 13.81 h | 10,745 |
| 2 | 1,167.1 mi | 16.31 h | 13,792 |
| 3 | 1,337.9 mi | 19.04 h | 15,725 |

| Field used | Shape |
|---|---|
| `routes[]` | list (3 here) |
| `routes[].summary.lengthInMeters` | int |
| `routes[].summary.travelTimeInSeconds` | int |
| `routes[].legs[].points[]` | list of `{latitude: float, longitude: float}` (1 leg for a trip with 2 stops) |

Other fields returned: `summary.trafficDelayInSeconds`, `trafficLengthInMeters`, `departureTime` and `arrivalTime`. The two alternatives also have `deviationDistance`, `deviationTime` and `deviationPoint`. Each route has `sections[]{startPointIndex, endPointIndex, sectionType, travelMode}`.

TomTom can still return fewer than 3 routes for other trips, for example short ones. The app then shows only the routes it received and displays a notice.

### Open-Meteo: hourly forecast

`POST https://api.open-meteo.com/v1/forecast` for 3 points along route 1 (at ¼, ½ and ¾ of its shape), 3 hours each, returned HTTP 200 with a list of 3 location objects.

| Field | Shape | Unit returned |
|---|---|---|
| `hourly.time` | list[int] | unixtime (UTC) |
| `hourly.wind_speed_10m` | list[float] | `mp/h` |
| `hourly.wind_gusts_10m` | list[float] | `mp/h` |
| `hourly.rain` | list[float] | `inch` |
| `hourly.showers` | list[float] | `inch` |
| `hourly.snowfall` | list[float] | `inch` |

Each location also has `latitude`, `longitude`, `elevation`, `timezone`, `utc_offset_seconds` and `hourly_units`. A request with one location returns a single object instead of a list; the client handles both.

### Full pipeline

`POST /api/routes/` on the running backend with the same trip and 10-mile checkpoints returned HTTP 200 in about 10 s. It produced 3 routes with 101, 117 and 134 checkpoints. Route A was recommended: 0 Severe, High or Moderate miles, and the shortest time.

Observations:
- Checkpoint miles are measured along the shape, and the shape length comes within 0.2% of TomTom's `lengthInMeters` (1,004.3 vs 1,006.3 mi for route 1).
- The response was about 1 MB, mostly route geometry (about 40,000 points across 3 routes). It is now about 196 KB; see below.

### Final live check

Run on 2026-12-16 at 03:44 UTC (9:14 AM local time, UTC+5:30) with live TomTom and Open-Meteo data: Chicago, IL → Denver, CO, 40,000 lb, 10-mile checkpoints, departing 2026-12-17 at 10:00 AM local time (04:30 UTC). `POST /api/routes/` returned HTTP 200 with **3 routes** in about 20 s, with `geometry_simplified` and no full `geometry` field. Route A was recommended. The weather was calm: no route had any High, Severe or No Travel miles.

| Rank | Route | Moderate miles | Average risk | Travel time |
|---|---|---|---|---|
| 1 | A (recommended) | 0 | 0.000 | 13 h 49 min |
| 2 | B | 0 | 0.000 | 16 h 21 min |
| 3 | C | 10 | 0.007 | 19 h 24 min |

In the browser, the heatmap (98 points) started at 10:00 AM, every Route A marker matched the legend, and the checkpoint popup opened on click. The screenshot at the top of this page is from this check.

An earlier attempt at 03:40 UTC failed because Open-Meteo took longer than the 20 s timeout then in use. Weather requests now have 60 s, and a timeout shows a plain message.

### Simplified route shapes

`geometry_simplified` is a Douglas–Peucker simplification of TomTom's full route shape with a 50 m tolerance. The full shape stays on the server and is not sent. It is for drawing only: checkpoints, ETAs and risk always come from the full shape, and a test checks that they are identical either way.

Measured live on 2026-12-15 for Chicago → Denver with 10-mile checkpoints:

| Route | Full shape points | `geometry_simplified` points |
|---|---|---|
| A | 10,857 | 602 |
| B | 13,824 | 714 |
| C | 15,720 | 906 |

| Response | Size |
|---|---|
| Before (full shape sent) | 1,000,717 bytes |
| **After (simplified shape only, current)** | **195,706 bytes (−80%)** |

The browser also draws about 2,200 points instead of about 40,000.

## Limitations

- ETAs use each route's average speed, as the spec asks, so time lost to slow stretches is spread evenly along the route. No rest breaks or hours-of-service limits are modelled.
- Forecasts are hourly and come from one point per checkpoint; conditions between checkpoints are not sampled. A smaller interval gives finer coverage.
- The heatmap is a visual aid with about 100 forecast points, roughly 80 miles apart on a trip like Chicago → Denver, so it can miss small storms. `leaflet.heat` blends neighbouring points, so the exact level of any spot comes from the checkpoint markers and popups, not from heatmap colours. Low-risk areas are drawn transparent.
- The in-memory cache is per process. Use Redis or Memcached if you deploy with several workers.
