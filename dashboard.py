"""
PhysioLens — Phase 3: Browser Dashboard
==========================================
Run
---
    python dashboard.py

Then open http://127.0.0.1:8050 on the exhibition monitor
(fullscreen the browser with F11 for the booth display).

What this replaces
-------------------
main.py's cv2.imshow() OpenCV window -> a proper, professional
browser dashboard: big readable stat cards, colour-coded gauges,
a live scrolling waveform, and the annotated camera feed side by
side. Same underlying Phase 1 + Phase 2 pipeline, zero changes to
core/camera.py, face_detector.py, signal_processor.py, biometrics.py.

Everything still runs 100% offline — Dash serves its own JS/CSS
locally, no CDN or internet connection required at the venue.
"""

import os
import io
import base64
import uuid

import dash
from dash import html, dcc, Output, Input, State, no_update
from dash.exceptions import PreventUpdate
import plotly.graph_objects as go
from flask import send_from_directory

from core.dashboard_worker import DashboardWorker
from core.card_generator import generate_card
from core.qr_util import make_qr_image, get_local_ip, qrcode_available
from core import accounts as accounts_mod
from core.session_recorder import list_sessions
from config import FEEDBACK_URL

# ─────────────────────────────────────────────────────────────
# THEME
# ─────────────────────────────────────────────────────────────

BG        = "#0b0f14"
PANEL     = "#141a22"
BORDER    = "#232c38"
TEXT      = "#e7edf5"
SUBTEXT   = "#7d8ba0"
ACCENT    = "#00e0a8"
GREEN     = "#1fd67a"
YELLOW    = "#f5b942"
RED       = "#f2495c"
GREY      = "#3a4657"

ZONE_COLOR = {"LOW": GREEN, "NORMAL": GREEN, "HIGH": RED, "MEDIUM": YELLOW,
              "ELEVATED": RED, "FOCUSED": GREEN, None: GREY}

UPDATE_MS = 250   # dashboard refresh interval
PORT = 8050

CARDS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output_cards")
os.makedirs(CARDS_DIR, exist_ok=True)

worker = DashboardWorker()
worker.start()

app = dash.Dash(__name__)
app.title = "PhysioLens"


# Serve generated cards for QR-code download over the exhibition LAN.
@app.server.route("/card/<path:filename>")
def _serve_card(filename):
    return send_from_directory(CARDS_DIR, filename)


# ─────────────────────────────────────────────────────────────
# SMALL UI BUILDERS
# ─────────────────────────────────────────────────────────────

def stat_card(card_id, label):
    return html.Div(
        [
            html.Div(label, className="stat-label"),
            html.Div("--", id=f"{card_id}-value", className="stat-value"),
            html.Div("", id=f"{card_id}-sub", className="stat-sub"),
        ],
        className="stat-card",
        id=f"{card_id}-card",
    )


def gauge_figure(value, min_v, max_v, color, suffix=""):
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=value if value is not None else min_v,
            number={"suffix": suffix, "font": {"color": TEXT, "size": 36}},
            gauge={
                "axis": {"range": [min_v, max_v], "tickcolor": SUBTEXT,
                          "tickfont": {"color": SUBTEXT}},
                "bar": {"color": color},
                "bgcolor": PANEL,
                "borderwidth": 0,
                "steps": [{"range": [min_v, max_v], "color": "#1b222c"}],
            },
        )
    )
    fig.update_layout(
        paper_bgcolor=PANEL,
        font={"color": TEXT},
        height=220,
        margin=dict(l=20, r=20, t=30, b=10),
    )
    return fig


def waveform_figure(waveform):
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            y=waveform if waveform else [0],
            mode="lines",
            line=dict(color=ACCENT, width=2),
            fill="tozeroy",
            fillcolor="rgba(0,224,168,0.08)",
        )
    )
    fig.update_layout(
        paper_bgcolor=PANEL,
        plot_bgcolor=PANEL,
        height=200,
        margin=dict(l=10, r=10, t=10, b=10),
        xaxis=dict(visible=False),
        yaxis=dict(visible=False),
        showlegend=False,
    )
    return fig


# ─────────────────────────────────────────────────────────────
# LAYOUT
# ─────────────────────────────────────────────────────────────

