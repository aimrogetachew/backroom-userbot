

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
from telethon.tl.functions.messages import ImportChatInviteRequest, ToggleNoForwardsRequest
from telethon.tl.types import ChatAdminRights

# ============================================================================
# 1. CONFIGURATION, SECRET REDACTION & BOT POOLS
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
EXTRA_MOVIE_BOTS = [b.lstrip("@").strip() for b in os.environ.get("MOVIE_BOTS", "").split(",") if b.lstrip("@").strip()]
SERIES_INDEX_CHANNEL = int(os.environ.get("SERIES_INDEX_CHANNEL", "0"))
BACKROOM_SERIES_CHANNEL = os.environ.get("BACKROOM_SERIES_CHANNEL", "thebackroomseries").lstrip("@").strip()
AUTO_DELETE_SECONDS = max(60, int(os.environ.get("AUTO_DELETE_SECONDS", "600")))
PORT = int(os.environ.get("PORT", 10000))
MAX_STORAGE_CHANNELS = 35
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
    "amharic_dubbed": "Vault • Amharic Dubbed Movies (በትርጉም)",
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
    "hindi": "🇮🇳", "english": "🌎", "series": "📺", "amharic": "🇪🇹", "amharic_dubbed": "🎙️🇪🇹",
    "korean": "🇰🇷", "horror": "👻", "action": "💥", "anime": "⛩", "animation": "🧸",
    "upcoming": "🔔", "turkish": "🇹🇷", "scifi": "🚀", "thriller": "🔪", "comedy": "😂",
    "romance": "❤️", "crime": "🕵️", "fantasy": "🐉", "mystery": "🧩", "adventure": "🧭",
    "documentary": "🌍", "family": "👨‍👩‍👧", "war_history": "⚔️", "south_indian": "🌴",
    "chinese_donghua": "🏮", "european": "🏰", "classic_90s": "📼", "franchise_vault": "🏆", "other": "🎬"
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
    "minions monsters": "Minions & Monsters", "raj kumarr": "R... Rajkumar"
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
AD_PROMO_WORDS = [
    "adult channel", "click here for our", "18+", "🔞", "sponsor", "promo",
    "casino", "betting", "1xbet", "earn money", "free bonus", "vip group"
]

client = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH, loop=loop)

FILE_COMPLETED_EVENT = asyncio.Event()
LAST_DELIVERED_MEDIA = {}
CAPTURED_FILES, META_CACHE = set(), {}
TITLE_QUEUE, AI_CHAT_HISTORY = deque(), deque(maxlen=26)
BOT_POOL, BOT_RR_INDEX, GEMINI_KEY_INDEX = [], 0, 0
OMDB_CALL_DAY, OMDB_CALL_COUNT, OMDB_DAILY_SAFE_LIMIT = "", 0, 900
GEMINI_CALL_COUNT = 0
TMDB_SEMAPHORE, GEMINI_SEMAPHORE = asyncio.Semaphore(3), asyncio.Semaphore(1)

CURRENT_PIPELINE_ACTIVE = False
SKIP_CURRENT_TITLE = False
AUTO_DISCOVERY_ENABLED = True
AUTO_CREATE_CHANNELS = True
SYNCBOT_RUNNING, SYNCBOT_STOP = False, False
SYNCTURSO_RUNNING, SYNCTURSO_STOP = False, False
ME_USER_ID = None

ACTIVE_CLEAN_TITLE, ACTIVE_TARGET_YEAR, ACTIVE_SEASON_TAG, ACTIVE_EP_TAG, ACTIVE_RES_TAG = "", None, "S01", "", ""
ACTIVE_QUALITY_OFFER = None
PENDING_DESTRUCTIVE_ACTION = None
LAST_CONTEXT = {
    "title": None, "year": None, "media_type": None, "seasons": None,
    "episodes": None, "language": None, "audio": None, "quality": None,
    "last_bot": None, "tried_bots": []
}

def current_utc_year() -> int: return datetime.now(timezone.utc).year
def current_utc_date_str() -> str: return datetime.now(timezone.utc).strftime("%Y-%m-%d")

def redact_secrets(text: str) -> str:
    s = str(text or "")
    s = re.sub(r"\b\d{7,12}:[A-Za-z0-9_-]{25,}\b", "[REDACTED_BOT_TOKEN]", s)
    s = re.sub(r"\bAIza[A-Za-z0-9_-]{20,}\b", "[REDACTED_GEMINI_KEY]", s)
    for sec in (API_HASH, SESSION_STRING, WEBSITE_BOT_TOKEN, TURSO_AUTH_TOKEN, TMDB_API_KEY, OMDB_API_KEY, WEBHOOK_SECRET):
        if sec and len(sec) >= 8 and sec in s: s = s.replace(sec, "[REDACTED]")
    for tok in RAW_BOT_TOKENS + GEMINI_KEYS:
        if tok and len(tok) >= 8 and tok in s: s = s.replace(tok, "[REDACTED]")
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
# 2. TITLE NORMALIZER, FUZZY MATCHER & DYNAMIC QUALITY PARSER
# ============================================================================
JUNK_PREFIX_RE = re.compile(
    r"^(?:\s*(?:\[(?:CF|MFA|CC|SO|AE|PSA|YTS|RARBG|PAHE|DFBC|TOONWORLD4ALL|[^\]]{1,16})\]|"
    r"\b(?:DFBC|Toonworld4all|Toonworld|KatmovieHD|Vegamovies|MoviesMod|Filmyzilla|HDHub4u|18\+)\b|"
    r"@[A-Za-z0-9_]+|S\d{1,2}E\d{1,3}\s*[\-–:]\s*))+", re.I
)
JUNK_TOKENS_RE = re.compile(
    r"\b(?:Linkz|Multi\s*Aud(?:io)?|Dual\s*Aud(?:io)?|ESub|MSub|UNCUT|EXTENDED|REMASTERED|"
    r"BluRay|BDRip|BRRip|WEB-?DL|WEBRip|HDRip|DVDRip|CAMRip|HDTS|HDR10\+?|HDR|DV|Dolby\s*Vision|"
    r"NF|AMZN|DSNP|Pahe|PSA|YTS|RARBG|BONE|GalaxyRG|DFBC|Toonworld4all|Toonworld|KatmovieHD|"
    r"Vegamovies|MoviesMod|Filmyzilla|HDHub4u|MKV|MP4|AVI|HEVC|x265|x264|h265|h264|AV1|VP9|"
    r"10Bit|8Bit|6CH|8CH|AAC\d*(?:[\.\s]\d)?|DDP\d*(?:[\.\s]\d)?|AC3|Atmos|Dubbed|Dub|Series)\b.*$", re.I
)
AMHARIC_JUNK_RE = re.compile(r"(?:በጥራት|በይሳቅ|በትርጉም|ትርጉም|ምርጥ\s*ፊልም|አዳዲስ|ፊልሞችን|ህንድ\s*ፊልም|አማርኛ\s*ፊልም|Share)", re.I)
ROMAN_MAP = {" ii": " 2", " iii": " 3", " iv": " 4", " v": " 5", " vi": " 6"}

def strip_emojis_and_diacritics(text: str) -> str:
    s = unicodedata.normalize("NFKD", str(text or ""))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f]+", " ", s)

def extract_year_from_text(text: str):
    m = re.search(r"\b(19[5-9]\d|20[0-3]\d)\b", text or "")
    return int(m.group(1)) if m else None

def strip_uploader_and_junk(raw_str: str) -> str:
    s = re.sub(r"https?://\S+|t\.me/\S+|@[A-Za-z0-9_]+|\b09\d{8}\b|\b\+251\d{9}\b", " ", str(raw_str or ""))
    s = re.sub(r"\.(?:mkv|mp4|avi|mov|wmv|flv|webm|m4v|jpg|jpeg|png|webp)$", "", s, flags=re.I)
    s = JUNK_PREFIX_RE.sub(" ", s).strip()
    return re.sub(r"\[(?:CF|MFA|CC|SO|AE|PSA|YTS|RARBG|PAHE|DFBC|TOONWORLD4ALL)\]", " ", s, flags=re.I).strip()

def clean_for_movie_lookup(raw_name: str) -> str:
    s = strip_uploader_and_junk(raw_name)
    s = AMHARIC_JUNK_RE.sub(" ", s)
    s = re.sub(r"[\u1200-\u137F]+", " ", s)  # strip Ethiopic noise when extracting Latin movie title
    s = re.sub(r"\(\s*\d{4}\s*\)|\[\s*\d{4}\s*\]", " ", s)
    s = re.sub(r"[._\-·•]+", " ", s).strip()
    s = JUNK_TOKENS_RE.sub("", s).strip()
    return re.sub(r"\s+", " ", s).strip()

def normalize_title_key(title: str) -> str:
    s = strip_emojis_and_diacritics(strip_uploader_and_junk(title))
    s = AMHARIC_JUNK_RE.sub(" ", s)
    s = re.sub(r"['’`]", "", s)
    s = re.sub(r"\s*&\s*", " and ", s)
    s = re.sub(r"[._\-·•|:]+", " ", s).strip()
    s = re.sub(r"^[^\w\u1200-\u137F]+", "", s).strip()
    s = re.sub(r"^(?:S\d{1,2}E\d{1,3}|E\d{1,3})\s+", "", s, flags=re.I).strip()
    s = re.sub(r"\b\d{1,2}\s*Seasons?\b.*$", "", s, flags=re.I).strip()
    cut_m = re.search(
        r"^(.{2,}?)\s+\b(?:19[5-9]\d|20[0-3]\d|S\d{1,2}E\d{1,3}|S\d{1,2}M\d{1,2}|M0*\d+|S\d{1,2}|Season\s*\d+|E\d{1,3}|EP\.?\s*\d+|"
        r"144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|4K|8K|BluRay|WEB-?DL|WEBRip|HDRip|DVDRip|CAMRip|HDTS|Series)\b",
        s, flags=re.I
    )
    if cut_m and not re.fullmatch(r"\d{4}", cut_m.group(1).strip()):
        s = cut_m.group(1)
    s = JUNK_TOKENS_RE.sub("", s)
    out_s = re.sub(r"[^a-zA-Z0-9\u1200-\u137F]+", " ", s).strip().lower()
    for rom, num in ROMAN_MAP.items():
        if out_s.endswith(rom) or f"{rom} " in out_s: out_s = out_s.replace(rom, num)
    out_s = re.sub(r"\s+\b(?:108|72|48|36)\b$", "", out_s).strip()
    if out_s in FRANCHISE_ALIASES: out_s = FRANCHISE_ALIASES[out_s].lower()
    if not out_s or re.fullmatch(r"\d{1,2}", out_s): return "unknown"
    return out_s

def _translit_key(s: str) -> str:
    t = re.sub(r"^the\s+", "", normalize_title_key(s))
    t = t.replace("ph", "f").replace("ck", "k").replace("q", "k").replace("ae", "e").replace("ou", "u")
    t = re.sub(r"(.)\1+", r"\1", t)
    return re.sub(r"[^a-z0-9\u1200-\u137F]", "", t)

def make_slug_key(title: str) -> str:
    raw = re.sub(r"[^a-z0-9]+", "", normalize_title_key(title))[:22]
    return raw or hashlib.sha1((title or "show").encode("utf-8")).hexdigest()[:12]

def detect_series_signal(text: str) -> bool:
    t = (text or "").lower()
    # Explicitly exclude movie-special codes like "S06M01" or "The Movie"
    if re.search(r"\b(?:the\s+movie|s\d{1,2}m\d{1,2}|m0*\d+\b)\b", t):
        return False
    return bool(
        "📺" in (text or "")
        or re.search(r"(?:·|\•|\||\-)\s*series\b|\b(?:s0*\d{1,2}\s*e0*\d{1,3}|s0*\d{1,2}\b|season\s*0*\d+|\d{1,2}\s*seasons?|complete\s*series|tv\s*series|web\s*series|eps?\b|episodes?)\b", t)
    )

def score_title_match(candidate_text: str, target_title: str, target_year: int = None, expected_media_type: str = None) -> float:
    """
    Universal title similarity + release-year + movie/series scorer.
    Crucial fix for Hislordship Movies: "Teen Wolf · Series" has NO year in its label,
    so when searching for a series with year=2011, a year-less Series button is ALLOWED & BOOSTED,
    while conflicting-year buttons like "Teen Wolf (1985)" or "Teen Wolf The Movie (2023)" are rejected!
    """
    cand_years = [int(y) for y in re.findall(r"\b(19[5-9]\d|20[0-3]\d)\b", candidate_text or "")]
    if target_year and cand_years and target_year not in cand_years:
        return 0.0

    norm_target = normalize_title_key(target_title)
    norm_cand = normalize_title_key(candidate_text)
    if not norm_target or not norm_cand or norm_target == "unknown" or norm_cand == "unknown":
        return 0.0

    # Reject sequel number mismatches (e.g. "Teen Wolf" != "Teen Wolf Too" / "Frozen 2")
    t_nums = re.findall(r"\b\d+\b", norm_target)
    c_nums = [n for n in re.findall(r"\b\d+\b", norm_cand) if not (1950 <= int(n) <= 2039)]
    if t_nums != c_nums:
        return 0.0

    ct, cc = norm_target.replace(" ", ""), norm_cand.replace(" ", "")
    tt, tc = _translit_key(norm_target), _translit_key(norm_cand)
    score = 0.0
    if ct == cc: score = 92.0
    elif tt == tc and len(tt) >= 4: score = 88.0
    else:
        best_r = max(difflib.SequenceMatcher(None, norm_target, norm_cand).ratio(), difflib.SequenceMatcher(None, tt, tc).ratio())
        stop = {"the", "a", "an", "of", "and", "in", "to", "for", "part", "movie", "series"}
        tws = [w for w in norm_target.split() if w not in stop and len(w) > 1] or norm_target.split()
        cws = [w for w in norm_cand.split() if w not in stop and len(w) > 1] or norm_cand.split()
        matched = sum(1 for tw in tws if any(tw == cw or difflib.SequenceMatcher(None, tw, cw).ratio() >= 0.84 for cw in cws))
        cov = matched / max(1, len(tws))
        extra_pen = max(0, len(cws) - len(tws)) * 12.0
        if cov >= 1.0 and best_r >= 0.70: score = max(60.0, 86.0 - extra_pen)
        elif best_r >= 0.85 and abs(len(ct) - len(cc)) <= 3: score = best_r * 84.0
        else: return 0.0

    if target_year and target_year in cand_years: score += 8.0
    cand_is_series = detect_series_signal(candidate_text)
    if expected_media_type == "series":
        score += 18.0 if cand_is_series else -28.0
    elif expected_media_type == "movie":
        score += 6.0 if not cand_is_series else -24.0
    return max(0.0, min(110.0, score))

def is_strict_title_and_year_match(candidate_text: str, target_title: str, target_year: int = None, expected_media_type: str = None) -> bool:
    return score_title_match(candidate_text, target_title, target_year, expected_media_type) >= 60.0

def extract_resolution_tag(text: str, default_res: str = "") -> str:
    m = re.search(r"\b(144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|4K|UHD|8K)\b", text or "", re.I)
    if not m: return default_res.upper() if default_res else ""
    v = m.group(1).upper()
    return "2160P" if v in ("4K", "UHD") else v

def extract_audio_tier(text: str, num_langs: int = 1) -> int:
    t = (text or "").lower()
    if num_langs >= 3 or re.search(r"\b(multi\s*audio|multi\s*aud|multi\s*dub|multi)\b", t): return 3
    if num_langs == 2 or re.search(r"\b(dual\s*audio|dual\s*aud|dual\s*dub|dual|hin[\s\-\+]+eng|eng[\s\-\+]+hin)\b", t): return 2
    return 1

def parse_quality_descriptor(text: str) -> dict:
    raw = (text or "").strip()
    if not raw: return None
    res = extract_resolution_tag(raw, "")
    source = next((lbl for pat, lbl in [
        (r"\b(?:bluray|bdrip|brrip|remux)\b", "BluRay"), (r"\bweb-?dl\b", "WEB-DL"),
        (r"\bwebrip\b", "WEBRip"), (r"\bhdrip\b", "HDRip"), (r"\bdvdrip\b", "DVDRip"),
        (r"\b(?:camrip|hdcam|cam)\b", "CAM"), (r"\b(?:hdts|telesync)\b", "HDTS")
    ] if re.search(pat, raw, re.I)), "")
    hdr = next((lbl for pat, lbl in [
        (r"\bdolby\s*vision\b|\bdovi\b|\bdv\b", "DV"), (r"\bhdr10\+", "HDR10+"),
        (r"\bhdr10\b", "HDR10"), (r"\bhdr\b", "HDR")
    ] if re.search(pat, raw, re.I)), "")
    codec = "x265" if re.search(r"\b(x265|h\.?265|hevc)\b", raw, re.I) else ("x264" if re.search(r"\b(x264|h\.?264|avc)\b", raw, re.I) else ("AV1" if re.search(r"\bav1\b", raw, re.I) else ("VP9" if re.search(r"\bvp9\b", raw, re.I) else "")))
    ten_bit = bool(re.search(r"\b10\s*-?bit\b", raw, re.I))
    langs = [n for pat, n in [
        (r"\b(?:english|eng)\b", "English"), (r"\b(?:hindi|hin)\b", "Hindi"),
        (r"\b(?:japanese|jap|jpn)\b", "Japanese"), (r"\b(?:korean|kor)\b", "Korean"),
        (r"\b(?:tamil|tam)\b", "Tamil"), (r"\b(?:telugu|tel)\b", "Telugu"),
        (r"\b(?:turkish|tur)\b", "Turkish"), (r"\b(?:amharic|amh|ትርጉም|በትርጉም)\b", "Amharic")
    ] if re.search(pat, raw, re.I)]
    audio_tier = extract_audio_tier(raw, len(langs))
    is_dub = bool(re.search(r"\bdub(?:bed)?\b|በትርጉም|ትርጉም", raw, re.I))
    is_sub = bool(re.search(r"\b(?:esub|msub|subbed|subtitles?)\b", raw, re.I))
    audio_tag = "Multi-Audio" if audio_tier == 3 else ("Dual-Audio" if audio_tier == 2 else (f"{langs[0]} Dub" if (is_dub and langs) else ("Dubbed" if is_dub else ("/".join(langs[:2]) if langs else ("Sub" if is_sub else "")))))
    if not any([res, source, hdr, codec, audio_tag]): return None

    parts = [p for p in [("4K 2160p" if res == "2160P" else res.lower()) if res else "", source, hdr, (f"{codec} 10bit" if ten_bit and codec else (codec or ("10bit" if ten_bit else ""))), audio_tag] if p]
    display_label = " ".join(parts).strip()
    key_parts = [res or "STD", re.sub(r"[^A-Z0-9]+", "", source.upper()) if source else "", re.sub(r"[^A-Z0-9]+", "", hdr.upper()) if hdr else "", codec.upper() if codec else "", "10BIT" if ten_bit else "", "MULTI" if audio_tier == 3 else ("DUAL" if audio_tier == 2 else (re.sub(r"[^A-Z0-9]+", "", audio_tag.upper())[:10] if audio_tag else ""))]
    variant_key = "_".join(p for p in key_parts if p)
    rank = RESOLUTION_RANK.get(res, 0) * 100 + (45 if source == "BluRay" else (35 if source == "WEB-DL" else (20 if source else 0))) + (25 if hdr else 0) + (12 if codec in ("x265", "AV1") else (10 if codec else 0)) + (30 if audio_tier == 3 else (20 if audio_tier == 2 else 0))
    return {"resolution": res, "source": source, "hdr": hdr, "codec": codec, "ten_bit": ten_bit, "audio_tier": audio_tier, "audio_tag": audio_tag, "languages": langs, "is_dub": is_dub, "is_sub": is_sub, "variant_key": variant_key, "display_label": display_label, "rank": rank}

def extract_movie_variant_key(text: str, res_tag: str = "", audio_tier: int = 1) -> str:
    d = parse_quality_descriptor(text)
    if d and d.get("variant_key"): return d["variant_key"]
    r = (res_tag or extract_resolution_tag(text, "STD") or "STD").upper()
    aud = "MULTI" if audio_tier == 3 else ("DUAL" if audio_tier == 2 else "STD")
    codec = "X265" if any(k in (text or "").upper() for k in ["HEVC", "X265", "H265"]) else "X264"
    return f"{r}_{codec}_{aud}"

def format_variant_key_human(variant_key: str, res_tag: str = "") -> str:
    vk = (variant_key or res_tag or "").strip().upper()
    tokens = [t for t in vk.split("_") if t and t != "STD"]
    if not tokens: return (res_tag or "Standard").upper()
    out = []
    for tok in tokens:
        if tok == "2160P": out.append("4K 2160p")
        elif re.fullmatch(r"\d{3,4}P", tok): out.append(tok.lower())
        elif tok in ("X264", "X265", "HEVC", "AV1", "VP9"): out.append(tok.lower() if tok.startswith("X") else tok)
        elif tok == "WEBDL": out.append("WEB-DL")
        elif tok == "BLURAY": out.append("BluRay")
        elif tok == "MULTI": out.append("Multi-Audio")
        elif tok == "DUAL": out.append("Dual-Audio")
        elif tok == "10BIT": out.append("10-Bit")
        else: out.append(tok.title())
    return " ".join(out)

def extract_season_ep_tag(text: str, default_season: str = "S01") -> str:
    if re.search(r"\bS\d{1,2}M\d{1,2}\b", text or "", re.I): return "MOVIE"
    s_m = re.search(r"\b(?:S|Season\s*)0*(\d{1,2})\b", text or "", re.I)
    e_m = re.search(r"\b(?:E|EP\.?|Episode\s*)0*(\d{1,3})\b", text or "", re.I)
    s_tag = f"S{int(s_m.group(1)):02d}" if s_m else default_season.upper()
    return f"{s_tag}E{int(e_m.group(1)):02d}" if e_m else "MOVIE"

def parse_smart_user_command(raw_text: str) -> dict:
    text = re.sub(r"^\.(?:search|get|ai|s)\s+", "", (raw_text or "").strip(), flags=re.I).strip()
    text = re.sub(r"^[\d\-\*\•\.]+\s*", "", text).strip(" ,.;:")
    mode, seasons, target_episodes = "normal", [], set()
    media_type, quality_pref, language_pref, audio_pref = None, None, None, None
    show_qualities_only, source_channel = False, None

    if re.search(r"\b(?:only\s+(?:the\s+)?available\s+qualit|show\s+(?:me\s+)?(?:only\s+)?(?:the\s+)?(?:available\s+)?qualit)\w*\b", text, re.I):
        show_qualities_only = True
    if re.search(r"\b(?:backroom\s+series|series\s+channel)\b", text, re.I):
        source_channel, media_type = "backroom_series", "series"
    if re.search(r"\bbest\s+quality\b", text, re.I): quality_pref = "best"
    else:
        qm = re.search(r"\b(144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|4K)(?:\s+(x264|x265|hevc|av1))?\b", text, re.I)
        if qm: quality_pref = qm.group(0).strip()
    for pat, nm in [(r"\benglish\b", "english"), (r"\bhindi\b", "hindi"), (r"\bjapanese\b", "japanese"), (r"\bkorean\b", "korean"), (r"\bamharic\b", "amharic"), (r"\bturkish\b", "turkish")]:
        if re.search(pat, text, re.I): language_pref = nm; break
    if re.search(r"\b(?:dubbed|dub)\b", text, re.I): audio_pref = "dubbed"
    elif re.search(r"\bdual\s*audio\b", text, re.I): audio_pref = "dual"
    elif re.search(r"\bmulti\s*audio\b", text, re.I): audio_pref = "multi"

    # Multi-season extraction: "seasons 3,4,5,6", "S03-S06", "S03"
    s_list_m = re.search(r"\b(?:seasons?|s)\s*0*(\d{1,2})(?:\s*(?:,|and|&|\-|to)\s*0*(\d{1,2}))+", text, re.I)
    if s_list_m:
        sub = s_list_m.group(0)
        if re.search(r"\-|to", sub, re.I):
            nums = [int(x) for x in re.findall(r"\d+", sub)]
            if len(nums) >= 2 and nums[0] <= nums[-1]: seasons = list(range(nums[0], nums[-1] + 1))
        else:
            seasons = sorted(set(int(x) for x in re.findall(r"\d+", sub)))
        media_type = "series"
        text = (text[:s_list_m.start()] + " " + text[s_list_m.end():]).strip(" ,-·•:")
    else:
        tail_m = re.search(r"\b(?:from\s+)?(?:(s(?:eason)?\s*0*\d{1,2})\b.*|(?:ep?(?:isode)?\.?\s*0*\d{1,3})\b.*)$", text, re.I)
        if tail_m:
            tail_str, title_part = tail_m.group(0), text[:tail_m.start()].strip(" ,-·•:")
            if len(title_part) >= 2:
                sm = re.search(r"\bs(?:eason)?\s*0*(\d{1,2})\b", tail_str, re.I)
                if sm: seasons = [int(sm.group(1))]; media_type = "series"
                ep_str = re.sub(r"\bs(?:eason)?\s*0*\d{1,2}\b", " ", tail_str, flags=re.I)
                for rm in re.finditer(r"(?:ep?(?:isode)?\.?\s*)?0*(\d{1,3})\s*(?:\-|to|–|~)\s*(?:ep?(?:isode)?\.?\s*)?0*(\d{1,3})", ep_str, re.I):
                    a, b = int(rm.group(1)), int(rm.group(2))
                    if a <= b and (b - a) <= 200: target_episodes.update(range(a, b + 1))
                for sg in re.finditer(r"(?:ep?(?:isode)?\.?\s*)0*(\d{1,3})\b", ep_str, re.I):
                    target_episodes.add(int(sg.group(1)))
                if seasons or target_episodes:
                    text = title_part
                    if target_episodes: mode = "range"

    target_year = extract_year_from_text(text)
    clean_search = re.sub(r"\(\d{4}\)|\[\d{4}\]|\b(19[5-9]\d|20[0-3]\d)\b", "", text).strip(" ,.-·•:")
    if clean_search.lower() in FRANCHISE_ALIASES: clean_search = FRANCHISE_ALIASES[clean_search.lower()]
    return {
        "raw": raw_text.strip(), "title": clean_search or text.strip(" ,."), "year": target_year,
        "mode": mode, "media_type": media_type, "seasons": seasons or None,
        "season": seasons[0] if seasons else None,
        "episodes": sorted(list(target_episodes)) if target_episodes else None,
        "quality_pref": quality_pref, "language_pref": language_pref, "audio_pref": audio_pref,
        "show_qualities_only": show_qualities_only, "source_channel": source_channel
    }

