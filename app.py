import os
import sqlite3
from flask import Flask, flash, jsonify, redirect, render_template, request, session, url_for

from modules.database import (
    DB_PATH,
    create_live_alert,
    create_tables,
    delete_record,
    get_all_accidents,
    get_live_alerts,
    insert_accident,
    register_user,
    reopen_live_alert,
    resolve_live_alert,
    validate_user,
)
from modules.dk_geo import (
    DK_BOUNDS,
    DK_LOCATIONS,
    DK_ROAD_SEGMENTS,
    compute_dk_routes,
    get_all_dk_cities,
    get_city_coords,
    get_realtime_dk_context,
    normalize_dk_city,
)
from modules.import_data import import_excel_to_sqlite
from modules.prediction import (
    compute_all_node_scores,
    generate_patrol_recommendations,
    get_model_meta,
    predict_impact,
    predict_ui_risk,
    train_model,
)

app = Flask(__name__)
app.secret_key = os.environ.get(
    "ROUTEGUARDIAN_SECRET",
    "routeguardian_dk_secure_command_key_2026",
)

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

create_tables()
if not os.path.exists("models/risk_regressor.pkl") or not os.path.exists("models/model_meta.pkl"):
    train_model(get_all_accidents())


def _home_endpoint():
    mode = session.get("view_mode") or session.get("role", "commuter")
    return "route_guardian" if mode == "commuter" else "dashboard"


@app.context_processor
def inject_live_context():
    if "user" not in session:
        return {"live_ctx": None, "active_alert_count": 0, "view_mode": "commuter", "dk_cities": []}
    ctx = get_realtime_dk_context()
    active_alerts = get_live_alerts(active_only=True)
    return {
        "live_ctx": ctx,
        "active_alert_count": len(active_alerts),
        "view_mode": session.get("view_mode", session.get("role", "commuter")),
        "dk_cities": get_all_dk_cities(),
    }


@app.route("/", methods=["GET", "POST"])
def login():
    if "user" in session:
        return redirect(url_for(_home_endpoint()))
    if request.method == "POST":
        user = validate_user(request.form["username"].strip(), request.form["password"])
        if user:
            session["user"] = user["username"]
            session["role"] = user["role"]
            session["view_mode"] = user["role"]
            return redirect(url_for(_home_endpoint()))
        flash("Invalid username or password. Please verify your credentials.", "error")
    return render_template("login.html")


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        role = request.form.get("role", "commuter").strip()
        if len(username) < 3:
            flash("Username must be at least 3 characters long.", "error")
            return render_template("signup.html")
        try:
            register_user(username, password, role=role)
            flash("Account created successfully. Please log in to continue.", "success")
            return redirect(url_for("login"))
        except Exception:
            flash("Username already exists. Please choose another username.", "error")
    return render_template("signup.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/switch-mode/<mode>")
def switch_mode(mode):
    if "user" not in session:
        return redirect(url_for("login"))
    if mode in ("commuter", "traffic_control"):
        session["view_mode"] = mode
        return redirect(url_for("route_guardian" if mode == "commuter" else "dashboard"))
    return redirect(url_for(_home_endpoint()))


@app.route("/route-guardian")
def route_guardian():
    if "user" not in session:
        return redirect(url_for("login"))
    ctx = get_realtime_dk_context()
    active_alerts = get_live_alerts(active_only=True)
    node_scores = compute_all_node_scores(ctx["time_period"], ctx["weather"], ctx["month"], ctx["is_weekend"])
    # Apply active alert boosts to map markers
    alert_boost = {}
    for al in active_alerts:
        c = normalize_dk_city(al["city"])
        if c:
            alert_boost[c] = alert_boost.get(c, 0.0) + (5.0 if al["severity"] == "Critical" else 2.5)

    nodes_payload = []
    for name, info in DK_LOCATIONS.items():
        eff = min(20.0, round(node_scores.get(name, 8.0) + alert_boost.get(name, 0.0), 1))
        tier = "red" if eff >= 13.0 else ("amber" if eff >= 7.0 else "green")
        nodes_payload.append({
            "name": name,
            "lat": info["lat"],
            "lon": info["lon"],
            "taluk": info["taluk"],
            "highway": info["highway"],
            "zone": info["zone"],
            "score": eff,
            "tier": tier,
        })

    edges_payload = [
        {
            "from": a,
            "to": b,
            "coords": [[DK_LOCATIONS[a]["lat"], DK_LOCATIONS[a]["lon"]], [DK_LOCATIONS[b]["lat"], DK_LOCATIONS[b]["lon"]]],
            "highway": hw,
            "road_type": rt,
        }
        for a, b, rt, _, hw in DK_ROAD_SEGMENTS
    ]

    return render_template(
        "route_guardian.html",
        dk_bounds=DK_BOUNDS,
        nodes_payload=nodes_payload,
        edges_payload=edges_payload,
        active_alerts=active_alerts,
        ctx=ctx,
    )


