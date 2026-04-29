""""Authentication helpers."""
import hashlib
import streamlit as st
from utils.db import execute, query


def hash_password(pwd: str) -> str:
    return hashlib.sha256(pwd.encode("utf-8")).hexdigest()


def authenticate(username: str, password: str):
    try:
        row = query(
            "SELECT id, username, password_hash, full_name, email, role, program, year_level, gender "
            "FROM users WHERE username=%s",
            (username,),
            one=True,
        )
    except RuntimeError as e:
        # Backward compatibility for databases that do not yet have `gender`.
        err = str(e).lower()
        if "no such column: gender" in err or "unknown column 'gender'" in err:
            for stmt in (
                "ALTER TABLE users ADD COLUMN gender TEXT DEFAULT 'male'",
                "ALTER TABLE users ADD COLUMN gender VARCHAR(10) DEFAULT 'male'",
            ):
                try:
                    execute(stmt)
                except Exception:
                    pass
            row = query(
                "SELECT id, username, password_hash, full_name, email, role, program, year_level, gender "
                "FROM users WHERE username=%s",
                (username,),
                one=True,
            )
        else:
            raise
    if not row:
        return None
    if row["password_hash"] != hash_password(password):
        return None
    row["gender"] = row.get("gender") or "male"
    row.pop("password_hash", None)
    return row


def current_user():
    return st.session_state.get("user")


def require_login():
    user = current_user()
    if not user:
        st.switch_page("app.py")
    return user


def require_role(*roles):
    user = require_login()
    if user["role"] not in roles:
        st.error("You do not have permission to view this page.")
        st.stop()
    return user


def logout():
    for key in ["user", "chat_session_id"]:
        if key in st.session_state:
            del st.session_state[key]
