"""
Scholaris Â· Student Information System (SIS)
Multi-page Streamlit app with role-based dashboards and academic inquiry features.
"""

import streamlit as st
import importlib
from utils.auth import current_user, require_login, require_role, authenticate, hash_password
from utils.db import init_db, query, execute
from utils.theme import apply_theme

# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# Page Configuration
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

st.set_page_config(
    page_title="Scholaris SIS",
    page_icon="ðŸŽ“",
    layout="wide",
    initial_sidebar_state="expanded"
)

apply_theme()

# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# Initialize Database
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

if "db_initialized" not in st.session_state:
    init_db()
    st.session_state.db_initialized = True

# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# Authentication & 2FA Flow
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def render_login():
    """Render login page with credentials."""
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.markdown("# Student Academic Inquiry")
        st.markdown("---")
        st.markdown("## Login")
        
        username = st.text_input("Username", key="login_username")
        password = st.text_input("Password", type="password", key="login_password")
        
        if st.button("Sign In", type="primary", width='stretch'):
            user = authenticate(username, password)
            if user:
                # Check if user requires 2FA
                totp_secret = query(
                    "SELECT totp_secret FROM users WHERE id=%s",
                    (user["id"],),
                    one=True
                )
                if totp_secret and totp_secret["totp_secret"]:
                    st.session_state["pending_2fa_user"] = user
                    st.rerun()
                else:
                    st.session_state["user"] = user
                    st.success("Signed in successfully!")
                    st.rerun()
            else:
                st.error("Invalid username or password.")

def sidebar_user_panel(user):
    """Render user panel in sidebar."""
    gender = (user.get("gender") or "male").strip().lower()
    avatar = "👩" if gender == "female" else "👨"
    with st.sidebar:
        st.markdown("---")
        st.markdown(f"## {avatar} {user['full_name']}")
        st.caption(f"**Role:** {user['role'].title()}")
        if st.button("Logout", width='stretch'):
            for key in ["user", "chat_session_id"]:
                if key in st.session_state:
                    del st.session_state[key]
            st.rerun()

def render_home(user):
    """Render home page with role-specific content."""
    gender = (user.get("gender") or "male").strip().lower()
    avatar = "👩" if gender == "female" else "👨"
    st.markdown(f"# Welcome, {avatar} {user['full_name']}!")
    st.markdown(f"You are logged in as **{user['role'].upper()}**")
    
    if user["role"] == "student":
        st.markdown("""
        ### Student Dashboard
        Navigate to view:
        - **Dashboard**: Overview of your academic status
        - **Academic Inquiry**: View grades and GPA
        - **Schedule**: Your class timetable
        - **Requests**: Submit and track requests
        - **Announcements**: View class announcements
        - **AI Chatbot**: Get AI-powered academic assistance
        """)
    elif user["role"] == "professor":
        st.markdown("""
        ### Professor Dashboard
        Navigate to manage:
        - **Dashboard**: Class overview and analytics
        - **Requests**: Review and manage student requests
        - **Announcements**: Broadcast announcements to students
        - **AI Chatbot**: Academic assistance
        """)
    elif user["role"] == "admin":
        st.markdown("""
        ### 🛡️ Admin Dashboard
        Navigate to:
        - **Dashboard**: System overview
        - **Admin**: User management and system configuration
        - **Announcements**: Broadcast system-wide announcements
        """)

# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# Main App Flow
# â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

user = current_user()

if st.session_state.get("pending_2fa_setup"):
    import io
    import base64
    pyotp = importlib.import_module("pyotp")
    qrcode = importlib.import_module("qrcode")
    u = st.session_state["pending_2fa_setup"]
    st.markdown("## ðŸ” Set up Two-Factor Authentication")
    st.caption("Admin accounts require an authenticator app (Google Authenticator, Authy, 1Password, etc.) for sign-in.")
    if "new_totp_secret" not in st.session_state:
        st.session_state["new_totp_secret"] = pyotp.random_base32()
    secret = st.session_state["new_totp_secret"]
    uri = pyotp.TOTP(secret).provisioning_uri(name=u["email"], issuer_name="Scholaris SIS")
    img = qrcode.make(uri)
    buf = io.BytesIO(); img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode()
    c1, c2 = st.columns([1, 1])
    c1.markdown(f"<img src='data:image/png;base64,{b64}' width='220' style='border-radius:10px;' />", unsafe_allow_html=True)
    c1.code(secret, language="text")
    code = c2.text_input("Enter 6-digit code", key="totp_setup_code", max_chars=6)
    if c2.button("Confirm & enable 2FA", type="primary", key="totp_setup_btn"):
        if pyotp.TOTP(secret).verify(code):
            from utils.db import execute as _e
            _e("UPDATE users SET totp_secret=%s WHERE id=%s", (secret, u["id"]))
            st.session_state.pop("new_totp_secret", None)
            st.session_state.pop("pending_2fa_setup", None)
            st.session_state["user"] = u
            st.success("2FA enabled and signed in.")
            st.rerun()
        else:
            st.error("Invalid code, try again.")
    if c2.button("Cancel", key="totp_setup_cancel"):
        for k in ["pending_2fa_setup", "new_totp_secret"]:
            st.session_state.pop(k, None)
        st.rerun()
elif st.session_state.get("pending_2fa_user"):
    pyotp = importlib.import_module("pyotp")
    u = st.session_state["pending_2fa_user"]
    st.markdown("## ðŸ” Two-Factor Verification")
    st.caption(f"Enter the 6-digit code from your authenticator for {u['username']}.")
    code = st.text_input("Authenticator code", key="totp_verify_code", max_chars=6)
    c1, c2 = st.columns([1, 4])
    if c1.button("Verify", type="primary", key="totp_verify_btn"):
        from utils.db import query as _q
        row = _q("SELECT totp_secret FROM users WHERE id=%s", (u["id"],), one=True)
        if pyotp.TOTP(row["totp_secret"]).verify(code):
            st.session_state["user"] = u
            st.session_state.pop("pending_2fa_user", None)
            st.rerun()
        else:
            st.error("Invalid code.")
    if c2.button("Cancel", key="totp_verify_cancel"):
        st.session_state.pop("pending_2fa_user", None)
        st.rerun()
elif not user:
    render_login()
else:
    sidebar_user_panel(user)
    render_home(user)

