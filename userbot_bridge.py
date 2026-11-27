

import os, sys, re, ast, json, time, shutil, random, hashlib, difflib, asyncio, sqlite3, unicodedata
from datetime import datetime, timezone
from collections import deque
from urllib.parse import urlparse, parse_qs, quote_plus
from aiohttp import web
import aiohttp

loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)

from telethon import TelegramClient, events, Button
from telethon.sessions import StringSession
from telethon.errors import FloodWaitError, ChatForwardsRestrictedError
from telethon.tl.functions.channels import (
    JoinChannelRequest, CreateChannelRequest, EditAdminRequest,
    DeleteChannelRequest, EditTitleRequest
)
from telethon.tl.functions.contacts import GetContactsRequest
from telethon.tl.functions.messages import ImportChatInviteRequest, ToggleNoForwardsRequest
from telethon.tl.types import ChatAdminRights

# ============================================================================
# 1. CONFIGURATION, SECRET REDACTION, WEBSITE BOT PROTECTION & BOT POOLS
# ============================================================================
API_ID = int(os.environ.get("API_ID", "0"))
API_HASH = os.environ.get("API_HASH", "")
SESSION_STRING = os.environ.get("SESSION_STRING", "")

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
BOT_TOKEN_2 = os.environ.get("BOT_TOKEN_2", "").strip()
BOT_TOKEN_3 = os.environ.get("BOT_TOKEN_3", "").strip()

WEBSITE_BOT_TOKEN = os.environ.get("WEBSITE_BOT_TOKEN", "").strip()
WEBSITE_BOT_USERNAME = os.environ.get("WEBSITE_BOT_USERNAME", "").lstrip("@").strip()
RAW_BOT_TOKENS = [t for t in [BOT_TOKEN, BOT_TOKEN_2, BOT_TOKEN_3] if t and t != WEBSITE_BOT_TOKEN]

GEMINI_KEYS = []
for k_name, k_val in sorted(os.environ.items()):
    if k_name.startswith("GEMINI_API_KEY") and k_val.strip():
        for part in k_val.split(","):
            if part.strip() and part.strip() not in GEMINI_KEYS:
                GEMINI_KEYS.append(part.strip())

TMDB_API_KEY = os.environ.get("TMDB_API_KEY", "").strip()
OMDB_API_KEY = os.environ.get("OMDB_API_KEY", "").strip()
RENDER_EXTERNAL_URL = os.environ.get("RENDER_EXTERNAL_URL", "").strip()
WEB_API_URL = os.environ.get("WEB_API_URL", "").strip()
TURSO_DATABASE_URL = os.environ.get("TURSO_DATABASE_URL", "").strip()
TURSO_AUTH_TOKEN = os.environ.get("TURSO_AUTH_TOKEN", "").strip()
WEBHOOK_SECRET = (os.environ.get("TELEGRAM_WEBHOOK_SECRET") or os.environ.get("WEBHOOK_SECRET") or "").strip()

SOURCE_BOT = os.environ.get("SOURCE_BOT", "fileserverxrobot").lstrip("@").strip()
BACKUP_BOT = os.environ.get("BACKUP_BOT", "Hislordship_Movies_bot").lstrip("@").strip()
EXTRA_MOVIE_BOTS = [
    b.lstrip("@").strip()
    for b in os.environ.get("MOVIE_BOTS", "").split(",")
    if b.lstrip("@").strip()
]

SERIES_INDEX_CHANNEL = int(os.environ.get("SERIES_INDEX_CHANNEL", "0"))
BACKROOM_SERIES_CHANNEL = os.environ.get("BACKROOM_SERIES_CHANNEL", "thebackroomseries").lstrip("@").strip()
AUTO_DELETE_SECONDS = max(60, int(os.environ.get("AUTO_DELETE_SECONDS", "600")))
PORT = int(os.environ.get("PORT", 10000))
MAX_STORAGE_CHANNELS = 30
MIN_VIDEO_SIZE_BYTES = 15 * 1024 * 1024

os.makedirs("backups", exist_ok=True)
os.makedirs("development", exist_ok=True)

DEFAULT_CHANNELS = {
    "hindi": -1004364094932, "english": -1003900997247, "series": -1004399588627,
    "amharic": -1004308570128, "korean": -1003974632071, "horror": -1004416107106,
    "action": -1004426568341, "anime": -1004390808391, "animation": -1003778945725,
    "upcoming": -1004356513920, "turkish": -1003605533639, "other": -1003900997247
}
DETAILED_GENRE_TITLES = {
    "scifi": "Vault • Sci-Fi & Cyberpunk", "thriller": "Vault • Suspense & Thriller",
    "comedy": "Vault • Comedy Central", "romance": "Vault • Romance & Drama",
    "crime": "Vault • Crime & Noir", "fantasy": "Vault • Fantasy & Mythology",
    "mystery": "Vault • Mystery & Detective", "adventure": "Vault • Adventure & Survival",
    "documentary": "Vault • Documentary & Biopic", "family": "Vault • Family & Kids",
    "war_history": "Vault • War & Historical Epic", "south_indian": "Vault • South Indian Cinema",
    "chinese_donghua": "Vault • Chinese & Donghua", "european": "Vault • European Cinema",
    "classic_90s": "Vault • 90s & Classic Cinema", "franchise_vault": "Vault • Movie Franchises",
    "series_index": "The Backroom • Series Season Index"
}
CATEGORY_EMOJIS = {
    "hindi": "🇮🇳", "english": "🌎", "series": "📺", "amharic": "🇪🇹", "korean": "🇰🇷",
    "horror": "👻", "action": "💥", "anime": "⛩", "animation": "🧸", "upcoming": "🔔",
    "turkish": "🇹🇷", "scifi": "🚀", "thriller": "🔪", "comedy": "😂", "romance": "❤️",
    "crime": "🕵️", "fantasy": "🐉", "mystery": "🧩", "adventure": "🧭", "documentary": "🌍",
    "family": "👨‍👩‍👧", "war_history": "⚔️", "south_indian": "🌴", "chinese_donghua": "🏮",
    "european": "🏰", "classic_90s": "📼", "franchise_vault": "🏆", "other": "🎬"
}
TMDB_GENRE_MAP = {
    28: "Action", 12: "Adventure", 16: "Animation", 35: "Comedy", 80: "Crime",
    99: "Documentary", 18: "Drama", 10751: "Family", 14: "Fantasy", 36: "History",
    27: "Horror", 10402: "Music", 9648: "Mystery", 10749: "Romance", 878: "Sci-Fi",
    53: "Thriller", 10752: "War", 37: "Western", 10759: "Action & Adventure", 10765: "Sci-Fi & Fantasy"
}
ORIG_LANG_MAP = {
    "en": "English", "ja": "Japanese", "ko": "Korean", "hi": "Hindi", "tr": "Turkish",
    "am": "Amharic", "ta": "Tamil", "te": "Telugu", "ml": "Malayalam", "kn": "Kannada",
    "zh": "Mandarin", "es": "Spanish", "fr": "French", "de": "German", "it": "Italian"
}
FRANCHISE_ALIASES = {
    "fast and furious 9": "F9", "f9 linkz": "F9", "fast 9": "F9",
    "the fast and furious 3": "The Fast and the Furious: Tokyo Drift",
    "fast and furious 3": "The Fast and the Furious: Tokyo Drift",
    "minions monsters": "Minions & Monsters"
}
INLINE_BUTTONS = [[
    Button.url("Series ↗", "https://t.me/thebackroomseries"),
    Button.url("Anime ↗", "https://t.me/thebackroomanime"),
    Button.url("Movies ↗", "https://t.me/thebackroommovies")
]]
GREEN_BRAND_ROW = [
    {"text": "Series", "url": "https://t.me/thebackroomseries", "style": "success"},
    {"text": "Anime", "url": "https://t.me/thebackroomanime", "style": "success"},
    {"text": "Movies", "url": "https://t.me/thebackroommovies", "style": "success"}
]
GREEN_BOT_API_MARKUP = {"inline_keyboard": [GREEN_BRAND_ROW]}
RESOLUTION_RANK = {
    "144P": 1, "240P": 2, "360P": 3, "480P": 4, "540P": 5, "576P": 6,
    "720P": 7, "1080P": 8, "1440P": 9, "2160P": 10, "4K": 10, "8K": 11
}
INDIAN_LANG_CODES = {"hi", "te", "ta", "ml", "kn", "bn", "mr", "pa", "gu", "ur"}
SKIP_NAV_WORDS = [
    "back", "close", "next", "prev", "page", "seasons", "watch show",
    "subtitles", "⏩", "⏪", "»", "«", "‹", "❌", "⭐"
]

client = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH, loop=loop)

FILE_COMPLETED_EVENT = asyncio.Event()
LAST_DELIVERED_MEDIA = {}
CAPTURED_FILES, SYNCED_TITLES, META_CACHE = set(), set(), {}
DIALOG_CACHE_READY = False
TITLE_QUEUE, AI_CHAT_HISTORY = deque(), deque(maxlen=22)
BOT_POOL, BOT_RR_INDEX, GEMINI_KEY_INDEX = [], 0, 0
OMDB_CALL_DAY, OMDB_CALL_COUNT, OMDB_DAILY_SAFE_LIMIT = "", 0, 900
GEMINI_CALL_COUNT = 0
TMDB_SEMAPHORE, GEMINI_SEMAPHORE = asyncio.Semaphore(3), asyncio.Semaphore(1)

CURRENT_PIPELINE_ACTIVE = False
SKIP_CURRENT_TITLE = False
AUTO_DISCOVERY_ENABLED = True
AUTO_CREATE_CHANNELS = True
WEB_PULSE_ENABLED = False
SYNCBOT_RUNNING = False
SYNCBOT_STOP = False
SYNCTURSO_RUNNING = False
SYNCTURSO_STOP = False
LAST_REALTIME_RADAR_TS = 0.0
ME_USER_ID = None

ACTIVE_CLEAN_TITLE, ACTIVE_TARGET_YEAR, ACTIVE_SEASON_TAG, ACTIVE_EP_TAG, ACTIVE_RES_TAG = "", None, "S01", "", ""
ACTIVE_QUALITY_OFFER = None       # Stores confirmed real quality buttons for interactive selection
PENDING_DESTRUCTIVE_ACTION = None # Stores destructive action awaiting explicit owner confirmation
LAST_CONVERSATION_CONTEXT = {
    "title": None, "year": None, "media_type": None, "season": None,
    "episodes": None, "language": None, "audio": None, "quality": None,
    "last_bot": None, "tried_bots": []
}

def current_utc_year() -> int: return datetime.now(timezone.utc).year
def current_utc_date_str() -> str: return datetime.now(timezone.utc).strftime("%Y-%m-%d")

def redact_secrets(text: str) -> str:
    s = str(text or "")
    s = re.sub(r"\b\d{7,12}:[A-Za-z0-9_-]{25,}\b", "[REDACTED_BOT_TOKEN]", s)
    s = re.sub(r"\bAIza[A-Za-z0-9_-]{20,}\b", "[REDACTED_GEMINI_KEY]", s)
    for secret in (API_HASH, SESSION_STRING, WEBSITE_BOT_TOKEN, TURSO_AUTH_TOKEN, TMDB_API_KEY, OMDB_API_KEY, WEBHOOK_SECRET):
        if secret and len(secret) >= 8 and secret in s:
            s = s.replace(secret, "[REDACTED]")
    for tok in RAW_BOT_TOKENS + GEMINI_KEYS:
        if tok and len(tok) >= 8 and tok in s:
            s = s.replace(tok, "[REDACTED]")
    return s

def pick_bot_for_role(role: str = "any") -> dict:
    global BOT_RR_INDEX
    if not BOT_POOL: return {"token": BOT_TOKEN, "username": ""}
    if role == "series": return BOT_POOL[0]
    if role == "movies" and len(BOT_POOL) >= 2: return BOT_POOL[1]
    chosen = BOT_POOL[BOT_RR_INDEX % len(BOT_POOL)]
    BOT_RR_INDEX += 1
    return chosen

# ============================================================================
# 2. UNIVERSAL MOVIE/SERIES TITLE CLEANER, FUZZY MATCHER & QUALITY PARSER
# ============================================================================
JUNK_PREFIX_RE = re.compile(
    r"^(?:\s*(?:\[(?:CF|MFA|CC|SO|AE|PSA|YTS|RARBG|PAHE|DFBC|TOONWORLD4ALL|[^\]]{1,16})\]|"
    r"\b(?:DFBC|Toonworld4all|Toonworld|KatmovieHD|Vegamovies|MoviesMod|Filmyzilla|HDHub4u|18\+)\b|"
    r"@[A-Za-z0-9_]+|S\d{1,2}E\d{1,3}\s*[\-–:]\s*))+", re.I
)
JUNK_TOKENS_RE = re.compile(
    r"\b(?:Linkz|Multi\s*Aud(?:io)?|Dual\s*Aud(?:io)?|ESub|MSub|UNCUT|EXTENDED|REMASTERED|"
    r"BluRay|BDRip|BRRip|WEB-?DL|WEBRip|HDRip|DVDRip|CAMRip|HDTS|HDR10\+?|HDR|DV|Dolby\s*Vision|"
    r"NF|AMZN|DSNP|Pahe|PSA|YTS|RARBG|DFBC|Toonworld4all|Toonworld|KatmovieHD|Vegamovies|"
    r"MoviesMod|Filmyzilla|HDHub4u|MKV|MP4|AVI|HEVC|x265|x264|h265|h264|AV1|VP9|10Bit|8Bit|"
    r"6CH|8CH|AAC\d*(?:[\.\s]\d)?|DDP\d*(?:[\.\s]\d)?|AC3|Atmos|Dubbed|Dub)\b.*$", re.I
)
ROMAN_MAP = {" ii": " 2", " iii": " 3", " iv": " 4", " v": " 5", " vi": " 6", " vii": " 7", " viii": " 8"}

def strip_emojis_and_diacritics(text: str) -> str:
    s = unicodedata.normalize("NFKD", str(text or ""))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f]+", " ", s)

def extract_year_from_text(text: str):
    m = re.search(r"\b(19[5-9]\d|20[0-3]\d)\b", text or "")
    return int(m.group(1)) if m else None

def strip_uploader_and_junk(raw_str: str) -> str:
    s = re.sub(r"https?://\S+|t\.me/\S+|@[A-Za-z0-9_]+", " ", str(raw_str or ""))
    s = re.sub(r"\.(?:mkv|mp4|avi|mov|wmv|flv|webm|m4v)$", "", s, flags=re.I)
    s = JUNK_PREFIX_RE.sub(" ", s).strip()
    return re.sub(r"\[(?:CF|MFA|CC|SO|AE|PSA|YTS|RARBG|PAHE|DFBC|TOONWORLD4ALL)\]", " ", s, flags=re.I).strip()

def normalize_title_key(title: str) -> str:
    s = strip_emojis_and_diacritics(strip_uploader_and_junk(title))
    s = re.sub(r"['’`]", "", s)
    s = re.sub(r"\s*&\s*", " and ", s)
    s = re.sub(r"[._\-·•|:]+", " ", s).strip()
    s = re.sub(r"^[^\w]+", "", s).strip()
    s = re.sub(r"^(?:S\d{1,2}E\d{1,3}|E\d{1,3})\s+", "", s, flags=re.I).strip()
    s = re.sub(r"\b\d{1,2}\s*Seasons?\b.*$", "", s, flags=re.I).strip()
    cut_m = re.search(
        r"^(.{2,}?)\s+\b(?:19[5-9]\d|20[0-3]\d|S\d{1,2}E\d{1,3}|S\d{1,2}|Season\s*\d+|E\d{1,3}|EP\.?\s*\d+|"
        r"144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|4K|8K|BluRay|WEB-?DL|WEBRip|HDRip|DVDRip|CAMRip|HDTS)\b",
        s, flags=re.I
    )
    if cut_m and not re.fullmatch(r"\d{4}", cut_m.group(1).strip()):
        s = cut_m.group(1)
    s = JUNK_TOKENS_RE.sub("", s)
    out_s = re.sub(r"[^a-zA-Z0-9]+", " ", s).strip().lower()
    for rom, num in ROMAN_MAP.items():
        if out_s.endswith(rom) or f"{rom} " in out_s:
            out_s = out_s.replace(rom, num)
    out_s = re.sub(r"\s+\b(?:108|72|48|36)\b$", "", out_s).strip()
    if out_s in FRANCHISE_ALIASES:
        out_s = FRANCHISE_ALIASES[out_s].lower()
    if not out_s:
        return "unknown"
    # Keep numeric-only valid film titles like "1917" or "300" when present explicitly in raw input
    if re.fullmatch(r"\d{1,2}", out_s):
        return "unknown"
    return out_s

def _translit_key(s: str) -> str:
    t = re.sub(r"^the\s+", "", normalize_title_key(s))
    t = t.replace("ph", "f").replace("ck", "k").replace("q", "k").replace("ae", "e").replace("ou", "u")
    t = re.sub(r"(.)\1+", r"\1", t)
    return re.sub(r"[^a-z0-9]", "", t)

def make_slug_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", normalize_title_key(title))[:22] or "show"

def detect_series_signal(text: str) -> bool:
    t = (text or "").lower()
    return bool(
        "📺" in (text or "")
        or re.search(r"\b(?:s0*\d{1,2}\s*e0*\d{1,3}|s0*\d{1,2}\b|season\s*0*\d+|\d{1,2}\s*seasons?|complete\s*series|tv\s*series|web\s*series|eps?\b|episodes?)\b", t)
    )

def score_title_match(candidate_text: str, target_title: str, target_year: int = None, expected_media_type: str = None) -> float:
    """
    Universal title similarity + release-year + movie/series scorer.
    Returns 0.0 for non-matches / wrong-year / wrong-sequel, up to 100.0 for exact title + year match.
    """
    cand_years = [int(y) for y in re.findall(r"\b(19[5-9]\d|20[0-3]\d)\b", candidate_text or "")]
    if target_year and cand_years and target_year not in cand_years:
        return 0.0

    norm_target = normalize_title_key(target_title)
    norm_cand = normalize_title_key(candidate_text)
    if not norm_target or not norm_cand or norm_target == "unknown" or norm_cand == "unknown":
        return 0.0

    # Prevent sequel mismatch (e.g., "Frozen" should NOT match "Frozen 2", unless user asked for "Frozen 2")
    target_nums = re.findall(r"\b\d+\b", norm_target)
    cand_nums = re.findall(r"\b\d+\b", norm_cand)
    if target_nums != cand_nums and not (len(target_nums) == 0 and len(cand_nums) == 1 and int(cand_nums[0]) >= 1950):
        # Allow if target_nums is a subset only when cand number is a release year
        cand_non_yr = [n for n in cand_nums if not (1950 <= int(n) <= 2039)]
        if target_nums != cand_non_yr:
            return 0.0

    ct, cc = norm_target.replace(" ", ""), norm_cand.replace(" ", "")
    tt, tc = _translit_key(norm_target), _translit_key(norm_cand)

    score = 0.0
    if ct == cc:
        score = 92.0
    elif tt == tc and len(tt) >= 4:
        score = 88.0
    else:
        ratio = difflib.SequenceMatcher(None, norm_target, norm_cand).ratio()
        tratio = difflib.SequenceMatcher(None, tt, tc).ratio()
        best_r = max(ratio, tratio)
        stop_words = {"the", "a", "an", "of", "and", "in", "to", "for", "part", "movie", "series"}
        t_words = [w for w in norm_target.split() if w not in stop_words and len(w) > 1] or norm_target.split()
        c_words = [w for w in norm_cand.split() if w not in stop_words and len(w) > 1] or norm_cand.split()

        # Check all core target words match (exact or typo-tolerant >=0.84)
        matched_words = 0
        for tw in t_words:
            if any(tw == cw or difflib.SequenceMatcher(None, tw, cw).ratio() >= 0.84 for cw in c_words):
                matched_words += 1
        word_cov = matched_words / max(1, len(t_words))
        extra_word_penalty = max(0, len(c_words) - len(t_words)) * 10.0

        if word_cov >= 1.0 and best_r >= 0.72:
            score = max(62.0, 86.0 - extra_word_penalty)
        elif best_r >= 0.86 and abs(len(ct) - len(cc)) <= 3:
            score = best_r * 85.0
        else:
            return 0.0

    if target_year and target_year in cand_years:
        score += 8.0

    cand_is_series = detect_series_signal(candidate_text)
    if expected_media_type == "series":
        score += 6.0 if cand_is_series else -18.0
    elif expected_media_type == "movie":
        score += 5.0 if not cand_is_series else -22.0

    return max(0.0, min(100.0, score))

def is_strict_title_and_year_match(candidate_text: str, target_title: str, target_year: int = None, expected_media_type: str = None) -> bool:
    return score_title_match(candidate_text, target_title, target_year, expected_media_type) >= 60.0

def extract_resolution_tag(text: str, default_res: str = "") -> str:
    m = re.search(r"\b(144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|4K|UHD|8K)\b", text or "", re.I)
    if not m:
        return default_res.upper() if default_res else ""
    val = m.group(1).upper()
    return "2160P" if val in ("4K", "UHD") else val

def extract_audio_tier(text: str, num_langs: int = 1) -> int:
    t = (text or "").lower()
    if num_langs >= 3 or re.search(r"\b(multi\s*audio|multi\s*aud|multi\s*dub|multi|hin.*eng.*jap|tam.*tel.*hin)\b", t):
        return 3
    if num_langs == 2 or re.search(r"\b(dual\s*audio|dual\s*aud|dual\s*dub|dual|hin[\s\-\+]+eng|eng[\s\-\+]+jap|eng[\s\-\+]+hin)\b", t):
        return 2
    return 1

def parse_quality_descriptor(text: str) -> dict:
    """
    Dynamic quality/format/codec/audio detector.
    NEVER invents resolutions or codecs that are not present in `text`.
    Returns None if the text carries no real quality/format/audio signal.
    """
    raw = (text or "").strip()
    if not raw:
        return None
    res = extract_resolution_tag(raw, "")
    source = next((
        lbl for pat, lbl in [
            (r"\b(?:bluray|bdrip|brrip|remux)\b", "BluRay"),
            (r"\bweb-?dl\b", "WEB-DL"),
            (r"\bwebrip\b", "WEBRip"),
            (r"\bhdrip\b", "HDRip"),
            (r"\bdvdrip\b", "DVDRip"),
            (r"\b(?:camrip|hdcam|cam)\b", "CAM"),
            (r"\b(?:hdts|telesync)\b", "HDTS"),
        ] if re.search(pat, raw, re.I)
    ), "")
    hdr = next((
        lbl for pat, lbl in [
            (r"\bdolby\s*vision\b|\bdovi\b|\bdv\b", "DV"),
            (r"\bhdr10\+", "HDR10+"),
            (r"\bhdr10\b", "HDR10"),
            (r"\bhdr\b", "HDR"),
        ] if re.search(pat, raw, re.I)
    ), "")
    codec = ""
    if re.search(r"\b(x265|h\.?265|hevc)\b", raw, re.I): codec = "x265"
    elif re.search(r"\b(x264|h\.?264|avc)\b", raw, re.I): codec = "x264"
    elif re.search(r"\bav1\b", raw, re.I): codec = "AV1"
    elif re.search(r"\bvp9\b", raw, re.I): codec = "VP9"
    ten_bit = bool(re.search(r"\b10\s*-?bit\b", raw, re.I))

    langs = [
        n for pat, n in [
            (r"\b(?:english|eng)\b", "English"), (r"\b(?:hindi|hin)\b", "Hindi"),
            (r"\b(?:japanese|jap|jpn)\b", "Japanese"), (r"\b(?:korean|kor)\b", "Korean"),
            (r"\b(?:tamil|tam)\b", "Tamil"), (r"\b(?:telugu|tel)\b", "Telugu"),
            (r"\b(?:malayalam|mal)\b", "Malayalam"), (r"\b(?:turkish|tur)\b", "Turkish"),
            (r"\b(?:amharic|amh|ትርጉም)\b", "Amharic"), (r"\b(?:spanish|spa)\b", "Spanish"),
            (r"\b(?:french|fre)\b", "French")
        ] if re.search(pat, raw, re.I)
    ]
    audio_tier = extract_audio_tier(raw, len(langs))
    is_dub = bool(re.search(r"\bdub(?:bed)?\b", raw, re.I))
    is_sub = bool(re.search(r"\b(?:esub|msub|subbed|subtitles?)\b", raw, re.I))

    audio_tag = ""
    if audio_tier == 3: audio_tag = "Multi-Audio"
    elif audio_tier == 2: audio_tag = "Dual-Audio"
    elif is_dub and langs: audio_tag = f"{langs[0]} Dub"
    elif is_dub: audio_tag = "Dubbed"
    elif langs: audio_tag = "/".join(langs[:2])
    elif is_sub: audio_tag = "Sub"

    if not any([res, source, hdr, codec, audio_tag]):
        return None

    label_parts = []
    if res: label_parts.append("4K 2160p" if res == "2160P" else res.lower())
    if source: label_parts.append(source)
    if hdr: label_parts.append(hdr)
    if codec: label_parts.append(f"{codec} 10bit" if ten_bit else codec)
    elif ten_bit: label_parts.append("10bit")
    if audio_tag: label_parts.append(audio_tag)
    display_label = " ".join(label_parts).strip()

    key_parts = [
        res or "STD",
        re.sub(r"[^A-Z0-9]+", "", source.upper()) if source else "",
        re.sub(r"[^A-Z0-9]+", "", hdr.upper()) if hdr else "",
        codec.upper() if codec else "",
        "10BIT" if ten_bit else "",
        "MULTI" if audio_tier == 3 else ("DUAL" if audio_tier == 2 else (re.sub(r"[^A-Z0-9]+", "", audio_tag.upper())[:10] if audio_tag else ""))
    ]
    variant_key = "_".join(p for p in key_parts if p)

    rank = RESOLUTION_RANK.get(res, 0) * 100
    if source == "BluRay": rank += 45
    elif source == "WEB-DL": rank += 35
    elif source in ("WEBRip", "HDRip"): rank += 20
    if hdr: rank += 25
    if codec in ("x265", "AV1"): rank += 12
    elif codec == "x264": rank += 10
    if audio_tier == 3: rank += 30
    elif audio_tier == 2: rank += 20

    return {
        "resolution": res, "source": source, "hdr": hdr, "codec": codec,
        "ten_bit": ten_bit, "audio_tier": audio_tier, "audio_tag": audio_tag,
        "languages": langs, "is_dub": is_dub, "is_sub": is_sub,
        "variant_key": variant_key, "display_label": display_label, "rank": rank
    }

def extract_movie_variant_key(text: str, res_tag: str = "", audio_tier: int = 1) -> str:
    desc = parse_quality_descriptor(text)
    if desc and desc.get("variant_key"):
        return desc["variant_key"]
    r = (res_tag or extract_resolution_tag(text, "STD") or "STD").upper()
    aud = "MULTI" if audio_tier == 3 else ("DUAL" if audio_tier == 2 else "STD")
    t = (text or "").upper()
    codec = "X265" if any(k in t for k in ["HEVC", "X265", "H265"]) else ("AV1" if "AV1" in t else "X264")
    return f"{r}_{codec}_{aud}"

def format_variant_key_human(variant_key: str, res_tag: str = "") -> str:
    vk = (variant_key or res_tag or "").strip().upper()
    if not vk:
        return "Standard"
    tokens = [t for t in vk.split("_") if t and t != "STD"]
    if not tokens:
        return (res_tag or "Standard").upper()
    pretty = []
    for tok in tokens:
        if tok == "2160P": pretty.append("4K 2160p")
        elif re.fullmatch(r"\d{3,4}P", tok): pretty.append(tok.lower())
        elif tok in ("X264", "X265", "HEVC", "AV1", "VP9"): pretty.append(tok.lower() if tok.startswith("X") else tok)
        elif tok == "WEBDL": pretty.append("WEB-DL")
        elif tok == "BLURAY": pretty.append("BluRay")
        elif tok == "MULTI": pretty.append("Multi-Audio")
        elif tok == "DUAL": pretty.append("Dual-Audio")
        elif tok == "10BIT": pretty.append("10-Bit")
        else: pretty.append(tok.title())
    return " ".join(pretty)

def extract_season_ep_tag(text: str, default_season: str = "S01") -> str:
    s_m = re.search(r"\b(?:S|Season\s*)0*(\d{1,2})\b", text or "", re.I)
    e_m = re.search(r"\b(?:E|EP\.?|Episode\s*)0*(\d{1,3})\b", text or "", re.I)
    s_tag = f"S{int(s_m.group(1)):02d}" if s_m else default_season.upper()
    return f"{s_tag}E{int(e_m.group(1)):02d}" if e_m else "MOVIE"