def split_bulk_commands(raw_message: str) -> list:
    msg = re.sub(r"^\.(?:search|get|s)\s+", "", (raw_message or "").strip(), flags=re.I).strip()
    cmds = []
    for line in msg.splitlines():
        line = line.strip()
        if not line or re.match(r"^[\.\s,]+$", line): continue
        if "," in line and not re.search(r"\b(?:ep?|episode|season|s\d{1,2})\b", line, re.I):
            cmds.extend([p.strip(" .,-") for p in line.split(",") if len(p.strip(" .,-")) >= 2])
        elif len(line.strip(" .,-")) >= 2:
            cmds.append(line.strip(" .,-"))
    return cmds

# ============================================================================
# 3. SQLITE DB, DYNAMIC BOT POOL, 1-BOT-PER-SERIES & 10-MIN AUTO-DELETE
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
    conn.execute("CREATE TABLE IF NOT EXISTS extra_search_bots (bot_username TEXT PRIMARY KEY)")
    conn.execute("CREATE TABLE IF NOT EXISTS harvested_messages (source_key TEXT NOT NULL, message_id INTEGER NOT NULL, harvested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (source_key, message_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS agent_sessions (session_key TEXT PRIMARY KEY, state_json TEXT NOT NULL, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS persistent_meta_cache (cache_key TEXT PRIMARY KEY, json_data TEXT NOT NULL, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS extra_gemini_keys (api_key TEXT PRIMARY KEY)")
    conn.execute(f"CREATE TABLE IF NOT EXISTS crawler_state (id INTEGER PRIMARY KEY CHECK (id = 1), current_year INTEGER DEFAULT {now_yr}, current_page INTEGER DEFAULT 1, media_kind TEXT DEFAULT 'movie')")
    conn.execute("CREATE TABLE IF NOT EXISTS crawler_history (clean_title TEXT PRIMARY KEY, year INTEGER, checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS synced_to_web_bot (channel_id INTEGER NOT NULL, message_id INTEGER NOT NULL, synced_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (channel_id, message_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS behavior_rules (id INTEGER PRIMARY KEY AUTOINCREMENT, rule_text TEXT NOT NULL, category TEXT DEFAULT 'general', priority INTEGER DEFAULT 5, active INTEGER DEFAULT 1, version INTEGER DEFAULT 1, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS long_term_memory (id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT NOT NULL, mem_key TEXT NOT NULL UNIQUE, mem_value TEXT NOT NULL, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS custom_capabilities (cap_name TEXT PRIMARY KEY, description TEXT, python_code TEXT NOT NULL, active INTEGER DEFAULT 0, version INTEGER DEFAULT 1, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS audit_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, user_request TEXT, action_type TEXT, risk_level TEXT, status TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS audit_logs ...")  # ← your line 527
    conn.execute("CREATE TABLE IF NOT EXISTS rule_versions (rule_id INTEGER, version INTEGER, old_text TEXT, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS evolution_history (id INTEGER PRIMARY KEY AUTOINCREMENT, change_type TEXT, summary TEXT, backup_path TEXT, status TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS scheduled_jobs (job_id TEXT PRIMARY KEY, task_prompt TEXT NOT NULL, interval_minutes INTEGER NOT NULL, last_run TIMESTAMP, active INTEGER DEFAULT 1)")
    conn.execute("INSERT OR IGNORE INTO crawler_state ...")    # ← your line 528
    conn.execute("INSERT OR IGNORE INTO crawler_state (id, current_year, current_page, media_kind) VALUES (1, ?, 1, 'movie')", (now_yr,))
    for k, cid in DEFAULT_CHANNELS.items():
        conn.execute("INSERT OR IGNORE INTO dynamic_channels (cat_key, channel_id, title) VALUES (?, ?, ?)", (k, cid, k.upper()))
    for r in conn.execute("SELECT api_key FROM extra_gemini_keys").fetchall():
        if r[0] and r[0] not in GEMINI_KEYS: GEMINI_KEYS.append(r[0])
    conn.commit(); conn.close()

def get_configured_search_bots() -> list:
    own = {(b.get("username") or "").lower() for b in BOT_POOL if b.get("username")}
    if WEBSITE_BOT_USERNAME: own.add(WEBSITE_BOT_USERNAME.lower())
    conn = sqlite3.connect("storage_index.db")
    db_bots = [r[0] for r in conn.execute("SELECT bot_username FROM extra_search_bots").fetchall()]
    conn.close()
    seen, out = set(), []
    for raw_b in [SOURCE_BOT, BACKUP_BOT] + EXTRA_MOVIE_BOTS + db_bots:
        u = (raw_b or "").lstrip("@").strip()
        if u and u.lower() not in seen and u.lower() not in own:
            seen.add(u.lower()); out.append(u)
    return out

def add_search_bot_to_pool(bot_username: str) -> str:
    u = (bot_username or "").lstrip("@").strip()
    if not u: return "Invalid bot username."
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT OR IGNORE INTO extra_search_bots (bot_username) VALUES (?)", (u,))
    conn.commit(); conn.close()
    return f"✅ Added @{u} to your live Search Bot Pool."

def record_bot_outcome(bot_username: str, content_type: str = "any", success: bool = True, rate_limited: bool = False, blocked: bool = False):
    u = (bot_username or "").lstrip("@").strip().lower()
    if not u: return
    ct, now = (content_type or "any").lower(), time.time()
    conn = sqlite3.connect("storage_index.db")
    for k_ct in {ct, "any"}:
        row = conn.execute("SELECT success_count, fail_count, cooldown_until, is_blocked FROM bot_health_stats WHERE bot_username=? AND content_type=?", (u, k_ct)).fetchone()
        sc, fc, cd, bl = row if row else (0, 0, 0.0, 0)
        if success:
            conn.execute("INSERT OR REPLACE INTO bot_health_stats VALUES (?, ?, ?, ?, ?, ?, 0.0, 0)", (u, k_ct, sc + 1, fc, now, 0.0))
        else:
            extra_cd = 180 if rate_limited else (40 if fc >= 2 else 0)
            conn.execute("INSERT OR REPLACE INTO bot_health_stats VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (u, k_ct, sc, fc + 1, 0.0, now, max(cd or 0.0, now + extra_cd) if extra_cd else 0.0, 1 if blocked else bl))
    conn.commit(); conn.close()

def select_eligible_search_bot(content_type: str = "any", exclude_bots: set = None) -> str:
    excl = {(b or "").lstrip("@").lower() for b in (exclude_bots or set())}
    pool = [b for b in get_configured_search_bots() if b.lower() not in excl]
    if not pool: return ""
    now, ct = time.time(), (content_type or "any").lower()
    conn = sqlite3.connect("storage_index.db")
    eligible, weights = [], []
    for bot_u in pool:
        row = conn.execute("SELECT success_count, fail_count, last_success, cooldown_until, is_blocked FROM bot_health_stats WHERE bot_username=? AND content_type=?", (bot_u.lower(), ct)).fetchone()
        if row:
            sc, fc, ls, cd, bl = row
            if bl or (cd and cd > now): continue
            w = max(0.25, ((sc + 1.0) / (sc + fc + 2.0)) * (1.4 if (ls and now - ls < 3600) else 1.0))
        else:
            w = 1.0
        eligible.append(bot_u); weights.append(w)
    conn.close()
    return random.choices(eligible, weights=weights, k=1)[0] if eligible else random.choice(pool)

def assign_bot_for_series(slug_key: str) -> dict:
    """1 bot per series, randomly & evenly balanced across BOT_POOL (never both bots on one series card)."""
    active = [b for b in BOT_POOL if b.get("username")]
    if not active: return None
    if len(active) == 1: return active[0]
    amap = {b["username"].lower(): b for b in active}
    conn = sqlite3.connect("storage_index.db")
    row = conn.execute("SELECT bot_username FROM series_bot_assignments WHERE slug_key=?", (slug_key,)).fetchone()
    if row and row[0] and row[0].lower() in amap:
        conn.close(); return amap[row[0].lower()]
    counts = {u: 0 for u in amap}
    for bu, cnt in conn.execute("SELECT lower(bot_username), COUNT(*) FROM series_bot_assignments GROUP BY lower(bot_username)").fetchall():
        if bu in counts: counts[bu] = cnt
    min_c = min(counts.values())
    chosen = random.choice([amap[u] for u, c in counts.items() if c <= min_c + 1])
    conn.execute("INSERT OR REPLACE INTO series_bot_assignments VALUES (?, ?, CURRENT_TIMESTAMP)", (slug_key, chosen["username"]))
    conn.commit(); conn.close()
    return chosen

def register_delivery_cb_token(slug_key: str, season_code: str, variant_key: str, display_label: str) -> str:
    tok = hashlib.sha1(f"{slug_key}|{season_code.upper()}|{variant_key.upper()}".encode()).hexdigest()[:12]
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT OR REPLACE INTO delivery_cb_tokens VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)", (tok, slug_key, season_code.upper(), variant_key.upper(), display_label))
    conn.commit(); conn.close()
    return tok

def lookup_delivery_cb_token(token: str):
    conn = sqlite3.connect("storage_index.db")
    row = conn.execute("SELECT slug_key, season_code, variant_key, display_label FROM delivery_cb_tokens WHERE token=?", (token,)).fetchone()
    conn.close(); return row

def schedule_bot_auto_delete(bot_username: str, chat_id: int, message_id: int, delay_seconds: int = None):
    if not bot_username or not chat_id or not message_id: return
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT OR REPLACE INTO pending_auto_deletes (bot_username, chat_id, message_id, delete_at) VALUES (?, ?, ?, ?)", (bot_username.lower(), int(chat_id), int(message_id), time.time() + (AUTO_DELETE_SECONDS if delay_seconds is None else max(15, int(delay_seconds)))))
    conn.commit(); conn.close()

async def auto_delete_worker():
    await asyncio.sleep(5.0)
    while True:
        try:
            conn = sqlite3.connect("storage_index.db")
            due = conn.execute("SELECT id, bot_username, chat_id, message_id FROM pending_auto_deletes WHERE delete_at <= ? ORDER BY delete_at ASC LIMIT 40", (time.time(),)).fetchall()
            conn.close()
            if due:
                tok_map = {(b.get("username") or "").lower(): b["token"] for b in BOT_POOL if b.get("username")}
                done = []
                async with aiohttp.ClientSession() as session:
                    for rid, bu, cid, mid in due:
                        tok = tok_map.get((bu or "").lower())
                        if not tok: done.append(rid); continue
                        try:
                            async with session.post(f"https://api.telegram.org/bot{tok}/deleteMessage", data={"chat_id": cid, "message_id": mid}, timeout=8) as r:
                                if r.status in (200, 400, 403): done.append(rid)
                                elif r.status == 429: await asyncio.sleep(3.0); break
                        except Exception: pass
                        await asyncio.sleep(0.12)
                if done:
                    conn = sqlite3.connect("storage_index.db")
                    conn.executemany("DELETE FROM pending_auto_deletes WHERE id=?", [(i,) for i in done])
                    conn.commit(); conn.close()
        except Exception as e:
            print(f"⚠️ Auto-delete worker error: {redact_secrets(e)}")
        await asyncio.sleep(10.0)

def save_agent_session(state: dict, key: str = "last_task"):
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT OR REPLACE INTO agent_sessions VALUES (?, ?, CURRENT_TIMESTAMP)", (key, json.dumps(state)))
    conn.commit(); conn.close()

def load_agent_session(key: str = "last_task"):
    conn = sqlite3.connect("storage_index.db")
    row = conn.execute("SELECT state_json FROM agent_sessions WHERE session_key=?", (key,)).fetchone()
    conn.close()
    if row:
        try: return json.loads(row[0])
        except Exception: pass
    return None

def is_harvested(source_key: str, msg_id: int) -> bool:
    conn = sqlite3.connect("storage_index.db")
    row = conn.execute("SELECT 1 FROM harvested_messages WHERE source_key=? AND message_id=?", (str(source_key), int(msg_id))).fetchone()
    conn.close(); return bool(row)

def mark_harvested(source_key: str, msg_id: int):
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT OR IGNORE INTO harvested_messages VALUES (?, ?, CURRENT_TIMESTAMP)", (str(source_key), int(msg_id)))
    conn.commit(); conn.close()

def is_msg_synced_to_web(channel_id: int, message_id: int) -> bool:
    conn = sqlite3.connect("storage_index.db")
    row = conn.execute("SELECT 1 FROM synced_to_web_bot WHERE channel_id=? AND message_id=?", (int(channel_id), int(message_id))).fetchone()
    conn.close(); return bool(row)

def mark_msg_synced_to_web(channel_id: int, message_id: int):
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT OR IGNORE INTO synced_to_web_bot VALUES (?, ?, CURRENT_TIMESTAMP)", (int(channel_id), int(message_id)))
    conn.commit(); conn.close()

def reset_synced_to_web():
    conn = sqlite3.connect("storage_index.db"); conn.execute("DELETE FROM synced_to_web_bot"); conn.commit(); conn.close()

def manage_behavior_rule(op: str, rule_text: str = "", rule_id: int = None) -> str:
    conn = sqlite3.connect("storage_index.db"); op = (op or "ADD").upper()
    if op == "ADD" and rule_text:
        rid = conn.execute("INSERT INTO behavior_rules (rule_text, category) VALUES (?, 'PERMANENT')", (rule_text.strip(),)).lastrowid
        conn.commit(); conn.close(); return f"✅ Saved Rule #{rid}: {rule_text.strip()}"
    if op in ("REMOVE", "DISABLE") and rule_id:
        conn.execute("UPDATE behavior_rules SET active=0 WHERE id=?", (int(rule_id),))
        conn.commit(); conn.close(); return f"🛑 Disabled Rule #{rule_id}."
    conn.close(); return "Done."

def get_active_behavior_rules() -> list:
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute("SELECT id, rule_text FROM behavior_rules WHERE active=1 ORDER BY id ASC").fetchall()
    conn.close(); return rows

def save_long_term_memory(category: str, mem_key: str, mem_value: str):
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT OR REPLACE INTO long_term_memory (category, mem_key, mem_value, updated_at) VALUES (?, ?, ?, CURRENT_TIMESTAMP)", (category.upper(), mem_key.lower(), str(mem_value)))
    conn.commit(); conn.close()

def retrieve_relevant_memories(limit: int = 12) -> list:
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute("SELECT category, mem_key, mem_value FROM long_term_memory ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
    conn.close(); return rows

def log_audit_event(user_req: str, action_type: str, status: str):
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT INTO audit_logs (user_request, action_type, risk_level, status) VALUES (?, ?, 'INFO', ?)", (redact_secrets(user_req)[:300], action_type, status))
    conn.commit(); conn.close()

def add_backup_gemini_key(new_key: str) -> int:
    for part in (new_key or "").split(","):
        k = part.strip()
        if len(k) >= 20 and k not in GEMINI_KEYS:
            GEMINI_KEYS.append(k)
            conn = sqlite3.connect("storage_index.db")
            conn.execute("INSERT OR IGNORE INTO extra_gemini_keys VALUES (?)", (k,))
            conn.commit(); conn.close()
    return len(GEMINI_KEYS)

def load_all_channels_from_db() -> dict:
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute("SELECT cat_key, channel_id FROM dynamic_channels").fetchall()
    conn.close()
    ch = dict(DEFAULT_CHANNELS)
    for k, cid in rows:
        if cid: ch[k] = int(cid)
    return ch

def count_unique_storage_channels() -> int: return len(set(load_all_channels_from_db().values()))

async def promote_all_bots_in_channel(channel_id: int):
    rights = ChatAdminRights(post_messages=True, edit_messages=True, delete_messages=True, invite_users=True, pin_messages=True)
    unames = [b.get("username") for b in BOT_POOL if b.get("username")]
    if WEBSITE_BOT_USERNAME and WEBSITE_BOT_USERNAME not in unames: unames.append(WEBSITE_BOT_USERNAME)
    for u in unames:
        try: await client(EditAdminRequest(channel=channel_id, user_id=u, admin_rights=rights, rank="Bot"))
        except Exception: pass

async def sync_created_channels_from_dialogs():
    global SERIES_INDEX_CHANNEL
    title_to_key = {v.lower(): k for k, v in DETAILED_GENRE_TITLES.items()}
    conn = sqlite3.connect("storage_index.db")
    try:
        async for dlg in client.iter_dialogs(limit=250):
            if not dlg.is_channel: continue
            dt = (dlg.name or "").strip().lower()
            for target_t, cat_k in title_to_key.items():
                if dt == target_t or target_t in dt:
                    cid = int(dlg.id)
                    conn.execute("INSERT OR REPLACE INTO dynamic_channels VALUES (?, ?, ?)", (cat_k, cid, dlg.name))
                    if cat_k == "series_index" and not SERIES_INDEX_CHANNEL: SERIES_INDEX_CHANNEL = cid
                    break
        conn.commit()
    except Exception: pass
    finally: conn.close()

async def resolve_dialog_or_channel(target_str: str):
    """Finds any Telegram channel, group, or bot in dialogs or by @username/ID/Amharic/English name."""
    t = (target_str or "").strip()
    if not t: return []
    t_low = t.lstrip("@").lower()
    ch_map = load_all_channels_from_db()
    if t_low in ch_map:
        return [(t_low, ch_map[t_low], DETAILED_GENRE_TITLES.get(t_low, t_low.upper()))]
    matches = []
    async for dlg in client.iter_dialogs(limit=300):
        name = (dlg.name or "").strip()
        uname = (getattr(dlg.entity, "username", "") or "").lower()
        if t_low == str(dlg.id) or (uname and t_low == uname) or t_low in name.lower():
            matches.append((uname or name, int(dlg.id), name))
    if not matches and re.fullmatch(r"@?[A-Za-z0-9_]{4,}", t):
        try:
            ent = await client.get_entity(t.lstrip("@"))
            matches.append((getattr(ent, "username", t.lstrip("@")), ent.id, getattr(ent, "title", None) or getattr(ent, "first_name", t)))
        except Exception: pass
    return matches

async def get_or_create_genre_channel(cat_key: str, custom_title: str = None) -> int:
    ch_map = load_all_channels_from_db()
    if cat_key in ch_map and ch_map[cat_key]: return ch_map[cat_key]
    if not AUTO_CREATE_CHANNELS or count_unique_storage_channels() >= MAX_STORAGE_CHANNELS:
        return ch_map.get("amharic" if cat_key == "amharic_dubbed" else "other", DEFAULT_CHANNELS["other"])
    ch_title = custom_title or DETAILED_GENRE_TITLES.get(cat_key, f"Vault • {cat_key.replace('_', ' ').title()}")
    try:
        res = await client(CreateChannelRequest(title=ch_title, about=f"Protected Vault ({cat_key.upper()})", megagroup=False, broadcast=True))
        cid = int(f"-100{res.chats[0].id}")
        try: await client(ToggleNoForwardsRequest(peer=cid, enabled=True))
        except Exception: pass
        await promote_all_bots_in_channel(cid)
        conn = sqlite3.connect("storage_index.db")
        conn.execute("INSERT OR REPLACE INTO dynamic_channels VALUES (?, ?, ?)", (cat_key, cid, ch_title))
        conn.commit(); conn.close()
        return cid
    except Exception:
        return DEFAULT_CHANNELS["amharic" if cat_key == "amharic_dubbed" else "other"]

def get_stored_file_record(clean_title: str, ep_tag: str, variant_or_res: str = "ANY"):
    t_key, e_key, v_key = normalize_title_key(clean_title), ep_tag.upper().strip(), (variant_or_res or "ANY").upper().strip()
    conn = sqlite3.connect("storage_index.db")
    if v_key == "ANY": row = conn.execute("SELECT channel_id, message_id, audio_tier FROM indexed_files_v4 WHERE clean_title=? AND ep_tag=?", (t_key, e_key)).fetchone()
    elif "_" in v_key: row = conn.execute("SELECT channel_id, message_id, audio_tier FROM indexed_files_v4 WHERE clean_title=? AND ep_tag=? AND variant_key=?", (t_key, e_key, v_key)).fetchone()
    else: row = conn.execute("SELECT channel_id, message_id, audio_tier FROM indexed_files_v4 WHERE clean_title=? AND ep_tag=? AND res_tag=?", (t_key, e_key, v_key)).fetchone()
    conn.close(); return row

def is_already_in_any_channel(clean_title: str, ep_tag: str, variant_or_res: str = "ANY", min_audio_tier: int = 1) -> bool:
    row = get_stored_file_record(clean_title, ep_tag, variant_or_res)
    return bool(row and (row[2] or 1) >= min_audio_tier)

def record_indexed_file(channel_id: int, message_id: int, clean_title: str, ep_tag: str, res_tag: str, variant_key: str, audio_tier: int, file_name: str):
    norm_t = normalize_title_key(clean_title)
    if norm_t == "unknown": return
    r_c, v_c = (res_tag or "STD").upper().strip(), (variant_key or res_tag or "STD").upper().strip()
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT OR REPLACE INTO indexed_files_v4 (channel_id, message_id, clean_title, slug_key, ep_tag, res_tag, variant_key, audio_tier, file_name) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (channel_id, message_id or 0, norm_t, make_slug_key(norm_t), ep_tag.upper().strip(), r_c, v_c, int(audio_tier or 1), file_name))
    conn.commit(); conn.close()

def get_existing_resolutions(clean_title: str, ep_tag: str = "MOVIE") -> set:
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute("SELECT DISTINCT res_tag FROM indexed_files_v4 WHERE clean_title=? AND ep_tag=?", (normalize_title_key(clean_title), ep_tag.upper().strip())).fetchall()
    conn.close(); return {r[0].upper() for r in rows if r[0]}

def get_indexed_seasons_and_eps(clean_title: str) -> dict:
    """Returns {season_int: sorted_list_of_ep_ints} already stored in DB."""
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute("SELECT DISTINCT ep_tag FROM indexed_files_v4 WHERE clean_title=? AND message_id > 0", (normalize_title_key(clean_title),)).fetchall()
    conn.close()
    out = {}
    for (tag,) in rows:
        m = re.match(r"^S(\d{2})E(\d{2,3})$", (tag or "").upper())
        if m: out.setdefault(int(m.group(1)), set()).add(int(m.group(2)))
    return {k: sorted(list(v)) for k, v in sorted(out.items())}

def get_season_messages_for_slug(slug_key: str, season_prefix: str, variant_filter: str = None) -> list:
    conn = sqlite3.connect("storage_index.db")
    sp = f"{season_prefix.upper()}%"
    if variant_filter and variant_filter.upper() != "ALL":
        vf = variant_filter.upper().strip()
        rows = conn.execute("SELECT channel_id, message_id, ep_tag, variant_key, res_tag FROM indexed_files_v4 WHERE slug_key=? AND ep_tag LIKE ? AND (upper(variant_key)=? OR upper(res_tag)=?) AND message_id > 0 GROUP BY ep_tag ORDER BY ep_tag ASC", (slug_key, sp, vf, vf)).fetchall()
    else:
        rows = conn.execute("SELECT channel_id, message_id, ep_tag, variant_key, res_tag FROM indexed_files_v4 WHERE slug_key=? AND ep_tag LIKE ? AND message_id > 0 GROUP BY ep_tag, variant_key ORDER BY ep_tag ASC, variant_key ASC", (slug_key, sp)).fetchall()
    conn.close(); return rows

def get_available_season_variants(slug_key: str, season_prefix: str) -> list:
    """Returns ONLY confirmed available quality variants stored in DB (NEVER invents fake options!)."""
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute("SELECT upper(variant_key), upper(res_tag), COUNT(DISTINCT ep_tag) FROM indexed_files_v4 WHERE slug_key=? AND ep_tag LIKE ? AND message_id > 0 GROUP BY upper(variant_key)", (slug_key, f"{season_prefix.upper()}%")).fetchall()
    conn.close()
    variants = []
    for vk, rt, cnt in rows:
        key = vk or rt
        if not key: continue
        variants.append({"variant_key": key, "res_tag": rt or "", "label": format_variant_key_human(key, rt or ""), "ep_count": cnt, "rank": RESOLUTION_RANK.get((rt or "").upper(), 0)})
    variants.sort(key=lambda x: (x["rank"], x["label"]))
    return variants

def get_crawler_progress():
    conn = sqlite3.connect("storage_index.db")
    row = conn.execute("SELECT current_year, current_page, media_kind FROM crawler_state WHERE id=1").fetchone()
    conn.close(); return row if row else (current_utc_year(), 1, "movie")

def save_crawler_progress(year: int, page: int, media_kind: str):
    conn = sqlite3.connect("storage_index.db")
    conn.execute("UPDATE crawler_state SET current_year=?, current_page=?, media_kind=? WHERE id=1", (year, page, media_kind))
    conn.commit(); conn.close()

def is_title_crawled_recently(clean_title: str, hours: int = 12) -> bool:
    conn = sqlite3.connect("storage_index.db")
    row = conn.execute(f"SELECT 1 FROM crawler_history WHERE clean_title=? AND checked_at >= datetime('now', '-{int(hours)} hours')", (normalize_title_key(clean_title),)).fetchone()
    conn.close(); return bool(row)

def mark_title_crawled(clean_title: str, year: int = None):
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT OR REPLACE INTO crawler_history VALUES (?, ?, CURRENT_TIMESTAMP)", (normalize_title_key(clean_title), year))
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
    conn.execute("INSERT OR REPLACE INTO persistent_meta_cache VALUES (?, ?, CURRENT_TIMESTAMP)", (cache_key, json.dumps(data)))
    conn.commit(); conn.close()

init_storage_db()

# ============================================================================
# 4. GEMINI CORE, REAL-TIME TMDB/OMDB/TVMAZE API & OFFICIAL METADATA
# ============================================================================
LAST_GEMINI_ERROR = "None"
DISCOVERED_GEMINI_MODELS = []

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
                if ordered: DISCOVERED_GEMINI_MODELS = ordered[:6]; return DISCOVERED_GEMINI_MODELS
    except Exception: pass
    return preferred

