#!/usr/bin/env python3
from flask import Flask, render_template_string, request, redirect, url_for
import os

# Poskusimo uvoziti Motor_Controls
try:
    from Motor_Controls import (
        start_motor,
        stop_all_motors,
        set_frequency,
        get_status_dict,
        usb_status_dict,
        MOTOR_PORTS,
    )
    CONTROLS_AVAILABLE = True
    MOTOR_ERROR = None
except Exception as e:
    # Če je karkoli narobe z Motor_Controls (ni USB, sintaksna napaka, modul manjka),
    # UI se vseeno odpre, samo akcije ne delajo.
    CONTROLS_AVAILABLE = False
    MOTOR_ERROR = str(e)

    # Fallback porti – enaki kot v Motor_Controls configu
    MOTOR_PORTS = {
        1: "/dev/ttyUSB0",
        2: "/dev/ttyUSB1",
        3: "/dev/ttyUSB2",
    }

    def usb_status_dict():
        return {m_id: os.path.exists(port) for m_id, port in MOTOR_PORTS.items()}

    def get_status_dict(m_id: int):
        # Vrne "prazne" statuse, da se UI lahko izriše
        return {
            "set_freq_hz": None,
            "out_freq_hz": None,
            "current_a": None,
            "voltage_v": None,
            "rpm": None,
        }

    def start_motor(m_id: int):
        # nič – kontrola ni na voljo
        pass

    def stop_all_motors():
        # nič – kontrola ni na voljo
        pass

    def set_frequency(m_id: int, hz: float):
        # nič – kontrola ni na voljo
        pass


app = Flask(__name__)

