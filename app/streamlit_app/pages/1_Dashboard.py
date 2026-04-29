import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
from datetime import datetime, timedelta
from utils.auth import require_login, current_user
from utils.db import query, execute

st.set_page_config(page_title="Dashboard", layout="wide")

require_login()
user = current_user()
role = user.get("role")

st.title("📊 Dashboard")


def _normalize_grade_series(df: pd.DataFrame, col: str = "grade") -> pd.DataFrame:
    """Convert grades to numeric, keep only valid values, and round to 1 decimal."""
    if col not in df.columns:
        return df
    cleaned = df.copy()
    cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce")
    cleaned = cleaned[cleaned[col].notna()]
    cleaned[col] = cleaned[col].round(1)
    return cleaned


def _extract_term_name(term_value: str) -> str:
    """Map raw term text to Midterm/Finals buckets."""
    normalized = str(term_value or "").strip().lower()
    if "mid" in normalized:
        return "Midterm"
    if "final" in normalized:
        return "Finals"
    return "Other"

# ============================================================================
# STUDENT DASHBOARD
# ============================================================================
if role == "student":
    st.subheader(f"Welcome, {user.get('full_name')}!")
    
    # Fetch student data
    student_id = user.get("id")
    
    # KPI 1: GPA
    grades_result = query(
        "SELECT AVG(grade) as avg_grade, COUNT(grade) as total_grades FROM grades WHERE student_id=%s",
        (student_id,),
        one=True
    )
    gpa = round(grades_result["avg_grade"], 1) if grades_result and grades_result["avg_grade"] else 0.0
    
    # KPI 2: Pending Requests
    pending_requests = query(
        "SELECT COUNT(*) as count FROM requests WHERE student_id=%s AND status='pending'",
        (student_id,),
        one=True
    )
    pending_count = pending_requests["count"] if pending_requests else 0
    
    # KPI 3: Unread Announcements (simplified: count all)
    announcements_count = query(
        "SELECT COUNT(*) as count FROM announcements",
        one=True
    )
    unread_count = announcements_count["count"] if announcements_count else 0
    
    # Display KPIs
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("📈 GPA", gpa, "1.0 highest • >3.0 failing")
    with col2:
        st.metric("⏳ Pending Requests", pending_count)
    with col3:
        st.metric("🔔 Announcements", unread_count)
    
    st.divider()
    
    # Charts: Grade Trends & Weekly Schedule
    chart_col1, chart_col2 = st.columns(2)
    
    # Chart 1: Grade Trends (Line Chart)
    with chart_col1:
        st.subheader("📈 Grade Trends")
        grades_data = query(
            """SELECT s.code, g.grade, g.term, g.student_id
               FROM grades g
               JOIN subjects s ON g.subject_id = s.id
               WHERE g.student_id = %s
               ORDER BY g.term DESC, s.code ASC""",
            (student_id,)
        )
        
        if grades_data:
            df_grades = _normalize_grade_series(pd.DataFrame(grades_data), "grade")
            if df_grades.empty:
                st.info("No graded records yet.")
            else:
                # Create line chart by subject
                fig_grades = px.line(
                    df_grades,
                    x="term",
                    y="grade",
                    color="code",
                    markers=True,
                    title="Your Grades Over Time",
                    labels={"grade": "Grade (1.0 best, 4.0 worst)", "term": "Term", "code": "Subject"},
                    height=400
                )
                fig_grades.update_layout(hovermode="x unified")
                st.plotly_chart(fig_grades, width='stretch')
        else:
            st.info("No grades recorded yet.")
    
    # Chart 2: Weekly Schedule (Bar Chart)
    with chart_col2:
        st.subheader("📅 Weekly Schedule")
        schedule_data = query(
            """SELECT sch.day_of_week, s.code, sch.start_time, sch.end_time, sch.location
               FROM schedule sch
               JOIN subjects s ON sch.subject_id = s.id
               WHERE sch.subject_id IN (
                   SELECT DISTINCT subject_id FROM grades WHERE student_id = %s
               )
               ORDER BY CASE sch.day_of_week
                   WHEN 'Monday' THEN 1
                   WHEN 'Tuesday' THEN 2
                   WHEN 'Wednesday' THEN 3
                   WHEN 'Thursday' THEN 4
                   WHEN 'Friday' THEN 5
                   WHEN 'Saturday' THEN 6
                   WHEN 'Sunday' THEN 7
               END""",
            (student_id,)
        )
        
        if schedule_data:
            df_schedule = pd.DataFrame(schedule_data)
            
            # Count classes per day
            schedule_summary = df_schedule.groupby("day_of_week").size().reset_index(name="classes")
            
            # Reorder days
            day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
            schedule_summary["day_of_week"] = pd.Categorical(
                schedule_summary["day_of_week"],
                categories=day_order,
                ordered=True
            )
            schedule_summary = schedule_summary.sort_values("day_of_week")
            
            fig_schedule = px.bar(
                schedule_summary,
                x="day_of_week",
                y="classes",
                title="Classes Per Day",
                labels={"day_of_week": "Day", "classes": "Number of Classes"},
                height=400,
                color="classes",
                color_continuous_scale="Blues"
            )
            fig_schedule.update_layout(showlegend=False)
            st.plotly_chart(fig_schedule, width='stretch')
        else:
            st.info("No schedule data available.")
    
    # Additional: Grade Details Table
    st.divider()
    st.subheader("📋 Grade Details")
    
    grades_table = query(
        """SELECT s.code, s.title, g.grade, g.term
           FROM grades g
           JOIN subjects s ON g.subject_id = s.id
           WHERE g.student_id = %s
           ORDER BY g.term DESC, s.code ASC""",
        (student_id,)
    )
    
    if grades_table:
        df = _normalize_grade_series(pd.DataFrame(grades_table), "grade")
        if df.empty:
            st.info("No graded records found.")
        else:
            def _highlight_failed(val):
                if pd.notna(val) and float(val) > 3.0:
                    return "background-color: #ffcccc; color: #7a0000;"
                return ""

            st.dataframe(df.style.map(_highlight_failed, subset=["grade"]), width='stretch', hide_index=True)
    else:
        st.info("No grades found.")

