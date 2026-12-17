"""Doerstyret kamera: tager billeder, mens doeren er aaben.

ESP32 sender {"id": scan-id, "event": "BEFORE"} naar doeren aabnes og
{"id": scan-id, "event": "AFTER"} naar den lukkes (topic medicinskab/kamera).
Hver bekraeftet aendring sendes med det samme med scan-id'et.
"""
import json
import subprocess
import threading
from pathlib import Path

from inventory_v5_safe import capture_verified
from kamera_mqtt import PASSWORD_FILE, report, report_correction, report_uncertain

TOPIC = "medicinskab/kamera"
STATE_FILE = Path.home() / ".medskab_status.json"


def load_state():
    # Seneste bekraeftede status og scan-id overlever en genstart.
    try:
        data = json.loads(STATE_FILE.read_text())
        return data["status"], data.get("scan_id")
    except (OSError, ValueError, KeyError):
        return "11", None


def save_state(status, scan_id):
    STATE_FILE.write_text(json.dumps({"status": status, "scan_id": scan_id}))


status, last_scan_id = load_state()
lock = threading.Lock()
current = None  # igangvaerende besoeg: {"id", "stop", "thread"}


def visit(scan_id, stop):
    """Koerer fra BEFORE til AFTER for et besoeg."""
    global status, last_scan_id
    first = True            # foerste bekraeftelse = kontrol af forrige besoeg
    confirmed_any = False
    while not stop.is_set():
        result = capture_verified("doer")
        new = None if result is None else result[0]
        with lock:
            if stop.is_set():
                # Laaget blev lukket under optagelsen: billederne kan vaere moerke.
                # Viste de noget nyt, ved vi ikke hvad der skete -> usikker.
                if new is not None and new != status:
                    print(f"Afbrudt optagelse viste {new}, husket {status}: usikker")
                    report_uncertain(scan_id)
                    confirmed_any = True
                break
            if new is None:
                print("Ingen bekraeftelse, proever igen")
                continue
            confirmed_any = True
            if new != status:
                if first:
                    print(f"KORREKTION: husket {status}, ser {new} (forrige scan {last_scan_id})")
                    report_correction(status, new, last_scan_id)
                else:
                    print(f"AENDRING: {status} -> {new} (scan {scan_id})")
                    report(status, new, scan_id)
                status = new
                save_state(status, scan_id)
            first = False
    with lock:
        if not confirmed_any:
            print("Doeren lukket uden en eneste bekraeftelse: usikker")
            report_uncertain(scan_id)
        last_scan_id = scan_id
        save_state(status, last_scan_id)
    print(f"Besoeg slut. Status: {status}")


def stop_current():
    global current
    if current is not None:
        current["stop"].set()
        current["thread"].join()
        current = None


def main():
    global current
    password = PASSWORD_FILE.read_text().strip()
    listener = subprocess.Popen(
        ["stdbuf", "-oL", "mosquitto_sub", "-h", "localhost", "-p", "1883",
         "-u", "pi-local", "-P", password, "-t", TOPIC],
        stdout=subprocess.PIPE, text=True,
    )
    print(f"Startstatus: {status} (forrige scan {last_scan_id})")
    print("Venter paa at doeren aabnes ...")
    handled = set()
    for line in listener.stdout:
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        event = data.get("event")       # kameraets egne beskeder har ingen "event"
        scan_id = data.get("id")
        if event == "BEFORE" and scan_id not in handled:
            handled.add(scan_id)        # ESP32 kan sende samme besked igen
            stop_current()
            stop = threading.Event()
            thread = threading.Thread(target=visit, args=(scan_id, stop), daemon=True)
            current = {"id": scan_id, "stop": stop, "thread": thread}
            print(f"\nDoer aaben (scan {scan_id}): tager billeder")
            thread.start()
        elif event == "AFTER" and current is not None and current["id"] == scan_id:
            print("Doer lukket: stopper efter igangvaerende optagelse")
            stop_current()


main()
