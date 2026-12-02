import json
import os
import paho.mqtt.client as mqtt

MQTT_HOST = os.getenv("MQTT_HOST", "mqtt")
MQTT_USER = os.getenv("MQTT_USER", "server")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "")

SCAN_TOPIC = "medicinskab/scan"
REPLY_TOPIC = "medicinskab/svar"

# Testkort – kan tilpasses senere
ALLOWED_CARDS = {
    "01:02:03:04",
    "11:22:33:44",
    "C0:FF:EE:99",
}


def on_connect(client, userdata, flags, reason_code, properties):
    print(f"Connected to MQTT with code {reason_code}")
    client.subscribe(SCAN_TOPIC)


def on_message(client, userdata, message):
    try:
        data = json.loads(message.payload.decode("utf-8"))
        scan_id = data.get("id")
        card = data.get("card")

        granted = card in ALLOWED_CARDS

        response = {
            "id": scan_id,
            "granted": granted,
        }

        client.publish(REPLY_TOPIC, json.dumps(response))
        print(f"Scan {scan_id}: card={card}, granted={granted}")

    except Exception as error:
        print(f"Error processing scan: {error}")


client = mqtt.Client(
    callback_api_version=mqtt.CallbackAPIVersion.VERSION2
)
client.username_pw_set(MQTT_USER, MQTT_PASSWORD)
client.on_connect = on_connect
client.on_message = on_message

client.connect(MQTT_HOST, 1883, 60)
client.loop_forever()