def parse_smart_user_command(raw_text: str) -> dict:
    text = re.sub(r"^\.(?:search|get|ai|s)\s+", "", (raw_text or "").strip(), flags=re.I).strip()
    text = re.sub(r"^[\d\-\*\•\.]+\s*", "", text).strip(" ,.;:")
    mode, season_num, target_episodes = "normal", None, set()
    media_type, quality_pref, language_pref, audio_pref = None, None, None, None
    show_qualities_only, source_channel = False, None

    if re.search(r"\b(?:only\s+(?:the\s+)?available\s+qualit|show\s+(?:me\s+)?(?:only\s+)?(?:the\s+)?(?:available\s+)?qualit|list\s+qualit)\w*\b", text, re.I):
        show_qualities_only = True
    if re.search(r"\b(?:backroom\s+series|series\s+channel)\b", text, re.I):
        source_channel = "backroom_series"
        media_type = "series"
    if re.search(r"\bbest\s+quality\b", text, re.I):
        quality_pref = "best"
    else:
        qm = re.search(r"\b(144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|4K)(?:\s+(x264|x265|hevc|av1))?\b", text, re.I)
        if qm:
            quality_pref = qm.group(0).strip()
    for lang_pat, lang_nm in [(r"\benglish\b", "english"), (r"\bhindi\b", "hindi"), (r"\bjapanese\b", "japanese"), (r"\bkorean\b", "korean"), (r"\bamharic\b", "amharic"), (r"\bturkish\b", "turkish")]:
        if re.search(lang_pat, text, re.I):
            language_pref = lang_nm
            break
    if re.search(r"\b(?:dubbed|dub)\b", text, re.I): audio_pref = "dubbed"
    elif re.search(r"\bdual\s*audio\b", text, re.I): audio_pref = "dual"
    elif re.search(r"\bmulti\s*audio\b", text, re.I): audio_pref = "multi"
    elif re.search(r"\b(?:subbed|esub|subtitles?)\b", text, re.I): audio_pref = "sub"

    missing_m = re.match(r"^(?:find\s+|check\s+|fill\s+|download\s+)?missing(?:\s+files?|\s+episodes?|\s+ep|\s+parts?|\s+movies?)?(?:\s+from|\s+in|\s+for|\s+of)?\s+(.+)$", text, flags=re.I)
    if missing_m:
        mode, text = "missing", missing_m.group(1).strip()
    elif re.search(r"\bmissing(?:\s+files?|\s+episodes?|\s+ep|\s+parts?)?\b$", text, flags=re.I):
        mode = "missing"
        text = re.sub(r"\b(?:find|check|fill)?\s*missing(?:\s+files?|\s+episodes?|\s+ep|\s+parts?)?\b$", "", text, flags=re.I).strip()

    tail_match = re.search(r"\b(?:from\s+)?(?:(s(?:eason)?\s*0*\d{1,2})\b.*|(?:ep?(?:isode)?\.?\s*0*\d{1,3})\b.*)$", text, flags=re.I)
    if tail_match:
        tail_str, title_part = tail_match.group(0), text[:tail_match.start()].strip(" ,-:")
        if len(title_part) >= 2:
            s_m = re.search(r"\bs(?:eason)?\s*0*(\d{1,2})\b", tail_str, re.I)
            if s_m:
                season_num = int(s_m.group(1))
                media_type = "series"
            ep_str = re.sub(r"\bs(?:eason)?\s*0*\d{1,2}\b", " ", tail_str, flags=re.I)
            for r_m in re.finditer(r"(?:ep?(?:isode)?\.?\s*)?0*(\d{1,3})\s*(?:\-|to|–|~)\s*(?:ep?(?:isode)?\.?\s*)?0*(\d{1,3})", ep_str, re.I):
                s_e, e_e = int(r_m.group(1)), int(r_m.group(2))
                if s_e <= e_e and (e_e - s_e) <= 200:
                    target_episodes.update(range(s_e, e_e + 1))
            for single_m in re.finditer(r"(?:ep?(?:isode)?\.?\s*)0*(\d{1,3})\b", ep_str, re.I):
                target_episodes.add(int(single_m.group(1)))
            if season_num is not None or target_episodes:
                text = title_part
                if target_episodes and mode != "missing":
                    mode = "range"

    target_year = extract_year_from_text(text)
    clean_search = re.sub(r"\(\d{4}\)|\[\d{4}\]|\b(19[5-9]\d|20[0-3]\d)\b", "", text).strip(" ,.-:")
    if clean_search.lower() in FRANCHISE_ALIASES:
        clean_search = FRANCHISE_ALIASES[clean_search.lower()]
    return {
        "raw": raw_text.strip(),
        "title": clean_search or text.strip(" ,."),
        "year": target_year,
        "mode": mode,
        "media_type": media_type,
        "season": season_num,
        "episodes": sorted(list(target_episodes)) if target_episodes else None,
        "quality_pref": quality_pref,
        "language_pref": language_pref,
        "audio_pref": audio_pref,
        "show_qualities_only": show_qualities_only,
        "source_channel": source_channel,
    }

def split_bulk_commands(raw_message: str) -> list:
    msg = re.sub(r"^\.(?:search|get|s)\s+", "", (raw_message or "").strip(), flags=re.I).strip()
    cmds = []
    for line in msg.splitlines():
        line = line.strip()
        if not line or re.match(r"^[\.\s,]+$", line): continue
        if "," in line and not re.search(r"\b(?:ep?|episode|s\d{1,2})\b", line, re.I):
            cmds.extend([p.strip(" .,-") for p in line.split(",") if len(p.strip(" .,-")) >= 2])
        elif len(line.strip(" .,-")) >= 2:
            cmds.append(line.strip(" .,-"))
    return cmds

# ============================================================================
# 3. SQLITE DATABASE, BOT HEALTH POOL, 1-BOT-PER-SERIES & AUTO-DELETE QUEUE
# ============================================================================
def init_storage_db():
    now_yr = current_utc_year()
    conn = sqlite3.connect("storage_index.db")
    conn.execute("CREATE TABLE IF NOT EXISTS indexed_files_v4 (id INTEGER PRIMARY KEY AUTOINCREMENT, channel_id INTEGER NOT NULL, message_id INTEGER DEFAULT 0, clean_title TEXT NOT NULL, slug_key TEXT NOT NULL, ep_tag TEXT NOT NULL, res_tag TEXT NOT NULL, variant_key TEXT NOT NULL, audio_tier INTEGER DEFAULT 1, file_name TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, UNIQUE(clean_title, ep_tag, variant_key))")
    conn.execute("CREATE TABLE IF NOT EXISTS dynamic_channels (cat_key TEXT PRIMARY KEY, channel_id INTEGER NOT NULL, title TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS series_index_cards (slug_key TEXT PRIMARY KEY, clean_title TEXT NOT NULL, public_title TEXT NOT NULL, index_channel_id INTEGER NOT NULL, index_message_id INTEGER NOT NULL, seasons_json TEXT NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS series_bot_assignments (slug_key TEXT PRIMARY KEY, bot_username TEXT NOT NULL, assigned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS delivery_cb_tokens (token TEXT PRIMARY KEY, slug_key TEXT NOT NULL, season_code TEXT NOT NULL, variant_key TEXT NOT NULL, display_label TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS pending_auto_deletes (id INTEGER PRIMARY KEY AUTOINCREMENT, bot_username TEXT NOT NULL, chat_id INTEGER NOT NULL, message_id INTEGER NOT NULL, delete_at REAL NOT NULL, UNIQUE(bot_username, chat_id, message_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS bot_health_stats (bot_username TEXT NOT NULL, content_type TEXT NOT NULL DEFAULT 'any', success_count INTEGER DEFAULT 0, fail_count INTEGER DEFAULT 0, last_success REAL DEFAULT 0, last_fail REAL DEFAULT 0, cooldown_until REAL DEFAULT 0, is_blocked INTEGER DEFAULT 0, PRIMARY KEY (bot_username, content_type))")
    conn.execute("CREATE TABLE IF NOT EXISTS agent_sessions (session_key TEXT PRIMARY KEY, state_json TEXT NOT NULL, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS persistent_meta_cache (cache_key TEXT PRIMARY KEY, json_data TEXT NOT NULL, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS extra_gemini_keys (api_key TEXT PRIMARY KEY)")
    conn.execute(f"CREATE TABLE IF NOT EXISTS crawler_state (id INTEGER PRIMARY KEY CHECK (id = 1), current_year INTEGER DEFAULT {now_yr}, current_page INTEGER DEFAULT 1, media_kind TEXT DEFAULT 'movie')")
    conn.execute("CREATE TABLE IF NOT EXISTS crawler_history (clean_title TEXT PRIMARY KEY, year INTEGER, checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS synced_to_web_bot (channel_id INTEGER NOT NULL, message_id INTEGER NOT NULL, synced_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (channel_id, message_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS behavior_rules (id INTEGER PRIMARY KEY AUTOINCREMENT, rule_text TEXT NOT NULL, category TEXT DEFAULT 'general', priority INTEGER DEFAULT 5, active INTEGER DEFAULT 1, version INTEGER DEFAULT 1, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS rule_versions (rule_id INTEGER, version INTEGER, old_text TEXT, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS long_term_memory (id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT NOT NULL, mem_key TEXT NOT NULL UNIQUE, mem_value TEXT NOT NULL, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS custom_capabilities (cap_name TEXT PRIMARY KEY, description TEXT, python_code TEXT NOT NULL, active INTEGER DEFAULT 0, version INTEGER DEFAULT 1, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS evolution_history (id INTEGER PRIMARY KEY AUTOINCREMENT, change_type TEXT, summary TEXT, backup_path TEXT, status TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS audit_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, user_request TEXT, action_type TEXT, risk_level TEXT, status TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS scheduled_jobs (job_id TEXT PRIMARY KEY, task_prompt TEXT NOT NULL, interval_minutes INTEGER NOT NULL, last_run TIMESTAMP, active INTEGER DEFAULT 1)")
    conn.execute("INSERT OR IGNORE INTO crawler_state (id, current_year, current_page, media_kind) VALUES (1, ?, 1, 'movie')", (now_yr,))
    for k, cid in DEFAULT_CHANNELS.items():
        conn.execute("INSERT OR IGNORE INTO dynamic_channels (cat_key, channel_id, title) VALUES (?, ?, ?)", (k, cid, k.upper()))
    for r in conn.execute("SELECT api_key FROM extra_gemini_keys").fetchall():
        if r[0] and r[0] not in GEMINI_KEYS:
            GEMINI_KEYS.append(r[0])
    conn.commit()
    conn.close()

def save_agent_session(state: dict, key: str = "last_task"):
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT OR REPLACE INTO agent_sessions (session_key, state_json, updated_at) VALUES (?, ?, CURRENT_TIMESTAMP)", (key, json.dumps(state)))
    conn.commit()
    conn.close()

def load_agent_session(key: str = "last_task"):
    conn = sqlite3.connect("storage_index.db")
    row = conn.execute("SELECT state_json FROM agent_sessions WHERE session_key=?", (key,)).fetchone()
    conn.close()
    if row:
        try: return json.loads(row[0])
        except Exception: pass
    return None

def get_configured_search_bots() -> list:
    own_bots = {(b.get("username") or "").lower() for b in BOT_POOL if b.get("username")}
    if WEBSITE_BOT_USERNAME:
        own_bots.add(WEBSITE_BOT_USERNAME.lower())
    seen, out = set(), []
    for raw_b in [SOURCE_BOT, BACKUP_BOT] + EXTRA_MOVIE_BOTS:
        u = (raw_b or "").lstrip("@").strip()
        if u and u.lower() not in seen and u.lower() not in own_bots:
            seen.add(u.lower())
            out.append(u)
    return out

def record_bot_outcome(bot_username: str, content_type: str = "any", success: bool = True, rate_limited: bool = False, blocked: bool = False, cooldown_sec: int = 0):
    u = (bot_username or "").lstrip("@").strip().lower()
    if not u: return
    ct = (content_type or "any").lower()
    now = time.time()
    conn = sqlite3.connect("storage_index.db")
    for k_ct in ({ct, "any"}):
        row = conn.execute("SELECT success_count, fail_count, cooldown_until, is_blocked FROM bot_health_stats WHERE bot_username=? AND content_type=?", (u, k_ct)).fetchone()
        sc, fc, cd, bl = row if row else (0, 0, 0.0, 0)
        if success:
            sc += 1
            cd = 0.0
            bl = 0
            conn.execute(
                "INSERT OR REPLACE INTO bot_health_stats (bot_username, content_type, success_count, fail_count, last_success, last_fail, cooldown_until, is_blocked) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (u, k_ct, sc, fc, now, 0.0 if not row else now, cd, bl)
            )
        else:
            fc += 1
            extra_cd = cooldown_sec or (180 if rate_limited else (45 if fc >= 2 else 0))
            cd = max(cd or 0.0, now + extra_cd) if extra_cd else (cd or 0.0)
            bl = 1 if blocked else bl
            conn.execute(
                "INSERT OR REPLACE INTO bot_health_stats (bot_username, content_type, success_count, fail_count, last_success, last_fail, cooldown_until, is_blocked) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (u, k_ct, sc, fc, 0.0 if not row else now, now, cd, bl)
            )
    conn.commit()
    conn.close()

def select_eligible_search_bot(content_type: str = "any", exclude_bots: set = None) -> str:
    """
    Intelligent weighted-random bot selector:
    - Excludes unavailable, blocked, cooled-down, or already-tried bots.
    - Prefers bots that recently succeeded for `content_type` while still distributing randomly among eligible bots.
    """
    exclude_low = {(b or "").lstrip("@").lower() for b in (exclude_bots or set())}
    pool = [b for b in get_configured_search_bots() if b.lower() not in exclude_low]
    if not pool:
        return ""
    now = time.time()
    ct = (content_type or "any").lower()
    conn = sqlite3.connect("storage_index.db")
    eligible, weights = [], []
    for bot_u in pool:
        row = conn.execute(
            "SELECT success_count, fail_count, last_success, cooldown_until, is_blocked FROM bot_health_stats WHERE bot_username=? AND content_type=?",
            (bot_u.lower(), ct)
        ).fetchone() or conn.execute(
            "SELECT success_count, fail_count, last_success, cooldown_until, is_blocked FROM bot_health_stats WHERE bot_username=? AND content_type='any'",
            (bot_u.lower(),)
        ).fetchone()
        if row:
            sc, fc, last_s, cd_until, is_bl = row
            if is_bl or (cd_until and cd_until > now):
                continue
            rate = (sc + 1.0) / (sc + fc + 2.0)
            recency_bonus = 1.4 if (last_s and (now - last_s) < 3600) else 1.0
            w = max(0.25, rate * recency_bonus)
        else:
            w = 1.0
        eligible.append(bot_u)
        weights.append(w)
    conn.close()
    if not eligible:
        # Fallback to least-cooled-down non-blocked bot if all are cooling down
        return random.choice(pool)
    return random.choices(eligible, weights=weights, k=1)[0]

def assign_bot_for_series(slug_key: str) -> dict:
    """
    Assigns ONE delivery bot per series (randomly distributed & balanced across BOT_POOL).
    Never shows both backup bots on the same series index card.
    """
    active_bots = [b for b in BOT_POOL if b.get("username")]
    if not active_bots:
        return None
    if len(active_bots) == 1:
        return active_bots[0]
    active_map = {b["username"].lower(): b for b in active_bots}

    conn = sqlite3.connect("storage_index.db")
    row = conn.execute("SELECT bot_username FROM series_bot_assignments WHERE slug_key=?", (slug_key,)).fetchone()
    if row and row[0] and row[0].lower() in active_map:
        conn.close()
        return active_map[row[0].lower()]

    counts = {u: 0 for u in active_map.keys()}
    for bu, cnt in conn.execute("SELECT lower(bot_username), COUNT(*) FROM series_bot_assignments GROUP BY lower(bot_username)").fetchall():
        if bu in counts:
            counts[bu] = cnt
    min_c = min(counts.values())
    # Pick randomly among the least-loaded bots (balances roughly evenly while remaining random)
    candidates = [active_map[u] for u, c in counts.items() if c <= min_c + 1]
    chosen = random.choice(candidates)
    conn.execute("INSERT OR REPLACE INTO series_bot_assignments (slug_key, bot_username, assigned_at) VALUES (?, ?, CURRENT_TIMESTAMP)", (slug_key, chosen["username"]))
    conn.commit()
    conn.close()
    return chosen

def register_delivery_cb_token(slug_key: str, season_code: str, variant_key: str, display_label: str) -> str:
    raw = f"{slug_key}|{season_code.upper()}|{variant_key.upper()}"
    tok = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]
    conn = sqlite3.connect("storage_index.db")
    conn.execute(
        "INSERT OR REPLACE INTO delivery_cb_tokens (token, slug_key, season_code, variant_key, display_label) VALUES (?, ?, ?, ?, ?)",
        (tok, slug_key, season_code.upper(), variant_key.upper(), display_label)
    )
    conn.commit()
    conn.close()
    return tok

def lookup_delivery_cb_token(token: str):
    conn = sqlite3.connect("storage_index.db")
    row = conn.execute("SELECT slug_key, season_code, variant_key, display_label FROM delivery_cb_tokens WHERE token=?", (token,)).fetchone()
    conn.close()
    return row

def schedule_bot_auto_delete(bot_username: str, chat_id: int, message_id: int, delay_seconds: int = None):
    if not bot_username or not chat_id or not message_id:
        return
    delay = AUTO_DELETE_SECONDS if delay_seconds is None else max(15, int(delay_seconds))
    conn = sqlite3.connect("storage_index.db")
    conn.execute(
        "INSERT OR REPLACE INTO pending_auto_deletes (bot_username, chat_id, message_id, delete_at) VALUES (?, ?, ?, ?)",
        (bot_username.lower(), int(chat_id), int(message_id), time.time() + delay)
    )
    conn.commit()
    conn.close()

async def auto_delete_worker():
    """Persistent background worker that deletes expired delivery-bot messages after AUTO_DELETE_SECONDS."""
    await asyncio.sleep(5.0)
    while True:
        try:
            now = time.time()
            conn = sqlite3.connect("storage_index.db")
            due = conn.execute(
                "SELECT id, bot_username, chat_id, message_id FROM pending_auto_deletes WHERE delete_at <= ? ORDER BY delete_at ASC LIMIT 40",
                (now,)
            ).fetchall()
            conn.close()
            if due:
                bot_tok_map = {(b.get("username") or "").lower(): b["token"] for b in BOT_POOL if b.get("username")}
                done_ids = []
                async with aiohttp.ClientSession() as session:
                    for row_id, b_uname, chat_id, msg_id in due:
                        tok = bot_tok_map.get((b_uname or "").lower())
                        if not tok:
                            done_ids.append(row_id)
                            continue
                        try:
                            async with session.post(
                                f"https://api.telegram.org/bot{tok}/deleteMessage",
                                data={"chat_id": chat_id, "message_id": msg_id},
                                timeout=8
                            ) as resp:
                                if resp.status in (200, 400, 403):
                                    done_ids.append(row_id)
                                elif resp.status == 429:
                                    await asyncio.sleep(3.0)
                                    break
                        except Exception:
                            pass
                        await asyncio.sleep(0.12)
                if done_ids:
                    conn = sqlite3.connect("storage_index.db")
                    conn.executemany("DELETE FROM pending_auto_deletes WHERE id=?", [(i,) for i in done_ids])
                    conn.commit()
                    conn.close()
        except Exception as e:
            print(f"⚠️ Auto-delete worker error: {redact_secrets(e)}")
        await asyncio.sleep(10.0)

def is_msg_synced_to_web(channel_id: int, message_id: int) -> bool:
    conn = sqlite3.connect("storage_index.db")
    row = conn.execute("SELECT 1 FROM synced_to_web_bot WHERE channel_id=? AND message_id=?", (int(channel_id), int(message_id))).fetchone()
    conn.close()
    return bool(row)

def mark_msg_synced_to_web(channel_id: int, message_id: int):
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT OR IGNORE INTO synced_to_web_bot (channel_id, message_id) VALUES (?, ?)", (int(channel_id), int(message_id)))
    conn.commit()
    conn.close()

def reset_synced_to_web():
    conn = sqlite3.connect("storage_index.db")
    conn.execute("DELETE FROM synced_to_web_bot")
    conn.commit()
    conn.close()

def manage_behavior_rule(op: str, rule_text: str = "", rule_id: int = None, category: str = "PERMANENT_INSTRUCTION") -> str:
    conn = sqlite3.connect("storage_index.db")
    op = (op or "ADD").upper()
    if op == "ADD" and rule_text:
        row = conn.execute("SELECT id FROM behavior_rules WHERE lower(rule_text)=?", (rule_text.lower().strip(),)).fetchone()
        if row: conn.close(); return f"Rule #{row[0]} already active."
        rid = conn.execute("INSERT INTO behavior_rules (rule_text, category) VALUES (?, ?)", (rule_text.strip(), category)).lastrowid
        conn.commit(); conn.close()
        return f"✅ Permanent Rule #{rid} saved: \"{rule_text.strip()}\""
    elif op == "UPDATE" and rule_id and rule_text:
        old = conn.execute("SELECT rule_text, version FROM behavior_rules WHERE id=?", (rule_id,)).fetchone()
        if old:
            conn.execute("INSERT INTO rule_versions (rule_id, version, old_text) VALUES (?, ?, ?)", (rule_id, old[1], old[0]))
            conn.execute("UPDATE behavior_rules SET rule_text=?, version=version+1, updated_at=CURRENT_TIMESTAMP WHERE id=?", (rule_text.strip(), rule_id))
            conn.commit()
        conn.close(); return f"♻️ Updated Rule #{rule_id}."
    elif op in ("REMOVE", "DISABLE") and rule_id:
        conn.execute("UPDATE behavior_rules SET active=0, updated_at=CURRENT_TIMESTAMP WHERE id=?", (rule_id,))
        conn.commit(); conn.close(); return f"🛑 Disabled Rule #{rule_id}."
    conn.close()
    return "ℹ️ Done."

def get_active_behavior_rules() -> list:
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute("SELECT id, rule_text, category, version FROM behavior_rules WHERE active=1 ORDER BY priority DESC, id ASC").fetchall()
    conn.close()
    return rows

def save_long_term_memory(category: str, mem_key: str, mem_value: str):
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT OR REPLACE INTO long_term_memory (category, mem_key, mem_value, updated_at) VALUES (?, ?, ?, CURRENT_TIMESTAMP)", (category.upper().strip(), mem_key.lower().strip(), str(mem_value).strip()))
    conn.commit(); conn.close()

def retrieve_relevant_memories(query: str = "", limit: int = 12) -> list:
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute("SELECT category, mem_key, mem_value FROM long_term_memory ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return rows

def log_audit_event(user_req: str, action_type: str, risk_level: str, status: str):
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT INTO audit_logs (user_request, action_type, risk_level, status) VALUES (?, ?, ?, ?)", (redact_secrets(user_req)[:300], action_type, risk_level, status))
    conn.commit(); conn.close()

def stage_or_register_capability(cap_name: str, description: str, python_code: str, auto_activate: bool = False) -> str:
    try: ast.parse(python_code)
    except SyntaxError as se: return f"❌ Syntax error: {se}"
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_file = f"backups/userbot_backup_{ts}.py"
    try:
        if os.path.exists(__file__): shutil.copy2(__file__, backup_file)
    except Exception: pass
    with open(f"development/{cap_name}_{ts}.py", "w", encoding="utf-8") as f: f.write(python_code)
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT OR REPLACE INTO custom_capabilities (cap_name, description, python_code, active, version, updated_at) VALUES (?, ?, ?, ?, 1, CURRENT_TIMESTAMP)", (cap_name, description, python_code, 1 if auto_activate else 0))
    conn.execute("INSERT INTO evolution_history (change_type, summary, backup_path, status) VALUES (?, ?, ?, ?)", ("SKILL_PROPOSAL", f"{cap_name}: {description}", backup_file, "ACTIVE" if auto_activate else "WAITING_FOR_APPROVAL"))
    conn.commit(); conn.close()
    return f"🧬 <b>Skill Staged:</b> <code>{cap_name}</code> (Backup: <code>{backup_file}</code>) — send <code>.approve</code> to activate."

def add_backup_gemini_key(new_key: str) -> int:
    for part in (new_key or "").split(","):
        k = part.strip()
        if len(k) >= 20 and k not in GEMINI_KEYS:
            GEMINI_KEYS.append(k)
            conn = sqlite3.connect("storage_index.db")
            conn.execute("INSERT OR IGNORE INTO extra_gemini_keys (api_key) VALUES (?)", (k,))
            conn.commit(); conn.close()
    return len(GEMINI_KEYS)

def load_all_channels_from_db() -> dict:
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute("SELECT cat_key, channel_id FROM dynamic_channels").fetchall()
    conn.close()
    ch_map = dict(DEFAULT_CHANNELS)
    for k, cid in rows:
        if cid: ch_map[k] = int(cid)
    return ch_map

def count_unique_storage_channels() -> int: return len(set(load_all_channels_from_db().values()))

async def promote_all_bots_in_channel(channel_id: int):
    rights = ChatAdminRights(post_messages=True, edit_messages=True, delete_messages=True, invite_users=True, pin_messages=True)
    usernames = [b.get("username") for b in BOT_POOL if b.get("username")]
    if WEBSITE_BOT_USERNAME and WEBSITE_BOT_USERNAME not in usernames: usernames.append(WEBSITE_BOT_USERNAME)
    for uname in usernames:
        try: await client(EditAdminRequest(channel=channel_id, user_id=uname, admin_rights=rights, rank="Bot"))
        except Exception: pass

async def sync_created_channels_from_dialogs():
    global DIALOG_CACHE_READY, SERIES_INDEX_CHANNEL
    title_to_key = {v.lower(): k for k, v in DETAILED_GENRE_TITLES.items()}
    conn = sqlite3.connect("storage_index.db")
    try:
        async for dlg in client.iter_dialogs(limit=250):
            if not dlg.is_channel: continue
            d_title = (dlg.name or "").strip().lower()
            for target_t, cat_k in title_to_key.items():
                if d_title == target_t or target_t in d_title:
                    cid = int(dlg.id)
                    conn.execute("INSERT OR REPLACE INTO dynamic_channels (cat_key, channel_id, title) VALUES (?, ?, ?)", (cat_k, cid, dlg.name))
                    if cat_k == "series_index" and not SERIES_INDEX_CHANNEL: SERIES_INDEX_CHANNEL = cid
                    break
        conn.commit(); DIALOG_CACHE_READY = True
    except Exception: pass
    finally: conn.close()

async def resolve_account_channel_target(target_str: str):
    t = (target_str or "").strip().lower()
    if not t: return []
    ch_map = load_all_channels_from_db()
    if t in ch_map: return [(t, ch_map[t], DETAILED_GENRE_TITLES.get(t, t.upper()))]
    matches = []
    async for dlg in client.iter_dialogs(limit=250):
        if not (dlg.is_channel or dlg.is_group): continue
        d_name = (dlg.name or "").strip()
        if t == str(dlg.id) or t in d_name.lower(): matches.append((d_name, int(dlg.id), d_name))
    return matches

async def rename_telegram_channel_or_chat(target_str: str, new_title: str) -> str:
    matches = await resolve_account_channel_target(target_str)
    if not matches: return f"⚠️ No channel matching <code>{target_str}</code>."
    _, cid, old_name = matches[0]
    try:
        await client(EditTitleRequest(channel=cid, title=new_title.strip()))
        conn = sqlite3.connect("storage_index.db")
        conn.execute("UPDATE dynamic_channels SET title=? WHERE channel_id=?", (new_title.strip(), cid))
        conn.commit(); conn.close()
        return f"✏️ <b>Renamed:</b> <code>{old_name}</code> ➔ <code>{new_title.strip()}</code>"
    except Exception as e: return f"⚠️ Rename error: <code>{redact_secrets(e)}</code>"

async def delete_movie_or_series_everywhere(query: str) -> int:
    await sync_created_channels_from_dialogs()
    clean_q = normalize_title_key(query)
    if not clean_q or clean_q == "unknown": return 0
    deleted = 0
    for cid in sorted(list(set(load_all_channels_from_db().values()))):
        try:
            to_del = [m.id async for m in client.iter_messages(cid, search=query, limit=60) if is_strict_title_and_year_match(f"{m.file.name if m.file else ''}\n{m.text or ''}", clean_q)]
            if to_del: await client.delete_messages(cid, to_del); deleted += len(to_del)
        except Exception: pass
    slug = make_slug_key(clean_q)
    conn = sqlite3.connect("storage_index.db")
    conn.execute("DELETE FROM indexed_files_v4 WHERE clean_title=? OR slug_key=?", (clean_q, slug))
    conn.execute("DELETE FROM series_index_cards WHERE slug_key=?", (slug,))
    conn.execute("DELETE FROM crawler_history WHERE clean_title=?", (clean_q,))
    conn.commit(); conn.close()
    return deleted

async def get_or_create_genre_channel(cat_key: str) -> int:
    ch_map = load_all_channels_from_db()
    if cat_key in ch_map and ch_map[cat_key]: return ch_map[cat_key]
    if not AUTO_CREATE_CHANNELS or count_unique_storage_channels() >= MAX_STORAGE_CHANNELS:
        fb = {"scifi": "action", "adventure": "action", "war_history": "action", "thriller": "horror", "mystery": "horror", "crime": "action", "south_indian": "hindi", "chinese_donghua": "anime", "family": "animation", "comedy": "english", "romance": "english", "fantasy": "action", "documentary": "english", "european": "english", "classic_90s": "english", "franchise_vault": "english"}.get(cat_key, "other")
        return ch_map.get(fb, DEFAULT_CHANNELS["other"])
    ch_title = DETAILED_GENRE_TITLES.get(cat_key, f"Vault • {cat_key.replace('_', ' ').title()}")
    try:
        res = await client(CreateChannelRequest(title=ch_title, about=f"Protected Vault ({cat_key.upper()})", megagroup=False, broadcast=True))
        cid = int(f"-100{res.chats[0].id}")
        try: await client(ToggleNoForwardsRequest(peer=cid, enabled=True))
        except Exception: pass
        await promote_all_bots_in_channel(cid)
        conn = sqlite3.connect("storage_index.db")
        conn.execute("INSERT OR REPLACE INTO dynamic_channels (cat_key, channel_id, title) VALUES (?, ?, ?)", (cat_key, cid, ch_title))
        conn.commit(); conn.close()
        return cid
    except Exception: return DEFAULT_CHANNELS["other"]

def get_stored_file_record(clean_title: str, ep_tag: str, variant_or_res: str = "ANY"):
    t_key, e_key, v_key = normalize_title_key(clean_title), ep_tag.upper().strip(), (variant_or_res or "ANY").upper().strip()
    conn = sqlite3.connect("storage_index.db")
    if v_key == "ANY": row = conn.execute("SELECT channel_id, message_id, audio_tier FROM indexed_files_v4 WHERE clean_title=? AND ep_tag=?", (t_key, e_key)).fetchone()
    elif "_" in v_key: row = conn.execute("SELECT channel_id, message_id, audio_tier FROM indexed_files_v4 WHERE clean_title=? AND ep_tag=? AND variant_key=?", (t_key, e_key, v_key)).fetchone()
    else: row = conn.execute("SELECT channel_id, message_id, audio_tier FROM indexed_files_v4 WHERE clean_title=? AND ep_tag=? AND res_tag=?", (t_key, e_key, v_key)).fetchone()
    conn.close()
    return row

def is_already_in_any_channel(clean_title: str, ep_tag: str, variant_or_res: str = "ANY", min_audio_tier: int = 1) -> bool:
    row = get_stored_file_record(clean_title, ep_tag, variant_or_res)
    return bool(row and (row[2] or 1) >= min_audio_tier)

def record_indexed_file(channel_id: int, message_id: int, clean_title: str, ep_tag: str, res_tag: str, variant_key: str, audio_tier: int, file_name: str):
    norm_t = normalize_title_key(clean_title)
    if norm_t == "unknown": return
    r_clean = (res_tag or "STD").upper().strip()
    v_clean = (variant_key or r_clean).upper().strip()
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT OR REPLACE INTO indexed_files_v4 (channel_id, message_id, clean_title, slug_key, ep_tag, res_tag, variant_key, audio_tier, file_name) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (channel_id, message_id or 0, norm_t, make_slug_key(norm_t), ep_tag.upper().strip(), r_clean, v_clean, int(audio_tier or 1), file_name))
    conn.commit(); conn.close()