MAIN_LAYOUT = html.Div(
    [
        dcc.Interval(id="tick", interval=UPDATE_MS, n_intervals=0),

        html.Div(
            [
                html.Div(
                    [
                        html.Span("PhysioLens", className="brand"),
                        html.Span("Real-Time Biometric Monitor", className="brand-sub"),
                    ],
                    className="brand-block",
                ),
                html.Div(
                    [
                        dcc.Checklist(
                            id="sound-toggle",
                            options=[{
                                "label": " Audible heartbeat",
                                "value": "on",
                                "disabled": not worker.sound_supported,
                            }],
                            value=[],
                            className="sound-toggle",
                        ),
                        html.Div(id="status-dot", className="status-dot"),
                        html.Span(id="status-text", children="Initialising…", className="status-text"),
                        html.Span(id="fps-text", children="", className="fps-text"),
                    ],
                    className="status-block",
                ),
            ],
            className="header",
        ),

        html.Div(
            [
                # left: camera feed
                html.Div(
                    [
                        html.Img(id="camera-feed", className="camera-img"),
                        html.Div(id="calib-banner", className="calib-banner"),
                    ],
                    className="camera-panel",
                ),

                # right: stats + gauges
                html.Div(
                    [
                        html.Div(
                            [
                                stat_card("bpm", "HEART RATE"),
                                stat_card("stress", "STRESS (HRV)"),
                                stat_card("resp", "RESPIRATION"),
                                stat_card("attention", "ATTENTION"),
                                stat_card("fatigue", "FATIGUE"),
                            ],
                            className="stat-row",
                        ),
                        html.Div(
                            [
                                dcc.Graph(id="bpm-gauge", config={"displayModeBar": False}),
                                dcc.Graph(id="stress-gauge", config={"displayModeBar": False}),
                            ],
                            className="gauge-row",
                        ),
                        html.Div(
                            [
                                html.Div("LIVE rPPG WAVEFORM", className="panel-title"),
                                dcc.Graph(id="waveform", config={"displayModeBar": False}),
                            ],
                            className="waveform-panel",
                        ),
                        html.Div(
                            [
                                html.Div("SIGNAL QUALITY", className="panel-title"),
                                html.Div(
                                    html.Div(id="quality-fill", className="quality-fill"),
                                    className="quality-track",
                                ),
                            ],
                            className="quality-panel",
                        ),
                    ],
                    className="right-panel",
                ),
            ],
            className="body-grid",
        ),

        html.Div(
            [
                html.Div(
                    [
                        html.Div("PHYSIOLOGICAL IDENTITY CARD", className="panel-title"),
                        html.Button("Generate My Card", id="generate-btn", className="generate-btn"),
                        html.Div(id="card-status", className="card-status"),
                    ],
                    className="card-controls",
                ),
                html.Div(
                    [
                        html.Img(id="card-preview", className="card-preview-img"),
                        html.Div(
                            [
                                html.Img(id="qr-preview", className="qr-img"),
                                html.Div("Scan to download", id="qr-caption", className="qr-caption"),
                            ],
                            id="qr-block",
                            className="qr-block",
                        ),
                    ],
                    className="card-output-row",
                ),
            ],
            className="card-panel",
        ),
    ],
    className="app-root",
)


# ─────────────────────────────────────────────────────────────
# ACCOUNTS — guest mode + local register/login (core/accounts.py)
# ─────────────────────────────────────────────────────────────

AUTH_SCREEN = html.Div(
    [
        html.Div("PhysioLens", className="panel-title"),
        html.P("Sign in to attach your sessions and reports to your "
               "account — or try it instantly, no account needed.",
               className="card-status"),
        dcc.Input(id="login-username", placeholder="Username",
                  className="auth-input"),
        dcc.Input(id="login-password", placeholder="Password",
                  type="password", className="auth-input"),
        html.Button("Log in", id="login-btn", className="generate-btn"),
        html.Button("Try without login (guest)", id="guest-btn",
                    className="generate-btn"),
        html.Div(id="auth-msg", className="card-status"),
        html.Hr(),
        html.Div("Create account", className="panel-title"),
        dcc.Input(id="reg-name", placeholder="Your name",
                  className="auth-input"),
        dcc.Input(id="reg-username", placeholder="Choose a username",
                  className="auth-input"),
        dcc.Input(id="reg-email", placeholder="Email",
                  className="auth-input"),
        dcc.Input(id="reg-password", placeholder="Password (min 8 chars)",
                  type="password", className="auth-input"),
        html.Button("Create account", id="register-btn",
                    className="generate-btn"),
    ],
    id="auth-screen",
    className="card-panel",
)

