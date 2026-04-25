#!/usr/bin/env python3
from flask import Flask, render_template, jsonify
import sqlite3
from pathlib import Path

app = Flask(__name__)
DB = Path(__file__).parent / 'wardriver.db'

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/stats')
def stats():
    con = db()
    total     = con.execute("SELECT COUNT(*) FROM unique_networks").fetchone()[0]
    sightings = con.execute("SELECT COUNT(*) FROM networks").fetchone()[0]
    sessions  = con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    open_nets = con.execute("""
        SELECT COUNT(*) FROM unique_networks
        WHERE crypt IS NULL OR crypt = '' OR crypt = 'Open'
    """).fetchone()[0]
    con.close()
    return jsonify(total=total, sightings=sightings, sessions=sessions, open_nets=open_nets)

@app.route('/api/encryption')
def encryption():
    con = db()
    rows = con.execute("""
        SELECT
            CASE
                WHEN crypt LIKE '%WPA3%' THEN 'WPA3'
                WHEN crypt LIKE '%WPA2%' THEN 'WPA2'
                WHEN crypt LIKE '%WPA%'  THEN 'WPA'
                WHEN crypt LIKE '%WEP%'  THEN 'WEP'
                WHEN crypt IS NULL OR crypt = '' OR crypt = 'Open' THEN 'Open'
                ELSE 'Other'
            END as enc,
            COUNT(*) as cnt
        FROM unique_networks
        GROUP BY enc
        ORDER BY cnt DESC
    """).fetchall()
    con.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/channels')
def channels():
    con = db()
    rows = con.execute("""
        SELECT channel, COUNT(*) as cnt
        FROM unique_networks
        WHERE channel IS NOT NULL
        GROUP BY channel
        ORDER BY channel
    """).fetchall()
    con.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/sessions')
def sessions():
    con = db()
    rows = con.execute("""
        SELECT s.filename, s.date, s.count,
               MIN(n.rssi) as min_rssi, MAX(n.rssi) as max_rssi, AVG(n.rssi) as avg_rssi
        FROM sessions s
        JOIN networks n ON n.session = s.filename
        GROUP BY s.filename
        ORDER BY s.date
    """).fetchall()
    con.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/top_ssids')
def top_ssids():
    con = db()
    rows = con.execute("""
        SELECT ssid, COUNT(*) as cnt
        FROM unique_networks
        WHERE ssid IS NOT NULL AND ssid != ''
        GROUP BY ssid
        ORDER BY cnt DESC
        LIMIT 20
    """).fetchall()
    con.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/rssi_dist')
def rssi_dist():
    con = db()
    rows = con.execute("""
        SELECT
            (CAST(rssi AS INTEGER) / 10) * 10 as bucket,
            COUNT(*) as cnt
        FROM unique_networks
        WHERE rssi IS NOT NULL
        GROUP BY bucket
        ORDER BY bucket
    """).fetchall()
    con.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/points')
def points():
    con = db()
    rows = con.execute("""
        SELECT lat, lon, ssid, mac, crypt, channel, rssi, manuf
        FROM unique_networks
        WHERE lat IS NOT NULL AND lon IS NOT NULL
    """).fetchall()
    con.close()
    return jsonify([list(r) for r in rows])

if __name__ == '__main__':
    app.run(debug=False, port=5050)
