import pandas as pd
import sqlite3
from modules.database import DB_PATH
from modules.prediction import predict_impact


def import_excel_to_sqlite(file_path):
    try:
        df = pd.read_excel(file_path)
        df.columns = [str(col).strip().lower().replace(" ", "_") for col in df.columns]

        required_columns = ["date", "city", "weather", "time_period", "cause", "vehicles", "casualties"]
        for column in required_columns:
            if column not in df.columns:
                return f"Missing column: {column}"

        df.dropna(subset=required_columns, inplace=True)

        impact_levels = []
        risk_scores = []

        for _, row in df.iterrows():
            impact, score = predict_impact(
                str(row["city"]).strip(),
                str(row["weather"]).strip(),
                str(row["time_period"]).strip(),
                str(row["cause"]).strip(),
                int(row["vehicles"]),
                int(row["casualties"])
            )
            impact_levels.append(impact)
            risk_scores.append(score)

        df["risk_level"] = impact_levels
        df["risk_score"] = risk_scores

        final_df = df[
            ["date", "city", "weather", "time_period", "cause", "vehicles", "casualties", "risk_level", "risk_score"]]

        conn = sqlite3.connect(DB_PATH)
        final_df.to_sql("accidents", conn, if_exists="append", index=False)
        conn.close()

        return True
    except Exception as e:
        return f"Import Error: {str(e)}"