SESSION_PANEL = html.Div(
    [
        html.Div("SESSIONS & REPORTS", className="panel-title"),
        html.Div(
            [
                html.Button("Save session & report", id="save-session-btn",
                            className="generate-btn"),
                html.Div(id="save-status", className="card-status"),
            ],
            className="card-controls",
        ),
        html.Div(id="sqi-line", className="card-status"),
        html.Div(id="history-list", className="card-status"),
        html.Div("EXHIBITION AUTO-CARD", className="panel-title"),
        html.Div(id="auto-card-status", className="card-status",
                 children="Auto-card: watching for a stable reading…"),
        html.Img(id="auto-card-preview", className="card-preview-img"),
    ],
    className="card-panel",
)

app.layout = html.Div(
    [
        dcc.Store(id="auth-store", data=None),
        AUTH_SCREEN,
        html.Div(
            [
                html.Div(
                    [
                        html.Span(id="whoami", className="status-text"),
                        html.Button("Log out", id="logout-btn",
                                    className="generate-btn"),
                    ],
                    className="header",
                ),
                MAIN_LAYOUT,
                SESSION_PANEL,
                html.Div(id="owner-sync", style={"display": "none"}),
            ],
            id="app-root",
            style={"display": "none"},
        ),
    ]
)


@app.callback(
    Output("auth-store", "data"),
    Output("auth-screen", "style"),
    Output("app-root", "style"),
    Output("auth-msg", "children"),
    Output("whoami", "children"),
    Input("login-btn", "n_clicks"),
    Input("register-btn", "n_clicks"),
    Input("guest-btn", "n_clicks"),
    Input("logout-btn", "n_clicks"),
    State("login-username", "value"),
    State("login-password", "value"),
    State("reg-name", "value"),
    State("reg-username", "value"),
    State("reg-email", "value"),
    State("reg-password", "value"),
    prevent_initial_call=True,
)
def auth_flow(login_clicks, register_clicks, guest_clicks, logout_clicks,
              username, password, rname, ruser, remail, rpass):
    import dash as _dash
    trigger = _dash.ctx.triggered_id
    show_auth = {"display": "block"}
    hide = {"display": "none"}

    if trigger == "logout-btn":
        worker.set_owner("guest")
        return None, show_auth, hide, "", ""

    if trigger == "guest-btn":
        user = accounts_mod.guest_user()
        worker.set_owner("guest")
        return user, hide, show_auth, "", "Trying as Guest"

    if trigger == "login-btn":
        ok, res = accounts_mod.authenticate(username or "", password or "")
        if not ok:
            return None, show_auth, hide, res, ""
        worker.set_owner(res["username"])
        return res, hide, show_auth, "", f"Signed in as {res['display_name']}"

    if trigger == "register-btn":
        ok, res = accounts_mod.register(ruser or "", rname or "",
                                        remail or "", rpass or "")
        if not ok:
            return None, show_auth, hide, res, ""
        user = {"username": res, "display_name": rname, "email": remail}
        worker.set_owner(res)
        return user, hide, show_auth, "", f"Signed in as {rname}"

    raise PreventUpdate


@app.callback(
    Output("save-status", "children"),
    Input("save-session-btn", "n_clicks"),
    prevent_initial_call=True,
)
def save_session(n_clicks):
    if not n_clicks:
        raise PreventUpdate
    files = worker.finish_session()
    if not files:
        return "Not enough data yet — sit in front of the camera a little longer."
    return f"Saved: {os.path.basename(files['json'])} · Report: {os.path.basename(files['report'])}"


