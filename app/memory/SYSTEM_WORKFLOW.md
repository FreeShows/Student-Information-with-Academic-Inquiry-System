# Student Academic Inquiry System Workflow

## 1) Access and Identity
- User signs in from the login page.
- Role-based access controls route users to allowed features:
  - student
  - professor
  - admin
- Admin users can require 2FA verification.

## 2) Academic Operations
- Students use:
  - Dashboard (KPIs)
  - Academic Inquiry (semester/term grade view)
  - Schedule (calendar, conflict check, AI analysis)
- Professors/Admin use Grade Management to encode grades by:
  - Semester: First Sem, Second Sem
  - Term: Midterm, Finals

## 3) Requests and Decisions
- Student submits a request (default status: pending).
- Professor/Admin processes requests with controlled transitions:
  - pending -> in_review | approved | rejected
  - in_review -> pending | approved | rejected
  - approved/rejected are terminal states
- Rejection requires reason text.
- Status update sends email notification to the student.

## 4) Announcements and Notifications
- Admin/Professor posts announcements with audience targeting.
- Optional auto-email broadcast sends announcement content to recipients.

## 5) Governance and Reporting
- Admin Console supports user management and password reset.
- CSV export is available for operational tables.

## Data Rules
- Grades must follow standard period labels:
  - First Sem - Midterm
  - First Sem - Finals
  - Second Sem - Midterm
  - Second Sem - Finals
- Schedule page warns when overlapping class times are detected.
