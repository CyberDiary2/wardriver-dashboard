#!/usr/bin/env python3
"""
import new .kismet sessions from the Pi into wardriver.db.
skips sessions already in the database.
usage: python3 import.py [extracted.csv]
  - if no csv given, connects to the Pi, extracts new sessions, and imports them.
  - if a csv path is given, imports directly from that file.
"""

import csv, json, os, sqlite3, subprocess, sys, tempfile
from pathlib import Path

DB   = Path(__file__).parent / 'wardriver.db'
SSH  = ['ssh', '-i', str(Path.home() / '.ssh/greencloud'), 'ops@192.168.0.104']
LOGS = '/home/ops/kismet-logs'

SCHEMA = """
    CREATE TABLE IF NOT EXISTS networks (
        id      INTEGER PRIMARY KEY AUTOINCREMENT,
        mac     TEXT NOT NULL,
        ssid    TEXT,
        crypt   TEXT,
        channel INTEGER,
        rssi    REAL,
        lat     REAL,
        lon     REAL,
        manuf   TEXT,
        session TEXT
    );
    CREATE TABLE IF NOT EXISTS sessions (
        filename TEXT PRIMARY KEY,
        date     TEXT,
        count    INTEGER DEFAULT 0
    );
    CREATE INDEX IF NOT EXISTS idx_mac   ON networks(mac);
    CREATE INDEX IF NOT EXISTS idx_crypt ON networks(crypt);
    CREATE INDEX IF NOT EXISTS idx_sess  ON networks(session);
"""

VIEW = """
    DROP VIEW IF EXISTS unique_networks;
    CREATE VIEW unique_networks AS
    SELECT mac, ssid, crypt, channel, manuf,
           MAX(rssi) as rssi, lat, lon
    FROM networks
    GROUP BY mac;
"""

EXTRACT_PY = r"""
import sqlite3, json, csv, glob, os, sys

already = set(sys.argv[1].split(',')) if sys.argv[1] else set()

out = csv.writer(sys.stdout)
out.writerow(['mac','ssid','crypt','channel','rssi','lat','lon','manuf','session'])

written = 0
for path in sorted(glob.glob('{logs}/*.kismet')):
    session = os.path.basename(path)
    if session in already:
        continue
    try:
        con = sqlite3.connect(path)
        rows = con.execute("SELECT device FROM devices WHERE type='Wi-Fi AP'").fetchall()
        con.close()
    except Exception as e:
        print(f'skip {{session}}: {{e}}', file=sys.stderr)
        continue
    for (blob,) in rows:
        try:
            d   = json.loads(blob)
            loc = d.get('kismet.device.base.location', {{}})
            avg = loc.get('kismet.common.location.avg_loc', {{}})
            gp  = avg.get('kismet.common.location.geopoint', [])
            if len(gp) < 2 or not gp[0] or not gp[1]:
                continue
            lon, lat = gp[0], gp[1]
            rssi  = d.get('kismet.device.base.signal', {{}}).get('kismet.common.signal.last_signal')
            dot11 = d.get('dot11.device', {{}})
            ssids = dot11.get('dot11.device.advertised_ssid_map', [])
            ssid  = ''
            if isinstance(ssids, list) and ssids:
                ssid = ssids[0].get('dot11.advertisedssid.ssid', '') or ''
            elif isinstance(ssids, dict) and ssids:
                ssid = next(iter(ssids.values())).get('dot11.advertisedssid.ssid', '') or ''
            out.writerow([
                d.get('kismet.device.base.macaddr',''),
                ssid,
                d.get('kismet.device.base.crypt',''),
                d.get('kismet.device.base.channel',''),
                rssi, lat, lon,
                d.get('kismet.device.base.manuf',''),
                session,
            ])
            written += 1
        except Exception:
            pass

print(f'extracted {{written}} rows', file=sys.stderr)
""".format(logs=LOGS)


def init_db(con):
    con.executescript(SCHEMA)
    try:
        con.executescript(VIEW)
    except Exception:
        pass


def already_imported(con):
    rows = con.execute("SELECT filename FROM sessions").fetchall()
    return {r[0] for r in rows}


def import_csv(con, path):
    new_sessions = {}
    rows = []
    with open(path, newline='') as f:
        for row in csv.DictReader(f):
            try:
                rows.append((
                    row['mac'], row['ssid'] or None, row['crypt'] or None,
                    int(row['channel']) if row['channel'] else None,
                    float(row['rssi']) if row['rssi'] else None,
                    float(row['lat']), float(row['lon']),
                    row['manuf'] or None, row['session'],
                ))
                new_sessions[row['session']] = new_sessions.get(row['session'], 0) + 1
            except (ValueError, KeyError):
                pass

    if not rows:
        return 0

    con.executemany(
        "INSERT INTO networks (mac,ssid,crypt,channel,rssi,lat,lon,manuf,session) VALUES (?,?,?,?,?,?,?,?,?)",
        rows
    )
    for fname, count in new_sessions.items():
        date = fname[7:17] if len(fname) > 17 else ''
        con.execute("INSERT OR REPLACE INTO sessions(filename,date,count) VALUES(?,?,?)",
                    (fname, date, count))
    con.commit()
    con.executescript(VIEW)
    return len(rows)


def fetch_from_pi(already):
    already_arg = ','.join(already) if already else ''
    cmd = SSH + ['python3', '-', already_arg]
    print('connecting to pi...')
    result = subprocess.run(cmd, input=EXTRACT_PY, capture_output=True, text=True, timeout=300)
    if result.returncode != 0 and not result.stdout.strip():
        print(f'pi error:\n{result.stderr}', file=sys.stderr)
        sys.exit(1)
    for line in result.stderr.strip().splitlines():
        print(f'  pi: {line}')
    tmp = tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False)
    tmp.write(result.stdout)
    tmp.close()
    return tmp.name


def main():
    con = sqlite3.connect(DB)
    init_db(con)

    if len(sys.argv) > 1:
        csv_path = sys.argv[1]
        print(f'importing from {csv_path}...')
    else:
        already = already_imported(con)
        print(f'db has {len(already)} sessions already imported')
        csv_path = fetch_from_pi(already)

    n = import_csv(con, csv_path)

    total   = con.execute("SELECT COUNT(*) FROM networks").fetchone()[0]
    unique  = con.execute("SELECT COUNT(*) FROM unique_networks").fetchone()[0]
    nsess   = con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    con.close()

    if len(sys.argv) <= 1:
        os.unlink(csv_path)

    print(f'\ndone — {n:,} new rows imported')
    print(f'db:    {unique:,} unique networks  |  {total:,} total sightings  |  {nsess} sessions')


if __name__ == '__main__':
    main()
