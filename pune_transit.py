"""Run with python3 pune_transit.py, then open http://127.0.0.1:8766."""
import json
import os
import re
import subprocess
from collections import OrderedDict
from threading import Lock
from pathlib import Path
from time import monotonic
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROZMO = "https://rozmo.in/cab-price-compare/"
BASE = "https://routes.googleapis.com/directions/v2:computeRoutes"
FIELDS = "routes.distanceMeters,routes.duration"
PLACES_POOL = ThreadPoolExecutor(max_workers=4)
PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Pune Commute Fare</title>
<style>
:root{color-scheme:dark;--bg:#0a0a0f;--surface:#111118;--raised:#1b1a28;--line:#2d2b3d;--text:#f0efff;--muted:#b1afc8;--accent:#a99eff;--ola:#f7c231;--rapido:#4db8ff}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse 780px 420px at 50% 0,#201839,var(--bg));color:var(--text);font:15px/1.5 system-ui,sans-serif}
header{border-bottom:1px solid var(--line);padding:17px max(22px,calc((100vw - 900px)/2));background:#0a0a0fcc;font-size:20px;font-weight:800;letter-spacing:-.5px}header span,.hero em{color:var(--accent);font-style:normal}
main{max-width:944px;margin:auto;padding:0 22px 44px}.hero{padding:46px 0 27px}.hero p{margin:12px 0 0;color:var(--muted)}h1{font-size:clamp(32px,6vw,56px);letter-spacing:-.055em;line-height:1.05;margin:0}h2{margin:0;font-size:19px}
form,article{border:1px solid var(--line);border-radius:16px;background:var(--surface);padding:22px}.fields,.fare-grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}.fields{margin-top:16px}.field{min-width:0;position:relative}
label{display:block;color:var(--muted);font-size:13px;font-weight:650;margin-bottom:6px}input{width:100%;background:var(--raised);border:1px solid var(--line);border-radius:9px;padding:11px;color:var(--text);font:inherit}
button{cursor:pointer;font:inherit;color:var(--text);border:1px solid var(--line);background:var(--raised);border-radius:9px;padding:9px 13px}button:hover{border-color:var(--accent)}button:disabled{opacity:.55;cursor:wait}a{color:var(--accent)}:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.actions,.examples{display:flex;align-items:center;flex-wrap:wrap;gap:8px}.actions{margin-top:12px}.examples{margin-top:15px}.examples button{font-size:12px;padding:5px 9px;color:var(--muted)}[hidden]{display:none!important}.mode-switch{margin-bottom:12px;display:flex;gap:7px}.mode-switch button[aria-pressed=true],.demo-routes button[aria-pressed=true]{border-color:var(--accent);background:#2c2448}.demo-panel{background:var(--surface);border:1px solid var(--line);border-radius:16px;padding:22px}.demo-panel p{margin:4px 0 0;color:var(--muted)}.demo-routes{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}.demo-routes button{text-align:left}.demo-routes small{display:block;color:var(--muted)}#cab-button{background:#7966f1;color:#fff;border-color:#7966f1;font-weight:700}
.suggestions:empty{display:none}.suggestions{margin-top:6px;border:1px solid var(--line);padding:4px;border-radius:9px;background:var(--raised)}.suggestions button{display:block;width:100%;border-color:transparent;background:transparent;text-align:left;font-size:13px}.suggestions button:hover{background:#292440}
#places-status{color:var(--muted);display:block;margin-top:6px}#places-status:empty,#status:empty{display:none}#status{color:var(--muted);margin:22px 0 12px}#results:not(.fare-grid) article+article{margin-top:10px}
article[data-provider=Ola] h2{color:var(--ola)}article[data-provider=Rapido] h2{color:var(--rapido)}.ride{margin:0;padding:10px 0;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;align-items:center;gap:9px}.ride:last-child{border-bottom:0}.ride small{display:block;color:var(--muted)}.ride strong{white-space:nowrap;color:var(--text)}article h2{margin-bottom:10px}
@media(max-width:600px){.fields,.fare-grid{grid-template-columns:1fr}.hero{padding-top:32px}form,article{padding:16px}}
</style>
<body>
<header>Pune<span>Fare</span></header>
<main>
<div class="hero"><h1>Compare fares across <em>Pune.</em></h1><p>Compare Ola and Rapido fares for a trip across the city.</p></div>
<div class="mode-switch" aria-label="Fare mode" hidden>
<button type="button" id="demo-mode" aria-pressed="true">Demo mode</button>
<button type="button" id="live-mode" aria-pressed="false">Live mode</button>
</div>
<section class="demo-panel" aria-labelledby="demo-heading">
<h2 id="demo-heading">Choose a demo route</h2>
<p>These examples work offline and are labeled as recorded or illustrative.</p>
<div class="demo-routes"></div>
</section>
<form hidden>
<h2>Enter your route</h2>
<div class="fields">
<div class="field"><label for="pickup">Pickup</label><input id="pickup" name="origin" autocomplete="off" placeholder="e.g. Wakad" required maxlength="300"><div class="suggestions" id="origin-suggestions"></div></div>
<div class="field"><label for="drop">Destination</label><input id="drop" name="destination" autocomplete="off" placeholder="e.g. Baner" required maxlength="300"><div class="suggestions" id="destination-suggestions"></div></div>
</div>
<div class="examples" aria-label="Demo routes">
<button type="button" data-origin="Wakad, Pune" data-destination="Baner, Pune">Wakad → Baner</button>
<button type="button" data-origin="Pune Railway Station, Sangamvadi, Pune" data-destination="Deccan Gymkhana (P.M.P.M.L.)">Railway Station → Deccan</button>
<button type="button" data-origin="Symbiosis Skills &amp; Professional University, Kiwale, Pune" data-destination="Baner, Pune">Symbiosis Kiwale → Baner</button>
</div>
<small id="places-status" role="status"></small>
<div class="actions"><button type="button" id="cab-button">Fetch Ola &amp; Rapido fares</button><button type="submit">Compare transit routes</button><a id="maps" target="_blank" rel="noopener">Open in Google Maps</a></div>
</form>
<p id="status" role="status"></p><section id="results" aria-label="Trip results"></section>
</main>
<script id="demo-data" type="application/json">__DEMO_DATA__</script>
<script>
const form = document.querySelector('form');
const status = document.querySelector('#status');
const results = document.querySelector('#results');
const button = form.querySelector('button[type="submit"]');
const cabButton = document.querySelector('#cab-button');
const placesStatus = document.querySelector('#places-status');
const placeFields = ['origin', 'destination'];
const placeIds = new Map();
let applyingExample = false;
let mode = "demo";
for (const name of placeFields) {
  const input = form.elements.namedItem(name);
  const list = document.querySelector('#'+name+'-suggestions');
  let timer;
  let revision = 0;
  let selection;
  input.addEventListener('input', () => {
    clearTimeout(timer);
    const requestId = ++revision;
    const query = input.value.trim();
    placeIds.delete(name);
    list.replaceChildren();
    placesStatus.textContent = '';
    if (selection?.text === query) {
      if (selection.id) placeIds.set(name, selection.id);
      return;
    }
    selection = undefined;
    if (applyingExample || query.length < 3 || query.length > 120) return;
    placesStatus.textContent = 'Finding places…';
    timer = setTimeout(async () => {
      try {
        const response = await fetch('/places', {
          signal:AbortSignal.timeout(15000),method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query})
        });
        const data = await response.json();
        if (requestId !== revision || mode !== 'live') return;
        if (!response.ok) throw new Error(data.error);
        const {places, source} = data;
        placesStatus.textContent = places.length
          ? 'Place suggestions by ' + source
          : 'No matching places. Try a full address or landmark.';
        list.replaceChildren(...places.map(place => {
          const option = document.createElement('button');
          option.type = 'button';
          option.textContent = place.text;
          option.addEventListener('click', () => {
            selection = place;
            input.value = place.text;
            input.focus();
            input.dispatchEvent(new Event('input', {bubbles:true}));
          });
          return option;
        }));
      } catch (error) {
        if (requestId === revision && mode === 'live') placesStatus.textContent = 'Place suggestions are unavailable. You can enter a full address.';
      }
    }, 350);
  });
}
function trip() {
  const data = Object.fromEntries(new FormData(form));
  for (const name of placeFields) data[name+'Id'] = placeIds.get(name);
  return data;
}
function updateLink() {
  const {origin,destination} = trip();
  const maps = document.querySelector('#maps');
  maps.hidden = !(origin.trim() && destination.trim());
  maps.href = 'https://www.google.com/maps/dir/?' +
    new URLSearchParams({api:1,origin:origin+', Pune, India',destination:destination+', Pune, India',travelmode:'transit'});
}
function add(tag, text, parent) {
  const el = document.createElement(tag);
  el.textContent = text;
  parent.append(el);
}
function render(group) {
  if (group.error) { add('p',group.error,results); return; }
  if (!group.routes.length) { add('p','No '+group.mode.toLowerCase()+' route returned.',results); return; }
  group.routes.forEach((route,index) => {
    const card = document.createElement('article');
    add('h2', group.mode + (group.routes.length > 1 ? ' option '+(index+1) : ''),card);
    const metrics = [];
    if (route.duration) metrics.push(Math.round(parseFloat(route.duration)/60)+' min');
    if (route.distanceMeters !== undefined) metrics.push((route.distanceMeters/1000).toFixed(1)+' km');
    add('p',metrics.join(' · '),card);
    if (group.mode === 'Transit') {
      const fare = route.localizedValues?.transitFare?.text;
      add('p',fare ? 'Estimated fare '+fare : 'Fare unavailable',card);
      const details = (route.legs ?? []).flatMap(leg => leg.steps ?? []).map(step => step.transitDetails).filter(Boolean);
      details.forEach(d => {
        const line = d.transitLine ?? {};
        const stops = d.stopDetails ?? {};
        add('p',[line.vehicle?.name?.text,line.nameShort || line.name,stops.departureStop?.name && stops.arrivalStop?.name ?
          stops.departureStop.name+' → '+stops.arrivalStop.name : ''].filter(Boolean).join(' · '),card);
      });
    }
    results.append(card);
  });
}
let tripRevision = 0;
for (const example of document.querySelectorAll('.examples button')) {
  example.addEventListener('click', () => {
    if (cabButton.disabled) return;
    applyingExample = true;
    for (const name of placeFields) {
      const input = form.elements.namedItem(name);
      input.value = example.dataset[name];
      input.dispatchEvent(new Event('input', {bubbles:true}));
    }
    applyingExample = false;
    cabButton.click();
  });
}
form.addEventListener('input', () => {
  tripRevision++;
  status.textContent = '';
  results.replaceChildren();
  updateLink();
});
updateLink();
const demoData = JSON.parse(document.querySelector('#demo-data').textContent);
const demoRoutes = demoData.routes;
const demoPanel = document.querySelector('.demo-panel');
const demoMode = document.querySelector('#demo-mode');
const liveMode = document.querySelector('#live-mode');
const modeSwitch = document.querySelector('.mode-switch');
const demoButtons = demoRoutes.map((route, index) => {
  const option = document.createElement('button');
  option.type = 'button';
  option.textContent = route.title;
  add('small', route.illustrative ? 'Illustrative example' : 'Recorded fares', option);
  option.addEventListener('click', () => showDemo(index));
  document.querySelector('.demo-routes').append(option);
  return option;
});
let activeDemo = 0;
function showDemo(index) {
  activeDemo = index;
  demoButtons.forEach((option, i) => option.setAttribute('aria-pressed', i === index));
  renderFares(demoRoutes[index]);
}
function setMode(next) {
  if (mode === next) return;
  mode = next;
  tripRevision++;
  const live = mode === 'live';
  demoPanel.hidden = live;
  form.hidden = !live;
  demoMode.setAttribute('aria-pressed', !live);
  liveMode.setAttribute('aria-pressed', live);
  status.textContent = '';
  results.replaceChildren();
  if (live) {
    form.elements.namedItem('origin').focus();
  } else {
    showDemo(activeDemo);
  }
}
modeSwitch.hidden = demoData.offline;
demoMode.addEventListener('click', () => setMode('demo'));
liveMode.addEventListener('click', () => setMode('live'));
if (demoData.offline) showDemo(0);
else setMode('live');

cabButton.addEventListener('click', showFares);
async function showFares() {
  if (!form.reportValidity()) return;
  results.classList.add('fare-grid');
  results.replaceChildren();
  cabButton.disabled = button.disabled = true;
  const requestTrip = trip();
  const revision = tripRevision;
  status.textContent = 'Checking Ola and Rapido fares…';
  try {
    const response = await fetch('/cab-fares', {
      signal:AbortSignal.timeout(55000),method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(requestTrip)
    });
    const data = await response.json();
    if (revision !== tripRevision) return;
    if (!response.ok) throw new Error(data.error);
    renderFares(data);
  } catch (error) {
    if (revision !== tripRevision) return;
    status.textContent = error.name === 'TimeoutError'
      ? 'The live lookup took too long. You can still open the recorded examples in Demo mode.'
      : error.message;
  } finally {
    cabButton.disabled = button.disabled = false;
  }
}
function renderFares(data) {
    results.classList.add('fare-grid');
    results.replaceChildren();
    const label = data.illustrative ? "Illustrative fares · " : data.saved
      ? 'Saved demo fares from ' + data.captured + ' · '
      : data.cached ? 'Recent fare estimates · ' : 'Live fare estimates · ';
    status.textContent = label + data.origin+' → '+data.destination;
    for (const provider of ['Ola', 'Rapido']) {
      const card = document.createElement('article');
      card.dataset.provider = provider;
      add('h2', provider, card);
      const fares = data.fares.filter(fare => fare.provider === provider);
      if (!fares.length) {
        add('p',data.unavailable[provider] || 'Unavailable for this trip.',card);
      }
      for (const fare of fares) {
        const category = fare.category.toLowerCase() === fare.name.toLowerCase() ? '' : fare.category;
        const row = document.createElement('div');
        row.className = 'ride';
        const info = document.createElement('div');
        add('span',fare.name,info);
        const details = [category,data.saved && fare.eta ? fare.eta + ' at capture' : fare.eta].filter(Boolean).join(' · ');
        if (details) add('small',details,info);
        row.append(info);
        add('strong',fare.price,row);
        card.append(row);
      }
      results.append(card);
    }
}
form.addEventListener('submit',async event => {
  event.preventDefault();
  if (button.disabled || mode !== 'live') return;
  const revision = tripRevision;
  results.replaceChildren();
  results.classList.remove('fare-grid');
  status.textContent = 'Checking Google Maps routes…';
  cabButton.disabled = button.disabled = true;
  try {
    const response = await fetch('/routes',{signal:AbortSignal.timeout(22000),method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(trip())});
    const data = await response.json();
    if (revision !== tripRevision) return;
    if (!response.ok) throw new Error(data.error);
    data.forEach(render);
    status.textContent = 'Google Maps · Transit fares shown where available';
  } catch (error) {
    if (revision !== tripRevision) return;
    status.textContent = error.name === 'TimeoutError'
      ? 'Transit lookup took too long. You can open the route in Google Maps.'
      : error.message;
  } finally {
    cabButton.disabled = button.disabled = false;
  }
});
</script></html>"""


class RozmoPlaceError(RuntimeError):
    """Rozmo needs a clearer pickup or destination."""


class PlaceServiceUnavailable(RuntimeError):
    """The fare service could not confirm a matched place."""


def place_words(text):
    return re.findall(r"[^\W_]+", text.casefold().replace("&", " and "))


def select_rozmo_place(page, field, address, timeout_error, expect):
    label = "pickup" if field == "cabPickup" else "destination"
    if field == "cabPickup" and place_words(address) == ["pune", "railway", "station"]:
        # Preserve the original app's unqualified station input.
        address = "Pune Railway Station, Sangamvadi, Pune"

    broad_regions = {"pune", "pune division", "pimpri chinchwad", "maharashtra", "india"}
    address_parts = address.split(",")
    # A place title can itself contain commas, so match complete prefixes.
    title_prefixes = {
        tuple(place_words(",".join(address_parts[:count]))): address_parts[count:]
        for count in range(1, len(address_parts) + 1)
    }
    field_input = page.locator(f"#{field}")
    suggestion_list = page.locator(f"#{field}List")
    options = suggestion_list.locator("[role=option]:visible").filter(
        has_not_text="Use your device location"
    )
    no_matches = suggestion_list.get_by_text("No matches.", exact=False)
    queries = (address, address_parts[0].strip()) if len(address_parts) > 1 else (address + ", Pune", address)
    failed_label = None
    failure = None
    for query in (*dict.fromkeys(queries), queries[0]):
        if len(query) < 3:
            break
        # Clear the previous query's suggestions before waiting for new ones.
        field_input.fill("")
        field_input.fill(query)
        try:
            options.or_(no_matches).first.wait_for(timeout=6500)
        except timeout_error as error:
            raise RuntimeError(f"Rozmo did not return suggestions for the {label}.") from error

        matches = []
        for option in options.all():
            title = option.locator(".cab-suggest-title").inner_text().strip()
            location = title_prefixes.get(tuple(place_words(title)))
            if location is None:
                continue
            location_details = [
                set(words) for part in location
                if (words := place_words(part)) and " ".join(words) not in broad_regions
            ]
            parts = option.inner_text().strip().splitlines()
            address_words = set(place_words(" ".join(parts[1:])))
            if failed_label and ", ".join(parts) != failed_label:
                continue
            if "pune" in address_words and all(detail <= address_words for detail in location_details):
                is_area = not location_details and all(
                    " ".join(place_words(part)) in broad_regions
                    for part in " ".join(parts[1:]).split(",")
                )
                matches.append((option, title, ", ".join(parts), is_area))

        area_matches = [match for match in matches if match[3]]
        if len(area_matches) == 1:
            matches = area_matches
        if len(matches) > 1:
            break
        if not matches and query == queries[-1] and not failed_label:
            break
        if matches:
            option, title, full_label, _ = matches[0]
            try:
                with page.expect_response(lambda response: "/guest/places/details/" in response.url,
                                          timeout=8000) as confirmation:
                    option.click()
                status = confirmation.value.status
                if status == 429 or status >= 500:
                    raise PlaceServiceUnavailable(
                        f"Live fares are temporarily unavailable. The fare service could not confirm "
                        f"the {label} (HTTP {status}). Demo mode is still available."
                    )
                # The label changes on mousedown. Rozmo commits the selected place
                # only after its details request resolves and clears is-loading.
                expect(field_input).not_to_have_class(re.compile(r"\bis-loading\b"), timeout=6500)
                expect(field_input).to_have_value(title, timeout=1000)
            except (AssertionError, timeout_error, PlaceServiceUnavailable) as error:
                failed_label, failure = full_label, error
                if isinstance(error, PlaceServiceUnavailable):
                    break
                continue
            return full_label

    if isinstance(failure, PlaceServiceUnavailable):
        raise failure
    if failed_label:
        raise RuntimeError(f"Could not resolve the selected {label}: {failed_label}. Try the full campus or landmark name.") from failure
    raise RozmoPlaceError(
        f"Rozmo could not identify a unique match for the {label} “{address}”. "
        f"Choose a more specific {label} address or landmark in Pune Commute Fare."
    )


FARE_CACHE = OrderedDict()
FARE_CACHE_LOCK = Lock()


def saved_station_fares(origin, destination):
    pickup = place_words(origin)
    station = place_words("Pune Railway Station, Sangamvadi, Pune")
    drop = place_words(destination)
    stop = place_words("Deccan Gymkhana (P.M.P.M.L.)")
    full_stop = stop + place_words("Pulachi Wadi, Deccan Gymkhana, Pune, Maharashtra, India")
    if pickup not in (station, station + ["maharashtra", "india"]) or drop not in (stop, full_stop):
        return None
    snapshot = Path(__file__).with_name("station-demo-fares.json")
    try:
        return {**json.loads(snapshot.read_text(encoding="utf-8")), "saved": True}
    except (OSError, ValueError):
        return None


def fetch_cab_fares(origin, destination, saved=False):
    if saved:
        snapshot = saved_station_fares(origin, destination)
        if snapshot is None:
            raise RozmoPlaceError("No saved demo fares for this exact trip.")
        return snapshot

    key = (origin.casefold(), destination.casefold())
    with FARE_CACHE_LOCK:
        entry = FARE_CACHE.get(key)
        if entry and monotonic() - entry[0] < 30:
            FARE_CACHE.move_to_end(key)
            return {**entry[1], "cached": True}

    data = lookup_fares(origin, destination)
    if data["fares"]:
        with FARE_CACHE_LOCK:
            FARE_CACHE[key] = (monotonic(), data)
            FARE_CACHE.move_to_end(key)
            if len(FARE_CACHE) > 40:
                FARE_CACHE.popitem(last=False)
    return {**data, "cached": False}


def lookup_fares(origin, destination):
    try:
        from playwright.sync_api import Error, TimeoutError as PlaywrightTimeout, expect, sync_playwright
    except ImportError as error:
        raise RuntimeError("Install Playwright and Chromium to enable cab lookup.") from error

    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except Error as error:
            raise RuntimeError(
                "Could not start Playwright Chromium. Run python3 -m playwright install chromium "
                "and check that the app can launch local browser processes."
            ) from error

        try:
            page = browser.new_page()
            page.route("**/*", skip_optional_assets)
            page.set_default_timeout(10000)
            page.goto(ROZMO, wait_until="domcontentloaded", timeout=15000)
            page.locator("#cabPickup").wait_for(state="visible")
        except Error as error:
            raise RuntimeError("Could not load Rozmo’s fare comparison form.") from error

        pickup = select_rozmo_place(page, "cabPickup", origin, PlaywrightTimeout, expect)
        drop = select_rozmo_place(page, "cabDrop", destination, PlaywrightTimeout, expect)
        results = page.locator("#cabResults")
        title = results.locator("#cabResultsTitle")
        submit = page.locator("#cabSubmit")
        try:
            submit.click()
            expect(title).to_have_text(
                re.compile(r"^(Fares for your route|Could not compare fares|Free search limit reached)$"),
                timeout=22000,
            )
            expect(submit).to_be_enabled()
        except (AssertionError, PlaywrightTimeout) as error:
            raise RuntimeError("Rozmo did not return a final result after submitting the trip.") from error

        if title.inner_text().strip() != "Fares for your route":
            reason = results.locator(".cab-empty").inner_text().strip()
            if reason.startswith(("Choose a pickup", "Choose a drop", "Pickup and drop are too close")):
                raise RozmoPlaceError(f"Rozmo rejected the selected trip. {reason}")
            raise RuntimeError(f"Rozmo · {reason}")

        route = results.locator("#cabResultsMeta").inner_text().strip()
        if place_words(route) != place_words(f"{pickup} to {drop}"):
            raise RuntimeError(f"Rozmo returned a different trip: {route}. No fares were used.")

        data = results.evaluate("""results => {
            const providers = new Set(['Ola', 'Rapido']);
            const text = (element, selector) => element.querySelector(selector)?.innerText.trim() ?? '';
            const fares = [];
            for (const row of results.querySelectorAll('.cab-row')) {
                if (!row.getClientRects().length || getComputedStyle(row).visibility !== 'visible') continue;
                const provider = text(row, '.cab-provider').split(' · ')[0];
                const name = text(row, '.cab-ride');
                const price = text(row, '.cab-fare');
                if (!providers.has(provider) || !name || !price) continue;
                const category = text(row.closest('.cab-group'), '.cab-group-title span');
                const eta = text(row, '.cab-eta').split(' · ').find(part => part.endsWith(' min away')) ?? '';
                fares.push({provider, name, category, price, eta});
            }
            const unavailable = {};
            for (const chip of results.querySelectorAll('.cab-chip:not(.is-available)')) {
                const provider = text(chip, 'strong');
                const state = text(chip, ':scope > span');
                if (providers.has(provider) && state) unavailable[provider] = 'Unavailable · ' + state;
            }
            return {fares, unavailable};
        }""")
        return {"origin": pickup, "destination": drop, **data}


def skip_optional_assets(route):
    if route.request.resource_type in {"image", "font", "media"} or "googletagmanager.com" in route.request.url:
        route.abort()
    else:
        route.continue_()


def fetch_rozmo_places(query):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.route("**/*", skip_optional_assets)
        page.goto(ROZMO, wait_until="domcontentloaded", timeout=8000)
        page.locator("#cabDrop").fill(query if "pune" in place_words(query) else query + ", Pune")
        suggestions = page.locator("#cabDropList")
        options = suggestions.get_by_role("option")
        options.or_(suggestions.get_by_text("No matches.", exact=False)).first.wait_for(timeout=5000)
        return [{"text": ", ".join(text.splitlines())} for text in options.all_inner_texts()]


def place_suggestions(query, key):
    if key:
        future = PLACES_POOL.submit(fetch_places, query, key)
        try:
            places = future.result(timeout=2.5)
            if places:
                return {"places": places, "source": "Google Maps"}
        except (HTTPError, URLError, TimeoutError):
            future.cancel()
    return {"places": fetch_rozmo_places(query), "source": "the fare service"}


def fetch_places(query, key):
    request = Request("https://places.googleapis.com/v1/places:autocomplete", json.dumps({
        "input": query,
        "includedRegionCodes": ["in"],
        "locationBias": {"circle": {
            "center": {"latitude": 18.5204, "longitude": 73.8567}, "radius": 30000,
        }},
    }).encode(), {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": key,
        "X-Goog-FieldMask": "suggestions.placePrediction.placeId,suggestions.placePrediction.text.text",
    })
    with urlopen(request, timeout=4) as response:
        suggestions = json.load(response).get("suggestions", [])
    return [
        {"id": prediction["placeId"], "text": prediction["text"]["text"]}
        for item in suggestions
        if (prediction := item.get("placePrediction"))
    ]


def fetch_routes(origin, destination, mode, key, origin_id=None, destination_id=None):
    label = "Transit" if mode == "TRANSIT" else "Driving"
    fields = FIELDS
    payload = {
        "origin": {"placeId": origin_id} if origin_id else {"address": origin + ", Pune, India"},
        "destination": {"placeId": destination_id} if destination_id else {"address": destination + ", Pune, India"},
        "travelMode": mode,
    }
    if mode == "TRANSIT":
        payload["computeAlternativeRoutes"] = True
        fields += ",routes.localizedValues.transitFare,routes.legs.steps.transitDetails"
    # Pass the key over stdin so it does not appear in process arguments or logs.
    headers = f"X-Goog-Api-Key: {key}\nX-Goog-FieldMask: {fields}\n"
    try:
        result = subprocess.run(
            ["curl", "--disable", "--silent", "--show-error", "--connect-timeout", "5",
             "--max-time", "12", "--header", "@-", "--header", "Content-Type: application/json",
             "--data-binary", json.dumps(payload), "--write-out", "\n%{http_code}", BASE],
            input=headers, capture_output=True, text=True, timeout=14,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {"error": f"{label}: Could not reach Google Routes."}
    if result.returncode == 28:
        return {"error": f"{label}: Google Routes timed out."}
    if result.returncode:
        return {"error": f"{label}: Could not reach Google Routes."}
    body, _, status = result.stdout.rpartition("\n")
    try:
        data = json.loads(body)
    except ValueError:
        return {"error": f"{label}: Google Routes returned an invalid response (HTTP {status})."}
    if status == "200":
        return {"mode": label, "routes": data.get("routes", [])}

    error = data.get("error", {})
    reasons = {detail.get("reason") for detail in error.get("details", [])}
    hints = {
        "API_KEY_INVALID": "Google rejected the API key as invalid. Use an active key from Google Cloud.",
        "API_KEY_SERVICE_BLOCKED": "This key does not allow the Routes API. Allow Routes API in the key’s API restrictions.",
        "API_KEY_HTTP_REFERRER_BLOCKED": "This key is restricted to websites. The PuneFare server needs a key that permits server requests.",
        "API_KEY_IP_ADDRESS_BLOCKED": "The API key does not allow requests from this server’s IP address.",
        "SERVICE_DISABLED": "Enable the Routes API in the Google Cloud project that owns this key.",
        "BILLING_DISABLED": "Enable billing in the Google Cloud project that owns this key.",
    }
    hint = next((message for reason, message in hints.items() if reason in reasons), None)
    if not hint:
        fields = [violation.get("field", "") for detail in error.get("details", [])
                  for violation in detail.get("fieldViolations", [])]
        fields = [field for field in fields if re.fullmatch(r"[A-Za-z0-9_.\[\]]{1,80}", field)]
        hint = "Google rejected request fields " + ", ".join(fields) + "." if fields else "Google rejected this route request."
    return {"error": f"{label}: {hint} (HTTP {status})"}


def demo_routes():
    folder = Path(__file__).parent
    station = json.loads((folder / "station-demo-fares.json").read_text(encoding="utf-8"))
    extra = json.loads((folder / "demo-routes.json").read_text(encoding="utf-8"))
    return [{**station, "title": "Railway Station → Deccan", "saved": True}, *extra]


def render_page(offline=False):
    data = json.dumps({"offline": offline, "routes": demo_routes()}, ensure_ascii=False)
    return PAGE.replace("__DEMO_DATA__", data.replace("<", r"<"))


def public_map_json(url):
    result = subprocess.run(
        ["curl", "--disable", "--silent", "--fail", "--max-time", "8", url],
        capture_output=True, text=True, check=True, timeout=10,
    )
    return json.loads(result.stdout)


def search_pune_places(query):
    params = urlencode({"q": query, "bbox": "73.5,18.2,74.2,18.9", "limit": 6})
    data = public_map_json("https://photon.komoot.io/api/?" + params)
    places = []
    for feature in data.get("features", []):
        props = feature["properties"]
        name = props.get("name") or props.get("street")
        if name:
            parts = dict.fromkeys(part for part in (name, props.get("district"), props.get("city"), props.get("state")) if part)
            places.append({"label": ", ".join(parts), "coordinates": feature["geometry"]["coordinates"]})
    return places


def public_driving_route(coordinates):
    lon, lat = coordinates
    # Campus coordinates from its OpenStreetMap feature, via Photon.
    url = f"https://router.project-osrm.org/route/v1/driving/73.7180188,18.6613457;{lon},{lat}?overview=false"
    data = public_map_json(url)
    route = data["routes"][0]
    return {"distanceMeters": route["distance"], "durationSeconds": route["duration"]}


class Handler(BaseHTTPRequestHandler):
    def send(self, status, content_type, content):
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def reply(self, status, data):
        self.send(status, "application/json", json.dumps(data).encode())

    def do_GET(self):
        if self.path == "/":
            path = Path(__file__).with_name("PuneFare Predictor.html")
            try:
                content = path.read_bytes()
            except OSError:
                self.reply(503, {"error": "The predictor file is missing. Run python3 build_predictor.py to generate it."})
                return
            self.send(200, "text/html", content)
        elif self.path == "/live":
            self.send(200, "text/html", render_page().encode())
        else:
            self.reply(404, {"error": "Page unavailable."})

    def do_POST(self):
        if self.path not in ("/routes", "/places", "/cab-fares", "/search-places", "/search-drive", "/maps-key"):
            self.reply(404, {"error": "Page unavailable."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                raise ValueError()
            data = json.loads(self.rfile.read(size))
            if self.path == "/maps-key":
                port = self.server.server_port
                allowed = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
                if (self.headers.get("Origin") not in allowed
                        or self.headers.get_content_type() != "application/json"):
                    self.reply(403, {"error": "Open the local PuneFare page to enter a Google Maps key."})
                    return
                key = data["key"].strip()
                if not re.fullmatch(r"[A-Za-z0-9_-]{20,200}", key):
                    self.reply(400, {"error": "Paste the API key as plain text."})
                    return
                self.server.maps_key = key
                self.reply(200, {"configured": True})
                return
            if self.path == "/search-drive":
                lon, lat = data["coordinates"]
                if not all(type(value) in (int, float) for value in (lon, lat)) or not (73.5 <= lon <= 74.2 and 18.2 <= lat <= 18.9):
                    raise ValueError()
            elif self.path in ("/places", "/search-places"):
                query = data["query"].strip()
                if not 3 <= len(query) <= 120:
                    raise ValueError()
            else:
                origin, destination = (data[name].strip() for name in ("origin", "destination"))
                ids = [data.get(name) for name in ("originId", "destinationId")]
                if not all(0 < len(point) <= 300 for point in (origin, destination)):
                    raise ValueError()
                if any(value is not None and (not isinstance(value, str) or not 0 < len(value) <= 256) for value in ids):
                    raise ValueError()
        except (ValueError, KeyError, TypeError, AttributeError):
            self.reply(400, {"error": "Enter a valid pickup and destination."})
            return
        if self.path in ("/search-places", "/search-drive"):
            try:
                result = search_pune_places(query) if self.path == "/search-places" else public_driving_route((lon, lat))
                self.reply(200, result)
            except (OSError, ValueError, KeyError, IndexError, TypeError, subprocess.SubprocessError):
                self.reply(502, {"error": "Public map data is unavailable for this request. Try again or use a nearby landmark."})
            return
        if self.path == "/cab-fares":
            try:
                self.reply(200, fetch_cab_fares(origin, destination, data.get("saved") is True))
            except RozmoPlaceError as error:
                self.reply(422, {"error": re.sub(r"rozmo", "the fare service", str(error), flags=re.I)})
            except RuntimeError as error:
                self.reply(502, {"error": re.sub(r"rozmo", "the fare service", str(error), flags=re.I)})
            except Exception:
                self.reply(502, {"error": "The fare lookup could not finish. Try again."})
            return
        key = getattr(self.server, "maps_key", "") or os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()
        if self.path == "/places":
            try:
                self.reply(200, place_suggestions(query, key))
            except Exception:
                self.reply(502, {"error": "Place suggestions are unavailable. Enter a full address or landmark."})
            return
        if not key:
            self.reply(503, {"error": "Add your Google Maps API key to load route estimates.", "code": "MAPS_KEY_REQUIRED"})
            return
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(fetch_routes, origin, destination, mode, key, *ids) for mode in ("TRANSIT", "DRIVE")]
            self.reply(200, [job.result() for job in jobs])


if __name__ == "__main__":
    port = int(os.getenv("PUNE_FARE_PORT", "8766"))
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError as error:
        raise SystemExit(f"Could not start PuneFare on port {port}: {error.strerror}. Open PuneFare.html for the offline demo.")
    with server:
        print(f"Open http://127.0.0.1:{port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
