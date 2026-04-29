"""Shared visual styling for a clean academic feel."""
import streamlit as st

ROLE_COLORS = {
    "student": {"primary": "#1e3a8a", "accent": "#0d9488", "bg": "#eef2ff"},
    "professor": {"primary": "#7c2d12", "accent": "#b45309", "bg": "#fef3c7"},
    "admin": {"primary": "#134e4a", "accent": "#0f766e", "bg": "#ccfbf1"},
}

BASE_CSS = """
<style>
html, body, [class*="stApp"] {
    font-family: 'Source Serif 4', 'Source Serif Pro', Georgia, 'Libre Caslon Text', serif;
    background: #fafaf7;
}
h1, h2, h3, h4 { font-family: 'Fraunces', 'Playfair Display', Georgia, serif !important;
    letter-spacing: -0.01em; }
.stApp header { background: transparent; }
section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #f6f4ec 0%, #eee9d8 100%);
    border-right: 1px solid #e7e2ce;
}
section[data-testid="stSidebar"] * { color: #1f2937; }
div[data-testid="stMetric"] {
    background: #ffffff;
    border: 1px solid #ece8d7;
    border-radius: 14px;
    padding: 1rem 1.25rem;
    box-shadow: 0 1px 0 rgba(0,0,0,0.02);
}
div[data-testid="stMetricValue"] { font-family: 'Fraunces', serif; font-weight: 600; }
.sis-card {
    background: #ffffff;
    border: 1px solid #ece8d7;
    border-radius: 16px;
    padding: 1.25rem 1.5rem;
    box-shadow: 0 2px 10px rgba(20,20,43,0.03);
}
.sis-badge {
    display: inline-block; padding: 0.15rem 0.65rem; border-radius: 999px;
    font-size: 0.75rem; font-weight: 600; letter-spacing: 0.03em;
    text-transform: uppercase;
}
.sis-badge.pending { background: #fff7ed; color: #9a3412; border:1px solid #fed7aa;}
.sis-badge.approved { background: #ecfdf5; color: #065f46; border:1px solid #a7f3d0;}
.sis-badge.rejected { background: #fef2f2; color: #991b1b; border:1px solid #fecaca;}
.sis-badge.in_review { background: #eff6ff; color: #1e40af; border:1px solid #bfdbfe;}
.sis-hero {
    border-radius: 20px;
    padding: 2rem 2.25rem;
    color: #fff;
    margin-bottom: 1rem;
    box-shadow: 0 10px 30px rgba(20,20,43,0.12);
}
.sis-hero h1 { color: #fff !important; margin-bottom: 0.25rem; }
.sis-hero p { opacity: 0.9; margin: 0; }
.sis-kicker {
    text-transform: uppercase; letter-spacing: 0.18em; font-size: 0.72rem;
    color: #6b7280; margin-bottom: 0.5rem;
}
div[data-baseweb="tab-list"] { gap: 8px; }
button[data-baseweb="tab"] { border-radius: 10px 10px 0 0 !important; }
.stButton > button[kind="primary"] {
    background: #1e3a8a; border: none; border-radius: 10px;
    font-weight: 600; padding: 0.55rem 1.2rem;
}
.stButton > button[kind="primary"]:hover { background:#1e40af; }
[data-testid="stDataFrame"] { border-radius: 12px; overflow: hidden;
    border: 1px solid #ece8d7; }
</style>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:wght@500;600;700&family=Source+Serif+4:wght@400;500;600&display=swap" rel="stylesheet">
"""


def inject_base():
    st.markdown(BASE_CSS, unsafe_allow_html=True)


def apply_theme():
    """Apply the academic theme."""
    inject_base()


def hero(title: str, subtitle: str, role: str = "student"):
    c = ROLE_COLORS.get(role, ROLE_COLORS["student"])
    st.markdown(
        f"""
        <div class="sis-hero" style="background: linear-gradient(135deg, {c['primary']} 0%, {c['accent']} 100%);">
            <div class="sis-kicker" style="color:rgba(255,255,255,0.85);">Student Information System</div>
            <h1 style="font-size:2.4rem;">{title}</h1>
            <p>{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def status_badge(status: str) -> str:
    cls = status.lower().replace(" ", "_")
    return f'<span class="sis-badge {cls}">{status}</span>'
