# Loom script: Weather-Aware Truck Routing

Target length: about 8 minutes. *Italics* are actions; plain text is what to say.

**Before recording**

- Start the backend and frontend, and open <http://localhost:5173>.
- Run Chicago → Denver once, so you know it works and what today's weather looks like. Use the same trip when you record, so the saved forecasts are reused (they last 3 hours, or until the backend restarts). Open-Meteo's free tier has hourly and daily limits, and if you reach one the app shows a message until the next hour or the next day.
- Close `.env`. Never open it on screen: it holds the TomTom key.
- Have these open in your editor: `risk.py`, `ranking.py`, `sampling.py`, `test_severe_weather.py`, and a terminal in `backend/` with the virtual environment active.

## 1. The problem (0:00–0:40)

*Show the empty app.*

Hi, this is my Weather-Aware Truck Routing app for the Spotter assessment. The fastest route isn't always the safest one for a loaded truck. A 45 mile-per-hour crosswind means something very different at 10,000 pounds than at 40,000. This app compares up to three truck routes, checks the weather at each point for the time the truck will actually be there, and recommends the safest one.

## 2. Live demo: planning a trip (0:40–2:40)

*Fill in Chicago, IL → Denver, CO, 40,000 lb, 10-mile checkpoints. Click Plan routes.*

I enter the origin, destination, departure time, load in pounds, and how often to check the weather: every 10, 25 or 50 miles. This takes a few seconds, because it's calling the live routing and weather services.

*Point at the three lines, then the cards.*

These are three real truck routes from TomTom. Each line has its own colour, matching its card. Each card shows distance, time, arrival, and how many miles fall into each risk level. The badge marks the recommendation.

*Click a checkpoint on the map.*

Every dot is a checkpoint, coloured by risk: green is Low, then yellow, orange, red, and purple for No Travel. The popup shows the ETA, the forecast hour used, wind, rain and snow, and the level for each. Gusts are shown for information, but they aren't part of the rating.

*Scroll to the checkpoint table and click a row.*

The same data is here as a table, and clicking a row takes me to that point on the map.

## 3. Live demo: heatmap (2:40–3:30)

*Drag the slider slowly from 0 to 48.*

This is the overall risk across the whole corridor, starting at the departure time and running for 48 hours. All the hours are loaded in one request, so dragging the slider only redraws in the browser. Clear areas are low risk. The heatmap is there for the overall picture; the checkpoints have the exact values.

> If the weather is calm, say so: "Today is calm, so most of the map is clear. I'll show severe weather through the tests."

## 4. How it's built (3:30–4:30)

*Show the folder structure.*

The backend is Django REST Framework, and the frontend is React with Leaflet. TomTom does the geocoding and the routing, in truck mode, with the load converted to kilograms. Open-Meteo provides the hourly forecasts. There are no database tables; results are cached in memory.

The important choice is that the risk, ranking and sampling logic are pure Python modules. They make no network calls, so they're easy to test and easy to check against the spec.

## 5. The risk rules (4:30–5:40)

*Open `risk.py`. Show the bounds, then `wind_load_override`.*

Each measure has four boundaries. The lower bound is inclusive and the upper is exclusive, so every value has exactly one level. That settles the gaps in the spec: 34.5 miles per hour is Moderate, and exactly 1 inch of rain per hour, or 3 inches of snow, is No Travel.

Then the load rules. Wind from 45 up to 55 with more than 30,000 pounds becomes No Travel. Wind from 35 up to 45 with more than 40,000 pounds becomes Severe. The worse level always wins, and the checkpoint takes the worst of wind, rain and snow.

## 6. ETAs and the recommendation (5:40–6:50)

*Open `sampling.py` at `eta_at`, then `ranking.py` at `sort_key`.*

Each checkpoint's ETA is the departure time plus distance divided by the route's average speed. I use the forecast hour nearest that ETA.

The ranking compares routes in order: fewest No Travel miles, then Severe miles, then High miles, then lowest average risk, then shortest time. Travel time is only the last tie-breaker. The spec didn't say where No Travel belongs, so I put it first, and any route with No Travel miles is marked Not recommended. If every route has them, the app still shows the least-bad one, with a clear warning.

## 7. Tests (6:50–7:40)

*Run `python manage.py test routing`, then show `test_severe_weather.py`.*

The tests cover every threshold boundary and every load rule. I can't order a blizzard for a demo, so these scenarios feed synthetic storms through the real parsing code to the final API response, including the case where no route is safe.

Writing them also turned up a subtle bug. 0.01 plus 0.09 inches of rain comes out just under 0.10 in floating point, so it was rated Low instead of Moderate. I now round to the forecast's own precision before classifying.

## 8. Limits and next steps (7:40–8:20)

There are limits I'd want to be clear about. ETAs use one average speed per route, and rest breaks and hours-of-service rules aren't modelled. TomTom sometimes returns fewer than three routes, and then the app says so instead of inventing any.

Next I'd add driver rest stops and suggest safer departure times. The README covers setup and every decision I made. Thanks for watching.
