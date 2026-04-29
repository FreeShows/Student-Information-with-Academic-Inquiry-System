import sys
from pathlib import Path

# Ensure workspace root is on PYTHONPATH when running directly.
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from app.streamlit_app.utils.db import init_db, query  # noqa: E402


def main():
    init_db()
    blocks = query(
        "SELECT block, COUNT(*) as c FROM schedule WHERE block LIKE 'Block %' GROUP BY block ORDER BY block"
    )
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
        LIMIT 25
        """
    )
    print("block_counts:", blocks)
    print("overlap_count:", len(overlaps))
    if overlaps:
        print("overlaps_sample:", overlaps[:10])


if __name__ == "__main__":
    main()