# ============================================================================
# PROFESSOR DASHBOARD
# ============================================================================
elif role == "professor":
    st.subheader(f"Welcome, {user.get('full_name')}!")
    
    professor_id = user.get("id")
    
    # KPI 1: Average GPA of students in professor's courses
    avg_gpa_result = query(
        """SELECT AVG(g.grade) as avg_gpa
           FROM grades g
           WHERE g.grade IS NOT NULL
           AND g.subject_id IN (
               SELECT DISTINCT subject_id FROM schedule WHERE professor_id = %s
           )""",
        (professor_id,),
        one=True
    )
    avg_gpa = round(avg_gpa_result["avg_gpa"], 1) if avg_gpa_result and avg_gpa_result["avg_gpa"] else 0.0
    
    # KPI 2: Pending Requests (for professor's courses)
    pending_prof_requests = query(
        """SELECT COUNT(*) as count FROM requests r
           WHERE r.status = 'pending'
           AND r.subject_id IN (
               SELECT DISTINCT subject_id FROM schedule WHERE professor_id = %s
           )""",
        (professor_id,),
        one=True
    )
    pending_prof_count = pending_prof_requests["count"] if pending_prof_requests else 0
    
    # KPI 3: Response Time (dummy: average days to resolve)
    response_time_result = query(
        """SELECT AVG(julianday(updated_at) - julianday(created_at)) as avg_response_days
           FROM requests r
           WHERE r.status IN ('approved', 'rejected')
           AND r.subject_id IN (
               SELECT DISTINCT subject_id FROM schedule WHERE professor_id = %s
           )""",
        (professor_id,),
        one=True
    )
    avg_response_days = round(response_time_result["avg_response_days"], 1) if response_time_result and response_time_result["avg_response_days"] else 0
    
    # KPI 4: Active Announcements
    active_announcements = query(
        "SELECT COUNT(*) as count FROM announcements WHERE author_id = %s",
        (professor_id,),
        one=True
    )
    active_ann_count = active_announcements["count"] if active_announcements else 0
    
    # Display KPIs
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("📊 Avg Student GPA", avg_gpa, "1.0 highest • >3.0 failing")
    with col2:
        st.metric("⏳ Pending Requests", pending_prof_count)
    with col3:
        st.metric("⚡ Avg Response Time", f"{avg_response_days} days")
    with col4:
        st.metric("📢 Active Announcements", active_ann_count)
    
    st.divider()
    
    # Charts
    chart_col1, chart_col2 = st.columns(2)
    
    # Chart 1: Request Status Distribution (Pie)
    with chart_col1:
        st.subheader("📋 Request Status Distribution")
        request_status_data = query(
            """SELECT status, COUNT(*) as count
               FROM requests r
               WHERE r.subject_id IN (
                   SELECT DISTINCT subject_id FROM schedule WHERE professor_id = %s
               )
               GROUP BY status""",
            (professor_id,)
        )
        
        if request_status_data:
            df_requests = pd.DataFrame(request_status_data)
            fig_requests = px.pie(
                df_requests,
                values="count",
                names="status",
                title="Requests by Status",
                height=400
            )
            st.plotly_chart(fig_requests, width='stretch')
        else:
            st.info("No requests data.")
    
    # Chart 2: Student Performance (Bar)
    with chart_col2:
        st.subheader("🎓 Student Performance")
        performance_data = query(
            """SELECT s.code, AVG(g.grade) as avg_grade, COUNT(g.id) as student_count
               FROM (
                   SELECT DISTINCT subject_id
                   FROM schedule
                   WHERE professor_id = %s
               ) ps
               JOIN subjects s ON ps.subject_id = s.id
               LEFT JOIN grades g ON g.subject_id = s.id
               WHERE g.grade IS NOT NULL
               GROUP BY s.id, s.code""",
            (professor_id,)
        )
        
        if performance_data:
            df_perf = pd.DataFrame(performance_data)
            fig_perf = px.bar(
                df_perf,
                x="code",
                y="avg_grade",
                color="student_count",
                title="Average Grade by Subject",
                labels={"code": "Subject", "avg_grade": "Avg Grade", "student_count": "# Students"},
                height=400
            )
            st.plotly_chart(fig_perf, width='stretch')
        else:
            st.info("No performance data.")

