import pandas as pd

def format_schedule(rows):
    """Format schedule data for display."""
    df = pd.DataFrame(rows or [])
    if not df.empty:
        def _fmt(t):
            # mysql-connector returns TIME as datetime.timedelta
            if t is None:
                return ""
            if hasattr(t, "total_seconds"):
                total = int(t.total_seconds())
                return f"{total // 3600:02d}:{(total % 3600) // 60:02d}"
            s = str(t)
            return s[:5] if len(s) >= 5 else s
        df["start_time"] = df["start_time"].apply(_fmt)
        df["end_time"] = df["end_time"].apply(_fmt)
    return df
