import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from app.streamlit_app.utils.db import init_db, query  # noqa: E402


def main() -> int:
    init_db()

    # 1) Verify fixed blocks exist.
    blocks = query(
        "SELECT block, COUNT(*) as c FROM schedule WHERE block LIKE 'Block %' GROUP BY block ORDER BY block"
    )
    print("block_counts:", blocks)

    # 2) Verify student enrollments align with their block schedules.
    mismatch = query(
        """
        SELECT u.username, u.block, COUNT(g.id) as enrolled_subjects
        FROM users u
        LEFT JOIN grades g
          ON g.student_id = u.id
         AND g.subject_id IN (SELECT DISTINCT subject_id FROM schedule WHERE block = u.block)
        WHERE u.role='student'
        GROUP BY u.id, u.username, u.block
        HAVING enrolled_subjects = 0
        ORDER BY u.username
        """
    )
    print("students_missing_block_enrollment:", mismatch)

    # 3) Verify there are no cross-block overlaps (global block timetable).
    overlaps = query(
        """
        SELECT a.block as b1, b.block as b2, a.day_of_week, a.start_time, a.end_time,
               b.start_time as b_start, b.end_time as b_end
        FROM schedule a
        JOIN schedule b
          ON a.day_of_week=b.day_of_week
         AND a.block<b.block
         AND a.start_time < b.end_time
         AND b.start_time < a.end_time
        WHERE a.block LIKE 'Block %' AND b.block LIKE 'Block %'
        LIMIT 10
        """
    )
    print("overlap_count:", len(overlaps))
    if overlaps:
        print("overlaps_sample:", overlaps)

    # 4) Verify professor schedules exist.
    prof_no_sched = query(
        """
        SELECT u.username
        FROM users u
        LEFT JOIN schedule sch ON sch.professor_id = u.id
        WHERE u.role='professor'
        GROUP BY u.username
        HAVING COUNT(sch.id)=0
        """
    )
    print("professors_without_schedule:", prof_no_sched)

    return 0 if (not mismatch and not overlaps and not prof_no_sched) else 1


if __name__ == "__main__":
    raise SystemExit(main())

