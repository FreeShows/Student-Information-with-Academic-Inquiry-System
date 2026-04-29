"""Grade management page for professor grade entry."""
import pandas as pd
import streamlit as st

from utils.auth import current_user, require_role
from utils.db import execute, query

st.set_page_config(page_title="Grade Management", layout="wide")

require_role("professor")
user = current_user()
role = user["role"]

st.title("🧮 Grade Management")
st.caption("Grade scale: 1.0 (highest) to 4.0 (lowest). Grades above 3.0 are failing.")

SEMESTERS = ["First Sem", "Second Sem"]
TERMS = ["Midterm", "Finals"]

if role == "professor":
    subject_rows = query(
        """
        SELECT DISTINCT s.id, s.code, s.title
        FROM schedule sch
        JOIN subjects s ON sch.subject_id = s.id
        WHERE sch.professor_id = %s
        ORDER BY s.code
        """,
        (user["id"],),
    )
else:
    subject_rows = query("SELECT id, code, title FROM subjects ORDER BY code")

if not subject_rows:
    st.info("No subjects available.")
    st.stop()

subject_options = {f"{s['code']} - {s['title']}": s["id"] for s in subject_rows}
selected_subject_label = st.selectbox("Select Subject", list(subject_options.keys()))
selected_subject_id = subject_options[selected_subject_label]

students = query(
    """
    SELECT u.id, u.full_name, COALESCE(u.block, 'No Block') AS block_label
    FROM users u
    WHERE u.role='student'
    ORDER BY u.full_name
    """,
)
student_options = {f"{s['full_name']} ({s['block_label']})": s["id"] for s in students}

if not student_options:
    st.info("No students found for the selected subject.")
    st.stop()

st.subheader("Add / Update Grade Entry")
with st.form("grade_entry_form", clear_on_submit=True):
    selected_student = st.selectbox("Student", list(student_options.keys()))
    semester = st.selectbox("Semester", SEMESTERS, index=0)
    term_name = st.selectbox("Term", TERMS, index=0)
    term = f"{semester} - {term_name}"
    grade = st.number_input("Grade", min_value=1.0, max_value=4.0, step=0.1, value=3.0)
    submitted = st.form_submit_button("Save Grade", type="primary")
    if submitted:
        student_id = student_options[selected_student]
        existing = query(
            """
            SELECT id FROM grades
            WHERE student_id=%s AND subject_id=%s AND term=%s
            """,
            (student_id, selected_subject_id, term),
            one=True,
        )
        grade_to_save = round(float(grade), 1)
        if existing:
            execute("UPDATE grades SET grade=%s WHERE id=%s", (grade_to_save, existing["id"]))
            st.success("Grade updated.")
        else:
            execute(
                "INSERT INTO grades (student_id, subject_id, grade, term) VALUES (%s, %s, %s, %s)",
                (student_id, selected_subject_id, grade_to_save, term),
            )
            st.success("Grade created.")
        st.rerun()

st.divider()
st.subheader("Current Grades for Selected Subject")
grade_rows = query(
    """
    SELECT g.id, u.full_name AS student_name, u.username, g.grade, g.term
    FROM grades g
    JOIN users u ON g.student_id = u.id
    WHERE g.subject_id = %s
    ORDER BY g.term DESC, u.full_name
    """,
    (selected_subject_id,),
)

if not grade_rows:
    st.info("No grades yet for this subject.")
else:
    df_grades = pd.DataFrame(grade_rows)
    if "grade" in df_grades.columns:
        df_grades["grade"] = pd.to_numeric(df_grades["grade"], errors="coerce").round(1)

    def _highlight_failed(val):
        if pd.notna(val) and float(val) > 3.0:
            return "background-color: #ffcccc; color: #7a0000;"
        return ""

    styled_df = df_grades.style.map(_highlight_failed, subset=["grade"])
    st.dataframe(styled_df, width='stretch', hide_index=True)
    st.markdown("### Quick Edit")
    for row in grade_rows:
        c1, c2, c3 = st.columns([3, 2, 1])
        c1.write(f"{row['student_name']} ({row['username']}) - {row['term']}")
        current_grade = float(row["grade"]) if row["grade"] is not None else 3.0
        current_grade = min(4.0, max(1.0, current_grade))
        new_grade = c2.number_input(
            "Grade",
            min_value=1.0,
            max_value=4.0,
            step=0.1,
            value=current_grade,
            key=f"grade_edit_{row['id']}",
        )
        if c3.button("Update", key=f"update_grade_{row['id']}"):
            execute("UPDATE grades SET grade=%s WHERE id=%s", (round(float(new_grade), 1), row["id"]))
            st.success(f"Updated grade for {row['student_name']}.")
            st.rerun()