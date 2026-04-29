"""Schedule page with calendar view and AI schedule checker."""
from datetime import datetime, timedelta
from io import BytesIO

import pandas as pd
import plotly.express as px
import streamlit as st
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from utils.ai import chat_with_gpt, format_schedule, get_ai_status
from utils.auth import current_user, require_login
from utils.db import query
from utils.email_svc import send_email, template_schedule

st.set_page_config(page_title="Schedule", layout="wide")

require_login()
user = current_user()
role = user["role"]

if role == "admin":
    st.warning("Admins do not have a class schedule.")
    st.stop()

st.title("📅 Class Schedule")


def _build_schedule_pdf(student_name: str, schedule_rows: list[dict]) -> bytes:
    """Generate a simple schedule PDF."""
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=letter)
    width, height = letter
    y = height - 50

    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawString(50, y, "Weekly Class Schedule")
    y -= 20
    pdf.setFont("Helvetica", 10)
    pdf.drawString(50, y, f"Student: {student_name}")
    y -= 25

    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(50, y, "Day")
    pdf.drawString(120, y, "Time")
    pdf.drawString(230, y, "Subject")
    pdf.drawString(300, y, "Room")
    pdf.drawString(360, y, "Block")
    pdf.drawString(430, y, "Professor")
    y -= 15
    pdf.line(50, y, width - 50, y)
    y -= 15

    pdf.setFont("Helvetica", 9)
    for row in schedule_rows:
        day = str(row.get("day_of_week", ""))
        time_range = f"{_format_time(row.get('start_time'))}-{_format_time(row.get('end_time'))}"
        code = str(row.get("code", ""))
        room = str(row.get("location", ""))
        block = str(row.get("block", ""))
        professor = str(row.get("professor_name", ""))

        if y < 60:
            pdf.showPage()
            y = height - 50
            pdf.setFont("Helvetica", 9)

        pdf.drawString(50, y, day[:12])
        pdf.drawString(120, y, time_range[:16])
        pdf.drawString(230, y, code[:12])
        pdf.drawString(300, y, room[:10])
        pdf.drawString(360, y, block[:10])
        pdf.drawString(430, y, professor[:24])
        y -= 14

    pdf.save()
    buffer.seek(0)
    return buffer.getvalue()


