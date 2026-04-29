"""AI Chatbot - Persistent chat interface backed by local QVAC."""
import streamlit as st
import json
from datetime import datetime
from utils.auth import require_login, current_user
from utils.db import query, execute
from utils.ai import chat_with_gpt

st.set_page_config(page_title="AI Chatbot", layout="wide")

require_login()
user = current_user()
user_id = user.get("id")
role = user.get("role")

st.title("🤖 AI Chatbot Assistant")

# ============================================================================
# LOAD OR CREATE CHAT SESSION
# ============================================================================

# Initialize session state for chat
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []
    
    # Load previous chat history from DB
    session_data = query(
        "SELECT session_data FROM chat_sessions WHERE user_id = %s ORDER BY created_at DESC LIMIT 1",
        (user_id,),
        one=True
    )
    
    if session_data and session_data.get("session_data"):
        try:
            st.session_state.chat_messages = json.loads(session_data["session_data"])
        except Exception:
            st.session_state.chat_messages = []

if "session_id" not in st.session_state:
    # Get or create session
    existing_session = query(
        "SELECT id FROM chat_sessions WHERE user_id = %s ORDER BY created_at DESC LIMIT 1",
        (user_id,),
        one=True
    )
    if existing_session:
        st.session_state.session_id = existing_session["id"]
    else:
        st.session_state.session_id = None

# ============================================================================
# BUILD CONTEXT FROM USER DATA
# ============================================================================

def build_user_context():
    """Build context string from user's data (grades, schedule, pending requests)."""
    context_parts = []
    
    # Add user info
    context_parts.append(f"User: {user.get('full_name')} ({role})")
    
    if role == "student":
        # Add grades summary
        grades = query(
            """SELECT s.code, g.grade, g.term FROM grades g
               JOIN subjects s ON g.subject_id = s.id
               WHERE g.student_id = %s ORDER BY g.term DESC LIMIT 10""",
            (user_id,)
        )
        if grades:
            numeric_grades = [g["grade"] for g in grades if g.get("grade") is not None]
            if numeric_grades:
                avg_grade = sum(numeric_grades) / len(numeric_grades)
                context_parts.append(
                    f"\nRecent Grades: {len(grades)} recorded ({len(numeric_grades)} graded, avg: {round(avg_grade, 2)})"
                )
            else:
                context_parts.append(f"\nRecent Grades: {len(grades)} recorded (no finalized grades yet)")
            for g in grades[:5]:
                context_parts.append(f"  - {g['code']}: {g['grade']} ({g['term']})")
        
        # Add schedule info
        schedule = query(
            """SELECT s.code, sch.day_of_week, sch.start_time FROM schedule sch
               JOIN subjects s ON sch.subject_id = s.id
               WHERE sch.subject_id IN (SELECT DISTINCT subject_id FROM grades WHERE student_id = %s)
               LIMIT 10""",
            (user_id,)
        )
        if schedule:
            context_parts.append(f"\nCourses Enrolled: {len(set([s['code'] for s in schedule]))}")
            for s in schedule[:5]:
                context_parts.append(f"  - {s['code']}: {s['day_of_week']} at {s['start_time']}")
        
        # Add pending requests
        pending_reqs = query(
            "SELECT COUNT(*) as count FROM requests WHERE student_id = %s AND status = 'pending'",
            (user_id,),
            one=True
        )
        if pending_reqs and pending_reqs["count"] > 0:
            context_parts.append(f"\nPending Requests: {pending_reqs['count']}")
    
    elif role == "professor":
        # Add courses taught
        courses = query(
            """SELECT DISTINCT s.code, s.title FROM schedule sch
               JOIN subjects s ON sch.subject_id = s.id
               WHERE sch.professor_id = %s""",
            (user_id,)
        )
        if courses:
            context_parts.append(f"\nCourses Teaching: {len(courses)}")
            for c in courses[:5]:
                context_parts.append(f"  - {c['code']}: {c['title']}")
        
        # Add pending requests for courses
        pending_reqs = query(
            """SELECT COUNT(*) as count FROM requests r
               WHERE r.status = 'pending' AND r.subject_id IN 
               (SELECT DISTINCT subject_id FROM schedule WHERE professor_id = %s)""",
            (user_id,),
            one=True
        )
        if pending_reqs and pending_reqs["count"] > 0:
            context_parts.append(f"\nPending Student Requests: {pending_reqs['count']}")
    
    return "\n".join(context_parts)

# ============================================================================
# DISPLAY CHAT HISTORY
# ============================================================================

st.subheader(f"Chat with AI Assistant • {user.get('full_name')}")

# Display chat messages
for message in st.session_state.chat_messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# ============================================================================
# CHAT INPUT & PROCESSING
# ============================================================================

# User input
user_input = st.chat_input("Ask me about your grades, schedule, or request assistance...")

if user_input:
    # Save and render user message immediately
    st.session_state.chat_messages.append({
        "role": "user",
        "content": user_input
    })
    with st.chat_message("user"):
        st.markdown(user_input)

    # Build context and call the model with a spinner (video-style UX)
    user_context = build_user_context()
    system_prompt = f"""You are a helpful university assistant chatbot. You help students, professors, and admins with academic inquiries.

Context about the user:
{user_context}

Be concise, helpful, and professional. If asked about specific data (grades, schedule, requests), refer to the information provided in the context above.
If you don't know something, offer to help them contact their advisor or the admin office."""

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            ai_response = chat_with_gpt(
                messages=st.session_state.chat_messages,
                system_prompt=system_prompt
            )
        
        # Check if response contains service error messages
        if "AI request failed" in ai_response or "AI service error" in ai_response or "AI service is offline" in ai_response:
            st.error(ai_response)
        else:
            st.markdown(ai_response)

    # Save assistant response
    st.session_state.chat_messages.append({
        "role": "assistant",
        "content": ai_response
    })

    # Persist session to DB
    try:
        session_data_json = json.dumps(st.session_state.chat_messages)

        if st.session_state.session_id:
            execute(
                """UPDATE chat_sessions SET session_data = %s, updated_at = %s 
                   WHERE id = %s""",
                (session_data_json, datetime.now(), st.session_state.session_id)
            )
        else:
            session_id = execute(
                """INSERT INTO chat_sessions (user_id, session_data, created_at, updated_at)
                   VALUES (%s, %s, %s, %s)""",
                (user_id, session_data_json, datetime.now(), datetime.now())
            )
            st.session_state.session_id = session_id
    except Exception as e:
        st.warning(f"Could not save chat history: {e}")

# ============================================================================
# SIDEBAR: CHAT CONTROLS
# ============================================================================

st.divider()

if st.button("🔄 Clear Chat History"):
    st.session_state.chat_messages = []
    st.session_state.session_id = None
    st.success("Chat history cleared!")
    st.rerun()

st.info("""
💡 **Tips:**
- Ask about your grades, average, or schedule
- Request course information or academic guidance
- I have access to your academic data in context
- Chat history is saved automatically
""")
