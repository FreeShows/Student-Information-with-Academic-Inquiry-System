"""AI integration via local QVAC service."""
import os
import json
from pathlib import Path
from urllib import error, request

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# QVAC local service configuration
QVAC_API_URL = os.environ.get("QVAC_API_URL", "http://127.0.0.1:5050/chat")
QVAC_HEALTH_URL = os.environ.get("QVAC_HEALTH_URL", "http://127.0.0.1:5050/health")
QVAC_TIMEOUT_SECONDS = int(os.environ.get("QVAC_TIMEOUT_SECONDS", "120"))

# ============================================================================
# MAIN CHAT FUNCTION
# ============================================================================

def chat_with_gpt(messages: list, system_prompt: str = None, temperature: float = 0.7):
    """
    Call local QVAC service with conversation history.
    
    Args:
        messages: List of dicts with "role" (user/assistant) and "content"
        system_prompt: System instruction for the AI
        temperature: 0.0-1.0, controls randomness
    
    Returns:
        str: AI response text, or user-friendly error message
    """
    try:
        payload = {
            "messages": [m for m in messages if m.get("role") in ("user", "assistant")],
            "system_prompt": system_prompt,
            "temperature": temperature,
        }
        req = request.Request(
            QVAC_API_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with request.urlopen(req, timeout=QVAC_TIMEOUT_SECONDS) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            text = body.get("text")
            if text:
                return text
            return "AI service returned an empty response."

    except error.HTTPError as http_err:
        detail = ""
        try:
            detail = http_err.read().decode("utf-8")
        except Exception:
            detail = str(http_err)
        return f"AI service error ({http_err.code}): {detail}"
    except error.URLError:
        return (
            "AI service is offline. Start the local QVAC server with:\n"
            "`npm run qvac:serve`"
        )
    except Exception as e:
        return f"AI request failed: {e}"

# ============================================================================
# HELPER: FORMAT SCHEDULE FOR AI
# ============================================================================

def format_schedule(schedule_data: list):
    """
    Format schedule list into readable text for AI analysis.
    
    Args:
        schedule_data: List of dicts with day_of_week, start_time, end_time,
        code, location, block, professor_name
    
    Returns:
        str: Formatted schedule text
    """
    if not schedule_data:
        return "No schedule data available."
    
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

    lines = []
    for item in schedule_data:
        day = item.get("day_of_week", "Unknown")
        start_str = _format_time(item.get("start_time"))
        end_str = _format_time(item.get("end_time"))
        code = item.get("code", "Unknown")
        location = item.get("location", "TBD")
        block = item.get("block") or "TBD"
        professor = item.get("professor_name") or "TBD"

        lines.append(
            f"Day: {day} | Time: {start_str}-{end_str} | Subject Code: {code} | "
            f"Room: {location} | Block: {block} | Professor: {professor}"
        )
    
    return "\n".join(lines)

# ============================================================================
# CONFIGURATION CHECK
# ============================================================================

def get_ai_status():
    """Return current AI service status."""
    try:
        req = request.Request(QVAC_HEALTH_URL, method="GET")
        with request.urlopen(req, timeout=5) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return {
                # Kept for backward compatibility in existing pages.
                "openai_available": bool(body.get("ready", False)),
                "model": body.get("model", "LLAMA_3_2_1B_INST_Q4_0"),
                "api_key_set": True,
                "provider": "qvac-local",
                "service_ready": bool(body.get("ready", False)),
            }
    except Exception:
        return {
            "openai_available": False,
            "model": "LLAMA_3_2_1B_INST_Q4_0",
            "api_key_set": True,
            "provider": "qvac-local",
            "service_ready": False,
        }
