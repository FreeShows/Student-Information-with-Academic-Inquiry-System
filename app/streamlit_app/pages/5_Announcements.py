"""Announcements page with posting and auto-email broadcast."""
import pandas as pd
import streamlit as st

from utils.auth import current_user, require_login
from utils.db import execute, query
from utils.email_svc import send_bulk_email, template_announcement

st.set_page_config(page_title="Announcements", layout="wide")

require_login()
user = current_user()
role = user["role"]

st.title("📢 Announcements")

if role in {"admin", "professor"}:
    st.subheader("Create Announcement")
    with st.form("post_announcement", clear_on_submit=True):
        title = st.text_input("Title")
        content = st.text_area("Content", height=140)
        audience = st.selectbox("Audience", ["all", "students", "professors", "admins"])
        send_email_toggle = st.checkbox("Auto-email recipients")
        posted = st.form_submit_button("Post Announcement", type="primary")
        if posted:
            if not title.strip() or not content.strip():
                st.error("Title and content are required.")
            else:
                execute(
                    """
                    INSERT INTO announcements (author_id, title, content, audience)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (user["id"], title.strip(), content.strip(), audience),
                )
                if send_email_toggle:
                    if audience == "all":
                        recipients = query("SELECT email FROM users")
                    else:
                        target_role = "admin" if audience == "admins" else audience[:-1]
                        recipients = query("SELECT email FROM users WHERE role=%s", (target_role,))
                    emails = [r["email"] for r in recipients]
                    html, text = template_announcement(title.strip(), content.strip(), user["full_name"])
                    results = send_bulk_email(emails, f"Announcement: {title.strip()}", html, text)
                    st.success(
                        f"Posted and emailed ({results['success']} sent, {results['failed']} failed)."
                    )
                else:
                    st.success("Announcement posted.")
                st.rerun()

st.divider()
st.subheader("Recent Announcements")
visible_sql = """
    SELECT a.id, a.title, a.content, a.audience, a.created_at, u.full_name AS author_name
    FROM announcements a
    JOIN users u ON a.author_id = u.id
"""
if role == "student":
    visible_rows = query(
        visible_sql + " WHERE a.audience IN ('all', 'students') ORDER BY a.created_at DESC LIMIT 100"
    )
elif role == "professor":
    visible_rows = query(
        visible_sql + " WHERE a.audience IN ('all', 'professors') ORDER BY a.created_at DESC LIMIT 100"
    )
else:
    visible_rows = query(visible_sql + " ORDER BY a.created_at DESC LIMIT 100")

if not visible_rows:
    st.info("No announcements yet.")
    st.stop()

for row in visible_rows:
    with st.container(border=True):
        st.markdown(f"### {row['title']}")
        st.caption(f"By {row['author_name']} | Audience: {row['audience']} | {row['created_at']}")
        st.write(row["content"])