@app.route("/api/live-context")
def api_live_context():
    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    ctx = get_realtime_dk_context()
    alerts = get_live_alerts(active_only=True)
    return jsonify({"context": ctx, "active_alerts": alerts})


@app.route("/api/route-plan", methods=["POST"])
def api_route_plan():
    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    data = request.get_json(silent=True) or {}
    ctx = get_realtime_dk_context()

    origin = data.get("origin", "")
    destination = data.get("destination", "")
    weather = data.get("weather") or ctx["weather"]
    time_period = data.get("time_period") or ctx["time_period"]
    vehicle_type = data.get("vehicle_type") or "Car"

    node_scores = compute_all_node_scores(time_period, weather, ctx["month"], ctx["is_weekend"])
    active_alerts = get_live_alerts(active_only=True)

    result = compute_dk_routes(
        origin=origin,
        destination=destination,
        node_scores=node_scores,
        active_alerts=active_alerts,
        weather=weather,
        time_period=time_period,
        vehicle_type=vehicle_type,
    )
    if "error" in result:
        return jsonify(result), 400
    return jsonify(result)


@app.route("/alerts/create", methods=["POST"])
def create_alert_route():
    if "user" not in session:
        return redirect(url_for("login"))

    city_raw = request.form.get("city", "").strip()
    city = normalize_dk_city(city_raw)
    if not city:
        flash("Please select a valid Dakshina Kannada location for the live alert.", "error")
        return redirect(request.referrer or url_for(_home_endpoint()))

    alert_type = request.form.get("alert_type", "Heavy Congestion").strip()
    severity = request.form.get("severity", "Moderate").strip()
    description = request.form.get("description", "").strip() or f"{alert_type} reported near {city}."

    create_live_alert(
        city=city,
        alert_type=alert_type,
        severity=severity,
        description=description,
        reported_by=session.get("user", "Unknown"),
        reporter_role=session.get("view_mode", "commuter"),
    )
    flash(f"Live {severity} alert broadcast for {city} ({alert_type}). Routes updated immediately.", "success")
    return redirect(request.referrer or url_for(_home_endpoint()))


@app.route("/alerts/resolve/<int:alert_id>", methods=["POST"])
def resolve_alert_route(alert_id):
    if "user" not in session:
        return redirect(url_for("login"))
    resolve_live_alert(alert_id)
    flash(f"Alert #{alert_id} marked as Resolved. Corridor weights restored.", "success")
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/alerts/reopen/<int:alert_id>", methods=["POST"])
def reopen_alert_route(alert_id):
    if "user" not in session:
        return redirect(url_for("login"))
    reopen_live_alert(alert_id)
    flash(f"Alert #{alert_id} reopened as Active.", "success")
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/dashboard")
def dashboard():
    if "user" not in session:
        return redirect(url_for("login"))

    f_city = request.args.get("city", "").strip()
    f_cause = request.args.get("cause", "").strip()
    f_time = request.args.get("time_period", "").strip()

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    query = "SELECT * FROM accidents WHERE 1=1"
    params = []
    if f_city:
        query += " AND city=?"
        params.append(f_city)
    if f_cause:
        query += " AND cause=?"
        params.append(f_cause)
    if f_time:
        query += " AND time_period=?"
        params.append(f_time)
    query += " ORDER BY id DESC"

    cursor.execute(query, params)
    records = cursor.fetchall()

    cursor.execute("SELECT DISTINCT city FROM accidents WHERE city != '' ORDER BY city")
    cities = [r[0] for r in cursor.fetchall()]
    cursor.execute("SELECT DISTINCT cause FROM accidents WHERE cause != '' ORDER BY cause")
    causes = [r[0] for r in cursor.fetchall()]
    cursor.execute("SELECT DISTINCT time_period FROM accidents WHERE time_period != '' ORDER BY time_period")
    times = [r[0] for r in cursor.fetchall()]

    cursor.execute(
        "SELECT COUNT(*), COUNT(DISTINCT city), SUM(CASE WHEN risk_level='Critical' THEN 1 ELSE 0 END), AVG(risk_score) FROM accidents"
    )
    stats_row = cursor.fetchone()
    conn.close()

    ctx = get_realtime_dk_context()
    active_alerts = get_live_alerts(active_only=True)
    all_alerts = get_live_alerts(active_only=False)
    df_all = get_all_accidents()
    patrol_queue = generate_patrol_recommendations(df_all, ctx["weather"], ctx["time_period"], active_alerts, limit=6)
    model_meta = get_model_meta()

    stats = {
        "total": stats_row[0] if stats_row[0] else 0,
        "cities": stats_row[1] if stats_row[1] else 0,
        "critical": stats_row[2] if stats_row[2] else 0,
        "avg_score": stats_row[3] if stats_row[3] else 0.0,
        "active_alerts": len(active_alerts),
        "cv_accuracy": model_meta.get("cv_accuracy", 0.0),
    }

    return render_template(
        "dashboard.html",
        records=records,
        drop_filters={"cities": cities, "causes": causes, "time_periods": times},
        sel_filters={"city": f_city, "cause": f_cause, "time_period": f_time},
        stats=stats,
        patrol_queue=patrol_queue,
        all_alerts=all_alerts,
        model_meta=model_meta,
    )


