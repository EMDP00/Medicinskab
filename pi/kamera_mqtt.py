"""Sender kameraets resultat til serveren via Pi'ens broker (localhost -> bridge -> Azure)."""
import json
import subprocess
from pathlib import Path

TOPIC = "medicinskab/kamera"
OBJECTS = ["Medicinkasse", "Medicinbeholder"]  # samme rækkefølge som status-cifrene
PASSWORD_FILE = Path.home() / ".medskab_mqtt"


def send(payload):
    try:
        password = PASSWORD_FILE.read_text().strip()
        subprocess.run(
            ["mosquitto_pub", "-h", "localhost", "-p", "1883", "-u", "pi-local",
             "-P", password, "-q", "1", "-t", TOPIC, "-m", json.dumps(payload)],
            check=True, timeout=10,
        )
        print(f"Sendt til serveren: {payload}")
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        print(f"Kunne ikke sende til serveren: {error}")


def report(old_status, new_status):
    # Én besked pr. genstand, der er ændret. "10" -> "00" = Medicinkasse udtaget.
    for index, name in enumerate(OBJECTS):
        change = int(new_status[index]) - int(old_status[index])
        if change != 0:
            send({"medicin": name, "aendring": change})


def report_uncertain():
    send({"usikker": True})