async def ask_gemini_json(prompt: str, cache_key: str = None):
    global GEMINI_KEY_INDEX, GEMINI_CALL_COUNT, LAST_GEMINI_ERROR
    if not GEMINI_KEYS: LAST_GEMINI_ERROR = "No GEMINI_API_KEY"; return None
    if cache_key:
        cached = get_db_cached_meta(f"gemini:{cache_key}")
        if cached: return cached
    async with GEMINI_SEMAPHORE:
        payload = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.15, "responseMimeType": "application/json"}}
        async with aiohttp.ClientSession() as session:
            for _ in range(len(GEMINI_KEYS)):
                api_key = GEMINI_KEYS[GEMINI_KEY_INDEX % len(GEMINI_KEYS)]
                GEMINI_KEY_INDEX += 1
                for model in await get_available_gemini_models(session, api_key):
                    try:
                        async with session.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}", json=payload, timeout=16) as resp:
                            if resp.status == 200:
                                GEMINI_CALL_COUNT += 1
                                parts = (await resp.json()).get("candidates", [{}])[0].get("content", {}).get("parts", [])
                                raw_txt = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                                m_json = re.search(r"(\{.*\}|\[.*\])", raw_txt.strip(), re.DOTALL)
                                if m_json:
                                    parsed = json.loads(m_json.group(1))
                                    if cache_key and parsed: save_db_cached_meta(f"gemini:{cache_key}", parsed)
                                    LAST_GEMINI_ERROR = f"OK ({model})"
                                    await asyncio.sleep(0.6)
                                    return parsed
                            elif resp.status in (404, 429, 503):
                                LAST_GEMINI_ERROR = f"HTTP {resp.status} ({model})"; continue
                            else:
                                LAST_GEMINI_ERROR = f"HTTP {resp.status} ({model})"; break
                    except Exception as e:
                        LAST_GEMINI_ERROR = redact_secrets(str(e))[:80]
    return None

async def fetch_meta(title: str, target_year: int = None, force_type: str = None):
    """Real-time metadata lookup: TMDB + OMDb + iTunes + Gemini fallback (supports Indian, Hollywood, Korean, and Ethiopian Amharic films)."""
    global OMDB_CALL_DAY, OMDB_CALL_COUNT
    cleaned_lookup = clean_for_movie_lookup(title) or title
    clean = normalize_title_key(cleaned_lookup)
    if not target_year: target_year = extract_year_from_text(title)
    cache_key = f"v2:{clean}:{target_year or 'any'}:{force_type or 'any'}"
    if cache_key in META_CACHE: return META_CACHE[cache_key]
    db_cached = get_db_cached_meta(cache_key)
    if db_cached: META_CACHE[cache_key] = db_cached; return db_cached

    public_title, resolved_year, genres_list, lang, runtime, rating, plot, poster_url, tmdb_id = cleaned_lookup.title(), target_year, [], "", "", "", "", "", None
    has_ep = bool(force_type == "series" or re.search(r"\b(S\d{1,2}|Season|E\d{1,3}|EP\.?\s*\d+|Episode)\b", title, re.I))
    is_series = has_ep
    today_str = current_utc_date_str()
    if OMDB_CALL_DAY != today_str: OMDB_CALL_DAY, OMDB_CALL_COUNT = today_str, 0

    async with aiohttp.ClientSession() as session:
        if TMDB_API_KEY and clean != "unknown":
            async with TMDB_SEMAPHORE:
                try:
                    ep_url = "tv" if force_type == "series" else ("movie" if force_type == "movie" else "multi")
                    async with session.get(f"https://api.themoviedb.org/3/search/{ep_url}?api_key={TMDB_API_KEY}&language=en-US&query={quote_plus(clean)}", timeout=5) as r:
                        if r.status == 200:
                            raw_res = (await r.json()).get("results") or []
                            results = [x for x in raw_res if ep_url != "multi" or x.get("media_type") in ("movie", "tv")]
                            chosen = None
                            for item in results:
                                mt = ep_url if ep_url != "multi" else item.get("media_type")
                                if has_ep and mt != "tv": continue
                                rel = item.get("release_date") or item.get("first_air_date") or ""
                                iy = int(rel[:4]) if len(rel) >= 4 and rel[:4].isdigit() else None
                                if target_year and iy and abs(target_year - iy) > 1: continue
                                chosen, resolved_year = item, iy or resolved_year; break
                            if not chosen and results:
                                chosen = results[0]
                                rel = chosen.get("release_date") or chosen.get("first_air_date") or ""
                                if len(rel) >= 4 and rel[:4].isdigit(): resolved_year = int(rel[:4])
                            if chosen:
                                tmdb_id = chosen.get("id")
                                public_title = chosen.get("title") or chosen.get("name") or public_title
                                lang = chosen.get("original_language", "")
                                if (ep_url == "tv") or chosen.get("media_type") == "tv": is_series = True
                                plot = (chosen.get("overview") or "")[:280]
                                if chosen.get("poster_path"): poster_url = f"https://image.tmdb.org/t/p/w500{chosen['poster_path']}"
                                if chosen.get("vote_average") and float(chosen["vote_average"]) > 0: rating = f"{float(chosen['vote_average']):.1f}/10"
                                for gid in (chosen.get("genre_ids") or []):
                                    if gid in TMDB_GENRE_MAP and TMDB_GENRE_MAP[gid] not in genres_list: genres_list.append(TMDB_GENRE_MAP[gid])
                    await asyncio.sleep(0.15)
                except Exception: pass

        if OMDB_API_KEY and OMDB_CALL_COUNT < OMDB_DAILY_SAFE_LIMIT and clean != "unknown" and (not genres_list or not poster_url):
            try:
                OMDB_CALL_COUNT += 1
                yp = f"&y={target_year}" if target_year else ""
                async with session.get(f"https://www.omdbapi.com/?apikey={OMDB_API_KEY}&t={quote_plus(clean)}{yp}", timeout=5) as r:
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
                            if d.get("Plot") and d.get("Plot") != "N/A" and not plot: plot = d["Plot"][:280]
                            if d.get("Poster") and d["Poster"].startswith("http") and not poster_url: poster_url = d["Poster"]
                            if d.get("Type") == "series": is_series = True
            except Exception: pass

    # Gemini AI fallback for messy filenames (e.g. "Delhi 2021 (2026) በጥራት", "raj kumarr", Ethiopian Amharic films like "ALBO / አልቦ")
    if (not genres_list or not tmdb_id) and GEMINI_KEYS and len(title.strip()) >= 3:
        ai_m = await ask_gemini_json(
            f'Identify the REAL official movie or TV series from this raw Telegram filename/caption: "{title}". '
            f'Return JSON ONLY: {{"official_title": "string", "year": 2020 or null, "genres": "Action, Drama", "original_language": "hi/en/am/etc", "is_series": false, "plot": "1-2 short sentences"}}',
            cache_key=f"ident:{clean}"
        )
        if isinstance(ai_m, dict) and ai_m.get("official_title"):
            if not tmdb_id: public_title = ai_m["official_title"]
            if not resolved_year and str(ai_m.get("year") or "").isdigit(): resolved_year = int(ai_m["year"])
            if not genres_list and ai_m.get("genres"): genres_list = [g.strip() for g in str(ai_m["genres"]).split(",") if g.strip()]
            if not lang and ai_m.get("original_language"): lang = str(ai_m["original_language"]).lower()[:2]
            if not plot and ai_m.get("plot"): plot = str(ai_m["plot"])[:260]
            if ai_m.get("is_series"): is_series = True
            # Retry TMDB once with AI-corrected official title to grab the real HD poster!
            if TMDB_API_KEY and not poster_url and normalize_title_key(public_title) != clean:
                async with aiohttp.ClientSession() as session:
                    try:
                        async with session.get(f"https://api.themoviedb.org/3/search/multi?api_key={TMDB_API_KEY}&language=en-US&query={quote_plus(public_title)}", timeout=4) as r2:
                            if r2.status == 200:
                                res2 = [x for x in ((await r2.json()).get("results") or []) if x.get("media_type") in ("movie", "tv")]
                                if res2:
                                    h = res2[0]
                                    if h.get("poster_path"): poster_url = f"https://image.tmdb.org/t/p/w500{h['poster_path']}"
                                    if h.get("vote_average") and not rating: rating = f"{float(h['vote_average']):.1f}/10"
                                    tmdb_id = h.get("id")
                    except Exception: pass

    result = {
        "title": normalize_title_key(public_title), "public_title": public_title, "year": resolved_year,
        "genres": ", ".join(genres_list), "language": lang, "runtime": runtime, "rating": rating,
        "plot": plot, "poster_url": poster_url, "tmdb_id": tmdb_id, "is_series": is_series
    }
    META_CACHE[cache_key] = result
    save_db_cached_meta(cache_key, result)
    return result

async def fetch_official_catalog(title: str) -> dict:
    """Fetches real official seasons & episode numbers from TVMaze + TMDB TV API."""
    clean = normalize_title_key(title)
    seasons_map, franchise_movies = {}, []
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(f"https://api.tvmaze.com/singlesearch/shows?q={quote_plus(clean)}&embed=episodes", timeout=5) as r:
                if r.status == 200:
                    for ep in (await r.json()).get("_embedded", {}).get("episodes", []):
                        if ep.get("season") and ep.get("number"):
                            seasons_map.setdefault(int(ep["season"]), []).append(int(ep["number"]))
        except Exception: pass
        if TMDB_API_KEY:
            async with TMDB_SEMAPHORE:
                if not seasons_map:
                    try:
                        async with session.get(f"https://api.themoviedb.org/3/search/tv?api_key={TMDB_API_KEY}&query={quote_plus(clean)}", timeout=4) as sr:
                            if sr.status == 200:
                                tv_res = (await sr.json()).get("results") or []
                                if tv_res:
                                    async with session.get(f"https://api.themoviedb.org/3/tv/{tv_res[0]['id']}?api_key={TMDB_API_KEY}", timeout=4) as tr:
                                        if tr.status == 200:
                                            for s in (await tr.json()).get("seasons") or []:
                                                sn, ec = s.get("season_number"), s.get("episode_count") or 0
                                                if sn and sn > 0 and ec > 0:
                                                    seasons_map[int(sn)] = list(range(1, int(ec) + 1))
                    except Exception: pass
                if not seasons_map:
                    try:
                        async with session.get(f"https://api.themoviedb.org/3/search/collection?api_key={TMDB_API_KEY}&query={quote_plus(clean)}", timeout=4) as cr:
                            if cr.status == 200:
                                c_res = (await cr.json()).get("results") or []
                                if c_res:
                                    async with session.get(f"https://api.themoviedb.org/3/collection/{c_res[0]['id']}?api_key={TMDB_API_KEY}", timeout=4) as dr:
                                        if dr.status == 200:
                                            franchise_movies = [p["title"] for p in (await dr.json()).get("parts") or [] if p.get("title")]
                    except Exception: pass
    return {"seasons": seasons_map, "franchise_movies": franchise_movies[:12]}

# ============================================================================
# 5. CAPTION BUILDER, GREEN BUTTONS, 1-BOT-PER-SERIES INDEX & AMHARIC HARVESTER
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

def extract_tech_specs(filename="", caption="", file_size_bytes=0, meta=None, amharic_dubbed: bool = False):
    meta = meta or {}
    real_fn = extract_real_filename(filename, caption)
    full = f"{real_fn}\n{caption or ''}"
    qual = extract_resolution_tag(full, ACTIVE_RES_TAG or "")
    source = next((lbl for pat, lbl in [(r"\b(?:bluray|bdrip|brrip|bd)\b", "BluRay"), (r"\bweb-?dl\b", "WEB-DL"), (r"\bwebrip\b", "WEBRip"), (r"\bhdrip\b", "HDRip")] if re.search(pat, full, re.I)), "")
    codec = "HEVC x265" if re.search(r"\b(x265|h\.?265|hevc)\b", full, re.I) else ("AV1/VP9" if re.search(r"\b(av1|vp9)\b", full, re.I) else "x264")
    if re.search(r"\b10\s*-?bit\b", full, re.I) and "10-Bit" not in codec: codec += " 10-Bit"
    aud_codec = "Dolby Atmos 5.1" if re.search(r"\batmos\b", full, re.I) else ("DDP 5.1 (6CH)" if re.search(r"\b6ch\b|\bddp\s*5\.1\b|\b5[\.\s]1\b", full, re.I) else "AAC 2.0")
    dur_m = re.search(r"Duration\s*:\s*([^\r\n]+)", full, re.I) or re.search(r"⏳\s*(\d{1,2}:\d{2}(?::\d{2})?)", full)
    if amharic_dubbed:
        return {"real_filename": real_fn, "quality": qual or "HD", "raw_quality": qual, "source": source, "codec": codec, "audio_mode": "Amharic Dubbed (በትርጉም)", "audio_tier": 2, "size_str": format_size_human(file_size_bytes), "duration": dur_m.group(1).strip() if dur_m else "", "for_tv": True, "audio_lines": ["* Amharic Dubbed (በትርጉም)"]}
    audio_safe = strip_subtitle_sections(caption or "")
    speaker_m = re.search(r"🔊\s*([^\r\n💬╰]+)", audio_safe, re.DOTALL)
    aud_txt = f"{real_fn}\n{speaker_m.group(1) if speaker_m else ''}"
    langs = [n for p, n in [(r"\b(?:hindi|hin)\b", "Hindi"), (r"\b(?:japanese|jap|jpn)\b", "Japanese"), (r"\b(?:english|eng)\b", "English"), (r"\b(?:korean|kor)\b", "Korean"), (r"\b(?:tamil|tam)\b", "Tamil"), (r"\b(?:telugu|tel)\b", "Telugu"), (r"\b(?:turkish|tur)\b", "Turkish"), (r"\b(?:amharic|amh|ትርጉም)\b", "Amharic")] if re.search(p, aud_txt, re.I)]
    if not langs: langs.append(ORIG_LANG_MAP.get((meta.get("language") or "").lower(), "English"))
    tier = extract_audio_tier(aud_txt, len(langs))
    mode = f"Multi Audio ({', '.join(langs[:5])})" if tier == 3 else (f"Dual Audio ({' + '.join(langs)})" if tier == 2 else f"{langs[0]} ({aud_codec})")
    return {"real_filename": real_fn, "quality": qual or "HD", "raw_quality": qual, "source": source, "codec": codec, "audio_mode": mode, "audio_tier": tier, "size_str": format_size_human(file_size_bytes), "duration": dur_m.group(1).strip() if dur_m else "", "for_tv": bool("x264" in codec), "audio_lines": [f"* {aud_codec} — {l}" for l in langs]}

def build_final_caption(filename, caption, meta=None, file_size_bytes=0, ep_tag="MOVIE", amharic_dubbed: bool = False, amharic_native_title: str = ""):
    meta = meta or {}
    sp = extract_tech_specs(filename, caption, file_size_bytes, meta, amharic_dubbed=amharic_dubbed)
    dur = sp["duration"] or meta.get("runtime", "")
    pub_title = meta.get("public_title") or normalize_title_key(filename).title()
    pub_year = meta.get("year") or extract_year_from_text(filename)
    year_str = f" ({pub_year})" if pub_year and str(pub_year) not in pub_title else ""
    ep_str = f" - {ep_tag}" if ep_tag and ep_tag != "MOVIE" else ""
    dub_badge = " [Amharic Dubbed • በትርጉም]" if amharic_dubbed else (" [Multi-Audio]" if sp["audio_tier"] == 3 else (" [Dual-Audio]" if sp["audio_tier"] == 2 else ""))
    spec_tag = " ".join(p for p in [sp["raw_quality"] or sp["quality"], sp["source"], sp["codec"]] if p)
    official_fn = f"{pub_title}{year_str}{ep_str}{dub_badge} [{spec_tag}].mkv"
    orig_lang = ORIG_LANG_MAP.get((meta.get("language") or "").lower(), "")

    title_header = f"🎬 <b>{pub_title}{year_str}{ep_str}</b>"
    if amharic_dubbed: title_header += " 🎙️ <b>[Amharic Dubbed • በትርጉም]</b>"
    elif amharic_native_title and amharic_native_title.lower() not in pub_title.lower(): title_header += f" ({amharic_native_title})"

    lines = [title_header]
    if meta.get("genres"): lines.append(f"🎭 <b>Genre:</b> {meta['genres']}")
    if meta.get("rating"): lines.append(f"⭐ <b>Rating:</b> {meta['rating']}")
    if orig_lang: lines.append(f"🗣 <b>Original Language:</b> {orig_lang}")
    if amharic_dubbed: lines.append("🎙️ <b>Dubbed Audio:</b> Amharic (በትርጉም)")
    if meta.get("plot"): lines.append(f"📖 <i>{meta['plot'][:200]}</i>")
    lines.extend(["", "<b>File Name:</b>", f"<code>{official_fn}</code>", ""])
    if dur: lines.append(f"<b>Duration:</b> {dur}")
    lines.append(f"<b>Specs:</b> {' • '.join(p for p in [sp['raw_quality'] or sp['quality'], sp['source'], sp['codec'], sp['size_str']] if p)}")
    if sp["audio_mode"]: lines.append(f"<b>Audio Track:</b> {sp['audio_mode']}")
    lines.append("")
    if sp["for_tv"]: lines.append("✅ Can be played on TV")
    if not amharic_dubbed: lines.append("💬 Subtitles: English")
    return "\n".join(lines)

def detect_category(filename, caption, meta, amharic_dubbed: bool = False):
    if amharic_dubbed: return "amharic_dubbed"
    meta = meta or {}
    g_low, lang, fn_low = (meta.get("genres") or "").lower(), (meta.get("language") or "").lower(), f"{filename or ''} {caption or ''}".lower()
    if re.search(r"በትርጉም|ትርጉም|hindi_amharic|amharic\s*dub", fn_low) and lang != "am":
        return "amharic_dubbed"
    yr = meta.get("year") or extract_year_from_text(filename)
    ch_map = load_all_channels_from_db()
    if re.search(r"\b(anime|demon slayer|solo leveling|jujutsu|naruto|one piece|bleach|attack on titan|blue lock)\b", f"{fn_low} {meta.get('public_title', '').lower()}") or ("animation" in g_low and lang == "ja"): return "anime"
    if lang == "zh" and "chinese_donghua" in ch_map: return "chinese_donghua"
    if "animation" in g_low: return "animation"
    if meta.get("is_series") or re.search(r"\b(S\d{1,2}\s*E\d{1,3}|Season\s*\d+|Episode\s*\d+|EP\.?\s*\d+)\b", fn_low, re.I): return "series"
    if lang == "am" or re.search(r"[\u1200-\u137F]+|amharic", fn_low): return "amharic"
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

async def publish_poster_and_movie(dest_channel: int, video_media, poster_media_or_url, final_caption: str, meta: dict, amharic_dubbed: bool = False):
    """Publishes HD Poster (TMDB or channel poster) followed cleanly by the video file with green brand buttons."""
    pub_title = meta.get("public_title") or "Movie"
    yr_str = f" ({meta['year']})" if meta.get("year") else ""
    badge = " 🎙️ <b>Amharic Dubbed (በትርጉም)</b>" if amharic_dubbed else " 🇪🇹 <b>Amharic Movie</b>"
    poster_cap = f"🎬 <b>{pub_title}{yr_str}</b> •{badge}\n"
    if meta.get("genres"): poster_cap += f"🎭 <b>Genre:</b> {meta['genres']}  "
    if meta.get("rating"): poster_cap += f"⭐ <b>{meta['rating']}</b>"
    if meta.get("plot"): poster_cap += f"\n📖 <i>{meta['plot'][:240]}</i>"
    poster_cap += "\n\n👇 <i>Watch or download the full movie directly below!</i>"

    poster_target = meta.get("poster_url") or poster_media_or_url
    if poster_target:
        try:
            await client.send_file(dest_channel, file=poster_target, caption=poster_cap, parse_mode="HTML")
            await asyncio.sleep(0.6)
        except Exception:
            if poster_media_or_url and poster_media_or_url != poster_target:
                try: await client.send_file(dest_channel, file=poster_media_or_url, caption=poster_cap, parse_mode="HTML")
                except Exception: pass
    return await publish_file_with_green_buttons(dest_channel, video_media, final_caption, is_series=False)

async def harvest_channel_or_bot(source_ref: str, mode: str = "auto", limit: int = 20) -> str:
    """
    Advanced Channel & Bot Harvester for Amharic Dubbed Movies & Amharic Movies (Screenshots 3, 4, 6, 7):
    - Reads target channel/bot (e.g. 'ህንድ ፊልም በትርጉም', 'ህንድ ፊልም Store', 'ትርጉም BOT', '@Amharic_Films', '@Hindi_Amharic').
    - Clicks '📁 Download ↗' inline URL/callback buttons automatically (joins linked store channel or triggers bot).
    - Pairs adjacent Poster photo/JPG + Video (.avi/.mp4/.mkv).
    - Looks up REAL movie metadata via TMDB + OMDb + Gemini AI.
    - Auto-creates 'amharic_dubbed' channel for dubbed foreign films, or uses 'amharic' channel for original Amharic films.
    - Publishes Poster + cleanly captioned Movie with green brand buttons and zero spam!
    """
    matches = await resolve_dialog_or_channel(source_ref)
    if not matches:
        return f"⚠️ Could not find channel or bot matching <code>{source_ref}</code>. Make sure your account joined it or pass its @username."
    src_key, src_id, src_name = matches[0]
    src_low = f"{src_name} {src_key}".lower()

    if mode == "auto":
        is_dubbed_source = bool(re.search(r"ትርጉም|በትርጉም|hindi_amharic|ህንድ|dub", src_low))
        mode = "amharic_dubbed" if is_dubbed_source else ("amharic" if re.search(r"amharic|አማርኛ|ethiopi", src_low) else "amharic_dubbed")

    dest_ch = await get_or_create_genre_channel("amharic_dubbed" if mode == "amharic_dubbed" else "amharic")
    msgs = [m async for m in client.iter_messages(src_id, limit=min(max(limit * 3, 25), 120))]
    msgs.reverse()  # chronological order so Poster comes right before Video!

    published, clicked_stores, skipped = 0, set(), 0
    pending_poster_media, pending_poster_text = None, ""

    for m in msgs:
        if published >= limit: break
        if is_harvested(src_id, m.id): skipped += 1; continue

        # Case 1: Promo post with 'Download' inline button (Screenshot 3: ህንድ ፊልም በትርጉም -> ህንድ ፊልም Store)
        if m.buttons and not (m.video or (m.document and (m.file.size or 0) >= MIN_VIDEO_SIZE_BYTES)):
            for row in m.buttons:
                for btn in row:
                    bt = (btn.text or "").lower()
                    burl = getattr(btn, "url", None) or ""
                    if any(w in bt for w in ["download", "store", "get movie", "watch", "ፊልም"]):
                        if burl and "t.me/" in burl.lower():
                            if "start=" in burl.lower():
                                await smart_click_button(btn)
                                await asyncio.sleep(2.5)
                            elif burl not in clicked_stores:
                                clicked_stores.add(burl)
                                await auto_join_channel(burl)
                                await asyncio.sleep(1.5)
                        else:
                            await smart_click_button(btn)
                            await asyncio.sleep(2.0)
            if m.photo:
                pending_poster_media, pending_poster_text = m.media, (m.text or "")
            mark_harvested(src_id, m.id)
            continue

        # Case 2: Poster photo or .jpg/.png document (Screenshot 6: kaminey.jpg & Screenshot 7: አልቦ photo)
        is_img_doc = bool(m.document and m.file and ((m.file.mime_type or "").startswith("image/") or (m.file.name or "").lower().endswith((".jpg", ".jpeg", ".png", ".webp"))))
        if m.photo or is_img_doc:
            pending_poster_media = m.media
            pending_poster_text = (m.text or "") or (m.file.name if m.file else "")
            continue

        # Case 3: Actual Video file (Screenshot 4: Delhi 2021.avi, Screenshot 6: KAMINEY.avi, Screenshot 7: ALBO.MP4)
        if m.video or (m.document and (m.file.size or 0) >= MIN_VIDEO_SIZE_BYTES):
            fn = (m.file.name if m.file else "") or ""
            sz = (m.file.size if m.file else 0) or 0
            cap = m.text or ""
            # Combine video filename + paired poster caption (ignoring spam @mentions)
            clean_poster_hint = re.sub(r"@[A-Za-z0-9_]+|Share|ምርጥ\s*ፊልም", " ", pending_poster_text or "", flags=re.I).strip()
            lookup_seed = clean_for_movie_lookup(fn) or clean_for_movie_lookup(clean_poster_hint) or fn or clean_poster_hint
            meta = await fetch_meta(lookup_seed, extract_year_from_text(fn), force_type="movie")

            amh_dub = (mode == "amharic_dubbed")
            if amh_dub and (meta.get("language") or "").lower() == "am":
                amh_dub = False
            target_ch = await get_or_create_genre_channel("amharic_dubbed" if amh_dub else "amharic")
            norm_pub = normalize_title_key(meta.get("public_title") or lookup_seed)
            v_key = ("AMH_DUB_" if amh_dub else "AMH_") + extract_movie_variant_key(fn, extract_resolution_tag(fn, "HD"), 2 if amh_dub else 1)

            if is_already_in_any_channel(norm_pub, "MOVIE", v_key):
                mark_harvested(src_id, m.id); skipped += 1
                pending_poster_media, pending_poster_text = None, ""
                continue

            amh_native = clean_poster_hint.splitlines()[0].strip() if (not amh_dub and re.search(r"[\u1200-\u137F]", clean_poster_hint)) else ""
            final_cap = build_final_caption(fn, cap, meta, sz, "MOVIE", amharic_dubbed=amh_dub, amharic_native_title=amh_native)
            sent = await publish_poster_and_movie(target_ch, m.media, pending_poster_media, final_cap, meta, amharic_dubbed=amh_dub)
            if sent:
                record_indexed_file(target_ch, sent.id, meta["public_title"], "MOVIE", extract_resolution_tag(fn, "HD") or "HD", v_key, 2 if amh_dub else 1, fn or meta["public_title"])
                mark_harvested(src_id, m.id)
                published += 1
                pending_poster_media, pending_poster_text = None, ""
                await asyncio.sleep(2.2)

    # If we joined a linked Store channel via 'Download' button (Screenshot 3 -> Screenshot 4), harvest it too!
    store_note = ""
    if clicked_stores and published == 0:
        store_note = f"\n🔗 Clicked & requested/joined <code>{len(clicked_stores)}</code> linked Store channel(s). Once approved, say <i>\"harvest Store channel\"</i> to pull all movies with real metadata & posters!"
    return (
        f"✅ <b>Harvest Complete from <code>{src_name}</code></b>\n"
        f"• <b>Mode:</b> <code>{'Amharic Dubbed (በትርጉም)' if mode == 'amharic_dubbed' else 'Amharic Movies'}</code>\n"
        f"• <b>Published (Poster + Movie):</b> <code>{published}</code> | <b>Skipped:</b> <code>{skipped}</code>"
        f"{store_note}"
    )

