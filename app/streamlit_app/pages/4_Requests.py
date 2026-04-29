"""Requests page - submit, track, and approve requests."""
import pandas as pd
import streamlit as st

from utils.auth import current_user, require_login
from utils.db import execute, query
from utils.email_svc import send_email, template_request_status

st.set_page_config(page_title="Requests", layout="wide")

require_login()
user = current_user()
role = user["role"]

# Backward-compatible migration for existing databases.
try:
    execute("ALTER TABLE requests ADD COLUMN target_professor_id INT DEFAULT NULL")
except Exception:
    pass

st.title("📝 Requests")

ALLOWED_TRANSITIONS = {
    "pending": {"in_review", "approved", "rejected"},
    "in_review": {"approved", "rejected", "pending"},
    "approved": set(),
    "rejected": set(),
}

if role == "student":
    st.subheader("Submit New Request")
    subjects = query(
        """
        SELECT DISTINCT s.id, s.code, s.title
        FROM grades g
        JOIN subjects s ON g.subject_id = s.id
        WHERE g.student_id = %s
        ORDER BY s.code
        """,
        (user["id"],),
    )
    subject_map = {f"{s['code']} - {s['title']}": s["id"] for s in subjects}
    professors = query(
        "SELECT id, full_name FROM users WHERE role='professor' ORDER BY full_name"
    )
    professor_map = {p["full_name"]: p["id"] for p in professors}

    with st.form("submit_request_form", clear_on_submit=True):
        req_type = st.selectbox(
            "Request Type",
            ["grade_appeal", "extension", "enrollment_issue", "document_request", "other"],
        )
        subject_label = st.selectbox("Subject (optional)", ["None"] + list(subject_map.keys()))
        professor_label = st.selectbox("Send To Professor", list(professor_map.keys()))
        description = st.text_area("Description", height=120)
        submitted = st.form_submit_button("Submit Request", type="primary")
        if submitted:
            if not description.strip():
                st.error("Description is required.")
            else:
                selected_subject_id = None if subject_label == "None" else subject_map[subject_label]
                selected_professor_id = professor_map[professor_label]
                execute(
                    """
                    INSERT INTO requests (student_id, subject_id, target_professor_id, request_type, description, status)
                    VALUES (%s, %s, %s, %s, %s, 'pending')
                    """,
                    (user["id"], selected_subject_id, selected_professor_id, req_type, description.strip()),
                )
                st.success("Request submitted.")
                st.rerun()

    st.divider()
    st.subheader("My Requests")
    my_requests = query(
        """
        SELECT r.id, s.code, p.full_name AS professor_name, r.request_type, r.description, r.status, r.created_at, r.updated_at
        FROM requests r
        LEFT JOIN subjects s ON r.subject_id = s.id
        LEFT JOIN users p ON r.target_professor_id = p.id
        WHERE r.student_id = %s
        ORDER BY r.created_at DESC
        """,
        (user["id"],),
    )
    if my_requests:
        df = pd.DataFrame(my_requests)
        st.dataframe(df, width='stretch', hide_index=True)
    else:
        st.info("No requests yet.")

else:
    st.subheader("Request Review Queue")
    if role == "professor":
        queue = query(
            """
            SELECT r.id, u.full_name AS student_name, u.email AS student_email, s.code, r.request_type,
                   p.full_name AS professor_name, r.description, r.status, r.created_at, r.updated_at
            FROM requests r
            JOIN users u ON r.student_id = u.id
            LEFT JOIN subjects s ON r.subject_id = s.id
            LEFT JOIN users p ON r.target_professor_id = p.id
            ORDER BY r.created_at DESC
            """
        )
    else:
        queue = query(
            """
            SELECT r.id, u.full_name AS student_name, u.email AS student_email, s.code, r.request_type,
                   p.full_name AS professor_name, r.description, r.status, r.created_at, r.updated_at
            FROM requests r
            JOIN users u ON r.student_id = u.id
            LEFT JOIN subjects s ON r.subject_id = s.id
            LEFT JOIN users p ON r.target_professor_id = p.id
            ORDER BY r.created_at DESC
            """
        )

    if not queue:
        st.info("No requests to review.")
        st.stop()

    status_filter = st.selectbox("Filter by status", ["all", "pending", "in_review", "approved", "rejected"])
    if status_filter != "all":
        queue = [item for item in queue if item["status"] == status_filter]

    for row in queue:
        with st.expander(
            f"#{row['id']} - {row['student_name']} - {row['request_type']} ({row['status']})",
            expanded=False,
        ):
            st.write(f"**Subject:** {row['code'] or 'General'}")
            st.write(f"**Assigned Professor:** {row.get('professor_name') or 'Not specified'}")
            st.write(f"**Description:** {row['description']}")
            st.caption(f"Created: {row['created_at']} | Updated: {row['updated_at']}")
            c1, c2 = st.columns([1, 2])
            new_status = c1.selectbox(
                "Update Status",
                ["pending", "in_review", "approved", "rejected"],
                index=["pending", "in_review", "approved", "rejected"].index(row["status"]),
                key=f"status_{row['id']}",
            )
            reason = c2.text_input("Reason / Notes (optional)", key=f"reason_{row['id']}")

            if st.button("Save Decision", key=f"save_{row['id']}", type="primary"):
                if new_status == row["status"]:
                    st.info("No status change to save.")
                    continue
                if new_status not in ALLOWED_TRANSITIONS.get(row["status"], set()):
                    st.error(
                        f"Invalid transition from '{row['status']}' to '{new_status}'. "
                        "Resolved requests cannot be modified."
                    )
                    continue
                if new_status == "rejected" and not reason.strip():
                    st.error("Please provide a reason when rejecting a request.")
                    continue
                execute("UPDATE requests SET status=%s WHERE id=%s", (new_status, row["id"]))
                html, text = template_request_status(
                    row["student_name"], row["request_type"], new_status, reason
                )
                send_email(
                    row["student_email"],
                    f"Request #{row['id']} updated to {new_status}",
                    html,
                    text,
                )
                st.success(f"Request #{row['id']} updated.")
                st.rerun()