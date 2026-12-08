import json
import subprocess
import time

from inventory_v5_safe import capture_verified
from inventory_v4 import compare
from kamera_mqtt import PASSWORD_FILE, report, report_uncertain

WAIT_SECONDS = 12  # tid fra adgang til efterbilleder (brugeren tager medicinen)

# Skabets seneste bekraeftede status, fx "11". Saa skal der kun tages
# billeder EFTER udtagningen, mens laaget stadig er aabent.
state = ("11", [1.0, 1.0], True)  # starter med begge objekter i skabet


def startup():
    global state
    input("Opstart: aabn laaget, hold haenderne vaek og tryk Enter ...")
    first = capture_verified("start_auto")
    if first is None:
        print("Kunne ikke bekraefte startstatus. Proever igen ved naeste scan.")
        return
    state = first
    print(f"Startstatus: {state[0]} - luk laaget")


def run_cycle():
    global state
    if state is None:
        startup()
        return
    print(f"\nAdgang givet: TAG MEDICINEN NU - efterbilleder om {WAIT_SECONDS} s")
    time.sleep(WAIT_SECONDS)
    after = capture_verified("after_auto")
    if after is None:
        report_uncertain()
        return
    compare(state[:3], after[:3])
    report(state[0], after[0])
    state = after
    print("Luk laaget")


def main():
    password = PASSWORD_FILE.read_text().strip()
    listener = subprocess.Popen(
        ["stdbuf", "-oL", "mosquitto_sub", "-h", "localhost", "-p", "1883",
         "-u", "pi-local", "-P", password, "-t", "medicinskab/svar"],
        stdout=subprocess.PIPE, text=True,
    )
    print(f"Startstatus antaget: {state[0]}")
    print("Venter paa godkendte scans ...")
    handled = set()
    for line in listener.stdout:
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        scan_id = data.get("id")
        # ESP32 kan sende samme scan igen: kør kun kameraet én gang pr. scan.
        if data.get("granted") is True and scan_id not in handled:
            handled.add(scan_id)
            run_cycle()


if __name__ == "__main__":
    main()