async def update_series_index_card(meta: dict, ep_tag: str, force_resend: bool = False):
    """1 bot per series (randomly & fairly balanced), NO duplicate backup bots, NO quality tags on index cards."""
    if not BOT_POOL or not ep_tag or ep_tag == "MOVIE": return
    index_ch = SERIES_INDEX_CHANNEL or load_all_channels_from_db().get("series_index", 0)
    if not index_ch or index_ch == DEFAULT_CHANNELS["other"]: return
    pub_title = meta.get("public_title") or "Series"
    clean_t, slug = normalize_title_key(pub_title), make_slug_key(pub_title)
    s_m = re.match(r"^(S\d{2})", ep_tag.upper())
    season_code = s_m.group(1) if s_m else "S01"

    assigned_bot = assign_bot_for_series(slug)
    if not assigned_bot or not assigned_bot.get("username"): return

    conn = sqlite3.connect("storage_index.db")
    row = conn.execute("SELECT index_message_id, seasons_json FROM series_index_cards WHERE slug_key=?", (slug,)).fetchone()
    existing_msg_id = row[0] if row else 0
    seasons_set = set(json.loads(row[1])) if row else set()
    for r_ep in conn.execute("SELECT DISTINCT substr(ep_tag, 1, 3) FROM indexed_files_v4 WHERE slug_key=? AND ep_tag LIKE 'S%' AND message_id > 0", (slug,)).fetchall():
        if r_ep[0]: seasons_set.add(r_ep[0].upper())
    seasons_set.add(season_code)
    sorted_seasons = sorted(list(seasons_set))

    btns = [{"text": f"📺 Season {int(sc[1:]) if sc[1:].isdigit() else 1:02d} ↗", "url": f"https://t.me/{assigned_bot['username']}?start=season_{slug}_{sc}", "style": "primary"} for sc in sorted_seasons]
    rows = [btns[i:i + 2] for i in range(0, len(btns), 2)] + [GREEN_BRAND_ROW]
    yr_str = f" ({meta['year']})" if meta.get("year") else ""
    card_text = (
        f"📺 <b>{pub_title}{yr_str}</b>\n"
        f"🎭 <b>Genre:</b> {meta.get('genres') or 'Series'} • ⭐ <b>{meta.get('rating') or 'HD'}</b>\n"
        f"📦 <b>Seasons:</b> <code>{', '.join(sorted_seasons)}</code>\n\n"
        f"👇 <i>Tap a Season below to view available qualities inside the bot!</i>"
    )
    token = BOT_POOL[0]["token"]
    try:
        if existing_msg_id and force_resend:
            try: await client.delete_messages(index_ch, [existing_msg_id])
            except Exception: pass
            existing_msg_id = 0
        async with aiohttp.ClientSession() as session:
            if existing_msg_id:
                async with session.post(f"https://api.telegram.org/bot{token}/editMessageText", data={"chat_id": index_ch, "message_id": existing_msg_id, "text": card_text, "parse_mode": "HTML", "reply_markup": json.dumps({"inline_keyboard": rows})}, timeout=8) as r:
                    rd = await r.json()
                    if rd.get("ok") or "not modified" in (rd.get("description") or "").lower():
                        conn.execute("INSERT OR REPLACE INTO series_index_cards VALUES (?, ?, ?, ?, ?, ?)", (slug, clean_t, pub_title, index_ch, existing_msg_id, json.dumps(sorted_seasons)))
                        conn.commit(); conn.close(); return
            async with session.post(f"https://api.telegram.org/bot{token}/sendMessage", data={"chat_id": index_ch, "text": card_text, "parse_mode": "HTML", "reply_markup": json.dumps({"inline_keyboard": rows})}, timeout=8) as r:
                d = await r.json()
                if d.get("ok"):
                    conn.execute("INSERT OR REPLACE INTO series_index_cards VALUES (?, ?, ?, ?, ?, ?)", (slug, clean_t, pub_title, index_ch, d["result"]["message_id"], json.dumps(sorted_seasons)))
                    conn.commit()
    except Exception: pass
    finally: conn.close()

async def rebuild_series_index_channel(refill_missing: bool = False) -> dict:
    """
    Full Series Index Repopulation:
    1. Scans ALL storage channels (up to 1500 messages each) to discover EVERY series/season/episode.
    2. Indexes every valid video into SQLite.
    3. Rebuilds EVERY Series Index Card cleanly (1 bot per series, random balanced distribution).
    4. If refill_missing=True, checks official TMDB/TVMaze catalogs for every series and automatically queues missing seasons/episodes from your bots!
    """
    await sync_created_channels_from_dialogs()
    ch_map = load_all_channels_from_db()
    index_ch = SERIES_INDEX_CHANNEL or ch_map.get("series_index", 0)
    if not index_ch or index_ch == DEFAULT_CHANNELS["other"]:
        index_ch = await get_or_create_genre_channel("series_index")
    old_ids = [m.id async for m in client.iter_messages(index_ch, limit=800)]
    for i in range(0, len(old_ids), 100):
        try: await client.delete_messages(index_ch, old_ids[i:i + 100]); await asyncio.sleep(0.4)
        except Exception: pass

    conn = sqlite3.connect("storage_index.db")
    conn.execute("DELETE FROM series_index_cards")
    conn.execute("DELETE FROM series_bot_assignments")
    conn.commit(); conn.close()

    series_map = {}
    scanned_cids = list(dict.fromkeys([cid for k, cid in ch_map.items() if cid and cid != index_ch]))
    for cid in scanned_cids:
        try:
            async for m in client.iter_messages(cid, limit=1500):
                if not (m.video or m.document): continue
                fn = (m.file.name if m.file else "") or ""
                txt = f"{fn}\n{m.text or ''}"
                ep_tag = extract_season_ep_tag(txt, "S01")
                if ep_tag == "MOVIE": continue
                real_fn = extract_real_filename(fn, m.text or "")
                clean_t = normalize_title_key(real_fn)
                if clean_t == "unknown": continue
                res_tag, at = extract_resolution_tag(txt, ""), extract_audio_tier(txt)
                v_key = extract_movie_variant_key(txt, res_tag, at)
                record_indexed_file(cid, m.id, clean_t, ep_tag, res_tag or "STD", v_key, at, real_fn)
                series_map.setdefault(make_slug_key(clean_t), (clean_t, set()))[1].add(ep_tag)
        except Exception: pass

    sent_cards, refill_queued = 0, []
    for slug, (clean_t, ep_tags) in series_map.items():
        meta = await fetch_meta(clean_t, force_type="series")
        await update_series_index_card(meta, sorted(list(ep_tags))[0], force_resend=True)
        sent_cards += 1
        if refill_missing:
            cat = await fetch_official_catalog(meta.get("public_title") or clean_t)
            have_map = get_indexed_seasons_and_eps(clean_t)
            missing_seasons = []
            for s_num, official_eps in sorted((cat.get("seasons") or {}).items()):
                have_eps = set(have_map.get(s_num, []))
                missing_eps = [e for e in official_eps if e not in have_eps]
                if len(missing_eps) == len(official_eps):
                    missing_seasons.append(s_num)
                elif missing_eps:
                    TITLE_QUEUE.append(({"raw": f"{meta['public_title']} S{s_num:02d}", "title": meta["public_title"], "year": meta.get("year"), "media_type": "series", "seasons": [s_num], "season": s_num, "episodes": missing_eps, "mode": "missing", "manual": True}, True))
                    refill_queued.append(f"{meta['public_title']} S{s_num:02d} ({len(missing_eps)} eps)")
            if missing_seasons:
                TITLE_QUEUE.append(({"raw": f"{meta['public_title']} S{missing_seasons}", "title": meta["public_title"], "year": meta.get("year"), "media_type": "series", "seasons": missing_seasons, "season": missing_seasons[0], "episodes": None, "mode": "missing", "manual": True}, True))
                refill_queued.append(f"{meta['public_title']} S{missing_seasons}")
        await asyncio.sleep(1.0)
    if refill_queued:
        asyncio.create_task(process_queue())
    return {"cards": sent_cards, "channels_scanned": len(scanned_cids), "refill_queued": refill_queued}

# ============================================================================
# 6. DELIVERY BOTS (REAL-ONLY QUALITIES + 10-MIN AUTO-DELETE WITH FORWARD WARNING)
# ============================================================================
async def _bot_api_post(session: aiohttp.ClientSession, token: str, method: str, data: dict) -> dict:
    try:
        async with session.post(f"https://api.telegram.org/bot{token}/{method}", data=data, timeout=12) as r:
            return await r.json()
    except Exception: return {}

async def poll_single_delivery_bot(bot_obj: dict):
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
                            if not chat_id: continue
                            slug, s_code, vf, label = None, None, None, ""
                            m_tok = re.fullmatch(r"dlq_([a-f0-9]{12})", cb_data)
                            m_all = re.fullmatch(r"dlall_([a-z0-9]+)_(S\d{2})", cb_data, re.I)
                            m_leg = re.fullmatch(r"dlq_([a-z0-9]+)_(S\d{2})_([A-Z0-9_]+)", cb_data, re.I)
                            if m_tok:
                                rec = lookup_delivery_cb_token(m_tok.group(1))
                                if rec: slug, s_code, vf, label = rec
                            elif m_all:
                                slug, s_code, vf, label = m_all.group(1).lower(), m_all.group(2).upper(), "ALL", "All Available"
                            elif m_leg:
                                slug, s_code, vf = m_leg.group(1).lower(), m_leg.group(2).upper(), m_leg.group(3).upper()
                                label = "All Available" if vf == "ALL" else format_variant_key_human(vf)
                            if not slug or not s_code:
                                await _bot_api_post(session, token, "answerCallbackQuery", {"callback_query_id": cb.get("id"), "text": "⚠️ Menu expired. Open the Season link again.", "show_alert": True}); continue
                            rows = get_season_messages_for_slug(slug, s_code, variant_filter=vf)
                            if not rows:
                                await _bot_api_post(session, token, "answerCallbackQuery", {"callback_query_id": cb.get("id"), "text": "⚠️ No verified files available for this quality.", "show_alert": True}); continue
                            await _bot_api_post(session, token, "answerCallbackQuery", {"callback_query_id": cb.get("id"), "text": f"📥 Sending {len(rows)} file(s)..."})
                            if src_menu_id: schedule_bot_auto_delete(bot_username, chat_id, src_menu_id)
                            hdr = await _bot_api_post(session, token, "sendMessage", {"chat_id": chat_id, "text": f"📺 <b>Delivering {len(rows)} episode(s) — Season {s_code[1:]} ({label})...</b>", "parse_mode": "HTML"})
                            if hdr.get("ok"): schedule_bot_auto_delete(bot_username, chat_id, hdr["result"]["message_id"])
                            delivered_ids = []
                            for src_ch, src_mid, _, _, _ in rows:
                                cp = await _bot_api_post(session, token, "copyMessage", {"chat_id": chat_id, "from_chat_id": src_ch, "message_id": src_mid, "reply_markup": json.dumps(GREEN_BOT_API_MARKUP)})
                                if cp.get("ok") and (cp.get("result") or {}).get("message_id"):
                                    mid = cp["result"]["message_id"]; delivered_ids.append(mid)
                                    schedule_bot_auto_delete(bot_username, chat_id, mid)
                                await asyncio.sleep(0.45)
                            if delivered_ids:
                                warn = await _bot_api_post(session, token, "sendMessage", {
                                    "chat_id": chat_id,
                                    "text": f"⏳ <b>Auto-Delete Warning ({del_mins} Minutes)</b>\n\n✅ Delivered <b>{len(delivered_ids)}</b> verified file(s).\n⚠️ <b>Please forward or save these files right now!</b>\n🗑️ They will be <b>automatically deleted in {del_mins} minutes</b>.",
                                    "parse_mode": "HTML"
                                })
                                if warn.get("ok"): schedule_bot_auto_delete(bot_username, chat_id, warn["result"]["message_id"])
                            continue

                        msg = upd.get("message") or {}
                        text, chat_id = (msg.get("text") or "").strip(), (msg.get("chat") or {}).get("id")
                        if not chat_id or not text.startswith("/start"): continue
                        m = re.match(r"^/start\s+season_([a-z0-9]+)_(S\d{2})", text, re.I)
                        if not m:
                            r_m = await _bot_api_post(session, token, "sendMessage", {"chat_id": chat_id, "text": "🎬 Tap any Season button in our Series Index Channel to see confirmed available qualities!", "parse_mode": "HTML"})
                            if r_m.get("ok"): schedule_bot_auto_delete(bot_username, chat_id, r_m["result"]["message_id"])
                            continue
                        slug, s_code = m.group(1).lower(), m.group(2).upper()
                        s_num = int(s_code[1:]) if s_code[1:].isdigit() else 1
                        variants = get_available_season_variants(slug, s_code)
                        all_rows = get_season_messages_for_slug(slug, s_code, variant_filter="ALL")
                        if not variants or not all_rows:
                            em = await _bot_api_post(session, token, "sendMessage", {"chat_id": chat_id, "text": f"⚠️ <b>Season {s_num:02d}</b> has no verified files uploaded yet.\n<i>Check back soon!</i>", "parse_mode": "HTML"})
                            if em.get("ok"): schedule_bot_auto_delete(bot_username, chat_id, em["result"]["message_id"])
                            continue
                        q_flat = [{"text": f"✅ {v['label']} ({v['ep_count']} {'Eps' if v['ep_count'] > 1 else 'Ep'})", "callback_data": f"dlq_{register_delivery_cb_token(slug, s_code, v['variant_key'], v['label'])}", "style": "primary"} for v in variants]
                        q_btns = [q_flat[i:i + 2] for i in range(0, len(q_flat), 2)]
                        if len(variants) > 1:
                            q_btns.append([{"text": f"📦 Send All ({len(all_rows)} Files)", "callback_data": f"dlall_{slug}_{s_code}", "style": "success"}])
                        menu_m = await _bot_api_post(session, token, "sendMessage", {"chat_id": chat_id, "text": f"📺 <b>Season {s_num:02d} — Available Qualities</b>\n👇 <i>Select a confirmed quality below (auto-deletes in {del_mins} min):</i>", "parse_mode": "HTML", "reply_markup": json.dumps({"inline_keyboard": q_btns})})
                        if menu_m.get("ok"): schedule_bot_auto_delete(bot_username, chat_id, menu_m["result"]["message_id"])
            except Exception: await asyncio.sleep(4)

async def init_all_delivery_bots():
    global BOT_POOL
    roles = ["series", "movies", "backup"]
    async with aiohttp.ClientSession() as session:
        for idx, tok in enumerate(RAW_BOT_TOKENS):
            try:
                async with session.get(f"https://api.telegram.org/bot{tok}/getMe", timeout=8) as r:
                    d = await r.json()
                    if d.get("ok"):
                        b = {"token": tok, "username": d["result"].get("username", ""), "role": roles[idx] if idx < 3 else "backup"}
                        BOT_POOL.append(b); asyncio.create_task(poll_single_delivery_bot(b))
            except Exception: pass
    for cid in set(load_all_channels_from_db().values()):
        await promote_all_bots_in_channel(cid)

# ============================================================================
# 7. SURGICAL DELETE, SURGICAL RENAME, DEDUP, .SYNCBOT & .SYNCTURSO
# ============================================================================
async def delete_targeted_media(title: str, season: int = None, episodes: list = None, channel_key: str = None) -> str:
    """Surgical deletion: delete an entire series/movie, OR only Season X, OR only specific episodes like S02E05!"""
    await sync_created_channels_from_dialogs()
    clean_q = normalize_title_key(title)
    if not clean_q or clean_q == "unknown": return "⚠️ Invalid title for deletion."
    ch_map = load_all_channels_from_db()
    cids = [ch_map[channel_key.lower()]] if (channel_key and channel_key.lower() in ch_map) else sorted(list(set(ch_map.values())))
    ep_set = {int(e) for e in episodes} if episodes else None
    deleted = 0

    for cid in cids:
        try:
            to_del = []
            async for m in client.iter_messages(cid, search=title, limit=120):
                txt = f"{m.file.name if m.file else ''}\n{m.text or ''}"
                if not is_strict_title_and_year_match(txt, clean_q): continue
                ep_tag = extract_season_ep_tag(txt, "S01")
                if season is not None:
                    s_m = re.match(r"^S(\d{2})E(\d{2,3})$", ep_tag)
                    if not s_m or int(s_m.group(1)) != int(season): continue
                    if ep_set is not None and int(s_m.group(2)) not in ep_set: continue
                elif ep_set is not None:
                    s_m = re.match(r"^S(\d{2})E(\d{2,3})$", ep_tag)
                    if not s_m or int(s_m.group(2)) not in ep_set: continue
                to_del.append(m.id)
            if to_del:
                for i in range(0, len(to_del), 100):
                    await client.delete_messages(cid, to_del[i:i + 100])
                deleted += len(to_del)
        except Exception: pass

    slug = make_slug_key(clean_q)
    conn = sqlite3.connect("storage_index.db")
    if season is None and ep_set is None:
        conn.execute("DELETE FROM indexed_files_v4 WHERE clean_title=? OR slug_key=?", (clean_q, slug))
        conn.execute("DELETE FROM series_index_cards WHERE slug_key=?", (slug,))
        conn.execute("DELETE FROM crawler_history WHERE clean_title=?", (clean_q,))
    elif season is not None and ep_set is None:
        conn.execute("DELETE FROM indexed_files_v4 WHERE (clean_title=? OR slug_key=?) AND ep_tag LIKE ?", (clean_q, slug, f"S{int(season):02d}%"))
    else:
        for e in (ep_set or []):
            tag = f"S{int(season):02d}E{int(e):02d}" if season is not None else f"%E{int(e):02d}"
            conn.execute("DELETE FROM indexed_files_v4 WHERE (clean_title=? OR slug_key=?) AND ep_tag LIKE ?", (clean_q, slug, tag))
    conn.commit(); conn.close()
    scope = f"S{int(season):02d}" + (f" Eps {sorted(list(ep_set))}" if ep_set else "") if season is not None else "All posts"
    return f"🗑️ <b>Deleted <code>{deleted}</code> post(s)</b> for <code>{title}</code> ({scope}) and cleaned SQLite index."

async def rename_targeted_media_or_channel(target_type: str, target: str, new_name: str = None, season: int = None, episode: int = None) -> str:
    if (target_type or "").lower() == "channel":
        matches = await resolve_dialog_or_channel(target)
        if not matches: return f"⚠️ No channel matching <code>{target}</code>."
        _, cid, old_nm = matches[0]
        try:
            await client(EditTitleRequest(channel=cid, title=new_name.strip()))
            conn = sqlite3.connect("storage_index.db"); conn.execute("UPDATE dynamic_channels SET title=? WHERE channel_id=?", (new_name.strip(), cid)); conn.commit(); conn.close()
            return f"✏️ <b>Renamed Channel:</b> <code>{old_nm}</code> ➔ <code>{new_name.strip()}</code>"
        except Exception as e: return f"⚠️ Rename failed: <code>{redact_secrets(e)}</code>"

    # Re-caption / rename media posts using real TMDB/OMDb API or custom new_name
    await sync_created_channels_from_dialogs()
    meta = await fetch_meta(new_name or target)
    if new_name: meta["public_title"] = new_name.strip()
    updated = 0
    for cid in sorted(list(set(load_all_channels_from_db().values()))):
        try:
            async for m in client.iter_messages(cid, search=target, limit=60):
                if not (m.video or m.document): continue
                fn, txt = (m.file.name if m.file else "") or "", m.text or ""
                if not is_strict_title_and_year_match(f"{fn}\n{txt}", target): continue
                ep_tag = extract_season_ep_tag(f"{fn}\n{txt}", "S01")
                if season is not None and not ep_tag.startswith(f"S{int(season):02d}"): continue
                if episode is not None and not ep_tag.endswith(f"E{int(episode):02d}"): continue
                new_cap = build_final_caption(fn, txt, meta, m.file.size if m.file else 0, ep_tag)
                try:
                    await client.edit_message(cid, m.id, new_cap, buttons=INLINE_BUTTONS, parse_mode="HTML")
                    updated += 1; await asyncio.sleep(0.8)
                except Exception: pass
        except Exception: pass
    return f"✏️ <b>Renamed/Updated <code>{updated}</code> post(s)</b> to <code>{meta['public_title']}</code>."

async def deduplicate_storage_channels(target_filter: str = None) -> dict:
    await sync_created_channels_from_dialogs()
    ch_map = load_all_channels_from_db()
    index_ch = SERIES_INDEX_CHANNEL or ch_map.get("series_index", 0)
    target_cids = list(dict.fromkeys([m[1] for m in await resolve_dialog_or_channel(target_filter)])) if (target_filter and target_filter.lower() not in ("all", "*")) else list(dict.fromkeys([cid for cid in ch_map.values() if cid and cid != index_ch]))
    seen, deleted, scanned = {}, 0, 0
    for cid in target_cids:
        try:
            async for m in client.iter_messages(cid, limit=400):
                if not (m.video or m.document): continue
                sz = (m.file.size if m.file else 0) or 0
                if sz < 1024 * 1024: continue
                scanned += 1
                fn, txt = (m.file.name if m.file else "") or "", f"{m.file.name if m.file else ''}\n{m.text or ''}"
                t_key = normalize_title_key(extract_real_filename(fn, m.text or ""))
                if t_key == "unknown": continue
                ep_tag, res_tag, at = extract_season_ep_tag(txt, "S01"), extract_resolution_tag(txt, ""), extract_audio_tier(txt)
                v_key = extract_movie_variant_key(txt, res_tag, at)
                s1, s2 = f"SZ:{t_key}:{ep_tag}:{sz}", f"VR:{t_key}:{ep_tag}:{v_key}"
                dup = seen.get(s1) or seen.get(s2)
                if dup:
                    pcid, pmid, pt = dup
                    try:
                        await client.delete_messages(pcid if at > pt else cid, [pmid if at > pt else m.id])
                        deleted += 1
                    except Exception: pass
                    if at > pt: seen[s1] = seen[s2] = (cid, m.id, at)
                    await asyncio.sleep(0.35)
                else: seen[s1] = seen[s2] = (cid, m.id, at)
        except Exception: pass
    return {"scanned": scanned, "deleted": deleted, "channels": len(target_cids)}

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
        async with session.post(f"{base}/api/v1/admin/bulk-sync", headers={"Content-Type": "application/json", "X-Sync-Secret": WEBHOOK_SECRET, "X-Requested-With": "XMLHttpRequest"}, json={"items": items, "finalize": finalize}, timeout=30) as r:
            return r.status == 200 and bool((await r.json()).get("success"))
    except Exception: return False

async def turso_pipeline_batch(session: aiohttp.ClientSession, stmts: list) -> bool:
    if not stmts or not TURSO_DATABASE_URL or not TURSO_AUTH_TOKEN: return False
    base = re.sub(r"^(?:libsql|turso)://", "https://", TURSO_DATABASE_URL, flags=re.I).rstrip("/")
    reqs = [{"type": "execute", "stmt": {"sql": sql, "args": [_turso_arg(a) for a in args]}} for sql, args in stmts] + [{"type": "close"}]
    try:
        async with session.post(f"{base}/v2/pipeline", headers={"Authorization": f"Bearer {TURSO_AUTH_TOKEN}", "Content-Type": "application/json"}, json={"requests": reqs}, timeout=25) as r:
            return r.status == 200 and not any(x.get("type") == "error" for x in ((await r.json()).get("results") or []))
    except Exception: return False

