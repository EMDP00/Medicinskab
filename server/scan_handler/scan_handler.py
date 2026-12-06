import json
import os

import paho.mqtt.client as mqtt
import pymysql

MQTT_HOST = os.getenv("MQTT_HOST", "mqtt")
MQTT_USER = os.getenv("MQTT_USER", "server")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "")

DB_HOST = os.getenv("DB_HOST", "db")
DB_NAME = os.getenv("DB_NAME", "medskab")
DB_USER = os.getenv("DB_USER", "medskab")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")

# Skabet, som denne handler svarer for. Der er kun ét i demoen.
CABINET_ID = int(os.getenv("CABINET_ID", "1"))

SCAN_TOPIC = "medicinskab/scan"
REPLY_TOPIC = "medicinskab/svar"


def get_db_connection():
    # Ny forbindelse pr. scan: overlever at databasen genstartes.
    return pymysql.connect(
        host=DB_HOST,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME,
        connect_timeout=3,
        autocommit=True,
    )


def is_card_allowed(cursor, card):
    # Kortet og brugeren skal begge være aktive.
    cursor.execute(
        """
        SELECT 1
        FROM rfid_cards c
        JOIN users u ON u.id = c.user_id
        WHERE c.card_uid = %s AND c.active = TRUE AND u.active = TRUE
        """,
        (card,),
    )
    return cursor.fetchone() is not None


def find_logged_decision(cursor, scan_id):
    # Er scannet allerede afgjort? (ESP32 sender igen ved timeout.)
    cursor.execute(
        "SELECT granted FROM access_logs WHERE scan_id = %s",
        (scan_id,),
    )
    row = cursor.fetchone()
    return None if row is None else bool(row[0])


def log_scan(cursor, scan_id, card, granted):
    # INSERT IGNORE: samme scan_id logges kun én gang.
    cursor.execute(
        """
        INSERT IGNORE INTO access_logs (scan_id, cabinet_id, card_uid, granted, source)
        VALUES (%s, %s, %s, %s, 'server')
        """,
        (scan_id, CABINET_ID, card, granted),
    )


def decide(scan_id, card):
    """Returnerer True/False. Kaster en undtagelse ved databasefejl."""
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            previous = find_logged_decision(cursor, scan_id)
            if previous is not None:
                return previous
            granted = is_card_allowed(cursor, card)
            log_scan(cursor, scan_id, card, granted)
            return granted
    finally:
        connection.close()


def on_connect(client, userdata, flags, reason_code, properties):
    print(f"Connected to MQTT with code {reason_code}")
    client.subscribe(SCAN_TOPIC)


def on_message(client, userdata, message):
    try:
        data = json.loads(message.payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        print("Ignoring scan: payload is not valid JSON")
        return

    scan_id = data.get("id") if isinstance(data, dict) else None
    card = data.get("card") if isinstance(data, dict) else None
    if not isinstance(scan_id, str) or not isinstance(card, str) or not scan_id or not card:
        print(f"Ignoring scan: missing or invalid id/card: {data!r}")
        return

    try:
        granted = decide(scan_id, card)
    except pymysql.MySQLError as error:
        # Ved databasefejl svarer vi ikke. ESP32 timer ud.
        print(f"Database error, not replying to scan {scan_id}: {error}")
        return

    client.publish(REPLY_TOPIC, json.dumps({"id": scan_id, "granted": granted}))
    print(f"Scan {scan_id}: card={card}, granted={granted}")


client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
client.username_pw_set(MQTT_USER, MQTT_PASSWORD)
client.on_connect = on_connect
client.on_message = on_message

client.connect(MQTT_HOST, 1883, 60)
client.loop_forever()
