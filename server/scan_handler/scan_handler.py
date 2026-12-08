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
CAMERA_TOPIC = "medicinskab/kamera"

# Kameraresultatet kobles til den bruger, der sidst fik adgang inden for så mange minutter.
LINK_MINUTES = int(os.getenv("CAMERA_LINK_MINUTES", "5"))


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


def find_last_user(cursor):
    # Brugeren bag det seneste godkendte scan på skabet.
    cursor.execute(
        """
        SELECT c.user_id
        FROM access_logs a
        JOIN rfid_cards c ON c.card_uid = a.card_uid
        WHERE a.cabinet_id = %s AND a.granted = TRUE
          AND a.created_at >= NOW() - INTERVAL %s MINUTE
        ORDER BY a.created_at DESC
        LIMIT 1
        """,
        (CABINET_ID, LINK_MINUTES),
    )
    row = cursor.fetchone()
    return None if row is None else row[0]


def log_event(cursor, event_type, description):
    cursor.execute(
        "INSERT INTO events (event_type, description) VALUES (%s, %s)",
        (event_type, description),
    )


def handle_camera(data):
    """Gemmer kameraets resultat. Kaster en undtagelse ved databasefejl."""
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            if data.get("usikker") is True:
                log_event(cursor, "kamera_usikker",
                          "Kameraet kunne ikke bekræfte indholdet. Manuel kontrol påkrævet.")
                print("Camera: uncertain, logged as event")
                return

            name = data.get("medicin")
            change = data.get("aendring")
            if not isinstance(name, str) or isinstance(change, bool) or change not in (-1, 1):
                print(f"Ignoring camera message: invalid medicin/aendring: {data!r}")
                return

            cursor.execute("SELECT id FROM medications WHERE name = %s", (name,))
            medication = cursor.fetchone()
            if medication is None:
                print(f"Ignoring camera message: unknown medicin {name!r}")
                return

            user_id = find_last_user(cursor)
            if user_id is None:
                log_event(cursor, "kamera_uden_bruger",
                          f"{name} ændret ({change:+d}) uden godkendt scan. Manuel kontrol påkrævet.")
                print(f"Camera: {name} {change:+d} without a recent scan, logged as event")
                return

            # Udtaget (-1) gemmes som antal 1, afleveret (+1) som antal -1.
            cursor.execute(
                """
                INSERT INTO dispensing_logs
                    (user_id, cabinet_id, medication_id, quantity, camera_verified)
                VALUES (%s, %s, %s, %s, TRUE)
                """,
                (user_id, CABINET_ID, medication[0], -change),
            )
            print(f"Camera: user {user_id} {name} {change:+d}")
    finally:
        connection.close()


def on_connect(client, userdata, flags, reason_code, properties):
    print(f"Connected to MQTT with code {reason_code}")
    client.subscribe(SCAN_TOPIC)
    client.subscribe(CAMERA_TOPIC)


def on_message(client, userdata, message):
    try:
        data = json.loads(message.payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        print("Ignoring message: payload is not valid JSON")
        return

    if message.topic == CAMERA_TOPIC:
        if not isinstance(data, dict):
            print(f"Ignoring camera message: {data!r}")
            return
        try:
            handle_camera(data)
        except pymysql.MySQLError as error:
            print(f"Database error, camera message not saved: {error}")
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