async def bulk_sync_channels_to_turso(target_filter: str = "all", limit_per_channel: int = None) -> dict:
    global SYNCTURSO_RUNNING, SYNCTURSO_STOP
    if SYNCTURSO_RUNNING: return {"ok": False, "msg": "Already running! Send .syncturso stop."}
    use_worker = bool(WEBHOOK_SECRET)
    if not use_worker and (not TURSO_DATABASE_URL or not TURSO_AUTH_TOKEN): return {"ok": False, "msg": "Missing TELEGRAM_WEBHOOK_SECRET or Turso env vars."}
    SYNCTURSO_RUNNING, SYNCTURSO_STOP = True, False
    indexed_files, unique_titles, batches_sent, batch_errors = 0, set(), 0, 0
    try:
        await sync_created_channels_from_dialogs()
        ch_map = load_all_channels_from_db()
        index_ch = SERIES_INDEX_CHANNEL or ch_map.get("series_index", 0)
        verify_ch = int(os.environ.get("VERIFY_CHANNEL_ID", "0") or "0")
        target_cids = list(dict.fromkeys([m[1] for m in await resolve_dialog_or_channel(target_filter)])) if (target_filter and target_filter.lower() not in ("all", "*")) else list(dict.fromkeys([cid for cid in ch_map.values() if cid and cid != index_ch and cid != verify_ch]))
        now_iso, now_ep = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), int(time.time())
        sql_batch, worker_batch = [], []
        async with aiohttp.ClientSession() as session:
            for cid in target_cids:
                if SYNCTURSO_STOP: break
                async for m in client.iter_messages(cid, limit=limit_per_channel):
                    if SYNCTURSO_STOP: break
                    if not (m.video or m.document): continue
                    fn, mime, sz = (m.file.name if m.file else "") or "", (m.file.mime_type if m.file else "") or "video/mp4", (m.file.size if m.file else 0) or 0
                    if mime.startswith(("image/", "audio/")) or fn.lower().endswith((".srt", ".sub", ".ass", ".txt", ".jpg", ".png", ".webp")) or (not m.video and sz < 1024 * 1024): continue
                    txt = f"{fn}\n{m.text or ''}"; rfn = extract_real_filename(fn, m.text or ""); ct = normalize_title_key(rfn)
                    if ct == "unknown": continue
                    ep_tag, res_tag, yr = extract_season_ep_tag(txt, "S01"), extract_resolution_tag(txt, "HD") or "HD", extract_year_from_text(txt)
                    is_ep = ep_tag != "MOVIE"; sm = re.match(r"S(\d+)E(\d+)", ep_tag) if is_ep else None
                    s_num, e_num = (int(sm.group(1)), int(sm.group(2))) if sm else (None, None)
                    meta = await fetch_meta(ct, yr, force_type="series" if is_ep else "movie")
                    pub = meta["public_title"]; norm_pub = normalize_title_key(pub); pk = _translit_key(pub); fyr = meta["year"] or yr
                    poster = meta.get("poster_url") or f"/api/v1/poster-svg?title={quote_plus(pub)}&year={fyr or ''}"
                    raw_meta = json.dumps({"v107": True, "updatedAtEpoch": now_ep, "last_enriched_at": now_iso, "tmdbId": meta.get("tmdb_id"), "Type": "series" if meta.get("is_series") else "movie", "tmdbRating": (meta.get("rating") or "").split("/")[0] or None})
                    copy_uid = f"copy_{cid}_{m.id}"; unique_titles.add((norm_pub, fyr))
                    q_lbl = f"SEASON {s_num or 1} · EP {e_num or 1} ({res_tag})" if is_ep else res_tag
                    if use_worker:
                        worker_batch.append({"pub_title": pub, "norm_pub": norm_pub, "pk": pk, "final_yr": fyr, "genre": meta.get("genres"), "plot": meta.get("plot"), "tmdb_rating": (meta.get("rating") or "").split("/")[0] or None, "poster": poster, "content_type": "series" if meta.get("is_series") else "movie", "source": "TMDB" if meta.get("tmdb_id") else "Catalog", "now_iso": now_iso, "raw_meta": raw_meta, "copy_uid": copy_uid, "cid": int(cid), "mid": int(m.id), "real_fn": rfn, "sz": int(sz), "media_type": "video" if m.video else "document", "mime": mime, "qual_label": q_lbl, "raw_caption": (m.text or "")[:1500], "s_num": s_num, "e_num": e_num})
                        if len(worker_batch) >= 35:
                            if await send_worker_bulk_batch(session, worker_batch, False): batches_sent += 1
                            else: batch_errors += 1
                            worker_batch.clear()
                    else:
                        sql_batch.append(("INSERT INTO movies (title, normalized_title, phonetic_key, original_title, official_title, release_year, genre, plot, tmdb_rating, poster_url, content_type, metadata_source, metadata_verified_at, metadata_json) SELECT ?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11,?12,?13,?14 WHERE NOT EXISTS (SELECT 1 FROM movies WHERE normalized_title=?2 AND COALESCE(release_year,0)=COALESCE(?6,0))", [pub, norm_pub, pk, pub, pub, fyr, meta.get("genres"), meta.get("plot"), (meta.get("rating") or "").split("/")[0] or None, poster, "series" if meta.get("is_series") else "movie", "TMDB" if meta.get("tmdb_id") else "Catalog", now_iso, raw_meta]))
                        sql_batch.append(("INSERT INTO movie_files (movie_id, file_id, file_unique_id, storage_channel_id, storage_message_id, file_name, file_size, media_type, mime_type, quality, raw_caption, season_num, episode_num, is_available) SELECT id, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12, ?13, ?14, 1 FROM movies WHERE normalized_title=?1 AND COALESCE(release_year,0)=COALESCE(?2,0) LIMIT 1 ON CONFLICT(file_unique_id) DO UPDATE SET storage_channel_id=excluded.storage_channel_id, storage_message_id=excluded.storage_message_id, quality=excluded.quality, is_available=1", [norm_pub, fyr, copy_uid, copy_uid, int(cid), int(m.id), rfn, int(sz), "video" if m.video else "document", mime, q_lbl, (m.text or "")[:1500], s_num, e_num]))
                        if len(sql_batch) >= 100:
                            if await turso_pipeline_batch(session, sql_batch): batches_sent += 1
                            else: batch_errors += 1
                            sql_batch.clear()
                    indexed_files += 1
            if use_worker:
                if await send_worker_bulk_batch(session, worker_batch, True): batches_sent += 1
                else: batch_errors += 1
            else:
                if sql_batch:
                    if await turso_pipeline_batch(session, sql_batch): batches_sent += 1
                    else: batch_errors += 1
                await turso_pipeline_batch(session, [("INSERT INTO movies_fts(movies_fts) VALUES('rebuild')", []), ("DELETE FROM metadata_cache WHERE cache_key IN ('catalog_4h_snapshot','home_rails_snapshot')", [])])
        return {"ok": True, "mode": "Dual D1+Turso" if use_worker else "Turso Direct", "files": indexed_files, "titles": len(unique_titles), "batches": batches_sent, "errors": batch_errors, "channels": len(target_cids)}
    finally: SYNCTURSO_RUNNING = False

async def sync_channels_to_website_bot(target_filter: str = None, limit_per_channel: int = 500):
    global SYNCBOT_RUNNING, SYNCBOT_STOP
    if SYNCBOT_RUNNING: return {"ok": False, "msg": "Already running! Send .syncbot stop."}
    if not WEBSITE_BOT_USERNAME: return {"ok": False, "msg": "Set WEBSITE_BOT_USERNAME in env vars."}
    SYNCBOT_RUNNING, SYNCBOT_STOP = True, False
    forwarded, skipped, failed, dups_deleted = 0, 0, 0, 0
    seen_sync = set()
    try:
        await sync_created_channels_from_dialogs()
        ch_map = load_all_channels_from_db()
        index_ch = SERIES_INDEX_CHANNEL or ch_map.get("series_index", 0)
        verify_ch = int(os.environ.get("VERIFY_CHANNEL_ID", "0") or "0")
        target_cids = list(dict.fromkeys([m[1] for m in await resolve_dialog_or_channel(target_filter)])) if (target_filter and target_filter.lower() not in ("all", "*")) else list(dict.fromkeys([cid for cid in ch_map.values() if cid and cid != index_ch and cid != verify_ch]))
        for cid in target_cids:
            if SYNCBOT_STOP: break
            unlocked = False
            try:
                async for m in client.iter_messages(cid, limit=limit_per_channel):
                    if SYNCBOT_STOP: break
                    if not (m.video or m.document): continue
                    fn, mime, sz = (m.file.name if m.file else "") or "", (m.file.mime_type if m.file else "") or "", (m.file.size if m.file else 0) or 0
                    if mime.startswith(("image/", "audio/")) or fn.lower().endswith((".srt", ".sub", ".ass", ".txt", ".jpg", ".png", ".webp")) or (not m.video and sz < 1024 * 1024): continue
                    txt = f"{fn}\n{m.text or ''}"; rfn = extract_real_filename(fn, m.text or ""); tk = normalize_title_key(rfn)
                    ep_tag, res_tag, at = extract_season_ep_tag(txt, "S01"), extract_resolution_tag(txt, ""), extract_audio_tier(txt)
                    vk = extract_movie_variant_key(txt, res_tag, at)
                    sig = f"{tk}:{ep_tag}:{vk}:{sz}"
                    if tk != "unknown" and sig in seen_sync:
                        try: await client.delete_messages(cid, [m.id]); dups_deleted += 1
                        except Exception: pass
                        continue
                    if tk != "unknown":
                        seen_sync.add(sig)
                        record_indexed_file(cid, m.id, tk, ep_tag, res_tag or "STD", vk, at, rfn)
                        if ep_tag != "MOVIE": await update_series_index_card(await fetch_meta(tk, force_type="series"), ep_tag)
                    if is_msg_synced_to_web(cid, m.id): skipped += 1; continue
                    try:
                        await client.forward_messages(WEBSITE_BOT_USERNAME, m.id, cid)
                        mark_msg_synced_to_web(cid, m.id); forwarded += 1
                    except ChatForwardsRestrictedError:
                        try:
                            await client(ToggleNoForwardsRequest(peer=cid, enabled=False)); unlocked = True; await asyncio.sleep(1.0)
                            await client.forward_messages(WEBSITE_BOT_USERNAME, m.id, cid)
                            mark_msg_synced_to_web(cid, m.id); forwarded += 1
                        except Exception: failed += 1
                    except FloodWaitError as fw:
                        await asyncio.sleep(fw.seconds + 3)
                        try: await client.forward_messages(WEBSITE_BOT_USERNAME, m.id, cid); mark_msg_synced_to_web(cid, m.id); forwarded += 1
                        except Exception: failed += 1
                    except Exception: failed += 1
                    await asyncio.sleep(2.6)
            finally:
                if unlocked:
                    try: await client(ToggleNoForwardsRequest(peer=cid, enabled=True))
                    except Exception: pass
        return {"ok": True, "forwarded": forwarded, "skipped": skipped, "failed": failed, "dups_deleted": dups_deleted, "channels": len(target_cids)}
    finally: SYNCBOT_RUNNING = False

      def stage_or_register_capability(cap_name: str, description: str, python_code: str, auto_activate: bool = False) -> str:
    try:
        ast.parse(python_code)
    except SyntaxError as se:
        return f"❌ Syntax error: {se}"
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_file = f"backups/userbot_backup_{ts}.py"
    try:
        if os.path.exists(__file__):
            shutil.copy2(__file__, backup_file)
    except Exception:
        pass
    with open(f"development/{cap_name}_{ts}.py", "w", encoding="utf-8") as f:
        f.write(python_code)
    conn = sqlite3.connect("storage_index.db")
    conn.execute(
        "INSERT OR REPLACE INTO custom_capabilities (cap_name, description, python_code, active, version, updated_at) VALUES (?, ?, ?, ?, 1, CURRENT_TIMESTAMP)",
        (cap_name, description, python_code, 1 if auto_activate else 0)
    )
    conn.execute(
        "INSERT INTO evolution_history (change_type, summary, backup_path, status) VALUES (?, ?, ?, ?)",
        ("SKILL_PROPOSAL", f"{cap_name}: {description}", backup_file, "ACTIVE" if auto_activate else "WAITING_FOR_APPROVAL")
    )
    conn.commit()
    conn.close()
    return f"🧬 <b>Skill Staged:</b> <code>{cap_name}</code> (Backup: <code>{backup_file}</code>) — send <code>.approve</code> to activate."

async def search_account_intelligence(query: str) -> str:
    q = (query or "").strip()
    if not q:
        return "No query provided."
    hits = []
    for name, cid in list(load_all_channels_from_db().items())[:14]:
        try:
            async for m in client.iter_messages(cid, search=q, limit=5):
                fn = (m.file.name if m.file else "") or (m.text or "").splitlines()[0]
                if fn:
                    hits.append(f"• <b>{name.upper()}:</b> <code>{fn[:65]}</code>")
                if len(hits) >= 15:
                    break
        except Exception:
            pass
        if len(hits) >= 15:
            break
    return "\n".join(hits) if hits else f"No matching files found in storage channels for <code>{q}</code>."

async def inspect_website_intelligence(target_title: str = None) -> str:
    base = (WEB_API_URL or "https://thebackroom.lol").rstrip("/")
    try:
        async with aiohttp.ClientSession() as session:
            url = f"{base}/api/v1/search?q={quote_plus(target_title)}" if target_title else f"{base}/"
            async with session.get(url, timeout=8) as r:
                if r.status == 200:
                    if target_title:
                        return f"🌐 <b>Website Search ({base}):</b>\n<code>{(await r.text())[:300]}</code>"
                    return f"🌐 <b>Website Online:</b> <code>{base}</code> (HTTP 200)"
                return f"🌐 <b>Website Status:</b> HTTP {r.status} ({base})"
    except Exception as e:
        return f"⚠️ Website check error: <code>{redact_secrets(e)}</code>"

async def list_storage_files_summary(target_channel_key: str = "") -> str:
    ch_map = load_all_channels_from_db()
    ck = (target_channel_key or "").strip().lower()
    scans = [(ck, ch_map[ck])] if ck in ch_map else list(ch_map.items())[:12]
    lines = ["📂 <b>Files Found Inside Your Storage Channels:</b>"]
    for kn, cid in scans:
        try:
            titles = []
            async for m in client.iter_messages(cid, limit=20):
                if m.video or m.document:
                    t = normalize_title_key(extract_real_filename(m.file.name if m.file else "", m.text or "")).title()
                    if t != "Unknown" and t not in titles:
                        titles.append(t)
            if titles:
                lines.append(f"• <b>{kn.upper()}</b>: {', '.join(f'<code>{x}</code>' for x in titles[:8])}")
        except Exception:
            pass
    return "\n".join(lines) if len(lines) > 1 else "ℹ️ No video files found."

async def wipe_and_reupload_storage_channel(target_channel_str: str, redownload_from_bots: bool = False) -> str:
    await sync_created_channels_from_dialogs()
    matches = await resolve_dialog_or_channel(target_channel_str)
    if not matches:
        return f"⚠️ No channel matching <code>{target_channel_str}</code>."
    _, cid, full_name = matches[0]
    collected, titles = [], set()
    conn = sqlite3.connect("storage_index.db")
    for r in conn.execute("SELECT DISTINCT clean_title FROM indexed_files_v4 WHERE channel_id=?", (cid,)).fetchall():
        if r[0] and r[0] != "unknown":
            titles.add(r[0])
    async for m in client.iter_messages(cid, limit=500):
        if m.video or m.document:
            tk = normalize_title_key(extract_real_filename(m.file.name if m.file else "", m.text or ""))
            if tk != "unknown":
                titles.add(tk)
            collected.append(m)
    conn.execute("DELETE FROM indexed_files_v4 WHERE channel_id=?", (cid,))
    conn.commit()
    conn.close()
    if redownload_from_bots or not collected:
        ids = [m.id for m in collected]
        for i in range(0, len(ids), 100):
            try:
                await client.delete_messages(cid, ids[i:i + 100])
                await asyncio.sleep(0.5)
            except Exception:
                pass
        for tn in sorted(list(titles)):
            TITLE_QUEUE.append(({"raw": tn.title(), "title": tn, "year": None, "mode": "normal", "season": None, "episodes": None, "manual": True}, True))
        if titles:
            asyncio.create_task(process_queue())
        return f"🗑️ <b>Wiped <code>{full_name}</code> ({len(ids)} posts) & Auto-Queued <code>{len(titles)}</code> Title(s)!</b>"
    collected.reverse()
    reup = 0
    for m in collected:
        try:
            fn, txt = (m.file.name if m.file else "") or "", m.text or ""
            rfn = extract_real_filename(fn, txt)
            meta = await fetch_meta(rfn, extract_year_from_text(rfn))
            if meta.get("title") == "unknown":
                continue
            ep_tag = extract_season_ep_tag(f"{rfn}\n{txt}", "S01")
            res_tag = extract_resolution_tag(f"{rfn}\n{txt}", "")
            at = extract_audio_tier(f"{rfn}\n{txt}")
            vk = extract_movie_variant_key(f"{rfn}\n{txt}", res_tag, at)
            sent = await publish_file_with_green_buttons(cid, m.media, build_final_caption(fn or rfn, txt, meta, m.file.size if m.file else 0, ep_tag), is_series=(ep_tag != "MOVIE"))
            if sent:
                await client.delete_messages(cid, [m.id])
                record_indexed_file(cid, sent.id, meta["public_title"], ep_tag, res_tag or "STD", vk, at, rfn)
                if ep_tag != "MOVIE":
                    await update_series_index_card(meta, ep_tag)
                reup += 1
                await asyncio.sleep(2.5)
        except Exception:
            pass
    return f"♻️ <b>Wiped & Re-Uploaded <code>{reup}</code> files in <code>{full_name}</code>!</b>"

async def resync_files_for_website(target_query: str = None, max_items: int = 8) -> int:
    await sync_created_channels_from_dialogs()
    ch_map = load_all_channels_from_db()
    clean_q = normalize_title_key(target_query) if target_query else None
    seen, resynced = set(), 0
    for cid in list(dict.fromkeys(ch_map.values())):
        if resynced >= max_items:
            break
        try:
            kw = {"limit": 45, **({"search": target_query} if clean_q and clean_q != "unknown" else {})}
            async for m in client.iter_messages(cid, **kw):
                if resynced >= max_items:
                    break
                if not (m.video or m.document) or (m.file and (m.file.size or 0) < MIN_VIDEO_SIZE_BYTES):
                    continue
                fn, txt = (m.file.name if m.file else "") or "", m.text or ""
                rfn = extract_real_filename(fn, txt)
                tk = normalize_title_key(rfn)
                if tk == "unknown" or (clean_q and clean_q not in tk and tk not in clean_q):
                    continue
                ep_tag = extract_season_ep_tag(f"{rfn}\n{txt}", "S01")
                gk = f"{tk}:{ep_tag[:3] if ep_tag != 'MOVIE' else 'MOVIE'}"
                if not target_query and gk in seen:
                    continue
                seen.add(gk)
                meta = await fetch_meta(rfn, extract_year_from_text(rfn))
                dcid = await get_or_create_genre_channel(detect_category(rfn, txt, meta))
                res_tag, at = extract_resolution_tag(f"{rfn}\n{txt}", ""), extract_audio_tier(f"{rfn}\n{txt}")
                vk = extract_movie_variant_key(f"{rfn}\n{txt}", res_tag, at)
                sent = await publish_file_with_green_buttons(dcid, m.media, build_final_caption(fn or rfn, txt, meta, m.file.size if m.file else 0, ep_tag), is_series=(ep_tag != "MOVIE"))
                if sent:
                    await client.delete_messages(cid, [m.id])
                    record_indexed_file(dcid, sent.id, meta["public_title"], ep_tag, res_tag or "STD", vk, at, rfn)
                    if ep_tag != "MOVIE":
                        await update_series_index_card(meta, ep_tag, force_resend=True)
                    resynced += 1
                    await asyncio.sleep(2.5)
        except Exception:
            pass
    return resynced

async def rename_and_readjust_all_channels() -> int:
    await sync_created_channels_from_dialogs()
    fixed, index_ch = 0, SERIES_INDEX_CHANNEL or load_all_channels_from_db().get("series_index", 0)
    for ch_id in sorted(list(set(load_all_channels_from_db().values()))):
        if ch_id == index_ch:
            continue
        try:
            async for msg in client.iter_messages(ch_id, limit=45):
                if not (msg.video or msg.document) or (msg.file and (msg.file.size or 0) < MIN_VIDEO_SIZE_BYTES):
                    continue
                fn, txt = (msg.file.name if msg.file else "") or "", msg.text or ""
                rfn = extract_real_filename(fn, txt)
                if normalize_title_key(rfn) == "unknown":
                    continue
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
                        fixed += 1
                        await asyncio.sleep(2.5)
        except Exception:
            pass
    return fixed

# ============================================================================
# 8. UNIVERSAL INLINE-BUTTON OPERATOR + REAL-TIME AI BUTTON READER
# ============================================================================
def parse_size_mb(text: str) -> float:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(GB|MB|KB)", text or "", re.I)
    if not m: return 0.0
    v, u = float(m.group(1)), m.group(2).upper()
    return v * 1024.0 if u == "GB" else (v / 1024.0 if u == "KB" else v)

def classify_button(btn, msg_text: str = "") -> dict:
    txt = (getattr(btn, "text", None) or "").strip()
    low = txt.lower()
    url = getattr(btn, "url", None) or ""
    raw_cb = getattr(btn, "data", None)
    cb_str = raw_cb.decode("utf-8", errors="ignore") if isinstance(raw_cb, (bytes, bytearray)) else str(raw_cb or "")
    msg_low = (msg_text or "").lower()
    is_search_results_page = bool(re.search(r"\b\d+\s+titles?\b|\bpage\s+\d+\s+of\s+\d+\b|search\s+results|choose\s+the\s+correct\s+title|matching\s+results", msg_low) or msg_text.strip().startswith("🔍"))

    info = {"text": txt, "url": url, "cb_str": cb_str, "btn": btn, "kind": "unknown", "season_num": None, "ep_num": None, "quality": None, "size_mb": parse_size_mb(txt), "is_series_entry": detect_series_signal(txt)}

    # 1. Ignore Ad / Promo / Adult buttons completely (Screenshot 1 & 2 fix!)
    if any(w in low for w in AD_PROMO_WORDS):
        info["kind"] = "ad_promo"; return info

    # 2. CAPTCHA / Payment / External verification
    if any(w in low for w in ["captcha", "verify", "i am not a robot", "human", "shortlink", "unlock token", "buy premium", "pay "]):
        info["kind"] = "captcha_or_verify"; return info
    if url and "t.me/" not in url.lower() and any(w in low for w in ["verify", "token", "unlock", "open"]):
        info["kind"] = "captcha_or_verify"; return info

    # 3. Force-join & retry
    if url and "t.me/" in url.lower() and "start=" not in url.lower() and any(w in low for w in ["join", "subscribe", "backup", "updates"]) and "adult" not in low:
        info["kind"] = "join_channel"; return info
    if any(w in low for w in ["try again", "i joined", "joined", "refresh", "check again"]):
        info["kind"] = "retry_join"; return info

    # 4. Pagination / Navigation
    if any(k in low for k in ["next", "⏩", "➡", "⏭", "»"]): info["kind"] = "next_page"; return info
    if any(k in low for k in ["prev", "previous", "⏪", "⬅", "⏮", "«"]): info["kind"] = "prev_page"; return info
    if low in ("back", "‹ back", "« back") or low.startswith("🔙") or "go back" in low: info["kind"] = "back"; return info
    if any(k in low for k in ["close", "❌", "cancel", "auto-delete", "subtitles"]): info["kind"] = "close"; return info

    # 5. If this is a Search Results page (e.g., Hislordship Movies '26 titles · page 1 of 3'), EVERY movie/series row is a TITLE!
    if is_search_results_page:
        info["kind"] = "title"
        info["quality"] = parse_quality_descriptor(txt)
        return info

    # 6. Episode buttons (exclude S06M01 movie special codes!)
    if not re.search(r"\bS\d{1,2}M\d{1,2}\b", txt, re.I):
        ep_m = re.search(r"\b(?:S0*(\d{1,2})\s*)?(?:E|EP\.?|Episode\s*)0*(\d{1,3})\b", txt, re.I)
        if ep_m:
            info["kind"] = "episode"
            info["season_num"] = int(ep_m.group(1)) if ep_m.group(1) else None
            info["ep_num"] = int(ep_m.group(2))
            info["quality"] = parse_quality_descriptor(txt)
            return info

    # 7. Season buttons (Season 3, S03 · 24 Eps, 📺 Season 03)
    if re.search(r"^(?:📺\s*)?(?:season\s*0*\d{1,2}|s0*\d{1,2}(?:\s*[·•\-]\s*\d+\s*eps?)?)\b", low) or ("season" in low and re.search(r"\b0*\d{1,2}\b", low) and "seasons" not in low and len(txt) <= 34):
        nm = re.search(r"(?:season\s*|s)0*(\d{1,2})", low)
        info["kind"] = "season"; info["season_num"] = int(nm.group(1)) if nm else None; return info
    if "season all" in low or low in ("all episodes", "all seasons"):
        info["kind"] = "season"; info["season_num"] = 0; return info

    # 8. Quality buttons (e.g. 'Choose Options :' -> '480p x264', '720p x265')
    qd = parse_quality_descriptor(txt)
    if qd:
        rem = normalize_title_key(txt)
        if (rem == "unknown" or len(rem) <= 4 or any(w in msg_low for w in ["choose options", "quality", "resolution", "select format"])) and info["size_mb"] == 0:
            info["kind"] = "quality"; info["quality"] = qd; return info
        if info["size_mb"] > 0:
            info["kind"] = "download"; info["quality"] = qd; return info
        info["quality"] = qd

    # 9. Language / Download / Title
    if re.fullmatch(r"(?:🇬🇧|🇮🇳|🇯🇵|🇰🇷|🇪🇹|🇹🇷|🎧|🔊|\s)*(?:english|hindi|japanese|korean|amharic|turkish|dual\s*audio|multi\s*audio|dubbed|subbed)(?:\s*↗)?", low):
        info["kind"] = "language"; info["quality"] = qd; return info
    if info["size_mb"] > 0 or any(w in low for w in ["get file", "download", "send all", "watch now"]):
        info["kind"] = "download"; return info
    if len(txt) >= 2: info["kind"] = "title"
    return info

def inspect_bot_message(msg) -> dict:
    if not msg: return {"msg": None, "text": "", "buttons": [], "by_kind": {}, "state": "EMPTY", "sig": ""}
    txt = (msg.text or msg.message or "").strip()
    low = txt.lower()
    items, by_kind = [], {}
    if msg.buttons:
        for r_idx, row in enumerate(msg.buttons):
            for c_idx, btn in enumerate(row):
                c = classify_button(btn, txt)
                if c["kind"] == "ad_promo": continue  # completely ignore adult/promo ad buttons!
                c["row"], c["col"] = r_idx, c_idx
                items.append(c); by_kind.setdefault(c["kind"], []).append(c)

    has_media = bool(msg.video or (msg.document and (msg.file.size or 0) >= MIN_VIDEO_SIZE_BYTES))
    if has_media: state = "FILE_DELIVERED"
    elif by_kind.get("captcha_or_verify") or any(w in low for w in ["complete the captcha", "verify you are human", "solve captcha", "buy premium"]): state = "CAPTCHA_BLOCKED"
    elif by_kind.get("join_channel") or "must join" in low: state = "JOIN_GATE"
    elif any(w in low for w in ["no results", "not found", "couldn't find", "no matching", "0 results", "no files found"]): state = "NO_RESULT"
    elif by_kind.get("season") and not by_kind.get("episode"): state = "SEASON_MENU"
    elif by_kind.get("quality") and len(by_kind.get("quality", [])) >= max(1, len(by_kind.get("title", []))): state = "QUALITY_MENU"
    elif by_kind.get("language") and not by_kind.get("title"): state = "LANGUAGE_MENU"
    elif by_kind.get("title") and not by_kind.get("episode"): state = "TITLE_LIST"
    elif by_kind.get("episode") or by_kind.get("download"): state = "EPISODE_OR_FILE_GRID"
    elif items: state = "UNKNOWN_MENU"
    else: state = "TEXT_ONLY"
    return {"msg": msg, "text": txt, "buttons": items, "by_kind": by_kind, "state": state, "sig": f"{msg.id}:{txt[:120]}:{'|'.join(x['text'] for x in items)}"}

