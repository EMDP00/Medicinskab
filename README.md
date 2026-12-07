# Medicinskab – monitored medicine cabinet

An RFID-controlled medicine cabinet. A user scans a card on the cabinet, the server checks the card in a database, and the cabinet opens only for authorised users. Every scan is logged, and a web page shows who opened the cabinet and who took what.

**Context:** Semester project, 3rd semester IT-Technology at Zealand, autumn 2026 (Emil, Kerim and Lea). Hand-in 10 December 2026.
**Status:** The server, database, TLS, Azure deployment and the Pi broker work and are tested end to end. The ESP32's TLS mode (MODE 2) and the move of the broker onto the real Pi are in progress.

## Architecture

```mermaid
flowchart LR
    E[ESP32<br/>RFID, servo, door sensor] -->|MQTT TLS :8883| P[Raspberry Pi<br/>Mosquitto broker]
    P -->|bridge, MQTT TLS :8883| Q[Mosquitto<br/>Azure VM]
    Q --> S[scan_handler<br/>Python]
    S --> D[(MariaDB)]
    S -->|medicinskab/svar| Q
    B[Browser] -->|HTTP :80| N[nginx] --> A[Flask API] --> D
```

1. The ESP32 publishes a scan on `medicinskab/scan`: `{"id": "<uuid>", "card": "AA:BB:CC:DD"}`.
2. The Pi's broker forwards it over a TLS bridge to the broker on the Azure VM.
3. `scan_handler` checks that the card and its user are active, logs the scan in `access_logs`, and replies on `medicinskab/svar`: `{"id": "<uuid>", "granted": true}`.
4. The reply goes back the same way, and the ESP32 opens or refuses.

The ESP32 resends a scan with the same `id` if no reply arrives. `scan_id` is `UNIQUE`, so a resent scan is logged once and gets the same answer. If the database is down, the server doesn't reply and the ESP32 times out.

## Repository layout

| Path | What it is |
| --- | --- |
| `server/scan_handler/` | Checks scans against the database and replies |
| `server/api/` | Flask API for the log page (`/api/adgang`, `/api/udtagninger`, `/api/health`) |
| `app/index.html` | Log page: access log and dispensing log, refreshed every 10 s |
| `database.sql` | MariaDB schema (3NF) and test data, run on an empty `db_data` volume |
| `mosquitto/config/` | Server broker: TLS on 8883, login required, ACL (`aclfile.example`) |
| `pi/` | Pi broker: TLS listener for the ESP32, ACL and bridge to Azure (`*.example`) |
| `nginx/` | Serves the log page and proxies `/api/` to Flask |
| `terraform/` | Azure resources and cloud-init |
| `docker-compose.yml` | All services |

## Database

Tables: `users`, `rfid_cards`, `cabinets`, `medications`, `inventory`, `access_logs`, `dispensing_logs`, `camera_images`, `events`.

- A card belongs to a user (`rfid_cards.user_id`). The user of a scan is found through `card_uid → rfid_cards → users`, so `access_logs` doesn't store `user_id` again (3NF).
- `access_logs.created_at` is set by MariaDB when the scan is saved, so all devices share the server's clock.
- `source` (`server`/`pi`) and `offline` are there for a later offline fallback on the Pi.

## Security

- **MQTT over TLS** on port 8883 with our own CA. Port 1883 is only reachable inside Docker (server) or on `127.0.0.1` (Pi).
- **Login per device** (`allow_anonymous false`) and an **ACL per user**:
  - `esp32` may write `scan`, `kamera`, `klima` and only read `svar`.
  - `pi-bridge` may write scans/events and read `svar` and `config/#`.
  - `server` (scan_handler) is the only one allowed to write `svar`.
- **Firewall (Azure NSG):** 8883 open, 22, 80 and 443 only from our admin IPs.
- **Log page:** HTTPS with the server certificate from our CA, and login (nginx basic auth, `nginx/htpasswd`, not in git). HTTP redirects to HTTPS. The log shows who took which medicine, which is health data under GDPR.
- **Secrets** (`.env`, password files, keys, `terraform.tfvars`, Terraform state) are never in git. Terraform reads them from `var.secrets_dir`.

Tested: wrong password, unknown user and no login are all refused with `Connection Refused: not authorised`. An unknown card gets `granted: false`. The `esp32` user cannot publish on `svar`.

## Deploy to Azure

Terraform runs in Azure Cloud Shell (the school account blocks `az login` from WSL).

1. Put these files in a folder outside git (`secrets_dir`): `.env`, `passwordfile`, `htpasswd`, `ca.crt`, `server.crt`, `server.key`. Make `htpasswd` with `printf 'medskab:%s\n' "$(openssl passwd -apr1)" > htpasswd`.
2. Create `terraform/terraform.tfvars`:
   ```hcl
   admin_ssh_ips  = ["<your-ip>/32"]
   ssh_public_key = "ssh-ed25519 AAAA..."
   dns_label      = "medskab-lek"
   secrets_dir    = "/home/<user>/secrets"
   vm_size        = "Standard_B2s_v2"
   ```
3. Run:
   ```
   cd terraform
   terraform init
   terraform plan -out tfplan
   terraform apply tfplan
   ```

cloud-init installs Docker, clones the tag set in `cloud-init.tftpl` (now `v0.4`), copies the secrets in place and starts `mqtt db scan-handler api nginx`.

**Updating a running VM:** `custom_data` is in `ignore_changes`, so Terraform won't rebuild the VM when cloud-init changes. Update it over SSH instead:
```
cd /opt/medskab
sudo git fetch --depth 1 origin tag <tag>
sudo git checkout <tag>
sudo docker compose up -d --build <services>
```

## Pi broker

Copy `pi/medskab.conf` to `/etc/mosquitto/conf.d/`, `pi/acl.example` to `/etc/mosquitto/acl` and `pi/bridge.conf.example` to `/etc/mosquitto/conf.d/bridge.conf` (fill in the `pi-bridge` password). The Pi's certificate `pi.crt` is issued by our CA and must have the Pi's fixed IP in its SAN.

## Run and test locally

```
cp .env.example .env      # then change every password
docker compose up -d --build mqtt db scan-handler api nginx
```

Send a scan and watch the reply (as users from your own password file):
```
mosquitto_sub -h <host> -p 8883 --cafile ca.crt -u pi-bridge -P <pw> -t medicinskab/svar -v
mosquitto_pub -h <host> -p 8883 --cafile ca.crt -u pi-bridge -P <pw> -t medicinskab/scan -m '{"id":"t1","card":"01:02:03:04"}'
```
`01:02:03:04` is an active test card and gives `granted: true`. An unknown card gives `false`. The log page is at `https://<host>/` (login required).

## Known issues / next steps

- Move the broker from the test container in WSL onto the Pi, give the Pi a fixed IP and reissue `pi.crt`.
- ESP32 MODE 2: TLS with `ca.crt`, port 8883, NTP and reconnect.
- Put the real card UIDs into `rfid_cards`.
- Nothing writes to `dispensing_logs` yet. That needs the camera's recognition result.
- Offline fallback on the Pi when Azure can't be reached.
- The log page uses one shared login. Real use needs a login per user and roles.
- `tests/e2e.spec.ts` (Playwright) and the Prometheus/Grafana services are left over from the earlier LEMP assignment and don't match this stack.
