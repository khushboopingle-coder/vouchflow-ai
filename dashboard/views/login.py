"""
VouchFlow AI — Log in / Create account
The router (dashboard/app.py) calls render() for EVERY address while nobody is logged in.
Passwords are checked and stored by backend/services/auth_service.py (bcrypt hashes only).

Design: the app's cream + brown colours, a soft copper glow, frosted-glass cards.
Left: headline + a glass preview of the agent team. Right: the login card.
All styles below apply to this page only. Colours come from ui_common.PALETTE.
"""

import sys
from pathlib import Path

from string import Template

import streamlit as st

DASHBOARD_DIR = Path(__file__).resolve().parent.parent
if str(DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_DIR))

import ui_common as ui  # noqa: E402

# Soft sand dunes drawn at the bottom of the page (an SVG used as a background image)
_DUNES = (
    "data:image/svg+xml;utf8,"
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1440 320' preserveAspectRatio='none'>"
    "<path fill='%23EBD9C6' fill-opacity='0.55' d='M0 190 C 240 120 420 250 720 190 C 1000 135 1200 230 1440 170 L1440 320 L0 320Z'/>"
    "<path fill='%23E4C9AE' fill-opacity='0.55' d='M0 250 C 300 190 520 300 820 245 C 1080 200 1260 280 1440 240 L1440 320 L0 320Z'/>"
    "<path fill='%23D9B79C' fill-opacity='0.35' d='M0 290 C 360 250 640 320 960 285 C 1180 262 1320 300 1440 290 L1440 320 L0 320Z'/>"
    "</svg>"
)

