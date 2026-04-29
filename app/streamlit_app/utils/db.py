"""Database connection and utilities."""
import os
import sqlite3
from pathlib import Path
import mysql.connector
from mysql.connector import Error
from dotenv import load_dotenv
import streamlit as st

load_dotenv()

# Configuration
DB_CONFIG = {
    "host": os.getenv("MYSQL_HOST", "127.0.0.1"),
    "port": int(os.getenv("MYSQL_PORT", 3306)),
    "user": os.getenv("MYSQL_USER", "sis_user"),
    "password": os.getenv("MYSQL_PASSWORD", "sis_pass_123"),
    "database": os.getenv("MYSQL_DATABASE", "sis_db"),
}

SQLITE_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "sis_local.db"
USE_SQLITE = False


def _sqlite_enabled() -> bool:
    """Whether SQLite fallback backend is active."""
    return USE_SQLITE


def _ensure_sqlite_dir():
    SQLITE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def _switch_to_sqlite(reason: str):
    """Switch backend to SQLite and show a startup warning."""
    global USE_SQLITE
    USE_SQLITE = True
    st.warning(reason)


def _adapt_sql(sql: str) -> str:
    """Convert MySQL placeholders to SQLite placeholders."""
    return sql.replace("%s", "?") if _sqlite_enabled() else sql


def _get_connection():
    """Get a database connection."""
    if _sqlite_enabled():
        _ensure_sqlite_dir()
        conn = sqlite3.connect(SQLITE_DB_PATH)
        conn.row_factory = sqlite3.Row
        return conn

    try:
        return mysql.connector.connect(**DB_CONFIG)
    except Error as e:
        error_str = str(e)
        recoverable = (
            "1044" in error_str
            or "1045" in error_str
            or "1049" in error_str
            or "2003" in error_str
            or "Access denied" in error_str
            or "Unknown database" in error_str
            or "Can't connect to MySQL server" in error_str
            or "10061" in error_str
        )
        if recoverable:
            _switch_to_sqlite(
                "MySQL connection is unavailable for the configured credentials. "
                f"Using local SQLite fallback: `{SQLITE_DB_PATH.name}`."
            )
            create_tables()
            seed_demo_data()
            _ensure_sqlite_dir()
            conn = sqlite3.connect(SQLITE_DB_PATH)
            conn.row_factory = sqlite3.Row
            return conn
        raise RuntimeError(f"Database connection failed: {e}")


def query(sql, params=None, one=False):
    """Execute a SELECT query and return results."""
    conn = None
    cursor = None
    try:
        conn = _get_connection()
        if _sqlite_enabled():
            cursor = conn.cursor()
            cursor.execute(_adapt_sql(sql), params or ())
            if one:
                row = cursor.fetchone()
                result = dict(row) if row else None
            else:
                result = [dict(r) for r in cursor.fetchall()]
        else:
            cursor = conn.cursor(dictionary=True)
            cursor.execute(sql, params or ())
            if one:
                result = cursor.fetchone()
            else:
                result = cursor.fetchall()
        cursor.close()
        conn.close()
        return result
    except Exception as e:
        raise RuntimeError(f"Query failed: {e}")


def execute(sql, params=None):
    """Execute an INSERT/UPDATE/DELETE query."""
    conn = None
    cursor = None
    try:
        conn = _get_connection()
        cursor = conn.cursor()
        cursor.execute(_adapt_sql(sql), params or ())
        conn.commit()
        result = cursor.lastrowid if hasattr(cursor, "lastrowid") else None
        cursor.close()
        conn.close()
        return result
    except Exception as e:
        if conn:
            conn.rollback()
        raise RuntimeError(f"Execute failed: {e}")


