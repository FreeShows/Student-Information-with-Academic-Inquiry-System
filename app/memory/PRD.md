"# Scholaris · Student Information System (SIS)

## Original problem statement
Build a full-stack Streamlit + MySQL Student Information System with Student / IT Professor / Admin roles supporting: Authentication, Academic Inquiry (grades + GPA), Class Schedule with AI-powered email summary, persistent OpenAI chatbot, Announcements with email broadcast, and Online Request submission/tracking. Dashboards per role with KPIs, Plotly charts, CSV export, bulk email.

## Tech stack
- **Frontend**: Streamlit (multi-page) on port 3000 (replacing React)
- **Database**: MariaDB 10.11 (MySQL-compatible) at 127.0.0.1:3306, DB `sis_db`
- **AI**: OpenAI `gpt-4o-mini` via Emergent Universal Key + `emergentintegrations` lib
- **Email**: Resend (`resend` Python SDK), sender `onboarding@resend.dev`
- **Charts**: Plotly (line, bar, pie, scatter, heatmap, timeline)
- **Supervisor-managed**: `mariadb` + `streamlit` services

## Key implemented features (2026-02)
- Session-based auth with SHA-256 password hashing, 3 roles
- Seeded demo data: 3 students, 1 prof, 1 admin, 5 IT subjects, 45 grades, 15 schedule rows, 2 announcements, 2 requests
- Role-specific dashboards with Plotly KPIs & charts
- Academic Inquiry (grade table, trend, by-subject bar) with term/subject filters
- Schedule page (calendar/table/AI-analyze + email)
- Online Requests: submit/track (students) + approve/reject/in_review (prof/admin) with email notifications
- Announcements: post + broadcast email + audience targeting + unread counter
- Persistent AI chatbot: per-user session, DB-persisted history, role-aware context
- Admin console: user create/delete/reset, bulk email, CSV export (4 tables)

## Files
```
/app/streamlit_app/
  app.py, .env, .streamlit/config.toml
  utils/ (db.py, auth.py, ai.py, email_svc.py, theme.py, helpers.py)
  pages/ (1_Dashboard, 2_Academic_Inquiry, 3_Schedule, 4_Requests,
          5_Announcements, 6_AI_Chatbot, 7_Admin)
/etc/supervisor/conf.d/supervisord_streamlit.conf   (mariadb + streamlit)
```

## Prioritised backlog
- **P1**: Professor-specific grade-entry page (currently read-only). Add 2FA for admin.
- **P1**: Weekly-schedule ICS export + calendar sync for Gmail/Outlook.
- **P2**: File attachments on requests (Resend supports attachments).
- **P2**: Streaming AI responses in chatbot (token-by-token).
- **P3**: Audit log of admin actions (delete user / reset password).
"