def get_existing_resolutions(clean_title: str, ep_tag: str = "MOVIE") -> set:
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute("SELECT DISTINCT res_tag FROM indexed_files_v4 WHERE clean_title=? AND ep_tag=?", (normalize_title_key(clean_title), ep_tag.upper().strip())).fetchall()
    conn.close()
    return {r[0].upper() for r in rows if r[0]}

def get_indexed_episodes_for_title(clean_title: str) -> set:
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute("SELECT DISTINCT ep_tag FROM indexed_files_v4 WHERE clean_title=?", (normalize_title_key(clean_title),)).fetchall()
    conn.close()
    return {r[0] for r in rows}

def get_season_messages_for_slug(slug_key: str, season_prefix: str, variant_filter: str = None) -> list:
    """
    Returns ONLY verified messages matching exact variant_key (or exact res_tag for legacy rows).
    NEVER silently falls back to wrong qualities.
    """
    conn = sqlite3.connect("storage_index.db")
    sp = f"{season_prefix.upper()}%"
    if variant_filter and variant_filter.upper() != "ALL":
        vf = variant_filter.upper().strip()
        rows = conn.execute(
            "SELECT channel_id, message_id, ep_tag, variant_key, res_tag FROM indexed_files_v4 "
            "WHERE slug_key=? AND ep_tag LIKE ? AND (upper(variant_key)=? OR upper(res_tag)=?) AND message_id > 0 "
            "GROUP BY ep_tag ORDER BY ep_tag ASC",
            (slug_key, sp, vf, vf)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT channel_id, message_id, ep_tag, variant_key, res_tag FROM indexed_files_v4 "
            "WHERE slug_key=? AND ep_tag LIKE ? AND message_id > 0 "
            "GROUP BY ep_tag, variant_key ORDER BY ep_tag ASC, variant_key ASC",
            (slug_key, sp)
        ).fetchall()
    conn.close()
    return rows

def get_available_season_variants(slug_key: str, season_prefix: str) -> list:
    """
    Returns ONLY confirmed available quality variants stored in DB for this season.
    Returns [] if 0 files exist — NEVER invents fake resolutions!
    """
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute(
        "SELECT upper(variant_key), upper(res_tag), COUNT(DISTINCT ep_tag) "
        "FROM indexed_files_v4 "
        "WHERE slug_key=? AND ep_tag LIKE ? AND message_id > 0 "
        "GROUP BY upper(variant_key)",
        (slug_key, f"{season_prefix.upper()}%")
    ).fetchall()
    conn.close()
    variants = []
    for vk, rt, cnt in rows:
        if not vk and not rt:
            continue
        key = vk or rt
        label = format_variant_key_human(key, rt or "")
        rank = RESOLUTION_RANK.get((rt or "").upper(), 0)
        variants.append({"variant_key": key, "res_tag": rt or "", "label": label, "ep_count": cnt, "rank": rank})
    variants.sort(key=lambda x: (x["rank"], x["label"]))
    return variants

def get_available_season_qualities(slug_key: str, season_prefix: str) -> list:
    return [v["variant_key"] for v in get_available_season_variants(slug_key, season_prefix)]

def get_crawler_progress():
    conn = sqlite3.connect("storage_index.db")
    row = conn.execute("SELECT current_year, current_page, media_kind FROM crawler_state WHERE id=1").fetchone()
    conn.close()
    return row if row else (current_utc_year(), 1, "movie")

def save_crawler_progress(year: int, page: int, media_kind: str):
    conn = sqlite3.connect("storage_index.db")
    conn.execute("UPDATE crawler_state SET current_year=?, current_page=?, media_kind=? WHERE id=1", (year, page, media_kind))
    conn.commit(); conn.close()

def is_title_crawled_recently(clean_title: str, hours: int = 12) -> bool:
    conn = sqlite3.connect("storage_index.db")
    row = conn.execute(f"SELECT 1 FROM crawler_history WHERE clean_title=? AND checked_at >= datetime('now', '-{int(hours)} hours')", (normalize_title_key(clean_title),)).fetchone()
    conn.close()
    return bool(row)

def mark_title_crawled(clean_title: str, year: int = None):
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT OR REPLACE INTO crawler_history (clean_title, year, checked_at) VALUES (?, ?, CURRENT_TIMESTAMP)", (normalize_title_key(clean_title), year))
    conn.commit(); conn.close()

def get_db_cached_meta(cache_key: str):
    conn = sqlite3.connect("storage_index.db")
    row = conn.execute("SELECT json_data FROM persistent_meta_cache WHERE cache_key=?", (cache_key,)).fetchone()
    conn.close()
    if row:
        try: return json.loads(row[0])
        except Exception: pass
    return None

def save_db_cached_meta(cache_key: str, data: dict):
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT OR REPLACE INTO persistent_meta_cache (cache_key, json_data, updated_at) VALUES (?, ?, CURRENT_TIMESTAMP)", (cache_key, json.dumps(data)))
    conn.commit(); conn.close()

init_storage_db()

# ============================================================================
# 4. GEMINI AI COMMANDER BRAIN, ACCOUNT/WEB INTELLIGENCE & METADATA
# ============================================================================
LAST_GEMINI_ERROR = "None"
DISCOVERED_GEMINI_MODELS = []

async def search_account_intelligence(query: str) -> str:
    """Safely searches your storage channels & dialogs for a title or keyword."""
    q = (query or "").strip()
    if not q:
        return "No search query provided."
    hits = []
    ch_map = load_all_channels_from_db()
    for name, cid in list(ch_map.items())[:12]:
        try:
            async for m in client.iter_messages(cid, search=q, limit=5):
                fn = (m.file.name if m.file else "") or (m.text or "").splitlines()[0]
                if fn:
                    hits.append(f"• <b>{name.upper()}:</b> <code>{fn[:65]}</code>")
                if len(hits) >= 12:
                    break
        except Exception:
            pass
        if len(hits) >= 12:
            break
    return "\n".join(hits) if hits else f"No matching files found in your storage channels for <code>{q}</code>."

async def inspect_website_intelligence(target_title: str = None) -> str:
    """Checks WEB_API_URL reachability and optionally searches public catalog API."""
    base = (WEB_API_URL or "https://thebackroom.lol").rstrip("/")
    try:
        async with aiohttp.ClientSession() as session:
            url = f"{base}/api/v1/search?q={quote_plus(target_title)}" if target_title else f"{base}/"
            async with session.get(url, timeout=8) as r:
                if r.status == 200:
                    if target_title:
                        txt = (await r.text())[:300]
                        return f"🌐 <b>Website Check ({base}):</b> HTTP 200\n<code>{txt}</code>"
                    return f"🌐 <b>Website Online:</b> <code>{base}</code> (HTTP 200)"
                return f"🌐 <b>Website Status:</b> HTTP {r.status} ({base})"
    except Exception as e:
        return f"⚠️ Website check error: <code>{redact_secrets(e)}</code>"

async def get_available_gemini_models(session: aiohttp.ClientSession, api_key: str) -> list:
    global DISCOVERED_GEMINI_MODELS
    if DISCOVERED_GEMINI_MODELS: return DISCOVERED_GEMINI_MODELS
    preferred = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash", "gemini-2.0-flash-lite", "gemini-1.5-flash"]
    try:
        async with session.get(f"https://generativelanguage.googleapis.com/v1beta/models?pageSize=100&key={api_key}", timeout=8) as resp:
            if resp.status == 200:
                avail, extra = set(), []
                for m in ((await resp.json()).get("models") or []):
                    if "generateContent" not in (m.get("supportedGenerationMethods") or []): continue
                    mn = (m.get("name") or "").replace("models/", "").strip()
                    if any(b in mn.lower() for b in ["preview", "exp", "omni", "live", "tts", "image", "audio", "embedding", "vision", "pro", "thinking", "learnlm", "robotics"]): continue
                    avail.add(mn)
                    if "flash" in mn and mn not in preferred: extra.append(mn)
                ordered = [m for m in preferred if m in avail] + sorted(extra, reverse=True)
                if ordered:
                    DISCOVERED_GEMINI_MODELS = ordered[:6]
                    return DISCOVERED_GEMINI_MODELS
    except Exception: pass
    return preferred

async def ask_gemini_json(prompt: str, cache_key: str = None):
    global GEMINI_KEY_INDEX, GEMINI_CALL_COUNT, LAST_GEMINI_ERROR
    if not GEMINI_KEYS:
        LAST_GEMINI_ERROR = "No GEMINI_API_KEY loaded (.addgemini Key)"
        return None
    if cache_key:
        cached = get_db_cached_meta(f"gemini:{cache_key}")
        if cached: return cached
    async with GEMINI_SEMAPHORE:
        payload = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}
        async with aiohttp.ClientSession() as session:
            for _ in range(len(GEMINI_KEYS)):
                api_key = GEMINI_KEYS[GEMINI_KEY_INDEX % len(GEMINI_KEYS)]
                GEMINI_KEY_INDEX += 1
                for model in await get_available_gemini_models(session, api_key):
                    try:
                        async with session.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}", json=payload, timeout=14) as resp:
                            if resp.status == 200:
                                GEMINI_CALL_COUNT += 1
                                parts = (await resp.json()).get("candidates", [{}])[0].get("content", {}).get("parts", [])
                                raw_txt = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                                m_json = re.search(r"(\{.*\}|\[.*\])", raw_txt.strip(), re.DOTALL)
                                if m_json:
                                    parsed = json.loads(m_json.group(1))
                                    if cache_key and parsed: save_db_cached_meta(f"gemini:{cache_key}", parsed)
                                    LAST_GEMINI_ERROR = f"OK ({model})"
                                    await asyncio.sleep(0.8)
                                    return parsed
                            elif resp.status in (404, 429, 503):
                                LAST_GEMINI_ERROR = f"HTTP {resp.status} ({model})"
                                continue
                            else:
                                LAST_GEMINI_ERROR = f"HTTP {resp.status} ({model})"
                                break
                    except Exception as e:
                        LAST_GEMINI_ERROR = redact_secrets(str(e))[:80]
    return None

def local_commander_fallback(user_msg: str) -> dict:
    """Natural-language fallback parser that works even when Gemini is unavailable."""
    low = (user_msg or "").lower().strip()
    c_yr, _, c_kind = get_crawler_progress()

    # 1. Cancel / Stop
    if re.search(r"\b(?:cancel(?:\s+the)?\s+(?:current\s+)?search|stop|pause|halt|abort)\b", low):
        return {"action": "STOP_ALL", "risk_level": "LOW", "crawler_on": False, "reply": "🛑 <b>Canceled the current search, cleared the queue, and paused Auto-Crawler.</b>"}

    # 2. Resume where stopped
    if re.search(r"\b(?:continue\s+where\s+you\s+stopped|resume(?:\s+last)?(?:\s+search)?|keep\s+going)\b", low):
        return {"action": "RESUME_TASK", "risk_level": "LOW", "reply": "▶️ <b>Resuming where I stopped...</b>"}

    # 3. Try another bot
    if re.search(r"\b(?:search|try|use|switch\s+to)\s+another\s+bot\b|\btry\s+different\s+bot\b", low):
        return {"action": "SWITCH_BOT", "risk_level": "LOW", "reply": "🔄 <b>Switching to another eligible movie bot...</b>"}

    # 4. Select from active real quality offer
    if ACTIVE_QUALITY_OFFER and (
        re.fullmatch(r"\d{1,2}", low)
        or re.search(r"\b(?:pick|choose|get|select|download|send)\s+(?:option\s*)?(?:\d{1,2}|best|144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|4k)\b", low)
    ):
        return {"action": "SELECT_QUALITY_OPTION", "risk_level": "LOW", "quality_choice": user_msg.strip(), "reply": f"🎯 <b>Selecting quality option:</b> <code>{user_msg.strip()}</code>"}

    # 5. Context-aware follow-ups (e.g., "Find the 2024 version", "Show me only the available qualities", "Get season 2 in the best quality", "Find the English dubbed version")
    ctx_title = LAST_CONVERSATION_CONTEXT.get("title")
    if re.search(r"\b(?:show\s+(?:me\s+)?only\s+(?:the\s+)?available\s+qualit|only\s+available\s+qualit)\w*\b", low) and ctx_title:
        task = {
            "raw": user_msg, "title": ctx_title, "year": LAST_CONVERSATION_CONTEXT.get("year"),
            "media_type": LAST_CONVERSATION_CONTEXT.get("media_type"), "season": LAST_CONVERSATION_CONTEXT.get("season"),
            "episodes": LAST_CONVERSATION_CONTEXT.get("episodes"), "show_qualities_only": True, "manual": True
        }
        return {"action": "QUEUE_TITLES", "risk_level": "LOW", "tasks": [task], "reply": f"🔎 <b>Inspecting confirmed available qualities for <code>{ctx_title}</code>...</b>"}

    yr_only = re.search(r"\b(?:find|get|search)?\s*(?:the\s+)?(19[5-9]\d|20[0-3]\d)\s*(?:version|one|release|movie|remake)?\b", low)
    if yr_only and len(low.split()) <= 6:
        if ctx_title:
            y = int(yr_only.group(1))
            task = {"raw": f"{ctx_title} ({y})", "title": ctx_title, "year": y, "media_type": LAST_CONVERSATION_CONTEXT.get("media_type"), "manual": True}
            return {"action": "QUEUE_TITLES", "risk_level": "LOW", "tasks": [task], "reply": f"🔎 <b>Searching for <code>{ctx_title} ({y})</code>...</b>"}
        return {"action": "CHAT_ONLY", "risk_level": "LOW", "reply": "Which movie or series do you want the <b>" + yr_only.group(1) + "</b> version of?"}

    if re.search(r"\b(?:get|find|download)\s+(?:season|s)\s*0*\d{1,2}\b", low) and ctx_title:
        parsed = parse_smart_user_command(f"{ctx_title} {user_msg}")
        parsed["manual"] = True
        return {"action": "QUEUE_TITLES", "risk_level": "LOW", "tasks": [parsed], "reply": f"📺 <b>Fetching <code>{ctx_title}</code> Season {parsed.get('season') or 1:02d}...</b>"}

    if re.search(r"\b(?:english|hindi|japanese|korean|amharic|turkish|dubbed|dual\s*audio|multi\s*audio)\b", low) and re.search(r"\b(?:find|get|version|dub)\b", low) and ctx_title and len(low.split()) <= 7:
        parsed = parse_smart_user_command(f"{ctx_title} {user_msg}")
        parsed["title"] = ctx_title
        parsed["manual"] = True
        return {"action": "QUEUE_TITLES", "risk_level": "LOW", "tasks": [parsed], "reply": f"🎧 <b>Searching <code>{ctx_title}</code> with your audio/language preference...</b>"}

    # 6. Backroom series channel natural request
    br_m = re.search(r"(?:search|check|find\s+in)\s+(?:the\s+)?backroom\s+series\s+channel\s+(?:for\s+)?(.+)$", user_msg, re.I)
    if br_m:
        parsed = parse_smart_user_command(br_m.group(1).strip())
        parsed["source_channel"] = "backroom_series"
        parsed["media_type"] = "series"
        parsed["manual"] = True
        return {"action": "QUEUE_TITLES", "risk_level": "LOW", "tasks": [parsed], "reply": f"📺 <b>Searching the Backroom Series Channel for <code>{parsed['title']}</code>...</b>"}

    # 7. General natural find/search/get request
    find_m = re.match(r"^(?:please\s+)?(?:find|search(?:\s+for)?|get|download|fetch|look\s+for)\s+(.+)$", user_msg.strip(), re.I)
    if find_m:
        parsed = parse_smart_user_command(find_m.group(1).strip())
        if parsed["title"] and normalize_title_key(parsed["title"]) != "unknown":
            parsed["manual"] = True
            return {"action": "QUEUE_TITLES", "risk_level": "LOW", "tasks": [parsed], "reply": f"🔎 <b>Searching for <code>{parsed['title']}</code>...</b>"}

    # 8. Chat / Status / Rules / Dedup
    if any(w in low for w in ["how are u", "how are you", "hows it going", "good morning", "whats up"]):
        return {"action": "CHAT_ONLY", "risk_level": "LOW", "reply": f"Doing great! Currently: <code>{ACTIVE_CLEAN_TITLE or 'Idle'}</code> | Queue: <code>{len(TITLE_QUEUE)}</code> | Auto-Crawler: <code>{'ON 🟢' if AUTO_DISCOVERY_ENABLED else 'OFF 🔴'}</code> ({c_yr} {c_kind.upper()}). What movie or series should I find?"}
    if any(w in low for w in ["what are you downloading", "status", "queue", "progress"]):
        return {"action": "CHAT_ONLY", "risk_level": "LOW", "reply": f"• <b>Active:</b> <code>{ACTIVE_CLEAN_TITLE or 'Idle'}</code>\n• <b>Queue:</b> <code>{len(TITLE_QUEUE)}</code>\n• <b>Search Bots:</b> <code>{', '.join(get_configured_search_bots())}</code>\n• <b>Channels:</b> <code>{count_unique_storage_channels()}/{MAX_STORAGE_CHANNELS}</code>\n• <b>Gemini:</b> <code>{LAST_GEMINI_ERROR}</code>"}
    if low.startswith(("from now on", "always ", "never ", "remember that")):
        return {"action": "MANAGE_RULE", "risk_level": "LOW", "rule_op": "ADD", "rule_text": user_msg.strip(), "reply": f"Locked in permanent rule: <code>{user_msg.strip()}</code>"}
    if any(w in low for w in ["duplicate", "dedup"]):
        return {"action": "DEDUP_CHANNELS", "risk_level": "MEDIUM", "reply": "🧹 Scanning storage channels for duplicate pairs..."}
    return {"action": "CHAT_ONLY", "risk_level": "LOW", "reply": f"I heard: <i>\"{user_msg}\"</i> — tell me a movie/series to find (e.g. <i>\"Find Interstellar\"</i>, <i>\"Search the Backroom series channel for Breaking Bad\"</i>, or <i>\"Show me only the available qualities\"</i>)."}

async def gemini_interactive_agent(user_msg: str) -> dict:
    # Fast-path deterministic handlers for active quality selection, cancel, resume, bot-switch
    low = (user_msg or "").lower().strip()
    if ACTIVE_QUALITY_OFFER and (
        re.fullmatch(r"\d{1,2}", low)
        or re.search(r"\b(?:pick|choose|get|select|send)\s+(?:option\s*)?(?:\d{1,2}|best|144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|4k)\b", low)
    ):
        return {"action": "SELECT_QUALITY_OPTION", "risk_level": "LOW", "quality_choice": user_msg.strip(), "reply": f"🎯 <b>Selecting quality:</b> <code>{user_msg.strip()}</code>"}
    if re.search(r"\b(?:cancel(?:\s+the)?\s+(?:current\s+)?search|stop\s+all|abort\s+search)\b", low):
        return {"action": "STOP_ALL", "risk_level": "LOW", "crawler_on": False, "reply": "🛑 <b>Current search canceled and queue cleared.</b>"}
    if re.search(r"\b(?:continue\s+where\s+you\s+stopped|resume(?:\s+last)?(?:\s+search)?)\b", low):
        return {"action": "RESUME_TASK", "risk_level": "LOW", "reply": "▶️ <b>Resuming your last paused/interrupted task...</b>"}
    if re.search(r"\b(?:search|try|use)\s+another\s+bot\b", low) and len(low.split()) <= 10:
        return {"action": "SWITCH_BOT", "risk_level": "LOW", "reply": "🔄 <b>Retrying with another eligible bot from your pool...</b>"}

    ch_map = load_all_channels_from_db()
    c_yr, _, c_kind = get_crawler_progress()
    rules_str = "\n".join(f"  [Rule #{r[0]}]: {r[1]}" for r in get_active_behavior_rules()) or "  (None)"
    mem_str = "\n".join(f"  [{m[0]}] {m[1]}: {m[2]}" for m in retrieve_relevant_memories(user_msg, 8)) or "  (None)"
    history_str = "\n".join(AI_CHAT_HISTORY)
    ctx_str = json.dumps({k: v for k, v in LAST_CONVERSATION_CONTEXT.items() if v})

    prompt = f"""
    You are THE BACKROOM AI MOVIE ASSISTANT — an autonomous Telegram movie & series operator.
    Current State: Active={ACTIVE_CLEAN_TITLE or 'Idle'} | Queue={len(TITLE_QUEUE)} | AutoCrawler={'ON' if AUTO_DISCOVERY_ENABLED else 'OFF'} ({c_yr} {c_kind})
    Last Context: {ctx_str}
    Configured Search Bots: {get_configured_search_bots()}
    Active Quality Offer Available: {bool(ACTIVE_QUALITY_OFFER)}
    PERMANENT RULES:\n{rules_str}\nMEMORIES:\n{mem_str}\nRECENT CHAT:\n{history_str}
    OWNER MESSAGE: "{user_msg}"

    RULES:
    1. Understand natural language (movie/series title, year, season, episodes, language, audio/dub preference, quality preference, Backroom series channel, show_qualities_only, switch bot, resume, cancel).
    2. Use Last Context for follow-ups like "Find the 2024 version", "Show me only the available qualities", "Get season 2 in the best quality", "Find the English dubbed version".
    3. Ask ONE short clarification question ONLY when genuinely ambiguous (e.g., no title in message AND no title in Last Context).
    4. NEVER invent search results or quality options. NEVER say "Fetching X" with action="CHAT_ONLY".
    5. Mark destructive actions (DELETE_CHANNEL, DELETE_MEDIA, WIPE_AND_REUPLOAD_CHANNEL) with risk_level="HIGH".
    6. Allowed actions: CHAT_ONLY, QUEUE_TITLES, SELECT_QUALITY_OPTION, RESUME_TASK, SWITCH_BOT, STOP_ALL, INSPECT_STORAGE, SYNC_WEBSITE_BOT, DEDUP_CHANNELS, WIPE_AND_REUPLOAD_CHANNEL, MANAGE_RULE, SEARCH_ACCOUNT, INSPECT_WEBSITE, SELF_EVOLVE, DELETE_MEDIA, REUPLOAD_MEDIA, RENAME_ALL_PUBLIC, REBUILD_SERIES_INDEX, RENAME_CHANNEL, DELETE_CHANNEL, CRAWLER_CONTROL, SKIP, CLEAR_QUEUE.

    Return ONLY valid JSON:
    {{"reply": "Concise HTML reply", "action": "CHAT_ONLY", "risk_level": "LOW", "target_title": null, "target_year": null, "media_type": null, "target_season": null, "target_episodes": null, "quality_pref": null, "language_pref": null, "audio_pref": null, "show_qualities_only": false, "source_channel": null, "quality_choice": null, "target_channel_key": null, "new_name": null, "rule_op": null, "rule_id": null, "rule_text": null, "memory_to_save": null, "search_query": null, "cap_name": null, "cap_description": null, "cap_code": null, "crawler_year": null, "crawler_mode": null, "crawler_on": null, "tasks": []}}
    """
    res = await ask_gemini_json(prompt)
    if isinstance(res, dict) and res.get("action"):
        act = (res.get("action") or "CHAT_ONLY").upper()
        if act == "QUEUE_TITLES" and not res.get("tasks"):
            title_val = res.get("target_title") or LAST_CONVERSATION_CONTEXT.get("title")
            if title_val:
                base_cmd = parse_smart_user_command(str(title_val))
                if res.get("target_year"): base_cmd["year"] = int(res["target_year"])
                if res.get("media_type"): base_cmd["media_type"] = str(res["media_type"]).lower()
                if str(res.get("target_season") or "").isdigit(): base_cmd["season"] = int(res["target_season"])
                if isinstance(res.get("target_episodes"), list) and res["target_episodes"]: base_cmd["episodes"] = [int(x) for x in res["target_episodes"] if str(x).isdigit()]
                if res.get("quality_pref"): base_cmd["quality_pref"] = str(res["quality_pref"])
                if res.get("language_pref"): base_cmd["language_pref"] = str(res["language_pref"]).lower()
                if res.get("audio_pref"): base_cmd["audio_pref"] = str(res["audio_pref"]).lower()
                if res.get("show_qualities_only"): base_cmd["show_qualities_only"] = True
                if res.get("source_channel"): base_cmd["source_channel"] = str(res["source_channel"]).lower()
                base_cmd["manual"] = True
                res["tasks"] = [base_cmd]
        return res
    return local_commander_fallback(user_msg)

