# RouteGuardian

An AI-powered road safety analytics, crash risk prediction, live hazard advisory, and multi-objective safe route planning web application built for **Dakshina Kannada** highways and transit corridors.

## Key Features

- **Role-Based Modes (Commuter & Traffic Control):** Commuters access the interactive Safe Route Map and live hazard reporting; Traffic Control operators manage incident logs, alert resolution, model retraining, and patrol dispatch queues (`/switch-mode/<mode>`).
- **Dakshina Kannada Safe Route Planner (`modules/dk_geo.py`):** Graph-based multi-objective route computation across 50 verified junctions (NH-66, NH-75, NH-169, NH-73, SH-67, etc.) factoring in ML risk scores, weather, time of day, vehicle type, and active hazard alerts.
- **ML Risk Prediction (`modules/prediction.py`):** Dual `RandomForestClassifier` (Minor / Moderate / Critical) and `RandomForestRegressor` (0–20 continuous risk score) trained on location history, weather, time period, monsoon seasonality, and weekend patterns, with cross-validation metrics and marginal factor explanations.
- **Traffic Control Analytics & Patrol Recommendations:** Filterable accident database (`database/accident.db`), Excel bulk import (`modules/import_data.py`), hotspot/cause/temporal charts, and ranked enforcement/patrol dispatch recommendations.
- **Live Hazard Advisories:** Real-time road incident reporting (accidents, waterlogging, congestion, landslides, roadblocks) that dynamically updates route penalties and map risk tiers.

## Tech Stack

- **Backend:** Python, Flask (`3.1.3`), SQLite, Werkzeug security
- **ML & Data:** scikit-learn (`1.9.0`), pandas (`3.0.3`), NumPy (`2.4.6`), joblib (`1.5.3`), openpyxl (`3.1.5`)
- **Frontend:** Jinja2 templates, HTML/CSS/JavaScript

## Local Setup

1. Clone the repository and create a virtual environment:
   ```bash
   python -m venv .venv
   # Windows
   .venv\Scripts\activate
   # macOS / Linux
   source .venv/bin/activate
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Run the application:
   ```bash
   python app.py
   ```
4. Open `http://127.0.0.1:5000` in your browser.