def _format_time(value):
    """Normalize time-like values (str/time/timedelta) to HH:MM."""
    if value is None:
        return "TBD"
    if hasattr(value, "total_seconds"):
        total_seconds = int(value.total_seconds())
        hours = (total_seconds // 3600) % 24
        minutes = (total_seconds % 3600) // 60
        return f"{hours:02d}:{minutes:02d}"
    if hasattr(value, "hour") and hasattr(value, "minute"):
        return f"{int(value.hour):02d}:{int(value.minute):02d}"
    value_str = str(value).strip()
    if not value_str:
        return "TBD"
    parts = value_str.split(":")
    if len(parts) >= 2:
        return f"{parts[0].zfill(2)}:{parts[1].zfill(2)}"
    return value_str


def load_schedule_rows():
    base_sql = """
        SELECT sch.id, sch.day_of_week, sch.start_time, sch.end_time, sch.location,
               s.code, s.title, sch.block, u.full_name AS professor_name
        FROM schedule sch
        JOIN subjects s ON sch.subject_id = s.id
        JOIN users u ON sch.professor_id = u.id
    """
    # SQLite-compatible day ordering using CASE instead of MySQL FIELD()
    day_order_sql = """
        ORDER BY CASE sch.day_of_week
            WHEN 'Monday' THEN 1
            WHEN 'Tuesday' THEN 2
            WHEN 'Wednesday' THEN 3
            WHEN 'Thursday' THEN 4
            WHEN 'Friday' THEN 5
            WHEN 'Saturday' THEN 6
            WHEN 'Sunday' THEN 7
        END,
        sch.start_time
    """
    
    if role == "student":
        return query(
            base_sql
            + """
            WHERE sch.subject_id IN (
                SELECT DISTINCT subject_id FROM grades WHERE student_id = %s
            )
            """
            + day_order_sql,
            (user["id"],),
        )
    if role == "professor":
        return query(
            base_sql
            + "WHERE sch.professor_id = %s"
            + day_order_sql,
            (user["id"],),
        )
    return query(
        base_sql + day_order_sql
    )


rows = load_schedule_rows()
if not rows:
    st.info("No schedule records found for your account.")
    st.stop()

df = pd.DataFrame(rows)
df["start_text"] = df["start_time"].apply(_format_time)
df["end_text"] = df["end_time"].apply(_format_time)
df["time_range"] = df["start_text"] + " - " + df["end_text"]

day_map = {
    "Monday": 1,
    "Tuesday": 2,
    "Wednesday": 3,
    "Thursday": 4,
    "Friday": 5,
    "Saturday": 6,
    "Sunday": 7,
}
base_monday = datetime(2026, 1, 5)
df["day_index"] = df["day_of_week"].map(day_map)
df["date_str"] = df["day_index"].apply(
    lambda idx: (base_monday + timedelta(days=int(idx) - 1)).strftime("%Y-%m-%d")
)
df["start_dt"] = pd.to_datetime(
    df["date_str"] + " " + df["start_text"],
    errors="coerce",
)
df["end_dt"] = pd.to_datetime(
    df["date_str"] + " " + df["end_text"],
    errors="coerce",
)

# Detect overlapping classes per day.
conflicts = []
for day, day_df in df.sort_values(["day_of_week", "start_dt"]).groupby("day_of_week"):
    day_rows = day_df.to_dict("records")
    for idx in range(len(day_rows) - 1):
        current = day_rows[idx]
        nxt = day_rows[idx + 1]
        if pd.notna(current["end_dt"]) and pd.notna(nxt["start_dt"]) and current["end_dt"] > nxt["start_dt"]:
            conflicts.append(
                f"{day}: {current['code']} ({current['time_range']}) overlaps {nxt['code']} ({nxt['time_range']})"
            )

if conflicts:
    st.error("Schedule conflict detected:\n\n- " + "\n- ".join(conflicts))
else:
    st.success("No schedule conflicts detected.")

st.subheader("Quick Stats")
col1, col2, col3 = st.columns(3)
with col1:
    st.metric("Total Class Blocks", len(df))
with col2:
    st.metric("Subjects", int(df["code"].nunique()))
with col3:
    today = datetime.now().strftime("%A")
    today_count = len(df[df["day_of_week"] == today])
    st.metric("Classes Today", today_count)

st.divider()
st.subheader("Schedule Table")
table_columns = ["day_of_week", "time_range", "code", "title", "location", "block"]
column_names = {
    "day_of_week": "Day",
    "time_range": "Time",
    "code": "Subject Code",
    "title": "Subject",
    "location": "Room",
    "block": "Block",
}
if role != "professor":
    table_columns.append("professor_name")
    column_names["professor_name"] = "Professor"

st.dataframe(
    df[table_columns].rename(columns=column_names),
    width='stretch',
    hide_index=True,
)

st.divider()
st.subheader("Email Schedule")
schedule_text = format_schedule(df.to_dict("records"))
if st.button("Send Schedule to My Email", width='stretch'):
    html, text = template_schedule(user["full_name"], schedule_text)
    target_email = "juliuscausing48@gmail.com"
    schedule_pdf = _build_schedule_pdf(user["full_name"], df.to_dict("records"))
    ok, info = send_email(
        target_email,
        "Your Weekly Class Schedule",
        html,
        text,
        attachments=[
            {
                "filename": "weekly_class_schedule.pdf",
                "content": schedule_pdf,
                "mime_type": "application/pdf",
            }
        ],
    )
    if ok:
        st.success(f"Schedule PDF emailed to {target_email}.")
    else:
        st.error(f"Email failed: {info}")