def init_db():
    """Initialize database schema and seed demo data."""
    global USE_SQLITE

    # First, try connecting directly to the target MySQL database.
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        conn.close()
        USE_SQLITE = False
    except Exception as e:
        error_str = str(e)

        # Connection refused / server unavailable -> fallback to SQLite
        if "2003" in error_str or "Can't connect to MySQL server" in error_str or "10061" in error_str:
            _switch_to_sqlite(
                "MySQL is not reachable on the configured host/port. "
                f"Using local SQLite fallback: `{SQLITE_DB_PATH.name}`."
            )
            create_tables()
            seed_demo_data()
            return

        # If DB doesn't exist, try to create it. If this user cannot create DB, fallback cleanly.
        if "1049" in error_str or "Unknown database" in error_str:
            try:
                conn = mysql.connector.connect(
                    host=DB_CONFIG["host"],
                    port=DB_CONFIG["port"],
                    user=DB_CONFIG["user"],
                    password=DB_CONFIG["password"],
                )
                cursor = conn.cursor()
                cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{DB_CONFIG['database']}`")
                cursor.close()
                conn.close()
                USE_SQLITE = False
            except Exception:
                _switch_to_sqlite(
                    "Configured MySQL database is missing and the current DB user cannot create it. "
                    f"Using local SQLite fallback: `{SQLITE_DB_PATH.name}`."
                )
                create_tables()
                seed_demo_data()
                return

        # Access denied or other auth issues -> fallback to SQLite
        elif "1045" in error_str or "Access denied" in error_str:
            _switch_to_sqlite(
                "MySQL credentials were rejected or have insufficient privileges. "
                f"Using local SQLite fallback: `{SQLITE_DB_PATH.name}`."
            )
            create_tables()
            seed_demo_data()
            return
        else:
            _switch_to_sqlite(
                f"MySQL initialization failed ({error_str}). "
                f"Using local SQLite fallback: `{SQLITE_DB_PATH.name}`."
            )
            create_tables()
            seed_demo_data()
            return

    # Create tables
    create_tables()
    
    # Add columns if they don't exist (best-effort; ignore "already exists").
    if _sqlite_enabled():
        alter_statements = [
            "ALTER TABLE users ADD COLUMN totp_secret TEXT",
            "ALTER TABLE users ADD COLUMN department TEXT",
            "ALTER TABLE users ADD COLUMN block TEXT",
            "ALTER TABLE users ADD COLUMN gender TEXT DEFAULT 'male'",
            "ALTER TABLE requests ADD COLUMN attachment_name TEXT",
            "ALTER TABLE requests ADD COLUMN attachment_data BLOB",
            "ALTER TABLE requests ADD COLUMN target_professor_id INTEGER",
            "ALTER TABLE schedule ADD COLUMN block TEXT",
        ]
    else:
        alter_statements = [
            "ALTER TABLE users ADD COLUMN totp_secret VARCHAR(64) DEFAULT NULL",
            "ALTER TABLE users ADD COLUMN department VARCHAR(80) DEFAULT NULL",
            "ALTER TABLE users ADD COLUMN block VARCHAR(30) DEFAULT NULL",
            "ALTER TABLE users ADD COLUMN gender VARCHAR(10) DEFAULT 'male'",
            "ALTER TABLE requests ADD COLUMN attachment_name VARCHAR(255) DEFAULT NULL",
            "ALTER TABLE requests ADD COLUMN attachment_data LONGBLOB DEFAULT NULL",
            "ALTER TABLE requests ADD COLUMN target_professor_id INT DEFAULT NULL",
            "ALTER TABLE schedule ADD COLUMN block VARCHAR(20)",
        ]

    for alter in alter_statements:
        try:
            execute(alter)
        except Exception:
            pass  # column already exists

    # Seed demo data
    seed_demo_data()


def create_tables():
    """Create all required database tables."""
    if _sqlite_enabled():
        tables = [
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                role TEXT NOT NULL,
                program TEXT,
                year_level INTEGER,
                department TEXT,
                block TEXT,
                gender TEXT DEFAULT 'male',
                totp_secret TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS subjects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                credits INTEGER
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS grades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                subject_id INTEGER NOT NULL,
                grade REAL,
                term TEXT,
                FOREIGN KEY (student_id) REFERENCES users(id),
                FOREIGN KEY (subject_id) REFERENCES subjects(id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS schedule (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject_id INTEGER NOT NULL,
                professor_id INTEGER NOT NULL,
                day_of_week TEXT,
                start_time TEXT,
                end_time TEXT,
                location TEXT,
                block TEXT,
                FOREIGN KEY (subject_id) REFERENCES subjects(id),
                FOREIGN KEY (professor_id) REFERENCES users(id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                subject_id INTEGER,
                target_professor_id INTEGER,
                request_type TEXT,
                description TEXT,
                status TEXT DEFAULT 'pending',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                attachment_name TEXT,
                attachment_data BLOB,
                FOREIGN KEY (student_id) REFERENCES users(id),
                FOREIGN KEY (subject_id) REFERENCES subjects(id),
                FOREIGN KEY (target_professor_id) REFERENCES users(id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS announcements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                author_id INTEGER NOT NULL,
                title TEXT,
                content TEXT,
                audience TEXT DEFAULT 'all',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (author_id) REFERENCES users(id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS chat_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                session_data TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
            """,
        ]
    else:
        tables = [
            """
            CREATE TABLE IF NOT EXISTS users (
                id INT AUTO_INCREMENT PRIMARY KEY,
                username VARCHAR(50) UNIQUE NOT NULL,
                password_hash VARCHAR(64) NOT NULL,
                full_name VARCHAR(100) NOT NULL,
                email VARCHAR(100) UNIQUE NOT NULL,
                role ENUM('student', 'professor', 'admin') NOT NULL,
                program VARCHAR(50),
                year_level INT,
                department VARCHAR(80),
                block VARCHAR(30),
                gender VARCHAR(10) DEFAULT 'male',
                totp_secret VARCHAR(64),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS subjects (
                id INT AUTO_INCREMENT PRIMARY KEY,
                code VARCHAR(20) UNIQUE NOT NULL,
                title VARCHAR(100) NOT NULL,
                credits INT
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS grades (
                id INT AUTO_INCREMENT PRIMARY KEY,
                student_id INT NOT NULL,
                subject_id INT NOT NULL,
                grade DECIMAL(5, 2),
                term VARCHAR(20),
                FOREIGN KEY (student_id) REFERENCES users(id),
                FOREIGN KEY (subject_id) REFERENCES subjects(id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS schedule (
                id INT AUTO_INCREMENT PRIMARY KEY,
                subject_id INT NOT NULL,
                professor_id INT NOT NULL,
                day_of_week VARCHAR(10),
                start_time TIME,
                end_time TIME,
                location VARCHAR(100),
                block VARCHAR(20),
                FOREIGN KEY (subject_id) REFERENCES subjects(id),
                FOREIGN KEY (professor_id) REFERENCES users(id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS requests (
                id INT AUTO_INCREMENT PRIMARY KEY,
                student_id INT NOT NULL,
                subject_id INT,
                target_professor_id INT,
                request_type VARCHAR(50),
                description TEXT,
                status ENUM('pending', 'approved', 'rejected', 'in_review') DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                attachment_name VARCHAR(255),
                attachment_data LONGBLOB,
                FOREIGN KEY (student_id) REFERENCES users(id),
                FOREIGN KEY (subject_id) REFERENCES subjects(id),
                FOREIGN KEY (target_professor_id) REFERENCES users(id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS announcements (
                id INT AUTO_INCREMENT PRIMARY KEY,
                author_id INT NOT NULL,
                title VARCHAR(200),
                content TEXT,
                audience ENUM('all', 'students', 'professors', 'admins') DEFAULT 'all',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (author_id) REFERENCES users(id)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS chat_sessions (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                session_data JSON,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
            """,
        ]
    
    for table_sql in tables:
        try:
            execute(table_sql)
        except Exception as e:
            if "already exists" not in str(e):
                raise


def seed_demo_data():
    """Seed initial demo data."""
    import hashlib
    from datetime import datetime, timedelta

    def hash_password(pwd):
        return hashlib.sha256(pwd.encode("utf-8")).hexdigest()

    def ensure_block_schedules():
        """
        Ensure the 5 fixed blocks exist with non-overlapping times.
        Blocks are globally non-conflicting (different time windows).
        """
        professors = query("SELECT id FROM users WHERE role='professor' ORDER BY username") or []
        subjects = query("SELECT id, code FROM subjects ORDER BY code") or []
        if not professors or not subjects:
            return

        # Fixed, globally non-overlapping time windows per block.
        block_templates = {
            "Block 1": [
                ("Monday", "08:00:00", "09:30:00", "Room 101", "CS101"),
                ("Wednesday", "08:00:00", "09:30:00", "Room 101", "CS101"),
                ("Friday", "08:00:00", "09:30:00", "Room 101", "IT101"),
            ],
            "Block 2": [
                ("Monday", "09:45:00", "11:15:00", "Room 102", "CS102"),
                ("Wednesday", "09:45:00", "11:15:00", "Room 102", "CS102"),
                ("Friday", "09:45:00", "11:15:00", "Room 102", "CS104"),
            ],
            "Block 3": [
                ("Tuesday", "13:00:00", "14:30:00", "Room 201", "CS103"),
                ("Thursday", "13:00:00", "14:30:00", "Room 201", "CS103"),
                ("Friday", "13:00:00", "14:30:00", "Room 201", "IT101"),
            ],
            "Block 4": [
                ("Tuesday", "14:45:00", "16:15:00", "Room 202", "CS104"),
                ("Thursday", "14:45:00", "16:15:00", "Room 202", "CS104"),
                ("Friday", "14:45:00", "16:15:00", "Room 202", "CS101"),
            ],
            "Block 5": [
                ("Monday", "16:30:00", "18:00:00", "Room 301", "IT101"),
                ("Wednesday", "16:30:00", "18:00:00", "Room 301", "CS101"),
                ("Friday", "16:30:00", "18:00:00", "Room 301", "CS102"),
            ],
        }

        code_to_id = {s["code"]: s["id"] for s in subjects if s.get("code")}

        prof_idx = 0
        for block_name, entries in block_templates.items():
            allowed = set()
            for day, start, _end, _room, subject_code in entries:
                subject_id = code_to_id.get(subject_code)
                if subject_id:
                    allowed.add((day, start, subject_id))

            # Remove older non-template rows for this block to guarantee no conflicts.
            existing_rows = query(
                "SELECT id, day_of_week, start_time, subject_id FROM schedule WHERE block=%s",
                (block_name,),
            ) or []
            for r in existing_rows:
                key = (r.get("day_of_week"), str(r.get("start_time")), r.get("subject_id"))
                if key not in allowed:
                    try:
                        execute("DELETE FROM schedule WHERE id=%s", (r["id"],))
                    except Exception:
                        pass

            for day, start, end, room, subject_code in entries:
                subject_id = code_to_id.get(subject_code) or subjects[prof_idx % len(subjects)]["id"]
                professor_id = professors[prof_idx % len(professors)]["id"]
                prof_idx += 1

                exists = query(
                    """
                    SELECT id FROM schedule
                    WHERE block=%s AND day_of_week=%s AND start_time=%s AND subject_id=%s
                    """,
                    (block_name, day, start, subject_id),
                    one=True,
                )
                if exists:
                    continue
                try:
                    execute(
                        "INSERT INTO schedule (subject_id, professor_id, day_of_week, start_time, end_time, location, block) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                        (subject_id, professor_id, day, start, end, room, block_name),
                    )
                except Exception:
                    pass

    def ensure_student_schedule_coverage():
        """Ensure every student is enrolled into their block's fixed schedule subjects."""
        students = query(
            "SELECT id, username, COALESCE(block, 'Block 1') AS block_name FROM users WHERE role='student' ORDER BY username"
        ) or []
        if not students:
            return

        for student in students:
            block_name = student.get("block_name") or "Block 1"
            try:
                execute("UPDATE users SET block=%s WHERE id=%s", (block_name, student["id"]))
            except Exception:
                pass

            block_subjects = query(
                "SELECT DISTINCT subject_id FROM schedule WHERE block=%s ORDER BY subject_id",
                (block_name,),
            ) or []
            for row in block_subjects:
                subject_id = row["subject_id"]
                exists = query(
                    "SELECT id FROM grades WHERE student_id=%s AND subject_id=%s",
                    (student["id"], subject_id),
                    one=True,
                )
                if exists:
                    continue
                try:
                    execute(
                        "INSERT INTO grades (student_id, subject_id, grade, term) VALUES (%s, %s, %s, %s)",
                        (student["id"], subject_id, None, "Enrolled"),
                    )
                except Exception:
                    pass

    # Ensure baseline professor/admin accounts exist even on already-seeded databases.
    baseline_accounts = [
        ("student1", hash_password("student123"), "Ava Marie Johnson", "ava.johnson@student.edu", "student", "Information Technology", 2, "Information Technology Department", "Block 1"),
        ("student2", hash_password("student123"), "Noah Alexander Smith", "noah.smith@student.edu", "student", "Information Technology", 2, "Information Technology Department", "Block 2"),
        ("student3", hash_password("student123"), "Leah Isabelle Chen", "leah.chen@student.edu", "student", "Information Technology", 1, "Information Technology Department", "Block 3"),
        ("student4", hash_password("student123"), "Lucas Benjamin Carter", "lucas.carter@student.edu", "student", "Information Technology", 1, "Information Technology Department", "Block 1"),
        ("student5", hash_password("student123"), "Mia Katherine Rivera", "mia.rivera@student.edu", "student", "Information Technology", 3, "Information Technology Department", "Block 2"),
        ("student6", hash_password("student123"), "Ethan Gabriel Flores", "ethan.flores@student.edu", "student", "Information Technology", 2, "Information Technology Department", "Block 3"),
        ("student7", hash_password("student123"), "Sophia Grace Velasco", "sophia.velasco@student.edu", "student", "Information Technology", 4, "Information Technology Department", "Block 4"),
        ("student8", hash_password("student123"), "Nathan James Delgado", "nathan.delgado@student.edu", "student", "Information Technology", 3, "Information Technology Department", "Block 4"),
        ("student9", hash_password("student123"), "Isabella Rose Navarro", "isabella.navarro@student.edu", "student", "Information Technology", 1, "Information Technology Department", "Block 1"),
        ("student10", hash_password("student123"), "Gabriel Louis Mendoza", "gabriel.mendoza@student.edu", "student", "Information Technology", 4, "Information Technology Department", "Block 2"),
        ("student11", hash_password("student123"), "Hannah Claire Santos", "hannah.santos@student.edu", "student", "Information Technology", 2, "Information Technology Department", "Block 3"),
        ("student12", hash_password("student123"), "Joshua Miguel Ramos", "joshua.ramos@student.edu", "student", "Information Technology", 1, "Information Technology Department", "Block 4"),
        ("student13", hash_password("student123"), "Chloe Anne Bautista", "chloe.bautista@student.edu", "student", "Information Technology", 3, "Information Technology Department", "Block 1"),
        ("student14", hash_password("student123"), "Adrian Paul Cruz", "adrian.cruz@student.edu", "student", "Information Technology", 2, "Information Technology Department", "Block 2"),
        ("student15", hash_password("student123"), "Bianca Mae Lim", "bianca.lim@student.edu", "student", "Information Technology", 4, "Information Technology Department", "Block 3"),
        ("student16", hash_password("student123"), "Carlo Vincent Ong", "carlo.ong@student.edu", "student", "Information Technology", 3, "Information Technology Department", "Block 4"),
        ("student17", hash_password("student123"), "Diana Faith Perez", "diana.perez@student.edu", "student", "Information Technology", 2, "Information Technology Department", "Block 1"),
        ("student18", hash_password("student123"), "Elijah Mark Aquino", "elijah.aquino@student.edu", "student", "Information Technology", 1, "Information Technology Department", "Block 2"),
        ("prof1", hash_password("prof123"), "Dr. Daniel Martinez", "daniel.martinez@professor.edu", "professor", None, None, "Information Technology Department", None),
        ("prof2", hash_password("prof123"), "Dr. Sophia Tan", "sophia.tan@professor.edu", "professor", None, None, "Information Technology Department", None),
        ("prof3", hash_password("prof123"), "Dr. Ethan Reyes", "ethan.reyes@professor.edu", "professor", None, None, "Information Technology Department", None),
        ("admin1", hash_password("admin123"), "Mia Anderson", "mia.anderson@admin.edu", "admin", None, None, "Information Technology Department", None),
    ]
    for username, pwd_hash, full_name, email, role, program, year, department, block in baseline_accounts:
        existing = query("SELECT id FROM users WHERE username=%s", (username,), one=True)
        if not existing:
            try:
                execute(
                    "INSERT INTO users (username, password_hash, full_name, email, role, program, year_level, department, block) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (username, pwd_hash, full_name, email, role, program, year, department, block),
                )
            except Exception:
                pass
        else:
            # Keep existing demo usernames but normalize display names.
            try:
                execute("UPDATE users SET full_name=%s WHERE username=%s", (full_name, username))
            except Exception:
                pass
            # Backfill other profile fields when possible.
            try:
                execute(
                    "UPDATE users SET program=%s, year_level=%s, department=%s, block=%s WHERE username=%s",
                    (program, year, department, block, username),
                )
            except Exception:
                pass

    # Enforce IT-only department/program across all existing users.
    try:
        execute(
            "UPDATE users SET department=%s WHERE role IN ('student','professor','admin')",
            ("Information Technology Department",),
        )
    except Exception:
        pass
    try:
        execute(
            "UPDATE users SET program=%s WHERE role='student'",
            ("Information Technology",),
        )
    except Exception:
        pass

    # Check if data already exists
    users_count = query("SELECT COUNT(*) as count FROM users", one=True)
    if users_count and users_count["count"] > 0:
        # Ensure additional professor schedules exist for older seeded databases.
        baseline_schedules = [
            ("CS102", "prof2", "Tuesday", "11:00:00", "12:30:00", "Room 102", "Block 2"),
            ("CS103", "prof3", "Thursday", "14:00:00", "15:30:00", "Room 103", "Block 3"),
            ("CS104", "prof2", "Friday", "10:00:00", "11:30:00", "Room 104", "Block 2"),
            ("IT101", "prof3", "Monday", "13:00:00", "14:30:00", "Room 201", "Block 4"),
        ]
        for subject_code, professor_username, day, start, end, location, block in baseline_schedules:
            subject_id = query("SELECT id FROM subjects WHERE code=%s", (subject_code,), one=True)
            professor_id = query("SELECT id FROM users WHERE username=%s", (professor_username,), one=True)
            if not subject_id or not professor_id:
                continue
            exists = query(
                """
                SELECT id FROM schedule
                WHERE subject_id=%s AND professor_id=%s AND day_of_week=%s AND start_time=%s
                """,
                (subject_id["id"], professor_id["id"], day, start),
                one=True,
            )
            if not exists:
                try:
                    execute(
                        "INSERT INTO schedule (subject_id, professor_id, day_of_week, start_time, end_time, location, block) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                        (subject_id["id"], professor_id["id"], day, start, end, location, block),
                    )
                except Exception:
                    pass
        ensure_block_schedules()
        ensure_student_schedule_coverage()
        return  # Data already seeded

    # Create demo users
    demo_users = [
        ("student1", hash_password("student123"), "Ava Marie Johnson", "ava.johnson@student.edu", "student", "Computer Science", 2, None, "Block 1"),
        ("student2", hash_password("student123"), "Noah Alexander Smith", "noah.smith@student.edu", "student", "Information Technology", 2, None, "Block 2"),
        ("student3", hash_password("student123"), "Leah Isabelle Chen", "leah.chen@student.edu", "student", "Information Technology", 1, None, "Block 3"),
        ("student4", hash_password("student123"), "Lucas Benjamin Carter", "lucas.carter@student.edu", "student", "Computer Science", 1, None, "Block 1"),
        ("student5", hash_password("student123"), "Mia Katherine Rivera", "mia.rivera@student.edu", "student", "Information Technology", 3, None, "Block 2"),
        ("student6", hash_password("student123"), "Ethan Gabriel Flores", "ethan.flores@student.edu", "student", "Computer Science", 2, None, "Block 3"),
        ("student7", hash_password("student123"), "Sophia Grace Velasco", "sophia.velasco@student.edu", "student", "Information Technology", 4, None, "Block 4"),
        ("student8", hash_password("student123"), "Nathan James Delgado", "nathan.delgado@student.edu", "student", "Computer Science", 3, None, "Block 4"),
        ("student9", hash_password("student123"), "Isabella Rose Navarro", "isabella.navarro@student.edu", "student", "Information Technology", 1, None, "Block 1"),
        ("student10", hash_password("student123"), "Gabriel Louis Mendoza", "gabriel.mendoza@student.edu", "student", "Computer Science", 4, None, "Block 2"),
        ("student11", hash_password("student123"), "Hannah Claire Santos", "hannah.santos@student.edu", "student", "Information Technology", 2, None, "Block 3"),
        ("student12", hash_password("student123"), "Joshua Miguel Ramos", "joshua.ramos@student.edu", "student", "Computer Science", 1, None, "Block 4"),
        ("student13", hash_password("student123"), "Chloe Anne Bautista", "chloe.bautista@student.edu", "student", "Information Technology", 3, None, "Block 1"),
        ("student14", hash_password("student123"), "Adrian Paul Cruz", "adrian.cruz@student.edu", "student", "Computer Science", 2, None, "Block 2"),
        ("student15", hash_password("student123"), "Bianca Mae Lim", "bianca.lim@student.edu", "student", "Information Technology", 4, None, "Block 3"),
        ("student16", hash_password("student123"), "Carlo Vincent Ong", "carlo.ong@student.edu", "student", "Computer Science", 3, None, "Block 4"),
        ("student17", hash_password("student123"), "Diana Faith Perez", "diana.perez@student.edu", "student", "Information Technology", 2, None, "Block 1"),
        ("student18", hash_password("student123"), "Elijah Mark Aquino", "elijah.aquino@student.edu", "student", "Computer Science", 1, None, "Block 2"),
        ("prof1", hash_password("prof123"), "Dr. Daniel Martinez", "daniel.martinez@professor.edu", "professor", None, None, "Information Technology Department", None),
        ("prof2", hash_password("prof123"), "Dr. Sophia Tan", "sophia.tan@professor.edu", "professor", None, None, "Information Technology Department", None),
        ("prof3", hash_password("prof123"), "Dr. Ethan Reyes", "ethan.reyes@professor.edu", "professor", None, None, "Information Technology Department", None),
        ("admin1", hash_password("admin123"), "Mia Anderson", "mia.anderson@admin.edu", "admin", None, None, "Information Technology Department", None),
    ]

    user_ids = {}
    for username, pwd_hash, full_name, email, role, program, year, department, block in demo_users:
        try:
            user_id = execute(
                "INSERT INTO users (username, password_hash, full_name, email, role, program, year_level, department, block) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (username, pwd_hash, full_name, email, role, program, year, department, block),
            )
            user_ids[username] = user_id
        except Exception:
            pass

    # Create demo subjects
    subject_ids = {}
    subjects = [
        ("CS101", "Introduction to Programming", 3),
        ("CS102", "Data Structures", 3),
        ("CS103", "Web Development", 3),
        ("CS104", "Database Design", 3),
        ("IT101", "IT Fundamentals", 3),
    ]
    for code, title, credits in subjects:
        try:
            sub_id = execute("INSERT INTO subjects (code, title, credits) VALUES (%s, %s, %s)", (code, title, credits))
            subject_ids[code] = sub_id
        except Exception:
            pass

    # Create grades for students
    grades_data = [
        ("student1", "CS101", 3.8, "Spring 2026"),
        ("student1", "CS102", 3.7, "Spring 2026"),
        ("student1", "CS103", 3.9, "Fall 2025"),
        ("student2", "CS101", 3.5, "Spring 2026"),
        ("student2", "CS104", 3.6, "Spring 2026"),
        ("student3", "IT101", 3.4, "Spring 2026"),
    ]
    for student, subject, grade, term in grades_data:
        try:
            student_id = query("SELECT id FROM users WHERE username=%s", (student,), one=True)
            subject_id = query("SELECT id FROM subjects WHERE code=%s", (subject,), one=True)
            if student_id and subject_id:
                execute(
                    "INSERT INTO grades (student_id, subject_id, grade, term) VALUES (%s, %s, %s, %s)",
                    (student_id["id"], subject_id["id"], grade, term),
                )
        except Exception:
            pass

    # Create schedules
    schedules = [
        ("CS101", "prof1", "Monday", "09:00:00", "10:30:00", "Room 101", "Block 1"),
        ("CS101", "prof1", "Wednesday", "09:00:00", "10:30:00", "Room 101", "Block 1"),
        ("CS102", "prof2", "Tuesday", "11:00:00", "12:30:00", "Room 102", "Block 2"),
        ("CS103", "prof3", "Thursday", "14:00:00", "15:30:00", "Room 103", "Block 3"),
        ("CS104", "prof2", "Friday", "10:00:00", "11:30:00", "Room 104", "Block 2"),
        ("IT101", "prof3", "Monday", "13:00:00", "14:30:00", "Room 201", "Block 4"),
    ]
    for subject, prof, day, start, end, location, block in schedules:
        try:
            subject_id = query("SELECT id FROM subjects WHERE code=%s", (subject,), one=True)
            prof_id = query("SELECT id FROM users WHERE username=%s", (prof,), one=True)
            if subject_id and prof_id:
                execute(
                    "INSERT INTO schedule (subject_id, professor_id, day_of_week, start_time, end_time, location, block) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (subject_id["id"], prof_id["id"], day, start, end, location, block),
                )
        except Exception:
            pass

    # Create announcements
    announcements = [
        ("admin1", "Spring Semester Started", "Welcome to the new semester! Classes begin March 10.", "all"),
        ("prof1", "CS101 Assignment Due", "Assignment 1 is now available. Due date: March 25.", "all"),
        ("prof2", "CS102 Lab Schedule", "Lab sessions for CS102 will start next week.", "students"),
        ("prof3", "IT101 Project Briefing", "Please review the project guidelines before Friday.", "students"),
    ]
    for author, title, content, audience in announcements:
        try:
            author_id = query("SELECT id FROM users WHERE username=%s", (author,), one=True)
            if author_id:
                execute(
                    "INSERT INTO announcements (author_id, title, content, audience, created_at) VALUES (%s, %s, %s, %s, %s)",
                    (author_id["id"], title, content, audience, datetime.now()),
                )
        except Exception:
            pass

    # Create sample requests
    requests_data = [
        ("student1", "CS101", "prof1", "grade_appeal", "I believe my grade should be higher", "pending"),
        ("student2", "CS102", "prof2", "extension", "Need more time for assignment", "in_review"),
        ("student3", "IT101", "prof3", "document_request", "Requesting class participation certificate", "pending"),
    ]
    for student, subject, professor, req_type, description, status in requests_data:
        try:
            student_id = query("SELECT id FROM users WHERE username=%s", (student,), one=True)
            subject_id = query("SELECT id FROM subjects WHERE code=%s", (subject,), one=True)
            professor_id = query("SELECT id FROM users WHERE username=%s", (professor,), one=True)
            if student_id and subject_id and professor_id:
                execute(
                    "INSERT INTO requests (student_id, subject_id, target_professor_id, request_type, description, status, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (student_id["id"], subject_id["id"], professor_id["id"], req_type, description, status, datetime.now()),
                )
        except Exception:
            pass

    ensure_block_schedules()
    ensure_student_schedule_coverage()
