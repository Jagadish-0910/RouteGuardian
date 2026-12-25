import os
import sqlite3
from datetime import datetime
from werkzeug.security import check_password_hash, generate_password_hash

os.makedirs("database", exist_ok=True)
DB_PATH = "database/accident.db"


def get_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def create_tables():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE,
        password TEXT,
        role TEXT DEFAULT 'traffic_control'
    )
    """)

    # Safe schema migration for existing users table
    user_cols = [r["name"] for r in cursor.execute("PRAGMA table_info(users)").fetchall()]
    if "role" not in user_cols:
        cursor.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'traffic_control'")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS accidents(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT,
        city TEXT,
        weather TEXT,
        time_period TEXT,
        cause TEXT,
        vehicles INTEGER,
        casualties INTEGER,
        risk_level TEXT,
        risk_score INTEGER
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS live_alerts(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        city TEXT NOT NULL,
        alert_type TEXT NOT NULL,
        severity TEXT NOT NULL,
        description TEXT,
        reported_by TEXT,
        reporter_role TEXT,
        status TEXT DEFAULT 'Active',
        created_at TEXT
    )
    """)

    # Seed realistic initial DK live advisories only when live_alerts table is brand new/empty
    existing_alerts = cursor.execute("SELECT COUNT(*) FROM live_alerts").fetchone()[0]
    if existing_alerts == 0:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        seed_alerts = [
            ("Pumpwell", "Heavy Congestion", "Moderate",
             "Flyover approach bottleneck during peak transit; keep left lane clear for buses.",
             "Dakshina Kannada Traffic Control", "traffic_control", "Active", now_str),
            ("BC Road", "Roadwork / Bottleneck", "Moderate",
             "NH-75 junction lane narrowing near railway overbridge; moderate slowdown.",
             "Dakshina Kannada Traffic Control", "traffic_control", "Active", now_str),
        ]
        cursor.executemany("""
            INSERT INTO live_alerts(city, alert_type, severity, description, reported_by, reporter_role, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, seed_alerts)

    conn.commit()
    conn.close()


def insert_accident(data):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO accidents(date, city, weather, time_period, cause, vehicles, casualties, risk_level, risk_score)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        data["date"], data["city"], data["weather"], data["time_period"],
        data["cause"], data["vehicles"], data["casualties"], data["risk_level"], data["risk_score"]
    ))
    conn.commit()
    conn.close()


def fetch_all_data():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM accidents ORDER BY id ASC")
    data = cursor.fetchall()
    conn.close()
    return data


def get_all_accidents():
    conn = get_connection()
    query = "SELECT * FROM accidents ORDER BY id ASC"
    df = None
    try:
        import pandas as pd
        df = pd.read_sql_query(query, conn)
    finally:
        conn.close()
    return df


def delete_record(record_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM accidents WHERE id=?", (record_id,))
    conn.commit()
    conn.close()


def register_user(username, password, role="commuter"):
    role_val = role if role in ("commuter", "traffic_control") else "commuter"
    pw_hash = generate_password_hash(password)
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO users(username, password, role) VALUES (?, ?, ?)",
        (username, pw_hash, role_val)
    )
    conn.commit()
    conn.close()


def validate_user(username, password):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, password, role FROM users WHERE username=?", (username,))
    user = cursor.fetchone()
    if not user:
        conn.close()
        return None

    stored_pw = user["password"] or ""
    valid = False
    if stored_pw.startswith(("scrypt:", "pbkdf2:")):
        valid = check_password_hash(stored_pw, password)
    else:
        # Backwards-compatible check for legacy accounts + seamless upgrade to hashed password
        if stored_pw == password:
            valid = True
            cursor.execute(
                "UPDATE users SET password=? WHERE id=?",
                (generate_password_hash(password), user["id"])
            )
            conn.commit()

    conn.close()
    if not valid:
        return None
    return {
        "id": user["id"],
        "username": user["username"],
        "role": user["role"] or "traffic_control",
    }


def create_live_alert(city, alert_type, severity, description, reported_by, reporter_role):
    conn = get_connection()
    cursor = conn.cursor()
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    cursor.execute("""
        INSERT INTO live_alerts(city, alert_type, severity, description, reported_by, reporter_role, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, 'Active', ?)
    """, (city, alert_type, severity, description, reported_by, reporter_role, created_at))
    conn.commit()
    alert_id = cursor.lastrowid
    conn.close()
    return alert_id


def get_live_alerts(active_only=True):
    conn = get_connection()
    cursor = conn.cursor()
    if active_only:
        cursor.execute("SELECT * FROM live_alerts WHERE status='Active' ORDER BY id DESC")
    else:
        cursor.execute("SELECT * FROM live_alerts ORDER BY id DESC LIMIT 40")
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def resolve_live_alert(alert_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE live_alerts SET status='Resolved' WHERE id=?", (alert_id,))
    conn.commit()
    conn.close()


def reopen_live_alert(alert_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE live_alerts SET status='Active' WHERE id=?", (alert_id,))
    conn.commit()
    conn.close()