@app.callback(
    Output("resp-value", "children"),
    Output("resp-sub", "children"),
    Output("sqi-line", "children"),
    Output("history-list", "children"),
    Output("auto-card-preview", "src"),
    Output("auto-card-status", "children"),
    Input("tick", "n_intervals"),
    Input("save-status", "children"),
    Input("auth-store", "data"),
)
def refresh_extra(_n, _save, auth):
    snap = worker.get_snapshot()
    resp_v = f"{snap['resp_rate']:.0f} /min" if snap.get("resp_rate") else "--"
    resp_sub = (snap.get("resp_zone") or (None,))[0] or "acquiring..."
    sqi_line = (f"Signal quality (SQI): {snap.get('sqi', 0) * 100:.0f}% "
                f"({snap.get('sqi_label', '')})"
                + (f" · PERCLOS {snap['perclos'] * 100:.0f}%"
                   if snap.get("perclos") is not None else "")
                + (" · DROWSINESS ALERT" if snap.get("drowsiness_alert") else ""))

    owner = (auth or {}).get("username", "guest")
    sessions = list_sessions(owner=owner)
    if sessions:
        rows = [html.Div(
            f"{x['started_at']} · {x['duration_sec']:g}s · "
            f"BPM avg {x['bpm']['avg']} · Resp avg {x['resp_rate']['avg']} · "
            f"{x['file']}")
            for x in sessions[:8]]
        history = [html.Div(f"Your saved sessions ({owner}):")] + rows
    else:
        history = f"No saved sessions yet for {owner}."

    ac = snap.get("auto_card")
    if ac:
        ac_src = f"/card/{ac['filename']}"
        ac_status = f"Auto-card generated at {ac['at']} — {ac['filename']}"
    else:
        ac_src = no_update
        ac_status = "Auto-card: watching for a stable reading…"

    return resp_v, resp_sub, sqi_line, history, ac_src, ac_status

# ─────────────────────────────────────────────────────────────
# CALLBACK — single interval drives every widget
# ─────────────────────────────────────────────────────────────

@app.callback(
    Output("camera-feed", "src"),
    Output("status-dot", "className"),
    Output("status-text", "children"),
    Output("fps-text", "children"),
    Output("calib-banner", "children"),
    Output("calib-banner", "style"),
    Output("calib-banner", "className"),
    Output("bpm-value", "children"),
    Output("bpm-sub", "children"),
    Output("bpm-card", "style"),
    Output("stress-value", "children"),
    Output("stress-sub", "children"),
    Output("stress-card", "style"),
    Output("attention-value", "children"),
    Output("attention-sub", "children"),
    Output("attention-card", "style"),
    Output("fatigue-value", "children"),
    Output("fatigue-sub", "children"),
    Output("fatigue-card", "style"),
    Output("bpm-gauge", "figure"),
    Output("stress-gauge", "figure"),
    Output("waveform", "figure"),
    Output("quality-fill", "style"),
    Input("tick", "n_intervals"),
)
def refresh(_n):
    snap = worker.get_snapshot()
    src = worker.get_frame_src()

    face = snap["face_detected"]
    status_class = "status-dot status-ok" if face else "status-dot status-wait"
    status_text = "Face locked" if face else "Looking for a face…"
    fps_text = f"{snap['fps']:.0f} fps"

    if snap.get("demo_active"):
        calib_children = "DEMO MODE — no visitor detected, showing sample data"
        calib_style = {"display": "block"}
        calib_class = "calib-banner calib-banner-demo"
    elif face and not snap["ear_calib_done"]:
        calib_children = "Calibrating personal baseline — hold still…"
        calib_style = {"display": "block"}
        calib_class = "calib-banner"
    else:
        calib_children = ""
        calib_style = {"display": "none"}
        calib_class = "calib-banner"

    def card_style(color):
        return {"borderColor": color}

    # BPM
    bpm = snap["bpm"]
    bpm_zone_label, _ = snap["bpm_zone"]
    bpm_color = ZONE_COLOR.get(bpm_zone_label, GREY)
    bpm_value = f"{bpm:.0f}" if bpm is not None else "--"
    bpm_sub = f"{bpm_zone_label} · BPM" if bpm_zone_label else "estimating…"

    # Stress
    sdnn = snap["sdnn"]
    stress_label, _ = snap["stress_label"]
    stress_color = ZONE_COLOR.get(stress_label, GREY)
    stress_value = stress_label if stress_label else "--"
    stress_sub = f"SDNN {sdnn:.0f} ms" if sdnn is not None else "estimating…"

    # Attention
    blink_rate = snap["blink_rate"]
    attn_label, _ = snap["attention_label"]
    attn_color = ZONE_COLOR.get(attn_label, GREY)
    attn_value = attn_label if attn_label else "--"
    attn_sub = f"{blink_rate:.0f} blinks/min" if blink_rate is not None else "observing…"

    # Fatigue
    fatigue_label, _ = snap["fatigue_label"]
    fatigue_color = ZONE_COLOR.get(fatigue_label, GREY)
    fatigue_value = fatigue_label if fatigue_label else "--"
    fatigue_sub = "vs personal baseline" if fatigue_label else "calibrating…"

    bpm_fig = gauge_figure(bpm, 40, 180, bpm_color, suffix=" bpm")
    stress_fig = gauge_figure(sdnn, 0, 100, stress_color, suffix=" ms")
    wave_fig = waveform_figure(snap["waveform"])

    quality_pct = max(0, min(100, snap["quality"] * 100))
    quality_color = GREEN if quality_pct > 60 else (YELLOW if quality_pct > 30 else RED)
    quality_style = {"width": f"{quality_pct:.0f}%", "backgroundColor": quality_color}

    return (
        src, status_class, status_text, fps_text,
        calib_children, calib_style, calib_class,
        bpm_value, bpm_sub, card_style(bpm_color),
        stress_value, stress_sub, card_style(stress_color),
        attn_value, attn_sub, card_style(attn_color),
        fatigue_value, fatigue_sub, card_style(fatigue_color),
        bpm_fig, stress_fig, wave_fig, quality_style,
    )


