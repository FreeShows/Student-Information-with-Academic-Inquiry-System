"""Academic Inquiry - View grades and GPA."""
import streamlit as st
import plotly.express as px
import pandas as pd
from utils.auth import require_login, current_user
from utils.db import query
from utils.email_svc import send_email, template_grades

st.set_page_config(page_title="Academic Inquiry", layout="wide")

require_login()
user = current_user()
role = user.get("role")

st.title("📚 Academic Inquiry")

# Only students can view their own grades
if role != "student":
    st.warning("Only students can access their grade information.")
    st.stop()

student_id = user.get("id")
SEMESTER_ORDER = {"First Sem": 1, "Second Sem": 2}
TERM_ORDER = {"Midterm": 1, "Finals": 2}


def parse_period(term_value: str):
    """Parse stored term text into standardized semester and term."""
    text = (term_value or "").strip()
    normalized = text.lower()
    if "first sem" in normalized:
        semester = "First Sem"
    elif "second sem" in normalized:
        semester = "Second Sem"
    elif "spring" in normalized:
        semester = "Second Sem"
    elif "fall" in normalized:
        semester = "First Sem"
    else:
        semester = "First Sem"

    if "mid" in normalized:
        period = "Midterm"
    elif "final" in normalized:
        period = "Finals"
    else:
        period = "Finals"
    return semester, period

# ============================================================================
# SECTION 1: GPA & SUMMARY METRICS
# ============================================================================
st.subheader("📊 Grade Summary")

# Fetch all grades for student
all_grades = query(
    """SELECT g.grade, g.term, s.code, s.title, s.credits
       FROM grades g
       JOIN subjects s ON g.subject_id = s.id
       WHERE g.student_id = %s
       ORDER BY g.term DESC, s.code ASC""",
    (student_id,)
)

if not all_grades:
    st.info("No grades recorded yet.")
    st.stop()

df_all = pd.DataFrame(all_grades)
df_all["grade"] = pd.to_numeric(df_all["grade"], errors="coerce").round(1)
df_all = df_all[df_all["grade"].notna()].copy()
if df_all.empty:
    st.info("No graded records yet.")
    st.stop()
df_all[["semester", "term_name"]] = df_all["term"].apply(lambda x: pd.Series(parse_period(x)))
df_all["period_label"] = df_all["semester"] + " - " + df_all["term_name"]
df_all["period_sort"] = (
    df_all["semester"].map(SEMESTER_ORDER).fillna(99) * 10
    + df_all["term_name"].map(TERM_ORDER).fillna(99)
)

# Calculate metrics
cumulative_gpa = round(df_all["grade"].mean(), 1)
total_credits = df_all["credits"].sum()
total_subjects = len(df_all)
# Display metrics
col1, col2, col3, col4 = st.columns(4)
with col1:
    st.metric("🎓 Cumulative GPA", cumulative_gpa, "1.0 highest • >3.0 failing")
with col2:
    st.metric("📚 Total Subjects", total_subjects)
with col3:
    st.metric("⏳ Credits Earned", int(total_credits))
with col4:
    st.metric("📅 Terms Completed", int(df_all["period_label"].nunique()))

st.divider()
st.subheader("📧 Email My Grades")
student_email = (user.get("email") or "").strip()
if not student_email:
    st.warning("No email address is set for your account. Ask an admin to update your profile.")
else:
    if st.button("Send Grade Report to My Email", width='stretch'):
        grade_rows = df_all[["code", "title", "grade", "semester", "term_name", "credits"]].to_dict("records")
        html, text = template_grades(user.get("full_name", "Student"), cumulative_gpa, grade_rows)
        ok, info = send_email(
            student_email,
            "Your Grade Report",
            html,
            text,
        )
        if ok:
            st.success(f"Grade report sent to {student_email}.")
        else:
            st.error(f"Email failed: {info}")

st.divider()

# ============================================================================
# SECTION 2: FILTERS & GRADE DETAILS TABLE
# ============================================================================
st.subheader("🔍 Grade Details")

# Filter by semester and term
selected_semester = st.selectbox(
    "Semester",
    options=["All Semesters", "First Sem", "Second Sem"],
    index=0,
)
selected_term = st.selectbox(
    "Term",
    options=["All Terms", "Midterm", "Finals"],
    index=0,
)

# Filter data
filtered_grades = df_all.copy()
if selected_semester != "All Semesters":
    filtered_grades = filtered_grades[filtered_grades["semester"] == selected_semester]
if selected_term != "All Terms":
    filtered_grades = filtered_grades[filtered_grades["term_name"] == selected_term]

# Display table
display_df = filtered_grades[["code", "title", "grade", "semester", "term_name", "credits"]].rename(
        columns={
            "code": "Subject Code",
            "title": "Subject Title",
            "grade": "Grade",
            "semester": "Semester",
            "term_name": "Term",
            "credits": "Credits",
        }
    )

def _highlight_failed(val):
    if pd.notna(val) and float(val) > 3.0:
        return "background-color: #ffcccc; color: #7a0000;"
    return ""

st.dataframe(
    display_df.style.map(_highlight_failed, subset=["Grade"]),
    width='stretch',
    hide_index=True
)

# ============================================================================
# SECTION 3: CHARTS
# ============================================================================
st.divider()
st.subheader("📈 Performance Analytics")

chart_col1, chart_col2 = st.columns(2)

# Chart 1: Grades by Subject (Bar)
with chart_col1:
    st.subheader("Grades by Subject")
    grades_by_subject = df_all.groupby("code")["grade"].mean().reset_index()
    
    fig_subject = px.bar(
        grades_by_subject,
        x="code",
        y="grade",
        title="Average Grade per Subject",
        labels={"code": "Subject", "grade": "Grade (1.0 best, 4.0 worst)"},
        height=400,
        color="grade",
        color_continuous_scale="RdYlGn_r"
    )
    fig_subject.add_hline(y=cumulative_gpa, line_dash="dash", line_color="red", annotation_text="GPA")
    st.plotly_chart(fig_subject, width='stretch')

# Chart 2: Grade Trend Over Time (Line)
with chart_col2:
    st.subheader("Grade Trends Over Time")
    grades_by_term = (
        df_all.groupby(["period_label", "period_sort"], as_index=False)["grade"]
        .mean()
        .sort_values("period_sort")
    )
    
    fig_trend = px.line(
        grades_by_term,
        x="period_label",
        y="grade",
        markers=True,
        title="Average Grade per Term",
        labels={"period_label": "Semester / Term", "grade": "Grade (1.0 best, 4.0 worst)"},
        height=400
    )
    st.plotly_chart(fig_trend, width='stretch')

# ============================================================================
# SECTION 4: TERM-SPECIFIC ANALYSIS
# ============================================================================
st.divider()
st.subheader("📋 Term-by-Term Analysis")

# Calculate GPA per term
term_analysis = df_all.groupby(["period_label", "period_sort"]).agg({
    "grade": ["mean", "count", "min", "max"]
}).reset_index()
term_analysis.columns = ["Term", "Sort", "GPA", "Courses", "Lowest", "Highest"]
term_analysis = term_analysis.round(1)
term_analysis = term_analysis.sort_values("Sort")
term_analysis = term_analysis.drop(columns=["Sort"])

st.dataframe(term_analysis, width='stretch', hide_index=True)

st.divider()
st.info("💡 Tip: Click on your name in the top-left to view your profile. Contact your advisor for grade appeals.")