async def ai_choose_button_from_live_menu(insp: dict, goal_desc: str, clicked_keys: set) -> dict:
    """Real-time AI Inline Button Reader: reads the actual bot message & inline buttons like a human!"""
    if not GEMINI_KEYS or not insp.get("buttons"): return None
    btn_lines = []
    for i, b in enumerate(insp["buttons"]):
        used = " [ALREADY CLICKED]" if f"{insp['msg'].id}:{b['text']}" in clicked_keys else ""
        btn_lines.append(f"  {i}: \"{b['text']}\" (kind={b['kind']}){used}")
    prompt = (
        f"You are operating a Telegram movie/series bot. GOAL: {goal_desc}\n"
        f"LIVE BOT MESSAGE:\n{insp['text'][:400]}\n\n"
        f"LIVE INLINE BUTTONS:\n" + "\n".join(btn_lines) + "\n\n"
        f"Pick the SINGLE best button index to click next to achieve the GOAL (skip ALREADY CLICKED buttons; pick Next page if target isn't on this page; return -1 if target is definitely not here).\n"
        f'Return ONLY JSON: {{"button_index": 0, "reason": "short reason"}}'
    )
    res = await ask_gemini_json(prompt)
    if isinstance(res, dict) and isinstance(res.get("button_index"), int):
        idx = res["button_index"]
        if 0 <= idx < len(insp["buttons"]):
            return insp["buttons"][idx]
    return None

async def auto_join_channel(url: str):
    try:
        if "+" in url or "joinchat" in url: await client(ImportChatInviteRequest(url.split("+")[-1].split("/")[-1].strip()))
        else:
            un = url.split("t.me/")[-1].split("/")[0].split("?")[0].strip()
            if un: await client(JoinChannelRequest(un))
    except Exception: pass

async def smart_click_button(btn, bot_entity: str = None) -> dict:
    url = getattr(btn, "url", None)
    if url:
        if "t.me/" in url.lower() and "start=" in url.lower():
            p = urlparse(url); tb = p.path.strip("/").split("/")[0] or bot_entity or SOURCE_BOT
            sp = parse_qs(p.query).get("start", [""])[0]
            if tb and sp: await client.send_message(tb, f"/start {sp}"); return {"ok": True, "switched_bot": tb, "external_url": None}
        if "t.me/" not in url.lower(): return {"ok": False, "switched_bot": None, "external_url": url}
        return {"ok": False, "switched_bot": None, "external_url": None}
    try:
        res = await asyncio.wait_for(btn.click(), timeout=3.5)
        ru = getattr(res, "url", None)
        if ru:
            if "t.me/" in ru.lower() and "start=" in ru.lower():
                p = urlparse(ru); tb = p.path.strip("/").split("/")[0] or bot_entity or SOURCE_BOT
                sp = parse_qs(p.query).get("start", [""])[0]
                if tb and sp: await client.send_message(tb, f"/start {sp}"); return {"ok": True, "switched_bot": tb, "external_url": None}
            if "t.me/" not in ru.lower(): return {"ok": False, "switched_bot": None, "external_url": ru}
        return {"ok": True, "switched_bot": None, "external_url": None}
    except asyncio.TimeoutError: return {"ok": True, "switched_bot": None, "external_url": None}
    except FloodWaitError as fw: await asyncio.sleep(min(fw.seconds + 2, 30)); return {"ok": False, "switched_bot": None, "external_url": None, "rate_limited": True}
    except Exception: return {"ok": False, "switched_bot": None, "external_url": None}

async def find_latest_bot_message(bot_entity: str, tracked_msg_id: int = None, min_msg_id: int = 0):
    if tracked_msg_id:
        try:
            m = await client.get_messages(bot_entity, ids=tracked_msg_id)
            if m and (m.buttons or m.video or m.document): return m
        except Exception: pass
    try:
        for m in await client.get_messages(bot_entity, limit=8):
            if not m or m.out or m.id <= min_msg_id: continue
            if m.buttons:
                bt = [(b.text or "").lower() for r in m.buttons for b in r]
                if len(bt) == 1 and any(x in bt[0] for x in ["auto-delete", "close", "subtitles"]): continue
                return m
            if m.video or m.document or (m.text and len(m.text.strip()) > 3): return m
    except Exception: pass
    return None

async def wait_for_bot_response(bot_entity: str, tracked_msg_id: int = None, old_sig: str = "", min_msg_id: int = 0, max_wait: float = 6.5):
    for _ in range(max(1, int(max_wait / 0.5))):
        if SKIP_CURRENT_TITLE: return None
        await asyncio.sleep(0.5)
        m = await find_latest_bot_message(bot_entity, tracked_msg_id, min_msg_id)
        if m and inspect_bot_message(m)["sig"] != old_sig: return m
    return await find_latest_bot_message(bot_entity, tracked_msg_id, min_msg_id)

def score_quality_for_preferences(q_desc: dict, btn_text: str, quality_pref: str = None, language_pref: str = None, audio_pref: str = None) -> float:
    q_desc, low = q_desc or parse_quality_descriptor(btn_text) or {}, (btn_text or "").lower()
    score = float(q_desc.get("rank", 0))
    if quality_pref:
        qp = quality_pref.lower().strip()
        if qp == "best": score += float(q_desc.get("rank", 0)) * 0.5
        elif all(tok in low for tok in re.split(r"[\s_\-]+", qp) if tok): score += 2000.0
        elif q_desc.get("resolution") and q_desc["resolution"].lower() in qp: score += 1200.0
    if language_pref:
        lp = language_pref.lower()
        if lp in [l.lower() for l in q_desc.get("languages", [])] or lp in low: score += 900.0
        elif q_desc.get("audio_tier", 1) >= 2: score += 300.0
    if audio_pref:
        ap = audio_pref.lower()
        if ap == "dubbed" and (q_desc.get("is_dub") or q_desc.get("audio_tier", 1) >= 2 or "dub" in low): score += 800.0
        elif ap == "dual" and (q_desc.get("audio_tier", 1) >= 2 or "dual" in low): score += 800.0
        elif ap == "multi" and (q_desc.get("audio_tier", 1) == 3 or "multi" in low): score += 800.0
    return score

async def collect_confirmed_qualities_across_pages(bot_entity: str, start_msg, max_pages: int = 5) -> list:
    confirmed, seen = [], set()
    cur_msg = start_msg
    for page_idx in range(max_pages):
        if not cur_msg or SKIP_CURRENT_TITLE: break
        insp = inspect_bot_message(cur_msg)
        for item in insp["by_kind"].get("quality", []) + [d for d in insp["by_kind"].get("download", []) if d.get("quality")]:
            qd = item.get("quality") or parse_quality_descriptor(item["text"])
            if not qd or qd["variant_key"] in seen: continue
            seen.add(qd["variant_key"])
            confirmed.append({"bot_entity": bot_entity, "msg_id": cur_msg.id, "row": item["row"], "col": item["col"], "text": item["text"], "url": item["url"], "cb_str": item["cb_str"], "descriptor": qd, "label": qd["display_label"] or item["text"]})
        nxt = insp["by_kind"].get("next_page", [])
        if nxt and page_idx + 1 < max_pages:
            osig = insp["sig"]; await smart_click_button(nxt[0]["btn"], bot_entity)
            cur_msg = await wait_for_bot_response(bot_entity, cur_msg.id, osig, max_wait=4.5)
            if not cur_msg or inspect_bot_message(cur_msg)["sig"] == osig: break
        else: break
    confirmed.sort(key=lambda x: (x["descriptor"].get("rank", 0), x["label"]))
    return confirmed

async def search_backroom_series_channel(title: str, target_season: int = None, target_year: int = None) -> dict:
    ch_map = load_all_channels_from_db()
    cands = [c for c in (SERIES_INDEX_CHANNEL, ch_map.get("series_index"), BACKROOM_SERIES_CHANNEL, ch_map.get("series")) if c]
    best = None
    for ch in list(dict.fromkeys(cands)):
        try:
            async for m in client.iter_messages(ch, search=title, limit=25):
                sc = score_title_match(f"{m.text or ''}\n{m.file.name if m.file else ''}", title, target_year, "series") + (15.0 if m.buttons else 0.0)
                if sc >= 60.0 and (not best or sc > best[0]): best = (sc, m, ch)
        except Exception: continue
    if not best: return {"found": False}
    _, card, ch = best
    insp = inspect_bot_message(card)
    s_btns = insp["by_kind"].get("season", []) or [b for b in insp["buttons"] if b.get("url") and "start=" in b["url"].lower()]
    if not s_btns: return {"found": False}
    chosen = next((b for b in s_btns if target_season and (b.get("season_num") == target_season or re.search(rf"\b(?:season\s*|s)0*{target_season}\b", b["text"], re.I))), s_btns[0])
    tb = urlparse(chosen["url"]).path.strip("/").split("/")[0] if (chosen.get("url") and "t.me/" in chosen["url"].lower()) else None
    min_id = 0
    if tb:
        try:
            p = await client.get_messages(tb, limit=1)
            if p: min_id = p[0].id
        except Exception: pass
    cr = await smart_click_button(chosen["btn"], tb)
    bot_watch = cr.get("switched_bot") or tb
    if not bot_watch: return {"found": False}
    return {"found": True, "bot_entity": bot_watch, "bot_msg": await wait_for_bot_response(bot_watch, min_msg_id=min_id, max_wait=7.0), "season_clicked": chosen["text"]}

# ============================================================================
# 9. INCOMING MEDIA ARRIVAL & 10. AUTONOMOUS AGENT LOOP (MULTI-SEASON + AI BUTTONS)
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

    is_amh_dub = bool(re.search(r"ትርጉም|በትርጉም|hindi_amharic", f"{raw_fn} {caption} {getattr(sender, 'first_name', '')}".lower()) and (meta.get("language") or "").lower() != "am")
    sp = extract_tech_specs(raw_fn, caption, file_size, meta, amharic_dubbed=is_amh_dub)
    cat = detect_category(real_fn, caption, meta, amharic_dubbed=is_amh_dub)
    dest_ch = await get_or_create_genre_channel(cat)
    ep_tag = ACTIVE_EP_TAG or extract_season_ep_tag(combined, ACTIVE_SEASON_TAG)
    res_tag = extract_resolution_tag(combined, ACTIVE_RES_TAG or "") or "STD"
    title_key = ACTIVE_CLEAN_TITLE or pub_key
    v_key = ("AMH_DUB_" if is_amh_dub else "") + extract_movie_variant_key(combined, res_tag, sp["audio_tier"])

    existing = get_stored_file_record(pub_key, ep_tag, v_key) or get_stored_file_record(title_key, ep_tag, v_key)
    if existing:
        old_ch, old_mid, old_tier = existing
        if sp["audio_tier"] <= (old_tier or 1) and old_ch == dest_ch:
            LAST_DELIVERED_MEDIA = {"verified": True, "title": meta["public_title"], "ep_tag": ep_tag, "variant": v_key, "ts": time.time()}
            FILE_COMPLETED_EVENT.set(); return
        elif old_ch and old_mid:
            try: await client.delete_messages(old_ch, [old_mid])
            except Exception: pass

    try:
        if is_amh_dub or cat == "amharic":
            sent_msg = await publish_poster_and_movie(dest_ch, msg.media, None, build_final_caption(raw_fn, caption, meta, file_size, ep_tag, amharic_dubbed=is_amh_dub), meta, amharic_dubbed=is_amh_dub)
        else:
            sent_msg = await publish_file_with_green_buttons(dest_ch, msg.media, build_final_caption(raw_fn, caption, meta, file_size, ep_tag), is_series=(ep_tag != "MOVIE"))
        sent_id = sent_msg.id if sent_msg else 0
        record_indexed_file(dest_ch, sent_id, title_key, ep_tag, res_tag, v_key, sp["audio_tier"], real_fn)
        record_indexed_file(dest_ch, sent_id, pub_key, ep_tag, res_tag, v_key, sp["audio_tier"], real_fn)
        if ep_tag != "MOVIE": await update_series_index_card(meta, ep_tag)
        LAST_DELIVERED_MEDIA = {"verified": True, "title": meta["public_title"], "ep_tag": ep_tag, "variant": v_key, "ts": time.time()}
        await client.send_message("me", f"✅ <b>Published:</b> <code>{meta['public_title']}</code> [{ep_tag} • {format_variant_key_human(v_key, res_tag)}] ➔ {CATEGORY_EMOJIS.get(cat, '📁')} <code>{cat.upper()}</code>", parse_mode="HTML")
    except FloodWaitError as fw: await asyncio.sleep(min(fw.seconds + 2, 30))
    except Exception as e: print(f"⚠️ Publish error: {redact_secrets(e)}")
    finally: FILE_COMPLETED_EVENT.set()

async def download_from_grid(initial_msg, query: str, season_num: int, active_res: str, target_episodes: set = None, only_missing: bool = False, target_year: int = None, bot_entity: str = None, quality_pref: str = None, language_pref: str = None, audio_pref: str = None) -> int:
    global ACTIVE_SEASON_TAG, ACTIVE_EP_TAG, ACTIVE_RES_TAG
    bot_entity, ACTIVE_SEASON_TAG, ACTIVE_RES_TAG = bot_entity or SOURCE_BOT, f"S{season_num:02d}", active_res or ""
    menu_id, cur_msg, cur_page, verified = initial_msg.id, initial_msg, 1, 0
    rem = set(target_episodes) if target_episodes else None
    while not SKIP_CURRENT_TITLE and cur_msg:
        insp = inspect_bot_message(cur_msg)
        if insp["state"] == "CAPTCHA_BLOCKED":
            await client.send_message("me", f"🛑 <b>Verification / CAPTCHA on @{bot_entity}</b> — paused.", parse_mode="HTML"); break
        best_map, order = {}, []
        for item in insp["buttons"]:
            if item["kind"] in ("next_page", "prev_page", "back", "close", "join_channel", "captcha_or_verify"): continue
            txt, en = item["text"], item.get("ep_num")
            if target_year:
                yrs = [int(y) for y in re.findall(r"\b(19[5-9]\d|20[0-3]\d)\b", txt)]
                if yrs and target_year not in yrs: continue
            if en is not None:
                if rem is not None and en not in rem: continue
                ep_tag = f"{ACTIVE_SEASON_TAG}E{en:02d}"
            else:
                if rem is not None: continue
                ep_tag = "MOVIE"
            br, bt = extract_resolution_tag(txt, ACTIVE_RES_TAG) or "STD", extract_audio_tier(txt)
            vk = extract_movie_variant_key(txt, br, bt)
            sc = score_quality_for_preferences(item.get("quality"), txt, quality_pref, language_pref, audio_pref) + item.get("size_mb", 0.0) * 0.1
            ik = (ep_tag, br, vk, en)
            if ik not in best_map: order.append(ik); best_map[ik] = (sc, item["btn"], bt)
            elif sc > best_map[ik][0]: best_map[ik] = (sc, item["btn"], bt)
        if quality_pref and order and all(x[0] == "MOVIE" for x in order):
            order.sort(key=lambda k: best_map[k][0], reverse=True); order = order[:1]
        for ep_tag, br, vk, en in order:
            if SKIP_CURRENT_TITLE: break
            _, btn, bt = best_map[(ep_tag, br, vk, en)]
            if is_already_in_any_channel(ACTIVE_CLEAN_TITLE, ep_tag, "ANY" if only_missing else vk, min_audio_tier=bt):
                if rem is not None and en in rem: rem.discard(en)
                verified += 1; continue
            ACTIVE_EP_TAG, ACTIVE_RES_TAG = ep_tag, br
            FILE_COMPLETED_EVENT.clear(); prev_ts = LAST_DELIVERED_MEDIA.get("ts", 0)
            cr = await smart_click_button(btn, bot_entity)
            if cr.get("external_url"):
                await client.send_message("me", f"🛑 <b>External Verification Link on @{bot_entity}</b> — paused.", parse_mode="HTML"); return verified
            try:
                await asyncio.wait_for(FILE_COMPLETED_EVENT.wait(), timeout=75)
                if LAST_DELIVERED_MEDIA.get("ts", 0) > prev_ts and LAST_DELIVERED_MEDIA.get("verified"):
                    verified += 1
                    if rem is not None and en in rem: rem.discard(en)
            except asyncio.TimeoutError: pass
            await asyncio.sleep(2.0)
        if rem is not None and len(rem) == 0: break
        ref = await find_latest_bot_message(bot_entity, menu_id)
        if ref and ref.buttons: cur_msg = ref
        nxt = inspect_bot_message(cur_msg)["by_kind"].get("next_page", [])
        if nxt and cur_page < 12:
            cur_page += 1; osig = inspect_bot_message(cur_msg)["sig"]
            await smart_click_button(nxt[0]["btn"], bot_entity)
            cur_msg = await wait_for_bot_response(bot_entity, menu_id, osig, max_wait=5.0)
            if not cur_msg or inspect_bot_message(cur_msg)["sig"] == osig: break
        else: break
    return verified

async def run_autonomous_bot_session(bot_entity: str, task_ctx: dict, initial_msg=None, send_search: bool = True) -> dict:
    """OBSERVE -> UNDERSTAND -> PLAN -> ACT -> WAIT -> OBSERVE -> VERIFY (with AI live inline-button reading!)."""
    global ACTIVE_QUALITY_OFFER, ACTIVE_RES_TAG
    query, raw_query, target_year = task_ctx["public_title"] or task_ctx["title"], task_ctx["title"], task_ctx.get("year")
    expected_type, target_season = task_ctx.get("media_type"), task_ctx.get("season") or 1
    target_eps = set(task_ctx["episodes"]) if task_ctx.get("episodes") else None
    quality_pref, language_pref, audio_pref = task_ctx.get("quality_pref"), task_ctx.get("language_pref"), task_ctx.get("audio_pref")
    show_qualities_only, only_missing = bool(task_ctx.get("show_qualities_only")), task_ctx.get("mode") == "missing"

    active_bot, tracked_id, min_msg_id = bot_entity, (initial_msg.id if initial_msg else None), 0
    visited_sigs, clicked_keys, retried_no_year, verified = set(), set(), False, 0

    if send_search and not initial_msg:
        try:
            p = await client.get_messages(active_bot, limit=1)
            if p: min_msg_id = p[0].id
        except Exception: pass
        # For series, search clean title first (bots like Hislordship label series as "Teen Wolf · Series" without year!)
        search_txt = query if (expected_type == "series" or not target_year) else f"{query} {target_year}"
        await client.send_message(active_bot, search_txt)
        cur_msg = await wait_for_bot_response(active_bot, min_msg_id=min_msg_id, max_wait=7.0)
    else:
        cur_msg = initial_msg

    goal_str = f"Find {'series' if expected_type == 'series' else 'movie'} '{query}'{f' ({target_year})' if target_year else ''}{f' Season {target_season}' if expected_type == 'series' else ''}{f' Quality: {quality_pref}' if quality_pref else ''}"

    for step in range(28):
        if SKIP_CURRENT_TITLE: return {"status": "CANCELED", "bot": active_bot, "verified": verified}
        if not cur_msg:
            if target_year and not retried_no_year:
                retried_no_year = True; await client.send_message(active_bot, raw_query)
                cur_msg = await wait_for_bot_response(active_bot, min_msg_id=min_msg_id, max_wait=6.0); continue
            return {"status": "NO_RESULT", "bot": active_bot, "verified": verified}

        insp = inspect_bot_message(cur_msg)
        tracked_id, state = cur_msg.id, insp["state"]
        save_agent_session({**task_ctx, "active_bot": active_bot, "last_msg_id": tracked_id, "last_state": state})

        if state == "FILE_DELIVERED": return {"status": "VERIFIED", "bot": active_bot, "verified": max(1, verified)}
        if state == "CAPTCHA_BLOCKED":
            await client.send_message("me", f"🛑 <b>Verification/CAPTCHA on @{active_bot}</b> — complete manually then say <i>\"Continue where you stopped\"</i>.", parse_mode="HTML")
            return {"status": "BLOCKED", "bot": active_bot, "verified": verified}
        if state == "NO_RESULT":
            if target_year and not retried_no_year:
                retried_no_year = True; await client.send_message(active_bot, raw_query)
                cur_msg = await wait_for_bot_response(active_bot, min_msg_id=cur_msg.id, max_wait=6.0); continue
            return {"status": "NO_RESULT", "bot": active_bot, "verified": verified}

        if state == "JOIN_GATE":
            for jb in insp["by_kind"].get("join_channel", []):
                if jb.get("url"): await auto_join_channel(jb["url"]); await asyncio.sleep(1.0)
            rb = insp["by_kind"].get("retry_join", [])
            if rb:
                osig = insp["sig"]; await smart_click_button(rb[0]["btn"], active_bot)
                cur_msg = await wait_for_bot_response(active_bot, tracked_id, osig, max_wait=6.0); continue
            return {"status": "BLOCKED", "bot": active_bot, "verified": verified}

        if state == "SEASON_MENU":
            s_btns = insp["by_kind"].get("season", [])
            chosen = next((b for b in s_btns if b.get("season_num") == target_season), None)
            if not chosen:
                # Check next page of season menu before falling back or asking AI!
                nxt = insp["by_kind"].get("next_page", [])
                if nxt and insp["sig"] not in visited_sigs:
                    visited_sigs.add(insp["sig"]); osig = insp["sig"]
                    await smart_click_button(nxt[0]["btn"], active_bot)
                    cur_msg = await wait_for_bot_response(active_bot, tracked_id, osig, max_wait=5.0); continue
                chosen = await ai_choose_button_from_live_menu(insp, f"Select Season {target_season} ONLY of {query}", clicked_keys)
                if not chosen: return {"status": "NO_RESULT", "bot": active_bot, "verified": verified}
            ck = f"{cur_msg.id}:{chosen['text']}"
            if ck in clicked_keys: return {"status": "NO_RESULT", "bot": active_bot, "verified": verified}
            clicked_keys.add(ck); osig = insp["sig"]
            rc = await smart_click_button(chosen["btn"], active_bot)
            if rc.get("switched_bot") and rc["switched_bot"].lower() != active_bot.lower():
                active_bot, tracked_id = rc["switched_bot"], None
                cur_msg = await wait_for_bot_response(active_bot, max_wait=6.5)
            else:
                cur_msg = await wait_for_bot_response(active_bot, tracked_id, osig, max_wait=6.0)
            continue

        if state == "LANGUAGE_MENU":
            l_btns = sorted(insp["by_kind"].get("language", []), key=lambda b: score_quality_for_preferences(b.get("quality"), b["text"], quality_pref, language_pref, audio_pref), reverse=True)
            osig = insp["sig"]; rc = await smart_click_button(l_btns[0]["btn"], active_bot)
            if rc.get("switched_bot") and rc["switched_bot"].lower() != active_bot.lower():
                active_bot, tracked_id = rc["switched_bot"], None; cur_msg = await wait_for_bot_response(active_bot, max_wait=6.5)
            else: cur_msg = await wait_for_bot_response(active_bot, tracked_id, osig, max_wait=6.0)
            continue

        if state == "QUALITY_MENU":
            confirmed_qs = await collect_confirmed_qualities_across_pages(active_bot, cur_msg, max_pages=5)
            if not confirmed_qs: return {"status": "NO_RESULT", "bot": active_bot, "verified": verified}
            if show_qualities_only:
                ACTIVE_QUALITY_OFFER = {"title": query, "year": target_year, "season": target_season, "bot_entity": active_bot, "options": confirmed_qs, "created_at": time.time(), "task_ctx": task_ctx}
                lines = [f"🎞️ <b>Confirmed Available Qualities for <code>{query}</code></b> (@{active_bot}):"] + [f"  <b>{i}.</b> <code>{o['label']}</code>" for i, o in enumerate(confirmed_qs, 1)] + ["\n👇 <i>Reply with a number or quality name to download it now!</i>"]
                await client.send_message("me", "\n".join(lines), parse_mode="HTML")
                return {"status": "QUALITIES_SHOWN", "bot": active_bot, "verified": verified}
            ranked = sorted(confirmed_qs, key=lambda o: score_quality_for_preferences(o["descriptor"], o["text"], quality_pref, language_pref, audio_pref), reverse=True)
            chosen_opt = next((o for o in ranked if f"{o['msg_id']}:{o['text']}" not in clicked_keys), None)
            if not chosen_opt: return {"status": "VERIFIED" if verified else "NO_RESULT", "bot": active_bot, "verified": verified}
            clicked_keys.add(f"{chosen_opt['msg_id']}:{chosen_opt['text']}"); ACTIVE_RES_TAG = chosen_opt["descriptor"].get("resolution") or ""
            fm = await client.get_messages(active_bot, ids=chosen_opt["msg_id"])
            b_click = next((b for r in (fm.buttons or []) for b in r if (b.text or "").strip() == chosen_opt["text"]), None) if fm else None
            if not b_click: return {"status": "NO_RESULT", "bot": active_bot, "verified": verified}
            osig = inspect_bot_message(fm)["sig"]; FILE_COMPLETED_EVENT.clear(); prev_ts = LAST_DELIVERED_MEDIA.get("ts", 0)
            rc = await smart_click_button(b_click, active_bot)
            if rc.get("external_url"):
                await client.send_message("me", f"🛑 <b>External Verification Link on @{active_bot}</b> — paused.", parse_mode="HTML"); return {"status": "BLOCKED", "bot": active_bot, "verified": verified}
            if rc.get("switched_bot") and rc["switched_bot"].lower() != active_bot.lower():
                active_bot, tracked_id = rc["switched_bot"], None
                try:
                    await asyncio.wait_for(FILE_COMPLETED_EVENT.wait(), timeout=7.0)
                    if LAST_DELIVERED_MEDIA.get("ts", 0) > prev_ts and LAST_DELIVERED_MEDIA.get("verified"): return {"status": "VERIFIED", "bot": active_bot, "verified": verified + 1}
                except asyncio.TimeoutError: pass
                cur_msg = await wait_for_bot_response(active_bot, max_wait=6.0)
            else:
                upd = await wait_for_bot_response(active_bot, tracked_id, osig, max_wait=5.0)
                if upd and inspect_bot_message(upd)["sig"] != osig: cur_msg = upd
                else:
                    try:
                        await asyncio.wait_for(FILE_COMPLETED_EVENT.wait(), timeout=45.0)
                        if LAST_DELIVERED_MEDIA.get("ts", 0) > prev_ts and LAST_DELIVERED_MEDIA.get("verified"): return {"status": "VERIFIED", "bot": active_bot, "verified": verified + 1}
                    except asyncio.TimeoutError: pass
                    cur_msg = await find_latest_bot_message(active_bot, min_msg_id=tracked_id or 0)
            continue

        if state == "EPISODE_OR_FILE_GRID":
            if show_qualities_only:
                cqs = await collect_confirmed_qualities_across_pages(active_bot, cur_msg, max_pages=4)
                if cqs:
                    ACTIVE_QUALITY_OFFER = {"title": query, "year": target_year, "season": target_season, "bot_entity": active_bot, "options": cqs, "created_at": time.time(), "task_ctx": task_ctx}
                    lines = [f"🎞️ <b>Confirmed Qualities for <code>{query}</code></b> (@{active_bot}):"] + [f"  <b>{i}.</b> <code>{o['label']}</code>" for i, o in enumerate(cqs, 1)]
                    await client.send_message("me", "\n".join(lines), parse_mode="HTML")
                    return {"status": "QUALITIES_SHOWN", "bot": active_bot, "verified": verified}
            verified += await download_from_grid(cur_msg, query, target_season, ACTIVE_RES_TAG, target_eps, only_missing, target_year, active_bot, quality_pref, language_pref, audio_pref)
            return {"status": "VERIFIED" if verified > 0 else "NO_RESULT", "bot": active_bot, "verified": verified}

        if state == "TITLE_LIST":
            scored = []
            for item in insp["by_kind"].get("title", []):
                if f"{cur_msg.id}:{item['text']}" in clicked_keys: continue
                sc = score_title_match(item["text"], query, target_year, expected_type)
                if sc < 60.0 and raw_query.lower() != query.lower(): sc = score_title_match(item["text"], raw_query, target_year, expected_type)
                if sc >= 60.0:
                    sc += score_quality_for_preferences(item.get("quality"), item["text"], quality_pref, language_pref, audio_pref) * 0.02
                    scored.append((sc, item))
            chosen = sorted(scored, key=lambda x: x[0], reverse=True)[0][1] if scored else await ai_choose_button_from_live_menu(insp, goal_str, clicked_keys)
            if chosen and chosen["kind"] != "next_page":
                clicked_keys.add(f"{cur_msg.id}:{chosen['text']}"); osig = insp["sig"]
                FILE_COMPLETED_EVENT.clear(); prev_ts = LAST_DELIVERED_MEDIA.get("ts", 0)
                rc = await smart_click_button(chosen["btn"], active_bot)
                if rc.get("switched_bot") and rc["switched_bot"].lower() != active_bot.lower():
                    active_bot, tracked_id = rc["switched_bot"], None; cur_msg = await wait_for_bot_response(active_bot, max_wait=6.5)
                else:
                    upd = await wait_for_bot_response(active_bot, tracked_id, osig, max_wait=5.5)
                    if upd and inspect_bot_message(upd)["sig"] != osig: cur_msg = upd
                    else:
                        try:
                            await asyncio.wait_for(FILE_COMPLETED_EVENT.wait(), timeout=35.0)
                            if LAST_DELIVERED_MEDIA.get("ts", 0) > prev_ts and LAST_DELIVERED_MEDIA.get("verified"): return {"status": "VERIFIED", "bot": active_bot, "verified": verified + 1}
                        except asyncio.TimeoutError: pass
                        cur_msg = await find_latest_bot_message(active_bot, tracked_id)
                continue
            nxt = insp["by_kind"].get("next_page", [])
            if nxt and insp["sig"] not in visited_sigs:
                visited_sigs.add(insp["sig"]); osig = insp["sig"]
                await smart_click_button(nxt[0]["btn"], active_bot)
                cur_msg = await wait_for_bot_response(active_bot, tracked_id, osig, max_wait=5.0); continue
            return {"status": "NO_RESULT", "bot": active_bot, "verified": verified}

        # Unfamiliar menu -> ask Gemini live button reader!
        if insp["buttons"] and insp["sig"] not in visited_sigs:
            visited_sigs.add(insp["sig"])
            ai_btn = await ai_choose_button_from_live_menu(insp, goal_str, clicked_keys)
            if ai_btn:
                clicked_keys.add(f"{cur_msg.id}:{ai_btn['text']}"); osig = insp["sig"]
                rc = await smart_click_button(ai_btn["btn"], active_bot)
                if rc.get("switched_bot") and rc["switched_bot"].lower() != active_bot.lower():
                    active_bot, tracked_id = rc["switched_bot"], None; cur_msg = await wait_for_bot_response(active_bot, max_wait=6.5)
                else: cur_msg = await wait_for_bot_response(active_bot, tracked_id, osig, max_wait=5.5)
                continue
        return {"status": "NO_RESULT", "bot": active_bot, "verified": verified}
    return {"status": "VERIFIED" if verified > 0 else "TIMEOUT", "bot": active_bot, "verified": verified}

