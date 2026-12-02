from flask import Flask, jsonify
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
        connect_timeout=5
    )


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