async def fetch_meta(title: str, target_year: int = None):
    global OMDB_CALL_DAY, OMDB_CALL_COUNT
    clean = normalize_title_key(title)
    if not target_year: target_year = extract_year_from_text(title)
    cache_key = f"{clean}:{target_year or 'any'}"
    if cache_key in META_CACHE: return META_CACHE[cache_key]
    db_cached = get_db_cached_meta(cache_key)
    if db_cached: META_CACHE[cache_key] = db_cached; return db_cached

    public_title, resolved_year, genres_list, lang, runtime, rating = clean.title(), target_year, [], "", "", ""
    has_ep = bool(re.search(r"\b(S\d{1,2}|Season|E\d{1,3}|EP\.?\s*\d+|Episode)\b", title, re.I))
    is_series = has_ep
    today_str = current_utc_date_str()
    if OMDB_CALL_DAY != today_str: OMDB_CALL_DAY, OMDB_CALL_COUNT = today_str, 0

    async with aiohttp.ClientSession() as session:
        if TMDB_API_KEY and clean != "unknown":
            async with TMDB_SEMAPHORE:
                try:
                    async with session.get(f"https://api.themoviedb.org/3/search/multi?api_key={TMDB_API_KEY}&language=en-US&query={quote_plus(clean)}", timeout=4) as r:
                        if r.status == 200:
                            results = [x for x in ((await r.json()).get("results") or []) if x.get("media_type") in ("movie", "tv")]
                            chosen = None
                            for item in results:
                                if has_ep and item.get("media_type") != "tv": continue
                                rel = item.get("release_date") or item.get("first_air_date") or ""
                                iy = int(rel[:4]) if len(rel) >= 4 and rel[:4].isdigit() else None
                                if target_year and iy and iy != target_year: continue
                                chosen, resolved_year = item, iy or resolved_year; break
                            if not chosen and results and not target_year:
                                chosen = results[0]
                                rel = chosen.get("release_date") or chosen.get("first_air_date") or ""
                                if len(rel) >= 4 and rel[:4].isdigit(): resolved_year = int(rel[:4])
                            if chosen:
                                public_title = chosen.get("title") or chosen.get("name") or public_title
                                lang = chosen.get("original_language", "")
                                if chosen.get("media_type") == "tv": is_series = True
                                vote = chosen.get("vote_average")
                                if vote and float(vote) > 0: rating = f"{float(vote):.1f}/10"
                                for gid in (chosen.get("genre_ids") or []):
                                    if gid in TMDB_GENRE_MAP and TMDB_GENRE_MAP[gid] not in genres_list: genres_list.append(TMDB_GENRE_MAP[gid])
                    await asyncio.sleep(0.2)
                except Exception: pass
        if OMDB_API_KEY and OMDB_CALL_COUNT < OMDB_DAILY_SAFE_LIMIT and clean != "unknown" and (not genres_list or not runtime):
            try:
                OMDB_CALL_COUNT += 1
                yp = f"&y={target_year}" if target_year else ""
                async with session.get(f"https://www.omdbapi.com/?apikey={OMDB_API_KEY}&t={quote_plus(clean)}{yp}", timeout=4) as r:
                    if r.status == 200:
                        d = await r.json()
                        if d.get("Response") == "True":
                            if d.get("Title"): public_title = d["Title"]
                            ym = re.search(r"\b(19\d\d|20\d\d)\b", d.get("Year", ""))
                            if ym: resolved_year = resolved_year or int(ym.group(1))
                            for og in [g.strip() for g in (d.get("Genre") or "").split(",") if g.strip() and g.strip() != "N/A"]:
                                if og not in genres_list: genres_list.append(og)
                            if d.get("Runtime") and d.get("Runtime") != "N/A": runtime = d["Runtime"]
                            if d.get("imdbRating") and d.get("imdbRating") != "N/A": rating = f"{d['imdbRating']}/10"
                            if d.get("Type") == "series": is_series = True
            except Exception: pass
        if not genres_list and clean != "unknown":
            try:
                async with session.get(f"https://itunes.apple.com/search?term={quote_plus(clean)}&limit=5", timeout=4) as ir:
                    if ir.status == 200:
                        for it in ((await ir.json(content_type=None)).get("results") or []):
                            tn = it.get("trackName") or it.get("collectionName") or ""
                            rel = it.get("releaseDate") or ""
                            iy = int(rel[:4]) if len(rel) >= 4 and rel[:4].isdigit() else None
                            if is_strict_title_and_year_match(tn, clean, target_year):
                                if tn: public_title = re.sub(r"\s*\(?\bSeason\s*\d+.*$", "", tn, flags=re.I).strip()
                                resolved_year = resolved_year or iy
                                pg = it.get("primaryGenreName")
                                if pg and pg not in genres_list: genres_list.append(pg)
                                break
            except Exception: pass

    result = {"title": clean, "public_title": public_title, "year": resolved_year, "genres": ", ".join(genres_list), "language": lang, "runtime": runtime, "rating": rating, "is_series": is_series}
    META_CACHE[cache_key] = result
    save_db_cached_meta(cache_key, result)
    return result

async def fetch_official_catalog(title: str) -> dict:
    clean = normalize_title_key(title)
    seasons_map, franchise_movies = {}, []
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(f"https://api.tvmaze.com/singlesearch/shows?q={quote_plus(clean)}&embed=episodes", timeout=5) as r:
                if r.status == 200:
                    for ep in (await r.json()).get("_embedded", {}).get("episodes", []):
                        if ep.get("season") and ep.get("number"): seasons_map.setdefault(int(ep["season"]), []).append(int(ep["number"]))
        except Exception: pass
        if TMDB_API_KEY and not franchise_movies:
            async with TMDB_SEMAPHORE:
                try:
                    async with session.get(f"https://api.themoviedb.org/3/search/collection?api_key={TMDB_API_KEY}&language=en-US&query={quote_plus(clean)}", timeout=4) as cr:
                        if cr.status == 200:
                            c_res = (await cr.json()).get("results") or []
                            if c_res:
                                async with session.get(f"https://api.themoviedb.org/3/collection/{c_res[0]['id']}?api_key={TMDB_API_KEY}&language=en-US", timeout=4) as dr:
                                    if dr.status == 200: franchise_movies = [p["title"] for p in (await dr.json()).get("parts") or [] if p.get("title")]
                except Exception: pass
    return {"seasons": seasons_map, "franchise_movies": franchise_movies[:12]}

# ============================================================================
# 5. CAPTION BUILDER, GREEN BUTTONS & 1-BOT-PER-SERIES INDEX CARDS
# ============================================================================
def strip_subtitle_sections(caption: str) -> str:
    if not caption: return ""
    cleaned = []
    for line in caption.split("💬")[0].splitlines():
        if re.match(r"^(?:📝|🔤|🍿|╰)?\s*(?:subtitles?|subs?|esub|mmsub|join:)\b", line.strip().lower()): break
        cleaned.append(line)
    return "\n".join(cleaned)

def format_size_human(size_bytes: int) -> str:
    if not size_bytes: return ""
    mb = size_bytes / (1024 * 1024)
    return f"{mb / 1024:.2f} GB" if mb >= 1024 else f"{mb:.1f} MB"

def extract_real_filename(filename="", caption=""):
    cap = str(caption or "")
    m = re.search(r"File\s*Name\s*:\s*\r?\n?([^\r\n]+)", cap, re.I)
    fn = m.group(1).strip() if (m and len(m.group(1).strip()) >= 4) else str(filename or "Media.mkv").strip()
    return strip_uploader_and_junk(fn)

def extract_tech_specs(filename="", caption="", file_size_bytes=0, meta=None):
    meta = meta or {}
    real_fn = extract_real_filename(filename, caption)
    audio_safe = strip_subtitle_sections(caption or "")
    full = f"{real_fn}\n{caption or ''}"
    qual = extract_resolution_tag(full, ACTIVE_RES_TAG or "")
    source = next((lbl for pat, lbl in [(r"\b(?:bluray|bdrip|brrip|bd)\b", "BluRay"), (r"\bweb-?dl\b", "WEB-DL"), (r"\bwebrip\b", "WEBRip"), (r"\bhdrip\b", "HDRip"), (r"\bamzn\b", "AMZN"), (r"\bnf|netflix\b", "NF")] if re.search(pat, full, re.I)), "")
    codec = "HEVC x265" if re.search(r"\b(x265|h\.?265|hevc)\b", full, re.I) else ("AV1/VP9" if re.search(r"\b(av1|vp9)\b", full, re.I) else "x264")
    if re.search(r"\b10\s*-?bit\b", full, re.I) and "10-Bit" not in codec: codec += " 10-Bit"
    aud_codec = "Dolby Atmos 5.1" if re.search(r"\batmos\b", full, re.I) else ("DDP 5.1 (6CH)" if re.search(r"\b6ch\b|\bddp\s*5\.1\b|\baac\s*5[\.\s]1\b|\b5[\.\s]1\b", full, re.I) else "AAC 2.0")
    dur_m = re.search(r"Duration\s*:\s*([^\r\n]+)", full, re.I) or re.search(r"⏳\s*(\d{1,2}:\d{2}(?::\d{2})?)", full)
    speaker_m = re.search(r"🔊\s*([^\r\n💬╰]+)", audio_safe, re.DOTALL)
    aud_txt = f"{real_fn}\n{speaker_m.group(1) if speaker_m else ''}"
    langs = [n for p, n in [(r"\b(?:hindi|hin)\b", "Hindi"), (r"\b(?:japanese|jap|jpn)\b", "Japanese"), (r"\b(?:english|eng)\b", "English"), (r"\b(?:korean|kor)\b", "Korean"), (r"\b(?:tamil|tam)\b", "Tamil"), (r"\b(?:telugu|tel)\b", "Telugu"), (r"\b(?:malayalam|mal)\b", "Malayalam"), (r"\b(?:kannada|kan)\b", "Kannada"), (r"\b(?:turkish|tur)\b", "Turkish"), (r"\b(?:amharic|amh|ትርጉም)\b", "Amharic")] if re.search(p, aud_txt, re.I)]
    if not langs: langs.append(ORIG_LANG_MAP.get((meta.get("language") or "").lower(), "English"))
    tier = extract_audio_tier(aud_txt, len(langs))
    mode = f"Multi Audio / Dubbed ({', '.join(langs[:5])})" if tier == 3 else (f"Dual Audio ({' + '.join(langs)})" if tier == 2 else f"{langs[0]} ({aud_codec})")
    return {"real_filename": real_fn, "quality": qual or "HD", "raw_quality": qual, "source": source, "codec": codec, "audio_mode": mode, "audio_tier": tier, "size_str": format_size_human(file_size_bytes), "duration": dur_m.group(1).strip() if dur_m else "", "for_tv": bool("x264" in codec), "audio_lines": [f"* {aud_codec} — {l}" for l in langs]}

def build_final_caption(filename, caption, meta=None, file_size_bytes=0, ep_tag="MOVIE"):
    meta = meta or {}
    sp = extract_tech_specs(filename, caption, file_size_bytes, meta)
    dur = sp["duration"] or meta.get("runtime", "")
    pub_title = meta.get("public_title") or normalize_title_key(filename).title()
    pub_year = meta.get("year") or extract_year_from_text(filename)
    year_str = f" ({pub_year})" if pub_year and str(pub_year) not in pub_title else ""
    ep_str = f" - {ep_tag}" if ep_tag and ep_tag != "MOVIE" else ""
    dub_badge = " [Multi-Audio]" if sp["audio_tier"] == 3 else (" [Dual-Audio]" if sp["audio_tier"] == 2 else "")
    spec_tag = " ".join(p for p in [sp["raw_quality"] or sp["quality"], sp["source"], sp["codec"]] if p)
    official_fn = f"{pub_title}{year_str}{ep_str}{dub_badge} [{spec_tag}].mkv"
    orig_lang = ORIG_LANG_MAP.get((meta.get("language") or "").lower(), "")

    lines = [f"🎬 <b>{pub_title}{year_str}{ep_str}</b>"]
    if meta.get("genres"): lines.append(f"🎭 <b>Genre:</b> {meta['genres']}")
    if meta.get("rating"): lines.append(f"⭐ <b>Rating:</b> {meta['rating']}")
    if orig_lang: lines.append(f"🗣 <b>Language:</b> {orig_lang}")
    lines.extend(["", "<b>File Name:</b>", f"<code>{official_fn}</code>", ""])
    if dur: lines.append(f"<b>Duration:</b> {dur}")
    lines.append(f"<b>Specs:</b> {' • '.join(p for p in [sp['raw_quality'] or sp['quality'], sp['source'], sp['codec'], sp['size_str']] if p)}")
    if sp["audio_mode"]: lines.append(f"<b>Audio Track:</b> {sp['audio_mode']}")
    lines.append("")
    if sp["for_tv"]: lines.append("✅ Can be played on TV")
    lines.append("💬 Subtitles: English")
    if sp["audio_lines"]: lines.extend(["", "<b>Audio List:</b>"] + sp["audio_lines"][:8])
    return "\n".join(lines)

def detect_category(filename, caption, meta):
    meta = meta or {}
    g_low, lang, fn_low = (meta.get("genres") or "").lower(), (meta.get("language") or "").lower(), (filename or "").lower()
    yr = meta.get("year") or extract_year_from_text(filename)
    ch_map = load_all_channels_from_db()
    if re.search(r"\b(anime|demon slayer|solo leveling|jujutsu|naruto|one piece|bleach|attack on titan|kimetsu|blue lock|tokyo ghoul)\b", f"{fn_low} {meta.get('public_title', '').lower()}") or ("animation" in g_low and lang == "ja"): return "anime"
    if lang == "zh" and "chinese_donghua" in ch_map: return "chinese_donghua"
    if "animation" in g_low: return "animation"
    if meta.get("is_series") or re.search(r"\b(S\d{1,2}\s*E\d{1,3}|Season\s*\d+|Episode\s*\d+|EP\.?\s*\d+)\b", fn_low, re.I): return "series"
    if lang == "am" or re.search(r"[\u1200-\u137F]+|amharic|ትርጉም", fn_low): return "amharic"
    if lang in ("ta", "te", "ml", "kn") and "south_indian" in ch_map: return "south_indian"
    if lang in ("es", "fr", "de", "it") and "european" in ch_map: return "european"
    if yr and int(yr) < 2000 and "classic_90s" in ch_map: return "classic_90s"
    for g_kw, ch_k in [("documentary", "documentary"), ("war", "war_history"), ("history", "war_history"), ("family", "family"), ("sci-fi", "scifi"), ("science fiction", "scifi"), ("fantasy", "fantasy"), ("horror", "horror"), ("mystery", "mystery"), ("thriller", "thriller"), ("crime", "crime"), ("adventure", "adventure"), ("action", "action"), ("comedy", "comedy"), ("romance", "romance"), ("drama", "romance")]:
        if g_kw in g_low and ch_k in ch_map: return ch_k
    if lang in INDIAN_LANG_CODES: return "hindi"
    if lang == "ko": return "korean"
    if lang == "tr": return "turkish"
    return "english"

async def publish_file_with_green_buttons(dest_channel: int, media, final_caption: str, is_series: bool = False):
    sent_msg = await client.send_file(dest_channel, file=media, caption=final_caption, buttons=INLINE_BUTTONS, parse_mode="HTML")
    token = WEBSITE_BOT_TOKEN or pick_bot_for_role("series" if is_series else "movies").get("token")
    if not token or not sent_msg: return sent_msg
    try:
        async with aiohttp.ClientSession() as session:
            await session.post(f"https://api.telegram.org/bot{token}/editMessageReplyMarkup", data={"chat_id": dest_channel, "message_id": sent_msg.id, "reply_markup": json.dumps(GREEN_BOT_API_MARKUP)}, timeout=8)
    except Exception: pass
    return sent_msg

async def update_series_index_card(meta: dict, ep_tag: str, force_resend: bool = False):
    """
    Series Index Channel rules:
    1. Inline buttons display ONLY the Season name (NO quality tags on the index channel!).
    2. ONE delivery bot is randomly/fairly assigned per series (stored in series_bot_assignments) —
       NEVER show both Bot 1 and Bot 2 on the same series card!
    3. Available qualities are shown ONLY inside the assigned sending bot.
    """
    if not BOT_POOL or not ep_tag or ep_tag == "MOVIE": return
    index_ch = SERIES_INDEX_CHANNEL or load_all_channels_from_db().get("series_index", 0)
    if not index_ch or index_ch == DEFAULT_CHANNELS["other"]: return
    pub_title = meta.get("public_title") or "Series"
    clean_t, slug = normalize_title_key(pub_title), make_slug_key(pub_title)
    s_m = re.match(r"^(S\d{2})", ep_tag.upper())
    season_code = s_m.group(1) if s_m else "S01"

    assigned_bot = assign_bot_for_series(slug)
    if not assigned_bot or not assigned_bot.get("username"):
        return

    conn = sqlite3.connect("storage_index.db")
    row = conn.execute("SELECT index_message_id, seasons_json FROM series_index_cards WHERE slug_key=?", (slug,)).fetchone()
    existing_msg_id = row[0] if row else 0
    seasons_set = set(json.loads(row[1])) if row else set()
    for r_ep in conn.execute("SELECT DISTINCT substr(ep_tag, 1, 3) FROM indexed_files_v4 WHERE slug_key=? AND ep_tag LIKE 'S%' AND message_id > 0", (slug,)).fetchall():
        if r_ep[0]: seasons_set.add(r_ep[0].upper())
    seasons_set.add(season_code)
    sorted_seasons = sorted(list(seasons_set))

    # Build clean 1-bot-per-series season buttons (2 seasons per row if many, never duplicate bots)
    season_buttons = []
    for s_code in sorted_seasons:
        s_num = int(s_code[1:]) if s_code[1:].isdigit() else 1
        season_buttons.append({
            "text": f"📺 Season {s_num:02d} ↗",
            "url": f"https://t.me/{assigned_bot['username']}?start=season_{slug}_{s_code}",
            "style": "primary"
        })
    season_rows = [season_buttons[i:i + 2] for i in range(0, len(season_buttons), 2)]
    season_rows.append(GREEN_BRAND_ROW)
    markup = {"inline_keyboard": season_rows}

    yr_str = f" ({meta['year']})" if meta.get("year") else ""
    card_text = (
        f"📺 <b>{pub_title}{yr_str}</b>\n"
        f"🎭 <b>Genre:</b> {meta.get('genres') or 'Series'} • ⭐ <b>{meta.get('rating') or 'HD'}</b>\n"
        f"📦 <b>Seasons:</b> <code>{', '.join(sorted_seasons)}</code>\n\n"
        f"👇 <i>Tap a Season below to see the available qualities inside the bot!</i>"
    )

    # Always post/edit using BOT_POOL[0] (or assigned_bot if BOT_POOL[0] fails)
    token = BOT_POOL[0]["token"]
    try:
        if existing_msg_id and force_resend:
            try: await client.delete_messages(index_ch, [existing_msg_id])
            except Exception: pass
            existing_msg_id = 0
        async with aiohttp.ClientSession() as session:
            if existing_msg_id:
                async with session.post(f"https://api.telegram.org/bot{token}/editMessageText", data={"chat_id": index_ch, "message_id": existing_msg_id, "text": card_text, "parse_mode": "HTML", "reply_markup": json.dumps(markup)}, timeout=8) as r:
                    rd = await r.json()
                    if rd.get("ok") or "not modified" in (rd.get("description") or "").lower():
                        conn.execute("INSERT OR REPLACE INTO series_index_cards VALUES (?, ?, ?, ?, ?, ?)", (slug, clean_t, pub_title, index_ch, existing_msg_id, json.dumps(sorted_seasons)))
                        conn.commit(); conn.close(); return
            async with session.post(f"https://api.telegram.org/bot{token}/sendMessage", data={"chat_id": index_ch, "text": card_text, "parse_mode": "HTML", "reply_markup": json.dumps(markup)}, timeout=8) as r:
                d = await r.json()
                if d.get("ok"):
                    conn.execute("INSERT OR REPLACE INTO series_index_cards VALUES (?, ?, ?, ?, ?, ?)", (slug, clean_t, pub_title, index_ch, d["result"]["message_id"], json.dumps(sorted_seasons)))
                    conn.commit()
    except Exception: pass
    finally: conn.close()

async def rebuild_series_index_channel() -> int:
    await sync_created_channels_from_dialogs()
    ch_map = load_all_channels_from_db()
    index_ch = SERIES_INDEX_CHANNEL or ch_map.get("series_index", 0)
    if not index_ch or index_ch == DEFAULT_CHANNELS["other"]: return 0
    old_ids = [m.id async for m in client.iter_messages(index_ch, limit=500)]
    for i in range(0, len(old_ids), 100):
        try: await client.delete_messages(index_ch, old_ids[i:i+100]); await asyncio.sleep(0.4)
        except Exception: pass
    conn = sqlite3.connect("storage_index.db")
    conn.execute("DELETE FROM series_index_cards")
    conn.execute("DELETE FROM series_bot_assignments")
    conn.commit(); conn.close()
    series_map = {}
    for src_key in ("series", "anime"):
        cid = ch_map.get(src_key, DEFAULT_CHANNELS[src_key])
        async for m in client.iter_messages(cid, limit=300):
            if not (m.video or m.document): continue
            fn = (m.file.name if m.file else "") or ""
            txt = f"{fn}\n{m.text or ''}"
            ep_tag = extract_season_ep_tag(txt, "S01")
            if ep_tag == "MOVIE": continue
            real_fn = extract_real_filename(fn, m.text or "")
            clean_t = normalize_title_key(real_fn)
            if clean_t == "unknown": continue
            res_tag = extract_resolution_tag(txt, "")
            aud_tier = extract_audio_tier(txt)
            v_key = extract_movie_variant_key(txt, res_tag, aud_tier)
            record_indexed_file(cid, m.id, clean_t, ep_tag, res_tag or "STD", v_key, aud_tier, real_fn)
            series_map.setdefault(make_slug_key(clean_t), (clean_t, set()))[1].add(ep_tag)
    sent_cards = 0
    for _, (clean_t, ep_tags) in series_map.items():
        await update_series_index_card(await fetch_meta(clean_t), sorted(list(ep_tags))[0], force_resend=True)
        sent_cards += 1; await asyncio.sleep(1.2)
    return sent_cards

# ============================================================================
# 6. DELIVERY BOTS: REAL-ONLY DYNAMIC QUALITIES + 10-MIN AUTO-DELETE
# ============================================================================
async def _bot_api_post(session: aiohttp.ClientSession, token: str, method: str, data: dict) -> dict:
    try:
        async with session.post(f"https://api.telegram.org/bot{token}/{method}", data=data, timeout=12) as r:
            return await r.json()
    except Exception:
        return {}

async def poll_single_delivery_bot(bot_obj: dict):
    """
    Delivery Bot Engine:
    - Shows ONLY confirmed available qualities from indexed_files_v4 (NEVER invents 360p/480p/720p/1080p!).
    - Shows clear notice when 0 files exist instead of fake quality buttons.
    - Verifies actual file delivery and auto-deletes delivered files + warning after AUTO_DELETE_SECONDS (10 min).
    """
    token, bot_username, offset = bot_obj["token"], bot_obj.get("username", ""), 0
    del_mins = max(1, round(AUTO_DELETE_SECONDS / 60))
    async with aiohttp.ClientSession() as session:
        try: await session.get(f"https://api.telegram.org/bot{token}/deleteWebhook?drop_pending_updates=false", timeout=8)
        except Exception: pass
        while True:
            try:
                async with session.get(f"https://api.telegram.org/bot{token}/getUpdates?offset={offset}&timeout=20", timeout=25) as resp:
                    if resp.status != 200: await asyncio.sleep(4); continue
                    for upd in ((await resp.json()).get("result") or []):
                        offset = upd["update_id"] + 1
                        cb = upd.get("callback_query")
                        if cb:
                            chat_id = ((cb.get("message") or {}).get("chat") or {}).get("id")
                            src_menu_id = (cb.get("message") or {}).get("message_id")
                            cb_data = (cb.get("data") or "").strip()
                            if not chat_id:
                                continue

                            slug, s_code, variant_filter, label = None, None, None, ""
                            # New hashed token format: dlq_<12-hex>
                            m_tok = re.fullmatch(r"dlq_([a-f0-9]{12})", cb_data)
                            m_all = re.fullmatch(r"dlall_([a-z0-9]+)_(S\d{2})", cb_data, re.I)
                            m_leg = re.fullmatch(r"dlq_([a-z0-9]+)_(S\d{2})_([A-Z0-9_]+)", cb_data, re.I)

                            if m_tok:
                                rec = lookup_delivery_cb_token(m_tok.group(1))
                                if rec:
                                    slug, s_code, variant_filter, label = rec
                            elif m_all:
                                slug, s_code, variant_filter, label = m_all.group(1).lower(), m_all.group(2).upper(), "ALL", "All Available Qualities"
                            elif m_leg:
                                slug, s_code, variant_filter = m_leg.group(1).lower(), m_leg.group(2).upper(), m_leg.group(3).upper()
                                label = "All Available Qualities" if variant_filter == "ALL" else format_variant_key_human(variant_filter)

                            if not slug or not s_code:
                                await _bot_api_post(session, token, "answerCallbackQuery", {"callback_query_id": cb.get("id"), "text": "⚠️ This menu expired. Please open the Season link again.", "show_alert": True})
                                continue

                            rows = get_season_messages_for_slug(slug, s_code, variant_filter=variant_filter)
                            if not rows:
                                await _bot_api_post(session, token, "answerCallbackQuery", {"callback_query_id": cb.get("id"), "text": "⚠️ No verified files found for this quality.", "show_alert": True})
                                continue

                            await _bot_api_post(session, token, "answerCallbackQuery", {"callback_query_id": cb.get("id"), "text": f"📥 Sending {len(rows)} file(s) ({label})..."})

                            # Delete selector menu right away to keep user chat tidy (or schedule)
                            if src_menu_id:
                                schedule_bot_auto_delete(bot_username, chat_id, src_menu_id, delay_seconds=AUTO_DELETE_SECONDS)

                            hdr = await _bot_api_post(session, token, "sendMessage", {
                                "chat_id": chat_id,
                                "text": f"📺 <b>Delivering {len(rows)} episode(s) — Season {s_code[1:]} ({label})...</b>",
                                "parse_mode": "HTML"
                            })
                            if hdr.get("ok"):
                                schedule_bot_auto_delete(bot_username, chat_id, hdr["result"]["message_id"], delay_seconds=AUTO_DELETE_SECONDS)

                            delivered_ids = []
                            for src_ch, src_mid, _, _, _ in rows:
                                cp = await _bot_api_post(session, token, "copyMessage", {
                                    "chat_id": chat_id,
                                    "from_chat_id": src_ch,
                                    "message_id": src_mid,
                                    "reply_markup": json.dumps(GREEN_BOT_API_MARKUP)
                                })
                                if cp.get("ok") and (cp.get("result") or {}).get("message_id"):
                                    new_mid = cp["result"]["message_id"]
                                    delivered_ids.append(new_mid)
                                    schedule_bot_auto_delete(bot_username, chat_id, new_mid, delay_seconds=AUTO_DELETE_SECONDS)
                                await asyncio.sleep(0.45)

                            if delivered_ids:
                                warn = await _bot_api_post(session, token, "sendMessage", {
                                    "chat_id": chat_id,
                                    "text": (
                                        f"⏳ <b>Auto-Delete Warning ({del_mins} Minutes)</b>\n\n"
                                        f"✅ Delivered <b>{len(delivered_ids)}</b> verified file(s).\n"
                                        f"⚠️ <b>Please forward these files to your Saved Messages or another chat right now!</b>\n"
                                        f"🗑️ All files above will be <b>automatically deleted in {del_mins} minutes</b>."
                                    ),
                                    "parse_mode": "HTML"
                                })
                                if warn.get("ok"):
                                    schedule_bot_auto_delete(bot_username, chat_id, warn["result"]["message_id"], delay_seconds=AUTO_DELETE_SECONDS)
                            else:
                                fail_m = await _bot_api_post(session, token, "sendMessage", {
                                    "chat_id": chat_id,
                                    "text": "⚠️ Could not deliver the files from storage right now. Please notify an admin.",
                                    "parse_mode": "HTML"
                                })
                                if fail_m.get("ok"):
                                    schedule_bot_auto_delete(bot_username, chat_id, fail_m["result"]["message_id"], delay_seconds=120)
                            continue

                        msg = upd.get("message") or {}
                        text, chat_id = (msg.get("text") or "").strip(), (msg.get("chat") or {}).get("id")
                        if not chat_id or not text.startswith("/start"):
                            continue

                        m = re.match(r"^/start\s+season_([a-z0-9]+)_(S\d{2})", text, re.I)
                        if not m:
                            info = await _bot_api_post(session, token, "sendMessage", {
                                "chat_id": chat_id,
                                "text": "🎬 Tap any Season button in our Series Index Channel to see the real available qualities!",
                                "parse_mode": "HTML"
                            })
                            if info.get("ok"):
                                schedule_bot_auto_delete(bot_username, chat_id, info["result"]["message_id"], delay_seconds=AUTO_DELETE_SECONDS)
                            continue

                        slug, s_code = m.group(1).lower(), m.group(2).upper()
                        s_num = int(s_code[1:]) if s_code[1:].isdigit() else 1
                        variants = get_available_season_variants(slug, s_code)
                        all_rows = get_season_messages_for_slug(slug, s_code, variant_filter="ALL")

                        if not variants or not all_rows:
                            empty_m = await _bot_api_post(session, token, "sendMessage", {
                                "chat_id": chat_id,
                                "text": f"⚠️ <b>Season {s_num:02d}</b> has no confirmed files available yet.\n<i>No quality options exist for this season right now. Please check back later!</i>",
                                "parse_mode": "HTML"
                            })
                            if empty_m.get("ok"):
                                schedule_bot_auto_delete(bot_username, chat_id, empty_m["result"]["message_id"], delay_seconds=AUTO_DELETE_SECONDS)
                            continue

                        # Build ONLY confirmed quality buttons — NEVER invent missing qualities!
                        q_flat = []
                        for v in variants:
                            tok = register_delivery_cb_token(slug, s_code, v["variant_key"], v["label"])
                            ep_suffix = f" ({v['ep_count']} Eps)" if v["ep_count"] > 1 else " (1 Ep)"
                            q_flat.append({
                                "text": f"✅ {v['label']}{ep_suffix}",
                                "callback_data": f"dlq_{tok}",
                                "style": "primary"
                            })

                        q_btns = [q_flat[i:i + 2] for i in range(0, len(q_flat), 2)]
                        if len(variants) > 1:
                            q_btns.append([{
                                "text": f"📦 Send All ({len(all_rows)} Files)",
                                "callback_data": f"dlall_{slug}_{s_code}",
                                "style": "success"
                            }])

                        menu_res = await _bot_api_post(session, token, "sendMessage", {
                            "chat_id": chat_id,
                            "text": (
                                f"📺 <b>Season {s_num:02d} — Available Qualities</b>\n"
                                f"👇 <i>Choose from the confirmed qualities below (files auto-delete after {del_mins} min):</i>"
                            ),
                            "parse_mode": "HTML",
                            "reply_markup": json.dumps({"inline_keyboard": q_btns})
                        })
                        if menu_res.get("ok"):
                            schedule_bot_auto_delete(bot_username, chat_id, menu_res["result"]["message_id"], delay_seconds=AUTO_DELETE_SECONDS)
            except Exception:
                await asyncio.sleep(4)