@app.callback(Output("sound-toggle", "value"), Input("sound-toggle", "value"))
def toggle_sound(value):
    worker.set_sound_enabled("on" in (value or []))
    return value


@app.callback(
    Output("card-preview", "src"),
    Output("qr-preview", "src"),
    Output("qr-block", "style"),
    Output("card-status", "children"),
    Input("generate-btn", "n_clicks"),
    prevent_initial_call=True,
)
def make_card(n_clicks):
    if not n_clicks:
        raise PreventUpdate

    snap = worker.get_snapshot()
    snap["feedback_url"] = FEEDBACK_URL or None
    img, card_id = generate_card(snap)

    filename = f"{card_id}.png"
    img.save(os.path.join(CARDS_DIR, filename))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    card_src = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

    download_url = f"http://{get_local_ip()}:{PORT}/card/{filename}"

    if qrcode_available():
        qr_img = make_qr_image(download_url)
        qbuf = io.BytesIO()
        qr_img.save(qbuf, format="PNG")
        qr_src = "data:image/png;base64," + base64.b64encode(qbuf.getvalue()).decode("ascii")
        qr_style = {"display": "flex"}
        status = f"Card ready — scan the QR code to download ({download_url})"
    else:
        qr_src = no_update
        qr_style = {"display": "none"}
        status = f"Card ready — download at {download_url}  (install qrcode[pil] for a scannable code)"

    return card_src, qr_src, qr_style, status


# ─────────────────────────────────────────────────────────────
# CSS (index_string keeps this a single-file dashboard, no assets/ folder needed)
# ─────────────────────────────────────────────────────────────