async def execute_quality_offer_choice(choice_text: str) -> str:
    global ACTIVE_QUALITY_OFFER, ACTIVE_CLEAN_TITLE, ACTIVE_TARGET_YEAR, ACTIVE_RES_TAG
    if not ACTIVE_QUALITY_OFFER or not ACTIVE_QUALITY_OFFER.get("options"):
        return "⚠️ No active quality menu. Ask me to search a movie or series first!"
    opts, low, chosen = ACTIVE_QUALITY_OFFER["options"], (choice_text or "").strip().lower(), None
    nm = re.search(r"\b(\d{1,2})\b", low)
    if nm and 1 <= int(nm.group(1)) <= len(opts): chosen = opts[int(nm.group(1)) - 1]
    elif "best" in low: chosen = max(opts, key=lambda o: o["descriptor"].get("rank", 0))
    else: chosen = max(opts, key=lambda o: score_quality_for_preferences(o["descriptor"], o["text"], quality_pref=low))
    if not chosen: return f"⚠️ Could not match <code>{choice_text}</code>."

    bot_entity = chosen["bot_entity"]
    task_ctx = dict(ACTIVE_QUALITY_OFFER.get("task_ctx") or {}); task_ctx["show_qualities_only"] = False; task_ctx["quality_pref"] = chosen["label"]
    ACTIVE_CLEAN_TITLE, ACTIVE_TARGET_YEAR, ACTIVE_RES_TAG = normalize_title_key(ACTIVE_QUALITY_OFFER.get("title") or ""), ACTIVE_QUALITY_OFFER.get("year"), chosen["descriptor"].get("resolution") or ""
    fm = await client.get_messages(bot_entity, ids=chosen["msg_id"])
    b_click = next((b for r in (fm.buttons or []) for b in r if (b.text or "").strip() == chosen["text"]), None) if fm else None
    if not b_click and chosen.get("url") and "start=" in chosen["url"].lower():
        p = urlparse(chosen["url"]); tb = p.path.strip("/").split("/")[0] or bot_entity; sp = parse_qs(p.query).get("start", [""])[0]
        prev_ts = LAST_DELIVERED_MEDIA.get("ts", 0); FILE_COMPLETED_EVENT.clear()
        await client.send_message(tb, f"/start {sp}")
        nxt = await wait_for_bot_response(tb, max_wait=6.5)
        if LAST_DELIVERED_MEDIA.get("ts", 0) > prev_ts and LAST_DELIVERED_MEDIA.get("verified"): ACTIVE_QUALITY_OFFER = None; return f"✅ <b>Verified Delivery:</b> <code>{chosen['label']}</code> from @{tb}!"
        if nxt:
            res = await run_autonomous_bot_session(tb, task_ctx, initial_msg=nxt, send_search=False)
            if res.get("verified", 0) > 0: ACTIVE_QUALITY_OFFER = None; return f"✅ <b>Verified ({res['verified']} file(s)):</b> <code>{chosen['label']}</code>!"
        return f"⚠️ Clicked <code>{chosen['label']}</code> on @{tb}, no file confirmed yet."
    if not b_click: return f"⚠️ Original button expired. Ask me to search again."
    osig = inspect_bot_message(fm)["sig"]; prev_ts = LAST_DELIVERED_MEDIA.get("ts", 0); FILE_COMPLETED_EVENT.clear()
    rc = await smart_click_button(b_click, bot_entity)
    if rc.get("external_url"): return "🛑 Paused: external verification link."
    tb = rc.get("switched_bot") or bot_entity; sw = tb.lower() != bot_entity.lower()
    follow = await wait_for_bot_response(tb, tracked_msg_id=None if sw else fm.id, old_sig="" if sw else osig, max_wait=6.0)
    if LAST_DELIVERED_MEDIA.get("ts", 0) > prev_ts and LAST_DELIVERED_MEDIA.get("verified"): ACTIVE_QUALITY_OFFER = None; return f"✅ <b>Verified Delivery:</b> <code>{chosen['label']}</code>!"
    if follow and (sw or inspect_bot_message(follow)["sig"] != osig):
        res = await run_autonomous_bot_session(tb, task_ctx, initial_msg=follow, send_search=False)
        if res.get("verified", 0) > 0: ACTIVE_QUALITY_OFFER = None; return f"✅ <b>Verified ({res['verified']} file(s)):</b> <code>{chosen['label']}</code>!"
    else:
        try:
            await asyncio.wait_for(FILE_COMPLETED_EVENT.wait(), timeout=45.0)
            if LAST_DELIVERED_MEDIA.get("ts", 0) > prev_ts and LAST_DELIVERED_MEDIA.get("verified"): ACTIVE_QUALITY_OFFER = None; return f"✅ <b>Verified Delivery:</b> <code>{chosen['label']}</code>!"
        except asyncio.TimeoutError: pass
    return f"⚠️ Selected <code>{chosen['label']}</code> on @{tb}, but no verified file arrived."

# ============================================================================
# 11. 24/7 CRAWLER & 12. MULTI-SEASON AUTONOMOUS QUEUE WORKER
# ============================================================================
CRAWLER_MODES = ["movie", "anime", "animation", "bollywood", "korean", "turkish", "amharic", "horror", "action", "scifi", "crime", "chinese_donghua", "tv"]

async def fetch_discover_batch(year: int, page: int, media_kind: str) -> list:
    disc, today_str, now_yr = [], current_utc_date_str(), current_utc_year()
    if not TMDB_API_KEY or media_kind == "amharic": return disc
    async with aiohttp.ClientSession() as session:
        async with TMDB_SEMAPHORE:
            try:
                ep = "tv" if media_kind in ("tv", "anime") else "movie"
                yk, dl = ("first_air_date_year", "first_air_date.lte") if ep == "tv" else ("primary_release_year", "primary_release_date.lte")
                df = f"&{yk}={year}" + (f"&{dl}={today_str}" if year >= now_yr else "")
                sp = "&sort_by=popularity.desc" if page == 1 else "&sort_by=vote_average.desc&vote_count.gte=50"
                em = {"anime": "&with_genres=16&with_original_language=ja", "animation": "&with_genres=16", "bollywood": "&with_original_language=hi|ta|te|ml|kn", "korean": "&with_original_language=ko", "turkish": "&with_original_language=tr", "chinese_donghua": "&with_original_language=zh", "horror": "&with_genres=27|53", "action": "&with_genres=28|12", "scifi": "&with_genres=878|14", "crime": "&with_genres=80|9648"}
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
            if not AUTO_DISCOVERY_ENABLED or CURRENT_PIPELINE_ACTIVE or len(TITLE_QUEUE) > 0: await asyncio.sleep(5.0); continue
            year, page, kind = get_crawler_progress()
            if kind not in CRAWLER_MODES: kind = "movie"
            queued = False
            for tn, yr in await fetch_discover_batch(year, page, kind):
                ct = normalize_title_key(tn)
                if ct == "unknown" or is_title_crawled_recently(ct, 12): continue
                mark_title_crawled(ct, yr)
                if len(get_existing_resolutions(ct, "MOVIE")) >= 4: continue
                TITLE_QUEUE.append(({"raw": tn, "title": tn, "year": yr, "media_type": "series" if kind in ("tv", "anime") else "movie", "mode": "normal"}, True))
                asyncio.create_task(process_queue()); queued = True; break
            if not queued:
                ni = (CRAWLER_MODES.index(kind) + 1) % len(CRAWLER_MODES)
                if ni != 0: save_crawler_progress(year, page, CRAWLER_MODES[ni])
                elif page < 3: save_crawler_progress(year, page + 1, "movie")
                else: save_crawler_progress(year - 1 if year > 1990 else current_utc_year(), 1, "movie")
            await asyncio.sleep(6.0)
        except Exception: await asyncio.sleep(10.0)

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
                meta = await fetch_meta(q, ty, force_type=cmd.get("media_type"))
                pop = meta.get("public_title") or q
                media_type = cmd.get("media_type") or ("series" if (meta.get("is_series") or cmd.get("seasons") or cmd.get("season") or cmd.get("episodes")) else "movie")

                ACTIVE_CLEAN_TITLE, ACTIVE_TARGET_YEAR, ACTIVE_EP_TAG, ACTIVE_RES_TAG = normalize_title_key(pop), ty, "", ""
                if ACTIVE_CLEAN_TITLE == "unknown": continue

                # Resolve multi-season targets cleanly (e.g. [3, 4, 5, 6] OR "remaining" OR "all" from real TMDB/TVMaze API!)
                req_seasons = cmd.get("seasons")
                if req_seasons in ("remaining", "rest", "all") and media_type == "series":
                    cat = await fetch_official_catalog(pop)
                    all_off = sorted((cat.get("seasons") or {}).keys()) or [1]
                    have_s = set(get_indexed_seasons_and_eps(ACTIVE_CLEAN_TITLE).keys())
                    req_seasons = ([s for s in all_off if s not in have_s] or all_off) if req_seasons in ("remaining", "rest") else all_off
                elif isinstance(req_seasons, list) and req_seasons:
                    req_seasons = [int(x) for x in req_seasons if str(x).isdigit()]
                elif cmd.get("season"):
                    req_seasons = [int(cmd["season"])]
                else:
                    req_seasons = [1]

                LAST_CONTEXT.update({"title": pop, "year": ty, "media_type": media_type, "seasons": req_seasons, "episodes": cmd.get("episodes"), "language": cmd.get("language_pref"), "audio": cmd.get("audio_pref"), "quality": cmd.get("quality_pref")})

                total_verified, last_bot_used = 0, ""
                for s_idx, cur_season in enumerate(req_seasons):
                    if SKIP_CURRENT_TITLE: break
                    task_ctx = {
                        "title": q, "public_title": pop, "year": ty, "media_type": media_type,
                        "season": cur_season, "episodes": cmd.get("episodes"), "mode": cmd.get("mode", "normal"),
                        "quality_pref": cmd.get("quality_pref"), "language_pref": cmd.get("language_pref"),
                        "audio_pref": cmd.get("audio_pref"), "show_qualities_only": bool(cmd.get("show_qualities_only")),
                        "source_channel": cmd.get("source_channel"), "manual": bool(cmd.get("manual"))
                    }
                    outcome = {"status": "NO_RESULT", "verified": 0, "bot": ""}
                    searched = []

                    if task_ctx.get("source_channel") == "backroom_series":
                        searched.append("Backroom Series Channel")
                        br = await search_backroom_series_channel(pop, cur_season, ty)
                        if br.get("found") and br.get("bot_entity"):
                            outcome = await run_autonomous_bot_session(br["bot_entity"], task_ctx, initial_msg=br.get("bot_msg"), send_search=False)

                    if outcome.get("status") not in ("VERIFIED", "QUALITIES_SHOWN", "BLOCKED", "CANCELED"):
                        excluded = set(cmd.get("exclude_bots") or [])
                        forced_bot = (cmd.get("bot_entity") or "").lstrip("@").strip() or None
                        for attempt in range(max(1, len(get_configured_search_bots()) + (1 if forced_bot else 0))):
                            if SKIP_CURRENT_TITLE: outcome["status"] = "CANCELED"; break
                            bot_u = forced_bot if (attempt == 0 and forced_bot) else select_eligible_search_bot(media_type, exclude_bots=excluded)
                            if not bot_u: break
                            excluded.add(bot_u.lower()); searched.append(f"@{bot_u}")
                            LAST_CONTEXT["last_bot"], LAST_CONTEXT["tried_bots"] = bot_u, list(excluded)
                            if cmd.get("manual"):
                                s_lbl = f" • S{cur_season:02d}" if media_type == "series" else ""
                                await client.send_message("me", f"🔎 <b>Searching @{bot_u} for:</b> <code>{pop}{f' ({ty})' if ty else ''}{s_lbl}</code>...", parse_mode="HTML")
                            outcome = await run_autonomous_bot_session(bot_u, task_ctx, initial_msg=None, send_search=(send_init if (s_idx == 0 and attempt == 0) else True))
                            if outcome.get("status") in ("VERIFIED", "QUALITIES_SHOWN"):
                                record_bot_outcome(bot_u, media_type, success=True); break
                            if outcome.get("status") in ("BLOCKED", "CANCELED"): break
                            record_bot_outcome(bot_u, media_type, success=False); await asyncio.sleep(1.5)

                    total_verified += outcome.get("verified", 0)
                    last_bot_used = outcome.get("bot") or last_bot_used
                    if outcome.get("status") in ("QUALITIES_SHOWN", "BLOCKED", "CANCELED"): break
                    if outcome.get("status") != "VERIFIED" and cmd.get("manual"):
                        await client.send_message("me", f"⚠️ <b>Not Found:</b> <code>{pop}</code>{f' S{cur_season:02d}' if media_type == 'series' else ''} (Checked: <code>{', '.join(searched)}</code>)", parse_mode="HTML")
                    await asyncio.sleep(1.5)

                if total_verified > 0:
                    await client.send_message("me", f"🏁 <b>Finished:</b> <code>{pop}</code> ({total_verified} verified via @{last_bot_used}) | 📋 <b>Remaining:</b> <code>{len(TITLE_QUEUE)}</code>", parse_mode="HTML")
            except Exception as e:
                print(f"⚠️ Queue error: {redact_secrets(e)}"); await asyncio.sleep(2.0)
    finally:
        CURRENT_PIPELINE_ACTIVE, ACTIVE_TARGET_YEAR, ACTIVE_EP_TAG, ACTIVE_RES_TAG = False, None, "", ""

def enqueue_commands_bulk(raw_text: str, send_initial: bool = True, bot_entity: str = None) -> list:
    global SKIP_CURRENT_TITLE
    parsed = []
    for item in reversed(split_bulk_commands(raw_text)):
        cmd = parse_smart_user_command(item); cmd["manual"] = True
        if bot_entity: cmd["bot_entity"] = bot_entity
        if cmd["title"] and len(cmd["title"]) >= 2 and normalize_title_key(cmd["title"]) != "unknown":
            TITLE_QUEUE.appendleft((cmd, send_initial)); parsed.append(cmd)
    if parsed:
        if CURRENT_PIPELINE_ACTIVE: SKIP_CURRENT_TITLE = True; FILE_COMPLETED_EVENT.set()
        asyncio.create_task(process_queue())
    return list(reversed(parsed))

# ============================================================================
# 13. HUMAN-BRAIN MULTI-STEP REACT AI TOOL AGENT & SAVED MESSAGES HANDLER
# ============================================================================
async def execute_agent_tool(tool_name: str, args: dict) -> str:
    """Executes one real atomic tool and returns its live observation back to the AI brain."""
    global SKIP_CURRENT_TITLE, AUTO_DISCOVERY_ENABLED, AUTO_DELETE_SECONDS, PENDING_DESTRUCTIVE_ACTION
    t = (tool_name or "").strip().lower()
    args = args or {}

    if t == "inspect_storage_and_api":
        title = (args.get("title") or "").strip()
        if title:
            meta = await fetch_meta(title, args.get("year"), force_type=args.get("media_type"))
            have = get_indexed_seasons_and_eps(meta["title"])
            cat = await fetch_official_catalog(meta["public_title"]) if (meta.get("is_series") or args.get("media_type") == "series") else {"seasons": {}}
            off_s = {k: len(v) for k, v in (cat.get("seasons") or {}).items()}
            have_s = {k: len(v) for k, v in have.items()}
            missing_s = [s for s in sorted(off_s.keys()) if s not in have_s]
            return json.dumps({"public_title": meta["public_title"], "year": meta["year"], "is_series": meta["is_series"], "official_seasons_ep_counts": off_s, "stored_seasons_ep_counts": have_s, "missing_seasons": missing_s})
        ch_map = load_all_channels_from_db()
        return json.dumps({"channels": ch_map, "search_bots": get_configured_search_bots(), "delivery_bots": [b["username"] for b in BOT_POOL], "queue_len": len(TITLE_QUEUE)})

    if t == "queue_search_and_download":
        title = (args.get("title") or LAST_CONTEXT.get("title") or "").strip()
        if not title: return "ERROR: No title specified."
        seasons = args.get("seasons")
        if not seasons and args.get("season"): seasons = [int(args["season"])]
        cmd = {
            "raw": title, "title": title, "year": args.get("year"),
            "media_type": args.get("media_type"), "seasons": seasons,
            "season": seasons[0] if isinstance(seasons, list) and seasons else (int(args["season"]) if str(args.get("season") or "").isdigit() else None),
            "episodes": [int(e) for e in args["episodes"] if str(e).isdigit()] if isinstance(args.get("episodes"), list) else None,
            "quality_pref": args.get("quality_pref"), "language_pref": args.get("language_pref"),
            "audio_pref": args.get("audio_pref"), "show_qualities_only": bool(args.get("show_qualities_only")),
            "source_channel": args.get("source_channel"),
            "bot_entity": (args.get("preferred_bot") or "").lstrip("@").strip() or None,
            "mode": args.get("mode", "normal"), "manual": True
        }
        TITLE_QUEUE.appendleft((cmd, True))
        if CURRENT_PIPELINE_ACTIVE: SKIP_CURRENT_TITLE = True; FILE_COMPLETED_EVENT.set(); await asyncio.sleep(1.0)
        asyncio.create_task(process_queue())
        return f"QUEUED: title={title}, seasons={seasons}, bot={cmd['bot_entity'] or 'auto-pool'}, show_qualities_only={cmd['show_qualities_only']}"

    if t == "repopulate_series_index":
        res = await rebuild_series_index_channel(refill_missing=bool(args.get("refill_missing", True)))
        return f"REBUILT: {res['cards']} series cards across {res['channels_scanned']} channels (1 bot per series). Refill queued: {res['refill_queued'][:10]}"

    if t == "delete_targeted_media":
        return await delete_targeted_media(args.get("title", ""), season=args.get("season"), episodes=args.get("episodes"), channel_key=args.get("channel_key"))

    if t == "rename_media_or_channel":
        return await rename_targeted_media_or_channel(args.get("target_type", "media"), args.get("target", ""), args.get("new_name"), season=args.get("season"), episode=args.get("episode"))

    if t == "harvest_channel_or_bot":
        return await harvest_channel_or_bot(args.get("source", ""), mode=args.get("mode", "auto"), limit=int(args.get("limit") or 15))

    if t == "select_quality_option":
        return await execute_quality_offer_choice(str(args.get("choice") or ""))

    if t == "manage_system":
        op = (args.get("op") or "").lower()
        if op == "stop": AUTO_DISCOVERY_ENABLED = False; TITLE_QUEUE.clear(); SKIP_CURRENT_TITLE = True; FILE_COMPLETED_EVENT.set(); return "STOPPED all searches and cleared queue."
        if op == "resume":
            saved = load_agent_session("last_task")
            if not saved: return "No paused task to resume."
            saved["manual"] = True; TITLE_QUEUE.appendleft((saved, True)); asyncio.create_task(process_queue()); return f"RESUMED: {saved.get('title')}"
        if op == "switch_bot":
            if not LAST_CONTEXT.get("title"): return "No previous title in context."
            tried = set(LAST_CONTEXT.get("tried_bots") or [])
            if LAST_CONTEXT.get("last_bot"): tried.add(LAST_CONTEXT["last_bot"].lower())
            nb = select_eligible_search_bot(LAST_CONTEXT.get("media_type") or "any", exclude_bots=tried)
            if not nb: return "All configured search bots already tried."
            TITLE_QUEUE.appendleft(({"raw": LAST_CONTEXT["title"], "title": LAST_CONTEXT["title"], "year": LAST_CONTEXT.get("year"), "media_type": LAST_CONTEXT.get("media_type"), "seasons": LAST_CONTEXT.get("seasons"), "episodes": LAST_CONTEXT.get("episodes"), "bot_entity": nb, "exclude_bots": list(tried), "manual": True}, True))
            asyncio.create_task(process_queue()); return f"SWITCHED to @{nb}"
        if op == "dedup": r = await deduplicate_storage_channels(args.get("target")); return f"DEDUP: scanned {r['scanned']}, deleted {r['deleted']} duplicates."
        if op == "syncbot": r = await sync_channels_to_website_bot(args.get("target") or "all", 500); return json.dumps(r)
        if op == "syncturso": r = await bulk_sync_channels_to_turso(args.get("target") or "all", None); return json.dumps(r)
        if op == "add_bot": return add_search_bot_to_pool(args.get("target", ""))
        if op == "create_channel":
            k = re.sub(r"[^a-z0-9_]+", "_", (args.get("channel_key") or args.get("target") or "custom").lower()).strip("_")
            cid = await get_or_create_genre_channel(k, custom_title=args.get("title"))
            return f"CREATED/READY channel '{k}' (id={cid})"
        if op == "delete_channel":
            PENDING_DESTRUCTIVE_ACTION = {"target": args.get("target"), "expires_at": time.time() + 60.0}
            return f"NEEDS_CONFIRMATION: Reply 'confirm' within 60s to permanently delete Telegram channel '{args.get('target')}'."
        if op == "add_rule": return manage_behavior_rule("ADD", args.get("rule_text", ""))
        if op == "save_memory": save_long_term_memory("OWNER_PREF", args.get("key", "note"), args.get("value", "")); return "Memory saved."
        if op == "set_autodelete" and str(args.get("seconds") or "").isdigit(): AUTO_DELETE_SECONDS = max(60, int(args["seconds"])); return f"Auto-delete set to {AUTO_DELETE_SECONDS}s."
        return f"Crawler updated: enabled={AUTO_DISCOVERY_ENABLED}"
        if op == "list_files": return await list_storage_files_summary(args.get("target", ""))
        if op == "search_account": return await search_account_intelligence(args.get("target", ""))
        if op == "inspect_website": return await inspect_website_intelligence(args.get("target"))
        if op == "repopulate_channel": return await wipe_and_reupload_storage_channel(args.get("target", ""), redownload_from_bots=bool(args.get("redownload")))
        if op == "reupload_media": return f"♻️ Re-uploaded {await resync_files_for_website(args.get('target'), 8)} item(s)."
        if op == "rename_all_public": return f"✏️ Renamed & Readjusted {await rename_and_readjust_all_channels()} file(s)."
        if op == "stage_skill": return stage_or_register_capability(args.get("cap_name", "skill"), args.get("description", ""), args.get("python_code", "def run(): return True"))
    return f"Unknown tool: {tool_name}"