async def init_all_delivery_bots():
    global BOT_POOL
    roles = ["series", "movies", "backup"]
    async with aiohttp.ClientSession() as session:
        for idx, tok in enumerate(RAW_BOT_TOKENS):
            try:
                async with session.get(f"https://api.telegram.org/bot{tok}/getMe", timeout=8) as r:
                    d = await r.json()
                    if d.get("ok"):
                        b_obj = {"token": tok, "username": d["result"].get("username", ""), "role": roles[idx] if idx < 3 else "backup"}
                        BOT_POOL.append(b_obj)
                        asyncio.create_task(poll_single_delivery_bot(b_obj))
            except Exception: pass
    for cid in set(load_all_channels_from_db().values()):
        await promote_all_bots_in_channel(cid)

# ============================================================================
# 7. .SYNCBOT, .SYNCTURSO, .DEDUP & STORAGE MAINTENANCE
# ============================================================================
async def deduplicate_storage_channels(target_filter: str = None) -> dict:
    await sync_created_channels_from_dialogs()
    ch_map = load_all_channels_from_db()
    index_ch = SERIES_INDEX_CHANNEL or ch_map.get("series_index", 0)
    if target_filter and target_filter.lower() not in ("all", "*"):
        target_cids = list(dict.fromkeys([m[1] for m in await resolve_account_channel_target(target_filter)]))
    else:
        target_cids = list(dict.fromkeys([cid for cid in ch_map.values() if cid and cid != index_ch]))

    seen_signatures = {}
    deleted_pairs, scanned = 0, 0
    for cid in target_cids:
        try:
            async for m in client.iter_messages(cid, limit=400):
                if not (m.video or m.document): continue
                sz = (m.file.size if m.file else 0) or 0
                if sz < (1 * 1024 * 1024): continue
                scanned += 1
                fn = (m.file.name if m.file else "") or ""
                txt = f"{fn}\n{m.text or ''}"
                real_fn = extract_real_filename(fn, m.text or "")
                t_key = normalize_title_key(real_fn)
                if t_key == "unknown": continue
                ep_tag = extract_season_ep_tag(txt, "S01")
                res_tag = extract_resolution_tag(txt, "")
                aud_tier = extract_audio_tier(txt)
                v_key = extract_movie_variant_key(txt, res_tag, aud_tier)

                sig_size = f"SZ:{t_key}:{ep_tag}:{sz}"
                sig_var = f"VR:{t_key}:{ep_tag}:{v_key}"
                dup_found = seen_signatures.get(sig_size) or seen_signatures.get(sig_var)
                if dup_found:
                    prev_cid, prev_mid, prev_tier = dup_found
                    if aud_tier > prev_tier:
                        try: await client.delete_messages(prev_cid, [prev_mid]); deleted_pairs += 1
                        except Exception: pass
                        seen_signatures[sig_size] = seen_signatures[sig_var] = (cid, m.id, aud_tier)
                    else:
                        try: await client.delete_messages(cid, [m.id]); deleted_pairs += 1
                        except Exception: pass
                    await asyncio.sleep(0.35)
                else:
                    seen_signatures[sig_size] = seen_signatures[sig_var] = (cid, m.id, aud_tier)
        except Exception: pass
    return {"scanned": scanned, "deleted": deleted_pairs, "channels": len(target_cids)}

def _turso_arg(v):
    if v is None: return {"type": "null"}
    if isinstance(v, bool): return {"type": "integer", "value": "1" if v else "0"}
    if isinstance(v, int): return {"type": "integer", "value": str(v)}
    if isinstance(v, float): return {"type": "float", "value": v}
    return {"type": "text", "value": str(v)}

async def send_worker_bulk_batch(session: aiohttp.ClientSession, items: list, finalize: bool = False) -> bool:
    if not WEBHOOK_SECRET: return False
    base = (WEB_API_URL or "https://thebackroom.lol").rstrip("/")
    try:
        async with session.post(
            f"{base}/api/v1/admin/bulk-sync",
            headers={"Content-Type": "application/json", "X-Sync-Secret": WEBHOOK_SECRET, "X-Requested-With": "XMLHttpRequest"},
            json={"items": items, "finalize": finalize},
            timeout=30
        ) as r:
            if r.status != 200:
                print(f"⚠️ Worker bulk-sync HTTP {r.status}")
                return False
            d = await r.json()
            return bool(d and d.get("success"))
    except Exception as e:
        print(f"⚠️ Worker bulk-sync error: {redact_secrets(e)}")
        return False

async def turso_pipeline_batch(session: aiohttp.ClientSession, stmts: list) -> bool:
    if not stmts or not TURSO_DATABASE_URL or not TURSO_AUTH_TOKEN: return False
    base = re.sub(r"^(?:libsql|turso)://", "https://", TURSO_DATABASE_URL, flags=re.I).rstrip("/")
    reqs = [{"type": "execute", "stmt": {"sql": sql, "args": [_turso_arg(a) for a in args]}} for sql, args in stmts]
    reqs.append({"type": "close"})
    try:
        async with session.post(f"{base}/v2/pipeline", headers={"Authorization": f"Bearer {TURSO_AUTH_TOKEN}", "Content-Type": "application/json"}, json={"requests": reqs}, timeout=25) as r:
            if r.status != 200: return False
            data = await r.json()
            errs = [x.get("error", {}).get("message") for x in (data.get("results") or []) if x.get("type") == "error"]
            return not bool(errs)
    except Exception as e:
        print(f"⚠️ Turso request error: {redact_secrets(e)}")
        return False

def _phonetic_key_py(s: str) -> str:
    base = re.sub(r"^the\s+", "", normalize_title_key(s))
    base = base.replace("ph", "f").replace("q", "k")
    base = re.sub(r"[aeiouh]", "", base)
    base = re.sub(r"(.)\1+", r"\1", base)
    return re.sub(r"[^a-z0-9]", "", base)

async def fetch_tmdb_full_for_turso(session: aiohttp.ClientSession, clean_t: str, year: int = None, is_ep: bool = False) -> dict:
    ck = f"turso_tmdb:{clean_t}:{year or 'any'}:{'tv' if is_ep else 'mv'}"
    cached = get_db_cached_meta(ck)
    if cached: return cached
    out = {"title": clean_t.title(), "year": year, "genre": None, "plot": None, "poster_url": None, "backdrop_url": None, "tmdb_rating": None, "tmdb_votes": None, "tmdb_id": None, "is_series": is_ep, "lang": "English", "country": "—"}
    if TMDB_API_KEY and clean_t != "unknown":
        try:
            async with session.get(f"https://api.themoviedb.org/3/search/multi?api_key={TMDB_API_KEY}&language=en-US&query={quote_plus(clean_t)}", timeout=6) as r:
                if r.status == 200:
                    results = [x for x in ((await r.json()).get("results") or []) if x.get("media_type") in ("movie", "tv")]
                    hit = None
                    for it in results:
                        if is_ep and it.get("media_type") != "tv": continue
                        rel = it.get("release_date") or it.get("first_air_date") or ""
                        iy = int(rel[:4]) if len(rel) >= 4 and rel[:4].isdigit() else None
                        if year and iy and abs(year - iy) > 1: continue
                        hit = it; break
                    if not hit and results: hit = results[0]
                    if hit:
                        rel = hit.get("release_date") or hit.get("first_air_date") or ""
                        out["tmdb_id"] = hit.get("id")
                        out["title"] = hit.get("title") or hit.get("name") or out["title"]
                        out["year"] = int(rel[:4]) if len(rel) >= 4 and rel[:4].isdigit() else year
                        out["plot"] = hit.get("overview") or None
                        out["is_series"] = (hit.get("media_type") == "tv") or is_ep
                        if hit.get("poster_path"): out["poster_url"] = f"https://image.tmdb.org/t/p/w500{hit['poster_path']}"
                        if hit.get("backdrop_path"): out["backdrop_url"] = f"https://image.tmdb.org/t/p/w1280{hit['backdrop_path']}"
                        if hit.get("vote_average") and (hit.get("vote_count") or 0) > 0:
                            out["tmdb_rating"] = f"{float(hit['vote_average']):.1f}"
                            out["tmdb_votes"] = str(int(hit["vote_count"]))
                        gnames = [TMDB_GENRE_MAP[g] for g in (hit.get("genre_ids") or []) if g in TMDB_GENRE_MAP]
                        if gnames: out["genre"] = ", ".join(gnames)
                        ol = (hit.get("original_language") or "").lower()
                        if ol in ORIG_LANG_MAP: out["lang"] = ORIG_LANG_MAP[ol]
            await asyncio.sleep(0.06)
        except Exception: pass
    save_db_cached_meta(ck, out)
    return out

async def bulk_sync_channels_to_turso(target_filter: str = "all", limit_per_channel: int = None) -> dict:
    global SYNCTURSO_RUNNING, SYNCTURSO_STOP
    if SYNCTURSO_RUNNING: return {"ok": False, "msg": "Already running! Send .syncturso stop to halt."}
    use_worker = bool(WEBHOOK_SECRET)
    if not use_worker and (not TURSO_DATABASE_URL or not TURSO_AUTH_TOKEN):
        return {"ok": False, "msg": "Set TELEGRAM_WEBHOOK_SECRET or TURSO_DATABASE_URL + TURSO_AUTH_TOKEN in Render env!"}

    SYNCTURSO_RUNNING, SYNCTURSO_STOP = True, False
    indexed_files, unique_titles, batches_sent, batch_errors = 0, set(), 0, 0
    try:
        await sync_created_channels_from_dialogs()
        ch_map = load_all_channels_from_db()
        index_ch = SERIES_INDEX_CHANNEL or ch_map.get("series_index", 0)
        verify_ch = int(os.environ.get("VERIFY_CHANNEL_ID", "0") or "0")
        if target_filter and target_filter.lower() not in ("all", "*"):
            target_cids = list(dict.fromkeys([m[1] for m in await resolve_account_channel_target(target_filter)]))
        else:
            target_cids = list(dict.fromkeys([cid for cid in ch_map.values() if cid and cid != index_ch and cid != verify_ch]))
        if not target_cids: return {"ok": False, "msg": "No storage channels found."}

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        now_ep = int(datetime.now(timezone.utc).timestamp())
        sql_batch, worker_batch = [], []

        async with aiohttp.ClientSession() as session:
            for cid in target_cids:
                if SYNCTURSO_STOP: break
                try:
                    async for m in client.iter_messages(cid, limit=limit_per_channel):
                        if SYNCTURSO_STOP: break
                        if not (m.video or m.document): continue
                        fn = (m.file.name if m.file else "") or ""
                        mime = (m.file.mime_type if m.file else "") or "video/mp4"
                        sz = (m.file.size if m.file else 0) or 0
                        if mime.startswith(("image/", "audio/")) or fn.lower().endswith((".srt", ".sub", ".ass", ".txt", ".jpg", ".png", ".webp")): continue
                        if not m.video and sz < (1 * 1024 * 1024): continue

                        txt = f"{fn}\n{m.text or ''}"
                        real_fn = extract_real_filename(fn, m.text or "")
                        clean_t = normalize_title_key(real_fn)
                        if clean_t == "unknown": continue

                        ep_tag = extract_season_ep_tag(txt, "S01")
                        is_ep = ep_tag != "MOVIE"
                        res_tag = extract_resolution_tag(txt, "HD")
                        yr = extract_year_from_text(txt)
                        s_num, e_num = None, None
                        if is_ep:
                            sm = re.match(r"S(\d+)E(\d+)", ep_tag)
                            if sm: s_num, e_num = int(sm.group(1)), int(sm.group(2))
                            qual_label = f"SEASON {s_num or 1} · EP {e_num or 1} ({res_tag})"
                        else:
                            qual_label = res_tag

                        meta = await fetch_tmdb_full_for_turso(session, clean_t, yr, is_ep)
                        pub_title = meta["title"]
                        norm_pub = normalize_title_key(pub_title)
                        pk = _phonetic_key_py(pub_title)
                        final_yr = meta["year"] or yr
                        poster = meta["poster_url"] or f"/api/v1/poster-svg?title={quote_plus(pub_title)}&year={final_yr or ''}"
                        raw_meta = json.dumps({
                            "v106": True, "v107": True, "updatedAtEpoch": now_ep, "last_enriched_at": now_iso,
                            "tmdbId": meta["tmdb_id"], "Type": "series" if meta["is_series"] else "movie",
                            "tmdbRating": meta["tmdb_rating"], "tmdbVotes": meta["tmdb_votes"],
                            "backdropUrl": meta["backdrop_url"] or poster, "Language": meta["lang"],
                            "originalLanguage": meta["lang"], "Country": meta["country"],
                            "sourcesAttribution": ["TMDB"] if meta["tmdb_id"] else ["Catalog"]
                        })
                        copy_uid = f"copy_{cid}_{m.id}"
                        unique_titles.add((norm_pub, final_yr))

                        if use_worker:
                            worker_batch.append({
                                "pub_title": pub_title, "norm_pub": norm_pub, "pk": pk,
                                "final_yr": final_yr, "genre": meta["genre"], "plot": meta["plot"],
                                "tmdb_rating": meta["tmdb_rating"], "poster": poster,
                                "content_type": "series" if meta["is_series"] else "movie",
                                "source": "TMDB" if meta["tmdb_id"] else "Catalog",
                                "now_iso": now_iso, "raw_meta": raw_meta,
                                "copy_uid": copy_uid, "cid": int(cid), "mid": int(m.id),
                                "real_fn": real_fn, "sz": int(sz),
                                "media_type": "video" if m.video else "document",
                                "mime": mime, "qual_label": qual_label,
                                "raw_caption": (m.text or "")[:1500], "s_num": s_num, "e_num": e_num
                            })
                            if len(worker_batch) >= 35:
                                if await send_worker_bulk_batch(session, worker_batch, False): batches_sent += 1
                                else: batch_errors += 1
                                worker_batch.clear()
                        else:
                            sql_batch.append((
                                "INSERT INTO movies (title, normalized_title, phonetic_key, original_title, official_title, release_year, genre, plot, tmdb_rating, poster_url, content_type, metadata_source, metadata_verified_at, metadata_json) "
                                "SELECT ?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11,?12,?13,?14 "
                                "WHERE NOT EXISTS (SELECT 1 FROM movies WHERE normalized_title=?2 AND COALESCE(release_year,0)=COALESCE(?6,0))",
                                [pub_title, norm_pub, pk, pub_title, pub_title, final_yr, meta["genre"], meta["plot"], meta["tmdb_rating"], poster, "series" if meta["is_series"] else "movie", "TMDB" if meta["tmdb_id"] else "Catalog", now_iso, raw_meta]
                            ))
                            sql_batch.append((
                                "INSERT INTO movie_files (movie_id, file_id, file_unique_id, storage_channel_id, storage_message_id, file_name, file_size, media_type, mime_type, quality, raw_caption, season_num, episode_num, is_available) "
                                "SELECT id, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12, ?13, ?14, 1 FROM movies WHERE normalized_title=?1 AND COALESCE(release_year,0)=COALESCE(?2,0) LIMIT 1 "
                                "ON CONFLICT(file_unique_id) DO UPDATE SET storage_channel_id=excluded.storage_channel_id, storage_message_id=excluded.storage_message_id, quality=excluded.quality, is_available=1",
                                [norm_pub, final_yr, copy_uid, copy_uid, int(cid), int(m.id), real_fn, int(sz), "video" if m.video else "document", mime, qual_label, (m.text or "")[:1500], s_num, e_num]
                            ))
                            if len(sql_batch) >= 100:
                                if await turso_pipeline_batch(session, sql_batch): batches_sent += 1
                                else: batch_errors += 1
                                sql_batch.clear()
                        indexed_files += 1
                except Exception as ch_err:
                    print(f"⚠️ Channel {cid} scan error: {redact_secrets(ch_err)}")

            if use_worker:
                if await send_worker_bulk_batch(session, worker_batch, True): batches_sent += 1
                else: batch_errors += 1
            else:
                if sql_batch:
                    if await turso_pipeline_batch(session, sql_batch): batches_sent += 1
                    else: batch_errors += 1
                await turso_pipeline_batch(session, [
                    ("INSERT INTO movies_fts(movies_fts) VALUES('rebuild')", []),
                    ("DELETE FROM metadata_cache WHERE cache_key IN ('catalog_4h_snapshot','home_rails_snapshot')", []),
                    ("INSERT INTO platform_settings (key, value, updated_at) VALUES ('catalog_dirty', '1', ?1) ON CONFLICT(key) DO UPDATE SET value='1', updated_at=?1", [now_iso])
                ])
        return {"ok": True, "mode": "Dual D1+Turso" if use_worker else "Turso Direct", "files": indexed_files, "titles": len(unique_titles), "batches": batches_sent, "errors": batch_errors, "channels": len(target_cids)}
    finally:
        SYNCTURSO_RUNNING = False

async def sync_channels_to_website_bot(target_filter: str = None, limit_per_channel: int = 500):
    global SYNCBOT_RUNNING, SYNCBOT_STOP
    if SYNCBOT_RUNNING: return {"ok": False, "msg": "A .syncbot scan is already running! Send .syncbot stop to stop it."}
    if not WEBSITE_BOT_USERNAME: return {"ok": False, "msg": "Set WEBSITE_BOT_USERNAME (without @) in your Render environment variables first."}

    SYNCBOT_RUNNING, SYNCBOT_STOP = True, False
    forwarded, skipped, failed, dups_deleted = 0, 0, 0, 0
    found_titles_report = {}
    seen_in_sync = set()
    try:
        await sync_created_channels_from_dialogs()
        ch_map = load_all_channels_from_db()
        id_to_name = {cid: k.upper() for k, cid in ch_map.items()}
        index_ch = SERIES_INDEX_CHANNEL or ch_map.get("series_index", 0)
        verify_ch = int(os.environ.get("VERIFY_CHANNEL_ID", "0") or "0")

        if target_filter and target_filter.lower() not in ("all", "*"):
            target_cids = list(dict.fromkeys([m[1] for m in await resolve_account_channel_target(target_filter)]))
        else:
            target_cids = list(dict.fromkeys([cid for cid in ch_map.values() if cid and cid != index_ch and cid != verify_ch]))
        if not target_cids: return {"ok": False, "msg": f"No storage channels matched '{target_filter}'."}

        for cid in target_cids:
            if SYNCBOT_STOP: break
            unlocked_temp = False
            ch_lbl = id_to_name.get(cid, str(cid))
            found_titles_report.setdefault(ch_lbl, set())
            try:
                async for m in client.iter_messages(cid, limit=limit_per_channel):
                    if SYNCBOT_STOP: break
                    if not (m.video or m.document): continue
                    fn = (m.file.name if m.file else "") or ""
                    mime = (m.file.mime_type if m.file else "") or ""
                    sz = (m.file.size if m.file else 0) or 0
                    if mime.startswith(("image/", "audio/")) or fn.lower().endswith((".srt", ".sub", ".ass", ".txt", ".jpg", ".png", ".webp")): continue
                    if not m.video and sz < (1 * 1024 * 1024): continue

                    txt = f"{fn}\n{m.text or ''}"
                    real_fn = extract_real_filename(fn, m.text or "")
                    t_key = normalize_title_key(real_fn)
                    ep_tag = extract_season_ep_tag(txt, "S01")
                    res_tag = extract_resolution_tag(txt, "")
                    aud_tier = extract_audio_tier(txt)
                    v_key = extract_movie_variant_key(txt, res_tag, aud_tier)

                    dup_sig = f"{t_key}:{ep_tag}:{v_key}:{sz}"
                    if t_key != "unknown" and dup_sig in seen_in_sync:
                        try: await client.delete_messages(cid, [m.id]); dups_deleted += 1
                        except Exception: pass
                        continue
                    if t_key != "unknown":
                        seen_in_sync.add(dup_sig)
                        found_titles_report[ch_lbl].add(t_key.title())
                        record_indexed_file(cid, m.id, t_key, ep_tag, res_tag or "STD", v_key, aud_tier, real_fn)
                        if ep_tag != "MOVIE":
                            meta_s = await fetch_meta(t_key)
                            await update_series_index_card(meta_s, ep_tag)

                    if is_msg_synced_to_web(cid, m.id):
                        skipped += 1; continue

                    try:
                        await client.forward_messages(WEBSITE_BOT_USERNAME, m.id, cid)
                        mark_msg_synced_to_web(cid, m.id); forwarded += 1
                    except ChatForwardsRestrictedError:
                        try:
                            await client(ToggleNoForwardsRequest(peer=cid, enabled=False))
                            unlocked_temp = True; await asyncio.sleep(1.0)
                            await client.forward_messages(WEBSITE_BOT_USERNAME, m.id, cid)
                            mark_msg_synced_to_web(cid, m.id); forwarded += 1
                        except Exception: failed += 1
                    except FloodWaitError as fw:
                        await asyncio.sleep(fw.seconds + 3)
                        try:
                            await client.forward_messages(WEBSITE_BOT_USERNAME, m.id, cid)
                            mark_msg_synced_to_web(cid, m.id); forwarded += 1
                        except Exception: failed += 1
                    except Exception: failed += 1
                    await asyncio.sleep(2.8)
            finally:
                if unlocked_temp:
                    try: await client(ToggleNoForwardsRequest(peer=cid, enabled=True))
                    except Exception: pass

        summary_lines = [f"• <b>{k} ({len(v)}):</b> {', '.join(sorted(list(v))[:8])}" for k, v in found_titles_report.items() if v]
        return {"ok": True, "forwarded": forwarded, "skipped": skipped, "failed": failed, "dups_deleted": dups_deleted, "channels": len(target_cids), "files_summary": "\n".join(summary_lines[:15])}
    finally:
        SYNCBOT_RUNNING = False

async def wipe_and_reupload_storage_channel(target_channel_str: str, redownload_from_bots: bool = False) -> str:
    await sync_created_channels_from_dialogs()
    matches = await resolve_account_channel_target(target_channel_str)
    if not matches: return f"⚠️ No channel matching <code>{target_channel_str}</code>."
    _, cid, full_name = matches[0]
    collected, titles = [], set()
    conn = sqlite3.connect("storage_index.db")
    for r in conn.execute("SELECT DISTINCT clean_title FROM indexed_files_v4 WHERE channel_id=?", (cid,)).fetchall():
        if r[0] and r[0] != "unknown": titles.add(r[0])
    async for m in client.iter_messages(cid, limit=500):
        if m.video or m.document:
            tk = normalize_title_key(extract_real_filename(m.file.name if m.file else "", m.text or ""))
            if tk != "unknown": titles.add(tk)
            collected.append(m)
    conn.execute("DELETE FROM indexed_files_v4 WHERE channel_id=?", (cid,)); conn.commit(); conn.close()
    if redownload_from_bots or not collected:
        ids = [m.id for m in collected]
        for i in range(0, len(ids), 100):
            try: await client.delete_messages(cid, ids[i:i+100]); await asyncio.sleep(0.5)
            except Exception: pass
        for tn in sorted(list(titles)): TITLE_QUEUE.append(({"raw": tn.title(), "title": tn, "year": None, "mode": "normal", "season": None, "episodes": None}, True))
        if titles: asyncio.create_task(process_queue())
        return f"🗑️ <b>Wiped <code>{full_name}</code> ({len(ids)} posts) & Auto-Queued <code>{len(titles)}</code> Title(s)!</b>"
    collected.reverse(); reup = 0
    for m in collected:
        try:
            fn, txt = (m.file.name if m.file else "") or "", m.text or ""
            rfn = extract_real_filename(fn, txt)
            meta = await fetch_meta(rfn, extract_year_from_text(rfn))
            if meta.get("title") == "unknown": continue
            ep_tag, res_tag, at = extract_season_ep_tag(f"{rfn}\n{txt}", "S01"), extract_resolution_tag(f"{rfn}\n{txt}", ""), extract_audio_tier(f"{rfn}\n{txt}")
            vk = extract_movie_variant_key(f"{rfn}\n{txt}", res_tag, at)
            sent = await publish_file_with_green_buttons(cid, m.media, build_final_caption(fn or rfn, txt, meta, m.file.size if m.file else 0, ep_tag), is_series=(ep_tag != "MOVIE"))
            if sent:
                await client.delete_messages(cid, [m.id])
                record_indexed_file(cid, sent.id, meta["public_title"], ep_tag, res_tag or "STD", vk, at, rfn)
                if ep_tag != "MOVIE": await update_series_index_card(meta, ep_tag)
                reup += 1; await asyncio.sleep(2.5)
        except Exception: pass
    return f"♻️ <b>Wiped & Re-Uploaded <code>{reup}</code> files in <code>{full_name}</code>!</b>"

async def resync_files_for_website(target_query: str = None, max_items: int = 8) -> int:
    await sync_created_channels_from_dialogs()
    ch_map = load_all_channels_from_db()
    clean_q = normalize_title_key(target_query) if target_query else None
    seen, resynced = set(), 0
    for cid in list(dict.fromkeys(ch_map.values())):
        if resynced >= max_items: break
        try:
            kw = {"limit": 45, **({"search": target_query} if clean_q and clean_q != "unknown" else {})}
            async for m in client.iter_messages(cid, **kw):
                if resynced >= max_items: break
                if not (m.video or m.document) or (m.file and (m.file.size or 0) < MIN_VIDEO_SIZE_BYTES): continue
                fn, txt = (m.file.name if m.file else "") or "", m.text or ""
                rfn = extract_real_filename(fn, txt); tk = normalize_title_key(rfn)
                if tk == "unknown" or (clean_q and clean_q not in tk and tk not in clean_q): continue
                ep_tag = extract_season_ep_tag(f"{rfn}\n{txt}", "S01")
                gk = f"{tk}:{ep_tag[:3] if ep_tag != 'MOVIE' else 'MOVIE'}"
                if not target_query and gk in seen: continue
                seen.add(gk)
                meta = await fetch_meta(rfn, extract_year_from_text(rfn))
                dcid = await get_or_create_genre_channel(detect_category(rfn, txt, meta))
                res_tag, at = extract_resolution_tag(f"{rfn}\n{txt}", ""), extract_audio_tier(f"{rfn}\n{txt}")
                vk = extract_movie_variant_key(f"{rfn}\n{txt}", res_tag, at)
                sent = await publish_file_with_green_buttons(dcid, m.media, build_final_caption(fn or rfn, txt, meta, m.file.size if m.file else 0, ep_tag), is_series=(ep_tag != "MOVIE"))
                if sent:
                    await client.delete_messages(cid, [m.id])
                    record_indexed_file(dcid, sent.id, meta["public_title"], ep_tag, res_tag or "STD", vk, at, rfn)
                    if ep_tag != "MOVIE": await update_series_index_card(meta, ep_tag, force_resend=True)
                    resynced += 1; await asyncio.sleep(2.5)
        except Exception: pass
    return resynced

async def rename_and_readjust_all_channels() -> int:
    await sync_created_channels_from_dialogs()
    fixed, index_ch = 0, SERIES_INDEX_CHANNEL or load_all_channels_from_db().get("series_index", 0)
    for ch_id in sorted(list(set(load_all_channels_from_db().values()))):
        if ch_id == index_ch: continue
        try:
            async for msg in client.iter_messages(ch_id, limit=45):
                if not (msg.video or msg.document) or (msg.file and (msg.file.size or 0) < MIN_VIDEO_SIZE_BYTES): continue
                fn, txt = (msg.file.name if msg.file else "") or "", msg.text or ""
                rfn = extract_real_filename(fn, txt)
                if normalize_title_key(rfn) == "unknown": continue
                meta = await fetch_meta(rfn, extract_year_from_text(rfn))
                pub = meta.get("public_title") or ""
                cch = await get_or_create_genre_channel(detect_category(rfn, txt, meta))
                if ch_id != cch or "🎬" not in txt or (pub and pub.lower() not in txt.lower()):
                    ep_tag, res_tag, at = extract_season_ep_tag(f"{rfn}\n{txt}", "S01"), extract_resolution_tag(f"{rfn}\n{txt}", ""), extract_audio_tier(f"{rfn}\n{txt}")
                    vk = extract_movie_variant_key(f"{rfn}\n{txt}", res_tag, at)
                    sent = await publish_file_with_green_buttons(cch, msg.media, build_final_caption(fn or rfn, txt, meta, msg.file.size if msg.file else 0, ep_tag), is_series=(ep_tag != "MOVIE"))
                    if sent:
                        await client.delete_messages(ch_id, [msg.id])
                        record_indexed_file(cch, sent.id, pub, ep_tag, res_tag or "STD", vk, at, rfn)
                        fixed += 1; await asyncio.sleep(2.5)
        except Exception: pass
    return fixed

