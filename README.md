# QR Attendance

A QR-code attendance system for classrooms: the **Mac generates its own Wi-Fi
network**, phones or tablets join it, open the **scanner page**, scan student
QR codes, and every scan is recorded against the class the admin is currently
tracking. The **admin dashboard** shows attendance coming in live, lets you
switch which class is being tracked, and gives you per-class CSV downloads.
No router or internet connection is needed — the whole system runs on the Mac.

## What's in this repo

| Path | Purpose |
|---|---|
| `run.py` | Server entrypoint (HTTPS on port 8443 by default) |
| `app/` | Flask application package (routes, database, live events) |
| `public/scanner.html` | The scanner page devices open |
| `public/admin.html` | The admin dashboard |
| `scripts/make_certs.sh` | Creates the local CA (once) and the server TLS certificate |
| `app/importer.py` | Imports `qr_database.zip` from HANZI (roster + photos) |
| `public/photos/` | Passport photos, referenced by filename in the QR codes (imported, **not committed**) |
| `certs/` | TLS certificates — **not committed**; you generate them |
| `data/` | Created at runtime: the scanning database + CSV archive |
| `data/scans.db` | SQLite — the source of truth for every scan ever recorded |
| `data/csv/` | One auto-maintained CSV per class (e.g. `data/csv/cs_101.csv`) |

## Quick start (macOS)

### 1. Requirements

