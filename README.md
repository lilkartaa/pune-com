# PuneFare Trend Predictor

PuneFare compares simulated Ola, Rapido, and Uber fares from Symbiosis Skills and Professional University, Kiwale, to 20 destinations. Choose a destination, optionally enter the quotes you see in each ride app, and click **Run forecast**. The app predicts whether the selected provider’s fare may fall, stay flat, or rise over the next 10 or 15 minutes. Each entered quote becomes that provider’s starting fare. The app compares it with synthetic future observations and updates the trend probabilities and advice. Blank quote fields use the simulated starting fare. Quotes above the simulation cap prompt a recheck before booking.

## Demo on another Mac

1. On [GitHub](https://github.com/lilkartaa/pune-com), select **Code → Download ZIP** and unzip it. If you prefer Terminal, run `git clone https://github.com/lilkartaa/pune-com.git`.
2. Open the extracted folder and double-click **PuneFare Predictor.html**. Open it in Chrome or Safari if Finder asks.
3. Choose a destination and click **Run forecast**. To demonstrate an evening scenario, open **Adjust forecast**, pick a weekday at **8:55 PM IST** and a **15-minute** horizon, then select **Ola** and **Baner**.

The standalone demo runs offline and requires no Python, installs, or API key. Google driving and transit estimates require the local server and a working Google Maps key. The prediction uses synthetic data.

## Search beyond the known routes

Start the local server and select **Search a route**. Enter a Pune-area destination or landmark, select the matching place, and click **Estimate route and fares**. The pickup stays at the Kiwale campus. Photon finds destinations and OSRM calculates road distance and typical driving time using OpenStreetMap. This mode needs internet access and uses public endpoints without an API key. Fare estimates use the project’s base fare and per-kilometre assumptions. Choose **Choose a known route** to use the trend predictor.

## Run the local server

Open Terminal and change into the project folder. If you cloned it into the current directory, run:

```zsh
cd pune-com
python3 --version
python3 pune_transit.py
```

For a ZIP download, drag the extracted folder from Finder into Terminal after typing `cd `, then press Enter and run the two Python commands. Install [Python 3](https://www.python.org/downloads/macos/) if the version check fails.

Keep Terminal open and visit [http://127.0.0.1:8766/](http://127.0.0.1:8766/). If that port is busy, run `PUNE_FARE_PORT=8767 python3 pune_transit.py` and open [port 8767](http://127.0.0.1:8767/).

### Optional Google Maps route estimates

Use a valid key from a Google Cloud project with the **Routes API** and billing enabled.

1. Open the local app and click **Run forecast** for a known route.
2. In **Google Maps route estimates**, open **Add or update Google Maps API key**.
3. Paste the key into the masked field and click **Save key and load route**.

The key stays in server memory until the server stops. You can also set `GOOGLE_MAPS_API_KEY` in the server’s terminal environment. The app displays driving and transit distance and travel time in separate cards. The transit fare appears when Google provides one.

## Dataset and development

The compressed JSON Lines dataset contains **483,840 synthetic observations** across 20 routes, three providers, and four simulated weeks. It uses five-minute intervals, 10- and 15-minute trend labels, and a chronological 70/15/15 split. The browser classifier uses training observations for the selected route, provider, day type, and time slot. Fares, distances, and prediction accuracy have no real-world validation.

- Run `python3 build_predictor.py` to regenerate the dataset and standalone predictor. The generator uses the Python standard library.
- The earlier live comparison is available at [http://127.0.0.1:8766/live](http://127.0.0.1:8766/live). It uses separately installed Playwright and Chromium and depends on external fare services. The offline predictor and local server’s predictor page work independently of that feature.
