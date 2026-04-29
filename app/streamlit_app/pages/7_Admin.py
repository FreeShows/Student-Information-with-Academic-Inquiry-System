"""Admin console with user management and CSV export."""
import hashlib
import re
import pandas as pd
import streamlit as st

from utils.auth import current_user, require_role
from utils.db import execute, query

st.set_page_config(page_title="Admin Console", layout="wide")

require_role("admin")
user = current_user()


def ensure_gender_column():
    """Best-effort schema patch for older DBs missing users.gender."""
    for stmt in (
        "ALTER TABLE users ADD COLUMN gender TEXT DEFAULT 'male'",
        "ALTER TABLE users ADD COLUMN gender VARCHAR(10) DEFAULT 'male'",
    ):
        try:
            execute(stmt)
        except Exception:
            pass


ensure_gender_column()

st.title("🛠️ Admin Console")

tab_users, tab_enroll, tab_export = st.tabs(["User Management", "Enrollment", "CSV Export"])

with tab_users:
    if "admin_user_mode" not in st.session_state:
        st.session_state.admin_user_mode = "manage"

    c_mode1, c_mode2 = st.columns([1, 1])
    if c_mode1.button("➕ Create User", type="primary", width='stretch'):
        st.session_state.admin_user_mode = "create"
        st.rerun()
    if c_mode2.button("🧑‍💼 Manage / Edit Users", width='stretch'):
        st.session_state.admin_user_mode = "manage"
        st.rerun()

    st.divider()

    if st.session_state.admin_user_mode == "create":
        st.subheader("Create User")
        with st.form("create_user_form", clear_on_submit=True):
            username = st.text_input("Username")
            full_name = st.text_input("Full Name")
            email = st.text_input("Email")
            role = st.selectbox("Role", ["student", "professor", "admin"])
            gender = st.selectbox("Gender", ["male", "female"], index=0)
            department = st.text_input(
                "Department (professor/admin only)",
                placeholder="e.g., Computer Science Department",
            )
            password = st.text_input("Initial Password", type="password")
            created = st.form_submit_button("Create User", type="primary")
            if created:
                if not all([username.strip(), full_name.strip(), email.strip(), password.strip()]):
                    st.error("Username, full name, email, and password are required.")
                else:
                    pwd_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()
                    execute(
                        """
                        INSERT INTO users (username, password_hash, full_name, email, role, program, year_level, department, block, gender)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            username.strip(),
                            pwd_hash,
                            full_name.strip(),
                            email.strip(),
                            role,
                            None,
                            None,
                            department.strip() if role in ("professor", "admin") and department.strip() else None,
                            None,
                            gender,
                        ),
                    )
                    st.success("User created.")
                    st.rerun()

    st.subheader("Existing Users")
    c_search, c_role = st.columns([2, 1])
    with c_search:
        search_text = st.text_input("Search users", placeholder="Search by username, full name, or email")
    with c_role:
        role_filter = st.selectbox("Filter by role", ["all", "student", "professor", "admin"], index=0)

    try:
        users = query(
            """
            SELECT id, username, full_name, email, role, program, year_level, department, block, gender, created_at
            FROM users
            ORDER BY created_at DESC
            """
        )
    except RuntimeError:
        users = query(
            """
            SELECT id, username, full_name, email, role, program, year_level, department, block, created_at
            FROM users
            ORDER BY created_at DESC
            """
        )
        for item in users:
            item["gender"] = "male"
    if not users:
        st.info("No users found.")
        st.stop()

    df_users = pd.DataFrame(users)
    if role_filter != "all":
        df_users = df_users[df_users["role"] == role_filter]

    if search_text.strip():
        q = search_text.strip().lower()
        # Prefix / word-start match (type-ahead feel).
        # Matches:
        # - start of username/full_name/email
        # - start of any word in full_name (e.g., "dan" matches "Daniel")
        q_escaped = re.escape(q)
        pattern = rf"(^|\\s){q_escaped}"
        username_s = df_users["username"].fillna("").astype(str).str.lower()
        full_name_s = df_users["full_name"].fillna("").astype(str).str.lower()
        email_s = df_users["email"].fillna("").astype(str).str.lower()

        mask = (
            username_s.str.contains(pattern, na=False, regex=True)
            | full_name_s.str.contains(pattern, na=False, regex=True)
            | email_s.str.contains(pattern, na=False, regex=True)
        )
        df_users = df_users[mask]

    if df_users.empty:
        st.info("No users match the current search/filter.")
        st.stop()

    st.markdown("#### Students")
    df_students = df_users[df_users["role"] == "student"]
    if df_students.empty:
        st.info("No student accounts found.")
    else:
        st.dataframe(df_students, width='stretch', hide_index=True)

    st.markdown("#### Professors")
    df_professors = df_users[df_users["role"] == "professor"]
    if df_professors.empty:
        st.info("No professor accounts found.")
    else:
        st.dataframe(df_professors, width='stretch', hide_index=True)

    st.markdown("#### All Matching Users")
    st.dataframe(df_users, width='stretch', hide_index=True)

    if st.session_state.admin_user_mode == "manage":
        user_options = {
            f"{int(r['id'])} - {r['username']} ({r['role']})": r
            for r in df_users.to_dict("records")
        }
        if not user_options:
            st.info("No users match the current search/filter.")
            st.stop()

        selected_key = st.selectbox("Select user to manage", list(user_options.keys()))
        selected = user_options[selected_key]

        st.markdown("#### Edit User Details")
        with st.form("edit_user_form"):
            edit_username = st.text_input("Username", value=selected.get("username", ""))
            edit_full_name = st.text_input("Full Name", value=selected.get("full_name", ""))
            edit_email = st.text_input("Email", value=selected.get("email", ""))
            edit_role = st.selectbox(
                "Role",
                ["student", "professor", "admin"],
                index=["student", "professor", "admin"].index(selected.get("role", "student")),
            )
            edit_gender = st.selectbox(
                "Gender",
                ["male", "female"],
                index=0 if selected.get("gender", "male") == "male" else 1,
            )
            edit_department = st.text_input(
                "Department (professor/admin only)",
                value=selected.get("department") or "",
            )
            save_user = st.form_submit_button("Save Changes", type="primary")

            if save_user:
                if not all([edit_username.strip(), edit_full_name.strip(), edit_email.strip()]):
                    st.error("Username, full name, and email are required.")
                elif selected["id"] == user["id"] and edit_role != user["role"]:
                    st.error("You cannot change your own role.")
                else:
                    execute(
                        """
                        UPDATE users
                        SET username=%s,
                            full_name=%s,
                            email=%s,
                            role=%s,
                            gender=%s,
                            department=%s
                        WHERE id=%s
                        """,
                        (
                            edit_username.strip(),
                            edit_full_name.strip(),
                            edit_email.strip(),
                            edit_role,
                            edit_gender,
                            edit_department.strip() if edit_role in ("professor", "admin") and edit_department.strip() else None,
                            selected["id"],
                        ),
                    )
                    st.success("User details updated.")
                    st.rerun()

                c1, c2 = st.columns(2)
                with c1:
                    st.markdown("#### Reset Password")
                    new_password = st.text_input("New password", type="password", key="admin_reset_pwd")
                    if st.button("Reset Password"):
                        if not new_password.strip():
                            st.error("Password is required.")
                        else:
                            pwd_hash = hashlib.sha256(new_password.encode("utf-8")).hexdigest()
                            execute("UPDATE users SET password_hash=%s WHERE id=%s", (pwd_hash, selected["id"]))
                            st.success("Password reset.")
                            st.rerun()

                with c2:
                    st.markdown("#### Delete User")
                    if selected["id"] == user["id"]:
                        st.warning("You cannot delete your own account.")
                    elif st.button("Delete User", type="secondary"):
                        execute("DELETE FROM users WHERE id=%s", (selected["id"],))
                        st.success("User deleted.")
                        st.rerun()

with tab_export:
    st.subheader("Export Data")
    export_options = {
        "Users": "SELECT id, username, full_name, email, role, program, year_level, created_at FROM users",
        "Requests": "SELECT * FROM requests",
        "Announcements": "SELECT * FROM announcements",
        "Grades": "SELECT * FROM grades",
    }
    dataset_name = st.selectbox("Dataset", list(export_options.keys()))
    rows = query(export_options[dataset_name])
    if rows:
        df = pd.DataFrame(rows)
        st.dataframe(df.head(100), width='stretch', hide_index=True)
        st.download_button(
            "Download CSV",
            df.to_csv(index=False),
            file_name=f"{dataset_name.lower()}_export.csv",
            mime="text/csv",
            width='stretch',
        )
    else:
        st.info("No records to export.")

with tab_enroll:
    st.subheader("Enroll Student")
    students = query(
        "SELECT id, full_name, username, block FROM users WHERE role='student' ORDER BY full_name"
    ) or []
    subjects = query("SELECT id, code, title FROM subjects ORDER BY code") or []

    if not students or not subjects:
        st.info("No students or subjects available for enrollment.")
        st.stop()

    student_options = {
        f"{s['full_name']} (Block: {s.get('block') or 'N/A'})": s["id"] for s in students
    }
    block_options = [f"Block {i}" for i in range(1, 6)]

    with st.form("enroll_student_form", clear_on_submit=True):
        selected_student_label = st.selectbox("Student", list(student_options.keys()))
        selected_block = st.selectbox("Enroll to block", block_options, index=0)
        selected_year_level = st.number_input("Year Level", min_value=1, max_value=6, value=1)
        term = st.selectbox("Term", ["Midterm", "Finals"], index=0)
        enroll = st.form_submit_button("Enroll Student", type="primary")

        if enroll:
            student_id = student_options[selected_student_label]
            execute(
                "UPDATE users SET block=%s, year_level=%s WHERE id=%s",
                (selected_block, int(selected_year_level), student_id),
            )

            block_subjects = query(
                "SELECT DISTINCT subject_id FROM schedule WHERE block=%s ORDER BY subject_id",
                (selected_block,),
            ) or []

            if not block_subjects:
                st.error(f"No schedule is defined yet for {selected_block}.")
                st.stop()

            created = 0
            skipped = 0
            for row in block_subjects:
                subject_id = row["subject_id"]
                exists = query(
                    "SELECT id FROM grades WHERE student_id=%s AND subject_id=%s",
                    (student_id, subject_id),
                    one=True,
                )
                if exists:
                    skipped += 1
                    continue
                execute(
                    "INSERT INTO grades (student_id, subject_id, grade, term) VALUES (%s, %s, %s, %s)",
                    (student_id, subject_id, None, term),
                )
                created += 1

            st.success(
                f"Enrolled to {selected_block}. Added subjects: {created}. Skipped existing: {skipped}."
            )