- **Conda** (Miniforge or Miniconda). If you don't have it:
  ```bash
  brew install --cask miniforge
  ```
  (or download Miniconda from <https://docs.conda.io>) then restart your
  terminal so `conda` is on your PATH.
- OpenSSL — macOS ships LibreSSL, which works for all commands below

### 2. Set up the project

The repo ships an `environment.yml`; conda builds the environment from it:

```bash
cd /path/to/qr_scanner
conda env create -f environment.yml        # first time only
conda activate qr-attendance                # every new terminal session
```

If you later change `environment.yml`, update the environment with:

```bash
conda env update -f environment.yml --prune
```

### 3. Create the classroom network

The scanning devices and the Mac must be on one Wi-Fi network. The attendance
server needs **no internet** — any isolated LAN works. Two options:

**Option A — iPhone Personal Hotspot (recommended; works everywhere)**

1. On the iPhone: Settings → **Personal Hotspot** → *Allow Others to Join*
   → set a strong Wi-Fi password
2. Join the Mac to the hotspot
3. Join every scanning device to the same hotspot
4. Start the server (step 5). It prints the exact URL for phones to open,
   and a QR code of it you can scan with each phone's camera

> The cellular uplink is irrelevant — the hotspot is just an access point
> for the LAN. The hotspot hands out `172.20.10.1`–`.14` and the Mac's
> address can change between days; that's fine, because the certificate
> from step 4 covers all 14 addresses.

**Option B — Mac generates the network (Internet Sharing)**

Works on many macOS versions, but **on macOS 26/27 the old Internet Sharing
stack has been reworked and often silently fails** (the toggle reports
"on", but no network is ever broadcast — `ifconfig bridge100` shows nothing
and no `InternetSharing` daemon runs). If that's you, use Option A.

If you want to try it anyway:

1. System Settings → **Sharing** → **Internet Sharing**:
   - **Share your connection from**: any interface (the source is
     irrelevant to the server — it never uses the uplink)
   - **To computers using**: **Wi-Fi** → set network name, WPA2 password,
     **channel 11** (2.4 GHz — the 5 GHz default is invisible to many
     devices and is the #1 cause of "enabled but not visible")
2. Toggle **on**, then toggle the Mac's Wi-Fi off and back on (the AP only
   broadcasts reliably after this reset)
3. Verify: `ifconfig bridge100` must exist with `inet 192.168.2.1`
4. Devices reach the Mac at `https://192.168.2.1:8443`

### 4. Generate TLS certificates

Camera access on phones requires **HTTPS**, so the server refuses to start
without certificates. One script creates a small local Certificate Authority
(CA) and a server certificate signed by it:

```bash
sh scripts/make_certs.sh
```

The server certificate covers every address the Mac can get on an iPhone
hotspot (`172.20.10.1`–`.14`), the Mac-hotspot address (`192.168.2.1`),
`localhost` and the Mac's `.local` name, so a changed IP no longer causes
certificate errors. You should now have `certs/ca.crt`, `certs/server.crt`
and `certs/server.key`.

- Re-run the script any time; it **keeps the existing CA**, so phones that
  already trust it don't need to be set up again. Only the server
  certificate is re-issued.
- The server certificate lasts 365 days. `python run.py` warns 30 days
  before it expires; re-run the script then.
- On a network other than the hotspots above, pass the address as well:
  `sh scripts/make_certs.sh 10.0.0.5`. `python run.py` tells you when this
  is needed.
- Only delete `certs/ca.key` and `certs/ca.crt` if you want a brand-new CA;
  every phone would then have to trust it again (step 7).

### 5. Run the server

```bash
conda activate qr-attendance
python run.py
```

It prints the data locations, whether admin auth is on, the **scanner URL**
for phones (e.g. `https://172.20.10.6:8443/`) and a **QR code** of that URL:
point each phone's camera at the terminal to open it. If the Mac's current
address isn't in the certificate, it says so and tells you the command that
fixes it. The `.local` URL it prints (e.g. `https://huangbook.local:8443/`)
also works on Apple devices. The server listens on `https://0.0.0.0:8443`
(change with the `QR_PORT` / `QR_HOST` environment variables).

The QR code needs the `qrcode` package, which `environment.yml` installs. If
you created the environment before it was added, run
`conda env update -f environment.yml --prune`.

### 6. Open the firewall

System Settings → Network → Firewall → Options → allow **Python** incoming
connections (or temporarily disable the firewall while testing). If macOS
prompts on first run, choose *Allow*. When devices can't reach the page but
the Mac itself can (same URL in Safari on the Mac), the firewall is the usual
culprit.

### 7. Trust the CA on scanning devices

Each phone/tablet needs to trust your CA **before** opening the scanner page.
Devices must first join the classroom network (step 3), then browse to
`https://<mac-address-from-step-3>:8443/ca.crt`:

- **iOS**: Safari → allow download →
  Settings → Profile Downloaded → Install → then
  Settings → General → About → Certificate Trust Settings → enable trust
  for *LocalDevCA*.
- **Android**: Chrome → download →
  Settings → Security → Encryption & credentials → Install a certificate →
  CA certificate.

### 8. Import students and photos (before class, while online)

1. On the HANZI admin page, download **qr_database.zip** (the QR PDFs
   download). It contains the students' photos and a `roster.json` list of
   every student who filled in the QR form.
2. Open `https://localhost:8443/admin` on the Mac. In **Students & photos**,
   choose the zip and click **Import**.
3. The summary says how many students were added or updated, how many
   photos were copied, and which students have no photo.

Re-import whenever new students have filled in the form. Imports only add or
update; nobody is removed, and photos already on the laptop are skipped.

What the roster changes when scanning:

- A scanned student who is **on the roster** is recorded with the roster's
  name and photo (not whatever text is inside the QR code).
- An ID that **isn't on the roster** is still recorded, but the scanner shows
  "NOT ON ROSTER" and the dashboard marks it **not on roster**, so fake or
  mistyped QR codes stand out.
- With no roster imported, every scan is recorded exactly as before.

Clearing the database (Danger zone) keeps the roster and photos.

### 9. Use it

1. `https://<mac-address>:8443/admin` on the Mac (or any device).
   On first use, type a class name and click **Create & track**.
2. Scanning devices open `https://<mac-address>:8443/` — the scanner page shows
   which class it is currently tracking for.
3. Scan student QR codes. Accepted scans appear on the dashboard instantly;
   repeat scans by the same student that day are flagged as duplicates.
4. Download a class's CSV from the **Scan archive** section — it also shows
   the directory (`data/csv/`) where the files live on the server.

## The scanning database & CSVs

- Every accepted scan is written to the SQLite database `data/scans.db`
  (the durable record of everything ever scanned).
- Each class also gets a live-updated CSV at `data/csv/<class>.csv`, ready to
  download or grab straight from Finder. Columns:
  `timestamp, class, first_name, surname, other_names, student_id, student_year, passport_picture`
- The dashboard's **Daily attendance** section lists each day per class
  (scan count, first/last scan time) with a **Download** button that exports
  just that day's attendance as `<class>_<date>.csv` — generated from the
  database on demand, so past days stay accurate even after edits.
- The admin dashboard's **Scan archive** section lists every CSV with its row
  count, size and last-modified time, and displays the absolute directory
  path on the server.
- Back up or copy the whole `data/` directory to move history between machines.

## Configuration (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `QR_PORT` | `8443` | HTTPS port |
| `QR_HOST` | `0.0.0.0` | Bind address |
| `QR_DATA_DIR` | `./data` | Where the database + CSVs live |
| `QR_DEDUPE` | `1` | `0` disables duplicate-scan rejection |
| `ADMIN_PASSWORD` | *(unset)* | If set, the dashboard + admin APIs require login |
| `QR_MAX_UPLOAD_MB` | `500` | Largest `qr_database.zip` the import accepts |

Example with a password:

```bash
ADMIN_PASSWORD='super-secret' python run.py
```

## Keeping it running (launchd)

To have the server start automatically at login, create
`~/Library/LaunchAgents/com.qrattendance.server.plist`.

launchd does not run your shell, so `conda activate` is not available — use the
environment's absolute python path instead. Find it with:

```bash
conda env list               # shows e.g. ~/miniforge3/envs/qr-attendance
CONDA_PYTHON="$(conda info --base)/envs/qr-attendance/bin/python"
echo "$CONDA_PYTHON"          # paste this into ProgramArguments below
```

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
 "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key><string>com.qrattendance.server</string>
    <key>ProgramArguments</key>
    <array>
        <!-- conda env python, found with the command above -->
        <string>/Users/YOURUSER/miniforge3/envs/qr-attendance/bin/python</string>
        <string>run.py</string>
    </array>
    <key>WorkingDirectory</key><string>/path/to/qr_scanner</string>
    <key>RunAtLoad</key><true/>
    <key>KeepAlive</key><true/>
    <key>StandardOutPath</key><string>/tmp/qr-scanner.out</string>
    <key>StandardErrorPath</key><string>/tmp/qr-scanner.err</string>
    <key>EnvironmentVariables</key>
    <dict>
        <!-- set a password for the dashboard before going live -->
        <key>ADMIN_PASSWORD</key><string>change-me</string>
    </dict>
</dict>
</plist>
```

Then load it:

```bash
launchctl load ~/Library/LaunchAgents/com.qrattendance.server.plist
# to stop it later:
launchctl unload ~/Library/LaunchAgents/com.qrattendance.server.plist
```

Replace `/path/to/qr_scanner` and the python path with the real values, and
prefer running `launchctl unload` before upgrading the code.

## Day-to-day operations

```bash
# start (manual, in a Terminal window / tmux session)
conda activate qr-attendance && python run.py

# stop the manual instance
Ctrl-C     (or kill $(cat scanner.pid))

# remove the environment entirely (e.g. to rebuild from scratch)
conda deactivate && conda env remove -n qr-attendance
```

Troubleshooting:

- **"TLS CERTIFICATES NOT FOUND"** → step 4 above.
- **`CondaEnvException: Environment already exists`** → the env was created
  before; run `conda activate qr-attendance`, or recreate it with
  `conda env remove -n qr-attendance && conda env create -f environment.yml`.
- **`conda: command not found`** → conda isn't initialized in that shell; run
  `source ~/miniforge3/etc/profile.d/conda.sh` (or `conda init` once and
  restart the terminal).
- **Mac's Internet Sharing is "on" but no network appears** → on macOS 26/27
  the old Internet Sharing stack has been reworked and often silently fails
  (toggle on, no `bridge100`, no daemon — `launchctl print
  system/com.apple.InternetSharing` says the service doesn't exist). This is
  an OS-level regression, not a config problem: use the iPhone Personal
  Hotspot topology instead (step 3, Option A). On older macOS: reboot and
  re-enable, set channel 11 (2.4 GHz), and toggle the Mac's Wi-Fi off/on
  after enabling.
- **Certificate error on devices but the Mac loads the page fine** → see
  **"Troubleshooting: certificate errors"** below.
- **Devices connect but page won't load** → the device is on the classroom
  network (not cellular or another Wi-Fi), and the Mac firewall allows
  Python (step 6). If the Mac loads the page but phones can't, it's the
  firewall.
- **Phones can't open the page** → check the device is on the classroom
  network, the Mac firewall allows Python, and the CA was trusted (step 7).
- **Certificate warning in Safari on the Mac** → also install and trust
  `ca.crt` on the Mac, or visit `https://localhost:8443` and accept the
  exception.
- **Dashboard says "No class is being tracked"** → pick a class on the admin
  dashboard; scanner devices pick this up within seconds.

## Troubleshooting: certificate errors

**What it looks like:** Safari/Chrome on a *phone* shows a certificate
warning ("this server's identity cannot be verified") or refuses to connect,
but the Mac itself loads the page fine.

1. **Read what `python run.py` printed.** A scanner URL marked
   `NOT in the certificate` means the Mac is on an address the certificate
   doesn't cover (only possible outside the iPhone/Mac hotspot ranges). Run
   the `sh scripts/make_certs.sh <address>` command it suggests and restart.
   A `WARNING ... expires` / `EXPIRED` line means: run
   `sh scripts/make_certs.sh` and restart.
2. **Check what the certificate covers:**
   ```bash
   openssl x509 -in certs/server.crt -noout -text | grep -A2 "Subject Alternative Name"
   ```
   A certificate made with the old manual recipe only lists one IP; re-run
   `sh scripts/make_certs.sh` once to get the version that covers every
   hotspot address. It keeps your CA, so phones stay set up.
3. **The phone trusts a different CA.** If you ever deleted `certs/ca.*` or
   set up on another laptop, re-download `https://<mac-address>:8443/ca.crt`
   on that phone and trust it again (step 7).

**If it's not the certificate**, walk this chain in order:

| Symptom | Likely cause | Check |
|---|---|---|
| Mac itself can't load `https://<ip>:8443` | server not running | `ps aux \| grep run.py`; start it |
| Mac loads via `127.0.0.1` but not its LAN IP | server bound to wrong host | restart with default `QR_HOST` (`0.0.0.0`) |
| Mac loads fine, device times out (no cert warning at all) | firewall or wrong network | device is on the classroom Wi-Fi? firewall allows Python? (step 6) |
| Device gets cert warning but IP matches the cert | the device trusted a *different/old* CA | re-download `https://<ip>:8443/ca.crt` on that device (step 7) |