# ============================================================================
# 8. UNIVERSAL INLINE-BUTTON OPERATOR, DYNAMIC QUALITY DISCOVERY & BACKROOM FLOW
# ============================================================================
def parse_size_mb(text: str) -> float:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(GB|MB|KB)", text or "", re.I)
    if not m: return 0.0
    v, u = float(m.group(1)), m.group(2).upper()
    return v * 1024.0 if u == "GB" else (v / 1024.0 if u == "KB" else v)

def classify_button(btn, msg_text: str = "") -> dict:
    """
    Universal button classifier — inspects label, callback data, URL, and surrounding text.
    Never relies on button position.
    """
    txt = (getattr(btn, "text", None) or "").strip()
    low = txt.lower()
    url = getattr(btn, "url", None) or ""
    raw_cb = getattr(btn, "data", None)
    cb_str = raw_cb.decode("utf-8", errors="ignore") if isinstance(raw_cb, (bytes, bytearray)) else str(raw_cb or "")
    msg_low = (msg_text or "").lower()

    info = {
        "text": txt, "url": url, "cb_str": cb_str, "btn": btn,
        "kind": "unknown", "season_num": None, "ep_num": None,
        "quality": None, "size_mb": parse_size_mb(txt)
    }

    # 1. CAPTCHA / Payment / Human verification -> ALWAYS pause and ask owner
    if any(w in low for w in ["captcha", "verify", "i am not a robot", "human", "shortlink", "ad link", "unlock token", "premium", "buy", "pay ", "donate", "login"]):
        info["kind"] = "captcha_or_verify"
        return info
    if url and "t.me/" not in url.lower() and any(w in low for w in ["verify", "token", "open", "get link", "download", "watch"]):
        info["kind"] = "captcha_or_verify"
        return info

    # 2. Force-join channel & retry buttons
    if url and "t.me/" in url.lower() and "start=" not in url.lower() and any(w in low for w in ["join", "channel", "subscribe", "backup", "updates"]):
        info["kind"] = "join_channel"
        return info
    if any(w in low for w in ["try again", "i joined", "joined", "refresh", "check again"]):
        info["kind"] = "retry_join"
        return info

    # 3. Pagination & Navigation
    if any(k in low for k in ["next", "⏩", "➡", "⏭", "»"]):
        info["kind"] = "next_page"
        return info
    if any(k in low for k in ["prev", "previous", "⏪", "⬅", "⏮", "«"]):
        info["kind"] = "prev_page"
        return info
    if low in ("back", "‹ back", "« back") or low.startswith("🔙") or "go back" in low:
        info["kind"] = "back"
        return info
    if any(k in low for k in ["close", "❌", "cancel", "auto-delete", "subtitles"]):
        info["kind"] = "close"
        return info

    # 4. Episode buttons (e.g. S01E02, E05, EP 12, Episode 4)
    ep_m = re.search(r"\b(?:S0*(\d{1,2})\s*)?(?:E|EP\.?|Episode\s*)0*(\d{1,3})\b", txt, re.I)
    if ep_m:
        info["kind"] = "episode"
        info["season_num"] = int(ep_m.group(1)) if ep_m.group(1) else None
        info["ep_num"] = int(ep_m.group(2))
        info["quality"] = parse_quality_descriptor(txt)
        return info

    # 5. Season buttons (e.g. Season 1, S02 · 10 Eps, 📺 Season 03 ↗)
    s_m = re.search(r"^(?:📺\s*)?(?:season\s*0*(\d{1,2})|s0*(\d{1,2})(?:\s*[·•\-]\s*\d+\s*eps?)?)\b", low)
    if s_m or ("season" in low and re.search(r"\b0*(\d{1,2})\b", low) and "seasons" not in low and len(txt) <= 32):
        num_m = re.search(r"(?:season\s*|s)0*(\d{1,2})", low)
        info["kind"] = "season"
        info["season_num"] = int(num_m.group(1)) if num_m else None
        return info
    if "season all" in low or low in ("all episodes", "all seasons"):
        info["kind"] = "season"
        info["season_num"] = 0
        return info

    # 6. Quality / Option buttons (handles "480p x264", "720p x265", "1080p WEB-DL HDR", "Dual Audio", etc.)
    q_desc = parse_quality_descriptor(txt)
    if q_desc:
        # Distinguish a pure quality button (like "720p x265") from a full title+quality result row
        cleaned_title_rem = normalize_title_key(txt)
        is_quality_only_label = (
            cleaned_title_rem == "unknown"
            or len(cleaned_title_rem) <= 4
            or "choose options" in msg_low
            or "quality" in msg_low
            or "resolution" in msg_low
            or "select format" in msg_low
        )
        if is_quality_only_label and info["size_mb"] == 0:
            info["kind"] = "quality"
            info["quality"] = q_desc
            return info
        # Has size + quality (e.g. "[1.2 GB] 1080p x264" or file button)
        if info["size_mb"] > 0 and ("choose the correct title" not in msg_low and "search results" not in msg_low):
            info["kind"] = "download"
            info["quality"] = q_desc
            return info
        info["quality"] = q_desc

    # 7. Language-only buttons
    if re.fullmatch(r"(?:🇬🇧|🇮🇳|🇯🇵|🇰🇷|🇪🇹|🇹🇷|🎧|🔊|\s)*(?:english|hindi|japanese|korean|amharic|turkish|tamil|telugu|dual\s*audio|multi\s*audio|english\s*dub(?:bed)?|subbed|dubbed)(?:\s*↗)?", low):
        info["kind"] = "language"
        info["quality"] = q_desc
        return info

    # 8. Direct download / send-all / file buttons
    if info["size_mb"] > 0 or any(w in low for w in ["get file", "download", "send all", "watch now"]):
        info["kind"] = "download"
        return info

    # 9. Title / result candidate
    if len(txt) >= 2:
        info["kind"] = "title"
    return info

def inspect_bot_message(msg) -> dict:
    """Reads text, caption, media, and classifies every inline button row/col."""
    if not msg:
        return {"msg": None, "text": "", "buttons": [], "by_kind": {}, "state": "EMPTY", "sig": ""}
    txt = (msg.text or msg.message or "").strip()
    low = txt.lower()
    items, by_kind = [], {}
    if msg.buttons:
        for r_idx, row in enumerate(msg.buttons):
            for c_idx, btn in enumerate(row):
                c = classify_button(btn, txt)
                c["row"] = r_idx
                c["col"] = c_idx
                items.append(c)
                by_kind.setdefault(c["kind"], []).append(c)

    # Determine semantic menu state
    has_media = bool(msg.video or (msg.document and (msg.file.size or 0) >= MIN_VIDEO_SIZE_BYTES))
    if has_media:
        state = "FILE_DELIVERED"
    elif by_kind.get("captcha_or_verify") or any(w in low for w in ["complete the captcha", "verify you are human", "human verification", "solve captcha", "buy premium"]):
        state = "CAPTCHA_BLOCKED"
    elif by_kind.get("join_channel") or "must join" in low or "join our channel" in low:
        state = "JOIN_GATE"
    elif any(w in low for w in ["no results", "not found", "couldn't find", "no matching", "0 results", "sorry, i couldn't find", "no files found"]):
        state = "NO_RESULT"
    elif by_kind.get("season") and not by_kind.get("episode"):
        state = "SEASON_MENU"
    elif by_kind.get("quality") and len(by_kind.get("quality", [])) >= max(1, len(by_kind.get("title", []))):
        state = "QUALITY_MENU"
    elif by_kind.get("language") and not by_kind.get("title"):
        state = "LANGUAGE_MENU"
    elif by_kind.get("episode") or (by_kind.get("download") and "search results" not in low and "choose the correct title" not in low):
        state = "EPISODE_OR_FILE_GRID"
    elif by_kind.get("title"):
        state = "TITLE_LIST"
    elif items:
        state = "UNKNOWN_MENU"
    else:
        state = "TEXT_ONLY"

    sig = f"{msg.id}:{txt[:120]}:{'|'.join(x['text'] for x in items)}"
    return {"msg": msg, "text": txt, "buttons": items, "by_kind": by_kind, "state": state, "sig": sig}

async def auto_join_channel(url: str):
    try:
        if "+" in url or "joinchat" in url:
            await client(ImportChatInviteRequest(url.split("+")[-1].split("/")[-1].strip()))
        else:
            un = url.split("t.me/")[-1].split("/")[0].split("?")[0].strip()
            if un: await client(JoinChannelRequest(un))
    except Exception: pass

async def smart_click_button(btn, bot_entity: str = None) -> dict:
    """
    Executes either exact callback click or Telegram deep-link URL safely.
    Returns {"ok": bool, "switched_bot": str|None, "external_url": str|None}.
    """
    url = getattr(btn, "url", None)
    if url:
        if "t.me/" in url.lower() and "start=" in url.lower():
            p = urlparse(url)
            tb = p.path.strip("/").split("/")[0] or bot_entity or SOURCE_BOT
            sp = parse_qs(p.query).get("start", [""])[0]
            if tb and sp:
                await client.send_message(tb, f"/start {sp}")
                return {"ok": True, "switched_bot": tb, "external_url": None}
        if "t.me/" not in url.lower():
            return {"ok": False, "switched_bot": None, "external_url": url}
        return {"ok": False, "switched_bot": None, "external_url": None}

    try:
        res = await asyncio.wait_for(btn.click(), timeout=3.5)
        ru = getattr(res, "url", None)
        if ru:
            if "t.me/" in ru.lower() and "start=" in ru.lower():
                p = urlparse(ru)
                tb = p.path.strip("/").split("/")[0] or bot_entity or SOURCE_BOT
                sp = parse_qs(p.query).get("start", [""])[0]
                if tb and sp:
                    await client.send_message(tb, f"/start {sp}")
                    return {"ok": True, "switched_bot": tb, "external_url": None}
            if "t.me/" not in ru.lower():
                return {"ok": False, "switched_bot": None, "external_url": ru}
        return {"ok": True, "switched_bot": None, "external_url": None}
    except asyncio.TimeoutError:
        return {"ok": True, "switched_bot": None, "external_url": None}
    except FloodWaitError as fw:
        await asyncio.sleep(min(fw.seconds + 2, 30))
        return {"ok": False, "switched_bot": None, "external_url": None, "rate_limited": True}
    except Exception:
        return {"ok": False, "switched_bot": None, "external_url": None}

async def find_latest_bot_message(bot_entity: str, tracked_msg_id: int = None, min_msg_id: int = 0):
    if tracked_msg_id:
        try:
            m = await client.get_messages(bot_entity, ids=tracked_msg_id)
            if m and (m.buttons or m.video or m.document):
                return m
        except Exception:
            pass
    try:
        for m in await client.get_messages(bot_entity, limit=8):
            if not m or m.out or m.id <= min_msg_id:
                continue
            if m.buttons:
                bt = [(b.text or "").lower() for r in m.buttons for b in r]
                if len(bt) == 1 and any(x in bt[0] for x in ["auto-delete", "close", "subtitles"]):
                    continue
                return m
            if m.video or m.document or (m.text and len(m.text.strip()) > 3):
                return m
    except Exception:
        pass
    return None

async def wait_for_bot_response(bot_entity: str, tracked_msg_id: int = None, old_sig: str = "", min_msg_id: int = 0, max_wait: float = 6.0):
    steps = max(1, int(max_wait / 0.5))
    for _ in range(steps):
        if SKIP_CURRENT_TITLE:
            return None
        await asyncio.sleep(0.5)
        m = await find_latest_bot_message(bot_entity, tracked_msg_id, min_msg_id)
        if m:
            insp = inspect_bot_message(m)
            if insp["sig"] != old_sig:
                return m
    return await find_latest_bot_message(bot_entity, tracked_msg_id, min_msg_id)

def score_quality_for_preferences(q_desc: dict, btn_text: str, quality_pref: str = None, language_pref: str = None, audio_pref: str = None) -> float:
    q_desc = q_desc or parse_quality_descriptor(btn_text) or {}
    low = (btn_text or "").lower()
    score = float(q_desc.get("rank", 0))

    if quality_pref:
        qp = quality_pref.lower().strip()
        if qp == "best":
            score += float(q_desc.get("rank", 0)) * 0.5
        else:
            q_tokens = [tok for tok in re.split(r"[\s_\-]+", qp) if tok]
            if all(tok in low for tok in q_tokens):
                score += 2000.0
            elif q_desc.get("resolution") and q_desc["resolution"].lower() in qp:
                score += 1200.0

    if language_pref:
        lp = language_pref.lower()
        langs_low = [l.lower() for l in q_desc.get("languages", [])]
        if lp in langs_low or lp in low:
            score += 900.0
        elif q_desc.get("audio_tier", 1) >= 2:
            score += 300.0

    if audio_pref:
        ap = audio_pref.lower()
        if ap == "dubbed" and (q_desc.get("is_dub") or q_desc.get("audio_tier", 1) >= 2 or "dub" in low):
            score += 800.0
        elif ap == "dual" and (q_desc.get("audio_tier", 1) >= 2 or "dual" in low):
            score += 800.0
        elif ap == "multi" and (q_desc.get("audio_tier", 1) == 3 or "multi" in low):
            score += 800.0
        elif ap == "sub" and (q_desc.get("is_sub") or "sub" in low):
            score += 600.0
    return score

async def collect_confirmed_qualities_across_pages(bot_entity: str, start_msg, max_pages: int = 5) -> list:
    """
    Dynamically inspects EVERY quality/option button across menu pages.
    Deduplicates options cleanly and binds each confirmed option to its exact message/button metadata.
    NEVER fabricates any resolution or quality!
    """
    confirmed, seen_keys = [], set()
    cur_msg = start_msg
    for page_idx in range(max_pages):
        if not cur_msg or SKIP_CURRENT_TITLE:
            break
        insp = inspect_bot_message(cur_msg)
        q_items = insp["by_kind"].get("quality", []) + [
            d for d in insp["by_kind"].get("download", []) if d.get("quality")
        ]
        for item in q_items:
            qd = item.get("quality") or parse_quality_descriptor(item["text"])
            if not qd:
                continue
            dedup_key = f"{qd['variant_key']}|{item['text'].lower()}"
            if qd["variant_key"] in seen_keys or dedup_key in seen_keys:
                continue
            seen_keys.add(qd["variant_key"])
            seen_keys.add(dedup_key)
            confirmed.append({
                "bot_entity": bot_entity,
                "msg_id": cur_msg.id,
                "row": item["row"],
                "col": item["col"],
                "text": item["text"],
                "url": item["url"],
                "cb_str": item["cb_str"],
                "descriptor": qd,
                "label": qd["display_label"] or item["text"],
                "page": page_idx
            })
        nxt_list = insp["by_kind"].get("next_page", [])
        if nxt_list and page_idx + 1 < max_pages:
            old_sig = insp["sig"]
            await smart_click_button(nxt_list[0]["btn"], bot_entity)
            cur_msg = await wait_for_bot_response(bot_entity, cur_msg.id, old_sig, max_wait=4.5)
            if not cur_msg or inspect_bot_message(cur_msg)["sig"] == old_sig:
                break
        else:
            break
    confirmed.sort(key=lambda x: (x["descriptor"].get("rank", 0), x["label"]))
    return confirmed

async def search_backroom_series_channel(title: str, target_season: int = None, target_year: int = None) -> dict:
    """
    Dedicated Backroom Series Channel autonomous workflow:
    1. Searches SERIES_INDEX_CHANNEL / @thebackroomseries / series channel for the requested show.
    2. Inspects matching messages & all inline buttons regardless of menu layout.
    3. Follows the matching season button automatically and returns the redirected bot + live bot message.
    """
    ch_map = load_all_channels_from_db()
    candidates_ch = []
    for c in (SERIES_INDEX_CHANNEL, ch_map.get("series_index"), BACKROOM_SERIES_CHANNEL, ch_map.get("series")):
        if c and c not in candidates_ch:
            candidates_ch.append(c)

    best_match = None  # (score, msg, ch_ref)
    for ch_ref in candidates_ch:
        try:
            async for m in client.iter_messages(ch_ref, search=title, limit=25):
                txt = (m.text or "") + "\n" + ((m.file.name if m.file else "") or "")
                sc = score_title_match(txt, title, target_year, expected_media_type="series")
                if sc >= 60.0:
                    # Prefer cards with inline buttons (index cards)
                    if m.buttons:
                        sc += 15.0
                    if not best_match or sc > best_match[0]:
                        best_match = (sc, m, ch_ref)
        except Exception:
            continue

    if not best_match:
        return {"found": False, "reason": "Not found in Backroom series channel."}

    _, card_msg, ch_ref = best_match
    insp = inspect_bot_message(card_msg)
    season_btns = insp["by_kind"].get("season", [])
    if not season_btns:
        # Handle arbitrary layouts: inspect any URL deep-link buttons
        season_btns = [b for b in insp["buttons"] if b.get("url") and "start=" in b["url"].lower()]

    if not season_btns:
        return {"found": True, "card_only": True, "msg": card_msg, "channel": ch_ref}

    chosen_btn = None
    if target_season:
        for sb in season_btns:
            if sb.get("season_num") == target_season or re.search(rf"\b(?:season\s*|s)0*{target_season}\b", sb["text"], re.I):
                chosen_btn = sb
                break
    if not chosen_btn:
        chosen_btn = season_btns[0]

    # Check latest msg id on target bot before clicking deep link
    target_bot = None
    if chosen_btn.get("url") and "t.me/" in chosen_btn["url"].lower():
        target_bot = urlparse(chosen_btn["url"]).path.strip("/").split("/")[0]
    min_id = 0
    if target_bot:
        try:
            prev = await client.get_messages(target_bot, limit=1)
            if prev: min_id = prev[0].id
        except Exception:
            pass

    click_res = await smart_click_button(chosen_btn["btn"], target_bot)
    bot_to_watch = click_res.get("switched_bot") or target_bot
    if not bot_to_watch:
        return {"found": False, "reason": "Could not determine target bot from Backroom series button."}

    reply_msg = await wait_for_bot_response(bot_to_watch, min_msg_id=min_id, max_wait=7.0)
    return {
        "found": True,
        "bot_entity": bot_to_watch,
        "bot_msg": reply_msg,
        "season_clicked": chosen_btn["text"],
        "channel": ch_ref
    }

# ============================================================================
# 9. INCOMING MEDIA ARRIVAL (VERIFIED DELIVERY + FULL SERIES VARIANT SUPPORT)
# ============================================================================
@client.on(events.NewMessage(incoming=True))
async def on_media_arrival(event):
    global LAST_DELIVERED_MEDIA
    if not event.is_private: return
    sender = await event.get_sender()
    if not getattr(sender, "bot", False) or not (event.video or event.document): return
    msg = event.message
    file_size = (msg.file.size if msg.file else 0) or 0
    raw_fn = (msg.file.name if msg.file else None) or (msg.text or "Media.mkv").split("\n")[0]
    if file_size < MIN_VIDEO_SIZE_BYTES or raw_fn.lower().endswith((".srt", ".sub", ".ass", ".zip", ".rar", ".txt")): return
    fid = f"{msg.id}_{file_size}"
    if fid in CAPTURED_FILES: return
    CAPTURED_FILES.add(fid)

    caption = msg.text or ""
    real_fn = extract_real_filename(raw_fn, caption)
    combined = f"{real_fn}\n{caption}"
    if ACTIVE_CLEAN_TITLE and not is_strict_title_and_year_match(real_fn, ACTIVE_CLEAN_TITLE, ACTIVE_TARGET_YEAR):
        FILE_COMPLETED_EVENT.set(); return

    t_meta = ACTIVE_CLEAN_TITLE or normalize_title_key(real_fn)
    if not t_meta or t_meta == "unknown": FILE_COMPLETED_EVENT.set(); return
    meta = await fetch_meta(t_meta, ACTIVE_TARGET_YEAR or extract_year_from_text(real_fn))
    pub_key = normalize_title_key(meta.get("public_title") or t_meta)
    if pub_key == "unknown": FILE_COMPLETED_EVENT.set(); return

    sp = extract_tech_specs(raw_fn, caption, file_size, meta)
    cat = detect_category(real_fn, caption, meta)
    dest_ch = await get_or_create_genre_channel(cat)
    ep_tag = ACTIVE_EP_TAG or extract_season_ep_tag(combined, ACTIVE_SEASON_TAG)
    res_tag = extract_resolution_tag(combined, ACTIVE_RES_TAG or "") or "STD"
    title_key = ACTIVE_CLEAN_TITLE or pub_key
    # Preserve full codec/audio variant key for BOTH movies AND series episodes!
    v_key = extract_movie_variant_key(combined, res_tag, sp["audio_tier"])

    existing = get_stored_file_record(pub_key, ep_tag, v_key) or get_stored_file_record(title_key, ep_tag, v_key)
    if existing:
        old_ch, old_mid, old_tier = existing
        if sp["audio_tier"] <= (old_tier or 1) and old_ch == dest_ch:
            LAST_DELIVERED_MEDIA = {"verified": True, "title": meta["public_title"], "ep_tag": ep_tag, "variant": v_key, "channel_id": old_ch, "message_id": old_mid, "duplicate_already_stored": True, "ts": time.time()}
            FILE_COMPLETED_EVENT.set(); return
        elif old_ch and old_mid:
            try: await client.delete_messages(old_ch, [old_mid])
            except Exception: pass

    try:
        sent_msg = await publish_file_with_green_buttons(dest_ch, msg.media, build_final_caption(raw_fn, caption, meta, file_size, ep_tag), is_series=(ep_tag != "MOVIE"))
        sent_id = sent_msg.id if sent_msg else 0
        record_indexed_file(dest_ch, sent_id, title_key, ep_tag, res_tag, v_key, sp["audio_tier"], real_fn)
        record_indexed_file(dest_ch, sent_id, pub_key, ep_tag, res_tag, v_key, sp["audio_tier"], real_fn)
        if ep_tag != "MOVIE": await update_series_index_card(meta, ep_tag)
        LAST_DELIVERED_MEDIA = {"verified": True, "title": meta["public_title"], "ep_tag": ep_tag, "variant": v_key, "channel_id": dest_ch, "message_id": sent_id, "category": cat, "ts": time.time()}
        await client.send_message("me", f"✅ <b>Published:</b> <code>{meta['public_title']}</code> [{ep_tag} • {format_variant_key_human(v_key, res_tag)}] ➔ {CATEGORY_EMOJIS.get(cat, '📁')} <code>{cat.upper()}</code>", parse_mode="HTML")
    except FloodWaitError as fw:
        await asyncio.sleep(min(fw.seconds + 2, 30))
    except Exception as e:
        print(f"⚠️ Media publish error: {redact_secrets(e)}")
    finally:
        FILE_COMPLETED_EVENT.set()

# ============================================================================
# 10. AUTONOMOUS AGENT LOOP (OBSERVE -> UNDERSTAND -> PLAN -> ACT -> WAIT -> VERIFY)
# ============================================================================
async def download_from_grid(initial_msg, query: str, season_num: int, active_res: str, target_episodes: set = None, only_missing: bool = False, target_year: int = None, bot_entity: str = None, quality_pref: str = None, language_pref: str = None, audio_pref: str = None) -> int:
    global ACTIVE_SEASON_TAG, ACTIVE_EP_TAG, ACTIVE_RES_TAG
    bot_entity = bot_entity or SOURCE_BOT
    ACTIVE_SEASON_TAG = f"S{season_num:02d}"
    ACTIVE_RES_TAG = active_res or ""
    menu_id, cur_msg, cur_page, verified_count = initial_msg.id, initial_msg, 1, 0
    rem = set(target_episodes) if target_episodes else None

    while not SKIP_CURRENT_TITLE and cur_msg:
        insp = inspect_bot_message(cur_msg)
        if insp["state"] == "CAPTCHA_BLOCKED":
            await client.send_message("me", f"🛑 <b>Verification / CAPTCHA Required on @{bot_entity}:</b>\n<i>Paused automatically for your review.</i>", parse_mode="HTML")
            break

        best_map, order = {}, []
        for item in insp["buttons"]:
            if item["kind"] in ("next_page", "prev_page", "back", "close", "join_channel", "captcha_or_verify"):
                continue
            txt = item["text"]
            if target_year:
                yrs = [int(y) for y in re.findall(r"\b(19[5-9]\d|20[0-3]\d)\b", txt)]
                if yrs and target_year not in yrs:
                    continue
            en = item.get("ep_num")
            if en is not None:
                if rem is not None and en not in rem:
                    continue
                ep_tag = f"{ACTIVE_SEASON_TAG}E{en:02d}"
            else:
                if rem is not None:
                    continue
                ep_tag = "MOVIE"

            br = extract_resolution_tag(txt, ACTIVE_RES_TAG) or "STD"
            bt = extract_audio_tier(txt)
            vk = extract_movie_variant_key(txt, br, bt)
            pref_score = score_quality_for_preferences(item.get("quality"), txt, quality_pref, language_pref, audio_pref) + item.get("size_mb", 0.0) * 0.1
            ik = (ep_tag, br, vk, en)
            if ik not in best_map:
                order.append(ik)
                best_map[ik] = (pref_score, item["btn"], bt)
            elif pref_score > best_map[ik][0]:
                best_map[ik] = (pref_score, item["btn"], bt)

        # If user specified a single quality/best preference for a movie, pick highest-ranked first
        if quality_pref and order and all(x[0] == "MOVIE" for x in order):
            order.sort(key=lambda k: best_map[k][0], reverse=True)
            order = order[:1]

        for ep_tag, br, vk, en in order:
            if SKIP_CURRENT_TITLE: break
            _, btn, bt = best_map[(ep_tag, br, vk, en)]
            if is_already_in_any_channel(ACTIVE_CLEAN_TITLE, ep_tag, "ANY" if only_missing else vk, min_audio_tier=bt):
                if rem is not None and en in rem: rem.discard(en)
                verified_count += 1
                continue
            ACTIVE_EP_TAG, ACTIVE_RES_TAG = ep_tag, br
            FILE_COMPLETED_EVENT.clear()
            prev_ts = LAST_DELIVERED_MEDIA.get("ts", 0)
            click_res = await smart_click_button(btn, bot_entity)
            if click_res.get("external_url"):
                await client.send_message("me", f"🛑 <b>External Verification Link Detected on @{bot_entity}</b> — paused for safety.", parse_mode="HTML")
                return verified_count
            try:
                await asyncio.wait_for(FILE_COMPLETED_EVENT.wait(), timeout=75)
                if LAST_DELIVERED_MEDIA.get("ts", 0) > prev_ts and LAST_DELIVERED_MEDIA.get("verified"):
                    verified_count += 1
                    if rem is not None and en in rem: rem.discard(en)
            except asyncio.TimeoutError:
                pass
            await asyncio.sleep(2.0)

        if rem is not None and len(rem) == 0:
            break
        ref = await find_latest_bot_message(bot_entity, menu_id)
        if ref and ref.buttons: cur_msg = ref
        nxt_list = inspect_bot_message(cur_msg)["by_kind"].get("next_page", [])
        if nxt_list and cur_page < 12:
            cur_page += 1
            old_sig = inspect_bot_message(cur_msg)["sig"]
            await smart_click_button(nxt_list[0]["btn"], bot_entity)
            cur_msg = await wait_for_bot_response(bot_entity, menu_id, old_sig, max_wait=5.0)
            if not cur_msg or inspect_bot_message(cur_msg)["sig"] == old_sig:
                break
        else:
            break
    return verified_count