@app.route("/retrain-model", methods=["POST"])
def retrain_model_route():
    if "user" not in session:
        return redirect(url_for("login"))
    meta = train_model(get_all_accidents())
    if meta:
        flash(
            f"AI Risk Models retrained on {meta['total_samples']} Dakshina Kannada logs (CV Accuracy: {meta['cv_accuracy']}%).",
            "success",
        )
    else:
        flash("Insufficient records to retrain ML models.", "error")
    return redirect(url_for("dashboard"))


@app.route("/delete/<int:id>", methods=["POST"])
def delete_log(id):
    if "user" not in session:
        return redirect(url_for("login"))
    delete_record(id)
    train_model(get_all_accidents())
    flash(f"Record #{id} removed and ML models updated.", "success")
    return redirect(url_for("dashboard"))


@app.route("/update/<int:id>", methods=["POST"])
def update_log(id):
    if "user" not in session:
        return redirect(url_for("login"))

    city_raw = request.form["city"].strip()
    if any(c.isdigit() for c in city_raw):
        flash("Update failed: City name cannot contain numbers.", "error")
        return redirect(url_for("dashboard"))
    city = normalize_dk_city(city_raw) or city_raw

    date_str = request.form["date"]
    weather = request.form["weather"]
    time_p = request.form["time_period"]
    cause = request.form["cause"]
    vehicles = int(request.form["vehicles"])
    casualties = int(request.form["casualties"])

    level, score = predict_impact(city, weather, time_p, cause, vehicles, casualties)

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        """
        UPDATE accidents
        SET date=?, city=?, weather=?, time_period=?, cause=?, vehicles=?, casualties=?, risk_level=?, risk_score=?
        WHERE id=?
        """,
        (date_str, city, weather, time_p, cause, vehicles, casualties, level, score, id),
    )
    conn.commit()
    conn.close()

    train_model(get_all_accidents())
    flash(f"Record #{id} updated and AI models recompiled.", "success")
    return redirect(url_for("dashboard"))


@app.route("/dashboard/manual-entry", methods=["GET", "POST"])
def manual_entry():
    if "user" not in session:
        return redirect(url_for("login"))
    if request.method == "POST":
        city_raw = request.form["city"].strip()
        if any(c.isdigit() for c in city_raw):
            flash("City validation failure: Numbers are not allowed.", "error")
            return render_template("manual_entry.html")
        city = normalize_dk_city(city_raw) or city_raw

        level, score = predict_impact(
            city,
            request.form["weather"],
            request.form["time_period"],
            request.form["cause"],
            int(request.form["vehicles"]),
            int(request.form["casualties"]),
        )

        insert_accident(
            {
                "date": request.form["date"],
                "city": city,
                "weather": request.form["weather"],
                "time_period": request.form["time_period"],
                "cause": request.form["cause"],
                "vehicles": int(request.form["vehicles"]),
                "casualties": int(request.form["casualties"]),
                "risk_level": level,
                "risk_score": score,
            }
        )
        train_model(get_all_accidents())
        flash(f"Accident record saved for {city} (Risk: {level}, Score: {score}/20) and ML updated.", "success")
    return render_template("manual_entry.html")