async def run_ai_agent_brain(user_msg: str, event):
    """
    Human-Brain Multi-Step ReAct Tool Agent (up to 6 chained real tool calls per order):
    - Understands ANY order in natural language without hardcoding.
    - Queries live TMDB/TVMaze APIs & SQLite storage first when needed, then acts immediately.
    - Falls back to smart deterministic natural-language handling if Gemini quota is hit.
    """
    low = (user_msg or "").lower().strip()
    AI_CHAT_HISTORY.append(f"Owner: {user_msg}")

    # Fast deterministic shortcuts for immediate real-time control
    if ACTIVE_QUALITY_OFFER and (
        re.fullmatch(r"\d{1,2}", low)
        or re.search(r"\b(?:pick|choose|get|select|send)\s+(?:option\s*)?(?:\d{1,2}|best|144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|4k)\b", low)
    ):
        out = await execute_agent_tool("select_quality_option", {"choice": user_msg})
        AI_CHAT_HISTORY.append(f"AI: {out}")
        await event.reply(out, parse_mode="HTML")
        return

    if re.search(r"\b(?:cancel(?:\s+the)?\s+(?:current\s+)?search|stop\s+all|abort\s+search)\b", low):
        out = await execute_agent_tool("manage_system", {"op": "stop"})
        await event.reply(f"🛑 <b>{out}</b>", parse_mode="HTML")
        return

    if re.search(r"\b(?:continue\s+where\s+you\s+stopped|resume(?:\s+last)?(?:\s+search)?)\b", low):
        out = await execute_agent_tool("manage_system", {"op": "resume"})
        await event.reply(f"▶️ <b>{out}</b>", parse_mode="HTML")
        return

    if re.search(r"\b(?:search|try|use)\s+another\s+bot\b", low) and len(low.split()) <= 10:
        out = await execute_agent_tool("manage_system", {"op": "switch_bot"})
        await event.reply(f"🔄 <b>{out}</b>", parse_mode="HTML")
        return

    # Multi-step ReAct Tool-Calling Loop with Gemini
    if GEMINI_KEYS:
        rules_str = "\n".join(f"  - #{r[0]}: {r[1]}" for r in get_active_behavior_rules()) or "  (None)"
        mem_str = "\n".join(f"  - [{m[0]}] {m[1]}={m[2]}" for m in retrieve_relevant_memories(10)) or "  (None)"
        hist_str = "\n".join(list(AI_CHAT_HISTORY)[-14:])
        ctx_str = json.dumps({k: v for k, v in LAST_CONTEXT.items() if v})
        scratchpad = []

        tools_spec = """
TOOLS (you may call 1 or multiple tools per step, then inspect observations before replying):
1. inspect_storage_and_api(title?, year?, media_type?) -> Checks SQLite + live TMDB/TVMaze official seasons & what is already stored/missing.
2. queue_search_and_download(title, year?, media_type?, seasons?, episodes?, preferred_bot?, quality_pref?, language_pref?, audio_pref?, show_qualities_only?, source_channel?, mode?)
   - `seasons` can be an array like [3,4,5,6], [3], or "remaining", or "all"! NEVER drop requested seasons or default to 1 when user asks for 3,4,5,6 or "the rest"!
   - `source_channel`="backroom_series" to search Backroom series channel first.
   - `preferred_bot` e.g. "Hislordship_Movies_bot" or "fileserverxrobot" if requested.
3. repopulate_series_index(refill_missing: bool) -> Scans ALL storage channels, rebuilds EVERY Series Index Card (1 random balanced bot per series), and if refill_missing=true, checks TMDB/TVMaze and queues ALL missing seasons/episodes from bots!
4. delete_targeted_media(title, season?, episodes?, channel_key?) -> Surgically deletes exact series, exact season, or exact episode list from Telegram & SQLite!
5. rename_media_or_channel(target_type: "channel"|"media", target, new_name?, season?, episode?) -> Renames a Telegram channel OR re-captions/renames exact movie/series/ep posts using real TMDB/OMDb info!
6. harvest_channel_or_bot(source, mode: "auto"|"amharic_dubbed"|"amharic", limit?) -> Reads any channel/bot (e.g. "ህንድ ፊልም በትርጉም", "ህንድ ፊልም Store", "ትርጉም BOT", "@Amharic_Films"), clicks Download buttons, pairs Poster+Video, fetches real TMDB/OMDb/AI movie info, creates amharic_dubbed channel if needed, and publishes Poster+Movie!
7. select_quality_option(choice) -> Clicks a real confirmed quality from ACTIVE_QUALITY_OFFER.
8. manage_system(op: "stop"|"resume"|"switch_bot"|"dedup"|"syncbot"|"syncturso"|"add_bot"|"create_channel"|"delete_channel"|"add_rule"|"save_memory"|"set_autodelete"|"crawler", target?, title?, channel_key?, rule_text?, key?, value?, seconds?, year?, mode?, enabled?)
"""
        for step in range(5):
            obs_str = "\n".join(scratchpad) or "(No tool calls yet)"
            prompt = f"""You are THE BACKROOM AUTONOMOUS AI ASSISTANT — an advanced human-like operator obeying the owner directly.
LIVE STATE: Active={ACTIVE_CLEAN_TITLE or 'Idle'} | Queue={len(TITLE_QUEUE)} | SearchBots={get_configured_search_bots()} | DeliveryBots={[b['username'] for b in BOT_POOL]} | Channels={list(load_all_channels_from_db().keys())}
LAST CONTEXT: {ctx_str}
ACTIVE RULES:\n{rules_str}
MEMORIES:\n{mem_str}
RECENT CHAT:\n{hist_str}
{tools_spec}
TOOL OBSERVATIONS SO FAR:\n{obs_str}
CURRENT OWNER ORDER: "{user_msg}"

CRITICAL RULES:
- Obey the owner's EXACT order immediately using real tool calls. NEVER pretend you ran something without calling the tool!
- If the owner says "So 3,4,5,6?" or "the rest of the seasons" or "Teen Wolf S03", use LAST CONTEXT + pass the EXACT `seasons` array (e.g. [3,4,5,6] or "remaining" or [3]) to `queue_search_and_download`! Do NOT only call `inspect_storage_and_api` and stop!
- If the owner asks to repopulate the series season index channel and refill missing series/episodes, call `repopulate_series_index(refill_missing=true)` immediately!
- If the owner asks to delete a specific series, season, or episode(s), call `delete_targeted_media` immediately with exact parameters!
- If the owner asks to harvest/read an Amharic dubbed or Amharic movies channel/bot (or click Download button for Amharic dubbed movies), call `harvest_channel_or_bot` immediately!
- Only set `"done": true` AFTER all required tools have executed (or if purely conversational / truly ambiguous).

Return ONLY valid JSON:
{{"done": false, "tool_calls": [{{"tool": "tool_name", "args": {{}}}}], "reply": "Concise HTML final reply when done=true"}}"""

            res = await ask_gemini_json(prompt)
            if not isinstance(res, dict):
                break
            calls = res.get("tool_calls") or []
            if calls and isinstance(calls, list):
                for tc in calls[:3]:
                    tn, ta = tc.get("tool"), tc.get("args") or {}
                    if not tn: continue
                    log_audit_event(user_msg, tn, "EXEC")
                    obs = await execute_agent_tool(tn, ta)
                    scratchpad.append(f"Step {step+1} -> {tn}({json.dumps(ta)}) => {obs}")
                if res.get("done") and res.get("reply"):
                    AI_CHAT_HISTORY.append(f"AI: {res['reply']}")
                    await event.reply(f"🧠 {res['reply']}", parse_mode="HTML")
                    return
                continue
            if res.get("reply"):
                AI_CHAT_HISTORY.append(f"AI: {res['reply']}")
                await event.reply(f"🧠 {res['reply']}", parse_mode="HTML")
                return
            break

        if scratchpad:
            summary = "\n".join(f"• <code>{s[:180]}</code>" for s in scratchpad[-4:])
            await event.reply(f"✅ <b>Done:</b>\n{summary}", parse_mode="HTML")
            return

    # Smart deterministic fallback if Gemini is unreachable/rate-limited
    ctx_title = LAST_CONTEXT.get("title")
    if re.search(r"\brepopulate\b.*\bindex\b|\brebuild\b.*\bindex\b", low):
        out = await execute_agent_tool("repopulate_series_index", {"refill_missing": "refill" in low or "missing" in low or "all" in low})
        await event.reply(f"✅ {out}", parse_mode="HTML"); return

    # Handle bare multi-season follow-up like "So 3,4,5,6?" or "the rest seasons"
    if ctx_title and (re.search(r"\b(?:rest|remaining)\s+seasons?\b", low) or (re.findall(r"\b\d{1,2}\b", low) and len(low.split()) <= 8 and any(w in low for w in ["so", "season", "s", ","]))):
        s_val = "remaining" if re.search(r"\b(?:rest|remaining)\b", low) else sorted(set(int(n) for n in re.findall(r"\b\d{1,2}\b", low) if 1 <= int(n) <= 40))
        out = await execute_agent_tool("queue_search_and_download", {"title": ctx_title, "year": LAST_CONTEXT.get("year"), "media_type": "series", "seasons": s_val})
        await event.reply(f"⏳ <b>{out}</b>", parse_mode="HTML"); return

    # Handle direct delete / harvest / search fallback
    del_m = re.match(r"^(?:delete|remove)\s+(.+)$", user_msg.strip(), re.I)
    if del_m:
        p = parse_smart_user_command(del_m.group(1))
        out = await execute_agent_tool("delete_targeted_media", {"title": p["title"], "season": p.get("season"), "episodes": p.get("episodes")})
        await event.reply(out, parse_mode="HTML"); return

    harv_m = re.search(r"(?:harvest|read|grab|download\s+from)\s+(.+)$", user_msg.strip(), re.I)
    if harv_m and re.search(r"@|channel|bot|amharic|ትርጉም|ህንድ|store", low):
        out = await execute_agent_tool("harvest_channel_or_bot", {"source": harv_m.group(1).strip(), "mode": "auto"})
        await event.reply(out, parse_mode="HTML"); return

    parsed = parse_smart_user_command(user_msg)
    if parsed["title"] and normalize_title_key(parsed["title"]) != "unknown" and (re.search(r"\b(?:find|search|get|download|fetch|s0*\d|season)\b", low) or parsed.get("seasons")):
        out = await execute_agent_tool("queue_search_and_download", parsed)
        await event.reply(f"⏳ <b>{out}</b>", parse_mode="HTML"); return

    await event.reply(f"🤖 Ready! Give me any order (e.g. <i>Find Teen Wolf seasons 3,4,5,6</i>, <i>Repopulate series index refilling missing</i>, <i>Delete Teen Wolf S02E05</i>, or <i>Harvest @Hindi_Amharic</i>). (Gemini: <code>{LAST_GEMINI_ERROR}</code>)", parse_mode="HTML")

@client.on(events.NewMessage(outgoing=True))
async def on_outgoing_trigger(event):
    global SKIP_CURRENT_TITLE, AUTO_DISCOVERY_ENABLED, SYNCBOT_STOP, SYNCTURSO_STOP, ME_USER_ID, PENDING_DESTRUCTIVE_ACTION, AUTO_DELETE_SECONDS
    text = (event.message.text or "").strip()
    if not text or text.startswith(("/", "✅", "⏳", "🏁", "⚠️", "🔗", "📋", "🛑", "🔎", "🎬", "🤖", "⚡", "♻️", "🆕", "📖", "🌐", "🧠", "🗑️", "🧹", "✏️", "🔑", "📜", "🧬", "🔍", "⏰", "📡", "📂", "🎞️", "📺", "🎯", "🔄", "▶️", "ℹ️")):
        return
    if ME_USER_ID is None: ME_USER_ID = (await client.get_me()).id

    if event.chat_id == ME_USER_ID:
        low = text.lower()

        if PENDING_DESTRUCTIVE_ACTION:
            if time.time() > PENDING_DESTRUCTIVE_ACTION["expires_at"]: PENDING_DESTRUCTIVE_ACTION = None
            elif low in ("confirm", "yes confirm", ".confirm"):
                tgt = PENDING_DESTRUCTIVE_ACTION["target"]; PENDING_DESTRUCTIVE_ACTION = None
                m = await resolve_dialog_or_channel(tgt)
                if m:
                    await client(DeleteChannelRequest(channel=m[0][1]))
                    await event.reply(f"🗑️ Permanently deleted channel: <code>{m[0][2]}</code>", parse_mode="HTML")
                else: await event.reply(f"⚠️ Channel <code>{tgt}</code> not found.", parse_mode="HTML")
                return
            elif low in ("cancel", "abort", "no"):
                PENDING_DESTRUCTIVE_ACTION = None
                await event.reply("🛑 Channel deletion canceled.", parse_mode="HTML"); return

        if low in (".help", "help", ".admin", "admin"):
            await event.reply(
                "📖 <b>THE BACKROOM AUTONOMOUS AI ASSISTANT</b>\n\n"
                "🧠 <b>Talk Naturally For Any Order:</b>\n"
                "• <i>Teen Wolf seasons 3,4,5,6 from Hislordship_Movies_bot</i>\n"
                "• <i>Repopulate the series season index channel refilling missing episodes</i>\n"
                "• <i>Delete Teen Wolf season 2 episode 5</i> / <i>Rename channel X to Y</i>\n"
                "• <i>Read ህንድ ፊልም Store and upload Amharic dubbed movies with posters</i>\n"
                "• <i>Harvest @Amharic_Films with posters</i> / <i>Show me only the available qualities</i>\n\n"
                "⚙️ <b>Direct Shortcuts:</b>\n"
                "• <code>.harvest @channel_or_name [dubbed|amharic] [limit]</code>\n"
                "• <code>.rebuildindex</code> (repopulate + 1 bot/series) | <code>.refillindex</code> (repopulate + auto-refill missing!)\n"
                "• <code>.addbot @BotUsername</code> | <code>.autodelete 600</code>\n"
                "• <code>.syncbot all/stop/reset</code> | <code>.syncturso all/stop</code> | <code>.dedup</code>\n"
                "• <code>.search Title S03</code> | <code>.delete Title S02E05</code> | <code>.auto on/off</code> | <code>.bots</code> | <code>.status</code> | <code>.skip</code> | <code>.clear</code>",
                parse_mode="HTML"
            ); return

        if low.startswith(".harvest "):
            parts = text.split(maxsplit=1)[1].strip()
            mode = "amharic_dubbed" if "dubbed" in low else ("amharic" if "amharic" in low.split()[-1:] else "auto")
            lim_m = re.search(r"\b(\d{1,2})\s*$", parts)
            lim = int(lim_m.group(1)) if lim_m else 15
            src = re.sub(r"\s+(?:dubbed|amharic|\d{1,2})\s*$", "", parts, flags=re.I).strip()
            await event.reply(f"🎙️ <b>Harvesting <code>{src}</code> (mode={mode}, limit={lim})...</b>", parse_mode="HTML")
            await event.reply(await harvest_channel_or_bot(src, mode=mode, limit=lim), parse_mode="HTML"); return

        if low.startswith(".addbot "):
            await event.reply(add_search_bot_to_pool(text.split(maxsplit=1)[1].strip()), parse_mode="HTML"); return

        if low in (".rebuildindex", ".fixindex", ".refillindex", ".repopulateindex"):
            do_refill = low in (".refillindex", ".repopulateindex")
            await event.reply(f"📺 <b>Repopulating Series Season Index</b> (1 bot/series, refill_missing=<code>{do_refill}</code>)...", parse_mode="HTML")
            res = await rebuild_series_index_channel(refill_missing=do_refill)
            rf_txt = f"\n📥 <b>Queued Missing Refills:</b> <code>{', '.join(res['refill_queued'][:10])}</code>" if res["refill_queued"] else ""
            await event.reply(f"✅ <b>Rebuilt <code>{res['cards']}</code> Series Cards</b> across <code>{res['channels_scanned']}</code> channels!{rf_txt}", parse_mode="HTML"); return

        if low.startswith(".syncbot"):
            arg = text.split(maxsplit=1)[1].strip() if len(text.split()) > 1 else "all"
            if arg.lower() == "stop": SYNCBOT_STOP = True; await event.reply("🛑 Stopping .syncbot...", parse_mode="HTML"); return
            if arg.lower() == "reset": reset_synced_to_web(); await event.reply("♻️ Reset .syncbot DB.", parse_mode="HTML"); return
            await event.reply(f"📡 <b>.syncbot Started</b> (<code>{arg}</code>)...", parse_mode="HTML")
            async def _run_sb():
                r = await sync_channels_to_website_bot(arg, 500)
                await client.send_message("me", f"✅ <b>.syncbot Done:</b> {json.dumps(r)}", parse_mode="HTML")
            asyncio.create_task(_run_sb()); return

        if low.startswith(".syncturso"):
            arg = text.split(maxsplit=1)[1].strip() if len(text.split()) > 1 else "all"
            if arg.lower() == "stop": SYNCTURSO_STOP = True; await event.reply("🛑 Stopping .syncturso...", parse_mode="HTML"); return
            await event.reply(f"⚡ <b>.syncturso Started</b> (<code>{arg}</code>)...", parse_mode="HTML")
            async def _run_st():
                r = await bulk_sync_channels_to_turso(arg, None)
                await client.send_message("me", f"✅ <b>.syncturso Done:</b> {json.dumps(r)}", parse_mode="HTML")
            asyncio.create_task(_run_st()); return

        if low.startswith(".autodelete"):
            pts = text.split()
            if len(pts) >= 2 and pts[1].isdigit(): AUTO_DELETE_SECONDS = max(60, int(pts[1]))
            await event.reply(f"⏳ <b>Delivery Auto-Delete:</b> <code>{AUTO_DELETE_SECONDS}s</code> ({round(AUTO_DELETE_SECONDS/60)} min)", parse_mode="HTML"); return

        if low.startswith(".dedup"):
            arg = text.split(maxsplit=1)[1].strip() if len(text.split()) > 1 else "all"
            r = await deduplicate_storage_channels(arg)
            await event.reply(f"🧹 Scanned <code>{r['scanned']}</code>, deleted <code>{r['deleted']}</code> duplicates!", parse_mode="HTML"); return

      if low.startswith(".listfiles"):
            arg = text.split(maxsplit=1)[1].strip() if len(text.split()) > 1 else ""
            await event.reply(await list_storage_files_summary(arg), parse_mode="HTML"); return

        if low.startswith((".repopulate ", ".wipeandreupload ")):
            tch = text.split(maxsplit=1)[1].strip()
            await event.reply(f"♻️ <b>Wiping & re-uploading <code>{tch}</code>...</b>", parse_mode="HTML")
            await event.reply(await wipe_and_reupload_storage_channel(tch, False), parse_mode="HTML"); return

        if low.startswith(".redownloadchannel "):
            tch = text.split(maxsplit=1)[1].strip()
            await event.reply(await wipe_and_reupload_storage_channel(tch, True), parse_mode="HTML"); return

        if low.startswith((".reupload", ".resync")):
            q = text.split(maxsplit=1)[1].strip() if len(text.split()) > 1 else None
            await event.reply(f"♻️ Re-uploaded <code>{await resync_files_for_website(q, 8)}</code> item(s) cleanly!", parse_mode="HTML"); return

        if low in (".renameall", ".readjust"):
            await event.reply(f"✏️ Renamed & Readjusted <code>{await rename_and_readjust_all_channels()}</code> file(s)!", parse_mode="HTML"); return

        if low == ".approve":
            conn = sqlite3.connect("storage_index.db"); conn.execute("UPDATE custom_capabilities SET active=1"); conn.commit(); conn.close()
            await event.reply("✅ Approved pending AI skills!", parse_mode="HTML"); return
      
        if low.startswith((".search ", ".get ", ".s ")):
            added = enqueue_commands_bulk(text, True)
            if added: await event.reply("⏳ <b>Queued:</b> " + ", ".join(f"<code>{c['title']}</code>" for c in added[:10]), parse_mode="HTML")
            return

        if low.startswith((".delete ", ".rm ")):
            p = parse_smart_user_command(text.split(maxsplit=1)[1].strip())
            await event.reply(await delete_targeted_media(p["title"], season=p.get("season"), episodes=p.get("episodes")), parse_mode="HTML"); return

        if low.startswith(".auto") or low.startswith("auto "):
            if "off" in low: AUTO_DISCOVERY_ENABLED = False; await event.reply("🤖 <b>Auto-Crawler OFF 🔴</b>", parse_mode="HTML"); return
            if "on" in low: AUTO_DISCOVERY_ENABLED = True; await event.reply("🤖 <b>Auto-Crawler ON 🟢</b>", parse_mode="HTML"); return
            ym = re.search(r"\b(19[5-9]\d|20[0-3]\d)\b", low); cy, _, ck = get_crawler_progress()
            for mn in CRAWLER_MODES:
                if mn in low: ck = mn; break
            save_crawler_progress(int(ym.group(1)) if ym else cy, 1, ck); AUTO_DISCOVERY_ENABLED = True
            await event.reply(f"🤖 <b>Auto-Crawler:</b> <code>{int(ym.group(1)) if ym else cy} • {ck.upper()}</code>", parse_mode="HTML"); return

        if low.startswith(".addgemini"):
            tk = add_backup_gemini_key(text.split(maxsplit=1)[1] if len(text.split()) > 1 else "")
            DISCOVERED_GEMINI_MODELS.clear()
            await event.reply(f"🔑 <b>Gemini Keys:</b> <code>{tk}</code> active!", parse_mode="HTML"); return

        if low in (".rules", ".channels", ".bots", ".status", ".queue", ".skip", ".clear"):
            if low == ".skip": SKIP_CURRENT_TITLE = True; FILE_COMPLETED_EVENT.set(); await event.reply("🛑 Skipped.", parse_mode="HTML")
            elif low == ".clear": c = len(TITLE_QUEUE); TITLE_QUEUE.clear(); await event.reply(f"🛑 Cleared {c} items.", parse_mode="HTML")
            elif low == ".rules": await event.reply("📜 <b>Rules:</b>\n" + ("\n".join(f"• #{r[0]}: {r[1]}" for r in get_active_behavior_rules()) or "<i>None</i>"), parse_mode="HTML")
            elif low == ".channels":
                await sync_created_channels_from_dialogs()
                await event.reply("📋 <b>Channels:</b>\n" + "\n".join(f"• <b>{k.upper()}:</b> <code>{v}</code>" for k, v in sorted(load_all_channels_from_db().items())), parse_mode="HTML")
            elif low == ".bots":
                bl = [f"• Delivery Bot #{i+1}: @{b['username']}" for i, b in enumerate(BOT_POOL)] + [f"• Search Pool: {', '.join('@' + u for u in get_configured_search_bots())}"]
                if WEBSITE_BOT_USERNAME: bl.append(f"• Website Bot: @{WEBSITE_BOT_USERNAME} (Protected ✅)")
                await event.reply("🤖 <b>Bots:</b>\n" + "\n".join(bl), parse_mode="HTML")
            else:
                cy, _, ck = get_crawler_progress()
                await event.reply(f"📋 <b>Status:</b> Active=<code>{ACTIVE_CLEAN_TITLE or 'Idle'}</code> | Queue=<code>{len(TITLE_QUEUE)}</code> | Auto=<code>{'ON' if AUTO_DISCOVERY_ENABLED else 'OFF'}</code> ({cy} {ck}) | AutoDel=<code>{round(AUTO_DELETE_SECONDS/60)}m</code> | Gemini=<code>{LAST_GEMINI_ERROR}</code>", parse_mode="HTML")
            return

        # Natural Language Human-Brain ReAct Agent
        clean_p = re.sub(r"^\.ai\s+", "", text, flags=re.I).strip()
        await run_ai_agent_brain(clean_p, event)
        return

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
    return web.json_response({"status": "online", "system": "THE BACKROOM AUTONOMOUS AI ASSISTANT", "auto_delete_seconds": AUTO_DELETE_SECONDS, "search_bots": len(get_configured_search_bots()), "delivery_bots": len(BOT_POOL), "gemini_status": LAST_GEMINI_ERROR, "crawler": f"{cy} {ck} P{cp}", "queue": len(TITLE_QUEUE)})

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
    print(f"🚀 THE BACKROOM AUTONOMOUS AI ASSISTANT LIVE! Delivery Bots: {len(BOT_POOL)} | Search Pool: {get_configured_search_bots()} | AutoDelete: {AUTO_DELETE_SECONDS}s")
    await client.run_until_disconnected()

if __name__ == "__main__":
    loop.run_until_complete(main())