async def run_autonomous_bot_session(bot_entity: str, task_ctx: dict, initial_msg=None, send_search: bool = True) -> dict:
    """
    Controlled Autonomous Agent Loop:
    OBSERVE -> UNDERSTAND -> PLAN -> ACT -> WAIT -> OBSERVE AGAIN -> VERIFY
    Handles arbitrary menus (including 'Choose Options :' URL deep-links, pagination,
    seasons, languages, dynamic qualities, CAPTCHA pause, loop prevention).
    """
    global ACTIVE_QUALITY_OFFER, ACTIVE_RES_TAG
    query = task_ctx["public_title"] or task_ctx["title"]
    raw_query = task_ctx["title"]
    target_year = task_ctx.get("year")
    expected_type = task_ctx.get("media_type")
    target_season = task_ctx.get("season") or 1
    target_eps = set(task_ctx["episodes"]) if task_ctx.get("episodes") else None
    quality_pref = task_ctx.get("quality_pref")
    language_pref = task_ctx.get("language_pref")
    audio_pref = task_ctx.get("audio_pref")
    show_qualities_only = bool(task_ctx.get("show_qualities_only"))
    only_missing = task_ctx.get("mode") == "missing"

    active_bot = bot_entity
    tracked_id = initial_msg.id if initial_msg else None
    min_msg_id = 0
    visited_sigs, clicked_keys = set(), set()
    retried_no_year, verified_deliveries = False, 0

    if send_search and not initial_msg:
        try:
            prev = await client.get_messages(active_bot, limit=1)
            if prev: min_msg_id = prev[0].id
        except Exception:
            pass
        search_txt = f"{query} {target_year}".strip() if target_year else query
        await client.send_message(active_bot, search_txt)
        cur_msg = await wait_for_bot_response(active_bot, min_msg_id=min_msg_id, max_wait=7.0)
    else:
        cur_msg = initial_msg

    for step in range(28):
        if SKIP_CURRENT_TITLE:
            return {"status": "CANCELED", "bot": active_bot, "verified": verified_deliveries}

        # 1. OBSERVE
        if not cur_msg:
            if target_year and not retried_no_year:
                retried_no_year = True
                await client.send_message(active_bot, raw_query)
                cur_msg = await wait_for_bot_response(active_bot, min_msg_id=min_msg_id, max_wait=6.0)
                continue
            return {"status": "NO_RESULT", "bot": active_bot, "verified": verified_deliveries}

        insp = inspect_bot_message(cur_msg)
        tracked_id = cur_msg.id
        state = insp["state"]

        # Persist resumable agent state
        save_agent_session({
            **task_ctx, "active_bot": active_bot, "last_msg_id": tracked_id,
            "last_state": state, "step": step
        })

        # 2. UNDERSTAND & 3. PLAN -> 4. ACT -> 5. WAIT -> 6. OBSERVE/VERIFY
        if state == "FILE_DELIVERED":
            return {"status": "VERIFIED", "bot": active_bot, "verified": max(1, verified_deliveries)}

        if state == "CAPTCHA_BLOCKED":
            await client.send_message(
                "me",
                f"🛑 <b>Action Paused — Human Verification / CAPTCHA on @{active_bot}</b>\n"
                f"Please complete verification manually, then reply <i>\"Continue where you stopped\"</i>.",
                parse_mode="HTML"
            )
            return {"status": "BLOCKED", "bot": active_bot, "verified": verified_deliveries}

        if state == "NO_RESULT":
            if target_year and not retried_no_year:
                retried_no_year = True
                await client.send_message(active_bot, raw_query)
                cur_msg = await wait_for_bot_response(active_bot, min_msg_id=cur_msg.id, max_wait=6.0)
                continue
            return {"status": "NO_RESULT", "bot": active_bot, "verified": verified_deliveries}

        if state == "JOIN_GATE":
            for jb in insp["by_kind"].get("join_channel", []):
                if jb.get("url"):
                    await auto_join_channel(jb["url"])
                    await asyncio.sleep(1.0)
            retry_btns = insp["by_kind"].get("retry_join", [])
            if retry_btns:
                old_sig = insp["sig"]
                await smart_click_button(retry_btns[0]["btn"], active_bot)
                cur_msg = await wait_for_bot_response(active_bot, tracked_id, old_sig, max_wait=6.0)
                continue
            return {"status": "BLOCKED", "bot": active_bot, "verified": verified_deliveries}

        if state == "SEASON_MENU":
            s_btns = insp["by_kind"].get("season", [])
            chosen = next((b for b in s_btns if b.get("season_num") == target_season), None)
            if not chosen:
                chosen = next((b for b in s_btns if b.get("season_num") == 0), None) or (s_btns[0] if s_btns else None)
            if not chosen:
                return {"status": "NO_RESULT", "bot": active_bot, "verified": verified_deliveries}
            ck = f"S:{cur_msg.id}:{chosen['text']}"
            if ck in clicked_keys:
                return {"status": "LOOP_GUARD", "bot": active_bot, "verified": verified_deliveries}
            clicked_keys.add(ck)
            old_sig = insp["sig"]
            res_c = await smart_click_button(chosen["btn"], active_bot)
            if res_c.get("switched_bot") and res_c["switched_bot"].lower() != active_bot.lower():
                active_bot = res_c["switched_bot"]
                tracked_id = None
                cur_msg = await wait_for_bot_response(active_bot, max_wait=6.5)
            else:
                cur_msg = await wait_for_bot_response(active_bot, tracked_id, old_sig, max_wait=6.0)
            continue

        if state == "LANGUAGE_MENU":
            l_btns = insp["by_kind"].get("language", [])
            l_btns.sort(key=lambda b: score_quality_for_preferences(b.get("quality"), b["text"], quality_pref, language_pref, audio_pref), reverse=True)
            chosen = l_btns[0]
            old_sig = insp["sig"]
            res_c = await smart_click_button(chosen["btn"], active_bot)
            if res_c.get("switched_bot") and res_c["switched_bot"].lower() != active_bot.lower():
                active_bot = res_c["switched_bot"]
                tracked_id = None
                cur_msg = await wait_for_bot_response(active_bot, max_wait=6.5)
            else:
                cur_msg = await wait_for_bot_response(active_bot, tracked_id, old_sig, max_wait=6.0)
            continue

        if state == "QUALITY_MENU":
            confirmed_qs = await collect_confirmed_qualities_across_pages(active_bot, cur_msg, max_pages=5)
            if not confirmed_qs:
                return {"status": "NO_RESULT", "bot": active_bot, "verified": verified_deliveries}

            if show_qualities_only:
                ACTIVE_QUALITY_OFFER = {
                    "title": query, "year": target_year, "season": task_ctx.get("season"),
                    "bot_entity": active_bot, "options": confirmed_qs, "created_at": time.time(),
                    "task_ctx": task_ctx
                }
                lines = [f"🎞️ <b>Confirmed Available Qualities for <code>{query}</code></b> (from @{active_bot}):"]
                for idx, opt in enumerate(confirmed_qs, 1):
                    lines.append(f"  <b>{idx}.</b> <code>{opt['label']}</code>")
                lines.append("\n👇 <i>Reply with a number (e.g. <code>2</code>) or quality name (e.g. <code>get 720p x265</code>) to fetch it now!</i>")
                await client.send_message("me", "\n".join(lines), parse_mode="HTML")
                return {"status": "QUALITIES_SHOWN", "bot": active_bot, "options": confirmed_qs, "verified": verified_deliveries}

            # Pick best confirmed quality matching user preferences (or iterate top un-downloaded confirmed options for auto-archiving)
            ranked = sorted(
                confirmed_qs,
                key=lambda o: score_quality_for_preferences(o["descriptor"], o["text"], quality_pref, language_pref, audio_pref),
                reverse=True
            )
            chosen_opt = None
            for opt in ranked:
                ck = f"Q:{opt['msg_id']}:{opt['text']}"
                if ck not in clicked_keys:
                    chosen_opt = opt
                    break
            if not chosen_opt:
                return {"status": "VERIFIED" if verified_deliveries else "NO_RESULT", "bot": active_bot, "verified": verified_deliveries}

            clicked_keys.add(f"Q:{chosen_opt['msg_id']}:{chosen_opt['text']}")
            ACTIVE_RES_TAG = chosen_opt["descriptor"].get("resolution") or ""
            fresh_m = await client.get_messages(active_bot, ids=chosen_opt["msg_id"])
            btn_to_click = None
            if fresh_m and fresh_m.buttons:
                for r in fresh_m.buttons:
                    for b in r:
                        if (b.text or "").strip() == chosen_opt["text"]:
                            btn_to_click = b
                            break
                    if btn_to_click: break
            if not btn_to_click:
                return {"status": "MENU_CHANGED", "bot": active_bot, "verified": verified_deliveries}

            old_sig = inspect_bot_message(fresh_m)["sig"]
            FILE_COMPLETED_EVENT.clear()
            prev_ts = LAST_DELIVERED_MEDIA.get("ts", 0)
            res_c = await smart_click_button(btn_to_click, active_bot)
            if res_c.get("external_url"):
                await client.send_message("me", f"🛑 <b>External Verification Link on @{active_bot}</b> — paused for safety.", parse_mode="HTML")
                return {"status": "BLOCKED", "bot": active_bot, "verified": verified_deliveries}
            if res_c.get("switched_bot") and res_c["switched_bot"].lower() != active_bot.lower():
                active_bot = res_c["switched_bot"]
                tracked_id = None
                try:
                    await asyncio.wait_for(FILE_COMPLETED_EVENT.wait(), timeout=8.0)
                    if LAST_DELIVERED_MEDIA.get("ts", 0) > prev_ts and LAST_DELIVERED_MEDIA.get("verified"):
                        verified_deliveries += 1
                        return {"status": "VERIFIED", "bot": active_bot, "verified": verified_deliveries}
                except asyncio.TimeoutError:
                    pass
                cur_msg = await wait_for_bot_response(active_bot, max_wait=6.0)
            else:
                # Could either update menu to an episode/file grid OR directly send the file
                upd = await wait_for_bot_response(active_bot, tracked_id, old_sig, max_wait=5.0)
                if upd and inspect_bot_message(upd)["sig"] != old_sig:
                    cur_msg = upd
                else:
                    try:
                        await asyncio.wait_for(FILE_COMPLETED_EVENT.wait(), timeout=45.0)
                        if LAST_DELIVERED_MEDIA.get("ts", 0) > prev_ts and LAST_DELIVERED_MEDIA.get("verified"):
                            verified_deliveries += 1
                            return {"status": "VERIFIED", "bot": active_bot, "verified": verified_deliveries}
                    except asyncio.TimeoutError:
                        pass
                    cur_msg = await find_latest_bot_message(active_bot, min_msg_id=tracked_id or 0)
            continue

        if state == "EPISODE_OR_FILE_GRID":
            if show_qualities_only:
                confirmed_qs = await collect_confirmed_qualities_across_pages(active_bot, cur_msg, max_pages=4)
                if confirmed_qs:
                    ACTIVE_QUALITY_OFFER = {"title": query, "year": target_year, "season": task_ctx.get("season"), "bot_entity": active_bot, "options": confirmed_qs, "created_at": time.time(), "task_ctx": task_ctx}
                    lines = [f"🎞️ <b>Confirmed Available Qualities for <code>{query}</code></b> (from @{active_bot}):"]
                    for idx, opt in enumerate(confirmed_qs, 1):
                        lines.append(f"  <b>{idx}.</b> <code>{opt['label']}</code>")
                    lines.append("\n👇 <i>Reply with a number or quality name to fetch it!</i>")
                    await client.send_message("me", "\n".join(lines), parse_mode="HTML")
                    return {"status": "QUALITIES_SHOWN", "bot": active_bot, "options": confirmed_qs, "verified": verified_deliveries}
            got = await download_from_grid(
                cur_msg, query, target_season, ACTIVE_RES_TAG, target_eps, only_missing,
                target_year, active_bot, quality_pref, language_pref, audio_pref
            )
            verified_deliveries += got
            return {"status": "VERIFIED" if verified_deliveries > 0 else "NO_RESULT", "bot": active_bot, "verified": verified_deliveries}

        if state == "TITLE_LIST":
            scored = []
            for item in insp["by_kind"].get("title", []):
                ck = f"T:{cur_msg.id}:{item['text']}"
                if ck in clicked_keys:
                    continue
                sc = score_title_match(item["text"], query, target_year, expected_type)
                if sc < 60.0 and raw_query.lower() != query.lower():
                    sc = score_title_match(item["text"], raw_query, target_year, expected_type)
                if sc >= 60.0:
                    sc += score_quality_for_preferences(item.get("quality"), item["text"], quality_pref, language_pref, audio_pref) * 0.02
                    scored.append((sc, item))

            if scored:
                scored.sort(key=lambda x: x[0], reverse=True)
                chosen = scored[0][1]
                clicked_keys.add(f"T:{cur_msg.id}:{chosen['text']}")
                old_sig = insp["sig"]
                FILE_COMPLETED_EVENT.clear()
                prev_ts = LAST_DELIVERED_MEDIA.get("ts", 0)
                res_c = await smart_click_button(chosen["btn"], active_bot)
                if res_c.get("switched_bot") and res_c["switched_bot"].lower() != active_bot.lower():
                    active_bot = res_c["switched_bot"]
                    tracked_id = None
                    cur_msg = await wait_for_bot_response(active_bot, max_wait=6.5)
                else:
                    upd = await wait_for_bot_response(active_bot, tracked_id, old_sig, max_wait=5.5)
                    if upd and inspect_bot_message(upd)["sig"] != old_sig:
                        cur_msg = upd
                    else:
                        try:
                            await asyncio.wait_for(FILE_COMPLETED_EVENT.wait(), timeout=35.0)
                            if LAST_DELIVERED_MEDIA.get("ts", 0) > prev_ts and LAST_DELIVERED_MEDIA.get("verified"):
                                verified_deliveries += 1
                                return {"status": "VERIFIED", "bot": active_bot, "verified": verified_deliveries}
                        except asyncio.TimeoutError:
                            pass
                        cur_msg = await find_latest_bot_message(active_bot, tracked_id)
                continue

            # Not on this page -> paginate if available
            nxt_list = insp["by_kind"].get("next_page", [])
            if nxt_list and insp["sig"] not in visited_sigs:
                visited_sigs.add(insp["sig"])
                old_sig = insp["sig"]
                await smart_click_button(nxt_list[0]["btn"], active_bot)
                cur_msg = await wait_for_bot_response(active_bot, tracked_id, old_sig, max_wait=5.0)
                continue
            return {"status": "NO_RESULT", "bot": active_bot, "verified": verified_deliveries}

        # Unknown / Text-only state -> wait once more for follow-up bot message
        if insp["sig"] in visited_sigs:
            return {"status": "NO_RESULT", "bot": active_bot, "verified": verified_deliveries}
        visited_sigs.add(insp["sig"])
        cur_msg = await wait_for_bot_response(active_bot, tracked_id, insp["sig"], max_wait=4.5)

    return {"status": "VERIFIED" if verified_deliveries > 0 else "TIMEOUT", "bot": active_bot, "verified": verified_deliveries}

async def execute_quality_offer_choice(choice_text: str) -> str:
    """
    Functional quality selection:
    Clicks the EXACT original inline button / deep-link from the source bot,
    continues through any sub-menus, and verifies actual delivery.
    """
    global ACTIVE_QUALITY_OFFER, ACTIVE_CLEAN_TITLE, ACTIVE_TARGET_YEAR, ACTIVE_RES_TAG
    if not ACTIVE_QUALITY_OFFER or not ACTIVE_QUALITY_OFFER.get("options"):
        return "⚠️ No active quality menu to choose from. Ask me to search a movie or series first!"

    opts = ACTIVE_QUALITY_OFFER["options"]
    low = (choice_text or "").strip().lower()
    chosen = None

    num_m = re.search(r"\b(\d{1,2})\b", low)
    if num_m and 1 <= int(num_m.group(1)) <= len(opts):
        chosen = opts[int(num_m.group(1)) - 1]
    elif "best" in low:
        chosen = max(opts, key=lambda o: o["descriptor"].get("rank", 0))
    else:
        best_sc = -1.0
        for o in opts:
            sc = score_quality_for_preferences(o["descriptor"], o["text"], quality_pref=low)
            if sc > best_sc:
                best_sc, chosen = sc, o

    if not chosen:
        return f"⚠️ Could not match <code>{choice_text}</code> to the confirmed options."

    bot_entity = chosen["bot_entity"]
    task_ctx = dict(ACTIVE_QUALITY_OFFER.get("task_ctx") or {})
    task_ctx["show_qualities_only"] = False
    task_ctx["quality_pref"] = chosen["label"]
    ACTIVE_CLEAN_TITLE = normalize_title_key(ACTIVE_QUALITY_OFFER.get("title") or task_ctx.get("title") or "")
    ACTIVE_TARGET_YEAR = ACTIVE_QUALITY_OFFER.get("year")
    ACTIVE_RES_TAG = chosen["descriptor"].get("resolution") or ""

    # Re-fetch the original source message & verify exact button before clicking
    btn_to_click = None
    fresh_msg = None
    try:
        fresh_msg = await client.get_messages(bot_entity, ids=chosen["msg_id"])
    except Exception:
        fresh_msg = None

    if fresh_msg and fresh_msg.buttons:
        for r in fresh_msg.buttons:
            for b in r:
                b_txt = (b.text or "").strip()
                b_url = getattr(b, "url", None) or ""
                raw_cb = getattr(b, "data", None)
                b_cb = raw_cb.decode("utf-8", errors="ignore") if isinstance(raw_cb, (bytes, bytearray)) else str(raw_cb or "")
                if (chosen["cb_str"] and b_cb == chosen["cb_str"]) or (chosen["url"] and b_url == chosen["url"]) or (b_txt == chosen["text"]):
                    btn_to_click = b
                    break
            if btn_to_click:
                break

    if not btn_to_click and chosen.get("url") and "t.me/" in chosen["url"].lower() and "start=" in chosen["url"].lower():
        # Execute exact saved deep-link URL directly if original message scrolled/expired
        p = urlparse(chosen["url"])
        tb = p.path.strip("/").split("/")[0] or bot_entity
        sp = parse_qs(p.query).get("start", [""])[0]
        if tb and sp:
            prev_ts = LAST_DELIVERED_MEDIA.get("ts", 0)
            FILE_COMPLETED_EVENT.clear()
            await client.send_message(tb, f"/start {sp}")
            next_msg = await wait_for_bot_response(tb, max_wait=6.5)
            if LAST_DELIVERED_MEDIA.get("ts", 0) > prev_ts and LAST_DELIVERED_MEDIA.get("verified"):
                ACTIVE_QUALITY_OFFER = None
                return f"✅ <b>Verified Delivery:</b> <code>{chosen['label']}</code> from @{tb}!"
            if next_msg:
                res = await run_autonomous_bot_session(tb, task_ctx, initial_msg=next_msg, send_search=False)
                if res.get("verified", 0) > 0:
                    ACTIVE_QUALITY_OFFER = None
                    return f"✅ <b>Verified Delivery ({res['verified']} file(s)):</b> <code>{chosen['label']}</code> from @{res['bot']}!"
            return f"⚠️ Clicked <code>{chosen['label']}</code> on @{tb}, but no file delivery was confirmed yet."

    if not btn_to_click:
        return f"⚠️ The original button for <code>{chosen['label']}</code> on @{bot_entity} is no longer active. Ask me to search again and I'll refresh the live options."

    old_sig = inspect_bot_message(fresh_msg)["sig"]
    prev_ts = LAST_DELIVERED_MEDIA.get("ts", 0)
    FILE_COMPLETED_EVENT.clear()
    click_res = await smart_click_button(btn_to_click, bot_entity)
    if click_res.get("external_url"):
        return f"🛑 <b>Paused:</b> Selecting <code>{chosen['label']}</code> led to an external verification link."

    target_bot = click_res.get("switched_bot") or bot_entity
    switched = bool(click_res.get("switched_bot") and click_res["switched_bot"].lower() != bot_entity.lower())

    # Wait briefly to see if file arrives directly or a follow-up menu appears
    follow_msg = await wait_for_bot_response(
        target_bot,
        tracked_msg_id=None if switched else fresh_msg.id,
        old_sig="" if switched else old_sig,
        max_wait=6.0
    )

    if LAST_DELIVERED_MEDIA.get("ts", 0) > prev_ts and LAST_DELIVERED_MEDIA.get("verified"):
        ACTIVE_QUALITY_OFFER = None
        record_bot_outcome(target_bot, task_ctx.get("media_type") or "any", success=True)
        return f"✅ <b>Verified Delivery:</b> <code>{chosen['label']}</code> from @{target_bot}!"

    if follow_msg and (switched or inspect_bot_message(follow_msg)["sig"] != old_sig):
        res = await run_autonomous_bot_session(target_bot, task_ctx, initial_msg=follow_msg, send_search=False)
        if res.get("verified", 0) > 0:
            ACTIVE_QUALITY_OFFER = None
            record_bot_outcome(res["bot"], task_ctx.get("media_type") or "any", success=True)
            return f"✅ <b>Verified Delivery ({res['verified']} file(s)):</b> <code>{chosen['label']}</code> from @{res['bot']}!"
        if res.get("status") == "BLOCKED":
            return f"🛑 <b>Paused on @{res['bot']}</b> due to verification/CAPTCHA."
    else:
        try:
            await asyncio.wait_for(FILE_COMPLETED_EVENT.wait(), timeout=45.0)
            if LAST_DELIVERED_MEDIA.get("ts", 0) > prev_ts and LAST_DELIVERED_MEDIA.get("verified"):
                ACTIVE_QUALITY_OFFER = None
                record_bot_outcome(target_bot, task_ctx.get("media_type") or "any", success=True)
                return f"✅ <b>Verified Delivery:</b> <code>{chosen['label']}</code> from @{target_bot}!"
        except asyncio.TimeoutError:
            pass

    return f"⚠️ Selected <code>{chosen['label']}</code> on @{target_bot}, but the source did not deliver a verified file."

# ============================================================================
# 11. 24/7 MULTI-INDUSTRY CRAWLER
# ============================================================================
CRAWLER_MODES = [
    "movie", "anime", "animation", "bollywood", "korean", "turkish",
    "amharic", "horror", "action", "scifi", "crime", "chinese_donghua", "tv"
]

async def fetch_discover_batch(year: int, page: int, media_kind: str) -> list:
    disc, today_str, now_yr = [], current_utc_date_str(), current_utc_year()
    async with aiohttp.ClientSession() as session:
        if TMDB_API_KEY and media_kind != "amharic":
            async with TMDB_SEMAPHORE:
                try:
                    ep = "tv" if media_kind in ("tv", "anime") else "movie"
                    yk, dl = ("first_air_date_year", "first_air_date.lte") if ep == "tv" else ("primary_release_year", "primary_release_date.lte")
                    df = f"&{yk}={year}" + (f"&{dl}={today_str}" if year >= now_yr else "")
                    sp = "&sort_by=popularity.desc" if page == 1 else ("&sort_by=vote_average.desc&vote_count.gte=80" if page == 2 else "&sort_by=vote_average.desc&vote_count.gte=15")
                    em = {
                        "anime": "&with_genres=16&with_original_language=ja",
                        "animation": "&with_genres=16",
                        "bollywood": "&with_original_language=hi|ta|te|ml|kn",
                        "korean": "&with_original_language=ko",
                        "turkish": "&with_original_language=tr",
                        "chinese_donghua": "&with_original_language=zh",
                        "horror": "&with_genres=27|53",
                        "action": "&with_genres=28|12",
                        "scifi": "&with_genres=878|14",
                        "crime": "&with_genres=80|9648"
                    }
                    async with session.get(f"https://api.themoviedb.org/3/discover/{ep}?api_key={TMDB_API_KEY}&language=en-US{df}{sp}{em.get(media_kind, '')}&page={page}", timeout=5) as dr:
                        if dr.status == 200:
                            for it in (await dr.json()).get("results", []):
                                nm = it.get("title") or it.get("name")
                                if nm: disc.append((nm, None if ep == "tv" else year))
                    await asyncio.sleep(0.2)
                except Exception: pass
    return disc

async def auto_discovery_crawler_worker():
    await asyncio.sleep(10.0)
    while True:
        try:
            if not AUTO_DISCOVERY_ENABLED or CURRENT_PIPELINE_ACTIVE or len(TITLE_QUEUE) > 0:
                await asyncio.sleep(5.0); continue
            year, page, kind = get_crawler_progress()
            if kind not in CRAWLER_MODES: kind = "movie"
            queued = False
            for tn, yr in await fetch_discover_batch(year, page, kind):
                ct = normalize_title_key(tn)
                if ct == "unknown" or is_title_crawled_recently(ct, 12): continue
                mark_title_crawled(ct, yr)
                if len(get_existing_resolutions(ct, "MOVIE")) >= 4: continue
                TITLE_QUEUE.append(({
                    "raw": f"{tn} ({yr})" if yr else tn, "title": tn, "year": yr,
                    "mode": "normal", "media_type": "series" if kind in ("tv", "anime") else "movie",
                    "season": None, "episodes": None
                }, True))
                asyncio.create_task(process_queue()); queued = True; break
            if not queued:
                ni = (CRAWLER_MODES.index(kind) + 1) % len(CRAWLER_MODES)
                if ni != 0: save_crawler_progress(year, page, CRAWLER_MODES[ni])
                elif page < 3: save_crawler_progress(year, page + 1, "movie")
                else: save_crawler_progress(year - 1 if year > 1990 else current_utc_year(), 1, "movie")
            await asyncio.sleep(6.0)
        except Exception: await asyncio.sleep(10.0)

# ============================================================================
# 12. AUTONOMOUS QUEUE WORKER (BACKROOM CHANNEL + SMART BOT POOL FALLBACK)
# ============================================================================
async def process_queue():
    global CURRENT_PIPELINE_ACTIVE, ACTIVE_CLEAN_TITLE, ACTIVE_TARGET_YEAR, ACTIVE_EP_TAG, ACTIVE_RES_TAG, SKIP_CURRENT_TITLE
    if CURRENT_PIPELINE_ACTIVE: return
    CURRENT_PIPELINE_ACTIVE = True
    try:
        while TITLE_QUEUE:
            try:
                SKIP_CURRENT_TITLE = False
                cmd, send_init = TITLE_QUEUE.popleft()
                if isinstance(cmd, str): cmd = parse_smart_user_command(cmd)
                q, ty = cmd["title"], cmd.get("year")
                meta = await fetch_meta(q, ty)
                pop = meta.get("public_title") or q
                media_type = cmd.get("media_type") or ("series" if (meta.get("is_series") or cmd.get("season") or cmd.get("episodes")) else "movie")

                ACTIVE_CLEAN_TITLE = normalize_title_key(pop)
                ACTIVE_TARGET_YEAR = ty
                ACTIVE_EP_TAG, ACTIVE_RES_TAG = "", ""
                if ACTIVE_CLEAN_TITLE == "unknown":
                    continue

                # Update conversation context for follow-ups ("Find the 2024 version", "Show me only the available qualities", etc.)
                LAST_CONVERSATION_CONTEXT.update({
                    "title": pop, "year": ty, "media_type": media_type,
                    "season": cmd.get("season"), "episodes": cmd.get("episodes"),
                    "language": cmd.get("language_pref"), "audio": cmd.get("audio_pref"),
                    "quality": cmd.get("quality_pref")
                })

                task_ctx = {
                    "title": q, "public_title": pop, "year": ty, "media_type": media_type,
                    "season": cmd.get("season"), "episodes": cmd.get("episodes"),
                    "mode": cmd.get("mode", "normal"), "quality_pref": cmd.get("quality_pref"),
                    "language_pref": cmd.get("language_pref"), "audio_pref": cmd.get("audio_pref"),
                    "show_qualities_only": bool(cmd.get("show_qualities_only")),
                    "source_channel": cmd.get("source_channel"), "manual": bool(cmd.get("manual"))
                }

                # Auto-fill franchise sequels only during full background archiving (not show_qualities_only)
                if not task_ctx["show_qualities_only"] and not cmd.get("manual"):
                    cat = await fetch_official_catalog(pop)
                    if not cat["seasons"] and len(cat["franchise_movies"]) > 1:
                        for fm in cat["franchise_movies"]:
                            if normalize_title_key(fm) != ACTIVE_CLEAN_TITLE and not is_already_in_any_channel(fm, "MOVIE", "ANY") and not is_title_crawled_recently(fm, 24):
                                mark_title_crawled(fm)
                                TITLE_QUEUE.append(({"raw": fm, "title": fm, "year": None, "mode": "normal", "media_type": "movie", "season": None, "episodes": None}, True))

                outcome = {"status": "NO_RESULT", "verified": 0, "bot": ""}
                searched_sources = []

                # 1) Dedicated Backroom Series Channel workflow when requested (or series fallback)
                if task_ctx.get("source_channel") == "backroom_series":
                    searched_sources.append("Backroom Series Channel")
                    br = await search_backroom_series_channel(pop, task_ctx.get("season"), ty)
                    if br.get("found") and br.get("bot_entity"):
                        if cmd.get("manual"):
                            await client.send_message("me", f"📺 <b>Found in Backroom Series Channel</b> ({br.get('season_clicked')}) ➔ following @{br['bot_entity']}...", parse_mode="HTML")
                        outcome = await run_autonomous_bot_session(br["bot_entity"], task_ctx, initial_msg=br.get("bot_msg"), send_search=False)
                        if outcome.get("status") in ("VERIFIED", "QUALITIES_SHOWN", "BLOCKED", "CANCELED"):
                            if cmd.get("manual") and outcome["status"] == "VERIFIED":
                                await client.send_message("me", f"🏁 <b>Finished:</b> <code>{pop}</code> ({outcome['verified']} verified) | 📋 <b>Remaining:</b> <code>{len(TITLE_QUEUE)}</code>", parse_mode="HTML")
                            await asyncio.sleep(2.0)
                            continue

                # 2) Intelligent Multi-Bot Selection & Automatic Fallback
                excluded = set(cmd.get("exclude_bots") or [])
                forced_bot = cmd.get("bot_entity")
                max_attempts = max(1, len(get_configured_search_bots()))
                for attempt in range(max_attempts):
                    if SKIP_CURRENT_TITLE:
                        outcome["status"] = "CANCELED"
                        break
                    chosen_bot = forced_bot if (attempt == 0 and forced_bot) else select_eligible_search_bot(media_type, exclude_bots=excluded)
                    if not chosen_bot:
                        break
                    excluded.add(chosen_bot.lower())
                    searched_sources.append(f"@{chosen_bot}")
                    LAST_CONVERSATION_CONTEXT["last_bot"] = chosen_bot
                    LAST_CONVERSATION_CONTEXT["tried_bots"] = list(excluded)

                    if cmd.get("manual"):
                        yr_lbl = f" ({ty})" if ty else ""
                        s_lbl = f" • S{task_ctx['season']:02d}" if task_ctx.get("season") else ""
                        await client.send_message("me", f"🔎 <b>Searching @{chosen_bot} for:</b> <code>{pop}{yr_lbl}{s_lbl}</code>...", parse_mode="HTML")

                    outcome = await run_autonomous_bot_session(chosen_bot, task_ctx, initial_msg=None, send_search=(send_init if attempt == 0 else True))
                    st = outcome.get("status")
                    if st in ("VERIFIED", "QUALITIES_SHOWN"):
                        record_bot_outcome(chosen_bot, media_type, success=True)
                        break
                    elif st in ("BLOCKED", "CANCELED"):
                        break
                    else:
                        record_bot_outcome(chosen_bot, media_type, success=False)
                        await asyncio.sleep(1.5)

                # 3) Smart Recovery: if series wasn't found in search bots, also check Backroom Series Channel automatically
                if outcome.get("status") not in ("VERIFIED", "QUALITIES_SHOWN", "BLOCKED", "CANCELED") and media_type == "series" and "Backroom Series Channel" not in searched_sources:
                    searched_sources.append("Backroom Series Channel")
                    br = await search_backroom_series_channel(pop, task_ctx.get("season"), ty)
                    if br.get("found") and br.get("bot_entity"):
                        outcome = await run_autonomous_bot_session(br["bot_entity"], task_ctx, initial_msg=br.get("bot_msg"), send_search=False)

                # 4) Honest Verified Final Report
                st = outcome.get("status")
                if st == "QUALITIES_SHOWN" or st == "BLOCKED" or st == "CANCELED":
                    pass
                elif st == "VERIFIED":
                    await client.send_message("me", f"🏁 <b>Finished:</b> <code>{pop}</code> ({outcome.get('verified', 0)} verified via @{outcome.get('bot')}) | 📋 <b>Remaining:</b> <code>{len(TITLE_QUEUE)}</code>", parse_mode="HTML")
                elif cmd.get("manual"):
                    await client.send_message(
                        "me",
                        f"⚠️ <b>Not Found:</b> <code>{pop}</code>{f' ({ty})' if ty else ''}\n"
                        f"• <b>Checked:</b> <code>{', '.join(searched_sources) or 'No bots configured'}</code>\n"
                        f"• <i>No verified matching files or qualities were returned by these sources.</i>",
                        parse_mode="HTML"
                    )
                await asyncio.sleep(2.0)
            except Exception as e:
                print(f"⚠️ Queue error: {redact_secrets(e)}")
                await asyncio.sleep(2.0)
    finally:
        CURRENT_PIPELINE_ACTIVE, ACTIVE_TARGET_YEAR, ACTIVE_EP_TAG, ACTIVE_RES_TAG = False, None, "", ""

