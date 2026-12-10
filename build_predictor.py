"""Generate synthetic PuneFare training data and a self-contained browser app."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import gzip
import json
import math
from pathlib import Path
import random
from statistics import median

HERE = Path(__file__).parent
ORIGIN = "Symbiosis Skills and Professional University, Kiwale"
ROUTES = [
    ("Ravet", 4.2, "Residential"), ("Punawale", 4.8, "Residential"),
    ("Akurdi Railway Station", 6.4, "Rail"), ("Nigdi Pradhikaran", 7.2, "Residential"),
    ("Phoenix Mall of the Millennium, Wakad", 9.3, "Shopping"),
    ("Rajiv Gandhi Infotech Park, Hinjawadi", 11.0, "Employment"),
    ("Pimpri Chinchwad Science Park", 11.9, "Leisure"), ("Balewadi High Street", 13.4, "Employment"),
    ("Baner", 14.8, "Residential"), ("Aundh", 17.4, "Residential"),
    ("Pimple Saudagar", 13.6, "Residential"), ("Bhosari MIDC", 17.8, "Employment"),
    ("Savitribai Phule Pune University", 20.5, "Education"), ("Shivajinagar Railway Station", 23.0, "Rail"),
    ("Deccan Gymkhana", 24.1, "Shopping"), ("Shaniwar Wada", 25.5, "Heritage"),
    ("Pune Railway Station, Sangamvadi", 26.4, "Rail"),
    ("Koregaon Park", 29.8, "Leisure"), ("Pune Airport, Lohegaon", 31.2, "Airport"),
    ("Amanora Mall, Hadapsar", 35.1, "Shopping"),
]
# Standard hatchback-style cab. Base, per-km fare and demand coefficients are simulations.
PROVIDERS = {"Ola": (45, 12.0, 1.00), "Rapido": (39, 10.8, 0.86), "Uber": (49, 12.7, 1.10)}
HORIZONS = (10, 15)
SLOTS = 288
DAYS = 28
START = datetime(2026, 11, 2, tzinfo=timezone(timedelta(hours=5, minutes=30)))
TOTAL = DAYS * SLOTS
TRAIN_END = int(TOTAL * .70)
VALID_END = int(TOTAL * .85)
CAP = 2.0
FLOOR = .5
SEED = 20261210
WAIT_THRESHOLD = .55
SCORE_WEIGHTS = (.65, .20, .15)


def band(minute):
    if 480 <= minute < 600:
        return "Morning peak"
    if 1080 <= minute < 1260:
        return "Evening peak"
    if minute >= 1320 or minute < 360:
        return "Night"
    return "Off-peak"


def hump(minute, start, end, ramp=45):
    return max(0, min(1, (minute - start) / ramp, (end - minute) / ramp))


def trend(delta, threshold):
    return 0 if delta < -threshold else 2 if delta > threshold else 1


def split(tick):
    return "train" if tick < TRAIN_END else "validation" if tick < VALID_END else "test"


def quantile(values, fraction):
    ordered = sorted(values)
    return ordered[int((len(ordered) - 1) * fraction)]


def create_dataset():
    rng = random.Random(SEED)
    weather = [(rng.randint(24, 33), rng.choice([0, 0, 0, 0, 1.2, 4.0])) for _ in range(DAYS)]
    times = [(START + timedelta(minutes=5 * tick)).isoformat(timespec="minutes") for tick in range(TOTAL)]
    train_changes = defaultdict(list)
    series = {}
    for route_id, (_, km, zone) in enumerate(ROUTES):
        for provider, (fixed, per_km, sensitivity) in PROVIDERS.items():
            base = round(fixed + per_km * km)
            noise = 0
            observations = []
            for tick in range(TOTAL):
                day, slot = divmod(tick, SLOTS)
                minute = slot * 5
                weekend = day % 7 >= 5
                temperature, rain = weather[day]
                morning = hump(minute, 445, 610)
                evening = hump(minute, 1040, 1280)
                weekend_peak = hump(minute, 650, 915, 65) + hump(minute, 1000, 1260)
                daily = .13 * weekend_peak if weekend else .32 * morning + .40 * evening
                local = .035 if zone in {"Rail", "Airport", "Employment"} else 0
                event = day in {5, 19} and zone in {"Leisure", "Shopping"} and 1015 <= minute < 1220
                rain_effect = min(rain * .025, .12) if 900 <= minute < 1230 else 0
                night = .05 if band(minute) == "Night" else 0
                noise = .68 * noise + rng.gauss(0, .028)
                ratio = min(CAP, max(FLOOR, .98 + (daily + local + rain_effect + night + .15 * event) * sensitivity + noise))
                fare = min(round(base * CAP), max(math.ceil(base * FLOOR), round(base * ratio)))
                eta = max(2, round(4 + daily * 9 + rain_effect * 10 + local * 6 + rng.gauss(0, .8)))
                observations.append((fare, eta, temperature, rain if rain_effect else 0, event))
            for horizon in HORIZONS:
                steps = horizon // 5
                train_changes[horizon].extend(
                    abs(observations[tick + steps][0] / observations[tick][0] - 1)
                    for tick in range(TRAIN_END - steps)
                )
            series[(route_id, provider)] = (base, observations)

    # Derive each labeling threshold exclusively from training observations.
    thresholds = {horizon: round(quantile(values, .60), 4) for horizon, values in train_changes.items()}
    model = {}
    # One compressed JSON object per provider/route/timestamp. Source tags apply to labels too.
    with gzip.open(HERE / "pune_fare_dataset.jsonl.gz", "wt", encoding="utf-8", compresslevel=4) as data:
        for route_id, (_, km, zone) in enumerate(ROUTES):
            model[route_id] = {}
            for provider in PROVIDERS:
                base, observations = series[(route_id, provider)]
                cells = [[[] for _ in range(SLOTS)] for _ in range(2)]
                daily_prices = [row[0] for row in observations[:TRAIN_END]]
                for tick, (fare, eta, temp, rain, event) in enumerate(observations):
                    day, slot = divmod(tick, SLOTS)
                    weekend = day % 7 >= 5
                    past = [observations[tick-i][0] if tick >= i else None for i in (1, 2, 3)]
                    competitors = [series[(route_id, other)][1][tick][0] for other in PROVIDERS if other != provider]
                    labels = {}
                    future = []
                    for horizon in HORIZONS:
                        next_tick = tick + horizon // 5
                        if next_tick < TOTAL and split(tick) == split(next_tick):
                            next_fare = observations[next_tick][0]
                            cls = trend((next_fare - fare) / fare, thresholds[horizon])
                            labels[str(horizon)] = ("fall", "flat", "rise")[cls]
                            future.append((cls, next_fare))
                        else:
                            labels[str(horizon)] = None
                    if tick < TRAIN_END and len(future) == len(HORIZONS):
                        cells[int(weekend)][slot].append((fare, eta, *future))
                    record = {
                        "time_ist": times[tick], "route_id": route_id, "provider": provider,
                        "source": "synthetic", "partition": split(tick), "distance_km": km,
                        "destination_zone": zone, "weekend": weekend, "time_band": band(slot*5),
                        "event": event, "temperature_c": temp, "rain_mm": rain, "eta_min": eta,
                        "fare_inr": fare, "synthetic_base_inr": base,
                        "fare_to_base": round(fare/base, 3), "cap_headroom": round(CAP-fare/base, 3),
                        "lagged_fares_inr": past, "competitor_spread_inr": round(fare-sum(competitors)/len(competitors), 2),
                        "trend_by_minutes": labels,
                    }
                    data.write(json.dumps(record, separators=(",", ":")) + "\n")
                model[route_id][provider] = {
                    "baseline": median(daily_prices),
                    "slots": [[summarize(bucket) for bucket in day] for day in cells],
                }
    return {"origin": ORIGIN, "routes": ROUTES, "providers": list(PROVIDERS), "fareRates": {name: rates[:2] for name, rates in PROVIDERS.items()},
            "horizons": HORIZONS,
            "thresholds": thresholds, "waitThreshold": WAIT_THRESHOLD, "scoreWeights": SCORE_WEIGHTS,
            "records": TOTAL * len(ROUTES) * len(PROVIDERS), "model": model}


def summarize(bucket):
    # Empirical multiclass model, Laplace-smoothed to keep sparse cells probabilistic.
    results = []
    for index in (2, 3):
        counts = [1, 1, 1]
        for row in bucket:
            counts[row[index][0]] += 1
        prices = sorted(row[index][1] for row in bucket)
        results.append([*counts, round(median(prices)), prices])
    return [round(median(row[0] for row in bucket)), round(median(row[1] for row in bucket)),
            len(bucket), *results]


def build():
    model = create_dataset()
    path = HERE / "predictor-template.html"
    embedded = json.dumps(model, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    (HERE / "PuneFare Predictor.html").write_text(path.read_text().replace("__MODEL__", embedded), encoding="utf-8")
    print(f"{model['records']:,} synthetic rows. Training-derived thresholds: {model['thresholds']}")


if __name__ == "__main__":
    build()