LOGIN_CSS = Template("""
<style>
/* ---------- page background ---------- */
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"],
[data-testid="stExpandSidebarButton"] { display: none !important; }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stApp"] {
    background:
        url("__DUNES__") bottom center / 100% 34vh no-repeat,
        radial-gradient(900px 520px at 78% 18%, rgba(192, 112, 63, .20), transparent 60%),
        radial-gradient(700px 480px at 8% 92%, rgba(140, 75, 50, .12), transparent 60%),
        linear-gradient(160deg, $sand_light 0%, $sand 55%, $sand_deep 100%);
    background-attachment: fixed;
}
[data-testid="stMainBlockContainer"] { max-width: 1180px; padding-top: 3.2rem; padding-bottom: 3rem; }

/* ---------- top brand row ---------- */
.lg-top { display: flex; align-items: center; gap: 10px; margin-bottom: 3.2rem; }
.lg-mark {
    width: 38px; height: 38px; border-radius: 12px; display: flex; align-items: center;
    justify-content: center; color: #fff; font-weight: 800; font-size: 1.1rem;
    background: linear-gradient(145deg, $glow, $glow_deep);
    box-shadow: 0 8px 20px rgba(140, 75, 50, .35);
}
.lg-name { font-weight: 800; font-size: 1.08rem; color: $ink; letter-spacing: -.02em; }
.lg-name span { color: $glow_deep; }

/* ---------- left: headline ---------- */
.lg-eyebrow {
    display: inline-flex; align-items: center; gap: 8px; font-size: .72rem; font-weight: 700;
    letter-spacing: .16em; text-transform: uppercase; color: $glow_text;
}
.lg-eyebrow::before {
    content: ""; width: 7px; height: 7px; border-radius: 50%; background: $glow_mid;
    box-shadow: 0 0 0 4px rgba(192, 112, 63, .18);
}
.lg-h1 {
    font-size: clamp(2.6rem, 5vw, 4.1rem); line-height: 1.02; font-weight: 600;
    letter-spacing: -.045em; color: $ink; margin: 1rem 0 1.1rem;
}
.lg-h1 em {
    font-style: normal; background: linear-gradient(100deg, $glow, $glow_deep 70%);
    -webkit-background-clip: text; background-clip: text; color: transparent;
}
.lg-sub { font-size: 1.06rem; color: $ink_soft; max-width: 420px; line-height: 1.55; }
.lg-stats { display: flex; gap: 2.2rem; margin-top: 2rem; }
.lg-stat b { display: block; font-size: 1.45rem; font-weight: 700; color: $glow_deep; letter-spacing: -.03em; }
.lg-stat span { font-size: .78rem; color: $muted; }

/* ---------- left: glass preview of the agent team ---------- */
.lg-visual { position: relative; height: 250px; margin-top: 2.4rem; }
.lg-fin {
    position: absolute; border-radius: 26px;
    background: linear-gradient(160deg, rgba(192, 112, 63, .85), rgba(140, 75, 50, .25));
    filter: blur(.3px); box-shadow: 0 30px 60px rgba(140, 75, 50, .25);
}
.lg-fin.a { width: 120px; height: 210px; left: 300px; top: 10px; transform: rotate(14deg); opacity: .55; }
.lg-fin.b { width: 90px; height: 170px; left: 380px; top: 40px; transform: rotate(24deg); opacity: .35; }
.lg-glass {
    position: absolute; left: 0; top: 0; width: 360px; padding: 18px 20px;
    border-radius: 24px; background: rgba(255, 255, 255, .55);
    border: 1px solid rgba(255, 255, 255, .85);
    backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
    box-shadow: 0 24px 60px rgba(120, 72, 40, .14);
}
.lg-glass-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.lg-glass-title { font-size: .78rem; font-weight: 700; color: $ink; }
.lg-pill { font-size: .66rem; font-weight: 700; color: $glow_text; background: rgba(192, 112, 63, .14);
    padding: 3px 9px; border-radius: 99px; }
.lg-row { display: flex; align-items: center; gap: 10px; padding: 7px 0; font-size: .8rem; color: $ink; }
.lg-row + .lg-row { border-top: 1px solid rgba(120, 72, 40, .08); }
.lg-dot { width: 22px; height: 22px; border-radius: 8px; display: flex; align-items: center; justify-content: center;
    font-size: .7rem; color: #fff; background: linear-gradient(145deg, $glow, $glow_deep); }
.lg-row .lg-bar { margin-left: auto; height: 5px; width: 70px; border-radius: 99px;
    background: linear-gradient(90deg, $glow, rgba(192, 112, 63, .15)); }
.lg-orb {
    position: absolute; left: 330px; top: 128px; width: 118px; height: 118px; border-radius: 50%;
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    background: radial-gradient(circle at 35% 30%, $glow_light, $glow_mid 55%, $glow_deep);
    box-shadow: 0 0 0 10px rgba(192, 112, 63, .18), 0 0 60px rgba(192, 112, 63, .55);
    color: #fff;
}
.lg-orb b { font-size: 1.7rem; font-weight: 700; letter-spacing: -.03em; line-height: 1; }
.lg-orb span { font-size: .62rem; letter-spacing: .08em; text-transform: uppercase; opacity: .9; margin-top: 4px; }

/* ---------- right: the login card (a keyed Streamlit container) ---------- */
.st-key-login_card {
    background: rgba(255, 255, 255, .62);
    border: 1px solid rgba(255, 255, 255, .9);
    border-radius: 28px; padding: 30px 30px 18px;
    backdrop-filter: blur(22px); -webkit-backdrop-filter: blur(22px);
    box-shadow: 0 30px 80px rgba(120, 72, 40, .16);
    margin-top: 4.6rem;
}
.lg-card-title { font-size: 1.5rem; font-weight: 700; color: $ink; letter-spacing: -.03em; }
.lg-card-sub { font-size: .88rem; color: $muted; margin: .2rem 0 .6rem; }
.st-key-login_card [data-testid="stForm"] { border: none !important; padding: 0 !important;
    background: transparent !important; }
.st-key-login_card [data-baseweb="tab-list"] { gap: 6px; background: rgba(233, 214, 196, .45);
    padding: 4px; border-radius: 14px; }
.st-key-login_card [data-baseweb="tab"] { border-radius: 11px; padding: 6px 16px; height: auto; }
.st-key-login_card [data-baseweb="tab"][aria-selected="true"] { background: #fff;
    box-shadow: 0 2px 8px rgba(120, 72, 40, .12); }
.st-key-login_card [data-baseweb="tab-highlight"], .st-key-login_card [data-baseweb="tab-border"] { display: none; }
.st-key-login_card [data-baseweb="input"] { border-radius: 14px; background: #fff;
    border-color: rgba(120, 72, 40, .14); }
.st-key-login_card [data-baseweb="input"]:focus-within { border-color: $glow_mid;
    box-shadow: 0 0 0 3px rgba(192, 112, 63, .18); }
.st-key-login_card button[data-testid="stBaseButton-primaryFormSubmit"] {
    border: none !important; border-radius: 999px !important; padding: .7rem 1rem; font-weight: 700;
    color: #fff !important; background: linear-gradient(100deg, $glow, $glow_deep) !important;
    box-shadow: 0 12px 26px rgba(140, 75, 50, .32);
    transition: transform .15s ease, box-shadow .15s ease;
}
.st-key-login_card button[data-testid="stBaseButton-primaryFormSubmit"]:hover {
    transform: translateY(-1px); box-shadow: 0 16px 30px rgba(140, 75, 50, .4); color: #fff;
}
.lg-foot { text-align: center; color: $muted; font-size: .74rem; margin-top: .6rem; }
.lg-foot b { color: $glow_text; font-weight: 600; }

/* ---------- phones and small screens ---------- */
@media (max-width: 900px) {
    .lg-visual { display: none; }
    .lg-top { margin-bottom: 1.6rem; }
    .st-key-login_card { margin-top: 1.2rem; padding: 22px 18px 12px; }
    .lg-stats { gap: 1.4rem; }
}
</style>
""".replace("__DUNES__", _DUNES)).substitute(ui.PALETTE)