def enqueue_commands_bulk(raw_text: str, send_initial: bool = True, bot_entity: str = None) -> list:
    global SKIP_CURRENT_TITLE
    parsed = []
    for item in reversed(split_bulk_commands(raw_text)):
        cmd = parse_smart_user_command(item)
        cmd["manual"] = True
        if bot_entity: cmd["bot_entity"] = bot_entity
        if cmd["title"] and len(cmd["title"]) >= 2 and normalize_title_key(cmd["title"]) != "unknown":
            TITLE_QUEUE.appendleft((cmd, send_initial))
            parsed.append(cmd)
    if parsed:
        if CURRENT_PIPELINE_ACTIVE:
            SKIP_CURRENT_TITLE = True
            FILE_COMPLETED_EVENT.set()
        asyncio.create_task(process_queue())
    return list(reversed(parsed))

# ============================================================================
# 13. AI COMMANDER EXECUTOR (WITH SAFETY CONFIRMATION) & SAVED MESSAGES HANDLER
# ============================================================================
DESTRUCTIVE_ACTIONS = {"DELETE_CHANNEL", "DELETE_MEDIA", "WIPE_AND_REUPLOAD_CHANNEL"}

async def execute_ai_controller_action(ai_res: dict, event, raw_req: str = "", confirmed: bool = False):
    global SKIP_CURRENT_TITLE, AUTO_DISCOVERY_ENABLED, PENDING_DESTRUCTIVE_ACTION
    act = (ai_res.get("action") or "CHAT_ONLY").upper()
    reply_msg = ai_res.get("reply") or "🤖 Done!"

    # Safety Gate: Never auto-execute destructive / irreversible operations without explicit owner confirmation
    if act in DESTRUCTIVE_ACTIONS and not confirmed:
        PENDING_DESTRUCTIVE_ACTION = {"ai_res": ai_res, "raw_req": raw_req, "expires_at": time.time() + 60.0}
        target_lbl = ai_res.get("target_title") or ai_res.get("target_channel_key") or "target"
        log_audit_event(raw_req, act, "HIGH", "AWAITING_CONFIRMATION")
        await event.reply(
            f"⚠️ <b>Confirmation Required (Destructive Action)</b>\n"
            f"• <b>Action:</b> <code>{act}</code>\n"
            f"• <b>Target:</b> <code>{target_lbl}</code>\n\n"
            f"Reply <code>confirm</code> within 60 seconds to proceed, or <code>cancel</code> to abort.",
            parse_mode="HTML"
        )
        return

    if isinstance(ai_res.get("memory_to_save"), dict) and ai_res["memory_to_save"].get("key"):
        m = ai_res["memory_to_save"]
        save_long_term_memory(m.get("category", "USER_PREFERENCE"), m["key"], m.get("value", ""))
    AI_CHAT_HISTORY.append(f"AI: {reply_msg}")
    log_audit_event(raw_req, act, ai_res.get("risk_level", "LOW"), "EXECUTED")
    await event.reply(f"🧠 {reply_msg}", parse_mode="HTML")

    if act == "STOP_ALL":
        AUTO_DISCOVERY_ENABLED = False
        TITLE_QUEUE.clear()
        SKIP_CURRENT_TITLE = True
        FILE_COMPLETED_EVENT.set()
    elif act == "SELECT_QUALITY_OPTION":
        out = await execute_quality_offer_choice(ai_res.get("quality_choice") or raw_req)
        await event.reply(out, parse_mode="HTML")
    elif act == "RESUME_TASK":
        saved = load_agent_session("last_task")
        if not saved or not saved.get("title"):
            await event.reply("ℹ️ No paused or interrupted task found to resume.", parse_mode="HTML")
            return
        saved["manual"] = True
        TITLE_QUEUE.appendleft((saved, True))
        asyncio.create_task(process_queue())
    elif act == "SWITCH_BOT":
        ctx = LAST_CONVERSATION_CONTEXT
        if not ctx.get("title"):
            await event.reply("ℹ️ Tell me which movie or series you want me to search on another bot.", parse_mode="HTML")
            return
        tried = set(ctx.get("tried_bots") or [])
        if ctx.get("last_bot"):
            tried.add(ctx["last_bot"].lower())
        next_bot = select_eligible_search_bot(ctx.get("media_type") or "any", exclude_bots=tried)
        if not next_bot:
            await event.reply("⚠️ All configured search bots have already been tried for this title.", parse_mode="HTML")
            return
        task = {
            "raw": ctx["title"], "title": ctx["title"], "year": ctx.get("year"),
            "media_type": ctx.get("media_type"), "season": ctx.get("season"),
            "episodes": ctx.get("episodes"), "quality_pref": ctx.get("quality"),
            "language_pref": ctx.get("language"), "audio_pref": ctx.get("audio"),
            "bot_entity": next_bot, "exclude_bots": list(tried), "manual": True
        }
        TITLE_QUEUE.appendleft((task, True))
        if CURRENT_PIPELINE_ACTIVE:
            SKIP_CURRENT_TITLE = True; FILE_COMPLETED_EVENT.set(); await asyncio.sleep(1.5)
        asyncio.create_task(process_queue())
    elif act == "DEDUP_CHANNELS":
        res = await deduplicate_storage_channels(ai_res.get("target_channel_key"))
        await event.reply(f"🧹 <b>Duplicate Cleanup Done:</b> Scanned <code>{res['scanned']}</code> files, deleted <code>{res['deleted']}</code> duplicate pair(s)!", parse_mode="HTML")
    elif act == "SYNC_WEBSITE_BOT":
        arg = ai_res.get("target_channel_key") or "all"
        res = await sync_channels_to_website_bot(arg, 500)
        await event.reply(f"✅ <b>.syncbot Done:</b> Forwarded <code>{res.get('forwarded', 0)}</code> | Dups Deleted: <code>{res.get('dups_deleted', 0)}</code>\n{res.get('files_summary', '')}", parse_mode="HTML")
    elif act == "INSPECT_STORAGE":
        ch_map = load_all_channels_from_db()
        ck = (ai_res.get("target_channel_key") or "").strip().lower()
        scans = [(ck, ch_map[ck])] if ck in ch_map else list(ch_map.items())[:10]
        lines = ["📂 <b>Files Found Inside Your Storage Channels:</b>"]
        for kn, cid in scans:
            try:
                titles = []
                async for m in client.iter_messages(cid, limit=15):
                    if m.video or m.document:
                        t = normalize_title_key(extract_real_filename(m.file.name if m.file else "", m.text or "")).title()
                        if t != "Unknown" and t not in titles: titles.append(t)
                if titles: lines.append(f"• <b>{kn.upper()}</b>: {', '.join(f'<code>{x}</code>' for x in titles[:8])}")
            except Exception: pass
        await event.reply("\n".join(lines) if len(lines) > 1 else "ℹ️ No video files found.", parse_mode="HTML")
    elif act == "WIPE_AND_REUPLOAD_CHANNEL" and ai_res.get("target_channel_key"):
        await event.reply(await wipe_and_reupload_storage_channel(ai_res["target_channel_key"]), parse_mode="HTML")
    elif act == "MANAGE_RULE":
        await event.reply(f"📜 {manage_behavior_rule(ai_res.get('rule_op', 'ADD'), ai_res.get('rule_text', ''), ai_res.get('rule_id'))}", parse_mode="HTML")
    elif act == "SEARCH_ACCOUNT" and ai_res.get("search_query"):
        await event.reply(f"🔍 <b>Account Search:</b>\n{await search_account_intelligence(ai_res['search_query'])}", parse_mode="HTML")
    elif act == "INSPECT_WEBSITE":
        await event.reply(await inspect_website_intelligence(ai_res.get("target_title")), parse_mode="HTML")
    elif act == "SELF_EVOLVE":
        await event.reply(stage_or_register_capability(ai_res.get("cap_name") or "skill", ai_res.get("cap_description") or "", ai_res.get("cap_code") or "def run(): return True"), parse_mode="HTML")
    elif act == "QUEUE_TITLES":
        tasks = ai_res.get("tasks") or []
        if not tasks and ai_res.get("target_title"):
            c = parse_smart_user_command(str(ai_res["target_title"]))
            if str(ai_res.get("target_season") or "").isdigit(): c["season"] = int(ai_res["target_season"])
            tasks = [c]
        names = []
        for t in reversed(tasks):
            if isinstance(t, dict) and t.get("title"):
                t["manual"] = True; t.setdefault("raw", t["title"]); t.setdefault("mode", "normal")
                TITLE_QUEUE.appendleft((t, True))
                names.append(f"{t['title']} (S{t['season']:02d})" if t.get("season") else t["title"])
        if names:
            await event.reply(f"⏳ <b>Starting Search Now:</b> <code>{', '.join(reversed(names))}</code>", parse_mode="HTML")
            if CURRENT_PIPELINE_ACTIVE:
                SKIP_CURRENT_TITLE = True; FILE_COMPLETED_EVENT.set(); await asyncio.sleep(1.5)
            asyncio.create_task(process_queue())
    elif act == "DELETE_MEDIA" and ai_res.get("target_title"):
        await event.reply(f"🗑️ Deleted <code>{await delete_movie_or_series_everywhere(ai_res['target_title'])}</code> post(s).", parse_mode="HTML")
    elif act == "REUPLOAD_MEDIA":
        await event.reply(f"♻️ Re-uploaded <code>{await resync_files_for_website(ai_res.get('target_title'), 8)}</code> file(s).", parse_mode="HTML")
    elif act == "RENAME_ALL_PUBLIC":
        await event.reply(f"✏️ Renamed/Readjusted <code>{await rename_and_readjust_all_channels()}</code> file(s).", parse_mode="HTML")
    elif act == "REBUILD_SERIES_INDEX":
        await event.reply(f"✅ Rebuilt Series Index (1 bot per series): <code>{await rebuild_series_index_channel()}</code> Master Card(s)!", parse_mode="HTML")
    elif act == "RENAME_CHANNEL" and ai_res.get("target_channel_key") and ai_res.get("new_name"):
        await event.reply(await rename_telegram_channel_or_chat(ai_res["target_channel_key"], ai_res["new_name"]), parse_mode="HTML")
    elif act == "DELETE_CHANNEL" and ai_res.get("target_channel_key"):
        m = await resolve_account_channel_target(ai_res["target_channel_key"])
        if len(m) == 1:
            await client(DeleteChannelRequest(channel=m[0][1]))
            await event.reply(f"🗑️ Deleted Channel: <code>{m[0][2]}</code>", parse_mode="HTML")
    elif act == "CRAWLER_CONTROL":
        if ai_res.get("crawler_on") is not None: AUTO_DISCOVERY_ENABLED = bool(ai_res["crawler_on"])
        cy, _, ck = get_crawler_progress()
        save_crawler_progress(int(ai_res.get("crawler_year") or cy), 1, str(ai_res.get("crawler_mode") or ck).lower())
    elif act == "SKIP":
        SKIP_CURRENT_TITLE = True; FILE_COMPLETED_EVENT.set()
    elif act == "CLEAR_QUEUE":
        TITLE_QUEUE.clear()

@client.on(events.NewMessage(outgoing=True))
async def on_outgoing_trigger(event):
    global SKIP_CURRENT_TITLE, AUTO_DISCOVERY_ENABLED, SYNCBOT_STOP, SYNCTURSO_STOP, ME_USER_ID, PENDING_DESTRUCTIVE_ACTION, AUTO_DELETE_SECONDS
    text = (event.message.text or "").strip()
    if not text or text.startswith(("/", "✅", "⏳", "🏁", "⚠️", "🔗", "📋", "🛑", "🔎", "🎬", "🤖", "⚡", "♻️", "🆕", "📖", "🌐", "🧠", "🗑️", "🧹", "✏️", "🔑", "📜", "🧬", "🔍", "⏰", "📡", "📂", "🎞️", "📺", "🎯", "🔄", "▶️", "ℹ️")):
        return
    if ME_USER_ID is None:
        ME_USER_ID = (await client.get_me()).id

    if event.chat_id == ME_USER_ID:
        low = text.lower()

        # Handle pending destructive action confirmation
        if PENDING_DESTRUCTIVE_ACTION:
            if time.time() > PENDING_DESTRUCTIVE_ACTION["expires_at"]:
                PENDING_DESTRUCTIVE_ACTION = None
            elif low in ("confirm", "yes confirm", ".confirm"):
                pending = PENDING_DESTRUCTIVE_ACTION
                PENDING_DESTRUCTIVE_ACTION = None
                await execute_ai_controller_action(pending["ai_res"], event, pending["raw_req"], confirmed=True)
                return
            elif low in ("cancel", "abort", "no"):
                PENDING_DESTRUCTIVE_ACTION = None
                await event.reply("🛑 Destructive action canceled.", parse_mode="HTML")
                return

        if low in (".help", "help", ".admin", "admin"):
            await event.reply(
                "📖 <b>THE BACKROOM AI MOVIE ASSISTANT</b>\n\n"
                "💬 <b>Natural Language Examples:</b>\n"
                "• <i>Find Interstellar</i> / <i>Find the 2024 version</i>\n"
                "• <i>Search the Backroom series channel for Breaking Bad</i>\n"
                "• <i>Show me only the available qualities</i>\n"
                "• <i>Get season 2 in the best quality</i> / <i>Find the English dubbed version</i>\n"
                "• <i>Search another bot</i> / <i>Continue where you stopped</i> / <i>Cancel the current search</i>\n\n"
                "⚙️ <b>Direct Commands:</b>\n"
                "• <code>.syncbot all</code> / <code>.syncbot action</code> / <code>.syncbot stop</code> / <code>.syncbot reset</code>\n"
                "• <code>.syncturso all</code> / <code>.syncturso stop</code>\n"
                "• <code>.dedup</code> / <code>.listfiles</code> / <code>.rebuildindex</code> / <code>.renameall</code>\n"
                "• <code>.autodelete 600</code> (set delivery auto-delete seconds, default 10 min)\n"
                "• <code>.search Title</code> | <code>.auto on/off/2025/bollywood</code> | <code>.repopulate ch</code>\n"
                "• <code>.delete Title</code> | <code>.reupload Title</code> | <code>.addgemini Key</code> | <code>.bots</code> | <code>.status</code> | <code>.skip</code> | <code>.clear</code>",
                parse_mode="HTML"
            )
            return

        if low.startswith(".syncbot"):
            arg = text.split(maxsplit=1)[1].strip() if len(text.split()) > 1 else "all"
            if arg.lower() == "stop":
                SYNCBOT_STOP = True
                await event.reply("🛑 <b>Stopping .syncbot...</b>", parse_mode="HTML")
                return
            if arg.lower() == "reset":
                reset_synced_to_web()
                await event.reply("♻️ <b>Reset .syncbot tracking database!</b>", parse_mode="HTML")
                return
            await event.reply(f"📡 <b>.syncbot Started</b> (<code>{arg}</code>)...", parse_mode="HTML")
            async def _run_syncbot():
                res = await sync_channels_to_website_bot(arg, 500)
                if res.get("ok"):
                    await client.send_message("me", f"✅ <b>.syncbot Complete!</b>\n• Forwarded: <code>{res['forwarded']}</code> | Skipped: <code>{res['skipped']}</code> | Failed: <code>{res['failed']}</code> | Dups Deleted: <code>{res['dups_deleted']}</code>\n{res.get('files_summary', '')}", parse_mode="HTML")
                else:
                    await client.send_message("me", f"⚠️ <b>.syncbot:</b> {res.get('msg')}", parse_mode="HTML")
            asyncio.create_task(_run_syncbot())
            return

        if low.startswith(".syncturso"):
            arg = text.split(maxsplit=1)[1].strip() if len(text.split()) > 1 else "all"
            if arg.lower() == "stop":
                SYNCTURSO_STOP = True
                await event.reply("🛑 <b>Stopping .syncturso...</b>", parse_mode="HTML")
                return
            await event.reply(f"⚡ <b>Full Bulk Sync Started</b> (<code>{arg}</code>)\n<i>Syncing ALL files to Cloudflare D1 + Turso backup...</i>", parse_mode="HTML")
            async def _run_turso():
                res = await bulk_sync_channels_to_turso(arg, None)
                if res.get("ok"):
                    await client.send_message("me", f"✅ <b>.syncturso Complete!</b>\n• Mode: <code>{res.get('mode')}</code>\n• Channels: <code>{res['channels']}</code>\n• Unique Titles: <code>{res['titles']}</code>\n• Indexed Files: <code>{res['files']}</code>\n• Batches OK: <code>{res['batches']}</code> | Errors: <code>{res.get('errors', 0)}</code>", parse_mode="HTML")
                else:
                    await client.send_message("me", f"⚠️ <b>.syncturso:</b> {res.get('msg')}", parse_mode="HTML")
            asyncio.create_task(_run_turso())
            return

        if low.startswith(".autodelete"):
            parts = text.split()
            if len(parts) >= 2 and parts[1].isdigit():
                AUTO_DELETE_SECONDS = max(60, int(parts[1]))
                await event.reply(f"⏳ <b>Delivery Auto-Delete Timer Updated:</b> <code>{AUTO_DELETE_SECONDS}s</code> ({round(AUTO_DELETE_SECONDS / 60)} min)", parse_mode="HTML")
            else:
                await event.reply(f"⏳ <b>Current Auto-Delete Timer:</b> <code>{AUTO_DELETE_SECONDS}s</code> ({round(AUTO_DELETE_SECONDS / 60)} min)", parse_mode="HTML")
            return

        if low.startswith(".dedup"):
            arg = text.split(maxsplit=1)[1].strip() if len(text.split()) > 1 else "all"
            await event.reply(f"🧹 <b>Scanning for duplicate pairs in <code>{arg}</code> & auto-deleting extras...</b>", parse_mode="HTML")
            res = await deduplicate_storage_channels(arg)
            await event.reply(f"✅ <b>Duplicate Cleanup Finished:</b> Scanned <code>{res['scanned']}</code> files across <code>{res['channels']}</code> channels, auto-deleted <code>{res['deleted']}</code> duplicate(s)!", parse_mode="HTML")
            return

        if low.startswith(".listfiles"):
            arg = text.split(maxsplit=1)[1].strip() if len(text.split()) > 1 else ""
            await execute_ai_controller_action({"action": "INSPECT_STORAGE", "reply": "Scanning your storage channels...", "target_channel_key": arg}, event, text)
            return

        if low.startswith((".repopulate ", ".wipeandreupload ")):
            tch = text.split(maxsplit=1)[1].strip()
            await event.reply(f"♻️ <b>Wiping & re-uploading <code>{tch}</code>...</b>", parse_mode="HTML")
            await event.reply(await wipe_and_reupload_storage_channel(tch, False), parse_mode="HTML")
            return

        if low.startswith(".redownloadchannel "):
            tch = text.split(maxsplit=1)[1].strip()
            await event.reply(await wipe_and_reupload_storage_channel(tch, True), parse_mode="HTML")
            return

        if low.startswith((".search ", ".get ", ".s ")):
            added = enqueue_commands_bulk(text, True)
            if added:
                await event.reply("⏳ <b>Queued Search:</b> " + ", ".join(f"<code>{c['title']}</code>" for c in added[:10]), parse_mode="HTML")
            return

        if low.startswith(".auto") or low.startswith("auto "):
            if "off" in low: AUTO_DISCOVERY_ENABLED = False; await event.reply("🤖 <b>Auto-Crawler OFF 🔴</b>", parse_mode="HTML"); return
            if "on" in low: AUTO_DISCOVERY_ENABLED = True; await event.reply("🤖 <b>Auto-Crawler ON 🟢</b>", parse_mode="HTML"); return
            ym = re.search(r"\b(19[5-9]\d|20[0-3]\d)\b", low); cy, _, ck = get_crawler_progress()
            for mn in CRAWLER_MODES:
                if mn in low: ck = mn; break
            save_crawler_progress(int(ym.group(1)) if ym else cy, 1, ck); AUTO_DISCOVERY_ENABLED = True
            await event.reply(f"🤖 <b>Auto-Crawler set to:</b> <code>{int(ym.group(1)) if ym else cy} • {ck.upper()}</code>", parse_mode="HTML")
            return

        if low.startswith((".delete ", ".rm ")):
            q = text.split(maxsplit=1)[1].strip()
            await event.reply(f"🗑️ Deleted <code>{await delete_movie_or_series_everywhere(q)}</code> post(s) for <code>{q}</code>.", parse_mode="HTML")
            return

        if low.startswith((".reupload", ".resync")):
            q = text.split(maxsplit=1)[1].strip() if len(text.split()) > 1 else None
            await event.reply(f"♻️ Re-uploaded <code>{await resync_files_for_website(q, 8)}</code> item(s) cleanly!", parse_mode="HTML")
            return

        if low in (".renameall", ".readjust"):
            await event.reply(f"✏️ Renamed & Readjusted <code>{await rename_and_readjust_all_channels()}</code> file(s)!", parse_mode="HTML")
            return

        if low in (".rebuildindex", ".fixindex"):
            await event.reply(f"✅ Rebuilt Series Index (1 bot per series): <code>{await rebuild_series_index_channel()}</code> Series Card(s)!", parse_mode="HTML")
            return

        if low.startswith(".addgemini"):
            tk = add_backup_gemini_key(text.split(maxsplit=1)[1] if len(text.split()) > 1 else "")
            DISCOVERED_GEMINI_MODELS.clear()
            await event.reply(f"🔑 <b>Gemini Key Pool Updated:</b> <code>{tk}</code> active key(s)!", parse_mode="HTML")
            return

        if low in (".rules", ".channels", ".bots", ".status", ".queue", ".skip", ".clear", ".approve"):
            if low == ".skip":
                SKIP_CURRENT_TITLE = True; FILE_COMPLETED_EVENT.set()
                await event.reply("🛑 Skipped current title.", parse_mode="HTML")
            elif low == ".clear":
                c = len(TITLE_QUEUE); TITLE_QUEUE.clear()
                await event.reply(f"🛑 Cleared {c} items.", parse_mode="HTML")
            elif low == ".rules":
                rs = "\n".join(f"• #{r[0]}: {r[1]}" for r in get_active_behavior_rules()) or "<i>None</i>"
                await event.reply(f"📜 <b>Permanent Rules:</b>\n{rs}", parse_mode="HTML")
            elif low == ".channels":
                await sync_created_channels_from_dialogs()
                await event.reply("📋 <b>Channels:</b>\n" + "\n".join(f"• <b>{k.upper()}:</b> <code>{v}</code>" for k, v in sorted(load_all_channels_from_db().items())), parse_mode="HTML")
            elif low == ".bots":
                bl = [f"• Delivery Bot #{i+1} ({b['role'].upper()}): @{b['username']}" for i, b in enumerate(BOT_POOL)]
                if WEBSITE_BOT_USERNAME: bl.append(f"• Website Bot: @{WEBSITE_BOT_USERNAME} (Protected ✅)")
                bl.append(f"• Search Bot Pool: {', '.join('@' + u for u in get_configured_search_bots())}")
                await event.reply("🤖 <b>Bots:</b>\n" + "\n".join(bl), parse_mode="HTML")
            elif low == ".approve":
                conn = sqlite3.connect("storage_index.db"); conn.execute("UPDATE custom_capabilities SET active=1"); conn.commit(); conn.close()
                await event.reply("✅ Approved pending AI skills!", parse_mode="HTML")
            else:
                cy, _, ck = get_crawler_progress()
                await event.reply(
                    f"📋 <b>Status:</b> Active=<code>{ACTIVE_CLEAN_TITLE or 'Idle'}</code> | Queue=<code>{len(TITLE_QUEUE)}</code> | "
                    f"Auto=<code>{'ON' if AUTO_DISCOVERY_ENABLED else 'OFF'}</code> ({cy} {ck}) | AutoDelete=<code>{round(AUTO_DELETE_SECONDS / 60)}m</code> | "
                    f"Gemini=<code>{len(GEMINI_KEYS)}</code> (<code>{LAST_GEMINI_ERROR}</code>) | SyncBot=<code>{'RUNNING' if SYNCBOT_RUNNING else 'IDLE'}</code>",
                    parse_mode="HTML"
                )
            return

        # Natural Conversational Chat -> THE BACKROOM AI MOVIE ASSISTANT
        clean_p = re.sub(r"^\.ai\s+", "", text, flags=re.I).strip()
        AI_CHAT_HISTORY.append(f"Owner: {clean_p}")
        ai_res = await gemini_interactive_agent(clean_p)
        if ai_res:
            await execute_ai_controller_action(ai_res, event, clean_p)
        return

    # Manual trigger inside any configured search bot chat
    chat = await event.get_chat()
    chat_uname = (getattr(chat, "username", "") or "").lower()
    if chat_uname in {b.lower() for b in get_configured_search_bots()} and not CURRENT_PIPELINE_ACTIVE:
        enqueue_commands_bulk(text, False, chat_uname)

# ============================================================================
# 14. 24/7 KEEP-ALIVE & MAIN ENTRYPOINT
# ============================================================================
async def keep_alive_worker():
    url = RENDER_EXTERNAL_URL or f"http://127.0.0.1:{PORT}/"
    while True:
        await asyncio.sleep(600)
        try:
            async with aiohttp.ClientSession() as s: await s.get(url, timeout=10)
        except Exception: pass

async def handle_ping(request):
    cy, cp, ck = get_crawler_progress()
    return web.json_response({
        "status": "online",
        "system": "THE BACKROOM AI MOVIE ASSISTANT",
        "syncbot_running": SYNCBOT_RUNNING,
        "auto_delete_seconds": AUTO_DELETE_SECONDS,
        "search_bots": len(get_configured_search_bots()),
        "delivery_bots": len(BOT_POOL),
        "gemini_status": LAST_GEMINI_ERROR,
        "crawler": f"{cy} {ck} P{cp}",
        "queue": len(TITLE_QUEUE)
    })

async def main():
    global ME_USER_ID
    app = web.Application(); app.router.add_get("/", handle_ping)
    runner = web.AppRunner(app); await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    if not SESSION_STRING: print("❌ Missing SESSION_STRING!"); return
    await client.start()
    ME_USER_ID = (await client.get_me()).id
    await sync_created_channels_from_dialogs()
    await init_all_delivery_bots()
    asyncio.create_task(auto_delete_worker())
    asyncio.create_task(keep_alive_worker())
    asyncio.create_task(auto_discovery_crawler_worker())
    print(f"🚀 THE BACKROOM AI MOVIE ASSISTANT LIVE! Gemini Keys: {len(GEMINI_KEYS)} | Delivery Bots: {len(BOT_POOL)} | Search Pool: {get_configured_search_bots()} | AutoDelete: {AUTO_DELETE_SECONDS}s")
    await client.run_until_disconnected()

if __name__ == "__main__":
    loop.run_until_complete(main())
