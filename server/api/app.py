from datetime import datetime

from flask import Flask, jsonify, request
import pymysql
import os

app = Flask(__name__)


def get_db_connection():
    return pymysql.connect(
        host=os.getenv("DB_HOST", "db"),
        user=os.getenv("DB_USER", "medskab"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "medskab"),
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=5,
        # Tider gemmes og læses i UTC; browseren viser dem i dansk tid.
        init_command="SET time_zone = '+00:00'"
    )


def fetch_all(sql, params=()):
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            rows = cursor.fetchall()
    finally:
        connection.close()

    for row in rows:
        for key, value in row.items():
            if isinstance(value, datetime):
                row[key] = value.isoformat() + "Z"
    return rows


def get_limit():
    limit = request.args.get("limit", default=100, type=int)
    return max(1, min(limit, 500))


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({
        "status": "ok",
        "service": "medskab-api"
    }), 200


@app.route("/api/health/db", methods=["GET"])
def database_health():
    try:
        connection = get_db_connection()

        with connection.cursor() as cursor:
            cursor.execute("SELECT 1 AS result")
            result = cursor.fetchone()

        connection.close()

        return jsonify({
            "status": "ok",
            "database": "connected"
        }), 200

    except Exception:
        app.logger.exception("Database connection failed")

        return jsonify({
            "status": "error",
            "database": "disconnected"
        }), 503


# Adgangslog: hvem har scannet kort, hvornår, og fik de adgang.
# Brugeren findes via card_uid -> rfid_cards -> users (ukendte kort får null).
@app.route("/api/adgang", methods=["GET"])
def access_log():
    try:
        rows = fetch_all("""
            SELECT a.created_at AS tid,
                   u.name AS bruger,
                   a.card_uid AS kort,
                   a.granted AS adgang,
                   a.source AS kilde,
                   a.offline AS offline,
                   c.name AS skab
            FROM access_logs a
            LEFT JOIN rfid_cards r ON r.card_uid = a.card_uid
            LEFT JOIN users u ON u.id = r.user_id
            LEFT JOIN cabinets c ON c.id = a.cabinet_id
            ORDER BY a.created_at DESC, a.id DESC
            LIMIT %s
        """, (get_limit(),))
        for row in rows:
            row["adgang"] = bool(row["adgang"])
            row["offline"] = bool(row["offline"])
        return jsonify(rows), 200
    except Exception:
        app.logger.exception("Kunne ikke hente adgangslog")
        return jsonify({"status": "error"}), 503


# Udtagninger: hvem tog hvilken medicin, hvornår, og om kameraet bekræftede det.
@app.route("/api/udtagninger", methods=["GET"])
def dispensing_log():
    try:
        rows = fetch_all("""
            SELECT d.created_at AS tid,
                   u.name AS bruger,
                   m.name AS medicin,
                   d.quantity AS antal,
                   m.unit AS enhed,
                   d.camera_verified AS kamera_bekraeftet,
                   c.name AS skab
            FROM dispensing_logs d
            JOIN users u ON u.id = d.user_id
            JOIN medications m ON m.id = d.medication_id
            JOIN cabinets c ON c.id = d.cabinet_id
            ORDER BY d.created_at DESC, d.id DESC
            LIMIT %s
        """, (get_limit(),))
        for row in rows:
            row["kamera_bekraeftet"] = bool(row["kamera_bekraeftet"])
        return jsonify(rows), 200
    except Exception:
        app.logger.exception("Kunne ikke hente udtagninger")
        return jsonify({"status": "error"}), 503