HERO_HTML = """
<div class="lg-top"><div class="lg-mark">V</div><div class="lg-name">VouchFlow <span>AI</span></div></div>
<div class="lg-eyebrow">AI invoice checks</div>
<div class="lg-h1">Match. Verify.<br><em>Trust.</em></div>
<div class="lg-sub">Six AI agents check every invoice before you pay. You make the final call.</div>
<div class="lg-stats">
  <div class="lg-stat"><b>6</b><span>AI agents</span></div>
  <div class="lg-stat"><b>3-way</b><span>PO · GRN · contract</span></div>
  <div class="lg-stat"><b>0</b><span>auto-payments</span></div>
</div>
<div class="lg-visual">
  <div class="lg-fin a"></div><div class="lg-fin b"></div>
  <div class="lg-glass">
    <div class="lg-glass-head"><div class="lg-glass-title">Agent team</div><div class="lg-pill">Live</div></div>
    <div class="lg-row"><div class="lg-dot">✓</div>Intake · security scan<div class="lg-bar"></div></div>
    <div class="lg-row"><div class="lg-dot">✓</div>Matching · 3-way match<div class="lg-bar"></div></div>
    <div class="lg-row"><div class="lg-dot">✓</div>Contract · clause search<div class="lg-bar"></div></div>
    <div class="lg-row"><div class="lg-dot">✓</div>Reviewer · fact check<div class="lg-bar"></div></div>
  </div>
  <div class="lg-orb"><b>6/6</b><span>agents done</span></div>
</div>
"""


def render() -> None:
    """The login / create-account screen (called by the router while logged out)."""
    from backend.services import auth_service

    st.set_page_config(page_title="VouchFlow AI | Log in", page_icon="🧾", layout="wide")
    ui.apply_global_css()  # shared theme (colours from ui_common.PALETTE)
    st.markdown(LOGIN_CSS, unsafe_allow_html=True)

    left, _gap, right = st.columns([1.25, 0.12, 1])

    with left:
        st.markdown(HERO_HTML, unsafe_allow_html=True)

    with right:
        with st.container(key="login_card"):
            st.markdown('<div class="lg-card-title">Welcome back</div>'
                        '<div class="lg-card-sub">Log in or create a free workspace.</div>',
                        unsafe_allow_html=True)

            login_tab, signup_tab = st.tabs(["Log in", "Create account"])

            with login_tab:
                with st.form("login_form", border=False):
                    email = st.text_input("Email", placeholder="you@company.com", key="login_email")
                    password = st.text_input("Password", type="password", key="login_password")
                    submitted = st.form_submit_button("Log in", type="primary", width="stretch")
                if submitted:
                    ok, account = ui.run_db(lambda db: auth_service.login(db, email, password))
                    if ok and account:
                        ui.set_account(auth_service.Account(**account))
                        st.rerun()
                    else:
                        st.error("Wrong email or password.")

            with signup_tab:
                with st.form("signup_form", border=False):
                    new_email = st.text_input("Email", placeholder="you@company.com", key="signup_email")
                    new_password = st.text_input("Password (at least 8 characters)", type="password",
                                                 key="signup_password")
                    repeat = st.text_input("Repeat password", type="password", key="signup_repeat")
                    with_sample = st.checkbox("Start with sample data (recommended)", value=True,
                                              key="signup_sample")
                    created = st.form_submit_button("Create account", type="primary", width="stretch")
                if created:
                    if new_password != repeat:
                        st.error("The two passwords are not the same.")
                    else:
                        with st.spinner("Creating your private workspace..."):
                            ok, account = ui.run_db(
                                lambda db: auth_service.signup(db, new_email, new_password,
                                                               load_sample=with_sample))
                        if ok:
                            ui.set_account(auth_service.Account(**account))
                            st.rerun()
                        else:
                            st.error(str(account.get("detail", "Could not create the account.")).split(": ", 1)[-1])

            st.markdown('<div class="lg-foot">🔒 Your data stays in <b>your own private workspace</b>.</div>',
                        unsafe_allow_html=True)
