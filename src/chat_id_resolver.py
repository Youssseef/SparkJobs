import os
import requests

_MEMORY_CACHE = {}
CACHE_FILE = os.path.join("data", "resolved_chat_id.txt")


def is_numeric_chat_id(chat_id: str) -> bool:
    """Returns True if chat_id is a valid numeric Telegram ID (positive user or negative group/channel)."""
    if not chat_id:
        return False
    val = str(chat_id).strip()
    return bool(val) and (val.isdigit() or (val.startswith("-") and val[1:].isdigit()))


def _extract_chat(update: dict) -> dict:
    """Extracts chat object from a Telegram update entry."""
    for key in ("message", "edited_message", "channel_post", "my_chat_member"):
        obj = update.get(key)
        if isinstance(obj, dict) and isinstance(obj.get("chat"), dict):
            return obj["chat"]
    return {}


def resolve_numeric_chat_id(bot_token: str, raw_chat_id: str) -> str:
    """
    Self-heals non-numeric chat IDs (usernames or URLs) by checking Telegram getUpdates
    on the user's own bot token and caching the resolved numeric chat_id.
    """
    raw = str(raw_chat_id or "").strip()
    if is_numeric_chat_id(raw) or not bot_token:
        return raw

    if raw in _MEMORY_CACHE:
        return _MEMORY_CACHE[raw]

    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                cached = f.read().strip()
            if is_numeric_chat_id(cached):
                _MEMORY_CACHE[raw] = cached
                return cached
        except OSError:
            pass

    target_username = "" if raw.startswith("http") else raw.lstrip("@").lower()
    try:
        res = requests.get(f"https://api.telegram.org/bot{bot_token}/getUpdates", params={"limit": 25}, timeout=8)
        if res.status_code != 200:
            return raw
        updates = res.json().get("result") or []
        fallback_id = None
        matched_id = None
        for upd in reversed(updates):
            chat = _extract_chat(upd)
            cid = chat.get("id")
            if cid is None:
                continue
            cid_str = str(cid)
            if fallback_id is None:
                fallback_id = cid_str
            uname = str(chat.get("username") or "").lower()
            if target_username and uname == target_username:
                matched_id = cid_str
                break

        resolved = matched_id or fallback_id
        if resolved and is_numeric_chat_id(resolved):
            _MEMORY_CACHE[raw] = resolved
            if os.path.isdir("data"):
                try:
                    with open(CACHE_FILE, "w", encoding="utf-8") as f:
                        f.write(resolved)
                except OSError:
                    pass
            print(f"[ChatIdResolver] Self-healed non-numeric chat_id -> {resolved}")
            return resolved
    except Exception:
        pass

    return raw
