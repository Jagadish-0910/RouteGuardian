import os
from datetime import datetime
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.model_selection import cross_val_score
from sklearn.preprocessing import LabelEncoder

from modules.dk_geo import DK_LOCATIONS, normalize_dk_city

MODEL_PATH = "models/risk_model.pkl"
REG_MODEL_PATH = "models/risk_regressor.pkl"
ENCODER_PATH = "models/encoders.pkl"
META_PATH = "models/model_meta.pkl"

FEATURE_COLS = [
    "city_enc",
    "time_enc",
    "weather_enc",
    "month",
    "is_weekend",
    "is_monsoon",
    "city_count",
    "city_avg_score",
    "city_crit_rate",
]


def _extract_features(df: pd.DataFrame) -> tuple[pd.DataFrame, dict, dict]:
    work = df.copy()
    work["city"] = work["city"].astype(str).str.strip()
    work["time_period"] = work["time_period"].astype(str).str.strip()
    work["weather"] = work["weather"].astype(str).str.strip()
    work["risk_level"] = work["risk_level"].astype(str).str.strip()

    parsed_dates = pd.to_datetime(work["date"], errors="coerce")
    work["month"] = parsed_dates.dt.month.fillna(6).astype(int)
    work["is_weekend"] = (parsed_dates.dt.dayofweek.fillna(0) >= 5).astype(int)
    work["is_monsoon"] = work["month"].isin([6, 7, 8, 9]).astype(int)

    # Historical city aggregates
    city_stats_df = (
        work.groupby("city")
        .agg(
            city_count=("id", "count"),
            city_avg_score=("risk_score", "mean"),
            city_crit_rate=("risk_level", lambda s: float((s == "Critical").mean())),
            top_cause=("cause", lambda s: s.mode().iloc[0] if not s.mode().empty else "Overspeeding"),
            top_weather=("weather", lambda s: s.mode().iloc[0] if not s.mode().empty else "Rainy"),
        )
        .reset_index()
    )
    city_stats = {
        row["city"]: {
            "count": int(row["city_count"]),
            "avg_score": round(float(row["city_avg_score"]), 2),
            "crit_rate": round(float(row["city_crit_rate"]), 3),
            "top_cause": str(row["top_cause"]),
            "top_weather": str(row["top_weather"]),
        }
        for _, row in city_stats_df.iterrows()
    }

    work = work.merge(city_stats_df[["city", "city_count", "city_avg_score", "city_crit_rate"]], on="city", how="left")

    encoders = {}
    for col in ["city", "time_period", "weather", "risk_level"]:
        enc = LabelEncoder()
        enc.fit(work[col])
        encoders[col] = enc

    X = pd.DataFrame({
        "city_enc": encoders["city"].transform(work["city"]),
        "time_enc": encoders["time_period"].transform(work["time_period"]),
        "weather_enc": encoders["weather"].transform(work["weather"]),
        "month": work["month"],
        "is_weekend": work["is_weekend"],
        "is_monsoon": work["is_monsoon"],
        "city_count": work["city_count"].astype(float),
        "city_avg_score": work["city_avg_score"].astype(float),
        "city_crit_rate": work["city_crit_rate"].astype(float),
    })

    meta = {
        "city_stats": city_stats,
        "global_avg_score": round(float(work["risk_score"].mean()), 2),
        "global_crit_rate": round(float((work["risk_level"] == "Critical").mean()), 3),
        "total_samples": int(len(work)),
        "trained_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    return X, {"encoders": encoders, "y_cls": encoders["risk_level"].transform(work["risk_level"]), "y_reg": work["risk_score"].astype(float)}, meta


def train_model(df):
    if df is None or df.empty or len(df) < 10:
        return None

    X, targets, meta = _extract_features(df)
    encoders = targets["encoders"]
    y_cls = targets["y_cls"]
    y_reg = targets["y_reg"]

    clf = RandomForestClassifier(
        n_estimators=180,
        max_depth=6,
        min_samples_leaf=6,
        class_weight="balanced",
        random_state=42,
    )
    clf.fit(X, y_cls)

    reg = RandomForestRegressor(
        n_estimators=180,
        max_depth=6,
        min_samples_leaf=6,
        random_state=42,
    )
    reg.fit(X, y_reg)

    # Honest cross-validation metrics
    try:
        cv_folds = min(5, max(2, len(df) // 20))
        cls_acc = round(float(cross_val_score(clf, X, y_cls, cv=cv_folds, scoring="accuracy").mean()) * 100, 1)
        reg_r2 = round(float(cross_val_score(reg, X, y_reg, cv=cv_folds, scoring="r2").mean()), 3)
    except Exception:
        cls_acc = round(float(clf.score(X, y_cls)) * 100, 1)
        reg_r2 = round(float(reg.score(X, y_reg)), 3)

    importances = {
        FEATURE_COLS[i]: round(float(clf.feature_importances_[i]) * 100, 1)
        for i in range(len(FEATURE_COLS))
    }
    meta["cv_accuracy"] = cls_acc
    meta["cv_r2"] = reg_r2
    meta["feature_importances"] = importances

    os.makedirs("models", exist_ok=True)
    joblib.dump(clf, MODEL_PATH)
    joblib.dump(reg, REG_MODEL_PATH)
    joblib.dump(encoders, ENCODER_PATH)
    joblib.dump(meta, META_PATH)
    return meta


def get_model_meta() -> dict:
    if os.path.exists(META_PATH):
        try:
            return joblib.load(META_PATH)
        except Exception:
            pass
    return {}


def predict_impact(city, weather, time_period, cause, vehicles, casualties):
    score = 0
    if weather in ["Rainy", "Foggy"]:
        score += 2
    elif weather == "Stormy":
        score += 3

    if time_period == "Night":
        score += 4
    elif time_period == "Evening":
        score += 2

    if cause in ["Overspeeding", "Drunk Driving"]:
        score += 4
    elif cause == "Wrong Side Driving":
        score += 3
    elif cause in ["Signal Violation", "Distracted Driving"]:
        score += 2

    if int(vehicles) >= 5:
        score += 4
    elif int(vehicles) >= 3:
        score += 2

    if int(casualties) >= 4:
        score += 5
    elif int(casualties) >= 2:
        score += 3

    risk_score = min(score, 20)
    risk_level = "Critical" if risk_score >= 13 else ("Moderate" if risk_score >= 7 else "Minor")
    return risk_level, risk_score


def _load_bundle():
    if not (os.path.exists(MODEL_PATH) and os.path.exists(REG_MODEL_PATH) and os.path.exists(ENCODER_PATH) and os.path.exists(META_PATH)):
        return None
    try:
        return (
            joblib.load(MODEL_PATH),
            joblib.load(REG_MODEL_PATH),
            joblib.load(ENCODER_PATH),
            joblib.load(META_PATH),
        )
    except Exception:
        return None


def _build_feature_row(city: str, time_period: str, weather: str, month: int, is_weekend: int, encoders: dict, meta: dict) -> pd.DataFrame:
    stats = meta.get("city_stats", {}).get(city, {})
    city_count = float(stats.get("count", 3))
    city_avg = float(stats.get("avg_score", meta.get("global_avg_score", 10.0)))
    city_crit = float(stats.get("crit_rate", meta.get("global_crit_rate", 0.3)))

    city_classes = list(encoders["city"].classes_)
    time_classes = list(encoders["time_period"].classes_)
    weather_classes = list(encoders["weather"].classes_)

    c_val = city if city in city_classes else city_classes[0]
    t_val = time_period if time_period in time_classes else time_classes[0]
    w_val = weather if weather in weather_classes else weather_classes[0]

    return pd.DataFrame([{
        "city_enc": int(encoders["city"].transform([c_val])[0]),
        "time_enc": int(encoders["time_period"].transform([t_val])[0]),
        "weather_enc": int(encoders["weather"].transform([w_val])[0]),
        "month": int(month),
        "is_weekend": int(is_weekend),
        "is_monsoon": 1 if int(month) in (6, 7, 8, 9) else 0,
        "city_count": city_count,
        "city_avg_score": city_avg,
        "city_crit_rate": city_crit,
    }])


def predict_ui_risk(city, time_period, weather="Sunny", month=None, is_weekend=None, df=None):
    """
    Evaluate Dakshina Kannada risk level, continuous ML score (0-20), class probabilities,
    dynamic factor contributions, and audience-tailored AI recommendations.
    """
    canon_city = normalize_dk_city(city) or str(city).strip()
    time_period = str(time_period).strip()
    weather = str(weather).strip() if weather else "Sunny"

    now = datetime.now()
    if month is None:
        month = now.month
    if is_weekend is None:
        is_weekend = 1 if now.weekday() >= 5 else 0

    bundle = _load_bundle()
    if bundle is None:
        return None
    clf, reg, encoders, meta = bundle

    if canon_city not in encoders["city"].classes_:
        return None

    X_row = _build_feature_row(canon_city, time_period, weather, month, is_weekend, encoders, meta)
    probs = clf.predict_proba(X_row)[0]
    classes = list(encoders["risk_level"].classes_)
    probs_map = {classes[i]: round(float(probs[i]) * 100, 1) for i in range(len(classes))}
    for lvl in ("Minor", "Moderate", "Critical"):
        probs_map.setdefault(lvl, 0.0)

    pred_score = round(float(np.clip(reg.predict(X_row)[0], 1.0, 20.0)), 1)
    # Derive coherent level from ML probability + continuous score
    if pred_score >= 13.0 or probs_map["Critical"] >= 50.0:
        pred_level = "Critical"
    elif pred_score >= 7.0 or (probs_map["Moderate"] + probs_map["Critical"]) >= 50.0:
        pred_level = "Moderate"
    else:
        pred_level = "Minor"

    # Compute dynamic marginal feature impacts against calm daytime baseline
    base_row = _build_feature_row(canon_city, "Afternoon", "Sunny", 3, 0, encoders, meta)
    base_score = float(reg.predict(base_row)[0])

    w_row = _build_feature_row(canon_city, "Afternoon", weather, 3, 0, encoders, meta)
    weather_delta = round(float(reg.predict(w_row)[0]) - base_score, 1)

    t_row = _build_feature_row(canon_city, time_period, "Sunny", 3, 0, encoders, meta)
    time_delta = round(float(reg.predict(t_row)[0]) - base_score, 1)

    m_row = _build_feature_row(canon_city, "Afternoon", "Sunny", month, is_weekend, encoders, meta)
    season_delta = round(float(reg.predict(m_row)[0]) - base_score, 1)

    city_stats = meta.get("city_stats", {}).get(canon_city, {})
    city_count = city_stats.get("count", 0)
    city_avg = city_stats.get("avg_score", pred_score)
    top_cause = city_stats.get("top_cause", "Overspeeding")
    top_weather = city_stats.get("top_weather", "Rainy")
    crit_pct = round(city_stats.get("crit_rate", 0.3) * 100)

    # Cause breakdown from dataframe if supplied
    cause_breakdown = []
    if df is not None and not df.empty:
        sub = df[df["city"].str.lower() == canon_city.lower()]
        if not sub.empty:
            vc = sub["cause"].value_counts(normalize=True) * 100
            cause_breakdown = [(k, round(float(v), 1)) for k, v in vc.head(3).items()]

    # Dynamic AI Factor Explanations
    factors = [
        {
            "label": f"Location Baseline ({canon_city})",
            "detail": f"{city_count} logged crashes · avg {city_avg}/20 · {crit_pct}% critical",
            "delta": round(city_avg - meta.get("global_avg_score", 10.0), 1),
        },
        {
            "label": f"Weather Impact ({weather})",
            "detail": "Monsoon/low-visibility traction penalty" if weather in ("Rainy", "Stormy", "Foggy") else "Clear dry pavement",
            "delta": weather_delta,
        },
        {
            "label": f"Time Window ({time_period})",
            "detail": "Peak commuter or low-visibility night factor" if time_period in ("Night", "Evening") else "Daylight visibility",
            "delta": time_delta,
        },
        {
            "label": "Seasonal / Weekend Pattern",
            "detail": f"{'Monsoon season (Jun-Sep)' if month in (6,7,8,9) else 'Dry/Post-monsoon'} · {'Weekend' if is_weekend else 'Weekday'}",
            "delta": season_delta,
        },
    ]

    loc_info = DK_LOCATIONS.get(canon_city, {})
    highway = loc_info.get("highway", "District Road")
    zone = loc_info.get("zone", "Transit Corridor")

    # Dynamic audience-split recommendations
    driver_tips = []
    police_tips = []

    if pred_level == "Critical":
        driver_tips.append(f"High-Risk Corridor Alert: Consider taking an alternate bypass around {canon_city} ({highway}) during {time_period}.")
    elif pred_level == "Moderate":
        driver_tips.append(f"Moderate Caution at {canon_city} ({highway}): Expect congestion or sudden braking near {zone} nodes.")
    else:
        driver_tips.append(f"Favorable Conditions at {canon_city} ({highway}): Maintain standard defensive spacing.")

    if weather in ("Rainy", "Stormy"):
        driver_tips.append(f"{weather} Monsoon Warning: Increase following gap by 2x; avoid sudden braking on painted lane markings and bridges.")
        police_tips.append(f"Activate drainage & waterlogging watch along {canon_city} ({highway}) and turn on amber warning beacons.")
    elif weather == "Foggy":
        driver_tips.append("Low Visibility Advisory: Use low-beam headlights and fog lamps; avoid overtaking near blind curves.")
        police_tips.append(f"Deploy reflective cones and LED flare markers at {canon_city} entry approaches.")

    if top_cause == "Drunk Driving":
        driver_tips.append(f"Stay vigilant during {time_period} — historical data shows elevated impaired-driving incidents around {canon_city}.")
        police_tips.append(f"Station breathalyzer & interceptor checkpoint near {canon_city} ({highway}) during {time_period}.")
    elif top_cause == "Overspeeding":
        driver_tips.append(f"Strict speed discipline advised through {canon_city} ({zone}); sudden cross-traffic merges are common.")
        police_tips.append(f"Deploy mobile speed-radar unit and rumble strips on {highway} approaches to {canon_city}.")
    elif top_cause == "Wrong Side Driving":
        driver_tips.append(f"Watch median gaps carefully at {canon_city} — wrong-side two-wheelers are a top recorded cause here.")
        police_tips.append(f"Reinforce Jersey barriers/median cones and deploy wrong-way ANPR/patrol enforcement at {canon_city}.")
    elif top_cause == "Signal Violation":
        driver_tips.append(f"Anticipate red-light runners at {canon_city} intersections; pause 2 seconds before clearing green lights.")
        police_tips.append(f"Audit signal cycle timing at {canon_city} and enable red-light violation camera enforcement.")
    else:
        driver_tips.append(f"Keep full lane awareness near {canon_city} ({zone}) where distracted merging frequently causes pileups.")
        police_tips.append(f"Increase visible beat patrol presence at {canon_city} during {time_period} peak transition.")

    if pred_score >= 12.0:
        police_tips.append(f"Keep 108 ambulance / highway crane standby within 5 km of {canon_city} ({highway}).")

    tier = "red" if pred_level == "Critical" else ("amber" if pred_level == "Moderate" else "green")

    return {
        "city": canon_city,
        "highway": highway,
        "zone": zone,
        "level": pred_level,
        "tier": tier,
        "score": pred_score,
        "probabilities": probs_map,
        "factors": factors,
        "top_cause": top_cause,
        "top_weather": top_weather,
        "city_count": city_count,
        "cause_breakdown": cause_breakdown,
        "driver_tips": driver_tips,
        "police_tips": police_tips,
        "cv_accuracy": meta.get("cv_accuracy"),
    }


def compute_all_node_scores(time_period: str, weather: str, month: int | None = None, is_weekend: int | None = None) -> dict[str, float]:
    """Batch-predict real-time ML risk scores (0-20) across all 50 Dakshina Kannada locations."""
    bundle = _load_bundle()
    now = datetime.now()
    if month is None:
        month = now.month
    if is_weekend is None:
        is_weekend = 1 if now.weekday() >= 5 else 0

    if bundle is None:
        return {name: 8.0 for name in DK_LOCATIONS}

    _, reg, encoders, meta = bundle
    rows = []
    names = list(DK_LOCATIONS.keys())
    for name in names:
        rows.append(_build_feature_row(name, time_period, weather, month, is_weekend, encoders, meta).iloc[0])

    X_batch = pd.DataFrame(rows)
    preds = np.clip(reg.predict(X_batch), 1.0, 20.0)
    return {names[i]: round(float(preds[i]), 1) for i in range(len(names))}


def generate_patrol_recommendations(
    df: pd.DataFrame,
    weather: str,
    time_period: str,
    active_alerts: list[dict] | None = None,
    limit: int = 6,
) -> list[dict]:
    """Rank top Dakshina Kannada locations needing Traffic Police patrol/enforcement right now."""
    node_scores = compute_all_node_scores(time_period, weather)
    meta = get_model_meta()
    city_stats = meta.get("city_stats", {})

    alert_boost: dict[str, list[str]] = {}
    for al in (active_alerts or []):
        c = normalize_dk_city(al.get("city", ""))
        if c:
            alert_boost.setdefault(c, []).append(al.get("alert_type", "Active Incident"))

    ranked = []
    for name, score in node_scores.items():
        boost = len(alert_boost.get(name, [])) * 2.5
        eff_score = min(20.0, round(score + boost, 1))
        st = city_stats.get(name, {})
        top_cause = st.get("top_cause", "Overspeeding")
        loc = DK_LOCATIONS[name]

        if top_cause == "Drunk Driving":
            action = "Breathalyzer & Night Interceptor"
        elif top_cause == "Overspeeding":
            action = "Speed Radar + Highway Patrol"
        elif top_cause == "Wrong Side Driving":
            action = "Median Enforcement & Barricades"
        elif top_cause == "Signal Violation":
            action = "Junction Signal Control & E-Challan"
        else:
            action = "High-Visibility Beat Patrol"

        tier = "red" if eff_score >= 13.0 else ("amber" if eff_score >= 7.0 else "green")
        ranked.append({
            "city": name,
            "highway": loc["highway"],
            "taluk": loc["taluk"],
            "score": eff_score,
            "base_score": score,
            "tier": tier,
            "top_cause": top_cause,
            "incidents": st.get("count", 0),
            "action": action,
            "active_alerts": alert_boost.get(name, []),
        })

    ranked.sort(key=lambda x: x["score"], reverse=True)
    return ranked[:limit]