# ============================================================================
# ADMIN DASHBOARD
# ============================================================================
elif role == "admin":
    st.subheader(f"Welcome, {user.get('full_name')} (Admin)")
    
    # KPI 1: Total Students
    total_students = query(
        "SELECT COUNT(*) as count FROM users WHERE role='student'",
        one=True
    )
    student_count = total_students["count"] if total_students else 0
    
    # KPI 2: Total Requests (by status)
    total_requests = query(
        "SELECT COUNT(*) as count FROM requests",
        one=True
    )
    total_req_count = total_requests["count"] if total_requests else 0
    
    # KPI 3: Total Announcements
    total_announcements = query(
        "SELECT COUNT(*) as count FROM announcements",
        one=True
    )
    total_ann_count = total_announcements["count"] if total_announcements else 0
    
    # KPI 4: Users Breakdown
    users_breakdown = query(
        """SELECT role, COUNT(*) as count FROM users GROUP BY role"""
    )
    professors_count = sum([u["count"] for u in users_breakdown if u["role"] == "professor"]) if users_breakdown else 0
    admins_count = sum([u["count"] for u in users_breakdown if u["role"] == "admin"]) if users_breakdown else 0
    
    # Display KPIs
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("👥 Total Students", student_count)
    with col2:
        st.metric("📋 Total Requests", total_req_count)
    with col3:
        st.metric("📢 Announcements", total_ann_count)
    with col4:
        st.metric("🏫 Professors", professors_count)
    
    st.divider()
    
    # Charts
    chart_col1, chart_col2, chart_col3 = st.columns(3)
    
    # Chart 1: Requests by Status (Pie)
    with chart_col1:
        st.subheader("📋 Requests by Status")
        req_status = query(
            """SELECT status, COUNT(*) as count FROM requests GROUP BY status"""
        )
        
        if req_status:
            df_req_status = pd.DataFrame(req_status)
            fig_req_status = px.pie(
                df_req_status,
                values="count",
                names="status",
                title="Request Status Distribution",
                height=400
            )
            st.plotly_chart(fig_req_status, width='stretch')
        else:
            st.info("No requests.")
    
    # Chart 2: Users Breakdown (Bar)
    with chart_col2:
        st.subheader("👥 Users by Role")
        if users_breakdown:
            df_users = pd.DataFrame(users_breakdown)
            fig_users = px.bar(
                df_users,
                x="role",
                y="count",
                title="User Distribution",
                labels={"role": "Role", "count": "Count"},
                height=400,
                color="role"
            )
            st.plotly_chart(fig_users, width='stretch')
        else:
            st.info("No user data.")
    
    # Chart 3: Grade Statistics (Scatter)
    with chart_col3:
        st.subheader("📊 Grade Distribution")
        grades_stats = query(
            """SELECT g.id, g.grade, s.code, u.full_name
               FROM grades g
               JOIN subjects s ON g.subject_id = s.id
               JOIN users u ON g.student_id = u.id
               LIMIT 100"""
        )
        
        if grades_stats:
            df_grades_stats = _normalize_grade_series(pd.DataFrame(grades_stats), "grade")
            if df_grades_stats.empty:
                st.info("No grade data.")
            else:
                fig_grades_scatter = px.scatter(
                    df_grades_stats,
                    x="code",
                    y="grade",
                    hover_data=["full_name"],
                    title="Grades by Subject (Sample)",
                    labels={"code": "Subject", "grade": "Grade"},
                    height=400,
                    color="grade",
                    color_continuous_scale="RdYlGn_r"
                )
                st.plotly_chart(fig_grades_scatter, width='stretch')
        else:
            st.info("No grade data.")

    # System Statistics Table
    st.subheader("📊 System Statistics")
    
    stats_col1, stats_col2, stats_col3 = st.columns(3)
    
    with stats_col1:
        subjects_count = query("SELECT COUNT(*) as count FROM subjects", one=True)
        st.metric("📚 Subjects", subjects_count["count"] if subjects_count else 0)
    
    with stats_col2:
        avg_grade_result = query(
            "SELECT AVG(grade) as avg_grade FROM grades WHERE grade IS NOT NULL",
            one=True,
        )
        avg_grade = (
            round(float(avg_grade_result["avg_grade"]), 1)
            if avg_grade_result and avg_grade_result.get("avg_grade") is not None
            else 0.0
        )
        st.metric("📈 Average Grade", avg_grade, "1.0 highest • >3.0 failing")
    
    with stats_col3:
        schedules_count = query("SELECT COUNT(*) as count FROM schedule", one=True)
        st.metric("⏰ Schedule Entries", schedules_count["count"] if schedules_count else 0)

else:
    st.warning("Unknown role. Please log out and log in again.")