app.index_string = f"""
<!DOCTYPE html>
<html>
    <head>
        {{%metas%}}
        <title>{{%title%}}</title>
        {{%favicon%}}
        {{%css%}}
        <style>
            body {{ margin: 0; background: {BG}; font-family: 'Segoe UI', Arial, sans-serif; }}
            .app-root {{ min-height: 100vh; }}
            .header {{
                display: flex; justify-content: space-between; align-items: center;
                padding: 18px 28px; border-bottom: 1px solid {BORDER};
            }}
            .brand {{ color: {TEXT}; font-size: 22px; font-weight: 700; letter-spacing: 0.5px; }}
            .brand-sub {{ color: {SUBTEXT}; font-size: 13px; margin-left: 12px; }}
            .status-block {{ display: flex; align-items: center; gap: 10px; }}
            .status-dot {{ width: 10px; height: 10px; border-radius: 50%; background: {GREY}; }}
            .status-ok {{ background: {GREEN}; box-shadow: 0 0 8px {GREEN}; }}
            .status-wait {{ background: {YELLOW}; }}
            .status-text {{ color: {TEXT}; font-size: 14px; }}
            .fps-text {{ color: {SUBTEXT}; font-size: 12px; }}
            .body-grid {{
                display: grid; grid-template-columns: 1.1fr 1.4fr; gap: 20px;
                padding: 20px 28px;
            }}
            .camera-panel {{ position: relative; }}
            .camera-img {{
                width: 100%; border-radius: 12px; border: 1px solid {BORDER};
                display: block; background: {PANEL};
            }}
            .calib-banner {{
                position: absolute; bottom: 16px; left: 16px; right: 16px;
                background: rgba(15,20,27,0.85); color: {ACCENT};
                padding: 10px 14px; border-radius: 8px; font-size: 13px;
                border: 1px solid {ACCENT};
            }}
            .calib-banner-demo {{ color: {YELLOW}; border-color: {YELLOW}; }}
            .right-panel {{ display: flex; flex-direction: column; gap: 16px; }}
            .stat-row {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }}
            .stat-card {{
                background: {PANEL}; border: 1px solid {BORDER}; border-left: 4px solid {GREY};
                border-radius: 10px; padding: 14px 16px;
            }}
            .stat-label {{ color: {SUBTEXT}; font-size: 11px; letter-spacing: 1px; }}
            .stat-value {{ color: {TEXT}; font-size: 30px; font-weight: 700; margin-top: 4px; }}
            .stat-sub {{ color: {SUBTEXT}; font-size: 12px; margin-top: 2px; }}
            .gauge-row {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }}
            .gauge-row > div {{ background: {PANEL}; border-radius: 10px; border: 1px solid {BORDER}; }}
            .waveform-panel, .quality-panel {{
                background: {PANEL}; border: 1px solid {BORDER}; border-radius: 10px; padding: 12px 16px;
            }}
            .panel-title {{ color: {SUBTEXT}; font-size: 11px; letter-spacing: 1px; margin-bottom: 6px; }}
            .quality-track {{ width: 100%; height: 10px; background: #1b222c; border-radius: 6px; overflow: hidden; }}
            .quality-fill {{ height: 100%; width: 0%; transition: width 0.3s ease; }}
            .sound-toggle {{ color: {SUBTEXT}; font-size: 13px; }}
            .sound-toggle input {{ margin-right: 6px; }}
            .card-panel {{
                margin: 0 28px 28px 28px; background: {PANEL}; border: 1px solid {BORDER};
                border-radius: 12px; padding: 18px 22px;
            }}
            .card-controls {{ display: flex; align-items: center; gap: 16px; margin-bottom: 14px; }}
            .generate-btn {{
                background: {ACCENT}; color: #06110d; border: none; border-radius: 8px;
                padding: 10px 18px; font-size: 14px; font-weight: 700; cursor: pointer;
            }}
            .generate-btn:hover {{ opacity: 0.9; }}
            .card-status {{ color: {SUBTEXT}; font-size: 13px; }}
            .card-output-row {{ display: flex; gap: 20px; align-items: flex-start; flex-wrap: wrap; }}
            .card-preview-img {{
                max-width: 520px; width: 100%; border-radius: 10px; border: 1px solid {BORDER};
            }}
            .qr-block {{ display: none; flex-direction: column; align-items: center; gap: 8px; }}
            .qr-img {{ width: 160px; height: 160px; border-radius: 8px; border: 1px solid {BORDER}; }}
            .qr-caption {{ color: {SUBTEXT}; font-size: 12px; }}
        </style>
    </head>
    <body>
        {{%app_entry%}}
        <footer>{{%config%}}{{%scripts%}}{{%renderer%}}</footer>
    </body>
</html>
"""


if __name__ == "__main__":
    try:
        app.run(debug=False, host="127.0.0.1", port=8050)
    finally:
        worker.stop()