@app.route("/dashboard/import", methods=["GET", "POST"])
def import_data():
    if "user" not in session:
        return redirect(url_for("login"))
    if request.method == "POST":
        file = request.files.get("excel_file")
        if file and file.filename != "":
            path = os.path.join(app.config["UPLOAD_FOLDER"], os.path.basename(file.filename))
            file.save(path)
            res = import_excel_to_sqlite(path)
            if os.path.exists(path):
                os.remove(path)
            if res is True:
                train_model(get_all_accidents())
                flash("Excel dataset ingested and AI models retrained successfully.", "success")
            else:
                flash(str(res), "error")
    return render_template("import_data.html")


@app.route("/dashboard/analysis")
def analysis():
    if "user" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM accidents")
    rows = cursor.fetchall()
    conn.close()

    h_map, c_map, w_map, s_map = {}, {}, {}, {}
    t_map = {"Morning": 0, "Afternoon": 0, "Evening": 0, "Night": 0}
    city_agg: dict[str, dict] = {}

    for r in rows:
        raw_city = str(r["city"]).strip()
        city = normalize_dk_city(raw_city) or raw_city
        h_map[city] = h_map.get(city, 0) + 1
        c_map[r["cause"]] = c_map.get(r["cause"], 0) + 1
        w_map[r["weather"]] = w_map.get(r["weather"], 0) + 1

        score_val = int(r["risk_score"])
        s_map[score_val] = s_map.get(score_val, 0) + 1
        if r["time_period"] in t_map:
            t_map[r["time_period"]] += 1

        coords = get_city_coords(city)
        if coords:
            if city not in city_agg:
                info = DK_LOCATIONS.get(city, {})
                city_agg[city] = {
                    "name": city,
                    "lat": coords[0],
                    "lon": coords[1],
                    "taluk": info.get("taluk", "Dakshina Kannada"),
                    "highway": info.get("highway", "District Road"),
                    "count": 0,
                    "total_score": 0.0,
                    "critical": 0,
                    "casualties": 0,
                }
            city_agg[city]["count"] += 1
            city_agg[city]["total_score"] += float(r["risk_score"])
            city_agg[city]["casualties"] += int(r["casualties"])
            if r["risk_level"] == "Critical":
                city_agg[city]["critical"] += 1

    map_points = []
    for item in city_agg.values():
        avg = round(item["total_score"] / max(1, item["count"]), 1)
        tier = "red" if avg >= 12.0 or item["critical"] >= 6 else ("amber" if avg >= 8.5 else "green")
        map_points.append({**item, "avg_score": avg, "tier": tier})

    sorted_h = sorted(h_map.items(), key=lambda x: x[1], reverse=True)[:10]
    sorted_density = sorted(s_map.items())
    model_meta = get_model_meta()

    charts = {
        "hotspots": {"x": [i[0] for i in sorted_h], "y": [i[1] for i in sorted_h]},
        "causes": {"labels": list(c_map.keys()), "values": list(c_map.values())},
        "weather": {"x": list(w_map.keys()), "y": list(w_map.values())},
        "temporal": {
            "x": ["Morning", "Afternoon", "Evening", "Night"],
            "y": [t_map["Morning"], t_map["Afternoon"], t_map["Evening"], t_map["Night"]],
        },
        "density": {"x": [i[0] for i in sorted_density], "y": [i[1] for i in sorted_density]},
        "importances": model_meta.get("feature_importances", {}),
    }
    return render_template(
        "analysis.html",
        charts=charts,
        map_points=map_points,
        dk_bounds=DK_BOUNDS,
    )


@app.route("/dashboard/prediction", methods=["GET", "POST"])
def prediction():
    if "user" not in session:
        return redirect(url_for("login"))

    ctx = get_realtime_dk_context()
    output, values = None, None
    no_records = False

    if request.method == "POST":
        city_input = request.form["city"].strip()
        time_p = request.form.get("time_period", ctx["time_period"])
        weather = request.form.get("weather", ctx["weather"])
        canon_city = normalize_dk_city(city_input) or city_input
        values = {"city": canon_city, "time": time_p, "weather": weather}

        if len(city_input) < 2 or any(c.isdigit() for c in city_input):
            return render_template("prediction.html", output=None, input_values=values, no_records=True, ctx=ctx)

        df_all = get_all_accidents()
        output = predict_ui_risk(
            canon_city,
            time_p,
            weather=weather,
            month=ctx["month"],
            is_weekend=ctx["is_weekend"],
            df=df_all,
        )
        if output is None:
            no_records = True

    return render_template(
        "prediction.html",
        output=output,
        input_values=values,
        no_records=no_records,
        ctx=ctx,
    )


if __name__ == "__main__":
    app.run(debug=True)