TEMPLATE = """
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>VFD Controller</title>
  <style>
    :root {
      --bg: #0f172a;
      --bg-card: #111827;
      --bg-card-soft: #020617;
      --border-subtle: #1f2937;
      --accent: #3b82f6;
      --accent-soft: rgba(59,130,246,0.12);
      --accent-strong: #2563eb;
      --text: #e5e7eb;
      --text-soft: #9ca3af;
      --danger: #ef4444;
      --danger-soft: rgba(248,113,113,0.12);
      --success: #22c55e;
      --success-soft: rgba(34,197,94,0.12);
      --shadow-soft: 0 18px 40px rgba(15,23,42,0.6);
      --radius-lg: 14px;
      --radius-pill: 999px;
    }

    * { box-sizing: border-box; }

    body {
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif;
      margin: 0;
      padding: 0;
      background: radial-gradient(circle at top, #1e293b 0, #020617 55%, #000 100%);
      color: var(--text);
    }

    .page {
      min-height: 100vh;
      display: flex;
      flex-direction: column;
    }

    .topbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 14px 26px;
      background: rgba(15,23,42,0.96);
      border-bottom: 1px solid var(--border-subtle);
      backdrop-filter: blur(18px);
      position: sticky;
      top: 0;
      z-index: 20;
    }

    .topbar-left {
      display: flex;
      align-items: center;
      gap: 10px;
    }

    .logo-dot {
      width: 28px;
      height: 28px;
      border-radius: 10px;
      background: conic-gradient(from 220deg, #22c55e, #3b82f6, #a855f7, #22c55e);
      padding: 3px;
    }

    .logo-dot-inner {
      width: 100%;
      height: 100%;
      border-radius: 8px;
      background: #020617;
    }

    .top-title {
      font-size: 18px;
      font-weight: 600;
      letter-spacing: 0.03em;
    }

    .top-subtitle {
      font-size: 11px;
      color: var(--text-soft);
    }

    .topbar-right {
      display: flex;
      align-items: center;
      gap: 10px;
      font-size: 12px;
    }

    .badge {
      border-radius: var(--radius-pill);
      padding: 4px 10px;
      font-size: 12px;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      border: 1px solid transparent;
    }

    .badge-ok {
      background: var(--success-soft);
      color: var(--success);
      border-color: rgba(34,197,94,0.3);
    }

    .badge-error {
      background: var(--danger-soft);
      color: var(--danger);
      border-color: rgba(248,113,113,0.35);
    }

    .badge-dot {
      width: 7px;
      height: 7px;
      border-radius: 50%;
      background: currentColor;
    }

    .content {
      padding: 22px;
      max-width: 1300px;
      margin: 0 auto 30px;
      width: 100%;
    }

    h2 {
      margin-top: 22px;
      margin-bottom: 10px;
      font-size: 16px;
      font-weight: 600;
      letter-spacing: 0.04em;
      text-transform: uppercase;
      color: var(--text-soft);
    }

    .grid {
      display: flex;
      flex-wrap: wrap;
      gap: 18px;
      margin-bottom: 16px;
    }

    .card {
      background: radial-gradient(circle at top left, rgba(148,163,184,0.12), transparent 55%),
                  linear-gradient(to bottom right, var(--bg-card), var(--bg-card-soft));
      border-radius: var(--radius-lg);
      border: 1px solid rgba(148,163,184,0.15);
      padding: 14px 14px 12px;
      box-shadow: var(--shadow-soft);
      flex: 1 1 240px;
      max-width: 340px;
      min-width: 240px;
    }

    .card-header {
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      margin-bottom: 8px;
    }

    .card-title {
      font-weight: 600;
      font-size: 15px;
    }

    .card-subtitle {
      font-size: 11px;
      color: var(--text-soft);
    }

    .usb-status-chip {
      border-radius: var(--radius-pill);
      padding: 3px 9px;
      font-size: 11px;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      border: 1px solid rgba(148,163,184,0.35);
      background: rgba(15,23,42,0.9);
    }

    .usb-ok {
      color: var(--success);
    }

    .usb-bad {
      color: var(--danger);
    }

    .usb-lamp {
      width: 7px;
      height: 7px;
      border-radius: 50%;
      background: currentColor;
    }

    .port-label {
      font-size: 11px;
      color: var(--text-soft);
      margin-top: 2px;
    }

    .row {
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      align-items: center;
      margin-top: 6px;
      margin-bottom: 4px;
    }

    .btn {
      padding: 6px 12px;
      border-radius: 999px;
      border: 1px solid rgba(148,163,184,0.4);
      background: radial-gradient(circle at top, rgba(148,163,184,0.25), rgba(15,23,42,0.95));
      color: var(--text);
      font-size: 12px;
      cursor: pointer;
      transition: all 0.13s ease-out;
      text-transform: uppercase;
      letter-spacing: 0.06em;
    }

    .btn:hover:not(:disabled) {
      transform: translateY(-1px);
      box-shadow: 0 14px 30px rgba(15,23,42,0.7);
      border-color: rgba(209,213,219,0.8);
    }

    .btn:disabled {
      opacity: 0.45;
      cursor: default;
      box-shadow: none;
    }

    .btn-primary {
      border-color: rgba(59,130,246,0.8);
      background: radial-gradient(circle at top, rgba(59,130,246,0.6), rgba(15,23,42,1));
      color: #e5f0ff;
    }

    .btn-danger {
      border-color: rgba(248,113,113,0.8);
      background: radial-gradient(circle at top, rgba(248,113,113,0.6), rgba(15,23,42,1));
      color: #fee2e2;
    }

    .btn-ghost {
      background: transparent;
      border-style: dashed;
      border-color: rgba(148,163,184,0.5);
      color: var(--text-soft);
    }

    .field-number {
      padding: 5px 8px;
      border-radius: 999px;
      border: 1px solid rgba(148,163,184,0.5);
      background: rgba(15,23,42,0.9);
      color: var(--text);
      font-size: 12px;
      width: 80px;
      text-align: center;
    }

    .field-number:focus {
      outline: none;
      border-color: rgba(59,130,246,0.9);
      box-shadow: 0 0 0 1px rgba(59,130,246,0.7);
    }

    .stats {
      border-top: 1px solid rgba(148,163,184,0.2);
      margin-top: 8px;
      padding-top: 6px;
      font-size: 12px;
      color: var(--text-soft);
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 2px 12px;
    }

    .stats-label {
      text-transform: uppercase;
      font-size: 10px;
      letter-spacing: 0.1em;
      color: rgba(148,163,184,0.85);
    }

    .stats-value {
      font-size: 12px;
      color: var(--text);
    }

    .error-banner {
      margin: 14px 0;
      padding: 10px 12px;
      border-radius: var(--radius-lg);
      background: var(--danger-soft);
      border: 1px solid rgba(248,113,113,0.5);
      color: #fecaca;
      font-size: 12px;
    }

    @media (max-width: 720px) {
      .topbar {
        flex-direction: column;
        align-items: flex-start;
        gap: 6px;
      }
      .content {
        padding: 14px;
      }
    }
  </style>
</head>
<body>

<div class="page">
  <div class="topbar">
    <div class="topbar-left">
      <div class="logo-dot">
        <div class="logo-dot-inner"></div>
      </div>
      <div>
        <div class="top-title">VFD MOTOR CONTROL</div>
        <div class="top-subtitle">Raspberry Pi · RS485 · 3× SU-300</div>
      </div>
    </div>
    <div class="topbar-right">
      {% if controls_available %}
        <span class="badge badge-ok">
          <span class="badge-dot"></span>
          Motor_Controls OK
        </span>
      {% else %}
        <span class="badge badge-error">
          <span class="badge-dot"></span>
          Motor_Controls ERROR
        </span>
      {% endif %}
    </div>
  </div>

  <div class="content">

    {% if not controls_available %}
      <div class="error-banner">
        <strong>Motor_Controls ni na voljo</strong> – UI deluje v "read-only" načinu, gumbi so onemogočeni.<br>
        Napaka Python modula: {{ motor_error }}
      </div>
    {% endif %}

    <h2>USB status</h2>
    <div class="grid">
      {% for mid, ok in usb.items() %}
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">USB Motor {{mid}}</div>
              <div class="card-subtitle">RS485 adapter</div>
            </div>
            <div class="usb-status-chip {{ 'usb-ok' if ok else 'usb-bad' }}">
              <span class="usb-lamp"></span>
              <span>{{ 'ONLINE' if ok else 'OFFLINE' }}</span>
            </div>
          </div>
          <div class="port-label">{{ ports[mid] }}</div>
        </div>
      {% endfor %}
    </div>

    <h2>Globalno upravljanje</h2>
    <div class="grid">
      <div class="card" style="max-width: 420px;">
        <div class="card-header">
          <div>
            <div class="card-title">Globalni nadzor</div>
            <div class="card-subtitle">Vsi 3 motorji hkrati</div>
          </div>
        </div>
        <div class="row">
          <form method="post" action="{{ url_for('handle_action') }}">
            <input type="hidden" name="action" value="start_all">
            <button class="btn btn-primary" type="submit" {% if not controls_available %}disabled{% endif %}>
              START ALL
            </button>
          </form>
          <form method="post" action="{{ url_for('handle_action') }}">
            <input type="hidden" name="action" value="stop_all">
            <button class="btn btn-danger" type="submit" {% if not controls_available %}disabled{% endif %}>
              STOP ALL
            </button>
          </form>
          <form method="get" action="{{ url_for('index') }}">
            <button class="btn btn-ghost" type="submit">REFRESH STATUS</button>
          </form>
        </div>
      </div>
    </div>

    <h2>Motorji</h2>
    <div class="grid">
      {% for mid, st in statuses.items() %}
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Motor {{mid}}</div>
              <div class="card-subtitle">Posamezno upravljanje</div>
            </div>
          </div>

          <div class="row">
            <form method="post" action="{{ url_for('handle_action') }}">
              <input type="hidden" name="action" value="start_one">
              <input type="hidden" name="motor_id" value="{{mid}}">
              <button class="btn btn-primary" type="submit" {% if not controls_available %}disabled{% endif %}>
                START
              </button>
            </form>

            <form method="post" action="{{ url_for('handle_action') }}">
              <input type="hidden" name="action" value="stop_one">
              <input type="hidden" name="motor_id" value="{{mid}}">
              <button class="btn btn-danger" type="submit" {% if not controls_available %}disabled{% endif %}>
                STOP
              </button>
            </form>
          </div>

          <div class="row">
            <form method="post" action="{{ url_for('handle_action') }}">
              <input type="hidden" name="action" value="freq_down">
              <input type="hidden" name="motor_id" value="{{mid}}">
              <button class="btn" type="submit" {% if not controls_available %}disabled{% endif %}>
                − 1 Hz
              </button>
            </form>

            <form method="post" action="{{ url_for('handle_action') }}">
              <input type="hidden" name="action" value="freq_up">
              <input type="hidden" name="motor_id" value="{{mid}}">
              <button class="btn" type="submit" {% if not controls_available %}disabled{% endif %}>
                + 1 Hz
              </button>
            </form>

            <form method="post" action="{{ url_for('handle_action') }}">
              <input type="hidden" name="action" value="setfreq">
              <input type="hidden" name="motor_id" value="{{mid}}">
              <input class="field-number" type="number" step="0.1" name="hz"
                     value="{{ st.set_freq_hz or 0 }}" {% if not controls_available %}disabled{% endif %}>
              <button class="btn" type="submit" {% if not controls_available %}disabled{% endif %}>
                SET Hz
              </button>
            </form>
          </div>

          <div class="stats">
            <div>
              <div class="stats-label">SET FREQ</div>
              <div class="stats-value">
                {{ '%.2f'|format(st.set_freq_hz) if st.set_freq_hz is not none else '-' }} Hz
              </div>
            </div>
            <div>
              <div class="stats-label">OUT FREQ</div>
              <div class="stats-value">
                {{ '%.2f'|format(st.out_freq_hz) if st.out_freq_hz is not none else '-' }} Hz
              </div>
            </div>
            <div>
              <div class="stats-label">RPM</div>
              <div class="stats-value">
                {{ '%.0f'|format(st.rpm) if st.rpm is not none else '-' }} obr/min
              </div>
            </div>
            <div>
              <div class="stats-label">CURRENT</div>
              <div class="stats-value">
                {{ '%.1f'|format(st.current_a) if st.current_a is not none else '-' }} A
              </div>
            </div>
            <div>
              <div class="stats-label">VOLTAGE</div>
              <div class="stats-value">
                {{ '%.1f'|format(st.voltage_v) if st.voltage_v is not none else '-' }} V
              </div>
            </div>
          </div>

        </div>
      {% endfor %}
    </div>

  </div>
</div>

</body>
</html>
"""

@app.route("/", methods=["GET"])
def index():
    statuses = {mid: get_status_dict(mid) for mid in (1, 2, 3)}
    usb = usb_status_dict()
    ports = MOTOR_PORTS
    return render_template_string(
        TEMPLATE,
        statuses=statuses,
        usb=usb,
        ports=ports,
        controls_available=CONTROLS_AVAILABLE,
        motor_error=MOTOR_ERROR,
    )


@app.route("/action", methods=["POST"])
def handle_action():
    if not CONTROLS_AVAILABLE:
        # Če Motor_Controls ne deluje, ne izvajamo akcij, samo refresh
        return redirect(url_for("index"))

    action = request.form.get("action")
    motor_id_raw = request.form.get("motor_id")
    hz_raw = request.form.get("hz")

    motor_id = None
    if motor_id_raw is not None:
        try:
            motor_id = int(motor_id_raw)
        except ValueError:
            motor_id = None

    if action == "start_all":
        for mid in (1, 2, 3):
            start_motor(mid)

    elif action == "stop_all":
        stop_all_motors()

    elif action == "start_one" and motor_id in (1, 2, 3):
        start_motor(motor_id)

    elif action == "stop_one" and motor_id in (1, 2, 3):
        # Zaščita: ustavi vse
        stop_all_motors()

    elif action in ("freq_up", "freq_down") and motor_id in (1, 2, 3):
        st = get_status_dict(motor_id)
        cur = st["set_freq_hz"] or 0.0
        step = 1.0
        if action == "freq_up":
            new_hz = cur + step
        else:
            new_hz = cur - step
        set_frequency(motor_id, new_hz)

    elif action == "setfreq" and motor_id in (1, 2, 3) and hz_raw is not None:
        try:
            val = float(hz_raw)
            set_frequency(motor_id, val)
        except ValueError:
            pass

    return redirect(url_for("index"))


if __name__ == "__main__":
    # teci na vseh IP-jih, port 5000
    app.run(host="0.0.0.0", port=5000, debug=False)