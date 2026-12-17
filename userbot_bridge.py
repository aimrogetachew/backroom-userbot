import os, sys, re, ast, json, time, shutil, random, hashlib, difflib, asyncio, sqlite3, unicodedata
from datetime import datetime, timezone
from collections import deque
from urllib.parse import urlparse, parse_qs, quote_plus, quote
from aiohttp import web
from urllib.parse import quote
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
from telethon.tl.types import ChatAdminRights, MessageEntityTextUrl

# ============================================================================
# 1. CONFIGURATION, SECRET REDACTION & BOT POOLS
# ============================================================================
API_ID = int(os.environ.get("API_ID", "0"))
API_HASH = os.environ.get("API_HASH", "")
SESSION_STRING = os.environ.get("SESSION_STRING", "")

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
WEBSITE_BOT_TOKEN = os.environ.get("WEBSITE_BOT_TOKEN", "").strip()
WEBSITE_BOT_USERNAME = os.environ.get("WEBSITE_BOT_USERNAME", "").lstrip("@").strip()
SERIES_BOT_SELECTION_MODE = os.environ.get("SERIES_BOT_SELECTION_MODE", "balanced").strip().lower()  # "balanced" | "random"

def _collect_all_delivery_bot_tokens() -> list:
    tokens = []
    def _add(raw_val: str):
        for part in re.split(r"[\s,;]+", str(raw_val or "").strip()):
            t = part.strip()
            if t and ":" in t and t != WEBSITE_BOT_TOKEN and t not in tokens:
                tokens.append(t)

    _add(BOT_TOKEN)
    numbered = []
    for k_name, k_val in os.environ.items():
        m_num = re.fullmatch(r"(?:SERIES_)?BOT_TOKEN_(\d+)", k_name.strip())
        if m_num and k_val.strip():
            numbered.append((int(m_num.group(1)), k_val.strip()))
    for _, v in sorted(numbered, key=lambda x: x[0]):
        _add(v)
    _add(os.environ.get("BOT_TOKENS", ""))
    _add(os.environ.get("SERIES_BOT_TOKENS", ""))
    return tokens

RAW_BOT_TOKENS = _collect_all_delivery_bot_tokens()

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

SOURCE_BOTS = [b.lstrip("@").strip() for b in re.split(r"[\s,]+", os.environ.get("SOURCE_BOT", "")) if b.lstrip("@").strip()]
BACKUP_BOTS = [b.lstrip("@").strip() for b in re.split(r"[\s,]+", os.environ.get("BACKUP_BOT", "")) if b.lstrip("@").strip()]
SOURCE_BOT = SOURCE_BOTS[0] if SOURCE_BOTS else ""
BACKUP_BOT = BACKUP_BOTS[0] if BACKUP_BOTS else ""
EXTRA_MOVIE_BOTS = [b.lstrip("@").strip() for b in re.split(r"[\s,]+", os.environ.get("MOVIE_BOTS", "")) if b.lstrip("@").strip()]
SERIES_INDEX_CHANNEL = int(os.environ.get("SERIES_INDEX_CHANNEL", "0"))
BACKROOM_SERIES_CHANNEL = os.environ.get("BACKROOM_SERIES_CHANNEL", "thebackroomseries").lstrip("@")
AZ_SERIES_INDEX_CHANNEL = os.environ.get("AZ_SERIES_INDEX_CHANNEL", "").strip()
TV_SERIES_INDEX_HINT = os.environ.get("TV_SERIES_INDEX_CHANNEL", "Series Index Cards").strip()
AUTO_DELETE_SECONDS = max(60, int(os.environ.get("AUTO_DELETE_SECONDS", "600")))
BANNER_IMAGE_URL = os.environ.get("BANNER_IMAGE_URL", "").strip()
BANNER_CHANNEL_ID = int(os.environ.get("BANNER_CHANNEL_ID", "0"))
BANNER_MSG_ID = int(os.environ.get("BANNER_MSG_ID", "0"))
BANNER_SOURCE_CHANNEL = os.environ.get("BANNER_SOURCE_CHANNEL", "Posters Channel").strip()
BANNER_LOCAL_PATH = "assets/backroom_banner.jpg"
os.makedirs("assets", exist_ok=True)
STORE_BOT_USERNAME = os.environ.get("STORE_BOT_USERNAME", "Backroomstorebot").lstrip("@").strip()
STORE_BOT_TOKEN = os.environ.get("STORE_BOT_TOKEN", "").strip()
STORE_BOT_OWNER_IDS = {int(x) for x in os.environ.get("OWNER_IDS", "").split(",") if x.strip().isdigit()}


PORT = int(os.environ.get("PORT", 10000))
MAX_STORAGE_CHANNELS = 35
MIN_VIDEO_SIZE_BYTES = 15 * 1024 * 1024

BOT_MODE = os.environ.get("BOT_MODE", "all").strip().lower()  # "all" | "movies" | "series"
MOVIES_ONLY = BOT_MODE == "movies"
ENABLE_DELIVERY_POLLING = os.environ.get(
    "ENABLE_DELIVERY_POLLING", "false" if MOVIES_ONLY else "true"
).strip().lower() in ("1", "true", "yes", "on")
ENABLE_STORE_BOT = os.environ.get(
    "ENABLE_STORE_BOT", "false" if MOVIES_ONLY else "true"
).strip().lower() in ("1", "true", "yes", "on")
ENABLE_RELEASE_CHECKER = os.environ.get(
    "ENABLE_RELEASE_CHECKER", "true" if MOVIES_ONLY else "false"
).strip().lower() in ("1", "true", "yes", "on")
SERIES_CHANNEL_KEYS = {"series", "series_2", "series_3", "series_4", "series_index"}
SERIES_CHANNEL_IDS = {
    -1005974744576, -1005680288077, -1005980392497, -1006068218538, -1003602783407
}

os.makedirs("backups", exist_ok=True)
os.makedirs("development", exist_ok=True)

DEFAULT_CHANNELS = {
    "hindi": -1004364094932, "english": -1003900997247, "series_index": -1005974744576,
    "amharic": -1004308570128, "korean": -1003974632071, "horror": -1004416107106,
    "action": -1004426568341, "anime": -1004390808391, "animation": -1003778945725,
    "upcoming": -1004356513920, "turkish": -1003605533639, "other": -1003900997247,
    "series": -1005680288077, "series_2": -1005980392497,
    "series_3": -1006068218538, "series_4": -1003602783407,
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
    "series_index": "Series Index Cards"
}
if MOVIES_ONLY:
    DEFAULT_CHANNELS = {k: v for k, v in DEFAULT_CHANNELS.items() if k not in SERIES_CHANNEL_KEYS}
    DETAILED_GENRE_TITLES = {k: v for k, v in DETAILED_GENRE_TITLES.items() if k != "series_index"}
    SERIES_INDEX_CHANNEL = 0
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
GENRE_NAME_TO_ID = {v.lower(): k for k, v in TMDB_GENRE_MAP.items()}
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
WEBSITE_BRAND_ROW = [{"text": "🌐 WEBSITE 🌐", "url": (WEB_API_URL or "https://thebackroom.lol"), "style": "success"}]
GREEN_BOT_API_MARKUP = {"inline_keyboard": [GREEN_BRAND_ROW, WEBSITE_BRAND_ROW]}
RESOLUTION_RANK = {"144P": 1, "240P": 2, "360P": 3, "480P": 4, "540P": 5, "576P": 6, "720P": 7, "1080P": 8, "1440P": 9, "2160P": 10, "4K": 10, "8K": 11}
INDIAN_LANG_CODES = {"hi", "te", "ta", "ml", "kn", "bn", "mr", "pa", "gu", "ur"}
AD_PROMO_WORDS = ["adult channel", "click here for our", "18+", "🔞", "sponsor", "promo", "casino", "betting", "1xbet", "earn money", "free bonus", "vip group"]

client = TelegramClient(
    StringSession(SESSION_STRING),
    API_ID,
    API_HASH,
    loop=loop,
    device_model="Samsung Galaxy S24",
    system_version="Android 14",
    app_version="11.4.2",
    lang_code="en",
    system_lang_code="en-US",
)

FILE_COMPLETED_EVENT = asyncio.Event()
LAST_DELIVERED_MEDIA = {}
ACTIVE_JOB = None  # Per-task DownloadJob dict (replaces brittle bare globals while keeping compatibility)
CAPTURED_FILES, META_CACHE = set(), {}
TITLE_QUEUE = deque()
WORKING_MEMORY = deque(maxlen=12)
PINNED_ENTITIES = {"last_title": None, "last_year": None, "last_media_type": None, "last_seasons": None, "last_bot": None, "last_channel": None, "tried_bots": []}
LOADED_CAPABILITIES = {}
BOT_POOL, BOT_RR_INDEX, GEMINI_KEY_INDEX = [], 0, 0
OMDB_CALL_DAY, OMDB_CALL_COUNT, OMDB_DAILY_SAFE_LIMIT = "", 0, 900
GEMINI_CALL_COUNT = 0
TMDB_SEMAPHORE, GEMINI_SEMAPHORE = asyncio.Semaphore(3), asyncio.Semaphore(1)

CURRENT_PIPELINE_ACTIVE = False
SKIP_CURRENT_TITLE = False
AUTO_DISCOVERY_ENABLED = False  # Manual only (.checklatest / "check latest"); never auto-hijacks after uploads
AUTO_CREATE_CHANNELS = True
SYNCBOT_RUNNING, SYNCBOT_STOP = False, False
SYNCTURSO_RUNNING, SYNCTURSO_STOP = False, False
DEDUP_RUNNING = False
REBUILD_RUNNING = False
REFILL_RUNNING = False
CHECKLATEST_RUNNING = False
IN_FLIGHT_UPLOADS = set()
CHCRAWL_RUNNING, CHCRAWL_STOP = False, False
CHCRAWL_SOURCES = {
    "tvhome_index": ["TV Series index 📺"],
    "tvhome": ["TV Series Home"],
    "web_index": ["TV/WEB SERIES INDEX"],
    "web": ["Tv Series Index", "Hislordship TV Series"],
    "anime": ["All_Anime_Home"],
}
CHCRAWL_MAX_PRIVATE_JOINS_PER_DAY = 15
CHCRAWL_MAX_PRIVATE_JOINS_PER_HOUR = 4
CHCRAWL_JOIN_DELAY_RANGE = (65, 120)
CHCRAWL_SHOW_DELAY_RANGE = (8.0, 15.0)
CHCRAWL_FILE_DELAY_RANGE = (1.5, 2.5)
CHCRAWL_AUTO_LEAVE_SHOW = False
CHCRAWL_MAX_SHOWS_PER_RUN = 15



ME_USER_ID = None  # In-memory channel registry: no SQLite reads/writes per Telegram event. TRACKED_STORAGE_IDS: set[int] = set()
ACTIVE_QUALITY_OFFER = None
PENDING_CONFIRMATION = None
LAST_GEMINI_ERROR = "None"
DISCOVERED_GEMINI_MODELS = []

def current_utc_year() -> int: return datetime.now(timezone.utc).year
def current_utc_date_str() -> str: return datetime.now(timezone.utc).strftime("%Y-%m-%d")

def redact_secrets(text: str) -> str:
    s = str(text or "")
    s = re.sub(r"\b\d{7,12}:[A-Za-z0-9_-]{25,}\b", "[REDACTED_BOT_TOKEN]", s)
    s = re.sub(r"\bAIza[A-Za-z0-9_-]{20,}\b", "[REDACTED_GEMINI_KEY]", s)
    for sec in (API_HASH, SESSION_STRING, WEBSITE_BOT_TOKEN, STORE_BOT_TOKEN, TURSO_AUTH_TOKEN, TMDB_API_KEY, OMDB_API_KEY, WEBHOOK_SECRET):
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
JUNK_PREFIX_RE = re.compile(r"^(?:\s*(?:\[(?:CF|MFA|CC|SO|AE|PSA|YTS|RARBG|PAHE|DFBC|TOONWORLD4ALL|[^\]]{1,16})\]|\b(?:DFBC|Toonworld4all|Toonworld|KatmovieHD|Vegamovies|MoviesMod|Filmyzilla|HDHub4u|18\+)\b|@[A-Za-z0-9_]+|S\d{1,2}E\d{1,3}\s*[\-–:]\s*))+", re.I)
PREFER_4K_OVER_1080P = False

JUNK_TOKENS_RE = re.compile(
    r"\b(?:Linkz|Multi\s*Aud(?:io)?|Dual\s*Aud(?:io)?|ESub|MSub|UNCUT|EXTENDED|REMASTERED|"
    r"Blu-?Ray|BDRip|BRRip|WEB-?DL|WEBRip|HDRip|DVDRip|CAMRip|HDTS|TS|HDR10\+?|HDR|DV|Dolby\s*Vision|"
    r"NF|AMZN|DSNP|Pahe|PSA|YTS|RARBG|BONE|GalaxyRG|DFBC|Toonworld4all|MKV|MP4|AVI|"
    r"HEVC|x265|x264|h\.?265|h\.?264|AV1|VP9|10Bit|8Bit|6CH|8CH|AAC\d*(?:[\.\s]\d)?|"
    r"DDP\d*(?:[\.\s]\d)?|AC3|Atmos|Dubbed|Dub|Series)\b.*$",
    re.I
)

AMHARIC_JUNK_RE = re.compile(r"(?:በጥራት|በይሳቅ|በትርጉም|ትርጉም|ምርጥ\s*ፊልም|አዳዲስ|ፊልሞችን|ህንድ\s*ፊልም|አማርኛ\s*ፊልም|Share)", re.I)
ROMAN_MAP = {" ii": " 2", " iii": " 3", " iv": " 4", " v": " 5", " vi": " 6"}

def strip_emojis_and_diacritics(text: str) -> str:
    s = unicodedata.normalize("NFKD", str(text or ""))
    return re.sub(r"[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f]+", " ", "".join(ch for ch in s if not unicodedata.combining(ch)))

def extract_year_from_text(text: str):
    s = strip_uploader_and_junk(text or "").strip()
    matches = list(re.finditer(r"\b(19[5-9]\d|20[0-3]\d)\b", s))
    if not matches:
        return None
    for m in reversed(matches):
        if m.start() > 0:
            return int(m.group(1))
    return None

def strip_uploader_and_junk(raw_str: str) -> str:
    s = re.sub(r"https?://\S+|t\.me/\S+|@[A-Za-z0-9_]+|\b09\d{8}\b|\b\+251\d{9}\b", " ", str(raw_str or ""))
    s = re.sub(r"\.(?:mkv|mp4|avi|mov|wmv|flv|webm|m4v|jpg|jpeg|png|webp)$", "", s, flags=re.I)
    s = JUNK_PREFIX_RE.sub(" ", s).strip()
    return re.sub(r"\[(?:CF|MFA|CC|SO|AE|PSA|YTS|RARBG|PAHE|DFBC|TOONWORLD4ALL)\]", " ", s, flags=re.I).strip()

def clean_for_movie_lookup(raw_name: str) -> str:
    s = AMHARIC_JUNK_RE.sub(" ", strip_uploader_and_junk(raw_name))
    s = re.sub(r"[\u1200-\u137F]+|\(\s*\d{4}\s*\)|\[\s*\d{4}\s*\]", " ", s)
    s = JUNK_TOKENS_RE.sub("", re.sub(r"[._\-·•]+", " ", s)).strip()
    return re.sub(r"\s+", " ", s).strip()

def normalize_title_key(title: str) -> str:
    raw = re.sub(r"<[^>]+>", " ", str(title or ""))
    raw = re.sub(r"[`*]+", "", raw).strip()
    s = AMHARIC_JUNK_RE.sub(" ", strip_emojis_and_diacritics(strip_uploader_and_junk(raw)))
    s = re.sub(r"\(\s*unknown\s*\)", " ", s, flags=re.I)
    s = re.sub(r"^\s*0*\d{1,4}\.\s+(?!S\d{1,2}E\d{1,4}\b)", "", s, flags=re.I).strip()
    s = re.sub(r"['’]", "", s)
    s = re.sub(r"\s*&\s*", " and ", s)
    s = re.sub(r"[\[\]\(\)\{\}._\-·•|:]+", " ", s).strip()
    s = re.sub(r"^[^\w\u1200-\u137F]+", "", s).strip()
    s = re.sub(r"^(?:S\d{1,2}\s*E\d{1,4}|Episode\s*0*\d{1,4}|Ep\.?\s*0*\d{1,4}|E0*\d{1,4})\s+", "", s, flags=re.I).strip()
    s = re.sub(r"^0\d{1,3}\s+(?=[A-Za-z\u1200-\u137F])", "", s).strip()
    s = re.sub(r"\b\d{1,2}\s*Seasons?\b.*$", "", s, flags=re.I).strip()
    cut_m = re.search(
        r"^(.{2,}?)\s+\b(?:19[5-9]\d|20[0-3]\d|S\d{1,2}E\d{1,4}|S\d{1,2}M\d{1,2}|M0*\d+|S\d{1,2}|"
        r"Season\s*\d+|E\d{1,4}|EP\.?\s*\d+|144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|4K|8K|"
        r"Dual|Multi|Sub(?:bed)?|Dub(?:bed)?|ESub|MSub|x264|x265|HEVC|H[\.\s]?26[45]|10bit|AV1|"
        r"BluRay|WEB-?DL|WEBRip|HDRip|DVDRip|CAMRip|HDTS|Series)\b",
        s,
        flags=re.I,
    )
    if cut_m:
        s = cut_m.group(1)
    s = re.sub(r"^(.{2,}?)\s+0\d{1,3}\b.*$", r"\1", s).strip()
    out_s = re.sub(r"[^a-zA-Z0-9\u1200-\u137F]+", " ", JUNK_TOKENS_RE.sub("", s)).strip().lower()
    for rom, num in ROMAN_MAP.items():
        if out_s.endswith(rom) or f"{rom} " in out_s:
            out_s = out_s.replace(rom, num)
    out_s = re.sub(r"\s+\b(?:108|72|48|36)\b$", "", out_s).strip()
    if out_s in FRANCHISE_ALIASES:
        out_s = FRANCHISE_ALIASES[out_s].lower()
    return "unknown" if (not out_s or re.fullmatch(r"\d{1,2}", out_s)) else out_s


def _strip_ep_from_title(clean_t: str, ep_tag: str) -> str:
    """Removes leading or trailing episode numbers matching ep_tag (e.g. '1001 one piece' or 'black clover 165')."""
    if not clean_t or clean_t == "unknown" or not ep_tag or ep_tag == "MOVIE":
        return clean_t
    m = re.match(r"^S\d{2}E0*(\d{1,4})$", (ep_tag or "").upper().strip())
    if not m:
        return clean_t
    ep_num = int(m.group(1))
    s = re.sub(rf"^0*{ep_num}\s+", "", clean_t).strip()
    s = re.sub(rf"\s+0*{ep_num}$", "", s).strip()
    if s and len(s) >= 2 and not s.isdigit() and s not in {"the", "a", "an"}:
        return s
    return clean_t



def _translit_key(s: str) -> str:
    t = re.sub(r"^the\s+", "", normalize_title_key(s)).replace("ph", "f").replace("ck", "k").replace("q", "k").replace("ae", "e").replace("ou", "u")
    return re.sub(r"[^a-z0-9\u1200-\u137F]", "", re.sub(r"(.)\1+", r"\1", t))

def make_slug_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", normalize_title_key(title))[:22] or hashlib.sha1((title or "show").encode()).hexdigest()[:12]

def detect_series_signal(text: str) -> bool:
    t = (text or "").lower()
    if re.search(r"\b(?:the\s+movie|s\d{1,2}m\d{1,2}|m0*\d+\b)\b", t): return False
    return bool("📺" in (text or "") or re.search(r"(?:·|\•|\||\-)\s*series\b|\b(?:s0*\d{1,2}\s*e0*\d{1,3}|s0*\d{1,2}\b|season\s*0*\d+|\d{1,2}\s*seasons?|complete\s*series|tv\s*series|web\s*series|eps?\b|episodes?)\b", t))

def score_title_match(candidate_text: str, target_title: str, target_year: int = None, expected_media_type: str = None) -> float:
    raw_cand = str(candidate_text or "")
    cand_years = [int(y) for y in re.findall(r"\b(19[5-9]\d|20[0-3]\d)\b", raw_cand)]
    if target_year and cand_years and target_year not in cand_years: return 0.0
    nt, nc = normalize_title_key(target_title), normalize_title_key(raw_cand)
    if not nt or not nc or nt == "unknown" or nc == "unknown": return 0.0

    # Handle ellipsized bot buttons like "The Man with... (2026)" / "The Man wi... (2026)"
    trunc_m = re.search(r"^(.{5,}?)(?:\.\.\.|…)", strip_emojis_and_diacritics(raw_cand).strip())
    trunc_prefix = normalize_title_key(trunc_m.group(1)) if trunc_m else ""
    is_valid_trunc = bool(
        trunc_prefix
        and trunc_prefix != "unknown"
        and len(trunc_prefix) >= min(6, max(4, len(nt) // 2))
        and nt.startswith(trunc_prefix)
        and (not target_year or not cand_years or target_year in cand_years)
    )

    t_nums = re.findall(r"\b\d+\b", nt)
    c_nums = [n for n in re.findall(r"\b\d+\b", nc) if not (1950 <= int(n) <= 2039)]
    if not is_valid_trunc and t_nums != c_nums: return 0.0
    ct, cc, tt, tc = nt.replace(" ", ""), nc.replace(" ", ""), _translit_key(nt), _translit_key(nc)
    if ct == cc: score = 92.0
    elif tt == tc and len(tt) >= 4: score = 88.0
    elif is_valid_trunc:
        score = 84.0 if (target_year and target_year in cand_years) else 78.0
    else:
        br = max(difflib.SequenceMatcher(None, nt, nc).ratio(), difflib.SequenceMatcher(None, tt, tc).ratio())
        stop = {"the", "a", "an", "of", "and", "in", "to", "for", "part", "movie", "series"}
        tws = [w for w in nt.split() if w not in stop and len(w) > 1] or nt.split()
        cws = [w for w in nc.split() if w not in stop and len(w) > 1] or nc.split()
        cov = sum(1 for tw in tws if any(tw == cw or difflib.SequenceMatcher(None, tw, cw).ratio() >= 0.84 for cw in cws)) / max(1, len(tws))
        if cov >= 1.0 and br >= 0.70: score = max(60.0, 86.0 - max(0, len(cws) - len(tws)) * 12.0)
        elif br >= 0.85 and abs(len(ct) - len(cc)) <= 3: score = br * 84.0
        else: return 0.0

    if target_year and target_year in cand_years: score += 8.0
    cis = detect_series_signal(candidate_text)
    has_movie_icon = "🎬" in (candidate_text or "")
    looks_like_movie_file = bool(
        has_movie_icon
        or re.search(r"\b\d+(?:\.\d+)?\s*(?:GB|MB)\b", candidate_text or "", re.I)
        or re.search(r"\b(?:the\s+movie|blu-?ray|web-?dl|webrip|hdrip|dvdrip|hevc|x264|x265|480p|720p|1080p|2160p|4k)\b", candidate_text or "", re.I)
    )
    if expected_media_type == "series":
        score += 18.0 if cis else (-45.0 if looks_like_movie_file else -22.0)
    elif expected_media_type == "movie":
        score += (12.0 if has_movie_icon else 6.0) if not cis else -45.0
    elif cand_years:
        score += min(4.0, max(0.0, (max(cand_years) - 1980) * 0.08))
    return max(0.0, min(110.0, score))



def is_strict_title_and_year_match(candidate_text: str, target_title: str, target_year: int = None, expected_media_type: str = None) -> bool:
    return score_title_match(candidate_text, target_title, target_year, expected_media_type) >= 60.0

MACRON_EXPAND_MAP = {
    "ā": "aa", "Ā": "Aa", "ī": "ee", "Ī": "Ee", "ū": "oo", "Ū": "Oo",
    "ō": "ou", "Ō": "Ou", "ē": "ee", "Ē": "Ee",
}
PURE_QUAL_STRIP_RE = re.compile(
    r"\b(?:"
    r"144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|4k|uhd|8k|"
    r"web[\-\s]?dl|webrip|blu[\-\s]?ray|bdrip|brrip|hdrip|dvdrip|remux|camrip|hdts|"
    r"hevc|x265|x264|h\.?265|h\.?264|avc|av1|vp9|10\s*bit|8\s*bit|hdr10\+?|hdr|dv|dolby\s*vision|"
    r"dual(?:\s*aud(?:io)?)?|multi(?:\s*aud(?:io)?)?|esub|msub|sub(?:bed)?|dub(?:bed)?|"
    r"hq|hd|sd|yts|psa|rarbg|bone|pahe|galaxyrg|cptn5dw|nf|amzn|dsnp|aac\d*(?:\.\d)?|ddp?\d*(?:\.\d)?|ac3|atmos|6ch|2ch|"
    r"\d+(?:\.\d+)?\s*(?:gb|mb|kb)"
    r")\b",
    re.I,
)

def _to_ascii_bot_query(text: str, expand_macrons: bool = False) -> str:
    """Converts titles like 'Bāhubali: The Epic' into bot-friendly ASCII ('Bahubali The Epic' / 'Baahubali The Epic')."""
    s = str(text or "")
    if expand_macrons:
        for ch, rep in MACRON_EXPAND_MAP.items():
            s = s.replace(ch, rep)
    s = strip_emojis_and_diacritics(s)
    s = re.sub(r"[:;|/\\]+", " ", s)
    s = re.sub(r"[^\w\s'\-&]", " ", s)
    return re.sub(r"\s+", " ", s).strip()

def _is_pure_quality_button(btn_text: str) -> bool:
    """Correctly detects FiLE Ai quality-only buttons like '🎥 1080P WEB-DL • 3.01 GB' or '🎥 720P BLURAY H264 YTS • 2.02 GB'."""
    s = strip_emojis_and_diacritics(btn_text or "").strip()
    if not s:
        return False
    # Buttons starting directly with resolution (e.g. '1080P WEB-DL HEVC • 3.55 GB')
    if re.match(r"^(?:144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|4k)\b", s, re.I):
        return True
    rem = PURE_QUAL_STRIP_RE.sub(" ", s)
    rem = re.sub(r"[^A-Za-z0-9]+", " ", rem).strip()
    return len(rem) <= 2

def build_alt_title_variants(official_title: str, raw_query: str = "", meta: dict = None) -> list:
    """Builds deduplicated official + macron-expanded + ASCII + TMDB alternative titles for matching & searching."""
    meta = meta or {}
    cands = []
    def _add(t: str):
        v = re.sub(r"\s+", " ", str(t or "")).strip()
        if v and len(v) >= 2 and v.lower() not in {x.lower() for x in cands}:
            cands.append(v)

    # 1. Expanded macron form first (Bāhubali -> Baahubali) then folded ASCII (Bahubali)
    if any(ch in (official_title or "") for ch in MACRON_EXPAND_MAP):
        _add(_to_ascii_bot_query(official_title, expand_macrons=True))
    _add(_to_ascii_bot_query(official_title, expand_macrons=False))
    _add(official_title)

    # 2. Double-vowel toggle for common Indian/Romanized titles (Baahubali <-> Bahubali)
    ascii_off = _to_ascii_bot_query(official_title, expand_macrons=False)
    if "aa" in ascii_off.lower():
        _add(re.sub(r"aa", "a", ascii_off, flags=re.I))

    # 3. Official TMDB alternative titles
    for at in (meta.get("alt_titles") or []):
        if any(ch in at for ch in MACRON_EXPAND_MAP):
            _add(_to_ascii_bot_query(at, expand_macrons=True))
        _add(_to_ascii_bot_query(at, expand_macrons=False))

    # 4. User's original search text if distinct (e.g. 'Bahubali' when TMDB picked 'Bāhubali: The Epic')
    rq_clean = _to_ascii_bot_query(raw_query, expand_macrons=False)
    if rq_clean and len(rq_clean) >= 3:
        _add(rq_clean)
        if "aa" in rq_clean.lower():
            _add(re.sub(r"aa", "a", rq_clean, flags=re.I))

    return cands[:16]

def build_bot_search_queries(official_title: str, raw_query: str = "", year=None, media_type: str = "movie", meta: dict = None) -> list:
    """Ordered ASCII-safe search query ladder sent to Telegram bots (never sends raw Unicode macrons or colons)."""
    alts = build_alt_title_variants(official_title, raw_query=raw_query, meta=meta)
    queries = []
    def _push(qs: str):
        v = re.sub(r"\s+", " ", (qs or "").strip())
        if v and v.lower() not in {x.lower() for x in queries}:
            queries.append(v)

    base_ascii = _to_ascii_bot_query(official_title, expand_macrons=False)
    exp_ascii = _to_ascii_bot_query(official_title, expand_macrons=True)

    if media_type == "movie" and year:
        if exp_ascii != base_ascii:
            _push(f"{exp_ascii} {year}")
        _push(f"{base_ascii} {year}")
    if exp_ascii != base_ascii:
        _push(exp_ascii)
    _push(base_ascii)

    # Add up to 2 distinct TMDB alt titles / raw query as fallback queries
    for at in alts:
        at_ascii = _to_ascii_bot_query(at, expand_macrons=False)
        if at_ascii and at_ascii.lower() not in {base_ascii.lower(), exp_ascii.lower()}:
            _push(at_ascii)
        if len(queries) >= 5:
            break
    return queries[:5]

def score_title_match_any(candidate_text: str, title_variants: list, target_year: int = None, expected_media_type: str = None) -> float:
    """Scores candidate against official title + all TMDB alt titles + transliteration variants."""
    best = 0.0
    for tv in (title_variants or []):
        sc = score_title_match(candidate_text, tv, target_year=target_year, expected_media_type=expected_media_type)
        if sc > best:
            best = sc
            if best >= 95.0:
                break
    return best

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
    if not raw:
        return None
    stripped_plain = re.sub(r"[^\w\s.\-+]", " ", raw).strip().lower()
    if stripped_plain == "standard":
        return {
            "resolution": "", "source": "", "hdr": "", "codec": "x264", "ten_bit": False,
            "audio_tier": 1, "audio_tag": "", "languages": [], "is_dub": False, "is_sub": False,
            "variant_key": "STD", "display_label": "Standard", "rank": 10
        }
    if stripped_plain == "other":
        return {
            "resolution": "", "source": "Other", "hdr": "", "codec": "", "ten_bit": False,
            "audio_tier": 1, "audio_tag": "", "languages": [], "is_dub": False, "is_sub": False,
            "variant_key": "OTHER", "display_label": "Other", "rank": -500
        }

    res = extract_resolution_tag(raw, "")
    source = next((lbl for pat, lbl in [
        (r"\b(?:blu-?ray|bdrip|brrip|remux)\b", "BluRay"),
        (r"\bweb-?dl\b", "WEB-DL"),
        (r"\bwebrip\b", "WEBRip"),
        (r"\bhdrip\b", "HDRip"),
        (r"\bdvdrip\b", "DVDRip"),
        (r"\b(?:camrip|hdcam|cam)\b", "CAM"),
        (r"\b(?:hdts|telesync|ts)\b", "HDTS"),
    ] if re.search(pat, raw, re.I)), "")

    hdr = next((lbl for pat, lbl in [
        (r"\bdolby\s*vision\b|\bdovi\b|\bdv\b", "DV"),
        (r"\bhdr10\+", "HDR10+"),
        (r"\bhdr10\b", "HDR10"),
        (r"\bhdr\b", "HDR"),
    ] if re.search(pat, raw, re.I)), "")

    codec = (
        "x265" if re.search(r"\b(x265|h\.?265|hevc)\b", raw, re.I) else
        ("x264" if re.search(r"\b(x264|h\.?264|avc)\b", raw, re.I) else
        ("AV1" if re.search(r"\bav1\b", raw, re.I) else
        ("VP9" if re.search(r"\bvp9\b", raw, re.I) else "")))
    )
    ten_bit = bool(re.search(r"\b10\s*-?bit\b", raw, re.I))
    langs = [n for pat, n in [
        (r"\b(?:english|eng)\b", "English"), (r"\b(?:hindi|hin)\b", "Hindi"),
        (r"\b(?:japanese|jap|jpn)\b", "Japanese"), (r"\b(?:korean|kor)\b", "Korean"),
        (r"\b(?:tamil|tam)\b", "Tamil"), (r"\b(?:telugu|tel)\b", "Telugu"),
        (r"\b(?:turkish|tur)\b", "Turkish"), (r"\b(?:amharic|amh|ትርጉም|በትርጉም)\b", "Amharic")
    ] if re.search(pat, raw, re.I)]
    tier = extract_audio_tier(raw, len(langs))
    is_dub = bool(re.search(r"\bdub(?:bed)?\b|በትርጉም|ትርጉም", raw, re.I))
    is_sub = bool(re.search(r"\b(?:esub|msub|subbed|subtitles?)\b", raw, re.I))
    atag = (
        "Multi-Audio" if tier == 3 else
        ("Dual-Audio" if tier == 2 else
        (f"{langs[0]} Dub" if (is_dub and langs) else
        ("Dubbed" if is_dub else ("/".join(langs[:2]) if langs else ("Sub" if is_sub else "")))))
    )
    if not any([res, source, hdr, codec, atag]):
        return None

    lbl = " ".join(p for p in [
        ("4K 2160p" if res == "2160P" else res.lower()) if res else "",
        source, hdr,
        (f"{codec} 10bit" if ten_bit and codec else (codec or ("10bit" if ten_bit else ""))),
        atag
    ] if p).strip()

    vk = "_".join(p for p in [
        res or "STD",
        re.sub(r"[^A-Z0-9]+", "", source.upper()) if source else "",
        re.sub(r"[^A-Z0-9]+", "", hdr.upper()) if hdr else "",
        codec.upper() if codec else "",
        "10BIT" if ten_bit else "",
        "MULTI" if tier == 3 else ("DUAL" if tier == 2 else (re.sub(r"[^A-Z0-9]+", "", atag.upper())[:10] if atag else ""))
    ] if p)

    res_score_map = {
        "2160P": 1050 if PREFER_4K_OVER_1080P else 850,
        "1440P": 900,
        "1080P": 950 if PREFER_4K_OVER_1080P else 1050,
        "720P": 750, "576P": 550, "540P": 500, "480P": 450, "360P": 300, "240P": 200, "144P": 100
    }
    src_score_map = {
        "BluRay": 180, "WEB-DL": 150, "WEBRip": 120, "HDRip": 80, "DVDRip": 50,
        "HDTS": -450, "CAM": -600
    }
    codec_score_map = {"x265": 40, "x264": 30, "AV1": 25, "VP9": 15}
    rank = (
        res_score_map.get(res, 0)
        + src_score_map.get(source, 0)
        + (25 if hdr else 0)
        + codec_score_map.get(codec, 0)
        + (30 if tier == 3 else (20 if tier == 2 else 0))
    )
    return {
        "resolution": res, "source": source, "hdr": hdr, "codec": codec, "ten_bit": ten_bit,
        "audio_tier": tier, "audio_tag": atag, "languages": langs, "is_dub": is_dub, "is_sub": is_sub,
        "variant_key": vk, "display_label": lbl, "rank": rank
    }


def extract_movie_variant_key(text: str, res_tag: str = "", audio_tier: int = 1) -> str:
    d = parse_quality_descriptor(text)
    if d and d.get("variant_key"): return d["variant_key"]
    r = (res_tag or extract_resolution_tag(text, "STD") or "STD").upper()
    return f"{r}_{'X265' if any(k in (text or '').upper() for k in ['HEVC','X265','H265']) else 'X264'}_{'MULTI' if audio_tier == 3 else ('DUAL' if audio_tier == 2 else 'STD')}"

def format_variant_key_human(variant_key: str, res_tag: str = "") -> str:
    tokens = [t for t in (variant_key or res_tag or "").strip().upper().split("_") if t and t != "STD"]
    if not tokens: return (res_tag or "Standard").upper()
    return " ".join("4K 2160p" if t == "2160P" else (t.lower() if re.fullmatch(r"\d{3,4}P|X264|X265", t) else ("WEB-DL" if t == "WEBDL" else ("BluRay" if t == "BLURAY" else ("Multi-Audio" if t == "MULTI" else ("Dual-Audio" if t == "DUAL" else ("10-Bit" if t == "10BIT" else t.title())))))) for t in tokens)

NON_EPISODE_TECH_NUMS = {144, 240, 264, 265, 360, 480, 540, 576, 720, 1080, 1440, 2160}

def detect_loose_episode_num(text: str, allow_unpadded: bool = False):
    t = str(text or "").strip()
    if not t or re.search(r"\b(?:pdf|epub|cbz|cbr|chapter\s*\d+|manga|novel|zip|rar)\b", t, re.I):
        return None
    m1 = re.search(r"(?:\b(?:ep\.?|episode)\s*0*(\d{1,4})\b|(?:^|\s)[\-–—]\s*0*(\d{2,4})(?=\s|\[|\.|$))", t, re.I)
    if m1:
        n = int(m1.group(1) or m1.group(2))
        if 1 <= n <= 1500 and not (1950 <= n <= 2039) and n not in NON_EPISODE_TECH_NUMS:
            return n
    s_clean = re.sub(r"@\w+", " ", t)
    s_clean = re.sub(r"[._\-·•|:\[\]\(\)]+", " ", s_clean)
    s_clean = re.sub(r"\b(?:144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|4K|8K|BluRay|WEB-?DL|WEBRip|HDRip|DVDRip|MKV|MP4|AVI|DUAL|MULTI|HEVC|x264|x265|H\.?26[45]|ESub|MSub|Sub|Dub(?:bed)?|Gallery|10bit|8bit|AAC|FLAC)\b.*$", "", s_clean, flags=re.I)
    s_clean = re.sub(r"\b\d+(?:\.\d+)?\s*[GMK]B\b", " ", s_clean, flags=re.I)
    s_clean = re.sub(r"\s+", " ", s_clean).strip()
    m2 = re.search(r"^.{2,}?\s+0(\d{1,2})$", s_clean)
    if m2:
        n = int(m2.group(1))
        if 1 <= n <= 99: return n
    has_vid_tag = bool(re.search(r"\b(?:480p|540p|720p|1080p|2160p|4K|MKV|MP4|AVI|DUAL|MULTI|HEVC|x264|x265)\b", t, re.I))
    if allow_unpadded or has_vid_tag:
        m3 = re.search(r"^.{2,}?\s+(\d{2,4})$", s_clean)
        if m3:
            n = int(m3.group(1))
            if 10 <= n <= 1500 and not (1950 <= n <= 2039) and n not in (144, 240, 360, 480, 540, 576, 720, 1080, 1440, 2160):
                return n
    return None


  
def extract_season_ep_tag(text: str, default_season: str = "S01") -> str:
    t = text or ""
    if re.search(r"(?<![A-Za-z0-9])S\d{1,2}M\d{1,2}(?![A-Za-z0-9])", t, re.I): return "MOVIE"
    se = re.search(r"(?<![A-Za-z0-9])S(?:eason)?[\s._\-]*0*(\d{1,2})[\s._\-]*(?:E|EP\.?|Episode)[\s._\-]*0*(\d{1,4})(?![A-Za-z0-9])", t, re.I)
    if se:
        return f"S{int(se.group(1)):02d}E{int(se.group(2)):02d}"
    sd = re.search(r"(?<![A-Za-z0-9])S0*(\d{1,2})\s*[\-–]\s*0*(\d{1,4})(?![0-9pP])(?=\D|$)", t, re.I)
    if sd and 1 <= int(sd.group(2)) <= 1500 and not (1950 <= int(sd.group(2)) <= 2039):
        return f"S{int(sd.group(1)):02d}E{int(sd.group(2)):02d}"
    sm = re.search(r"(?<![A-Za-z0-9])(?:S|Season\s*)0*(\d{1,2})(?![A-Za-z0-9])", t, re.I)
    em = re.search(r"(?<![A-Za-z0-9])(?:(?:EP\.?|Episode)[\s._\-]*0*(\d{1,4})|E0*(\d{1,4}))(?![A-Za-z0-9])", t, re.I)
    if em:
        ep_v = int(em.group(1) or em.group(2))
        return f"{(f'S{int(sm.group(1)):02d}' if sm else default_season.upper())}E{ep_v:02d}"
    em = None
    if em:
        return f"{(f'S{int(sm.group(1)):02d}' if sm else default_season.upper())}E{int(em.group(1)):02d}"
    lead_m = re.match(r"^\s*0*(\d{1,4})\s*(?:\.\s+|\s*[\-–—:]\s+)[A-Za-z'\"(]", t)
    if lead_m:
        ln = int(lead_m.group(1))
        is_numbered_movie_rip = bool(
            ln >= 100
            and re.search(r"\b(19[5-9]\d|20[0-3]\d)\b", t)
            and re.search(r"\b(?:Blu-?Ray|WEB-?DL|WEBRip|HDRip|DVDRip)\b", t, re.I)
            and not sm
        )
        if 1 <= ln <= 2500 and not (1950 <= ln <= 2039) and not is_numbered_movie_rip:
            return f"{(f'S{int(sm.group(1)):02d}' if sm else default_season.upper())}E{ln:02d}"
    in_series_job = bool(ACTIVE_JOB and (ACTIVE_JOB.get("media_type") == "series" or ACTIVE_JOB.get("ep_tag", "").startswith("S")))
    if in_series_job or re.search(r"(?:[\-–]\s*0*\d{2,4}\b|\b0\d{2}\b)", t):
        lep = detect_loose_episode_num(t, allow_unpadded=in_series_job)
        if lep is not None:
            return f"{(f'S{int(sm.group(1)):02d}' if sm else default_season.upper())}E{lep:02d}"
    return "MOVIE"



def parse_smart_user_command(raw_text: str) -> dict:
    text = re.sub(r"^\.(?:search|get|ai|s|refill)\s+", "", (raw_text or "").strip(), flags=re.I).strip()
    seasons, eps, media_type, q_pref, l_pref, a_pref = [], set(), None, None, None, None
    show_q = bool(re.search(r"\b(?:only\s+(?:the\s+)?available\s+qualit|show\s+(?:me\s+)?(?:only\s+)?(?:the\s+)?(?:available\s+)?qualit)\w*\b", text, re.I))
    src_ch = "backroom_series" if re.search(r"\bbackroom\s+series\b", text, re.I) else ("tv_series_index" if re.search(r"\btv\s+series\s+index\b", text, re.I) else None)
    if src_ch: media_type = "series"
    if re.search(r"\bbest\s+quality\b", text, re.I): q_pref = "best"
    else:
        qm = re.search(r"\b(144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|4K)(?:\s+(x264|x265|hevc|av1))?\b", text, re.I)
        if qm: q_pref = qm.group(0).strip()
    for pat, nm in [(r"\benglish\b", "english"), (r"\bhindi\b", "hindi"), (r"\bjapanese\b", "japanese"), (r"\bkorean\b", "korean"), (r"\bamharic\b", "amharic"), (r"\bturkish\b", "turkish")]:
        if re.search(pat, text, re.I): l_pref = nm; break
    if re.search(r"\b(?:dubbed|dub)\b", text, re.I): a_pref = "dubbed"
    elif re.search(r"\bdual\s*audio\b", text, re.I): a_pref = "dual"
    elif re.search(r"\bmulti\s*audio\b", text, re.I): a_pref = "multi"

    slm = re.search(r"\b(?:seasons?|s)\s*0*(\d{1,2})(?:\s*(?:,|and|&|\-|to)\s*0*(\d{1,2}))+", text, re.I)
    if slm:
        sub = slm.group(0)
        nums = [int(x) for x in re.findall(r"\d+", sub)]
        seasons = list(range(nums[0], nums[-1] + 1)) if (re.search(r"\-|to", sub, re.I) and len(nums) >= 2 and nums[0] <= nums[-1]) else sorted(set(nums))
        media_type = "series"
        text = (text[:slm.start()] + " " + text[slm.end():]).strip(" ,-·•:")
    else:
        tm = re.search(r"\b(?:from\s+)?(?:(s(?:eason)?\s*0*\d{1,2})\b.*|(?:ep?(?:isode)?\.?\s*0*\d{1,3})\b.*)$", text, re.I)
        if tm and len(text[:tm.start()].strip(" ,-·•:")) >= 2:
            tail, tp = tm.group(0), text[:tm.start()].strip(" ,-·•:")
            sm = re.search(r"\bs(?:eason)?\s*0*(\d{1,2})\b", tail, re.I)
            if sm: seasons = [int(sm.group(1))]; media_type = "series"
            es = re.sub(r"\bs(?:eason)?\s*0*\d{1,2}\b", " ", tail, flags=re.I)
            for rm in re.finditer(r"(?:ep?(?:isode)?\.?\s*)?0*(\d{1,3})\s*(?:\-|to|–|~)\s*(?:ep?(?:isode)?\.?\s*)?0*(\d{1,3})", es, re.I):
                a, b = int(rm.group(1)), int(rm.group(2))
                if a <= b and (b - a) <= 200: eps.update(range(a, b + 1))
            for sg in re.finditer(r"(?:ep?(?:isode)?\.?\s*)0*(\d{1,3})\b", es, re.I): eps.add(int(sg.group(1)))
            if seasons or eps: text = tp
    yr = extract_year_from_text(text)
    clean_s = re.sub(r"\(\d{4}\)|\[\d{4}\]|\b(19[5-9]\d|20[0-3]\d)\b|\bonly\b", "", text, flags=re.I).strip(" ,.-·•:")
    if clean_s.lower() in FRANCHISE_ALIASES: clean_s = FRANCHISE_ALIASES[clean_s.lower()]
    return {"raw": raw_text.strip(), "title": clean_s or text.strip(" ,."), "year": yr, "media_type": media_type, "seasons": seasons or None, "season": seasons[0] if seasons else None, "episodes": sorted(list(eps)) if eps else None, "quality_pref": q_pref, "language_pref": l_pref, "audio_pref": a_pref, "show_qualities_only": show_q, "source_channel": src_ch}

# ============================================================================
# 3. SQLITE DB (ALL VALID SQL), 3-LAYER MEMORY, BOT POOL & 10-MIN AUTO-DELETE
# ============================================================================
def init_storage_db():
    now_yr = current_utc_year()
    conn = sqlite3.connect("storage_index.db")
    conn.execute("CREATE TABLE IF NOT EXISTS indexed_files_v4 (id INTEGER PRIMARY KEY AUTOINCREMENT, channel_id INTEGER NOT NULL, message_id INTEGER DEFAULT 0, clean_title TEXT NOT NULL, slug_key TEXT NOT NULL, ep_tag TEXT NOT NULL, res_tag TEXT NOT NULL, variant_key TEXT NOT NULL, audio_tier INTEGER DEFAULT 1, file_name TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, UNIQUE(clean_title, ep_tag, variant_key))")
    conn.execute("CREATE TABLE IF NOT EXISTS dynamic_channels (cat_key TEXT PRIMARY KEY, channel_id INTEGER NOT NULL, title TEXT)")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS storage_channels (
            channel_id INTEGER PRIMARY KEY,
            channel_title TEXT,
            enabled INTEGER DEFAULT 1,
            last_scanned_message_id INTEGER DEFAULT 0,
            last_full_scan_at REAL DEFAULT 0
        )
    """)
    conn.execute("CREATE TABLE IF NOT EXISTS series_index_cards (slug_key TEXT PRIMARY KEY, clean_title TEXT NOT NULL, public_title TEXT NOT NULL, index_channel_id INTEGER NOT NULL, index_message_id INTEGER NOT NULL, seasons_json TEXT NOT NULL)")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS az_index_posts (
            channel_id INTEGER NOT NULL,
            bucket_key TEXT NOT NULL,
            part_idx INTEGER NOT NULL DEFAULT 0,
            message_id INTEGER NOT NULL,
            content_hash TEXT NOT NULL DEFAULT '',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (channel_id, bucket_key, part_idx)
        )
    """)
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
    conn.execute("CREATE TABLE IF NOT EXISTS rule_versions (rule_id INTEGER, version INTEGER, old_text TEXT, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS long_term_memory (id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT NOT NULL, mem_key TEXT NOT NULL UNIQUE, mem_value TEXT NOT NULL, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS bot_playbooks (peer_key TEXT PRIMARY KEY, playbook_text TEXT NOT NULL, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS owner_preferences (pref_key TEXT PRIMARY KEY, pref_value TEXT NOT NULL, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS custom_capabilities (cap_name TEXT PRIMARY KEY, description TEXT, python_code TEXT NOT NULL, active INTEGER DEFAULT 0, version INTEGER DEFAULT 1, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS evolution_history (id INTEGER PRIMARY KEY AUTOINCREMENT, change_type TEXT, summary TEXT, backup_path TEXT, status TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS audit_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, user_request TEXT, action_type TEXT, risk_level TEXT, status TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS scheduled_jobs (job_id TEXT PRIMARY KEY, task_prompt TEXT NOT NULL, interval_minutes INTEGER NOT NULL, last_run REAL DEFAULT 0, active INTEGER DEFAULT 1)")
    conn.execute("CREATE TABLE IF NOT EXISTS bot_banner_cache (bot_username TEXT PRIMARY KEY, file_id TEXT NOT NULL)")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS series_episode_arcs (
            slug_key TEXT NOT NULL,
            season_code TEXT NOT NULL,
            arc_idx INTEGER NOT NULL,
            label TEXT NOT NULL,
            start_ep INTEGER NOT NULL,
            end_ep INTEGER NOT NULL,
            is_filler INTEGER DEFAULT 0,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (slug_key, season_code, arc_idx)
        )
    """)
    conn.execute("""CREATE TABLE IF NOT EXISTS channel_crawl_state (
        url TEXT PRIMARY KEY, source_kind TEXT, title TEXT, status TEXT DEFAULT 'pending',
        last_msg_id INTEGER DEFAULT 0, copied_count INTEGER DEFAULT 0, updated_at REAL DEFAULT 0
    )""")
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=30000;")
    conn.execute("CREATE TABLE IF NOT EXISTS channel_crawl_daily (day_utc TEXT PRIMARY KEY, private_joins INTEGER DEFAULT 0)")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pending_button_repairs (
            channel_id INTEGER NOT NULL,
            message_id INTEGER NOT NULL,
            is_series INTEGER DEFAULT 0,
            attempts INTEGER DEFAULT 0,
            next_retry_at REAL DEFAULT 0,
            last_error TEXT DEFAULT '',
            PRIMARY KEY (channel_id, message_id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS release_checker_config (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            enabled INTEGER DEFAULT 0,
            interval_seconds INTEGER DEFAULT 21600,
            last_run_at REAL DEFAULT 0,
            next_run_at REAL DEFAULT 0,
            active_run_id TEXT DEFAULT '',
            current_title_idx INTEGER DEFAULT 0,
            current_bot TEXT DEFAULT '',
            current_page INTEGER DEFAULT 1
        )
    """)
    conn.execute("INSERT OR IGNORE INTO release_checker_config (id, enabled, interval_seconds) VALUES (1, 0, 21600)")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS release_checker_queue (
            run_id TEXT NOT NULL,
            idx INTEGER NOT NULL,
            tmdb_id INTEGER NOT NULL,
            official_title TEXT NOT NULL,
            release_year INTEGER NOT NULL,
            status TEXT DEFAULT 'pending',
            last_bot TEXT DEFAULT '',
            last_page INTEGER DEFAULT 0,
            approved_count INTEGER DEFAULT 0,
            updated_at REAL DEFAULT 0,
            PRIMARY KEY (run_id, idx)
        )
    """)

    for col_sql in (
        "ALTER TABLE delivery_cb_tokens ADD COLUMN start_ep INTEGER DEFAULT 0",
        "ALTER TABLE delivery_cb_tokens ADD COLUMN end_ep INTEGER DEFAULT 0",
    ):
        try:
            conn.execute(col_sql)
        except Exception:
            pass

    conn.execute("INSERT OR IGNORE INTO crawler_state (id, current_year, current_page, media_kind) VALUES (1, ?, 1, 'movie')", (now_yr,))
    conn.execute("""
        CREATE TABLE IF NOT EXISTS tracked_franchises (
            franchise_key TEXT PRIMARY KEY,
            franchise_name TEXT NOT NULL,
            collection_ids_json TEXT NOT NULL DEFAULT '[]',
            query_seed TEXT NOT NULL DEFAULT '',
            last_released_date TEXT DEFAULT '',
            total_released INTEGER DEFAULT 0,
            total_upcoming INTEGER DEFAULT 0,
            auto_track INTEGER DEFAULT 1,
            last_checked_at REAL DEFAULT 0,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS series_episode_titles (
            slug_key TEXT NOT NULL,
            season_code TEXT NOT NULL,
            ep_num INTEGER NOT NULL,
            ep_title TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (slug_key, season_code, ep_num)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS clicked_bot_buttons (
            bot_username TEXT NOT NULL,
            title_slug TEXT NOT NULL,
            btn_key TEXT NOT NULL,
            btn_text TEXT DEFAULT '',
            outcome TEXT DEFAULT 'clicked',
            clicked_at REAL NOT NULL,
            PRIMARY KEY (bot_username, title_slug, btn_key)
        )
    """)
    for k, cid in DEFAULT_CHANNELS.items():
        conn.execute("INSERT OR IGNORE INTO dynamic_channels (cat_key, channel_id, title) VALUES (?, ?, ?)", (k, cid, k.upper()))
        if k != "series_index" and cid:
            conn.execute("INSERT OR IGNORE INTO storage_channels (channel_id, channel_title, enabled) VALUES (?, ?, 1)", (int(cid), k.upper()))
    for r_ck, r_cid, r_title in conn.execute("SELECT cat_key, channel_id, title FROM dynamic_channels").fetchall():
        if r_ck != "series_index" and r_cid:
            conn.execute("INSERT OR IGNORE INTO storage_channels (channel_id, channel_title, enabled) VALUES (?, ?, 1)", (int(r_cid), r_title or r_ck.upper()))

    # Seed episodic bot playbooks & owner standing preferences (non-destructive)
    for pk, pv in [
        ("hislordship_movies_bot", "Ignore row 0 adult promo ad button. Search results say 'N titles · page X of Y'. Series entries appear as '<Title> · Series' without release year."),
        ("tv_series_index", "Normal user mode: open pinned Alphabetical Series Index Navigation -> jump to letter list -> extract MessageEntityTextUrl for the show -> open show channel -> click 'SEASON N' URL button -> handle 'Choose Options :' qualities one by one or episode burst."),
        ("file_store_bots", "After /start payload, bots like File Store / Paramount+ Store show 'Choose Options :' with URL quality buttons (480p x264, 720p x265, 1080p x264). Disney+ Store streams an entire burst of episodes after 'Loading Episodes...' — wait until quiet for 12s.")
    ]:
        conn.execute("INSERT OR IGNORE INTO bot_playbooks (peer_key, playbook_text) VALUES (?, ?)", (pk, pv))
    for ok, ov in [
        ("series_index_rule", "1 randomly balanced delivery bot per series; never show both backup bots; show available qualities ONLY inside the sending bots; Series Index cards ONLY for real series (never movies)."),
        ("series_download_rule", "When only a series title is mentioned, download ALL seasons & multi-quality options across sources; if a specific season is mentioned (e.g. season 1 only), download ONLY that season across available qualities."),
        ("amharic_dubbed_rule", "Use identical caption format to the original movie, changing ONLY Audio Track/Audio List to Amharic Dubbed (በትርጉም); publish poster + movie to amharic_dubbed channel; original Amharic films + posters go to amharic channel.")
    ]:
        conn.execute("INSERT OR IGNORE INTO owner_preferences (pref_key, pref_value) VALUES (?, ?)", (ok, ov))
    for r in conn.execute("SELECT api_key FROM extra_gemini_keys").fetchall():
        if r[0] and r[0] not in GEMINI_KEYS: GEMINI_KEYS.append(r[0])
    conn.commit(); conn.close()

def register_storage_channel(channel_id: int, channel_title: str = "", enabled: int = 1):
    if not channel_id: return
    conn = sqlite3.connect("storage_index.db")
    row = conn.execute("SELECT last_scanned_message_id, last_full_scan_at FROM storage_channels WHERE channel_id=?", (int(channel_id),)).fetchone()
    lsm, lfs = row if row else (0, 0.0)
    conn.execute(
        "INSERT OR REPLACE INTO storage_channels (channel_id, channel_title, enabled, last_scanned_message_id, last_full_scan_at) VALUES (?, ?, ?, ?, ?)",
        (int(channel_id), channel_title or str(channel_id), int(enabled), lsm, lfs)
    )
    conn.commit(); conn.close()
  
    if enabled:
        TRACKED_STORAGE_IDS.add(int(channel_id))
    else:
        TRACKED_STORAGE_IDS.discard(int(channel_id))
      
def unregister_storage_channel(channel_id: int):
    conn = sqlite3.connect(
        "storage_index.db",
        timeout=30.0
    )
    try:
        conn.execute(
            "UPDATE storage_channels SET enabled=0 WHERE channel_id=?",
            (int(channel_id),)
        )
        conn.commit()
    finally:
        conn.close()

    TRACKED_STORAGE_IDS.discard(int(channel_id))

def get_all_registered_storage_channels(include_disabled: bool = False) -> list:
    """Returns [(channel_id, title, enabled, last_scanned_message_id, last_full_scan_at), ...] from storage_channels + dynamic_channels."""
    ch_map = load_all_channels_from_db()
    ich = SERIES_INDEX_CHANNEL or ch_map.get("series_index", 0)
    conn = sqlite3.connect("storage_index.db")
    for k, cid in ch_map.items():
        if cid and cid != ich and cid != BANNER_CHANNEL_ID and k != "series_index":
            conn.execute("INSERT OR IGNORE INTO storage_channels (channel_id, channel_title, enabled) VALUES (?, ?, 1)", (int(cid), k.upper()))
    conn.commit()
    q = "SELECT channel_id, channel_title, enabled, last_scanned_message_id, last_full_scan_at FROM storage_channels"
    if not include_disabled:
        q += " WHERE enabled=1"
    rows = conn.execute(q + " ORDER BY channel_title ASC").fetchall()
    conn.close()
    return [
        r for r in rows
        if r[0] and r[0] != ich and r[0] != BANNER_CHANNEL_ID
        and not (MOVIES_ONLY and int(r[0]) in SERIES_CHANNEL_IDS)
    ]

def memory_upsert(scope: str, key: str, value: str) -> str:
    sc, k, v = (scope or "memory").lower(), (key or "note").strip().lower(), str(value or "").strip()
    conn = sqlite3.connect("storage_index.db")
    if sc == "playbook": conn.execute("INSERT OR REPLACE INTO bot_playbooks VALUES (?, ?, CURRENT_TIMESTAMP)", (k, v))
    elif sc == "preference": conn.execute("INSERT OR REPLACE INTO owner_preferences VALUES (?, ?, CURRENT_TIMESTAMP)", (k, v))
    elif sc == "rule": conn.execute("INSERT INTO behavior_rules (rule_text, category) VALUES (?, 'PERMANENT')", (v,))
    else: conn.execute("INSERT OR REPLACE INTO long_term_memory (category, mem_key, mem_value, updated_at) VALUES (?, ?, ?, CURRENT_TIMESTAMP)", (sc.upper(), k, v))
    conn.commit(); conn.close()
    return f"Saved [{sc}] {k}"

def load_approved_capabilities():
    """Dynamically loads approved custom skills from SQLite into LOADED_CAPABILITIES."""
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute("SELECT cap_name, python_code FROM custom_capabilities WHERE active=1").fetchall()
    conn.close()
    for name, code in rows:
        try:
            ns = {}
            exec(compile(code, f"<skill:{name}>", "exec"), {"re": re, "json": json, "asyncio": asyncio}, ns)
            LOADED_CAPABILITIES[name] = ns
        except Exception as e:
            print(f"⚠️ Failed loading skill {name}: {redact_secrets(e)}")

def get_configured_search_bots() -> list:
    own = {(b.get("username") or "").lower() for b in BOT_POOL if b.get("username")}
    if WEBSITE_BOT_USERNAME: own.add(WEBSITE_BOT_USERNAME.lower())
    conn = sqlite3.connect("storage_index.db")
    db_bots = [r[0] for r in conn.execute("SELECT bot_username FROM extra_search_bots").fetchall()]
    conn.close()
    seen, out = set(), []
    for raw_b in SOURCE_BOTS + BACKUP_BOTS + EXTRA_MOVIE_BOTS + db_bots:
        u = (raw_b or "").lstrip("@").strip()
        if u and u.lower() not in seen and u.lower() not in own:
            seen.add(u.lower()); out.append(u)
    return out

def add_search_bot_to_pool(bot_username: str) -> str:
    u = (bot_username or "").lstrip("@").strip()
    if not u: return "Invalid bot username."
    conn = sqlite3.connect("storage_index.db"); conn.execute("INSERT OR IGNORE INTO extra_search_bots VALUES (?)", (u,)); conn.commit(); conn.close()
    return f"✅ Added @{u} to Search Bot Pool."

def record_bot_outcome(bot_username: str, content_type: str = "any", success: bool = True, rate_limited: bool = False, blocked: bool = False):
    u = (bot_username or "").lstrip("@").strip().lower()
    if not u: return
    now = time.time(); conn = sqlite3.connect("storage_index.db")
    for k_ct in {(content_type or "any").lower(), "any"}:
        row = conn.execute("SELECT success_count, fail_count, cooldown_until, is_blocked FROM bot_health_stats WHERE bot_username=? AND content_type=?", (u, k_ct)).fetchone()
        sc, fc, cd, bl = row if row else (0, 0, 0.0, 0)
        if success: conn.execute("INSERT OR REPLACE INTO bot_health_stats VALUES (?, ?, ?, ?, ?, 0.0, 0.0, 0)", (u, k_ct, sc + 1, fc, now))
        else:
            ecd = 180 if rate_limited else (40 if fc >= 2 else 0)
            conn.execute("INSERT OR REPLACE INTO bot_health_stats VALUES (?, ?, ?, ?, 0.0, ?, ?, ?)", (u, k_ct, sc, fc + 1, now, max(cd or 0.0, now + ecd) if ecd else 0.0, 1 if blocked else bl))
    conn.commit(); conn.close()

def get_all_healthy_search_bots(content_type: str = "any", exclude_bots: set = None) -> list:
    """Returns every configured healthy search bot (excludes blocked or cooling-down bots; never falls back to dead bots)."""
    excl = {(b or "").lstrip("@").lower() for b in (exclude_bots or set())}
    pool = [b for b in get_configured_search_bots() if b.lower() not in excl]
    if not pool:
        return []
    now, ct = time.time(), (content_type or "any").lower()
    conn = sqlite3.connect("storage_index.db", timeout=30.0)
    scored = []
    for bu in pool:
        row = conn.execute(
            "SELECT success_count, fail_count, last_success, cooldown_until, is_blocked "
            "FROM bot_health_stats WHERE bot_username=? AND content_type=?",
            (bu.lower(), ct),
        ).fetchone()
        if row:
            sc, fc, ls, cd, bl = row
            if bl or (cd and cd > now):
                continue
            w = max(0.25, ((sc + 1.0) / (sc + fc + 2.0)) * (1.4 if (ls and now - ls < 3600) else 1.0))
        else:
            w = 1.0
        scored.append((w, bu))
    conn.close()
    scored.sort(key=lambda x: x[0], reverse=True)
    return [b for _, b in scored]

def select_eligible_search_bot(content_type: str = "any", exclude_bots: set = None) -> str:
    healthy = get_all_healthy_search_bots(content_type=content_type, exclude_bots=exclude_bots)
    if not healthy:
        return ""
    weights = [max(0.25, 1.0 - (idx * 0.1)) for idx in range(len(healthy))]
    return random.choices(healthy, weights=weights, k=1)[0]

def assign_bot_for_series(slug_key: str) -> dict:
    active = [
        b for b in BOT_POOL
        if b.get("username") and b["username"].lower() != (STORE_BOT_USERNAME or "").lower()
    ] or [b for b in BOT_POOL if b.get("username")]
    if not active:
        return None
    if len(active) == 1:
        return active[0]
    if SERIES_BOT_SELECTION_MODE == "random":
        return random.choice(active)
    amap = {b["username"].lower(): b for b in active}
    conn = sqlite3.connect("storage_index.db", timeout=30.0)
    row = conn.execute("SELECT bot_username FROM series_bot_assignments WHERE slug_key=?", (slug_key,)).fetchone()
    if row and row[0] and row[0].lower() in amap:
        conn.close()
        return amap[row[0].lower()]
    counts = {u: 0 for u in amap}
    for bu, cnt in conn.execute("SELECT lower(bot_username), COUNT(*) FROM series_bot_assignments GROUP BY lower(bot_username)").fetchall():
        if bu in counts:
            counts[bu] = cnt
    min_c = min(counts.values())
    chosen = random.choice([amap[u] for u, c in counts.items() if c <= min_c + 1])
    conn.execute("INSERT OR REPLACE INTO series_bot_assignments VALUES (?, ?, CURRENT_TIMESTAMP)", (slug_key, chosen["username"]))
    conn.commit()
    conn.close()
    return chosen

def register_delivery_cb_token(slug_key: str, season_code: str, variant_key: str, display_label: str, start_ep: int = 0, end_ep: int = 0) -> str:
    tok = hashlib.sha1(f"{slug_key}|{season_code.upper()}|{variant_key.upper()}|{start_ep}|{end_ep}".encode()).hexdigest()[:12]
    conn = sqlite3.connect("storage_index.db")
    conn.execute(
        "INSERT OR REPLACE INTO delivery_cb_tokens (token, slug_key, season_code, variant_key, display_label, start_ep, end_ep, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
        (tok, slug_key, season_code.upper(), variant_key.upper(), display_label, int(start_ep or 0), int(end_ep or 0))
    )
    conn.commit(); conn.close(); return tok

def lookup_delivery_cb_token(token: str):
    conn = sqlite3.connect("storage_index.db")
    row = conn.execute(
        "SELECT slug_key, season_code, variant_key, display_label, COALESCE(start_ep,0), COALESCE(end_ep,0) "
        "FROM delivery_cb_tokens WHERE token=?",
        (token,)
    ).fetchone()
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
                if STORE_BOT_USERNAME and STORE_BOT_TOKEN:
                    tok_map[STORE_BOT_USERNAME.lower()] = STORE_BOT_TOKEN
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
        except Exception as e: print(f"⚠️ Auto-delete error: {redact_secrets(e)}")
        await asyncio.sleep(10.0)

def safe_readonly_storage_query(sql_str: str) -> str:
    """Safe read-only SELECT executor for the AI agent."""
    q = (sql_str or "").strip()
    if not re.match(r"^(?:SELECT|WITH|PRAGMA\s+table_info)\b", q, re.I) or re.search(r"\b(DROP|DELETE|UPDATE|INSERT|ALTER|ATTACH|DETACH|VACUUM|REPLACE)\b", q, re.I):
        return "ERROR: Only read-only SELECT queries are permitted."
    try:
        conn = sqlite3.connect("storage_index.db")
        cur = conn.execute(q)
        cols = [d[0] for d in cur.description] if cur.description else []
        rows = cur.fetchmany(40)
        conn.close()
        return json.dumps({"columns": cols, "rows": rows}, default=str)
    except Exception as e:
        return f"SQL ERROR: {e}"

def save_agent_session(state: dict, key: str = "last_task"):
    conn = sqlite3.connect("storage_index.db"); conn.execute("INSERT OR REPLACE INTO agent_sessions VALUES (?, ?, CURRENT_TIMESTAMP)", (key, json.dumps(state))); conn.commit(); conn.close()

def load_agent_session(key: str = "last_task"):
    conn = sqlite3.connect("storage_index.db"); row = conn.execute("SELECT state_json FROM agent_sessions WHERE session_key=?", (key,)).fetchone(); conn.close()
    try: return json.loads(row[0]) if row else None
    except Exception: return None

def is_harvested(sk: str, mid: int) -> bool:
    conn = sqlite3.connect("storage_index.db"); row = conn.execute("SELECT 1 FROM harvested_messages WHERE source_key=? AND message_id=?", (str(sk), int(mid))).fetchone(); conn.close(); return bool(row)

def mark_harvested(sk: str, mid: int):
    conn = sqlite3.connect("storage_index.db"); conn.execute("INSERT OR IGNORE INTO harvested_messages VALUES (?, ?, CURRENT_TIMESTAMP)", (str(sk), int(mid))); conn.commit(); conn.close()

def is_msg_synced_to_web(cid: int, mid: int) -> bool:
    conn = sqlite3.connect("storage_index.db"); row = conn.execute("SELECT 1 FROM synced_to_web_bot WHERE channel_id=? AND message_id=?", (int(cid), int(mid))).fetchone(); conn.close(); return bool(row)

def mark_msg_synced_to_web(cid: int, mid: int):
    conn = sqlite3.connect("storage_index.db"); conn.execute("INSERT OR IGNORE INTO synced_to_web_bot VALUES (?, ?, CURRENT_TIMESTAMP)", (int(cid), int(mid))); conn.commit(); conn.close()

def reset_synced_to_web():
    conn = sqlite3.connect("storage_index.db"); conn.execute("DELETE FROM synced_to_web_bot"); conn.commit(); conn.close()

def log_audit_event(user_req: str, action_type: str, risk: str, status: str):
    conn = sqlite3.connect("storage_index.db"); conn.execute("INSERT INTO audit_logs (user_request, action_type, risk_level, status) VALUES (?, ?, ?, ?)", (redact_secrets(user_req)[:300], action_type, risk, status)); conn.commit(); conn.close()

def add_backup_gemini_key(new_key: str) -> int:
    for part in (new_key or "").split(","):
        k = part.strip()
        if len(k) >= 20 and k not in GEMINI_KEYS:
            GEMINI_KEYS.append(k)
            conn = sqlite3.connect("storage_index.db"); conn.execute("INSERT OR IGNORE INTO extra_gemini_keys VALUES (?)", (k,)); conn.commit(); conn.close()
    return len(GEMINI_KEYS)

def load_all_channels_from_db() -> dict:
    conn = sqlite3.connect("storage_index.db"); rows = conn.execute("SELECT cat_key, channel_id FROM dynamic_channels").fetchall(); conn.close()
    ch = dict(DEFAULT_CHANNELS)
    for k, cid in rows:
        if cid: ch[k] = int(cid)
    return ch

def count_unique_storage_channels() -> int: return len(set(load_all_channels_from_db().values()))

async def promote_all_bots_in_channel(channel_id: int):
    rights = ChatAdminRights(post_messages=True, edit_messages=True, delete_messages=True, invite_users=True, pin_messages=True)
    unames = [b.get("username") for b in BOT_POOL if b.get("username")]
    for extra_u in (WEBSITE_BOT_USERNAME, STORE_BOT_USERNAME):
        if extra_u and extra_u not in unames:
            unames.append(extra_u)
    for u in unames:
        try: await client(EditAdminRequest(channel=channel_id, user_id=u, admin_rights=rights, rank="Bot"))
        except Exception: pass


async def sync_created_channels_from_dialogs():
    """Discovers ALL Vault/Genre/Storage channels across unlimited dialogs (no 250-dialog cap) and registers them in dynamic_channels + storage_channels."""
    global SERIES_INDEX_CHANNEL
    t2k = {v.lower(): k for k, v in DETAILED_GENRE_TITLES.items()}
    known_ids = set(load_all_channels_from_db().values())
    conn = sqlite3.connect("storage_index.db")
    try:
        async for dlg in client.iter_dialogs(limit=None):
            if not dlg.is_channel: continue
            dt = (dlg.name or "").strip().lower()
            cid = int(dlg.id)
            if MOVIES_ONLY and (cid in SERIES_CHANNEL_IDS or "series" in dt):
                continue
            matched_ck = None
            for tt, ck in t2k.items():
                if dt == tt or tt in dt:
                    matched_ck = ck
                    conn.execute("INSERT OR REPLACE INTO dynamic_channels VALUES (?, ?, ?)", (ck, cid, dlg.name))
                    if ck == "series_index" and not SERIES_INDEX_CHANNEL: SERIES_INDEX_CHANNEL = cid
                    break
            if matched_ck and matched_ck != "series_index":
                conn.execute("INSERT OR IGNORE INTO storage_channels (channel_id, channel_title, enabled) VALUES (?, ?, 1)", (cid, dlg.name))
            elif cid in known_ids and cid != SERIES_INDEX_CHANNEL and cid != BANNER_CHANNEL_ID:
                conn.execute("INSERT OR IGNORE INTO storage_channels (channel_id, channel_title, enabled) VALUES (?, ?, 1)", (cid, dlg.name))
            elif ("vault •" in dt or "vault -" in dt or "thebackroom" in dt) and "index" not in dt and "poster" not in dt and cid != BANNER_CHANNEL_ID:
                if getattr(dlg.entity, "creator", False) or getattr(dlg.entity, "admin_rights", None):
                    conn.execute("INSERT OR IGNORE INTO storage_channels (channel_id, channel_title, enabled) VALUES (?, ?, 1)", (cid, dlg.name))
        conn.commit()
    except Exception: pass
    finally: conn.close()

async def resolve_dialog_or_channel(target_str: str):
    t = (target_str or "").strip()
    if not t: return []
    t_low = t.lstrip("@").lower()
    ch_map = load_all_channels_from_db()
    if t_low in ch_map: return [(t_low, ch_map[t_low], DETAILED_GENRE_TITLES.get(t_low, t_low.upper()))]
    if re.fullmatch(r"-100\d{6,}", t):
        try:
            ent = await client.get_entity(int(t))
            return [(getattr(ent, "username", t), int(t), getattr(ent, "title", None) or t)]
        except Exception:
            pass
    matches = []
    async for dlg in client.iter_dialogs(limit=None):
        name = (dlg.name or "").strip()
        uname = (getattr(dlg.entity, "username", "") or "").lower()
        if t_low == str(dlg.id) or (uname and t_low == uname) or t_low in name.lower():
            matches.append((uname or name, int(dlg.id), name))
    if not matches and re.fullmatch(r"@?[A-Za-z0-9_]{4,}", t):
        try:
            ent = await client.get_entity(t.lstrip("@"))
            cid = int(f"-100{ent.id}") if getattr(ent, "broadcast", False) or getattr(ent, "megagroup", False) else int(ent.id)
            matches.append((getattr(ent, "username", t.lstrip("@")), cid, getattr(ent, "title", None) or getattr(ent, "first_name", t)))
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
        if cat_key != "series_index":
            conn.execute("INSERT OR IGNORE INTO storage_channels (channel_id, channel_title, enabled) VALUES (?, ?, 1)", (cid, ch_title))
        conn.commit(); conn.close()
        return cid
    except Exception: return DEFAULT_CHANNELS["amharic" if cat_key == "amharic_dubbed" else "other"]

def get_stored_file_record(clean_title: str, ep_tag: str, variant_or_res: str = "ANY"):
    tk, ek, vk = normalize_title_key(clean_title), ep_tag.upper().strip(), (variant_or_res or "ANY").upper().strip()
    conn = sqlite3.connect("storage_index.db")
    if vk == "ANY": row = conn.execute("SELECT channel_id, message_id, audio_tier FROM indexed_files_v4 WHERE clean_title=? AND ep_tag=?", (tk, ek)).fetchone()
    elif "_" in vk: row = conn.execute("SELECT channel_id, message_id, audio_tier FROM indexed_files_v4 WHERE clean_title=? AND ep_tag=? AND variant_key=?", (tk, ek, vk)).fetchone()
    else: row = conn.execute("SELECT channel_id, message_id, audio_tier FROM indexed_files_v4 WHERE clean_title=? AND ep_tag=? AND res_tag=?", (tk, ek, vk)).fetchone()
    conn.close(); return row

def is_already_in_any_channel(clean_title: str, ep_tag: str, variant_or_res: str = "ANY", min_audio_tier: int = 1) -> bool:
    row = get_stored_file_record(clean_title, ep_tag, variant_or_res)
    if row and (row[2] or 1) >= min_audio_tier:
        return True
    tk, ek, vk = normalize_title_key(clean_title), ep_tag.upper().strip(), (variant_or_res or "ANY").upper().strip()
    conn = sqlite3.connect("storage_index.db")
    try:
        if vk == "ANY":
            mr = conn.execute("SELECT audio_tier FROM media_mirror WHERE clean_title=? AND ep_tag=? LIMIT 1", (tk, ek)).fetchone()
        elif "_" in vk:
            mr = conn.execute("SELECT audio_tier FROM media_mirror WHERE clean_title=? AND ep_tag=? AND variant_key=? LIMIT 1", (tk, ek, vk)).fetchone()
        else:
            mr = conn.execute("SELECT audio_tier FROM media_mirror WHERE clean_title=? AND ep_tag=? AND res_tag=? LIMIT 1", (tk, ek, vk)).fetchone()
    except Exception:
        mr = None
    conn.close()
    return bool(mr and (mr[0] or 1) >= min_audio_tier)

def record_indexed_file(channel_id: int, message_id: int, clean_title: str, ep_tag: str, res_tag: str, variant_key: str, audio_tier: int, file_name: str):
    nt = normalize_title_key(clean_title)
    if nt == "unknown": return
    rc, vc = (res_tag or "STD").upper().strip(), (variant_key or res_tag or "STD").upper().strip()
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT OR REPLACE INTO indexed_files_v4 (channel_id, message_id, clean_title, slug_key, ep_tag, res_tag, variant_key, audio_tier, file_name) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (channel_id, message_id or 0, nt, make_slug_key(nt), ep_tag.upper().strip(), rc, vc, int(audio_tier or 1), file_name))
    conn.commit(); conn.close()

def get_existing_resolutions(clean_title: str, ep_tag: str = "MOVIE") -> set:
    conn = sqlite3.connect("storage_index.db"); rows = conn.execute("SELECT DISTINCT res_tag FROM indexed_files_v4 WHERE clean_title=? AND ep_tag=?", (normalize_title_key(clean_title), ep_tag.upper().strip())).fetchall(); conn.close()
    return {r[0].upper() for r in rows if r[0]}

def get_indexed_seasons_and_eps(clean_title: str) -> dict:
    nt = normalize_title_key(clean_title)
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute("SELECT DISTINCT ep_tag FROM indexed_files_v4 WHERE clean_title=? AND message_id > 0", (nt,)).fetchall()
    try:
        rows += conn.execute("SELECT DISTINCT ep_tag FROM media_mirror WHERE clean_title=? AND msg_id > 0", (nt,)).fetchall()
    except Exception:
        pass
    conn.close()
    out = {}
    for (tag,) in rows:
        m = re.match(r"^S(\d{2})E(\d{2,4})$", (tag or "").upper())
        if m: out.setdefault(int(m.group(1)), set()).add(int(m.group(2)))
    return {k: sorted(list(v)) for k, v in sorted(out.items())}

def canonical_quality_bucket(variant_key: str, res_tag: str = "") -> tuple:
    raw = f"{variant_key or ''} {res_tag or ''}".upper()
    res = extract_resolution_tag(raw, "")
    codec = "x265" if any(k in raw for k in ("X265", "HEVC", "H265")) else ("x264" if any(k in raw for k in ("X264", "H264", "AVC")) else ("AV1" if "AV1" in raw else ""))
    if res:
        res_lbl = "4K 2160p" if res == "2160P" else res.lower()
        b_key = f"{res}_{codec.upper()}" if codec else res
        b_lbl = f"{res_lbl} {codec}".strip()
        codec_order = 0 if codec == "x265" else (1 if codec == "x264" else 2)
        rank = RESOLUTION_RANK.get(res, 0) * 10 + codec_order
        return b_key, b_lbl, rank
    return "STANDARD", "Standard", 999


LONG_SEASON_EP_THRESHOLD = 35
MAX_EPS_PER_ARC = 40
ARCS_PER_PAGE = 8

def episode_num_from_tag(ep_tag: str) -> int:
    m = re.match(r"^S\d{2}E(\d{1,4})$", (ep_tag or "").upper().strip())
    return int(m.group(1)) if m else 0

def _hydrate_slug_from_mirror(slug_key: str, season_prefix: str = ""):
    """Self-heals indexed_files_v4 from media_mirror & title aliases so tapping a Season button never falsely returns 0 files."""
    if not slug_key:
        return
    conn = sqlite3.connect("storage_index.db")
    try:
        q = "SELECT 1 FROM indexed_files_v4 WHERE slug_key=? AND message_id > 0"
        params = [slug_key]
        if season_prefix:
            q += " AND ep_tag LIKE ?"
            params.append(f"{season_prefix.upper()}%")
        if conn.execute(q + " LIMIT 1", params).fetchone():
            return

        cand_titles = set()
        for (ct, pub) in conn.execute(
            "SELECT clean_title, public_title FROM series_index_cards WHERE slug_key=?", (slug_key,)
        ).fetchall():
            for t in (ct, pub):
                nt = normalize_title_key(t or "")
                if nt and nt != "unknown":
                    cand_titles.add(nt)
                    no_the = re.sub(r"^the\s+", "", nt).strip()
                    if no_the and no_the != "unknown":
                        cand_titles.add(no_the)

        for (ct,) in conn.execute(
            "SELECT DISTINCT clean_title FROM media_mirror WHERE msg_id > 0 AND ep_tag LIKE 'S%E%'"
        ).fetchall():
            if not ct or ct == "unknown":
                continue
            nt_no_the = re.sub(r"^the\s+", "", ct).strip()
            if make_slug_key(ct) == slug_key or (nt_no_the and make_slug_key(nt_no_the) == slug_key):
                cand_titles.add(ct)

        if not cand_titles:
            return

        alias_list = sorted(cand_titles)
        ph = ",".join("?" for _ in alias_list)
        conn.execute(
            f"UPDATE indexed_files_v4 SET slug_key=? WHERE clean_title IN ({ph}) AND message_id > 0",
            [slug_key, *alias_list]
        )
        mm_rows = conn.execute(
            f"SELECT channel_id, msg_id, clean_title, ep_tag, res_tag, variant_key, audio_tier, raw_filename "
            f"FROM media_mirror WHERE msg_id > 0 AND ep_tag LIKE 'S%E%' AND clean_title IN ({ph})",
            alias_list
        ).fetchall()
        if mm_rows:
            conn.executemany(
                "INSERT OR IGNORE INTO indexed_files_v4 "
                "(channel_id, message_id, clean_title, slug_key, ep_tag, res_tag, variant_key, audio_tier, file_name) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        r[0], r[1], r[2], slug_key,
                        (r[3] or "S01E01").upper(), (r[4] or "STD").upper(),
                        (r[5] or r[4] or "STD").upper(), int(r[6] or 1), r[7] or r[2]
                    )
                    for r in mm_rows
                ]
            )
        conn.commit()
    finally:
        conn.close()


def get_season_episode_numbers(slug_key: str, season_prefix: str) -> list:
    _hydrate_slug_from_mirror(slug_key, season_prefix)
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute(
        "SELECT DISTINCT ep_tag FROM indexed_files_v4 "
        "WHERE slug_key=? AND ep_tag LIKE ? AND message_id > 0",
        (slug_key, f"{season_prefix.upper()}%")
    ).fetchall()
    conn.close()
    return sorted({episode_num_from_tag(r[0]) for r in rows if episode_num_from_tag(r[0]) > 0})

def _split_oversized_arcs(arcs: list, max_span: int = MAX_EPS_PER_ARC) -> list:
    out = []
    for a in arcs:
        s, e = int(a["start_ep"]), int(a["end_ep"])
        lbl = str(a["label"]).strip()
        is_f = bool(a.get("is_filler"))
        if is_f and not lbl.upper().startswith("FILLER:"):
            lbl = f"FILLER: {lbl}"
        if (e - s + 1) <= max_span:
            out.append({"label": lbl, "start_ep": s, "end_ep": e, "is_filler": is_f})
        else:
            part, cur = 1, s
            while cur <= e:
                nxt = min(e, cur + max_span - 1)
                out.append({"label": f"{lbl} (Pt {part})", "start_ep": cur, "end_ep": nxt, "is_filler": is_f})
                cur = nxt + 1
                part += 1
    return out


def _chunk_fallback_arcs(min_ep: int, max_ep: int, step: int = 25) -> list:
    arcs, cur = [], min_ep
    while cur <= max_ep:
        end = min(max_ep, cur + step - 1)
        arcs.append({"label": "Episodes", "start_ep": cur, "end_ep": end, "is_filler": False})
        cur = end + 1
    return arcs


async def _fetch_jikan_filler_eps(title: str, max_pages: int = 12) -> set:
    fillers = set()
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"https://api.jikan.moe/v4/anime?q={quote_plus(title)}&limit=1", timeout=8
            ) as r:
                if r.status != 200:
                    return fillers
                data = (await r.json()).get("data") or []
                mal_id = data[0].get("mal_id") if data else None
            if not mal_id:
                return fillers
            for page in range(1, max_pages + 1):
                async with session.get(
                    f"https://api.jikan.moe/v4/anime/{mal_id}/episodes?page={page}", timeout=8
                ) as er:
                    if er.status != 200:
                        break
                    jd = await er.json()
                    for ep in (jd.get("data") or []):
                        if (ep.get("filler") or ep.get("recap")) and str(ep.get("mal_id") or "").isdigit():
                            fillers.add(int(ep["mal_id"]))
                    if not (jd.get("pagination") or {}).get("has_next_page"):
                        break
                await asyncio.sleep(0.4)
    except Exception:
        pass
    return fillers


GENERIC_ARC_SKIP_RE = re.compile(r"^(?:episodes?|season\s*\d+|part\s*\d+|batch\s*\d+|s\d+|unknown)$", re.I)

async def _fetch_tmdb_official_story_arcs(tmdb_id: int, season_num: int) -> list:
    """Fetches official TMDB TV Episode Groups (/tv/{id}/episode_groups) for legit Story Arcs / Sagas."""
    if not tmdb_id or not TMDB_API_KEY:
        return []
    async with aiohttp.ClientSession() as session:
        eg_list = await _tmdb_api_get_json(session, f"/tv/{int(tmdb_id)}/episode_groups")
        groups = (eg_list or {}).get("results") or []
        if not groups:
            return []
        # Prefer Story Arc / Saga / Chapters groups over plain "Seasons" or "DVD Order"
        def _grp_score(g):
            name = (g.get("name") or "").lower()
            gtype = int(g.get("type") or 0)
            sc = 0
            if any(k in name for k in ("arc", "saga", "chapter", "story")):
                sc += 100
            if gtype in (6, 7):  # Type 6 = TV / Story groupings on TMDB
                sc += 25
            if any(k in name for k in ("dvd", "blu-ray", "production", "absolute")):
                sc -= 40
            return sc

        groups.sort(key=_grp_score, reverse=True)
        for g in groups[:2]:
            if _grp_score(g) < 20:
                continue
            gid = g.get("id")
            if not gid:
                continue
            det = await _tmdb_api_get_json(session, f"/tv/episode_group/{gid}")
            sub_groups = (det or {}).get("groups") or []
            arcs = []
            for sg in sub_groups:
                sg_name = (sg.get("name") or "").strip()
                if not sg_name or GENERIC_ARC_SKIP_RE.fullmatch(sg_name):
                    continue
                eps_in_s = [
                    int(ep["episode_number"])
                    for ep in (sg.get("episodes") or [])
                    if int(ep.get("season_number") or 0) == int(season_num)
                    and str(ep.get("episode_number") or "").isdigit()
                ]
                if not eps_in_s:
                    continue
                is_f = bool(re.search(r"\bfiller\b", sg_name, re.I))
                arcs.append({
                    "label": sg_name[:42],
                    "start_ep": min(eps_in_s),
                    "end_ep": max(eps_in_s),
                    "is_filler": is_f,
                })
            if len(arcs) >= 2:
                arcs.sort(key=lambda x: x["start_ep"])
                return arcs
    return []

ARC_RESOLVE_TRIED = set()  # (slug, season_code) already attempted this boot

async def get_or_build_season_arcs(
    slug_key: str,
    season_code: str,
    title: str,
    available_eps: list,
    force_rebuild: bool = False,
    meta_override: dict = None,
    is_anime_hint: bool = False,
) -> list:
    """
    3-Tier Legit Story Arc Builder (Anime & Longer TV Series):
    1. Official TMDB Episode Groups (/tv/{id}/episode_groups)
    2. Jikan v4 filler hints + Gemini verified chronological arc mapping (exact season)
    3. Safe fallback chunks (never blocks future real-arc rebuilds)
    """
    sc = (season_code or "S01").upper()
    s_num = int(sc[1:]) if len(sc) >= 2 and sc[1:].isdigit() else 1
    if not available_eps:
        return []
    min_ep, max_ep = min(available_eps), max(available_eps)
    avail_set = set(available_eps)

    conn = sqlite3.connect("storage_index.db", timeout=30.0)
    cached = [] if force_rebuild else conn.execute(
        "SELECT arc_idx, label, start_ep, end_ep, is_filler FROM series_episode_arcs "
        "WHERE slug_key=? AND season_code=? ORDER BY arc_idx ASC",
        (slug_key, sc),
    ).fetchall()
    conn.close()

    has_real_cached = any(not GENERIC_ARC_SKIP_RE.fullmatch(str(r[1] or "").strip()) for r in cached)
    if cached and has_real_cached and cached[-1][3] >= max_ep:
        arcs = [
            {"arc_idx": r[0], "label": r[1], "start_ep": r[2], "end_ep": r[3], "is_filler": bool(r[4])}
            for r in cached
        ]
    else:
        meta = meta_override or await fetch_meta(title, force_type="series")
        pub_t = meta.get("public_title") or title
        is_anime = bool(is_anime_hint or detect_category(pub_t, "", meta) == "anime")
        raw_arcs = []

        # Tier 1: Official TMDB Story Arc Episode Groups
        if meta.get("tmdb_id"):
            raw_arcs = await _fetch_tmdb_official_story_arcs(meta["tmdb_id"], s_num)

        # Tier 2: Verified Anime / Long-Series Story Arcs via Gemini (+ Jikan fillers capped at 3 pages for speed)
        if not raw_arcs and GEMINI_KEYS and (is_anime or max_ep >= 16):
            filler_hint = []
            if is_anime:
                filler_eps = await _fetch_jikan_filler_eps(pub_t, max_pages=3)
                filler_hint = sorted(ep for ep in filler_eps if 1 <= ep <= max_ep)[:120]
            kind_str = "anime" if is_anime else "TV series"
            prompt = (
                f'Give the official, real chronological story arcs ONLY for {kind_str} "{pub_t}" '
                f'Season {s_num} (episodes 1 to {max_ep}). '
                f'Use the exact well-known arc names for Season {s_num} of this exact series. '
                f'If this season has no recognized story arcs, return []. '
                f'No overlaps, concise names (max 34 chars), prefix pure filler arcs with "FILLER: ". '
                + (f'Known MAL filler episodes: {filler_hint}. ' if filler_hint else '')
                + 'Return JSON array ONLY: [{"label":"Arc Name","start_ep":1,"end_ep":12,"is_filler":false}]'
            )
            ai_arcs = await ask_gemini_json(prompt, cache_key=None if force_rebuild else f"legitarcs2:{slug_key}:{sc}:{max_ep}")
            if isinstance(ai_arcs, list):
                valid = [
                    a for a in ai_arcs
                    if isinstance(a, dict)
                    and a.get("label")
                    and not GENERIC_ARC_SKIP_RE.fullmatch(str(a["label"]).strip())
                    and str(a.get("start_ep", "")).isdigit()
                    and str(a.get("end_ep", "")).isdigit()
                    and 1 <= int(a["start_ep"]) <= int(a["end_ep"]) <= 3000
                ]
                if valid:
                    valid.sort(key=lambda x: int(x["start_ep"]))
                    raw_arcs = _split_oversized_arcs(valid)

        if not raw_arcs:
            raw_arcs = _chunk_fallback_arcs(min_ep, max_ep, step=25)

        conn = sqlite3.connect("storage_index.db", timeout=30.0)
        conn.execute("DELETE FROM series_episode_arcs WHERE slug_key=? AND season_code=?", (slug_key, sc))
        arcs = []
        for idx, a in enumerate(raw_arcs, 1):
            conn.execute(
                "INSERT INTO series_episode_arcs (slug_key, season_code, arc_idx, label, start_ep, end_ep, is_filler) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (slug_key, sc, idx, a["label"], a["start_ep"], a["end_ep"], int(a.get("is_filler", False))),
            )
            arcs.append({"arc_idx": idx, **a})
        conn.commit()
        conn.close()

    return [a for a in arcs if any(ep in avail_set for ep in range(a["start_ep"], a["end_ep"] + 1))]

def lookup_episode_arc_label(slug_key: str, season_code: str, ep_num: int, arcs_cache: list = None) -> str:
    if not ep_num or ep_num <= 0:
        return ""
    arcs = arcs_cache
    if arcs is None:
        conn = sqlite3.connect("storage_index.db", timeout=30.0)
        rows = conn.execute(
            "SELECT label, start_ep, end_ep FROM series_episode_arcs "
            "WHERE slug_key=? AND season_code=? ORDER BY arc_idx ASC",
            (slug_key, (season_code or "S01").upper()),
        ).fetchall()
        conn.close()
        arcs = [{"label": r[0], "start_ep": r[1], "end_ep": r[2]} for r in rows]
    for a in arcs:
        if int(a["start_ep"]) <= ep_num <= int(a["end_ep"]):
            lbl = str(a["label"] or "").strip()
            if lbl and not GENERIC_ARC_SKIP_RE.fullmatch(lbl):
                clean_l = re.sub(r"\s*\(Pt\s*\d+\)$", "", lbl).strip()
                if not re.search(r"\b(?:arc|saga|chapter|filler)\b", clean_l, re.I):
                    clean_l = f"{clean_l} Arc"
                return clean_l
    return ""

async def resolve_legit_arc_for_episode(pub_title: str, ep_tag: str, meta: dict = None, is_anime_hint: bool = False) -> str:
    """Auto-resolves and caches the legit story arc title for anime and longer TV series."""
    m = re.match(r"^(S\d{2})E(\d{1,4})$", (ep_tag or "").upper().strip())
    if not m or not pub_title:
        return ""
    sc, ep_num = m.group(1), int(m.group(2))
    slug = make_slug_key(normalize_title_key(pub_title))

    cached_lbl = lookup_episode_arc_label(slug, sc, ep_num)
    if cached_lbl:
        return cached_lbl

    if (slug, sc) in ARC_RESOLVE_TRIED:
        return ""
    ARC_RESOLVE_TRIED.add((slug, sc))

    meta = meta or await fetch_meta(pub_title, force_type="series")
    is_anime = bool(is_anime_hint or detect_category(pub_title, "", meta) == "anime")

    cat = await fetch_official_catalog(pub_title)
    s_num = int(sc[1:]) if sc[1:].isdigit() else 1
    off_eps = (cat.get("seasons") or {}).get(s_num) or []
    max_ep = max(ep_num, max(off_eps) if off_eps else (76 if is_anime else ep_num))
    total_series_eps = sum(len(v) for v in (cat.get("seasons") or {}).values())

    if not is_anime and max_ep < 16 and total_series_eps < 30:
        return ""

    arcs = await get_or_build_season_arcs(
        slug, sc, pub_title, list(range(1, max_ep + 1)),
        force_rebuild=False, meta_override=meta, is_anime_hint=is_anime,
    )
    return lookup_episode_arc_label(slug, sc, ep_num, arcs_cache=arcs)

EP_TITLE_FETCHED = set()  # (slug, season_code, page_bucket) fetched this boot
GENERIC_EP_TITLE_RE = re.compile(r"^(?:episode\s*0*\d+|ep\.?\s*0*\d+|tba|tbd|untitled|part\s*\d+|\d+)$", re.I)

def lookup_episode_title(slug_key: str, season_code: str, ep_num: int) -> str:
    if not slug_key or not ep_num or ep_num <= 0:
        return ""
    conn = sqlite3.connect("storage_index.db", timeout=30.0)
    row = conn.execute(
        "SELECT ep_title FROM series_episode_titles WHERE slug_key=? AND season_code=? AND ep_num=?",
        (slug_key, (season_code or "S01").upper(), int(ep_num)),
    ).fetchone()
    conn.close()
    val = (row[0] if row else "").strip()
    return "" if (not val or GENERIC_EP_TITLE_RE.fullmatch(val)) else val

async def ensure_season_episode_titles(
    slug_key: str,
    season_code: str,
    pub_title: str,
    ep_num: int = 1,
    meta: dict = None,
    is_anime_hint: bool = False,
    force_refresh: bool = False,
) -> int:
    """Fetches official episode titles for the entire season (1 TMDB call, or exact Jikan 100-ep page) and caches them in SQLite."""
    sc = (season_code or "S01").upper()
    s_num = int(sc[1:]) if len(sc) >= 2 and sc[1:].isdigit() else 1
    page_bucket = max(1, ((max(1, int(ep_num)) - 1) // 100) + 1)

    if not force_refresh and (slug_key, sc, page_bucket) in EP_TITLE_FETCHED:
        return 0
    EP_TITLE_FETCHED.add((slug_key, sc, page_bucket))

    meta = meta or await fetch_meta(pub_title, force_type="series")
    clean_pub = meta.get("public_title") or pub_title
    is_anime = bool(is_anime_hint or detect_category(clean_pub, "", meta) == "anime")
    fetched = {}

    async with aiohttp.ClientSession() as session:
        # 1. Primary: Official TMDB Season Episode List (returns all episodes in 1 call)
        if meta.get("tmdb_id"):
            sd = await _tmdb_api_get_json(session, f"/tv/{int(meta['tmdb_id'])}/season/{s_num}?language=en-US")
            for ep in ((sd or {}).get("episodes") or []):
                en = ep.get("episode_number")
                nm = (ep.get("name") or "").strip()
                if str(en or "").isdigit() and nm and not GENERIC_EP_TITLE_RE.fullmatch(nm):
                    fetched[int(en)] = nm[:110]

        # 2. Anime fallback (or if TMDB lacked this episode number, e.g., absolute-numbered long anime)
        if is_anime and (not fetched or int(ep_num) not in fetched):
            try:
                async with session.get(
                    f"https://api.jikan.moe/v4/anime?q={quote_plus(clean_pub)}&limit=3&sfw=true",
                    timeout=7,
                ) as sr:
                    if sr.status == 200:
                        hits = (await sr.json()).get("data") or []
                        mal_id = hits[0].get("mal_id") if hits else None
                        if mal_id:
                            async with session.get(
                                f"https://api.jikan.moe/v4/anime/{mal_id}/episodes?page={page_bucket}",
                                timeout=8,
                            ) as er:
                                if er.status == 200:
                                    for ep in ((await er.json()).get("data") or []):
                                        en = ep.get("mal_id")
                                        nm = (ep.get("title") or ep.get("title_romanji") or "").strip()
                                        if str(en or "").isdigit() and nm and not GENERIC_EP_TITLE_RE.fullmatch(nm):
                                            fetched.setdefault(int(en), nm[:110])
            except Exception:
                pass

    if not fetched:
        return 0

    conn = sqlite3.connect("storage_index.db", timeout=30.0)
    conn.executemany(
        "INSERT OR REPLACE INTO series_episode_titles (slug_key, season_code, ep_num, ep_title, updated_at) "
        "VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)",
        [(slug_key, sc, en, nm) for en, nm in fetched.items()],
    )
    conn.commit()
    conn.close()
    return len(fetched)

async def resolve_episode_title(pub_title: str, ep_tag: str, meta: dict = None, is_anime_hint: bool = False) -> str:
    m = re.match(r"^(S\d{2})E(\d{1,4})$", (ep_tag or "").upper().strip())
    if not m or not pub_title:
        return ""
    sc, ep_num = m.group(1), int(m.group(2))
    slug = make_slug_key(normalize_title_key(pub_title))

    cached = lookup_episode_title(slug, sc, ep_num)
    if cached:
        return cached
    await ensure_season_episode_titles(slug, sc, pub_title, ep_num=ep_num, meta=meta, is_anime_hint=is_anime_hint)
    return lookup_episode_title(slug, sc, ep_num)

ALL_SEASONS_TITLES_LOADED = set()  # slug_key already synced across all seasons this boot

async def ensure_all_series_episode_titles(
    main_series_title: str,
    meta: dict = None,
    default_season: str = "S01",
    ep_num_hint: int = 1,
    is_anime_hint: bool = False,
) -> list:
    """Loads & caches official episode titles for every season of the main series so files with standalone episode names match accurately."""
    if not main_series_title:
        return []
    slug = make_slug_key(normalize_title_key(main_series_title))
    if slug not in ALL_SEASONS_TITLES_LOADED:
        ALL_SEASONS_TITLES_LOADED.add(slug)
        cat = await fetch_official_catalog(main_series_title)
        season_nums = sorted(s for s in (cat.get("seasons") or {}).keys() if 1 <= int(s) <= 15)
        def_s_num = int(default_season[1:]) if (default_season and len(default_season) >= 2 and default_season[1:].isdigit()) else 1
        if def_s_num not in season_nums:
            season_nums.insert(0, def_s_num)
        for s_n in season_nums[:12]:
            sc_i = f"S{int(s_n):02d}"
            await ensure_season_episode_titles(
                slug, sc_i, main_series_title,
                ep_num=max(1, int(ep_num_hint or 1)),
                meta=meta, is_anime_hint=is_anime_hint,
            )

    conn = sqlite3.connect("storage_index.db", timeout=30.0)
    rows = conn.execute(
        "SELECT season_code, ep_num, ep_title FROM series_episode_titles WHERE slug_key=? ORDER BY season_code ASC, ep_num ASC",
        (slug,),
    ).fetchall()
    conn.close()
    return rows

def _extract_filename_series_prefix(raw_fn: str) -> str:
    """Extracts the explicit series title before SxxExx or ' - 01' (returns '' for '18 - Ep Title.mkv')."""
    s = re.sub(r"\.(?:mkv|mp4|avi|mov|wmv|flv|webm|m4v)$", "", str(raw_fn or "").strip(), flags=re.I).strip()
    s = re.sub(r"@[A-Za-z0-9_]+", " ", CHANNEL_PREFIX_RE.sub("", s)).strip()
    if not s:
        return ""
    m_se = STRICT_SERIES_RE.search(s)
    if m_se:
        pref = re.sub(r"[._]+", " ", s[:m_se.start()]).strip(" -–—:·•|([")
        pref = RELEASE_CUT_RE.sub("", pref).strip(" -–—:·•|([")
        return pref if len(pref) >= 2 else ""
    if re.match(r"^\s*0*\d{1,4}\s*[\.\-–—:]\s+", s):
        return ""
    m_dash = re.search(r"[._\s]+[\-–—][._\s]+0*\d{1,4}(?:v\d)?(?:[._\s\[]|$)", s, re.I)
    if m_dash and m_dash.start() >= 2:
        pref = re.sub(r"[._]+", " ", s[:m_dash.start()]).strip(" -–—:·•|([")
        pref = RELEASE_CUT_RE.sub("", pref).strip(" -–—:·•|([")
        return pref if len(pref) >= 2 else ""
    return ""

def _extract_file_ep_num_and_title(raw_fn: str, raw_caption: str = "", main_series_title: str = "") -> tuple:
    """Extracts (ep_num_hint, clean_ep_title_hint) from files like '18 - Forest of Giant Trees.mkv' or '1899. S01 E01.mkv'."""
    s = re.sub(r"\.(?:mkv|mp4|avi|mov|wmv|flv|webm|m4v)$", "", str(raw_fn or "").strip(), flags=re.I).strip()
    s = CHANNEL_PREFIX_RE.sub("", s).strip()
    ep_num_hint = None
    title_hint = extract_exact_episode_title(raw_fn, main_series_title)

    m_se = STRICT_SERIES_RE.search(f"{raw_fn}\n{raw_caption or ''}")
    if m_se:
        ep_num_hint = int(m_se.group(2) or m_se.group(4) or m_se.group(6) or m_se.group(8))
    else:
        m_ep_only = re.search(r"(?<![A-Za-z0-9])(?:(?:Episode|Ep\.?)[\s._\-]*0*(\d{1,4})|E0*(\d{1,4}))(?![A-Za-z0-9])", f"{raw_fn}\n{raw_caption or ''}", re.I)
        if m_ep_only:
            n_ep = int(m_ep_only.group(1) or m_ep_only.group(2))
            if 1 <= n_ep <= 2500 and not (1800 <= n_ep <= 2039):
                ep_num_hint = n_ep
        m_lead = None if ep_num_hint is not None else re.match(r"^\s*0*(\d{1,4})\s*(?:\.\s+|\s*[\-–—:]\s+)(.+)$", s)
        if m_lead:
            n = int(m_lead.group(1))
            rest = m_lead.group(2).strip()
            if 1 <= n <= 2500 and not (1800 <= n <= 2039) and not re.match(r"^(?:S\d{1,2}\b|Season\b)", rest, re.I):
                ep_num_hint = n
                if not title_hint:
                    title_hint = rest
    if not title_hint and not m_se:
        cleaned = RELEASE_CUT_RE.sub("", re.sub(r"[._]+", " ", s)).strip(" -–—:·•|")
        if cleaned and normalize_title_key(cleaned) != normalize_title_key(main_series_title):
            title_hint = cleaned
    return ep_num_hint, (title_hint or "").strip()

async def match_episode_against_main_series(
    main_series_title: str,
    raw_fn: str,
    raw_caption: str = "",
    cur_season: str = "S01",
    meta: dict = None,
    duration_seconds: int = 0,
    force_movie: bool = False,
    is_anime_hint: bool = False,
) -> dict:
    """
    Matches ANY file against its verified series across all seasons, honoring explicit filename titles
    when the source index uses an alternate title (e.g. 199 Ai -> Love Endures) or mislinks another show
    (e.g. Animal.Kingdom.S06E06 inside an Animal Control link).
    """
    # Never convert a real feature film (>= 75 min) into a TV episode
    if duration_seconds and duration_seconds >= 4500:
        return {"matched": False}
    if not main_series_title:
        return {"matched": False}

    series_meta = meta if (meta and meta.get("is_series")) else await fetch_meta(main_series_title, force_type="series")
    pub_series = (series_meta or {}).get("public_title") or main_series_title
    is_an = bool(is_anime_hint or detect_category(pub_series, "", series_meta) == "anime")
    def_sc = cur_season.upper() if (cur_season and re.fullmatch(r"S\d{2}", cur_season.upper())) else "S01"

    fn_prefix = _extract_filename_series_prefix(raw_fn)
    is_arc_or_part_prefix = bool(
        fn_prefix and re.search(
            r"\b(?:arc|saga|cour|part|chapter|volume|vol|book|act|season|specials?|ova|oav|recap|filler|final\s+season)\b",
            fn_prefix, re.I
        )
    )
    parent_tid = (series_meta or {}).get("tmdb_id")
    if fn_prefix and not is_arc_or_part_prefix:
        known_variants = build_alt_title_variants(pub_series, raw_query=main_series_title, meta=series_meta)
        if score_title_match_any(fn_prefix, known_variants, expected_media_type="series") < 65.0:
            fn_meta = await fetch_meta(fn_prefix, target_year=extract_year_from_text(fn_prefix), force_type="series")
            fn_pub = (fn_meta or {}).get("public_title") or ""
            fn_variants = build_alt_title_variants(fn_pub, meta=fn_meta) if fn_pub else []
            fn_tid = (fn_meta or {}).get("tmdb_id")
            same_tmdb = bool(fn_tid and parent_tid and int(fn_tid) == int(parent_tid))
            fn_score = score_title_match_any(fn_prefix, fn_variants, expected_media_type="series") if fn_pub else 0.0
            allow_override = bool(
                fn_tid and (
                    same_tmdb
                    or (not parent_tid and fn_score >= 65.0)
                    or (not is_an and fn_score >= 85.0)
                )
            )
            if allow_override:
                series_meta = {**fn_meta, "is_series": True}
                pub_series = fn_pub
                is_an = bool(is_an or detect_category(pub_series, "", series_meta) == "anime")

    ep_num_hint, ep_title_hint = _extract_file_ep_num_and_title(raw_fn, raw_caption, pub_series)
    if not ep_num_hint and not ep_title_hint:
        return {"matched": False}

    # Extract explicit season from S06E06 / 6x06 / Season 6 (works when E immediately follows digits)
    m_se_exp = STRICT_SERIES_RE.search(f"{raw_fn}\n{raw_caption or ''}")
    if m_se_exp:
        explicit_sc = f"S{int(m_se_exp.group(1) or m_se_exp.group(3) or m_se_exp.group(5) or m_se_exp.group(7)):02d}"
    else:
        m_exp_s = re.search(r"(?<![A-Za-z0-9])S(?:eason)?[\s._\-]*0*(\d{1,2})(?=[\s._\-]*E\d|[^A-Za-z0-9]|$)", f"{raw_fn} {raw_caption}", re.I)
        explicit_sc = f"S{int(m_exp_s.group(1)):02d}" if m_exp_s else ""

    rows = await ensure_all_series_episode_titles(
        pub_series, meta=series_meta, default_season=explicit_sc or def_sc,
        ep_num_hint=ep_num_hint or 1, is_anime_hint=is_an,
    )

    best_hit, best_score = None, 0.0
    nt_hint = normalize_title_key(ep_title_hint) if ep_title_hint else ""
    hint_words = [w for w in nt_hint.split() if len(w) >= 3 and w not in {"the", "and", "for", "from", "with", "part"}]

    if nt_hint and nt_hint != "unknown" and rows:
        for sc_r, en_r, off_title in rows:
            if explicit_sc and sc_r != explicit_sc:
                continue
            nt_off = normalize_title_key(off_title)
            if not nt_off or nt_off == "unknown":
                continue

            # Score filename's episode title against official episode title (handles 'Forest of Giant Trees' inside 'Forest of Giant Trees: 57th Exterior...')
            if nt_hint == nt_off:
                sc_val = 100.0
            elif len(nt_hint) >= 5 and (nt_hint in nt_off or nt_off in nt_hint):
                sc_val = 92.0
            else:
                ratio = difflib.SequenceMatcher(None, nt_hint, nt_off).ratio() * 100.0
                off_words = set(nt_off.split())
                cov = (sum(1 for w in hint_words if w in off_words) / len(hint_words) * 100.0) if hint_words else 0.0
                sc_val = max(ratio, cov * 0.9)

            if ep_num_hint is not None:
                if int(en_r) == int(ep_num_hint):
                    sc_val += 18.0
                else:
                    sc_val -= 10.0
            if sc_r == (explicit_sc or def_sc):
                sc_val += 4.0

            if sc_val > best_score:
                best_score = sc_val
                best_hit = (sc_r, int(en_r), off_title)

    # Require higher confidence if overriding a movie link (force_movie=True)
    min_thresh = 82.0 if force_movie else 72.0
    if best_hit and best_score >= min_thresh:
        sc_m, en_m, off_t = best_hit
        ep_tag_m = f"{sc_m}E{en_m:02d}"
        arc_m = await resolve_legit_arc_for_episode(pub_series, ep_tag_m, meta=series_meta, is_anime_hint=is_an)
        return {
            "matched": True,
            "pub_title": pub_series,
            "meta": {**(series_meta or {}), "is_series": True},
            "ep_tag": ep_tag_m,
            "ep_title": off_t,
            "arc_title": arc_m,
            "is_anime": is_an,
        }

    # If file clearly has a leading episode number ('18 - ...', '01 - ...') and isn't a feature movie, treat as episode under main series
    if ep_num_hint is not None and not (force_movie and not re.match(r"^\s*0*\d{1,4}\s*[\.\-–—:]\s+[A-Za-z]", str(raw_fn or "").strip())):
        sc_use = explicit_sc or def_sc
        ep_tag_m = f"{sc_use}E{int(ep_num_hint):02d}"
        off_t = await resolve_episode_title(pub_series, ep_tag_m, meta=series_meta, is_anime_hint=is_an)
        arc_m = await resolve_legit_arc_for_episode(pub_series, ep_tag_m, meta=series_meta, is_anime_hint=is_an)
        return {
            "matched": True,
            "pub_title": pub_series,
            "meta": {**(series_meta or {}), "is_series": True},
            "ep_tag": ep_tag_m,
            "ep_title": off_t or ep_title_hint,
            "arc_title": arc_m,
            "is_anime": is_an,
        }

    return {"matched": False}


def get_season_messages_for_slug(slug_key: str, season_prefix: str, variant_filter: str = None, start_ep: int = 0, end_ep: int = 0, include_meta: bool = False) -> list:
    _hydrate_slug_from_mirror(slug_key, season_prefix)
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute(
        "SELECT channel_id, message_id, ep_tag, upper(variant_key), upper(res_tag), audio_tier, COALESCE(file_name, '') "
        "FROM indexed_files_v4 WHERE slug_key=? AND ep_tag LIKE ? AND message_id > 0 "
        "ORDER BY audio_tier DESC, id DESC",
        (slug_key, f"{season_prefix.upper()}%")
    ).fetchall()
    conn.close()
    vf = (variant_filter or "ALL").upper().strip()
    picked = {}
    for cid, mid, ep, vk, rt, at, fn in rows:
        ep_n = episode_num_from_tag(ep)
        if start_ep and end_ep and not (start_ep <= ep_n <= end_ep):
            continue
        b_key, _, _ = canonical_quality_bucket(vk, rt)
        if vf != "ALL" and b_key != vf and vk != vf and rt != vf:
            continue
        dedup_k = ep if vf != "ALL" else f"{ep}:{b_key}"
        if dedup_k not in picked:
            picked[dedup_k] = (ep_n, cid, mid, ep, b_key, rt, int(at or 1), fn or "")
    ordered = sorted(picked.values(), key=lambda x: (x[0], x[4]))
    if include_meta:
        return [(x[1], x[2], x[3], x[4], x[5], x[6], x[7]) for x in ordered]
    return [(x[1], x[2], x[3], x[4], x[5]) for x in ordered]



def get_available_season_variants(slug_key: str, season_prefix: str, start_ep: int = 0, end_ep: int = 0) -> list:
    _hydrate_slug_from_mirror(slug_key, season_prefix)
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute(
        "SELECT ep_tag, upper(variant_key), upper(res_tag) FROM indexed_files_v4 "
        "WHERE slug_key=? AND ep_tag LIKE ? AND message_id > 0",
        (slug_key, f"{season_prefix.upper()}%")
    ).fetchall()
    conn.close()
    buckets = {}
    for ep_tag, vk, rt in rows:
        ep_n = episode_num_from_tag(ep_tag)
        if start_ep and end_ep and not (start_ep <= ep_n <= end_ep):
            continue
        b_key, b_lbl, rank = canonical_quality_bucket(vk, rt)
        entry = buckets.setdefault(b_key, {"variant_key": b_key, "label": b_lbl, "rank": rank, "eps": set()})
        entry["eps"].add(ep_tag)
    if len(buckets) > 1 and "STANDARD" in buckets:
        real_eps = set().union(*(v["eps"] for k, v in buckets.items() if k != "STANDARD"))
        if buckets["STANDARD"]["eps"].issubset(real_eps):
            buckets.pop("STANDARD", None)
    for k in list(buckets.keys()):
        if "_" not in k and k != "STANDARD":
            tagged_eps = set().union(*(v["eps"] for tk, v in buckets.items() if tk.startswith(f"{k}_"))) if any(tk.startswith(f"{k}_") for tk in buckets) else set()
            if tagged_eps and buckets[k]["eps"].issubset(tagged_eps):
                buckets.pop(k, None)
    out = [{"variant_key": k, "label": v["label"], "ep_count": len(v["eps"]), "rank": v["rank"]} for k, v in buckets.items()]
    out.sort(key=lambda x: (x["rank"], x["label"]))
    return out


def get_available_movie_variants(slug_key: str) -> list:
    """Returns exact clean quality buckets (480p x264, 720p x265, 720p x264, 1080p x265, 1080p x264...) for a movie."""
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute(
        "SELECT message_id, upper(variant_key), upper(res_tag), file_name FROM indexed_files_v4 "
        "WHERE slug_key=? AND ep_tag='MOVIE' AND message_id > 0",
        (slug_key,)
    ).fetchall()
    conn.close()
    buckets = {}
    for mid, vk, rt, fn in rows:
        b_key, b_lbl, rank = canonical_quality_bucket(f"{vk} {fn or ''}", rt)
        entry = buckets.setdefault(b_key, {"variant_key": b_key, "label": b_lbl, "rank": rank, "mids": set()})
        entry["mids"].add(mid)
    if len(buckets) > 1 and "STANDARD" in buckets:
        buckets.pop("STANDARD", None)
    for k in list(buckets.keys()):
        if "_" not in k and k != "STANDARD" and any(tk.startswith(f"{k}_") for tk in buckets):
            buckets.pop(k, None)
    out = [{"variant_key": k, "label": v["label"], "count": len(v["mids"]), "rank": v["rank"]} for k, v in buckets.items()]
    out.sort(key=lambda x: (x["rank"], x["label"]))
    return out

def get_movie_messages_for_slug(slug_key: str, variant_filter: str = None) -> list:
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute(
        "SELECT channel_id, message_id, ep_tag, upper(variant_key), upper(res_tag), audio_tier, file_name "
        "FROM indexed_files_v4 WHERE slug_key=? AND ep_tag='MOVIE' AND message_id > 0 "
        "ORDER BY audio_tier DESC, id DESC",
        (slug_key,)
    ).fetchall()
    conn.close()
    vf = (variant_filter or "ALL").upper().strip()
    picked = {}
    for cid, mid, ep, vk, rt, _, fn in rows:
        b_key, _, _ = canonical_quality_bucket(f"{vk} {fn or ''}", rt)
        if vf != "ALL" and b_key != vf and vk != vf and rt != vf:
            continue
        if b_key not in picked:
            picked[b_key] = (cid, mid, ep, b_key, rt)
    return list(picked.values())

def lookup_title_for_slug(slug_key: str) -> str:
    conn = sqlite3.connect("storage_index.db")
    r = conn.execute("SELECT public_title FROM series_index_cards WHERE slug_key=?", (slug_key,)).fetchone()
    if r and r[0]:
        conn.close(); return r[0]
    r2 = conn.execute("SELECT clean_title FROM indexed_files_v4 WHERE slug_key=? LIMIT 1", (slug_key,)).fetchone()
    conn.close()
    return (r2[0].title() if (r2 and r2[0]) else slug_key.title())

def get_crawler_progress():
    conn = sqlite3.connect("storage_index.db"); r = conn.execute("SELECT current_year, current_page, media_kind FROM crawler_state WHERE id=1").fetchone(); conn.close()
    return r if r else (current_utc_year(), 1, "movie")

def save_crawler_progress(year: int, page: int, media_kind: str):
    conn = sqlite3.connect("storage_index.db"); conn.execute("UPDATE crawler_state SET current_year=?, current_page=?, media_kind=? WHERE id=1", (year, page, media_kind)); conn.commit(); conn.close()

def is_title_crawled_recently(clean_title: str, hours: int = 12) -> bool:
    conn = sqlite3.connect("storage_index.db"); r = conn.execute(f"SELECT 1 FROM crawler_history WHERE clean_title=? AND checked_at >= datetime('now', '-{int(hours)} hours')", (normalize_title_key(clean_title),)).fetchone(); conn.close(); return bool(r)

def mark_title_crawled(clean_title: str, year: int = None):
    conn = sqlite3.connect("storage_index.db"); conn.execute("INSERT OR REPLACE INTO crawler_history VALUES (?, ?, CURRENT_TIMESTAMP)", (normalize_title_key(clean_title), year)); conn.commit(); conn.close()

def get_db_cached_meta(cache_key: str):
    conn = sqlite3.connect("storage_index.db"); r = conn.execute("SELECT json_data FROM persistent_meta_cache WHERE cache_key=?", (cache_key,)).fetchone(); conn.close()
    try: return json.loads(r[0]) if r else None
    except Exception: return None

def save_db_cached_meta(cache_key: str, data: dict):
    conn = sqlite3.connect("storage_index.db"); conn.execute("INSERT OR REPLACE INTO persistent_meta_cache VALUES (?, ?, CURRENT_TIMESTAMP)", (cache_key, json.dumps(data))); conn.commit(); conn.close()

init_storage_db()
load_approved_capabilities()

SCAN_RUNNING = False
SCAN_STOP = False

def init_fts_mirror_db(db_path: str = "storage_index.db"):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS media_mirror (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            channel_id INTEGER NOT NULL,
            msg_id INTEGER NOT NULL,
            file_unique_id TEXT,
            file_size INTEGER DEFAULT 0,
            media_type TEXT,
            raw_filename TEXT,
            caption TEXT,
            clean_title TEXT,
            ep_tag TEXT,
            res_tag TEXT,
            variant_key TEXT,
            audio_tier INTEGER DEFAULT 1,
            msg_date INTEGER DEFAULT 0,
            UNIQUE(channel_id, msg_id)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_mm_dedup ON media_mirror(clean_title, ep_tag, variant_key, file_size);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_mm_chan ON media_mirror(channel_id, msg_id);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_mm_fuid ON media_mirror(file_unique_id);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_mm_title_ep ON media_mirror(clean_title, ep_tag);")
    conn.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS media_mirror_fts USING fts5(
            raw_filename, caption, clean_title, ep_tag, res_tag,
            content='media_mirror', content_rowid='id',
            tokenize='unicode61 remove_diacritics 2'
        )
    """)
    conn.executescript("""
        CREATE TRIGGER IF NOT EXISTS mm_ai AFTER INSERT ON media_mirror BEGIN
            INSERT INTO media_mirror_fts(rowid, raw_filename, caption, clean_title, ep_tag, res_tag)
            VALUES (new.id, new.raw_filename, new.caption, new.clean_title, new.ep_tag, new.res_tag);
        END;
        CREATE TRIGGER IF NOT EXISTS mm_ad AFTER DELETE ON media_mirror BEGIN
            INSERT INTO media_mirror_fts(media_mirror_fts, rowid, raw_filename, caption, clean_title, ep_tag, res_tag)
            VALUES ('delete', old.id, old.raw_filename, old.caption, old.clean_title, old.ep_tag, old.res_tag);
        END;
        CREATE TRIGGER IF NOT EXISTS mm_au AFTER UPDATE ON media_mirror BEGIN
            INSERT INTO media_mirror_fts(media_mirror_fts, rowid, raw_filename, caption, clean_title, ep_tag, res_tag)
            VALUES ('delete', old.id, old.raw_filename, old.caption, old.clean_title, old.ep_tag, old.res_tag);
            INSERT INTO media_mirror_fts(rowid, raw_filename, caption, clean_title, ep_tag, res_tag)
            VALUES (new.id, new.raw_filename, new.caption, new.clean_title, new.ep_tag, new.res_tag);
        END;
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS channel_scan_state (
            channel_id INTEGER PRIMARY KEY,
            channel_title TEXT,
            oldest_msg_id INTEGER DEFAULT 0,
            newest_msg_id INTEGER DEFAULT 0,
            backfill_done INTEGER DEFAULT 0,
            total_indexed INTEGER DEFAULT 0,
            updated_at REAL DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()

def _extract_mirror_row(channel_id: int, m):
    if not (m.video or m.document):
        return None
    sz = (m.file.size if m.file else 0) or 0
    fn = (m.file.name if m.file else "") or ""
    mime = (m.file.mime_type if m.file else "") or ""
    if mime.startswith(("image/", "audio/")) or fn.lower().endswith((".srt", ".sub", ".ass", ".txt", ".jpg", ".png", ".webp")):
        return None
    if not m.video and sz < MIN_VIDEO_SIZE_BYTES:
        return None
    cap = (m.text or "")[:1500]
    comb = f"{fn}\n{cap}"
    rfn = extract_real_filename(fn, cap)
    ct = normalize_title_key(rfn)
    ep = extract_season_ep_tag(comb, "S01")
    if MOVIES_ONLY and ep != "MOVIE":
        return None
    ct = _strip_ep_from_title(ct, ep)
    rt = extract_resolution_tag(comb, "") or "STD"
    at = extract_audio_tier(comb)
    b_key, _, _ = canonical_quality_bucket(extract_movie_variant_key(comb, rt, at), rt)
    vk = b_key if b_key != "STANDARD" else rt
    f_uid = str(getattr(getattr(m, "document", None), "id", "") or m.id)
    return (channel_id, m.id, f_uid, sz, "video" if m.video else "document", fn or rfn, cap, ct, ep, rt, vk, at, int(m.date.timestamp()) if m.date else 0)

def _flush_mirror_and_index(conn, batch: list):
    if not batch:
        return
    conn.executemany("""
        INSERT OR REPLACE INTO media_mirror
        (channel_id, msg_id, file_unique_id, file_size, media_type, raw_filename, caption, clean_title, ep_tag, res_tag, variant_key, audio_tier, msg_date)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, batch)
    idx_rows = [
        (r[0], r[1], r[7], make_slug_key(r[7]), r[8], r[9], r[10], r[11], r[5])
        for r in batch if r[7] and r[7] != "unknown"
    ]
    if idx_rows:
        conn.executemany("""
            INSERT OR REPLACE INTO indexed_files_v4
            (channel_id, message_id, clean_title, slug_key, ep_tag, res_tag, variant_key, audio_tier, file_name)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, idx_rows)
    conn.commit()

async def scan_channel_resumable(channel_id: int, channel_title: str = "", force_full: bool = False, incremental_only: bool = False) -> dict:
    """Scans 10k-100k+ messages with explicit offset_id checkpointing saved after every 500-message batch."""
    try:
        peer = await client.get_input_entity(channel_id)
    except Exception:
        try:
            await client.get_dialogs(limit=None)
            peer = await client.get_input_entity(channel_id)
        except Exception:
            return {"channel_id": channel_id, "title": channel_title, "added": 0, "total": 0, "skipped": 0, "complete": False, "error": "not joined or invalid ID"}

    conn = sqlite3.connect("storage_index.db")
    row = conn.execute(
        "SELECT oldest_msg_id, newest_msg_id, backfill_done, total_indexed FROM channel_scan_state WHERE channel_id=?",
        (channel_id,)
    ).fetchone()
    oldest_id, newest_id, backfill_done, total_indexed = row if row else (0, 0, 0, 0)
    added_now, skipped_other = 0, 0

    def _save_checkpoint(is_done: int):
        now_ts = time.time()
        conn.execute(
            "INSERT OR REPLACE INTO channel_scan_state VALUES (?, ?, ?, ?, ?, ?, ?)",
            (channel_id, channel_title, oldest_id, newest_id, is_done, total_indexed, now_ts)
        )
        conn.execute(
            "INSERT INTO storage_channels (channel_id, channel_title, enabled, last_scanned_message_id, last_full_scan_at) "
            "VALUES (?, ?, 1, ?, ?) ON CONFLICT(channel_id) DO UPDATE SET "
            "channel_title=excluded.channel_title, last_scanned_message_id=MAX(last_scanned_message_id, excluded.last_scanned_message_id), "
            "last_full_scan_at=CASE WHEN ?=1 THEN excluded.last_full_scan_at ELSE last_full_scan_at END",
            (channel_id, channel_title or str(channel_id), newest_id, now_ts if is_done else 0.0, is_done)
        )
        conn.commit()

    # Pass 1: Incremental delta scan for new messages since newest_id
    if newest_id > 0 and not force_full:
        delta = []
        async for m in client.iter_messages(peer, min_id=newest_id, limit=None):
            if SCAN_STOP: break
            newest_id = max(newest_id, m.id)
            rec = _extract_mirror_row(channel_id, m)
            if rec: delta.append(rec)
            else: skipped_other += 1
            if len(delta) >= 500:
                _flush_mirror_and_index(conn, delta); added_now += len(delta); total_indexed += len(delta); delta.clear()
                _save_checkpoint(backfill_done)
        if delta:
            _flush_mirror_and_index(conn, delta); added_now += len(delta); total_indexed += len(delta)
            _save_checkpoint(backfill_done)

    # Pass 2: Historical resumable backfill (skipped if incremental_only=True and already has newest_id)
    if (not backfill_done or force_full) and not (incremental_only and newest_id > 0):
        offset_id = 0 if force_full else oldest_id
        batch, retries = [], 0
        while not SCAN_STOP:
            try:
                msgs = await client.get_messages(peer, limit=100, offset_id=offset_id)
                retries = 0
            except FloodWaitError as fw:
                await asyncio.sleep(fw.seconds + 3); continue
            except Exception:
                retries += 1
                if retries > 3: break
                await asyncio.sleep(3.0); continue
            if not msgs:
                backfill_done = 1; break
            for m in msgs:
                newest_id = max(newest_id, m.id)
                rec = _extract_mirror_row(channel_id, m)
                if rec: batch.append(rec)
                else: skipped_other += 1
            offset_id = msgs[-1].id
            oldest_id = offset_id if oldest_id == 0 else min(oldest_id, offset_id)
            if len(batch) >= 500:
                _flush_mirror_and_index(conn, batch); added_now += len(batch); total_indexed += len(batch); batch.clear()
                _save_checkpoint(0)
            if offset_id <= 1:
                backfill_done = 1; break
            await asyncio.sleep(0.85)
        if batch:
            _flush_mirror_and_index(conn, batch); added_now += len(batch); total_indexed += len(batch)

    _save_checkpoint(backfill_done)
    conn.close()
    return {"channel_id": channel_id, "title": channel_title, "added": added_now, "total": total_indexed, "skipped": skipped_other, "complete": bool(backfill_done)}

async def scan_all_channels_detailed(target_filter: str = "all", force_full: bool = False, incremental_only: bool = False, silent: bool = False) -> str:
    global SCAN_RUNNING, SCAN_STOP
    if SCAN_RUNNING:
        return "⏳ A full channel scan is already running. Send <code>.scan stop</code> to pause."
    SCAN_RUNNING, SCAN_STOP = True, False
    try:
        await sync_created_channels_from_dialogs()
        if target_filter and target_filter.lower() not in ("all", "*"):
            ms = await resolve_dialog_or_channel(target_filter)
            targets = [(m[1], m[2]) for m in ms]
        else:
            reg = get_all_registered_storage_channels(include_disabled=False)
            seen, targets = set(), []
            for cid, title, _, _, _ in reg:
                if cid and cid not in seen:
                    seen.add(cid); targets.append((cid, title or str(cid)))
        lines, grand_added, grand_total = ["📡 <b>Detailed Channel Scan Report</b>"], 0, 0
        for idx, (cid, name) in enumerate(targets, 1):
            if SCAN_STOP:
                lines.append("🛑 <i>Scan paused by owner (checkpoint saved).</i>"); break
            res = await scan_channel_resumable(cid, name, force_full=force_full, incremental_only=incremental_only)
            grand_added += res["added"]; grand_total += res["total"]
            ic = "✅" if res["complete"] else "⏸️"
            err_s = f" ⚠️ <i>{res['error']}</i>" if res.get("error") else ""
            lines.append(f"{ic} <b>{name}</b>: <code>+{res['added']}</code> new | <code>{res['total']}</code> total | <code>{res['skipped']}</code> non-video{err_s}")
            if not silent and idx % 5 == 0 and idx < len(targets):
                await client.send_message("me", f"📡 <b>Scan Progress:</b> <code>{idx}/{len(targets)}</code> channels | <code>{grand_total}</code> indexed...", parse_mode="HTML")
        lines.append(f"\n🏁 <b>Grand Total:</b> <code>{grand_total}</code> files indexed (<code>+{grand_added}</code> this run) across <code>{len(targets)}</code> channel(s).")
        if WEBHOOK_SECRET and not SCAN_STOP:
            _schedule_web_sync(delay_sec=3.0)
        if not MOVIES_ONLY and not SCAN_STOP:
            _schedule_az_index_update("", delay_sec=25.0)
        return "\n".join(lines)

    finally:
        SCAN_RUNNING = False

async def periodic_incremental_scan_worker():
    """Light periodic delta scanner (every 15 min) that only checks new messages since last checkpoint, one channel at a time."""
    await asyncio.sleep(900.0)
    while True:
        try:
            if not SCAN_RUNNING and time.time() >= GLOBAL_FLOOD_UNTIL:
                await scan_all_channels_detailed("all", force_full=False, incremental_only=True, silent=True)
        except Exception as e:
            print(f"⚠️ Incremental scan error: {redact_secrets(e)}")
        await asyncio.sleep(900.0)

def search_all_channels_fts(query: str, channel_id: int = None, ep_prefix: str = None, limit: int = 30) -> list:
    tokens = [f'"{tok}"*' for tok in re.findall(r"[\w\u1200-\u137F]+", query or "") if len(tok) >= 2]
    if not tokens: return []
    sql = """
        SELECT m.channel_id, m.msg_id, m.clean_title, m.ep_tag, m.res_tag, m.variant_key, m.file_size, m.raw_filename
        FROM media_mirror_fts f JOIN media_mirror m ON m.id = f.rowid
        WHERE media_mirror_fts MATCH ?
    """
    params = [" AND ".join(tokens)]
    if channel_id: sql += " AND m.channel_id = ?"; params.append(int(channel_id))
    if ep_prefix: sql += " AND m.ep_tag LIKE ?"; params.append(f"{ep_prefix.upper()}%")
    sql += " ORDER BY bm25(media_mirror_fts) ASC LIMIT ?"; params.append(int(limit))
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [{"channel_id": r[0], "msg_id": r[1], "title": r[2], "ep": r[3], "res": r[4], "variant": r[5], "size_mb": round(r[6] / 1048576, 1), "file_name": r[7]} for r in rows]

    global TRACKED_STORAGE_IDS

    # Load registered channels once during listener initialization.
    global TRACKED_STORAGE_IDS

    TRACKED_STORAGE_IDS = {
    int(cid)
    for cid in load_all_channels_from_db().values()
    if cid
}

    for row in get_all_registered_storage_channels(
        include_disabled=False
    ):
        TRACKED_STORAGE_IDS.add(int(row[0]))

    def _tracked_storage_ids() -> set:
        return TRACKED_STORAGE_IDS

    @client.on(events.NewMessage())
    async def _on_chan_new(ev):
        global BANNER_MSG_ID
        if ev.chat_id == BANNER_CHANNEL_ID and ev.photo:
            BANNER_MSG_ID = ev.message.id
            return

        if ev.chat_id not in _tracked_storage_ids(): return
        rec = _extract_mirror_row(ev.chat_id, ev.message)
        if not rec: return
        conn = sqlite3.connect("storage_index.db")
        _flush_mirror_and_index(conn, [rec])
        conn.execute("UPDATE channel_scan_state SET newest_msg_id=MAX(newest_msg_id, ?), total_indexed=total_indexed+1 WHERE channel_id=?", (ev.message.id, ev.chat_id))
        conn.execute("UPDATE storage_channels SET last_scanned_message_id=MAX(last_scanned_message_id, ?) WHERE channel_id=?", (ev.message.id, ev.chat_id))
        conn.commit(); conn.close()
        if not MOVIES_ONLY and rec[7] and rec[7] != "unknown" and re.match(r"^S\d{2}E\d{2,4}$", (rec[8] or "").upper()):
            _schedule_auto_series_card(rec[7], rec[8])
            _schedule_az_index_update(rec[7], delay_sec=28.0)
        _schedule_web_sync(delay_sec=12.0)



    @client.on(events.MessageEdited())
    async def _on_chan_edit(ev):
        if ev.chat_id not in _tracked_storage_ids(): return
        rec = _extract_mirror_row(ev.chat_id, ev.message)
        if not rec: return
        conn = sqlite3.connect("storage_index.db")
        _flush_mirror_and_index(conn, [rec])
        conn.commit(); conn.close()

    @client.on(events.MessageDeleted())
    async def _on_chan_del(ev):
        if ev.chat_id not in _tracked_storage_ids() or not ev.deleted_ids: return
        conn = sqlite3.connect("storage_index.db")
        conn.executemany("DELETE FROM media_mirror WHERE channel_id=? AND msg_id=?", [(ev.chat_id, mid) for mid in ev.deleted_ids])
        conn.executemany("DELETE FROM indexed_files_v4 WHERE channel_id=? AND message_id=?", [(ev.chat_id, mid) for mid in ev.deleted_ids])
        conn.commit(); conn.close()
        if not MOVIES_ONLY:
            _schedule_az_index_update("", delay_sec=30.0)

init_fts_mirror_db()


# ============================================================================
# 4. NATIVE GEMINI MULTI-TURN TOOL CALLING + TWO-TIER ROUTING & TMDB/OMDB API
# ============================================================================
def next_gemini_key() -> str:
    global GEMINI_KEY_INDEX
    if not GEMINI_KEYS: return ""
    k = GEMINI_KEYS[GEMINI_KEY_INDEX % len(GEMINI_KEYS)]
    GEMINI_KEY_INDEX += 1
    return k

async def discover_live_gemini_models(session: aiohttp.ClientSession, api_key: str) -> list:
    """Returns only live free-tier-eligible Gemini text/agent models (no image/tts/paid-only models)."""
    global DISCOVERED_GEMINI_MODELS
    if DISCOVERED_GEMINI_MODELS:
        return DISCOVERED_GEMINI_MODELS
    preferred = ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-2.5-flash"]
    try:
        async with session.get(
            "https://generativelanguage.googleapis.com/v1beta/models?pageSize=100",
            headers={"x-goog-api-key": api_key}, timeout=10
        ) as resp:
            if resp.status == 200:
                avail = set()
                bad = ("image", "imagen", "veo", "tts", "audio", "live", "embedding", "vision", "computer", "robotics", "learnlm", "nano", "aqa", "bison", "gecko", "preview", "exp")
                for m in ((await resp.json()).get("models") or []):
                    if "generateContent" not in (m.get("supportedGenerationMethods") or []):
                        continue
                    mn = (m.get("name") or "").replace("models/", "").strip()
                    if mn.startswith("gemini-") and not any(b in mn.lower() for b in bad):
                        avail.add(mn)
                ordered = [m for m in preferred if m in avail]
                if not ordered:
                    ordered = sorted([m for m in avail if "flash" in m], reverse=True)
                if ordered:
                    DISCOVERED_GEMINI_MODELS = ordered[:5]
                    return DISCOVERED_GEMINI_MODELS
    except Exception:
        pass
    return preferred

WORKING_GEMINI_COMBO = None   # (api_key, model, is_vertex)
DEAD_GEMINI_KEYS = {}         # api_key -> retry_after_ts
GEMINI_HTTP_SESSION = None

def _build_gen_config(model: str, complex_task: bool = False) -> dict:
    """High token headroom so thinking never starves visible text or tool calls."""
    cfg = {"temperature": 0.2, "maxOutputTokens": 2048}
    ml = (model or "").lower()
    if "lite" in ml:
        return cfg  # flash-lite is fastest & cleanest without extra thinking overhead
    if ml.startswith(("gemini-3", "gemini-4")):
        cfg["thinkingConfig"] = {"thinkingLevel": "low"}
    elif "2.5-flash" in ml:
        cfg["thinkingConfig"] = {"thinkingBudget": 256 if complex_task else 0}
    return cfg

async def call_gemini_native(contents: list, system_text: str, tool_declarations: list = None, complex_task: bool = False):
    """Fast native Gemini multi-turn tool calling: low-thinking speed + pinned working key/model + keep-alive HTTP."""
    global GEMINI_CALL_COUNT, LAST_GEMINI_ERROR, WORKING_GEMINI_COMBO, GEMINI_HTTP_SESSION
    if not GEMINI_KEYS:
        LAST_GEMINI_ERROR = "No GEMINI_API_KEY"
        return None

    clean_contents = []
    for turn in contents:
        role = turn.get("role", "user")
        parts = list(turn.get("parts") or [])
        if not parts:
            continue
        if clean_contents and clean_contents[-1]["role"] == role:
            clean_contents[-1]["parts"].extend(parts)
        else:
            clean_contents.append({"role": role, "parts": parts})
    if not clean_contents or clean_contents[0]["role"] != "user":
        clean_contents.insert(0, {"role": "user", "parts": [{"text": "Hello"}]})

    payload = {
        "systemInstruction": {"parts": [{"text": system_text}]},
        "contents": clean_contents,
        "generationConfig": {"temperature": 0.2},
    }
    if tool_declarations:
        payload["tools"] = [{"functionDeclarations": tool_declarations}]
        payload["toolConfig"] = {"functionCallingConfig": {"mode": "AUTO"}}

    def _endpoint_for(api_key: str, model: str, is_vertex: bool):
        if is_vertex:
            return f"https://aiplatform.googleapis.com/v1/publishers/google/models/{model}:generateContent?key={api_key}", {}
        return f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", {"x-goog-api-key": api_key}

    if GEMINI_HTTP_SESSION is None or GEMINI_HTTP_SESSION.closed:
        GEMINI_HTTP_SESSION = aiohttp.ClientSession()
    session = GEMINI_HTTP_SESSION

    # 1. FAST PATH: Reuse the last proven working (key, model, endpoint)
    if WORKING_GEMINI_COMBO:
        wk, wm, wv = WORKING_GEMINI_COMBO
        if DEAD_GEMINI_KEYS.get(wk, 0) <= time.time():
            url, hdrs = _endpoint_for(wk, wm, wv)
            payload["generationConfig"] = _build_gen_config(wm, complex_task)
            try:
                async with session.post(url, headers=hdrs, json=payload, timeout=14) as resp:
                    if resp.status == 200:
                        GEMINI_CALL_COUNT += 1
                        LAST_GEMINI_ERROR = f"OK ({wm})"
                        cands = (await resp.json()).get("candidates") or []
                        if cands and cands[0].get("content"):
                            return cands[0]["content"]
                    else:
                        err = redact_secrets((await resp.text())[:120]).replace("\n", " ")
                        LAST_GEMINI_ERROR = f"HTTP {resp.status} ({wm}): {err}"
                        if resp.status in (401, 403):
                            DEAD_GEMINI_KEYS[wk] = time.time() + 600
                        WORKING_GEMINI_COMBO = None
            except Exception as e:
                LAST_GEMINI_ERROR = redact_secrets(str(e))[:90]
                WORKING_GEMINI_COMBO = None

    # 2. FALLBACK: Try live keys (skipping dead keys) with top models
    now = time.time()
    live_keys = [k for k in GEMINI_KEYS if DEAD_GEMINI_KEYS.get(k, 0) <= now] or list(GEMINI_KEYS)
    for api_key in live_keys:
        models = (await discover_live_gemini_models(session, api_key))[:6]
        key_auth_failed = 0
        for model in models:
            payload["generationConfig"] = _build_gen_config(model, complex_task)
            modes = [False]  # AQ. AI Studio keys use generativelanguage.googleapis.com directly
            for is_v in modes:
                url, hdrs = _endpoint_for(api_key, model, is_v)
                try:
                    async with session.post(url, headers=hdrs, json=payload, timeout=12) as resp:
                        if resp.status == 200:
                            GEMINI_CALL_COUNT += 1
                            WORKING_GEMINI_COMBO = (api_key, model, is_v)
                            LAST_GEMINI_ERROR = f"OK ({model})"
                            cands = (await resp.json()).get("candidates") or []
                            if cands and cands[0].get("content"):
                                return cands[0]["content"]
                        else:
                            err = redact_secrets((await resp.text())[:120]).replace("\n", " ")
                            LAST_GEMINI_ERROR = f"HTTP {resp.status} ({model}): {err}"
                            if resp.status in (401, 403):
                                key_auth_failed += 1
                                continue
                            break  # moves immediately to next model (e.g. gemini-3.5-flash-lite)
                except Exception as e:
                    LAST_GEMINI_ERROR = redact_secrets(str(e))[:90]
            if key_auth_failed >= len(modes):
                DEAD_GEMINI_KEYS[api_key] = time.time() + 600
                break
    return None

async def ask_gemini_json(prompt: str, cache_key: str = None):
    if cache_key:
        c = get_db_cached_meta(f"gemini:{cache_key}")
        if c: return c
    content = await call_gemini_native([{"role": "user", "parts": [{"text": prompt}]}], "Return ONLY valid JSON with no markdown.", None, complex_task=False)
    if content:
        raw = "".join(p.get("text", "") for p in (content.get("parts") or []) if not p.get("thought"))
        m = re.search(r"(\{.*\}|\[.*\])", raw.strip(), re.DOTALL)
        if m:
            try:
                parsed = json.loads(m.group(1))
                if cache_key and parsed: save_db_cached_meta(f"gemini:{cache_key}", parsed)
                return parsed
            except Exception: pass
    return None

# --- FROM HERE (replaces tmdb_discover_or_trending around line 2679) ---
FRANCHISE_COLLECTION_SEEDS = {
    "fast and furious": "The Fast and the Furious Collection",
    "fast & furious": "The Fast and the Furious Collection",
    "john wick": "John Wick Collection",
    "mission impossible": "Mission: Impossible Collection",
    "mission: impossible": "Mission: Impossible Collection",
    "avengers": "The Avengers Collection",
    "spider-man": "Spider-Man (MCU) Collection",
    "spider man": "Spider-Man (MCU) Collection",
    "batman": "The Dark Knight Collection",
    "harry potter": "Harry Potter Collection",
    "lord of the rings": "The Lord of the Rings Collection",
    "star wars": "Star Wars Collection",
    "jurassic": "Jurassic Park Collection",
    "transformer": "Transformers Collection",
    "conjuring": "The Conjuring Collection",
    "insidious": "Insidious Collection",
    "scream": "Scream Collection",
    "pirates of the caribbean": "Pirates of the Caribbean Collection",
    "dhoom": "Dhoom Collection",
    "housefull": "Housefull Collection",
    "golmaal": "Golmaal Collection",
    "baaghi": "Baaghi Collection",
    "krrish": "Krrish Collection",
    "hera pheri": "Hera Pheri Collection",
    "stree": "Stree Collection",
    "bhool bhulaiyaa": "Bhool Bhulaiyaa Collection",
}


def _normalize_movie_item(item: dict, ep_type: str = "movie", source_tag: str = "discover", franchise_name: str = "") -> dict:
    title = str(item.get("title") or item.get("name") or "").strip()
    rel = str(item.get("release_date") or item.get("first_air_date") or "").strip()
    yr = rel[:4] if len(rel) >= 4 and rel[:4].isdigit() else ""
    return {
        "title": title,
        "year": yr,
        "release_date": rel,
        "tmdb_id": item.get("id"),
        "media_type": ep_type,
        "original_language": (item.get("original_language") or "").lower(),
        "vote_average": round(float(item.get("vote_average") or 0.0), 1),
        "source_tag": source_tag,
        "franchise_name": franchise_name,
    }


async def tmdb_discover_or_trending(
    media_type="movie",
    query=None,
    year=None,
    genre=None,
    language=None,
    limit=12,
    page=1,
    all_hindi=False,
    include_dubbed_india=True,
):
    """Real-time TMDB Trending / Discover / Search returning individual items one by one."""
    if not TMDB_API_KEY:
        return []
    m_type = "tv" if str(media_type or "").lower() in ("tv", "series", "show") else "movie"
    lim = min(max(1, int(limit or 12)), 100)
    pg = max(1, int(page or 1))
    lang_norm = (str(language or "").strip().lower() or ("hi" if all_hindi else ""))

    async with aiohttp.ClientSession() as session:
        async with TMDB_SEMAPHORE:
            try:
                if query:
                    url = (
                        f"https://api.themoviedb.org/3/search/{m_type}"
                        f"?api_key={TMDB_API_KEY}&language=en-US"
                        f"&query={quote_plus(str(query))}&page={pg}"
                    )
                elif all_hindi or lang_norm == "hi":
                    url = (
                        f"https://api.themoviedb.org/3/discover/movie"
                        f"?api_key={TMDB_API_KEY}&language=en-US"
                        f"&with_original_language=hi&sort_by=popularity.desc&page={pg}"
                    )
                elif year or genre or lang_norm:
                    yk = "first_air_date_year" if m_type == "tv" else "primary_release_year"
                    qp = [f"api_key={TMDB_API_KEY}", "language=en-US", f"page={pg}", "sort_by=popularity.desc"]
                    if year:
                        qp.append(f"{yk}={quote_plus(str(year))}")
                    if genre:
                        gid = GENRE_NAME_TO_ID.get(str(genre).lower().strip()) if "GENRE_NAME_TO_ID" in globals() else None
                        if gid:
                            qp.append(f"with_genres={gid}")
                    if lang_norm:
                        qp.append(f"with_original_language={quote_plus(lang_norm)}")
                    url = f"https://api.themoviedb.org/3/discover/{m_type}?" + "&".join(qp)
                else:
                    url = (
                        f"https://api.themoviedb.org/3/trending/{m_type}/week"
                        f"?api_key={TMDB_API_KEY}&language=en-US&page={pg}"
                    )

                async with session.get(url, timeout=10) as r:
                    if r.status != 200:
                        return []
                    payload = await r.json()
                    raw_items = payload.get("results") or []

                out, seen = [], set()
                for it in raw_items:
                    norm = _normalize_movie_item(it, ep_type=m_type, source_tag="hindi_all" if (all_hindi or lang_norm == "hi") else "tmdb_feed")
                    nk = normalize_title_key(norm["title"]) if "normalize_title_key" in globals() else norm["title"].lower()
                    key = f"{nk}:{norm['year']}"
                    if not norm["title"] or key in seen:
                        continue
                    seen.add(key)
                    out.append(norm)
                    if len(out) >= lim:
                        break

                if (all_hindi or lang_norm == "hi") and include_dubbed_india and len(out) < lim:
                    dub_url = (
                        f"https://api.themoviedb.org/3/discover/movie"
                        f"?api_key={TMDB_API_KEY}&language=hi-IN&region=IN"
                        f"&sort_by=popularity.desc&page={pg}"
                    )
                    async with session.get(dub_url, timeout=10) as dr:
                        if dr.status == 200:
                            for it in ((await dr.json()).get("results") or []):
                                norm = _normalize_movie_item(it, ep_type="movie", source_tag="hindi_dub")
                                nk = normalize_title_key(norm["title"]) if "normalize_title_key" in globals() else norm["title"].lower()
                                key = f"{nk}:{norm['year']}"
                                if not norm["title"] or key in seen:
                                    continue
                                seen.add(key)
                                out.append(norm)
                                if len(out) >= lim:
                                    break

                return out
            except Exception:
                pass
    return []



async def discover_all_hindi_movies_one_by_one(
    max_pages: int = 500,
    limit: int = 15000,
    include_dubbed_india: bool = False,
) -> list[dict]:
    """Discovers original Hindi movies: trending first, then newest, popular and older catalog."""
    if not TMDB_API_KEY:
        return []

    out: list[dict] = []
    seen_ids: set[int] = set()
    seen_keys: set[str] = set()

    cap_pages = max(1, min(int(max_pages or 500), 500))
    cap_limit = max(1, int(limit or 15000))

    def _add_item(it: dict) -> bool:
        # STRICT: only movies originally produced in Hindi.
        if (it.get("original_language") or "").lower() != "hi":
            return False

        title = (it.get("title") or it.get("original_title") or "").strip()
        if not title:
            return False

        tmdb_id = it.get("id")
        if tmdb_id:
            try:
                tmdb_id = int(tmdb_id)
                if tmdb_id in seen_ids:
                    return False
                seen_ids.add(tmdb_id)
            except (TypeError, ValueError):
                tmdb_id = None

        release_date = (it.get("release_date") or "").strip()
        year = release_date[:4] if len(release_date) >= 4 else ""

        key = f"{normalize_title_key(title)}:{year}"
        if key in seen_keys:
            return False

        seen_keys.add(key)

        out.append({
            "title": title,
            "year": year,
            "release_date": release_date,
            "tmdb_id": tmdb_id,
            "original_language": "hi",
            "vote_average": it.get("vote_average") or 0,
        })
        return True

    async with aiohttp.ClientSession() as session:
        async with TMDB_SEMAPHORE:

            # 1. REAL-TIME TRENDING: Hindi movies only.
            for window in ("day", "week"):
                if len(out) >= cap_limit:
                    break

                for page in range(1, 11):
                    if len(out) >= cap_limit:
                        break

                    url = (
                        f"https://api.themoviedb.org/3/trending/movie/{window}"
                        f"?api_key={TMDB_API_KEY}&page={page}"
                    )

                    try:
                        async with session.get(url, timeout=20) as r:
                            if r.status != 200:
                                break

                            data = await r.json()
                            results = data.get("results") or []

                            if not results:
                                break

                            for item in results:
                                _add_item(item)
                                if len(out) >= cap_limit:
                                    break

                            if page >= int(data.get("total_pages") or 1):
                                break

                    except Exception as e:
                        print(f"Hindi trending discovery error: {redact_secrets(e)}")
                        break

            # 2. FULL HINDI CATALOG: Popular movies first.
            for sort_by in (
                "popularity.desc",
                "vote_count.desc",
                "primary_release_date.desc",
            ):
                if len(out) >= cap_limit:
                    break

                for page in range(1, cap_pages + 1):
                    if len(out) >= cap_limit:
                        break

                    url = (
                        f"https://api.themoviedb.org/3/discover/movie"
                        f"?api_key={TMDB_API_KEY}"
                        f"&with_original_language=hi"
                        f"&sort_by={sort_by}"
                        f"&include_adult=false"
                        f"&page={page}"
                    )

                    try:
                        async with session.get(url, timeout=20) as r:
                            if r.status != 200:
                                break

                            data = await r.json()
                            results = data.get("results") or []

                            if not results:
                                break

                            for item in results:
                                _add_item(item)
                                if len(out) >= cap_limit:
                                    break

                            if page >= int(data.get("total_pages") or 1):
                                break

                    except Exception as e:
                        print(f"Hindi catalog discovery error: {redact_secrets(e)}")
                        break

    return out



async def discover_world_movies_one_by_one(
    max_pages: int = 500,
    limit: int = 20000,
) -> list[dict]:
    """Fetches movies across all languages worldwide one by one up to TMDB's 500-page max per sort."""
    if not TMDB_API_KEY:
        return []
    out: list[dict] = []
    seen: set[str] = set()
    cap_pages = max(1, min(int(max_pages or 500), 500))
    cap_limit = max(1, int(limit or 20000))

    async with aiohttp.ClientSession() as session:
        async with TMDB_SEMAPHORE:
            for sort_by in ("primary_release_date.desc", "popularity.desc", "vote_count.desc"):
                if len(out) >= cap_limit:
                    break
                for page in range(1, cap_pages + 1):
                    if len(out) >= cap_limit:
                        break
                    url = (
                        f"https://api.themoviedb.org/3/discover/movie"
                        f"?api_key={TMDB_API_KEY}&sort_by={sort_by}"
                        f"&include_adult=false&page={page}"
                    )
                    try:
                        async with session.get(url, timeout=15) as r:
                            if r.status != 200:
                                break
                            data = await r.json()
                            results = data.get("results") or []
                            if not results:
                                break
                            for it in results:
                                title = (it.get("title") or it.get("original_title") or "").strip()
                                if not title:
                                    continue
                                rel = (it.get("release_date") or "").strip()
                                yr = rel[:4] if len(rel) >= 4 else ""
                                key = f"{normalize_title_key(title)}:{yr}"
                                if key in seen:
                                    continue
                                seen.add(key)
                                out.append({
                                    "title": title,
                                    "year": yr,
                                    "release_date": rel,
                                    "tmdb_id": it.get("id"),
                                    "original_language": it.get("original_language") or "",
                                    "vote_average": it.get("vote_average") or 0,
                                })
                                if len(out) >= cap_limit:
                                    break
                            if page >= int(data.get("total_pages") or 1):
                                break
                    except Exception:
                        break
    return out

FRANCHISE_COLLECTION_SEEDS = {
    "fast and furious": 9485,
    "john wick": 404609,
    "mission impossible": 87359,
    "the conjuring": 313086,
    "despicable me": 86066,
    "toy story": 10194,
    "harry potter": 1241,
    "lord of the rings": 119,
    "star wars": 10,
    "avengers": 86311,
    "spider-man": 531241,
    "batman": 263,
    "james bond": 645,
    "transformers": 8650,
    "jurassic park": 328,
    "pirates of the caribbean": 295,
    "stree": 1277064,
    "bhool bhulaiyaa": 1022164,
    "golmaal": 96871,
    "housefull": 173710,
    "dhoom": 96887,
    "tiger": 883862,
    "singham": 443741,
    "baahubali": 403374,
    "kgf": 858446,
    "pushpa": 1207949,
}


async def discover_trending_movies_one_by_one(max_pages: int = 25, limit: int = 500) -> list[dict]:
    """Fetches TMDB trending movies one by one."""
    if not TMDB_API_KEY:
        return []
    out: list[dict] = []
    seen: set[str] = set()
    cap_pages = max(1, min(int(max_pages or 25), 500))
    cap_limit = max(1, int(limit or 500))

    async with aiohttp.ClientSession() as session:
        async with TMDB_SEMAPHORE:
            for window in ("day", "week"):
                if len(out) >= cap_limit:
                    break
                for page in range(1, cap_pages + 1):
                    if len(out) >= cap_limit:
                        break
                    url = f"https://api.themoviedb.org/3/trending/movie/{window}?api_key={TMDB_API_KEY}&page={page}"
                    try:
                        async with session.get(url, timeout=15) as r:
                            if r.status != 200:
                                break
                            data = await r.json()
                            results = data.get("results") or []
                            if not results:
                                break
                            for it in results:
                                title = (it.get("title") or it.get("original_title") or "").strip()
                                if not title:
                                    continue
                                rel = (it.get("release_date") or "").strip()
                                yr = rel[:4] if len(rel) >= 4 else ""
                                key = f"{normalize_title_key(title)}:{yr}"
                                if key in seen:
                                    continue
                                seen.add(key)
                                out.append({
                                    "title": title,
                                    "year": yr,
                                    "release_date": rel,
                                    "tmdb_id": it.get("id"),
                                    "original_language": it.get("original_language") or "",
                                    "vote_average": it.get("vote_average") or 0,
                                })
                                if len(out) >= cap_limit:
                                    break
                            if page >= int(data.get("total_pages") or 1):
                                break
                    except Exception:
                        break
    return out


async def discover_franchise_movies_one_by_one(
    query: str,
    limit: int = 200,
    include_upcoming: bool = False,
) -> tuple[str, list[dict]]:
    """Resolves a franchise/collection and returns its released movies chronologically."""
    q = (query or "").strip()
    if not q or not TMDB_API_KEY:
        return q, []
    q_low = re.sub(r"\s+", " ", q.lower()).strip()
    col_id = FRANCHISE_COLLECTION_SEEDS.get(q_low)
    col_name = q.title()
    today_str = current_utc_date_str()

    async with aiohttp.ClientSession() as session:
        async with TMDB_SEMAPHORE:
            if not col_id:
                s_url = f"https://api.themoviedb.org/3/search/collection?api_key={TMDB_API_KEY}&query={quote(q)}"
                try:
                    async with session.get(s_url, timeout=15) as r:
                        if r.status == 200:
                            c_res = (await r.json()).get("results") or []
                            if c_res:
                                col_id = c_res[0].get("id")
                                col_name = c_res[0].get("name") or col_name
                except Exception:
                    pass

            if not col_id:
                m_url = f"https://api.themoviedb.org/3/search/movie?api_key={TMDB_API_KEY}&query={quote(q)}"
                try:
                    async with session.get(m_url, timeout=15) as r:
                        if r.status == 200:
                            m_res = (await r.json()).get("results") or []
                            for m in m_res[:5]:
                                mid = m.get("id")
                                if not mid:
                                    continue
                                d_url = f"https://api.themoviedb.org/3/movie/{mid}?api_key={TMDB_API_KEY}"
                                async with session.get(d_url, timeout=15) as dr:
                                    if dr.status == 200:
                                        det = await dr.json()
                                        btc = det.get("belongs_to_collection") or {}
                                        if btc.get("id"):
                                            col_id = btc["id"]
                                            col_name = btc.get("name") or col_name
                                            break
                except Exception:
                    pass

            if not col_id:
                return col_name, []

            c_url = f"https://api.themoviedb.org/3/collection/{col_id}?api_key={TMDB_API_KEY}"
            try:
                async with session.get(c_url, timeout=15) as r:
                    if r.status != 200:
                        return col_name, []
                    cdata = await r.json()
                    col_name = cdata.get("name") or col_name
                    parts = cdata.get("parts") or []
            except Exception:
                return col_name, []

    seen: set[str] = set()
    out: list[dict] = []
    for it in sorted(parts, key=lambda x: (x.get("release_date") or "9999-99-99")):
        title = (it.get("title") or it.get("original_title") or "").strip()
        if not title:
            continue
        rel = (it.get("release_date") or "").strip()
        if not include_upcoming and rel and rel > today_str:
            continue
        yr = rel[:4] if len(rel) >= 4 else ""
        key = f"{normalize_title_key(title)}:{yr}"
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "title": title,
            "year": yr,
            "release_date": rel,
            "tmdb_id": it.get("id"),
            "original_language": it.get("original_language") or "",
            "vote_average": it.get("vote_average") or 0,
        })
        if len(out) >= max(1, int(limit or 200)):
            break
    return col_name, out



async def auto_look_enqueue_one_by_one(
    movies: list[dict],
    source_tag: str = "discover",
    franchise_name: str = "",
    skip_existing: bool = True,
) -> dict:
    """Queues unique movies while avoiding uploaded and pending duplicates."""

    queued = 0
    skipped = 0
    queued_titles: list[str] = []
    queued_keys: set[str] = set()

    # Collect movies already waiting in TITLE_QUEUE.
    for entry in list(TITLE_QUEUE):
        try:
            spec = entry[0]
            old_title = (spec.get("title") or "").strip()
            old_year = (spec.get("year") or "").strip()

            if old_title:
                queued_keys.add(
                    f"{normalize_title_key(old_title)}:{old_year}"
                )
        except (TypeError, AttributeError, IndexError):
            continue

    for movie in movies or []:
        title = (movie.get("title") or "").strip()
        if not title:
            continue

        year = (movie.get("year") or "").strip()
        key = f"{normalize_title_key(title)}:{year}"

        # Avoid duplicate titles in this batch or pending queue.
        if key in queued_keys:
            skipped += 1
            continue

        queued_keys.add(key)

        if skip_existing:
            try:
                if is_already_in_any_channel(
                    title, "MOVIE", "ANY"
                ):
                    skipped += 1
                    continue
            except Exception as e:
                print(
                    f"Existing movie check warning: "
                    f"{redact_secrets(e)}"
                )

        job_spec = {
            "title": title,
            "year": year,
            "media_type": "movie",
            "all_qualities": True,
            "manual": True,
            "source_tag": source_tag,
            "franchise_name": franchise_name,
        }

        TITLE_QUEUE.append((job_spec, True))
        queued += 1

        if len(queued_titles) < 15:
            queued_titles.append(
                f"{title} ({year})" if year else title
            )

    if queued > 0 and not globals().get("CURRENT_PIPELINE_ACTIVE"):
        asyncio.create_task(process_queue())

    return {
        "checked": len(movies or []),
        "queued": queued,
        "skipped": skipped,
        "preview": queued_titles,
    }


async def run_one_by_one_movie_action(
    mode: str,
    query: str = "",
    limit: int = 15000,
    pages: int = 500,
) -> str:
    """Runs hindi, world, trending, or franchise one-by-one discovery and returns an HTML summary."""
    m = (mode or "").strip().lower()
    franchise_name = ""

    if m in ("hindi", "bollywood"):
        items = await discover_all_hindi_movies_one_by_one(max_pages=pages, limit=limit)
        label = "Bollywood / Hindi (Trending First + Max Catalog)"
        tag = "hindi_max"
    elif m in ("world", "global", "all"):
        items = await discover_world_movies_one_by_one(max_pages=pages, limit=limit)
        label = "Worldwide Movies (Max Catalog)"
        tag = "world_max"
    elif m == "trending":
        items = await discover_trending_movies_one_by_one(max_pages=pages, limit=limit)
        label = "Trending Movies"
        tag = "trending"
    elif m == "franchise":
        franchise_name, items = await discover_franchise_movies_one_by_one(query=query, limit=limit)
        label = f"Franchise: {franchise_name or query}"
        tag = "franchise"
    else:
        return f"❌ Unknown discovery mode: <code>{mode}</code>"

    if not items:
        return f"⚠️ No movies found for <b>{label}</b>."

    res = await auto_look_enqueue_one_by_one(items, source_tag=tag, franchise_name=franchise_name)
    preview_lines = "\n".join(f"{idx}. {t}" for idx, t in enumerate(res["preview"], start=1))
    extra = f"\n…and <b>{res['queued'] - len(res['preview'])}</b> more queued." if res["queued"] > len(res["preview"]) else ""
    return (
        f"🎬 <b>{label} — Queued One-by-One</b>\n"
        f"• Found: <b>{res['checked']}</b> | Queued: <b>{res['queued']}</b> | Skipped: <b>{res['skipped']}</b>\n\n"
        f"<b>First in Queue:</b>\n{preview_lines}{extra}"
    )

async def fetch_meta(title: str, target_year: int = None, force_type: str = None):
    global OMDB_CALL_DAY, OMDB_CALL_COUNT
    cleaned_lookup = clean_for_movie_lookup(title) or title
    clean = normalize_title_key(cleaned_lookup)
    if not target_year: target_year = extract_year_from_text(title)
    ck = f"v4:{clean}:{target_year or 'any'}:{force_type or 'any'}"
    if ck in META_CACHE: return META_CACHE[ck]
    dbc = get_db_cached_meta(ck)
    if dbc: META_CACHE[ck] = dbc; return dbc

    pub, yr, genres, lang, runtime, rating, plot, poster_url, backdrop_url, tmdb_id, alt_titles = cleaned_lookup.title(), target_year, [], "", "", "", "", "", "", None, []
    is_series = bool(force_type == "series" or re.search(r"\b(S\d{1,2}E\d{1,3}|S\d{1,2}|Season|E\d{1,3}|Episode)\b", title, re.I))
    today = current_utc_date_str()
    if OMDB_CALL_DAY != today: OMDB_CALL_DAY, OMDB_CALL_COUNT = today, 0

    async with aiohttp.ClientSession() as session:
        if TMDB_API_KEY and clean != "unknown":
            async with TMDB_SEMAPHORE:
                try:
                    ep = "tv" if force_type == "series" else ("movie" if force_type == "movie" else "multi")
                    async with session.get(f"https://api.themoviedb.org/3/search/{ep}?api_key={TMDB_API_KEY}&language=en-US&query={quote_plus(clean)}", timeout=5) as r:
                        if r.status == 200:
                            res = [x for x in ((await r.json()).get("results") or []) if ep != "multi" or x.get("media_type") in ("movie", "tv")]
                            hit = next((x for x in res if (not is_series or ep == "tv" or x.get("media_type") == "tv") and (not target_year or not (x.get("release_date") or x.get("first_air_date") or "")[:4].isdigit() or abs(target_year - int((x.get("release_date") or x.get("first_air_date"))[:4])) <= 1)), res[0] if res else None)
                            if hit:
                                tmdb_id, pub, lang = hit.get("id"), hit.get("title") or hit.get("name") or pub, hit.get("original_language", "")
                                rel = hit.get("release_date") or hit.get("first_air_date") or ""
                                if len(rel) >= 4 and rel[:4].isdigit(): yr = int(rel[:4])
                                if ep == "tv" or hit.get("media_type") == "tv": is_series = True
                                elif ep == "movie" or hit.get("media_type") == "movie": is_series = False
                                plot = (hit.get("overview") or "")[:260]
                                if hit.get("backdrop_path"): backdrop_url = f"https://image.tmdb.org/t/p/w780{hit['backdrop_path']}"
                                if hit.get("poster_path"): poster_url = f"https://image.tmdb.org/t/p/w500{hit['poster_path']}"
                                if hit.get("vote_average"): rating = f"{float(hit['vote_average']):.1f}/10"
                                genres = [TMDB_GENRE_MAP[g] for g in (hit.get("genre_ids") or []) if g in TMDB_GENRE_MAP]
                                orig_t = (hit.get("original_title") or hit.get("original_name") or "").strip()
                                if orig_t and orig_t.lower() != pub.lower():
                                    alt_titles.append(orig_t)
                                # Fetch official TMDB alternative titles (movies use 'titles', TV uses 'results')
                                if tmdb_id:
                                    mt_ep = "tv" if is_series else "movie"
                                    try:
                                        async with session.get(
                                            f"https://api.themoviedb.org/3/{mt_ep}/{tmdb_id}/alternative_titles?api_key={TMDB_API_KEY}",
                                            timeout=4,
                                        ) as ar:
                                            if ar.status == 200:
                                                ad = await ar.json()
                                                for item in (ad.get("titles") or ad.get("results") or [])[:25]:
                                                    at = (item.get("title") or "").strip()
                                                    if at and re.search(r"[A-Za-z]", at):
                                                        alt_titles.append(at)
                                    except Exception:
                                        pass
                except Exception: pass
        if OMDB_API_KEY and OMDB_CALL_COUNT < OMDB_DAILY_SAFE_LIMIT and clean != "unknown" and (not genres or not poster_url):
            try:
                OMDB_CALL_COUNT += 1
                async with session.get(f"https://www.omdbapi.com/?apikey={OMDB_API_KEY}&t={quote_plus(clean)}{f'&y={target_year}' if target_year else ''}", timeout=5) as r:
                    if r.status == 200:
                        d = await r.json()
                        if d.get("Response") == "True":
                            pub = d.get("Title") or pub
                            ym = re.search(r"\b(19\d\d|20\d\d)\b", d.get("Year", ""))
                            if ym: yr = yr or int(ym.group(1))
                            genres = genres or [g.strip() for g in (d.get("Genre") or "").split(",") if g.strip() and g.strip() != "N/A"]
                            if d.get("Runtime") and d.get("Runtime") != "N/A": runtime = d["Runtime"]
                            if d.get("imdbRating") and d.get("imdbRating") != "N/A": rating = f"{d['imdbRating']}/10"
                            if d.get("Plot") and d.get("Plot") != "N/A" and not plot: plot = d["Plot"][:260]
                            if d.get("Poster") and d["Poster"].startswith("http") and not poster_url: poster_url = d["Poster"]
                            if d.get("Type") == "series": is_series = True
            except Exception: pass

    if (not genres and not tmdb_id and not rating) and GEMINI_KEYS and len(title.strip()) >= 4:
        ai_m = await ask_gemini_json(f'Identify real movie/series from "{title}". JSON: {{"official_title":"","year":null,"genres":"","original_language":"en","is_series":false,"plot":""}}', cache_key=f"ident:{clean}")
        if isinstance(ai_m, dict) and ai_m.get("official_title"):
            if not tmdb_id: pub = ai_m["official_title"]
            if not yr and str(ai_m.get("year") or "").isdigit(): yr = int(ai_m["year"])
            if not genres and ai_m.get("genres"): genres = [g.strip() for g in str(ai_m["genres"]).split(",") if g.strip()]
            if not lang and ai_m.get("original_language"): lang = str(ai_m["original_language"]).lower()[:2]
            if not plot and ai_m.get("plot"): plot = str(ai_m["plot"])[:260]
            if ai_m.get("is_series"): is_series = True
            if TMDB_API_KEY and not poster_url and normalize_title_key(pub) != clean:
                async with aiohttp.ClientSession() as s2:
                    try:
                        async with s2.get(f"https://api.themoviedb.org/3/search/multi?api_key={TMDB_API_KEY}&query={quote_plus(pub)}", timeout=4) as r2:
                            if r2.status == 200:
                                h = next((x for x in ((await r2.json()).get("results") or []) if x.get("poster_path")), None)
                                if h: poster_url, tmdb_id = f"https://image.tmdb.org/t/p/w500{h['poster_path']}", h.get("id")
                    except Exception: pass

    dedup_alts = list(dict.fromkeys(a.strip() for a in alt_titles if a and a.strip()))[:18]
    res_d = {
        "title": normalize_title_key(pub), "public_title": pub, "year": yr,
        "genres": ", ".join(genres), "language": lang, "runtime": runtime,
        "rating": rating, "plot": plot, "poster_url": poster_url,
        "backdrop_url": backdrop_url, "tmdb_id": tmdb_id, "is_series": is_series,
        "alt_titles": dedup_alts,
    }
    META_CACHE[ck] = res_d; save_db_cached_meta(ck, res_d); return res_d

async def fetch_official_catalog(title: str) -> dict:
    clean, seasons_map, franchise = normalize_title_key(title), {}, []
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(f"https://api.tvmaze.com/singlesearch/shows?q={quote_plus(clean)}&embed=episodes", timeout=5) as r:
                if r.status == 200:
                    data = await r.json()
                    if score_title_match(data.get("name", ""), clean) >= 65.0:
                        for ep in data.get("_embedded", {}).get("episodes", []):
                            if ep.get("season") and ep.get("number") and int(ep["season"]) < 100: seasons_map.setdefault(int(ep["season"]), []).append(int(ep["number"]))
        except Exception: pass
        if TMDB_API_KEY and not seasons_map:
            async with TMDB_SEMAPHORE:
                try:
                    async with session.get(f"https://api.themoviedb.org/3/search/tv?api_key={TMDB_API_KEY}&query={quote_plus(clean)}", timeout=4) as sr:
                        if sr.status == 200:
                            tv = (await sr.json()).get("results") or []
                            hit = next((x for x in tv if score_title_match(x.get("name", ""), clean) >= 65.0), None)
                            if hit:
                                async with session.get(f"https://api.themoviedb.org/3/tv/{hit['id']}?api_key={TMDB_API_KEY}", timeout=4) as tr:
                                    if tr.status == 200:
                                        for s in (await tr.json()).get("seasons") or []:
                                            if (s.get("season_number") or 0) > 0 and (s.get("episode_count") or 0) > 0:
                                                seasons_map[int(s["season_number"])] = list(range(1, int(s["episode_count"]) + 1))
                except Exception: pass
    return {"seasons": seasons_map, "franchise_movies": franchise}

# ============================================================================
# 5. CAPTION BUILDER (EXACT PARITY FOR AMHARIC DUBBED), SERIES INDEX & HARVESTER
# ============================================================================
def format_size_human(b: int) -> str:
    if not b: return ""
    mb = b / (1024 * 1024)
    return f"{mb / 1024:.2f} GB" if mb >= 1024 else f"{mb:.1f} MB"

GENERIC_FN_RE = re.compile(r"^(?:media|video|document|file|vid_\d+|img_\d+|\d+)(?:\.[a-z0-9]{2,4})?$", re.I)
PROMO_LINE_RE = re.compile(r"^(?:join\s*:|for\s+more\b|channel\s*:|backup\s*:|share\b|@[a-z0-9_]+|https?://|t\.me/|powered\s+by\b)", re.I)

def _clean_spaced_media_tokens(s: str) -> str:
    s = re.sub(r"\bWEB\s+DL\b", "WEB-DL", s, flags=re.I)
    s = re.sub(r"\bH\s+(264|265)\b", r"H.\1", s, flags=re.I)
    s = re.sub(r"\bAAC\s*2\s+0\b", "AAC2.0", s, flags=re.I)
    s = re.sub(r"\bDDP?\s*5\s+1\b", "DDP5.1", s, flags=re.I)
    s = re.sub(r"\s+(?:mkv|mp4|avi|mov|webm|m4v)\s*$", "", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip()

def extract_real_filename(filename="", caption=""):
    cap_str = str(caption or "")
    m = re.search(r"File\s*Name\s*:\s*\r?\n?([^\r\n]+)", cap_str, re.I)
    if m and len(m.group(1).strip()) >= 4:
        return strip_uploader_and_junk(_clean_spaced_media_tokens(m.group(1).strip()))
    cap_lines = []
    for raw_ln in cap_str.splitlines():
        ln = raw_ln.strip()
        if not ln: continue
        if PROMO_LINE_RE.search(ln): break
        cap_lines.append(ln)
    cap_candidate = _clean_spaced_media_tokens(" ".join(cap_lines[:2])) if cap_lines else ""
    fn_str = _clean_spaced_media_tokens(str(filename or "").strip())
    fn_is_generic = (not fn_str) or bool(GENERIC_FN_RE.fullmatch(fn_str))
    cap_has_media_sig = bool(re.search(r"\b(?:S\d{1,2}E\d{1,3}|144p|240p|360p|480p|540p|720p|1080p|2160p|4K|WEB-?DL|BluRay|HDHub4u|H\.?26[45]|x26[45])\b", cap_candidate, re.I))
    if cap_candidate and (fn_is_generic or (cap_has_media_sig and not re.search(r"\b(?:S\d{1,2}E\d{1,3}|720p|1080p|480p)\b", fn_str, re.I))):
        return strip_uploader_and_junk(cap_candidate)
    return strip_uploader_and_junk(fn_str or cap_candidate or "Media.mkv")

AUDIO_LANG_PATTERNS = [
    (r"\b(?:english|eng)\b", "English"),
    (r"\b(?:hindi|hin)\b", "Hindi"),
    (r"\b(?:telugu|tel)\b", "Telugu"),
    (r"\b(?:tamil|tam)\b", "Tamil"),
    (r"\b(?:malayalam|mal|malylm)\b", "Malayalam"),
    (r"\b(?:kannada|kan)\b", "Kannada"),
    (r"\b(?:japanese|jap|jpn)\b", "Japanese"),
    (r"\b(?:korean|kor)\b", "Korean"),
    (r"\b(?:turkish|tur)\b", "Turkish"),
    (r"\b(?:spanish|spa|esp)\b", "Spanish"),
    (r"\b(?:french|fre|fra)\b", "French"),
    (r"\b(?:german|ger|deu)\b", "German"),
    (r"\b(?:italian|ita)\b", "Italian"),
    (r"\b(?:chinese|mandarin|cantonese|chi|zho)\b", "Chinese"),
    (r"\b(?:arabic|ara)\b", "Arabic"),
    (r"\b(?:russian|rus)\b", "Russian"),
    (r"\b(?:amharic|amh|ትርጉም|በትርጉም)\b", "Amharic"),
]
SUB_NOISE_LINE_RE = re.compile(
    r"(?:has\s+[a-z]+\s+subtitles?|subtitles?\s*:|💬|\b(?:no\s+esubs?|esubs?|msubs?|eng\s*subs?)\b|"
    r"latest\s+uploads|don'?t\s+miss|more\s+updates|join\s*:|@[a-z0-9_]+|https?://|t\.me/|auto-?delete|forward\s+it)",
    re.I,
)

def _extract_audio_langs_from_file_and_caption(rfn: str, raw_filename: str, caption: str, meta: dict) -> list:
    """Extracts audio languages from dedicated caption lines first (🔊, Audio List, Audio Track), then full filename + non-subtitle caption."""
    langs = []
    def _collect(text_chunk: str):
        for pat, name in AUDIO_LANG_PATTERNS:
            if re.search(pat, text_chunk or "", re.I) and name not in langs:
                langs.append(name)

    cap_str = str(caption or "")
    # 1. Dedicated audio lines inside caption (e.g. '🔊 English, Telugu', 'Audio Track: ...', 'Audio List:\n* AAC 2.0 — English')
    in_audio_list = False
    for raw_ln in cap_str.splitlines():
        ln = raw_ln.strip()
        if not ln:
            in_audio_list = False
            continue
        if re.match(r"^(?:audio\s*list|audio\s*tracks?|audios?)\s*:?$", ln, re.I):
            in_audio_list = True
            continue
        if in_audio_list:
            if ln.startswith(("*", "•", "-")):
                _collect(ln)
                continue
            in_audio_list = False
        if "🔊" in ln or re.match(r"^(?:audio(?:\s*(?:track|list|lang(?:uage)?))?|language)\s*:", ln, re.I):
            _collect(ln)
            if re.search(r"\boriginal\s*audio\b", ln, re.I):
                orig = ORIG_LANG_MAP.get((meta.get("language") or "").lower(), "English")
                if orig not in langs:
                    langs.append(orig)

    # 2. Scan raw filename + extracted real filename + non-subtitle/non-promo caption lines (e.g. '[Telugu (AAC 2.0) + English]')
    safe_cap_lines = []
    for raw_ln in cap_str.splitlines():
        ln = raw_ln.strip()
        if not ln or PROMO_LINE_RE.search(ln):
            continue
        # Strip subtitle fragments from the line so 'Has English subtitles' never becomes English audio
        ln_no_sub = re.sub(r"has\s+[a-z]+\s+subtitles?", " ", ln, flags=re.I)
        ln_no_sub = re.sub(r"\b(?:english|eng|hindi|arabic|spanish|french)\s+sub(?:title|titles|s)?\b", " ", ln_no_sub, flags=re.I)
        if not SUB_NOISE_LINE_RE.match(ln_no_sub.strip()):
            safe_cap_lines.append(ln_no_sub)

    _collect(f"{raw_filename or ''}\n{rfn or ''}\n" + "\n".join(safe_cap_lines[:6]))

    if not langs:
        langs.append(ORIG_LANG_MAP.get((meta.get("language") or "").lower(), "English"))
    return langs

def extract_tech_specs(filename="", caption="", file_size_bytes=0, meta=None, amharic_dubbed: bool = False):
    meta = meta or {}
    rfn = extract_real_filename(filename, caption)
    full = f"{filename or ''}\n{rfn}\n{caption or ''}"
    qual = extract_resolution_tag(full, (ACTIVE_JOB or {}).get("res_tag", ""))
    source = next(
        (lbl for pat, lbl in [
            (r"\b(?:blu-?ray|bdrip|brrip|bd)\b", "BluRay"),
            (r"\bweb[\s\-]?dl\b", "WEB-DL"),
            (r"\bwebrip\b", "WEBRip"),
            (r"\bhdrip\b", "HDRip"),
            (r"\bdvdrip\b", "DVDRip"),
        ] if re.search(pat, full, re.I)),
        "",
    )
    codec = (
        "HEVC x265" if re.search(r"\b(x265|h[\.\s]?265|hevc)\b", full, re.I)
        else ("AV1/VP9" if re.search(r"\b(av1|vp9)\b", full, re.I) else "x264")
    )
    if re.search(r"\b10\s*-?bit\b", full, re.I) and "10-Bit" not in codec:
        codec += " 10-Bit"
    ac = (
        "Dolby Atmos 5.1" if re.search(r"\batmos\b", full, re.I)
        else ("DDP 5.1 (6CH)" if re.search(r"\b(?:6ch|ddp\s*5[\.\s]1|eac3\s*5[\.\s]1|5[\.\s]1)\b", full, re.I)
        else ("AC3 5.1" if re.search(r"\bac3\b", full, re.I)
        else ("AAC 5.1" if re.search(r"\baac\s*5[\.\s]1\b", full, re.I) else "AAC 2.0")))
    )
    dur_m = re.search(r"Duration\s*:\s*([^\r\n]+)", full, re.I) or re.search(r"⏳\s*(\d{1,2}:\d{2}(?::\d{2})?)", full)

    no_sub_re = re.compile(r"\b(?:no\s+esubs?|no\s+subs?|no\s+subtitles?|without\s+subtitles?|none|n/?a)\b", re.I)
    sub_langs = []
    explicit_no_subs = False

    # 1. Inspect dedicated subtitle lines first (e.g. '💬 English', '💬 English, Arabic', '💬 ESUB', '💬 No ESubs', 'Subtitles: English')
    for raw_ln in str(caption or "").splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        m_sub_ln = re.match(r"^(?:💬\s*|subtitles?\s*:\s*|subs?\s*:\s*)(.+)$", ln, re.I)
        if not m_sub_ln:
            m_has = re.search(r"Has\s+([A-Za-z,\s]+?)\s+subtitles?", ln, re.I)
            if m_has:
                m_sub_ln = m_has
        if not m_sub_ln:
            continue
        val = m_sub_ln.group(1).strip()
        if not val or val in ("-", "—") or no_sub_re.search(val):
            explicit_no_subs = True
            continue
        for pat, lname in AUDIO_LANG_PATTERNS:
            if re.search(pat, val, re.I) and lname not in sub_langs:
                sub_langs.append(lname)
        if not sub_langs:
            if re.search(r"\b(?:msubs?|multi\s*subs?|multi)\b", val, re.I):
                sub_langs.append("Multi-Language")
            elif re.search(r"\b(?:esubs?|eng\s*subs?|soft\s*subs?|hard\s*subs?|subbed|yes)\b", val, re.I):
                sub_langs.append("English")

    # 2. Fallback to filename/caption tags if no dedicated subtitle line was present
    if not sub_langs and not explicit_no_subs:
        if no_sub_re.search(full):
            explicit_no_subs = True
        elif re.search(r"\b(?:msubs?|multi\s*subs?)\b", full, re.I):
            sub_langs.append("Multi-Language")
        elif re.search(r"\b(?:esubs?|eng\s*subs?|subbed|soft\s*subs?|hard\s*subs?|\[sub\])\b", full, re.I):
            sub_langs.append("English")

    has_subs = bool(sub_langs) and not explicit_no_subs
    sub_lang = ", ".join(sub_langs[:3]) if has_subs else ""

    if amharic_dubbed:
        return {
            "real_filename": rfn, "quality": qual or "HD", "raw_quality": qual, "source": source,
            "codec": codec, "audio_mode": "Amharic Dubbed (በትርጉም)", "audio_tier": 2,
            "size_str": format_size_human(file_size_bytes), "duration": dur_m.group(1).strip() if dur_m else "",
            "for_tv": bool("x264" in codec), "has_subtitles": has_subs, "sub_lang": sub_lang,
            "audio_lines": ["* Amharic Dubbed (በትርጉም)"],
        }

    langs = _extract_audio_langs_from_file_and_caption(rfn, filename, caption, meta)
    tier = extract_audio_tier(full, len(langs))
    mode = (
        f"Multi Audio ({', '.join(langs[:5])})" if tier == 3
        else (f"Dual Audio ({' + '.join(langs[:2])})" if tier == 2 else f"{langs[0]} ({ac})")
    )
    return {
        "real_filename": rfn, "quality": qual or "HD", "raw_quality": qual, "source": source,
        "codec": codec, "audio_mode": mode, "audio_tier": tier,
        "size_str": format_size_human(file_size_bytes), "duration": dur_m.group(1).strip() if dur_m else "",
        "for_tv": bool("x264" in codec), "has_subtitles": has_subs, "sub_lang": sub_lang,
        "audio_lines": [f"* {ac} — {l}" for l in langs],
    }

class _SafeTemplateDict(dict):
    def __missing__(self, key):
        return ""

def _get_live_caption_template() -> str:
    try:
        conn = sqlite3.connect("storage_index.db")
        row = conn.execute("SELECT pref_value FROM owner_preferences WHERE pref_key='caption_template'").fetchone()
        conn.close()
        if row and row[0] and "{" in row[0]:
            return row[0]
    except Exception:
        pass
    return ""

def _esc_html(val: str) -> str:
    return str(val or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def extract_exact_episode_title(raw_fn: str, pub_title: str = "") -> str:
    """Extracts the exact episode title from filenames like '01 - First Kiss.mkv' while stripping channel/tech junk."""
    s = strip_uploader_and_junk(str(raw_fn or ""))
    if not s:
        return ""
    s = re.sub(
        r"[\[\(][^\]\)]*(?:144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|4k|x264|x265|hevc|h\.?26[45]|"
        r"10bit|8bit|dual|multi|sub|dub|esub|msub|aac|ddp|bluray|web-?dl|webrip|hdrip|eng|jap|jpn|hin|mkv|mp4)[^\]\)]*[\]\)]",
        " ", s, flags=re.I
    )
    s = re.sub(r"^\s*\[[^\]]{1,24}\]\s*", "", s)
    s = re.sub(r"[\[\(]\s*[\]\)]", " ", s)
    if s.count(".") >= 2 and " " not in s[:20]:
        s = s.replace(".", " ")
    s = re.sub(r"\s+", " ", s.replace("_", " ")).strip()

    cand = ""
    m_after = re.search(
        r"(?:\bS0*\d{1,2}\s*[\.\-_ ]*E0*\d{1,4}\b|\b(?:Episode|Ep\.?)\s*0*\d{1,4}\b|\s[\-–—]\s*0*\d{1,4}\b)\s*(?:[\-–—:·•]\s*|\s+)(.+)$",
        s, re.I
    )
    if m_after:
        cand = m_after.group(1).strip()
    elif not STRICT_SERIES_RE.search(s):
        m_lead = re.match(r"^\s*0*(\d{1,4})\s*(?:[\-–—:]|\.)\s+(.+)$", s)
        if m_lead:
            ln = int(m_lead.group(1))
            if 1 <= ln <= 2500 and not (1800 <= ln <= 2039):
                cand = m_lead.group(2).strip()
    if not cand:
        return ""

    cand = re.sub(
        r"\b(?:144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|4k|8k|"
        r"x264|x265|hevc|h\.?26[45]|av1|vp9|10\s*-?bit|8\s*-?bit|"
        r"dual(?:\s*aud(?:io)?)?|multi(?:\s*aud(?:io)?)?|esub|msub|sub(?:bed|titles?)?|dub(?:bed)?|"
        r"blu-?ray|bdrip|brrip|web-?dl|webrip|hdrip|dvdrip|aac\d*|ddp\d*|flac|6ch|2ch|"
        r"uncensored|uncut|remastered|v\d)\b.*$",
        "", cand, flags=re.I
    )
    cand = re.sub(r"[\[\(\{].*$", "", cand).strip(" -–—:·•.|_")
    cand = re.sub(r"\s+", " ", cand).strip()
    if not cand or len(cand) < 2 or cand.isdigit():
        return ""
    if pub_title:
        nk_cand, nk_pub = normalize_title_key(cand), normalize_title_key(pub_title)
        if nk_cand == nk_pub or (nk_cand and nk_pub and nk_cand in (nk_pub, re.sub(r"^the\s+", "", nk_pub))):
            return ""
        m_dup = re.match(rf"^{re.escape(pub_title)}\s*[\-–—:·•]\s*(.+)$", cand, re.I)
        if m_dup:
            cand = m_dup.group(1).strip()
            if not cand or len(cand) < 2:
                return ""
    return cand


CHANNEL_PREFIX_RE = re.compile(
    r"^(?:\s*(?:@[A-Za-z0-9_]+[\s._\-:]*|\[[^\]]{1,24}\][\s._\-:]*|"
    r"(?:FBM_HW|FBM|CF|MFA|CC|SO|AE|PSA|YTS|RARBG|PAHE|T4TSA|DFBC|TOONWORLD4ALL|"
    r"KATMOVIEHD|VEGAMOVIES|MOVIESMOD|FILMYZILLA|HDHUB4U|Hislordship)[\s._\-:]+))+",
    re.I,
)
STRICT_SERIES_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:S0*(\d{1,2})\s*[\.\-_ ]*E0*(\d{1,4})(?!\d)|"
    r"S0*(\d{1,2})\s*[\-–—]\s*0*(\d{1,4})(?![0-9pP])(?=\D|$)|"
    r"(\d{1,2})x0*(\d{1,4})(?!\d)|"
    r"Season\s*0*(\d{1,2})\s*(?:Episode|Ep\.?)\s*0*(\d{1,4}))(?![A-Za-z0-9])",
    re.I,
)
MOVIE_RIP_SIGNAL_RE = re.compile(
    r"\b(?:Blu-?Ray|BDRip|BRRip|WEB-?DL|WEBRip|HDRip|DVDRip|REMUX|CAMRip|HDTS|IMAX|EXTENDED|UNRATED)\b",
    re.I,
)
RELEASE_CUT_RE = re.compile(
    r"\b(?:144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|4K|UHD|8K|"
    r"Blu-?Ray|BDRip|BRRip|WEB-?DL|WEBRip|HDRip|DVDRip|CAMRip|HDTS|REMUX|"
    r"x264|x265|H\.?26[45]|HEVC|AV1|VP9|10bit|8bit|HDR10\+?|HDR|DV|"
    r"AAC\d*(?:\.\d)?|DDP?\d*(?:\.\d)?|AC3|Atmos|DTS|FLAC|6CH|2CH|"
    r"Dual[\s.]*Aud(?:io)?|Multi[\s.]*Aud(?:io)?|ESub|MSub|UNCUT|EXTENDED|"
    r"REMASTERED|PROPER|REPACK|NF|AMZN|DSNP|HMAX|ATVP|\d+(?:\.\d+)?[GM]B)\b.*$",
    re.I,
)

async def extract_verified_media_identity(
    raw_filename: str = "",
    raw_caption: str = "",
    file_size_bytes: int = 0,
    duration_seconds: int = 0,
    hint_media_type: str = None,
    hint_season: str = None,
) -> dict:
    """Website-aligned title + year + media-type extractor (prevents movie->series misclassification)."""
    src_fn = extract_real_filename(raw_filename, raw_caption)
    comb = f"{src_fn}\n{raw_caption or ''}"

    s = re.sub(r"\.(?:mkv|mp4|avi|mov|wmv|flv|webm|m4v)$", "", src_fn, flags=re.I).strip()
    s = CHANNEL_PREFIX_RE.sub("", s).strip()
    s = re.sub(r"https?://\S+|t\.me/\S+|@[A-Za-z0-9_]+", " ", s)
    s = re.sub(r"[._]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()

    ep_tag = "MOVIE"
    m_se = STRICT_SERIES_RE.search(comb)
    if m_se:
        s_num = int(m_se.group(1) or m_se.group(3) or m_se.group(5) or m_se.group(7))
        e_num = int(m_se.group(2) or m_se.group(4) or m_se.group(6) or m_se.group(8))
        ep_tag = f"S{s_num:02d}E{e_num:02d}"
    else:
        m_ep_word = re.search(
            r"(?<![A-Za-z0-9])(?:(?:Episode|Ep\.?)[\s._\-]*0*(\d{1,4})|E(?=\d{2,4}(?![A-Za-z0-9]))0*(\d{1,4}))(?![A-Za-z0-9])",
            comb, re.I,
        )
        m_s_word = re.search(r"(?<![A-Za-z0-9])(?:Season|S)[\s._\-]*0*(\d{1,2})(?![A-Za-z0-9])", comb, re.I)
        has_movie_year = bool(re.search(r"(?:^|\s|\(|\[)(19[5-9]\d|20[0-3]\d)(?:\)|\]|\s|$)", s))
        has_movie_rip = bool(MOVIE_RIP_SIGNAL_RE.search(comb))
        is_long_feature = bool(duration_seconds and duration_seconds >= 4500)

        m_lead_ep = re.match(r"^\s*0*(\d{1,4})\s*(?:\.\s+|\s*[\-–—:]\s+)[A-Za-z'\"(]", src_fn.strip())
        if m_ep_word and not is_long_feature:
            ep_v = int(m_ep_word.group(1) or m_ep_word.group(2))
            sn = int(m_s_word.group(1)) if m_s_word else (int(hint_season[1:]) if hint_season and hint_season[1:].isdigit() else 1)
            ep_tag = f"S{sn:02d}E{ep_v:02d}"
        elif m_lead_ep and not is_long_feature and not (has_movie_year and has_movie_rip and not m_s_word):
            ln = int(m_lead_ep.group(1))
            if 1 <= ln <= 2500 and not (1950 <= ln <= 2039):
                sn = int(m_s_word.group(1)) if m_s_word else (int(hint_season[1:]) if hint_season and hint_season[1:].isdigit() else 1)
                ep_tag = f"S{sn:02d}E{ln:02d}"
        elif hint_media_type == "series" and not (has_movie_year and has_movie_rip and not m_s_word):
            lep = detect_loose_episode_num(s, allow_unpadded=True)
            if lep is not None:
                sn = int(m_s_word.group(1)) if m_s_word else (int(hint_season[1:]) if hint_season and hint_season[1:].isdigit() else 1)
                ep_tag = f"S{sn:02d}E{lep:02d}"

    is_series = ep_tag != "MOVIE"
    media_type = "series" if is_series else "movie"

    year = None
    title_part = s
    if is_series:
        title_part = re.split(
            r"\b(?:S0*\d{1,2}\s*E0*\d{1,4}|\d{1,2}x0*\d{1,4}|Season\s*0*\d{1,2}|Ep(?:isode)?\.?\s*0*\d{1,4})\b",
            title_part, maxsplit=1, flags=re.I,
        )[0]
    else:
        yr_matches = list(re.finditer(r"[\(\[]?\b(19[5-9]\d|20[0-3]\d)\b[\)\]]?", title_part))
        for ym in reversed(yr_matches):
            prefix = title_part[:ym.start()].strip(" -–—:([")
            if len(prefix) >= 2:
                year = int(ym.group(1))
                title_part = prefix
                break

    title_part = RELEASE_CUT_RE.sub("", title_part)
    title_part = re.sub(r"[\(\[\{]\s*[\)\]\}]", " ", title_part)
    title_part = re.sub(r"\s*-\s*[A-Za-z0-9]{2,14}$", "", title_part)
    title_part = re.sub(r"\s+", " ", title_part).strip(" -–—:·•|")

    if title_part.lower() in FRANCHISE_ALIASES:
        title_part = FRANCHISE_ALIASES[title_part.lower()]

    meta = await fetch_meta(title_part, target_year=year, force_type=media_type)
    pub = (meta.get("public_title") or "").strip()
    match_score = score_title_match(pub, title_part, target_year=year, expected_media_type=media_type)

    if match_score < 70.0 and GEMINI_KEYS:
        ai = await ask_gemini_json(
            f'Extract exact official {media_type} title and release year from filename "{raw_filename}" '
            f'and caption "{(raw_caption or "")[:200]}". '
            f'Return JSON: {{"official_title":"","year":null,"media_type":"{media_type}"}}',
            cache_key=f"advtitle:{normalize_title_key(src_fn)}:{media_type}",
        )
        if isinstance(ai, dict) and ai.get("official_title"):
            ai_yr = int(ai["year"]) if str(ai.get("year") or "").isdigit() else year
            ai_mt = "series" if ai.get("media_type") == "series" and is_series else media_type
            meta2 = await fetch_meta(ai["official_title"], target_year=ai_yr, force_type=ai_mt)
            if score_title_match(meta2.get("public_title", ""), ai["official_title"], ai_yr, ai_mt) >= 70.0:
                meta = meta2
                year = meta.get("year") or ai_yr
                pub = meta["public_title"]

    if not pub or score_title_match(pub, title_part, year, media_type) < 60.0:
        meta = dict(meta)
        meta["public_title"] = title_part.title() if title_part else "Unknown"
        meta["title"] = normalize_title_key(meta["public_title"])
        meta["year"] = year
        meta["is_series"] = is_series

    qd = parse_quality_descriptor(comb) or {}
    return {
        "official_title": meta["public_title"],
        "clean_title": normalize_title_key(meta["public_title"]),
        "year": meta.get("year") or year,
        "media_type": media_type,
        "ep_tag": ep_tag,
        "tmdb_id": meta.get("tmdb_id"),
        "quality": qd.get("resolution") or extract_resolution_tag(comb, "STD"),
        "codec": qd.get("codec") or "",
        "source": qd.get("source") or "",
        "languages": qd.get("languages") or [],
        "audio_tier": qd.get("audio_tier", 1),
        "file_size_bytes": int(file_size_bytes or 0),
        "meta": meta,
    }

def _format_duration_hr_min(dur_str: str = "", duration_sec: int = 0) -> str:
    if duration_sec and duration_sec > 0:
        total_min = max(1, round(duration_sec / 60))
        hrs, mins = divmod(total_min, 60)
        return f"{hrs}hr {mins}min" if hrs else f"{mins}min"
    s = str(dur_str or "").strip()
    if not s:
        return ""
    m_hm = re.search(r"(?:(\d+)\s*h(?:r|rs|our|ours)?\s*)?(?:(\d+)\s*m(?:in|ins)?)", s, re.I)
    if m_hm and (m_hm.group(1) or m_hm.group(2)):
        h, m = int(m_hm.group(1) or 0), int(m_hm.group(2) or 0)
        return f"{h}hr {m}min" if h else f"{m}min"
    m_col = re.match(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$", s)
    if m_col:
        h, m = int(m_col.group(1)), int(m_col.group(2))
        return f"{h}hr {m}min" if h else f"{m}min"
    m_min = re.search(r"\b(\d{2,3})\s*min\b", s, re.I)
    if m_min:
        h, m = divmod(int(m_min.group(1)), 60)
        return f"{h}hr {m}min" if h else f"{m}min"
    return s

def _parse_duration_seconds(dur_str: str = "") -> int:
    s = str(dur_str or "").strip()
    if not s:
        return 0
    m_hm = re.search(r"(?:(\d+)\s*h(?:r|rs|our|ours)?\s*)?(?:(\d+)\s*m(?:in|ins)?)", s, re.I)
    if m_hm and (m_hm.group(1) or m_hm.group(2)):
        return int(m_hm.group(1) or 0) * 3600 + int(m_hm.group(2) or 0) * 60
    m_col = re.match(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$", s)
    if m_col:
        return int(m_col.group(1)) * 3600 + int(m_col.group(2)) * 60 + int(m_col.group(3) or 0)
    return 0

def _build_release_filename(
    pub_title: str,
    year=None,
    ep_tag: str = "MOVIE",
    raw_fn: str = "",
    raw_cap: str = "",
    file_size_bytes: int = 0,
    sp: dict = None,
) -> str:
    sp = sp or {}
    ext_m = re.search(r"\.(mkv|mp4|avi|mov|webm|m4v)$", str(raw_fn or "").strip(), re.I)
    ext = ext_m.group(1).lower() if ext_m else "mkv"

    title_norm = _to_ascii_bot_query(pub_title or "Media", expand_macrons=True) if not re.search(r"[\u1200-\u137F]", str(pub_title or "")) else str(pub_title or "Media")
    title_clean = re.sub(r"[^A-Za-z0-9\u1200-\u137F'&\-\s]+", " ", title_norm).strip()
    title_dots = re.sub(r"\s+", ".", title_clean).strip(".")

    comb = f"{raw_fn or ''} {raw_cap or ''}"
    res = (sp.get("raw_quality") or extract_resolution_tag(comb, "") or "").lower()
    source = sp.get("source") or ""
    if not source:
        for pat, lbl in [
            (r"\b(?:blu-?ray|bdrip|brrip)\b", "BluRay"),
            (r"\bweb-?dl\b", "WEB-DL"),
            (r"\bwebrip\b", "WEBRip"),
            (r"\bhdrip\b", "HDRip"),
        ]:
            if re.search(pat, comb, re.I):
                source = lbl
                break

    if re.search(r"\b(?:x265|h\.?265|hevc)\b", comb, re.I):
        codec = "x265.HEVC"
    elif re.search(r"\b(?:x264|h\.?264|avc)\b", comb, re.I):
        codec = "x264"
    else:
        codec = ""

    size_tok = ""
    if ep_tag == "MOVIE" and file_size_bytes and file_size_bytes > 0:
        mb = file_size_bytes / (1024 * 1024)
        size_tok = f"{mb / 1024:.2f}GB" if mb >= 1024 else f"{round(mb)}MB"

    if ep_tag and ep_tag != "MOVIE":
        parts = [title_dots, ep_tag.upper(), res, source, codec]
    else:
        parts = [title_dots, str(year) if year else "", res, source, size_tok, codec]

    base = re.sub(r"\.{2,}", ".", ".".join(p for p in parts if p)).strip(".")
    return f"{base}.{ext}"

def build_clean_episode_caption(
    pub_title: str,
    ep_tag: str,
    res_tag: str = "",
    codec: str = "",
    audio_tier: int = 1,
    raw_fn: str = "",
    is_anime: bool = False,
    arc_title: str = "",
    raw_caption: str = "",
    ep_title: str = "",
) -> str:
    """Monospace reference caption: release filename + unique official Episode Title + verified Arc title."""
    rel_fn = _build_release_filename(
        pub_title=pub_title,
        ep_tag=ep_tag,
        raw_fn=raw_fn,
        raw_cap=f"{raw_caption} {res_tag} {codec}",
        sp={"raw_quality": res_tag},
    )
    ep_num = 0
    if pub_title and ep_tag and ep_tag != "MOVIE":
        m_ep = re.match(r"^(S\d{2})E(\d{1,4})$", ep_tag.upper().strip())
        if m_ep:
            sc_l, ep_num = m_ep.group(1), int(m_ep.group(2))
            slug_l = make_slug_key(normalize_title_key(pub_title))
            if not ep_title:
                ep_title = lookup_episode_title(slug_l, sc_l, ep_num) or extract_exact_episode_title(raw_fn, pub_title)
            if not arc_title:
                arc_title = lookup_episode_arc_label(slug_l, sc_l, ep_num)

    lines = [f"<code>{_esc_html(rel_fn)}</code>"]
    if ep_title and not GENERIC_EP_TITLE_RE.fullmatch(ep_title.strip()):
        ep_lbl = f"Ep {ep_num}: {ep_title}" if ep_num > 0 else ep_title
        lines.append(f"<code>{_esc_html(ep_lbl)}</code>")
    if arc_title:
        lines.append(f"<code>Arc: {_esc_html(arc_title)}</code>")
    return "\n".join(lines)

def build_final_caption(
    filename,
    caption,
    meta=None,
    file_size_bytes=0,
    ep_tag="MOVIE",
    amharic_dubbed: bool = False,
    duration_seconds: int = 0,
):
    """Exact reference caption format for Series (clean release filename) and Movies (File Name + Duration + Bitrate + checks + Audio List)."""
    meta = meta or {}
    sp = extract_tech_specs(filename, caption, file_size_bytes, meta, amharic_dubbed=amharic_dubbed)
    pub_title = meta.get("public_title") or normalize_title_key(filename).title()
    pub_year = meta.get("year") or extract_year_from_text(filename)

    if ep_tag and ep_tag != "MOVIE":
        real_res = sp["raw_quality"] or extract_resolution_tag(f"{filename} {caption}", "")
        real_codec = (
            "x265" if re.search(r"\b(?:x265|h\.?265|hevc)\b", f"{filename} {caption}", re.I)
            else ("x264" if re.search(r"\b(?:x264|h\.?264|avc)\b", f"{filename} {caption}", re.I) else "")
        )
        return build_clean_episode_caption(
            pub_title=pub_title,
            ep_tag=ep_tag,
            res_tag=real_res,
            codec=real_codec,
            audio_tier=sp["audio_tier"],
            raw_fn=filename or sp["real_filename"],
            raw_caption=caption or "",
        )

    rel_fn = _build_release_filename(
        pub_title=pub_title,
        year=pub_year,
        ep_tag="MOVIE",
        raw_fn=filename or sp["real_filename"],
        raw_cap=caption or "",
        file_size_bytes=file_size_bytes,
        sp=sp,
    )
    dur_raw = sp.get("duration") or meta.get("runtime", "")
    dur_sec = duration_seconds or _parse_duration_seconds(dur_raw)
    dur_fmt = _format_duration_hr_min(dur_raw, dur_sec)

    br_m = re.search(r"Video\s*Bitrate\s*:\s*(\d+\s*kbps)", str(caption or ""), re.I)
    if br_m:
        bitrate_str = br_m.group(1).lower()
    elif file_size_bytes and dur_sec > 60:
        kbps = max(200, int((file_size_bytes * 8) / (dur_sec * 1000)))
        bitrate_str = f"{kbps} kbps"
    else:
        bitrate_str = ""

    lines = ["<b>File Name:</b>", f"<code>{_esc_html(rel_fn)}</code>", ""]
    if dur_fmt:
        lines.append(f"<b>Duration:</b> {_esc_html(dur_fmt)}")
    if bitrate_str:
        lines.append(f"<b>Video Bitrate:</b> {_esc_html(bitrate_str)}")

    checks = []
    if sp.get("for_tv"):
        checks.append("✅ Can be played on TV")
    if sp.get("has_subtitles"):
        checks.append(f"✅ Has {sp.get('sub_lang') or 'English'} subtitles")

    if checks:
        lines.append("")
        lines.extend(checks)

    audio_lines = sp.get("audio_lines") or []
    if audio_lines:
        lines.extend(["", "<b>Audio List:</b>"])
        lines.extend(audio_lines[:8])

    return "\n".join(lines)


def detect_category(filename, caption, meta, amharic_dubbed: bool = False):
    if amharic_dubbed: return "amharic_dubbed"
    meta = meta or {}
    g_low, lang, fn_low = (meta.get("genres") or "").lower(), (meta.get("language") or "").lower(), f"{filename or ''} {caption or ''}".lower()
    if re.search(r"በትርጉም|ትርጉም|hindi_amharic|amharic\s*dub", fn_low) and lang != "am": return "amharic_dubbed"
    yr, ch_map = meta.get("year") or extract_year_from_text(filename), load_all_channels_from_db()
    if re.search(r"\b(anime|demon slayer|solo leveling|jujutsu|naruto|one piece|bleach|attack on titan|blue lock)\b", f"{fn_low} {meta.get('public_title','').lower()}") or ("animation" in g_low and lang == "ja"): return "anime"
    if lang == "zh" and "chinese_donghua" in ch_map: return "chinese_donghua"
    if "animation" in g_low: return "animation"
    if not MOVIES_ONLY and (meta.get("is_series") or re.search(r"\b(S\d{1,2}\s*E\d{1,3}|Season\s*\d+|Episode\s*\d+|EP\.?\s*\d+)\b", fn_low, re.I)): return "series"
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

PLAIN_BRAND_MARKUP = {"inline_keyboard": [[
    {"text": "Series", "url": "https://t.me/thebackroomseries"},
    {"text": "Anime", "url": "https://t.me/thebackroomanime"},
    {"text": "Movies", "url": "https://t.me/thebackroommovies"}
]]}
PLAIN_BRAND_WITH_WEB_MARKUP = {"inline_keyboard": [
    [
        {"text": "Series", "url": "https://t.me/thebackroomseries"},
        {"text": "Anime", "url": "https://t.me/thebackroomanime"},
        {"text": "Movies", "url": "https://t.me/thebackroommovies"}
    ],
    [{"text": "🌐 WEBSITE 🌐", "url": (WEB_API_URL or "https://thebackroom.lol")}]
]}

def _queue_button_repair(channel_id: int, message_id: int, is_series: bool, err: str = "", attempts: int = 1):
    delay = min(1800, (2 ** min(attempts, 6)) * 10)
    conn = sqlite3.connect("storage_index.db", timeout=30.0)
    conn.execute(
        "INSERT INTO pending_button_repairs (channel_id, message_id, is_series, attempts, next_retry_at, last_error) "
        "VALUES (?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(channel_id, message_id) DO UPDATE SET "
        "attempts=excluded.attempts, next_retry_at=excluded.next_retry_at, last_error=excluded.last_error",
        (int(channel_id), int(message_id), int(bool(is_series)), int(attempts), time.time() + delay, str(err)[:200]),
    )
    conn.commit()
    conn.close()

async def _attach_green_buttons_reliable(dest_channel: int, message_id: int, is_series: bool = False, queue_on_fail: bool = True) -> bool:
    """Attaches inline buttons with propagation retries, 429 backoff, auto-promote, style fallback, and persistent retry queue."""
    if not dest_channel or not message_id:
        return False

    ordered_tokens = []
    primary = pick_bot_for_role("series" if is_series else "movies").get("token")
    for tok in [primary, WEBSITE_BOT_TOKEN, STORE_BOT_TOKEN] + [b.get("token") for b in BOT_POOL]:
        if tok and tok not in ordered_tokens:
            ordered_tokens.append(tok)
    if not ordered_tokens:
        return False

    promoted_once = False
    last_err = ""
    async with aiohttp.ClientSession() as session:
        for attempt in range(3):
            await asyncio.sleep(0.6 if attempt == 0 else (1.5 * attempt))
            need_promote = False
            transient_prop = False
            for tok in ordered_tokens:
                for markup in (GREEN_BOT_API_MARKUP, PLAIN_BRAND_WITH_WEB_MARKUP, PLAIN_BRAND_MARKUP):
                    try:
                        async with session.post(
                            f"https://api.telegram.org/bot{tok}/editMessageReplyMarkup",
                            data={
                                "chat_id": dest_channel,
                                "message_id": message_id,
                                "reply_markup": json.dumps(markup)
                            },
                            timeout=10
                        ) as r:
                            res = await r.json()
                            if res.get("ok"):
                                return True
                            desc = (res.get("description") or "").lower()
                            last_err = desc
                            if "message is not modified" in desc:
                                return True
                            if r.status == 429:
                                wait_s = int(((res.get("parameters") or {}).get("retry_after")) or 3)
                                await asyncio.sleep(min(wait_s + 1, 20))
                                continue
                            if any(k in desc for k in ("message to edit not found", "message_id_invalid")):
                                transient_prop = True
                                break
                            if any(k in desc for k in ("not enough rights", "chat not found", "not a member", "kicked", "administrator", "forbidden")):
                                need_promote = True
                                break
                            if "style" in desc or "reply markup" in desc or "button" in desc:
                                continue
                            break
                    except Exception as e:
                        last_err = str(e)
                        break
            if need_promote and not promoted_once:
                promoted_once = True
                await promote_all_bots_in_channel(dest_channel)
                await asyncio.sleep(1.2)
                continue
            if transient_prop:
                continue
            break

    if queue_on_fail:
        _queue_button_repair(dest_channel, message_id, is_series, last_err, attempts=1)
    print(f"⚠️ Queued button repair for channel {dest_channel} msg {message_id}: {last_err}")
    return False

async def button_repair_worker():
    """Background worker retrying any post whose inline buttons failed due to rate limits or permissions."""
    await asyncio.sleep(12.0)
    while True:
        try:
            conn = sqlite3.connect("storage_index.db", timeout=30.0)
            due = conn.execute(
                "SELECT channel_id, message_id, is_series, attempts FROM pending_button_repairs "
                "WHERE next_retry_at <= ? AND attempts < 8 ORDER BY next_retry_at ASC LIMIT 25",
                (time.time(),),
            ).fetchall()
            conn.close()
            for cid, mid, is_ser, att in due:
                ok = await _attach_green_buttons_reliable(cid, mid, is_series=bool(is_ser), queue_on_fail=False)
                if ok:
                    conn = sqlite3.connect("storage_index.db", timeout=30.0)
                    conn.execute("DELETE FROM pending_button_repairs WHERE channel_id=? AND message_id=?", (cid, mid))
                    conn.commit()
                    conn.close()
                else:
                    _queue_button_repair(cid, mid, bool(is_ser), "retry_failed", attempts=att + 1)
                await asyncio.sleep(0.4)
        except Exception as e:
            print(f"⚠️ button_repair_worker error: {redact_secrets(e)}")
        await asyncio.sleep(20.0)

async def backfill_missing_buttons(target: str = "all") -> str:
    """Scans channel(s) and attaches inline buttons to every video/document missing reply_markup."""
    if not target or target.lower() in ("all", "*"):
        channels = [(int(r[0]), r[1] or str(r[0])) for r in get_all_registered_storage_channels(include_disabled=False)]
    else:
        ms = await resolve_dialog_or_channel(target)
        channels = [(int(m[1]), m[2]) for m in ms]
    if not channels:
        return f"⚠️ No channels matched <code>{target}</code>."
    fixed, failed, scanned = 0, 0, 0
    for cid, name in channels:
        await promote_all_bots_in_channel(cid)
        async for m in client.iter_messages(cid, limit=None):
            sz = (m.file.size if m.file else 0) or 0
            if not (m.video or (m.document and sz >= MIN_VIDEO_SIZE_BYTES)):
                continue
            scanned += 1
            if getattr(m, "reply_markup", None) and getattr(m.reply_markup, "rows", None):
                continue
            ok = await _attach_green_buttons_reliable(cid, m.id, is_series=("series" in name.lower()), queue_on_fail=True)
            if ok:
                fixed += 1
            else:
                failed += 1
            await asyncio.sleep(0.35)
    return f"🔘 <b>Button Backfill Done:</b> Scanned <code>{scanned}</code> | Fixed <code>{fixed}</code> | Queued Retry <code>{failed}</code>"

async def publish_file_with_green_buttons(dest_channel: int, media, final_caption: str, is_series: bool = False):
    sent_msg = await client.send_file(dest_channel, file=media, caption=final_caption, parse_mode="HTML")
    if sent_msg:
        await _attach_green_buttons_reliable(dest_channel, sent_msg.id, is_series=is_series, queue_on_fail=True)
    return sent_msg

async def publish_poster_and_movie(dest_channel: int, video_media, poster_media, final_caption: str, meta: dict, amharic_dubbed: bool = False):
    pub = meta.get("public_title") or "Movie"
    yr = f" ({meta['year']})" if meta.get("year") else ""
    pcap = f"🎬 <b>{pub}{yr}</b>\n" + (f"🎭 <b>Genre:</b> {meta['genres']}  " if meta.get("genres") else "") + (f"⭐ <b>{meta['rating']}</b>" if meta.get("rating") else "") + ("\n🎙️ <b>Audio:</b> Amharic Dubbed (በትርጉም)" if amharic_dubbed else "\n🇪🇹 <b>Amharic Movie</b>") + (f"\n📖 <i>{meta['plot'][:220]}</i>" if meta.get("plot") else "")
    ptgt = meta.get("poster_url") or poster_media
    if ptgt:
        try: await client.send_file(dest_channel, file=ptgt, caption=pcap, parse_mode="HTML"); await asyncio.sleep(0.5)
        except Exception:
            if poster_media and poster_media != ptgt:
                try: await client.send_file(dest_channel, file=poster_media, caption=pcap, parse_mode="HTML")
                except Exception: pass
    return await publish_file_with_green_buttons(dest_channel, video_media, final_caption, is_series=False)

async def publish_raw_amharic_with_buttons(dest_channel: int, src_msg):
    """Forwards/copies original Amharic movies AS-IS (zero added info), attaching ONLY the green inline buttons."""
    raw_caption = src_msg.text or ""
    sent_msg = await client.send_file(
        dest_channel,
        file=src_msg.media,
        caption=raw_caption,
        parse_mode="HTML" if ("<b>" in raw_caption or "<code>" in raw_caption) else None
    )
    if sent_msg:
        await _attach_green_buttons_reliable(dest_channel, sent_msg.id, is_series=False)
    return sent_msg

async def fetch_exact_dub_meta(raw_name: str, target_year: int = None, force_type: str = "movie") -> dict:
    """Enforces exact title parity for Hindi/Amharic dubbed movies — never swaps to a loosely matched title."""
    seed = clean_for_movie_lookup(raw_name) or strip_uploader_and_junk(raw_name)
    meta = await fetch_meta(seed, target_year, force_type=force_type)
    pub = (meta.get("public_title") or "").strip()
    exact_seed = re.sub(r"\s+", " ", seed).strip()
    if not pub or (exact_seed and score_title_match(pub, exact_seed, target_year, force_type) < 80.0):
        meta = dict(meta)
        meta["public_title"] = exact_seed.title() if exact_seed else pub
        meta["title"] = normalize_title_key(meta["public_title"])
    return meta

async def harvest_channel_or_bot(source_ref: str, mode: str = "auto", limit: int = 20) -> str:
    """Full-channel harvester: raw pass-through + buttons for Amharic movies; exact title + poster for dubbed movies."""
    matches = await resolve_dialog_or_channel(source_ref)
    if not matches:
        return f"⚠️ Could not find channel/bot matching <code>{source_ref}</code>."
    sk, sid, sname = matches[0]
    if mode == "auto":
        mode = "amharic_dubbed" if re.search(r"ትርጉም|በትርጉም|hindi_amharic|ህንድ|dub", f"{sname} {sk}".lower()) else ("amharic" if re.search(r"amharic|አማርኛ|ethiopi", f"{sname} {sk}".lower()) else "amharic_dubbed")

    max_pub = None if (limit is None or int(limit) <= 0) else int(limit)
    pub_c, clicked_stores, skipped, scanned = 0, set(), 0, 0

    async for m in iter_channel_messages_safe(sid, limit=None):
        if max_pub is not None and pub_c >= max_pub:
            break
        scanned += 1
        if is_harvested(sid, m.id):
            skipped += 1
            continue

        if m.buttons and not (m.video or (m.document and (m.file.size or 0) >= MIN_VIDEO_SIZE_BYTES)):
            for r in m.buttons:
                for b in r:
                    bt, burl = (b.text or "").lower(), getattr(b, "url", None) or ""
                    if any(w in bt for w in ["download", "store", "get movie", "watch", "ፊልም"]):
                        if burl and "t.me/" in burl.lower():
                            if "start=" in burl.lower():
                                await smart_click_button(b); await asyncio.sleep(2.5)
                            elif burl not in clicked_stores:
                                clicked_stores.add(burl); await auto_join_channel(burl); await asyncio.sleep(1.5)
                        else:
                            await smart_click_button(b); await asyncio.sleep(2.0)
            mark_harvested(sid, m.id)
            continue

        if m.video or (m.document and (m.file.size or 0) >= MIN_VIDEO_SIZE_BYTES):
            fn = (m.file.name if m.file else "") or ""
            sz = (m.file.size if m.file else 0) or 0
            cap = m.text or ""
            is_dub_tag = bool(re.search(r"በትርጉም|ትርጉም|hindi_amharic|dub", f"{fn} {cap}".lower()))

            # 1. Original Amharic Movie -> Forward AS-IS with inline buttons ONLY (zero added info!)
            if mode == "amharic" and not is_dub_tag:
                tch = await get_or_create_genre_channel("amharic")
                rt = extract_resolution_tag(fn, "HD") or "HD"
                raw_key = normalize_title_key(fn or (cap.splitlines()[0] if cap else f"amharic_{m.id}"))
                vk = f"AMH_{rt}"
                if raw_key != "unknown" and await exists_live_in_storage(raw_key, "MOVIE", vk, dest_ch=tch):
                    mark_harvested(sid, m.id); skipped += 1; continue
                sent = await publish_raw_amharic_with_buttons(tch, m)
                if sent:
                    record_indexed_file(tch, sent.id, raw_key if raw_key != "unknown" else f"amharic_{m.id}", "MOVIE", rt, vk, 1, fn or "Amharic Movie")
                    mark_harvested(sid, m.id); pub_c += 1; await asyncio.sleep(2.0)
                continue

            # 2. Dubbed Movie (Hindi / Amharic Dubbed) -> Exact title parity + poster + clean caption
            p_media, p_txt = None, ""
            try:
                neighbors = await client.get_messages(sid, ids=[m.id - 1, m.id + 1])
                for nb in (neighbors or []):
                    if not nb: continue
                    is_img = bool(nb.photo or (nb.document and nb.file and ((nb.file.mime_type or "").startswith("image/") or (nb.file.name or "").lower().endswith((".jpg", ".jpeg", ".png", ".webp")))))
                    if is_img:
                        p_media = nb.media
                        p_txt = (nb.text or "") or (nb.file.name if nb.file else "")
                        break
            except Exception:
                pass

            hint = re.sub(r"@[A-Za-z0-9_]+|Share|ምርጥ\s*ፊልም", " ", p_txt or "", flags=re.I).strip()
            seed = clean_for_movie_lookup(fn) or clean_for_movie_lookup(hint) or fn or hint
            meta = await fetch_exact_dub_meta(seed, extract_year_from_text(fn), force_type="movie")
            amh_dub = (mode == "amharic_dubbed") and ((meta.get("language") or "").lower() != "am")
            tch = await get_or_create_genre_channel("amharic_dubbed" if amh_dub else "amharic")
            rt = extract_resolution_tag(fn, "HD") or "HD"
            vk = ("AMH_DUB_" if amh_dub else "AMH_") + rt

            if await exists_live_in_storage(meta.get("public_title") or seed, "MOVIE", vk, dest_ch=tch):
                mark_harvested(sid, m.id); skipped += 1; continue

            sent = await publish_poster_and_movie(
                tch, m.media, p_media,
                build_final_caption(fn, cap, meta, sz, "MOVIE", amharic_dubbed=amh_dub),
                meta, amharic_dubbed=amh_dub
            )
            if sent:
                record_indexed_file(tch, sent.id, meta["public_title"], "MOVIE", rt, vk, 2 if amh_dub else 1, fn or meta["public_title"])
                mark_harvested(sid, m.id); pub_c += 1; await asyncio.sleep(2.2)

    return f"✅ Harvested <code>{sname}</code> ({mode}): Scanned <code>{scanned}</code> msgs, Published <code>{pub_c}</code>, Skipped <code>{skipped}</code>, Linked Stores Joined <code>{len(clicked_stores)}</code>."


def _find_linked_movies_for_series(clean_t: str) -> list:
    """Finds franchise/companion movies stored in any channel for a series (e.g. 'Teen Wolf: The Movie')."""
    if not clean_t or clean_t == "unknown":
        return []
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute(
        "SELECT DISTINCT clean_title FROM indexed_files_v4 "
        "WHERE ep_tag='MOVIE' AND message_id>0 AND (clean_title=? OR clean_title LIKE ?)",
        (clean_t, f"{clean_t} %")
    ).fetchall()
    conn.close()
    seen, out = set(), []
    for (mt,) in rows:
        if mt and mt != "unknown" and mt not in seen:
            seen.add(mt)
            out.append(mt)
    return out[:6]

async def is_verified_series_for_index(clean_t: str, eps: set, meta: dict = None) -> tuple:
    """
    Advanced Series-Only Detector for Series Index Cards:
    Ensures ONLY genuine TV/Anime series get a card in Series Index — NEVER standalone movies!
    Returns (is_real_series: bool, verified_meta: dict).
    """
    if not clean_t or clean_t == "unknown":
        return False, meta or {}
    valid_eps = {e.upper() for e in (eps or set()) if re.match(r"^S\d{2}E\d{2,4}$", (e or "").upper())}
    if not valid_eps:
        return False, meta or {}
    if re.search(r"\b(?:the\s+movie|full\s+movie)\b", clean_t, re.I) and len(valid_eps) < 2:
        return False, meta or {}

    m_multi = await fetch_meta(clean_t)
    m_tv = meta or await fetch_meta(clean_t, force_type="series")
    pub = m_tv.get("public_title") or clean_t.title()

    # Reject if TMDB multi-search strongly identifies it as a movie AND there is only 1 episode tag (likely mis-tagged movie)
    if len(valid_eps) == 1:
        cat = await fetch_official_catalog(pub)
        if not cat.get("seasons"):
            if m_multi.get("tmdb_id") and not m_multi.get("is_series"):
                return False, m_multi
            if not m_tv.get("tmdb_id"):
                return False, m_tv
        return True, m_tv

    # 2+ distinct episodes (e.g. S01E01, S01E02...): verify title match with TV metadata if available
    if score_title_match(pub, clean_t) < 60.0:
        m_tv = dict(m_tv)
        m_tv["public_title"] = clean_t.title()
        m_tv["title"] = clean_t
    m_tv["is_series"] = True
    return True, m_tv

async def _sync_existing_index_cards_from_channel(index_ch: int) -> dict:
    """Scans the Series Index channel so existing cards are updated in-place instead of duplicated after restarts."""
    found = {}
    dup_card_ids = []
    conn = sqlite3.connect("storage_index.db")
    async for m in iter_channel_messages_safe(index_ch, limit=None):
        txt = (m.text or "").strip()
        if not txt:
            continue
        first_line = txt.splitlines()[0]
        clean_line = re.sub(r"<[^>]+>", "", first_line).replace("📺", "").strip()
        clean_line = re.sub(r"\(\s*\d{4}\s*\)", "", clean_line).strip()
        ct = normalize_title_key(clean_line)
        if not ct or ct == "unknown":
            continue
        slug = make_slug_key(ct)
        if slug not in found:
            found[slug] = {"msg_id": m.id, "is_photo": bool(m.photo), "clean_title": ct}
            row = conn.execute("SELECT seasons_json FROM series_index_cards WHERE slug_key=?", (slug,)).fetchone()
            s_json = row[0] if row else "[]"
            conn.execute(
                "INSERT OR REPLACE INTO series_index_cards VALUES (?, ?, ?, ?, ?, ?)",
                (slug, ct, clean_line or ct.title(), index_ch, m.id, s_json)
            )
        else:
            dup_card_ids.append(m.id)
    conn.commit()
    conn.close()
    if dup_card_ids:
        for i in range(0, len(dup_card_ids), 100):
            try:
                await client.delete_messages(index_ch, dup_card_ids[i:i + 100])
                await asyncio.sleep(0.35)
            except Exception:
                pass
    return found

ALLOWED_RESOLUTIONS = {"360P", "480P", "540P", "720P", "1080P"}
BLOCKED_RESOLUTIONS = {"144P", "240P", "576P", "1440P", "2160P", "4K", "8K"}
TARGET_REFILL_RES = ("360P", "480P", "720P", "1080P")
TARGET_REFILL_COMBOS = (
    ("360P", "X264"),
    ("480P", "X264"),
    ("720P", "X264"),
    ("720P", "X265"),
    ("1080P", "X264"),
    ("1080P", "X265"),
)

REBUILD_STOP = False
REFILL_STOP = False
ACTIVE_BG_TASKS = {}     # task_name -> asyncio.Task
AUTO_CARD_TIMERS = {}    # slug_key -> asyncio.Task
LIVE_STATUS = {
    "rebuild": "Idle",
    "refill": "Idle",
    "chcrawl": "Idle",
    "scan": "Idle",
    "queue_active": "Idle",
}


def _is_allowed_resolution(res_tag: str, explicit_pref: str = None) -> bool:
    """Allows 480p / 720p / 1080p (and untagged files); skips 144p-360p, 540p-576p, and 1440p-8K unless explicitly requested."""
    ru = (res_tag or "").upper().strip()
    if not ru or ru in ("STD", "HD"):
        return True
    if explicit_pref:
        ep = explicit_pref.upper()
        if ru in ep or (ru == "2160P" and "4K" in ep):
            return True
    if ru in BLOCKED_RESOLUTIONS:
        return False
    return ru in ALLOWED_RESOLUTIONS

BLOCKED_CODECS_RE = re.compile(r"(?:^|[^a-z0-9])(av1|vp9|xvid|divx)(?:$|[^a-z0-9])", re.I)


def _is_allowed_codec(text: str, explicit_pref: str = None) -> bool:
    """Allows x264/x265 (and untagged files); blocks AV1/VP9 everywhere unless explicitly requested."""
    if explicit_pref and BLOCKED_CODECS_RE.search(explicit_pref):
        return True
    return not bool(BLOCKED_CODECS_RE.search(text or ""))


def _register_bg_task(name: str, coro):
    """Tracks background tasks so .stop can cancel them immediately."""
    old = ACTIVE_BG_TASKS.get(name)
    if old and not old.done():
        old.cancel()
    task = asyncio.create_task(coro)
    ACTIVE_BG_TASKS[name] = task
    return task


async def _stop_everything_now() -> str:
    """Immediately halts Rebuild, Refill, Channel Crawler, Storage Scan, Web Sync, and Queue Worker."""
    global REBUILD_STOP, REFILL_STOP, SCAN_STOP, CHCRAWL_STOP, SKIP_CURRENT_TITLE
    global SYNCBOT_STOP, SYNCTURSO_STOP, WEBSYNC_STOP, WEBSYNC_RUNNING, WEBSYNC_TIMER
    global REBUILD_RUNNING, REFILL_RUNNING, SCAN_RUNNING, CHCRAWL_RUNNING, CURRENT_PIPELINE_ACTIVE, ACTIVE_JOB

    REBUILD_STOP = True
    REFILL_STOP = True
    SCAN_STOP = True
    CHCRAWL_STOP = True
    SKIP_CURRENT_TITLE = True
    SYNCBOT_STOP = True
    SYNCTURSO_STOP = True
    WEBSYNC_STOP = True
    if WEBSYNC_TIMER and not WEBSYNC_TIMER.done():
        WEBSYNC_TIMER.cancel()
    WEBSYNC_RUNNING = False


    cleared_q = len(TITLE_QUEUE)
    TITLE_QUEUE.clear()

    cancelled = []
    for tname, t in list(ACTIVE_BG_TASKS.items()):
        if t and not t.done():
            t.cancel()
            cancelled.append(tname)
    ACTIVE_BG_TASKS.clear()

    for t in list(AUTO_CARD_TIMERS.values()):
        if t and not t.done():
            t.cancel()
    AUTO_CARD_TIMERS.clear()
    global AZ_INDEX_TIMER
    if AZ_INDEX_TIMER and not AZ_INDEX_TIMER.done():
        AZ_INDEX_TIMER.cancel()
    AZ_PENDING_BUCKETS.clear()

    REBUILD_RUNNING = False
    REFILL_RUNNING = False
    SCAN_RUNNING = False
    CHCRAWL_RUNNING = False
    CURRENT_PIPELINE_ACTIVE = False
    ACTIVE_JOB = None

    for k in LIVE_STATUS:
        LIVE_STATUS[k] = "Stopped"

    return (
        f"🛑 <b>Stopped Immediately</b>\n"
        f"• <b>Cancelled Tasks:</b> <code>{', '.join(cancelled) if cancelled else 'None running'}</code>\n"
        f"• <b>Queue Cleared:</b> <code>{cleared_q}</code> waiting item(s)\n"
        f"• <b>Locks Reset:</b> Rebuild, Refill, Crawler, Scan &amp; Bot Pipeline are all clear."
    )


def build_live_status_text() -> str:
    conn = sqlite3.connect("storage_index.db")
    total_mirror = conn.execute("SELECT COUNT(*) FROM media_mirror").fetchone()[0]
    total_idx = conn.execute("SELECT COUNT(*) FROM indexed_files_v4 WHERE message_id > 0").fetchone()[0]
    total_cards = conn.execute("SELECT COUNT(*) FROM series_index_cards").fetchone()[0]
    total_ch = conn.execute("SELECT COUNT(*) FROM storage_channels WHERE enabled=1").fetchone()[0]
    conn.close()

    job_str = "Idle"
    if ACTIVE_JOB and ACTIVE_JOB.get("clean_title"):
        job_str = f"{ACTIVE_JOB['clean_title'].title()} [{ACTIVE_JOB.get('season_tag') or ''}{ACTIVE_JOB.get('ep_tag') or ''} {ACTIVE_JOB.get('res_tag') or ''}]".strip()

    q_preview = []
    for i, item in enumerate(list(TITLE_QUEUE)[:6], 1):
        c = item[0] if isinstance(item, tuple) else item
        t = c.get("title") if isinstance(c, dict) else str(c)
        s = c.get("seasons") if isinstance(c, dict) else None
        s_txt = f" ({','.join(f'S{int(x):02d}' for x in s)})" if isinstance(s, list) and s else ""
        q_preview.append(f"  {i}. <code>{t}{s_txt}</code>")

    return (
        f"📊 <b>Real-Time System Status</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Rebuild:</b> <code>{LIVE_STATUS['rebuild']}</code> (Active: <code>{'YES' if REBUILD_RUNNING else 'NO'}</code>)\n"
        f"• <b>Refill:</b> <code>{LIVE_STATUS['refill']}</code> (Active: <code>{'YES' if REFILL_RUNNING else 'NO'}</code>)\n"
        f"• <b>Channel Crawl:</b> <code>{LIVE_STATUS['chcrawl']}</code> (Active: <code>{'YES' if CHCRAWL_RUNNING else 'NO'}</code>)\n"
        f"• <b>Storage Scan:</b> <code>{LIVE_STATUS['scan']}</code> (Active: <code>{'YES' if SCAN_RUNNING else 'NO'}</code>)\n"
        f"• <b>Active Bot Job:</b> <code>{job_str}</code>\n"
        f"• <b>Queue Size:</b> <code>{len(TITLE_QUEUE)}</code> waiting\n"
        + ("\n".join(q_preview) + "\n" if q_preview else "")
        + f"━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Storage Channels:</b> <code>{total_ch}</code> | <b>Indexed Files:</b> <code>{max(total_mirror, total_idx)}</code>\n"
        f"• <b>Series Index Cards:</b> <code>{total_cards}</code> | <b>Private Joins Today:</b> <code>{_chcrawl_get_daily_joins()}/{CHCRAWL_MAX_PRIVATE_JOINS_PER_DAY}</code>\n"
        f"• <b>Target Quality Policy:</b> <code>480p / 720p / 1080p • x264 &amp; x265 • Multi/Dual + Sub</code>"
    )


def build_queue_text() -> str:
    lines = ["📋 <b>Live Download Queue</b>"]
    if ACTIVE_JOB and ACTIVE_JOB.get("clean_title"):
        lines.append(
            f"▶️ <b>Running Now:</b> <code>{ACTIVE_JOB['clean_title'].title()}</code> "
            f"[{ACTIVE_JOB.get('season_tag') or ''} {ACTIVE_JOB.get('res_tag') or ''}]"
        )
    else:
        lines.append("▶️ <b>Running Now:</b> <code>Idle</code>")

    if not TITLE_QUEUE:
        lines.append("\n<i>Waiting queue is empty.</i>")
    else:
        lines.append(f"\n⏳ <b>Waiting ({len(TITLE_QUEUE)}):</b>")
        for i, item in enumerate(list(TITLE_QUEUE)[:20], 1):
            c = item[0] if isinstance(item, tuple) else item
            if isinstance(c, dict):
                t = c.get("title", "?")
                s = c.get("seasons")
                q = c.get("quality_pref") or ""
                s_txt = f" [{','.join(f'S{int(x):02d}' for x in s)}]" if isinstance(s, list) and s else ""
                q_txt = f" • {q}" if q else ""
                lines.append(f"  <b>{i}.</b> <code>{t}{s_txt}{q_txt}</code>")
            else:
                lines.append(f"  <b>{i}.</b> <code>{c}</code>")
        if len(TITLE_QUEUE) > 20:
            lines.append(f"  <i>...and {len(TITLE_QUEUE) - 20} more</i>")
    lines.append("\n💡 <i>Commands: <code>.qtop &lt;title&gt;</code> | <code>.qdel &lt;num&gt;</code> | <code>.qskip</code> | <code>.qclear</code></i>")
    return "\n".join(lines)


def _schedule_auto_series_card(title: str, ep_tag: str, meta: dict = None):
    """Debounced auto-card updater: whenever ANY series episode is added from ANY source, builds/updates its 16:9 card automatically."""
    if not title or not ep_tag or not re.match(r"^S\d{2}E\d{2,4}$", ep_tag.upper()):
        return
    ct = normalize_title_key(title)
    if not ct or ct == "unknown":
        return
    slug = make_slug_key(ct)

    old = AUTO_CARD_TIMERS.get(slug)
    if old and not old.done():
        old.cancel()

    async def _debounced_publish():
        try:
            await asyncio.sleep(8.0)
            m_obj = meta or await fetch_meta(ct, force_type="series")
            pub = m_obj.get("public_title") or ct.title()
            if score_title_match(pub, ct, expected_media_type="series") < 60.0:
                m_obj = dict(m_obj)
                m_obj["public_title"] = ct.title()
                m_obj["title"] = ct
            m_obj["is_series"] = True
            await update_series_index_card(m_obj, ep_tag.upper(), alias_titles=[title, ct], upgrade_to_landscape=True)
        except asyncio.CancelledError:
            pass
        except Exception:
            pass
        finally:
            AUTO_CARD_TIMERS.pop(slug, None)

    AUTO_CARD_TIMERS[slug] = asyncio.create_task(_debounced_publish())


async def _resolve_landscape_art_url(meta: dict) -> str:
    """Always prefers 16:9 widescreen TMDB backdrop for Series Index Cards (falls back to poster_url only if no backdrop exists)."""
    if meta.get("backdrop_url"):
        return meta["backdrop_url"]
    if TMDB_API_KEY:
        try:
            async with aiohttp.ClientSession() as session:
                async with TMDB_SEMAPHORE:
                    tid = meta.get("tmdb_id")
                    if tid:
                        async with session.get(f"https://api.themoviedb.org/3/tv/{tid}?api_key={TMDB_API_KEY}", timeout=5) as r:
                            if r.status == 200:
                                bp = (await r.json()).get("backdrop_path")
                                if bp:
                                    url = f"https://image.tmdb.org/t/p/w780{bp}"
                                    meta["backdrop_url"] = url
                                    return url
                    q = clean_for_movie_lookup(meta.get("public_title") or meta.get("title") or "")
                    if q:
                        async with session.get(f"https://api.themoviedb.org/3/search/tv?api_key={TMDB_API_KEY}&query={quote_plus(q)}", timeout=5) as r:
                            if r.status == 200:
                                hit = next((x for x in ((await r.json()).get("results") or []) if x.get("backdrop_path")), None)
                                if hit:
                                    url = f"https://image.tmdb.org/t/p/w780{hit['backdrop_path']}"
                                    meta["backdrop_url"] = url
                                    return url
        except Exception:
            pass
    return meta.get("poster_url") or ""


def _unify_series_slug_in_db(canonical_clean_t: str, canonical_slug: str, alias_titles: list = None):
    """Unifies slug_key + clean_title across indexed_files_v4 and media_mirror so every stored episode resolves under one slug."""
    ct = normalize_title_key(canonical_clean_t)
    if not ct or ct == "unknown" or not canonical_slug:
        return
    aliases = {ct}
    no_the = re.sub(r"^the\s+", "", ct).strip()
    if no_the and no_the != "unknown":
        aliases.add(no_the)
    for a in (alias_titles or []):
        na = normalize_title_key(a)
        if na and na != "unknown":
            aliases.add(na)
            na_nt = re.sub(r"^the\s+", "", na).strip()
            if na_nt and na_nt != "unknown":
                aliases.add(na_nt)

    alias_list = sorted(aliases)
    slug_list = sorted({canonical_slug} | {make_slug_key(a) for a in alias_list})
    ph_t = ",".join("?" for _ in alias_list)
    ph_s = ",".join("?" for _ in slug_list)

    conn = sqlite3.connect("storage_index.db")
    try:
        conn.execute(
            f"UPDATE indexed_files_v4 SET slug_key=? WHERE clean_title IN ({ph_t}) OR slug_key IN ({ph_s})",
            [canonical_slug, *alias_list, *slug_list]
        )
        conn.execute(
            "UPDATE OR IGNORE indexed_files_v4 SET clean_title=? WHERE slug_key=? AND clean_title != ?",
            (ct, canonical_slug, ct)
        )
        mm_rows = conn.execute(
            f"SELECT channel_id, msg_id, ep_tag, res_tag, variant_key, audio_tier, raw_filename "
            f"FROM media_mirror WHERE msg_id > 0 AND ep_tag LIKE 'S%E%' AND clean_title IN ({ph_t})",
            alias_list
        ).fetchall()
        if mm_rows:
            conn.executemany(
                "INSERT OR IGNORE INTO indexed_files_v4 "
                "(channel_id, message_id, clean_title, slug_key, ep_tag, res_tag, variant_key, audio_tier, file_name) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        r[0], r[1], ct, canonical_slug,
                        (r[2] or "S01E01").upper(), (r[3] or "STD").upper(),
                        (r[4] or r[3] or "STD").upper(), int(r[5] or 1), r[6] or ct
                    )
                    for r in mm_rows
                ]
            )
            conn.execute(
                f"UPDATE media_mirror SET clean_title=? WHERE clean_title IN ({ph_t}) AND clean_title != ?",
                [ct, *alias_list, ct]
            )
        conn.commit()
    finally:
        conn.close()


async def _bot_api_post_retry429(session: aiohttp.ClientSession, tok: str, method: str, data: dict) -> dict:
    """Posts to Telegram Bot API with automatic 429 retry_after handling so no Series Index card is ever dropped."""
    for _ in range(3):
        res = await _bot_api_post(session, tok, method, data)
        if res.get("ok"):
            return res
        wait_s = int((res.get("parameters") or {}).get("retry_after") or 0)
        if wait_s > 0:
            await asyncio.sleep(min(wait_s + 1, 35))
            continue
        return res
    return {}


SERIES_CARD_LOCKS = {}
SERIES_CARD_CACHE = {}  # slug -> {"mid": int, "sig": str}


async def update_series_index_card(
    meta: dict,
    ep_tag: str = "S01E01",
    force_resend: bool = False,
    linked_movies: list = None,
    alias_titles: list = None,
    upgrade_to_landscape: bool = True
):
    if MOVIES_ONLY:
        return "movies_only"
    pub = (meta or {}).get("public_title") or "Series"
    slug = make_slug_key(normalize_title_key(pub))
    pending = AUTO_CARD_TIMERS.get(slug)
    if pending and pending is not asyncio.current_task() and not pending.done():
        pending.cancel()
        AUTO_CARD_TIMERS.pop(slug, None)
    lock = SERIES_CARD_LOCKS.setdefault(slug, asyncio.Lock())
    async with lock:
        return await _update_series_index_card_unlocked(
            meta, ep_tag=ep_tag, force_resend=force_resend,
            linked_movies=linked_movies, alias_titles=alias_titles,
            upgrade_to_landscape=upgrade_to_landscape
        )


def _save_series_card_row(slug: str, clean_t: str, pub: str, index_ch: int, mid: int, s_list: list, sig: str):
    SERIES_CARD_CACHE[slug] = {"mid": int(mid), "sig": sig}
    for _ in range(4):
        try:
            conn = sqlite3.connect("storage_index.db", timeout=30.0)
            conn.execute(
                "INSERT OR REPLACE INTO series_index_cards VALUES (?, ?, ?, ?, ?, ?)",
                (slug, clean_t, pub, int(index_ch), int(mid), json.dumps(s_list))
            )
            conn.commit()
            conn.close()
            return
        except sqlite3.OperationalError:
            time.sleep(0.25)
        except Exception as e:
            print(f"⚠️ series_index_cards save error ({slug}): {redact_secrets(e)}")
            return


async def _update_series_index_card_unlocked(
    meta: dict,
    ep_tag: str = "S01E01",
    force_resend: bool = False,
    linked_movies: list = None,
    alias_titles: list = None,
    upgrade_to_landscape: bool = True
):
    """16:9 Landscape Series Index Card — skips unchanged cards, lock-safe DB writes, zero duplicates."""
    if not BOT_POOL:
        return "skipped"
    if not ep_tag or not re.match(r"^S\d{2}E\d{2,4}$", ep_tag.upper()):
        return "not_series"
    index_ch = SERIES_INDEX_CHANNEL or load_all_channels_from_db().get("series_index", 0)
    if not index_ch or index_ch == DEFAULT_CHANNELS["other"]:
        return "no_index_channel"

    pub = meta.get("public_title") or "Series"
    clean_t, slug = normalize_title_key(pub), make_slug_key(pub)
    if clean_t == "unknown":
        return "not_series"

    ab = assign_bot_for_series(slug) or ({"username": WEBSITE_BOT_USERNAME} if WEBSITE_BOT_USERNAME else None)
    if not ab or not ab.get("username"):
        return "no_bot"

    _unify_series_slug_in_db(clean_t, slug, alias_titles=alias_titles)

    # Short read-only DB open (never held open across network calls)
    conn = sqlite3.connect("storage_index.db", timeout=30.0)
    row = conn.execute(
        "SELECT index_message_id, public_title, seasons_json FROM series_index_cards WHERE slug_key=?",
        (slug,)
    ).fetchone()
    cand_seasons = [
        r[0].upper() for r in conn.execute(
            "SELECT DISTINCT substr(ep_tag,1,3) FROM indexed_files_v4 "
            "WHERE slug_key=? AND ep_tag LIKE 'S%E%' AND message_id > 0",
            (slug,)
        ).fetchall()
        if r[0] and re.fullmatch(r"S(?:0[1-9]|[1-9]\d)", r[0].upper())
    ]
    conn.close()

    emid = (row[0] if row else 0) or (SERIES_CARD_CACHE.get(slug) or {}).get("mid", 0)
    saved_pub = row[1] if row else ""
    saved_seasons_json = row[2] if row else ""

    s_list = sorted([
        sc for sc in set(cand_seasons)
        if get_season_episode_numbers(slug, sc) and get_available_season_variants(slug, sc)
    ])
    if not s_list:
        if emid:
            try:
                await client.delete_messages(index_ch, [emid])
            except Exception:
                pass
            conn = sqlite3.connect("storage_index.db", timeout=30.0)
            conn.execute("DELETE FROM series_index_cards WHERE slug_key=?", (slug,))
            conn.commit()
            conn.close()
            SERIES_CARD_CACHE.pop(slug, None)
        return "no_verified_files"

    if linked_movies is None:
        linked_movies = _find_linked_movies_for_series(clean_t)

    season_btns = [
        {
            "text": f"Season {int(x[1:]) if x[1:].isdigit() else 1:02d}",
            "url": f"https://t.me/{ab['username']}?start=season_{slug}_{x}",
            "style": "primary"
        }
        for x in s_list
    ]
    rows = [season_btns[i:i + 2] for i in range(0, len(season_btns), 2)]
    for m_title in linked_movies[:4]:
        m_slug = make_slug_key(m_title)
        short_m = m_title.title()[:26]
        rows.append([{"text": f"🎬 {short_m}", "url": f"https://t.me/{ab['username']}?start=movie_{m_slug}", "style": "primary"}])
    rows.append(GREEN_BRAND_ROW)

    yr_str = f" ({meta['year']})" if meta.get("year") and str(meta["year"]) not in pub else ""
    meta_bar = " • ".join(p for p in [f"🎭 {meta['genres']}" if meta.get("genres") else "", f"⭐ {meta['rating']}" if meta.get("rating") else ""] if p)
    card_text = (
        f"📺 <b>{pub}{yr_str}</b>\n"
        + (f"{meta_bar}\n" if meta_bar else "")
        + f"📦 <b>Seasons:</b> <code>{len(s_list)}</code>"
        + (f" • 🎬 <b>Movies:</b> <code>{len(linked_movies)}</code>" if linked_movies else "")
    ).strip()
    markup_json = json.dumps({"inline_keyboard": rows})
    card_sig = hashlib.sha1(f"{card_text}|{markup_json}".encode()).hexdigest()

    # Fast-path: card already exists and nothing changed -> zero Telegram API calls, zero duplicates
    if emid and not force_resend:
        cached_sig = (SERIES_CARD_CACHE.get(slug) or {}).get("sig", "")
        if cached_sig == card_sig or (saved_pub == pub and saved_seasons_json == json.dumps(s_list) and not linked_movies):
            SERIES_CARD_CACHE[slug] = {"mid": int(emid), "sig": card_sig}
            return "updated"

    tok = BOT_POOL[0]["token"]
    art_url = await _resolve_landscape_art_url(meta)
    status = "error"
    try:
        if emid and force_resend:
            try:
                await client.delete_messages(index_ch, [emid])
            except Exception:
                pass
            emid = 0

        async with aiohttp.ClientSession() as s:
            if emid:
                rd = await _bot_api_post_retry429(s, tok, "editMessageCaption", {
                    "chat_id": index_ch, "message_id": emid, "caption": card_text,
                    "parse_mode": "HTML", "reply_markup": markup_json
                })
                desc = (rd.get("description") or "").lower()
                if rd.get("ok") or "not modified" in desc:
                    _save_series_card_row(slug, clean_t, pub, index_ch, emid, s_list, card_sig)
                    return "updated"

                if upgrade_to_landscape and art_url and "not found" not in desc and "message_id_invalid" not in desc:
                    media_obj = json.dumps({"type": "photo", "media": art_url, "caption": card_text, "parse_mode": "HTML"})
                    rd2 = await _bot_api_post_retry429(s, tok, "editMessageMedia", {
                        "chat_id": index_ch, "message_id": emid, "media": media_obj, "reply_markup": markup_json
                    })
                    desc2 = (rd2.get("description") or "").lower()
                    if rd2.get("ok") or "not modified" in desc2:
                        _save_series_card_row(slug, clean_t, pub, index_ch, emid, s_list, card_sig)
                        return "updated"
                    desc = desc2

                if "not found" not in desc and "message_id_invalid" not in desc:
                    rd3 = await _bot_api_post_retry429(s, tok, "editMessageText", {
                        "chat_id": index_ch, "message_id": emid, "text": card_text,
                        "parse_mode": "HTML", "reply_markup": markup_json
                    })
                    desc3 = (rd3.get("description") or "").lower()
                    if rd3.get("ok") or "not modified" in desc3:
                        _save_series_card_row(slug, clean_t, pub, index_ch, emid, s_list, card_sig)
                        return "updated"
                    if "not found" not in desc3 and "message_id_invalid" not in desc3:
                        return "error"

            sent_mid = 0
            for img_try in dict.fromkeys([u for u in (art_url, meta.get("poster_url")) if u]):
                d = await _bot_api_post_retry429(s, tok, "sendPhoto", {
                    "chat_id": index_ch, "photo": img_try, "caption": card_text,
                    "parse_mode": "HTML", "reply_markup": markup_json
                })
                if d.get("ok"):
                    sent_mid = d["result"]["message_id"]
                    break
            if not sent_mid:
                d = await _bot_api_post_retry429(s, tok, "sendMessage", {
                    "chat_id": index_ch, "text": card_text,
                    "parse_mode": "HTML", "reply_markup": markup_json
                })
                if d.get("ok"):
                    sent_mid = d["result"]["message_id"]
            if sent_mid:
                _save_series_card_row(slug, clean_t, pub, index_ch, sent_mid, s_list, card_sig)
                status = "created"
    except Exception as e:
        print(f"⚠️ update_series_index_card error ({pub}): {redact_secrets(e)}")
        status = "error"

    if status in ("created", "updated"):
        # Ensure real Head Arcs exist for any long season & sync series + arcs immediately to website DB
        async def _sync_series_and_arcs_now():
            try:
                is_an = detect_category(pub, "", meta) == "anime"
                built_arcs = False
                for sc_i in s_list:
                    eps_i = get_season_episode_numbers(slug, sc_i)
                    if eps_i and (is_an or len(eps_i) >= 16):
                        await get_or_build_season_arcs(
                            slug, sc_i, pub, eps_i, force_rebuild=False, meta_override=meta, is_anime_hint=is_an
                        )
                        built_arcs = True
                if "_schedule_web_sync" in globals():
                    _schedule_web_sync(delay_sec=3.0)
                if built_arcs and "sync_arcs_to_web" in globals():
                    await asyncio.sleep(5.0)
                    await sync_arcs_to_web(silent=True)
            except Exception as sync_err:
                print(f"⚠️ auto web/arc sync skipped ({pub}): {redact_secrets(sync_err)}")
        asyncio.create_task(_sync_series_and_arcs_now())

    return status



async def _consolidate_existing_series_files(
    clean_t: str,
    pub_title: str,
    meta: dict,
    target_seasons: list = None,
    alias_titles: list = None
) -> dict:
    """Audits EVERY storage channel for existing episodes, forwards missing ones into the canonical channel, and unifies slugs."""
    reg_cids = {int(r[0]) for r in get_all_registered_storage_channels(include_disabled=False)}
    ch_map = load_all_channels_from_db()
    ich = SERIES_INDEX_CHANNEL or ch_map.get("series_index", 0)
    reg_cids.discard(ich)
    if BANNER_CHANNEL_ID:
        reg_cids.discard(BANNER_CHANNEL_ID)

    canonical_cat = detect_category(pub_title, "", {**meta, "is_series": True})
    canonical_cid = await get_or_create_genre_channel(canonical_cat)
    slug = make_slug_key(clean_t)
    season_filter = {int(s) for s in target_seasons} if target_seasons else None

    search_keys = {clean_t}
    no_the = re.sub(r"^the\s+", "", clean_t).strip()
    if no_the and no_the != "unknown":
        search_keys.add(no_the)
    for a in (alias_titles or []):
        na = normalize_title_key(a)
        if na and na != "unknown":
            search_keys.add(na)

    conn = sqlite3.connect("storage_index.db")
    rows, seen_cm = [], set()
    for sk in search_keys:
        for r in conn.execute(
            "SELECT channel_id, msg_id, raw_filename, caption, ep_tag, res_tag, variant_key, audio_tier, file_size "
            "FROM media_mirror WHERE clean_title=? OR clean_title LIKE ?",
            (sk, f"%{sk}%")
        ).fetchall():
            if (r[0], r[1]) not in seen_cm:
                seen_cm.add((r[0], r[1]))
                rows.append(r)
    conn.close()

    for h in search_all_channels_fts(pub_title, limit=250):
        if (h["channel_id"], h["msg_id"]) not in seen_cm:
            seen_cm.add((h["channel_id"], h["msg_id"]))
            rows.append((h["channel_id"], h["msg_id"], h["file_name"], "", h["ep"], h["res"], h["variant"], 1, int(h["size_mb"] * 1048576)))

    found_existing, canonical_have = [], set()
    for cid, mid, rfn, cap, ep, rt, vk, at, sz in rows:
        if cid not in reg_cids:
            continue
        comb = f"{rfn or ''}\n{cap or ''}"
        if not any(is_strict_title_and_year_match(comb, sk) for sk in search_keys):
            continue
        true_ep = extract_season_ep_tag(comb, ep[:3] if (ep and ep.startswith("S")) else "S01")
        if not re.match(r"^S(\d{2})E(\d{2,4})$", true_ep):
            continue
        s_num = int(true_ep[1:3])
        if season_filter is not None and s_num not in season_filter:
            continue
        b_key, _, _ = canonical_quality_bucket(f"{vk or ''} {rfn or ''}", rt or "")
        final_vk = b_key if b_key != "STANDARD" else (rt or "STD")
        record_indexed_file(cid, mid, clean_t, true_ep, rt or "STD", final_vk, at or 1, rfn or pub_title)
        if cid == canonical_cid:
            canonical_have.add((true_ep, final_vk))
        found_existing.append((cid, mid, rfn, cap, true_ep, rt or "STD", final_vk, at or 1, sz or 0))

    forwarded_count = 0
    tok = pick_bot_for_role("series").get("token") or BOT_TOKEN
    async with aiohttp.ClientSession() as session:
        for cid, mid, rfn, cap, true_ep, rt, final_vk, at, sz in found_existing:
            if REFILL_STOP:
                break
            if cid == canonical_cid or (true_ep, final_vk) in canonical_have:
                continue
            new_mid = 0
            if tok:
                cp = await _bot_api_post_retry429(session, tok, "copyMessage", {
                    "chat_id": canonical_cid,
                    "from_chat_id": cid,
                    "message_id": mid,
                    "reply_markup": json.dumps(GREEN_BOT_API_MARKUP)
                })
                if cp.get("ok") and (cp.get("result") or {}).get("message_id"):
                    new_mid = cp["result"]["message_id"]
            if not new_mid:
                try:
                    src_m = await client.get_messages(cid, ids=mid)
                    if src_m and (src_m.video or src_m.document):
                        fcap = build_final_caption(rfn or pub_title, cap or "", meta, sz, true_ep)
                        sent = await publish_file_with_green_buttons(canonical_cid, src_m.media, fcap, is_series=True)
                        if sent:
                            new_mid = sent.id
                except Exception:
                    pass
            if new_mid:
                canonical_have.add((true_ep, final_vk))
                record_indexed_file(canonical_cid, new_mid, clean_t, true_ep, rt, final_vk, at, rfn or pub_title)
                conn = sqlite3.connect("storage_index.db")
                _flush_mirror_and_index(conn, [(canonical_cid, new_mid, f"fwd_{cid}_{mid}", sz, "video", rfn or pub_title, (cap or "")[:1500], clean_t, true_ep, rt, final_vk, at, int(time.time()))])
                conn.close()
                forwarded_count += 1
                await asyncio.sleep(0.35)

    _unify_series_slug_in_db(clean_t, slug, alias_titles=list(search_keys))
    return {
        "found_files": len(found_existing),
        "forwarded_files": forwarded_count,
        "canonical_channel": canonical_cat.upper(),
        "slug": slug
    }


_JUNK_TITLE_ONLY_RE = re.compile(
    r"^(?:144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|4k|x264|x265|hevc|dual|multi|"
    r"hindi|tamil|telugu|malayalam|kannada|english|eng|sub|dub|esub|msub|web|dl|rip|bluray|hdrip|\d+|\s)+$",
    re.I,
)


def _is_junk_series_title(clean_t: str) -> bool:
    s = (clean_t or "").strip()
    return (not s) or s == "unknown" or len(s) < 2 or bool(_JUNK_TITLE_ONLY_RE.fullmatch(s))


def _get_missing_target_qualities(slug: str, season_num: int, expected_eps: int = 0) -> list:
    """Checks 360p/480p/720p/1080p across x264 & x265 (even when episodes are full) so missing qualities refill with zero duplicates."""
    sc = f"S{int(season_num):02d}"
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute(
        "SELECT ep_tag, variant_key, res_tag, file_name FROM indexed_files_v4 "
        "WHERE slug_key=? AND ep_tag LIKE ? AND message_id > 0",
        (slug, f"{sc}E%"),
    ).fetchall()
    conn.close()

    bucket_eps, all_eps = {}, set()
    for ep_tag, vk, rt, fn in rows:
        ep_u = (ep_tag or "").upper()
        if not re.match(r"^S\d{2}E\d{2,4}$", ep_u):
            continue
        comb = f"{vk or ''} {rt or ''} {fn or ''}"
        res = extract_resolution_tag(comb, "")
        if not res or not _is_allowed_resolution(res) or not _is_allowed_codec(comb):
            continue
        codec = "X265" if re.search(r"x265|h\.?265|hevc", comb, re.I) else "X264"
        all_eps.add(ep_u)
        bucket_eps.setdefault((res, codec), set()).add(ep_u)

    need_cnt = max(expected_eps or 0, len(all_eps), 1)
    return [
        f"{res.lower()} {codec.lower()}"
        for res, codec in TARGET_REFILL_COMBOS
        if len(bucket_eps.get((res, codec), set())) < need_cnt
    ]


def _match_catalog_entries_for_show(catalog: list, pub_title: str, clean_t: str) -> list:
    """Matches a series against pre-loaded TV_Series_Index / TVSeries_Home / All_Anime_Home entries."""
    want_keys = {clean_t}
    no_the = re.sub(r"^the\s+", "", clean_t).strip()
    if no_the and no_the != "unknown":
        want_keys.add(no_the)
    pub_k = normalize_title_key(pub_title)
    if pub_k and pub_k != "unknown":
        want_keys.add(pub_k)
        pub_nt = re.sub(r"^the\s+", "", pub_k).strip()
        if pub_nt:
            want_keys.add(pub_nt)

    scored = []
    for e in (catalog or []):
        et = e.get("title") or ""
        ek = normalize_title_key(et)
        ek_nt = re.sub(r"^the\s+", "", ek).strip()
        if ek in want_keys or (ek_nt and ek_nt in want_keys):
            scored.append((100.0, e))
            continue
        sc = score_title_match(et, pub_title, expected_media_type="series")
        if sc >= 72.0:
            scored.append((sc, e))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [e for _, e in scored]


async def _refill_series_from_channel_resources(
    pub_title: str,
    clean_t: str,
    meta: dict,
    target_seasons: list = None,
    target_eps: set = None,
    cached_catalog: list = None
) -> dict:
    """Pulls missing episodes & 360p/480p/720p/1080p x264/x265 qualities from TV_Series_Index / TVSeries_Home / All_Anime_Home."""
    global CHCRAWL_RUNNING, CHCRAWL_STOP
    if CHCRAWL_RUNNING:
        return {"copied": 0, "blocked": True, "note": "channel crawler busy (continuing via bots)"}
    CHCRAWL_RUNNING, CHCRAWL_STOP = True, False
    LIVE_STATUS["chcrawl"] = f"Refill crawling {pub_title}"
    try:
        if cached_catalog is not None:
            strict_entries = _match_catalog_entries_for_show(cached_catalog, pub_title, clean_t)
        else:
            is_anime = detect_category(pub_title, "", {**meta, "is_series": True}) == "anime"
            entries = await _chcrawl_collect_catalog(source_kind="anime" if is_anime else "all", title_filter=pub_title)
            if not entries:
                entries = await _chcrawl_collect_catalog(source_kind="all", title_filter="")
            strict_entries = _match_catalog_entries_for_show(entries, pub_title, clean_t)

        if not strict_entries:
            return {"copied": 0, "blocked": False, "note": ""}

        total_copied, blocked, note = 0, False, ""
        for entry in strict_entries[:2]:
            if REFILL_STOP or CHCRAWL_STOP:
                blocked, note = True, "stopped by owner"
                break
            res = await _chcrawl_crawl_single_show(
                entry,
                force_recheck=True,
                target_seasons=target_seasons,
                target_eps=target_eps
            )
            total_copied += int(res.get("copied", 0))
            st = res.get("status", "")
            if st == "DAILY_JOIN_LIMIT":
                blocked, note = True, "daily join cap reached (continuing via bots)"
                break
            if st.startswith("FLOOD_LONG:") or st == "STOPPED":
                blocked, note = True, f"channel crawl paused ({st})"
                break
            await asyncio.sleep(0.8)

        _unify_series_slug_in_db(clean_t, make_slug_key(clean_t), alias_titles=[pub_title])
        return {"copied": total_copied, "blocked": blocked, "note": note}
    finally:
        CHCRAWL_RUNNING = False
        LIVE_STATUS["chcrawl"] = "Idle"


async def _ensure_all_storage_channels_scanned_full():
    """Ensures EVERY single storage channel (not even one skipped) is fully scanned into media_mirror + indexed_files_v4."""
    global SCAN_RUNNING, SCAN_STOP
    while SCAN_RUNNING and not REBUILD_STOP and not REFILL_STOP:
        LIVE_STATUS["scan"] = "Waiting for active scan..."
        await asyncio.sleep(2.0)
    if REBUILD_STOP or REFILL_STOP:
        return []

    SCAN_RUNNING, SCAN_STOP = True, False
    scanned_summary = []
    try:
        await sync_created_channels_from_dialogs()
        ch_map = load_all_channels_from_db()
        ich = SERIES_INDEX_CHANNEL or ch_map.get("series_index", 0)
        reg = get_all_registered_storage_channels(include_disabled=False)

        seen, targets = set(), []
        for cid, title, _, _, _ in reg:
            if cid and cid != ich and cid != BANNER_CHANNEL_ID and cid not in seen:
                seen.add(cid)
                targets.append((int(cid), title or str(cid)))
        for k, cid in ch_map.items():
            if k != "series_index" and cid and cid != ich and cid != BANNER_CHANNEL_ID and int(cid) not in seen:
                seen.add(int(cid))
                targets.append((int(cid), k.upper()))

        for idx, (cid, name) in enumerate(targets, 1):
            if SCAN_STOP or REBUILD_STOP or REFILL_STOP:
                break
            LIVE_STATUS["scan"] = f"{idx}/{len(targets)} ({name})"
            res = await scan_channel_resumable(cid, name, force_full=False, incremental_only=False)
            scanned_summary.append(res)
        return scanned_summary
    finally:
        SCAN_RUNNING = False
        LIVE_STATUS["scan"] = "Idle"


async def refill_series_advanced(
    target_title: str = None,
    target_season: int = None,
    target_seasons: list = None,
    target_eps: list = None,
    scan_first: bool = True,
    use_channel_resources: bool = True,
    use_bot_resources: bool = True,
    fill_resolutions: bool = True
) -> dict:
    """
    3-Tier Advanced Refill Engine (Verified Series Only — Zero Movies):
    Tier 1: Storage Consolidation across ALL channels
    Tier 2: Pre-loaded Channel Index Resources (TV_Series_Index / TVSeries_Home / All_Anime_Home)
    Tier 3: Resource Search Bot Pool (missing episodes + 360p/480p/720p/1080p x264 & x265 even when episodes are full, zero duplicates)
    """
    global REFILL_RUNNING, REFILL_STOP
    if REFILL_RUNNING:
        return {"ok": False, "summary": "⏳ An advanced refill is already running. Send <code>.stop</code> to halt immediately."}
    REFILL_RUNNING, REFILL_STOP = True, False
    LIVE_STATUS["refill"] = "Starting..."
    try:
        if scan_first:
            LIVE_STATUS["refill"] = "Scanning all storage channels..."
            await _ensure_all_storage_channels_scanned_full()
        if REFILL_STOP:
            return {"ok": False, "summary": "🛑 Refill stopped by owner."}

        req_seasons_list = sorted({int(s) for s in (target_seasons or []) if str(s).isdigit()})
        if target_season is not None and int(target_season) not in req_seasons_list:
            req_seasons_list.append(int(target_season))
            req_seasons_list.sort()
        req_eps_set = {int(e) for e in (target_eps or []) if str(e).isdigit()} or None

        targets = []
        if target_title:
            meta = await fetch_meta(target_title, force_type="series")
            pub = meta.get("public_title") or target_title.title()
            ct = normalize_title_key(pub)
            targets.append((ct, pub, {**meta, "is_series": True}, [target_title, ct]))
        else:
            conn = sqlite3.connect("storage_index.db")
            card_rows = conn.execute(
                "SELECT slug_key, clean_title, public_title FROM series_index_cards ORDER BY index_message_id ASC"
            ).fetchall()
            conn.close()

            sem = asyncio.Semaphore(6)
            async def _prep_card(row):
                sk, ct, pub_db = row
                if _is_junk_series_title(ct):
                    return None
                async with sem:
                    if REFILL_STOP:
                        return None
                    m = await fetch_meta(pub_db or ct, force_type="series")
                    pub = pub_db or m.get("public_title") or ct.title()
                    canon_ct = normalize_title_key(pub)
                    if _is_junk_series_title(canon_ct):
                        canon_ct = ct
                    return (canon_ct, pub, {**m, "is_series": True}, sorted({ct, canon_ct}))

            prepped = await asyncio.gather(*(_prep_card(r) for r in card_rows))
            seen_ct = set()
            for item in prepped:
                if item and item[0] not in seen_ct:
                    seen_ct.add(item[0])
                    targets.append(item)

        cached_ch_catalog = None
        if use_channel_resources and not REFILL_STOP:
            LIVE_STATUS["refill"] = "Loading channel index resources..."
            cached_ch_catalog = await _chcrawl_collect_catalog(source_kind="all", title_filter="")
            await client.send_message(
                "me",
                f"📡 <b>Channel Index Resources Loaded:</b> <code>{len(cached_ch_catalog)}</code> show link(s) ready "
                f"(TV_Series_Index / TVSeries_Home / All_Anime_Home)."
                + (
                    "\n⚠️ <i>0 links found — verify your account is joined to the source index channels.</i>"
                    if not cached_ch_catalog else ""
                ),
                parse_mode="HTML"
            )

        total_found, total_forwarded, total_ch_copied = 0, 0, 0
        queued_items, ch_blocked_note = [], ""
        channel_crawl_blocked = not use_channel_resources

        scope_str = (
            f" — <code>{target_title}</code>"
            + (f" ({', '.join(f'S{s:02d}' for s in req_seasons_list)})" if req_seasons_list else " (Full Series)")
            if target_title else f" — <code>VERIFIED SERIES (1 to {len(targets)})</code>"
        )
        lines = [f"🔁 <b>Advanced Series Refill Report</b>{scope_str}"]

        for idx, (ct, pub, meta, aliases) in enumerate(targets, 1):
            if REFILL_STOP:
                lines.append(f"🛑 <i>Stopped by owner at {idx}/{len(targets)} ({pub}).</i>")
                break
            LIVE_STATUS["refill"] = f"{idx}/{len(targets)}: {pub}"

            if not target_title and (idx == 1 or idx % 15 == 0):
                await client.send_message(
                    "me",
                    f"🔁 <b>Refill Progress:</b> <code>{idx}/{len(targets)}</code> — <code>{pub}</code> | "
                    f"Channels Filled: <code>+{total_ch_copied}</code> | Queued: <code>{len(queued_items)}</code>",
                    parse_mode="HTML"
                )

            seasons_filter = req_seasons_list or None
            cons = await _consolidate_existing_series_files(ct, pub, meta, target_seasons=seasons_filter, alias_titles=aliases)
            total_found += cons["found_files"]
            total_forwarded += cons["forwarded_files"]

            cat = await fetch_official_catalog(pub)
            off_seasons = cat.get("seasons") or {}
            have_map = get_indexed_seasons_and_eps(ct)
            slug = make_slug_key(ct)

            if req_seasons_list:
                check_seasons = req_seasons_list
            else:
                check_seasons = sorted(s for s in (set(off_seasons.keys()) | set(have_map.keys())) if s >= 1) or [1]

            def _compute_gaps(hmap: dict):
                whole_s, partial_s, qual_gap_s = [], {}, {}
                for sn in check_seasons:
                    oeps = off_seasons.get(sn) or []
                    if req_eps_set:
                        oeps = sorted(req_eps_set)
                    heps = set(hmap.get(sn, []))
                    if oeps:
                        miss = [e for e in oeps if e not in heps]
                        if miss:
                            if len(miss) == len(oeps) and not req_eps_set:
                                whole_s.append(sn)
                            else:
                                partial_s[sn] = (miss, len(oeps))
                    elif not heps:
                        whole_s.append(sn)

                    if fill_resolutions and sn not in whole_s:
                        m_quals = _get_missing_target_qualities(slug, sn, expected_eps=len(oeps))
                        if m_quals:
                            qual_gap_s[sn] = m_quals
                return whole_s, partial_s, qual_gap_s

            miss_whole, miss_partial, miss_qual = _compute_gaps(have_map)

            # Tier 2: Channel Index Resources FIRST (for missing episodes AND missing 360p/480p/720p/1080p x264/x265)
            ch_copied_now = 0
            if (miss_whole or miss_partial or miss_qual) and not channel_crawl_blocked and not REFILL_STOP:
                needed_seasons = sorted(set(miss_whole) | set(miss_partial.keys()) | set(miss_qual.keys()))
                ch_res = await _refill_series_from_channel_resources(
                    pub, ct, meta,
                    target_seasons=needed_seasons if req_seasons_list else None,
                    target_eps=req_eps_set,
                    cached_catalog=cached_ch_catalog
                )
                ch_copied_now = ch_res.get("copied", 0)
                total_ch_copied += ch_copied_now
                if ch_res.get("blocked"):
                    channel_crawl_blocked = True
                    ch_blocked_note = ch_res.get("note", "")
                if ch_copied_now > 0:
                    have_map = get_indexed_seasons_and_eps(ct)
                    miss_whole, miss_partial, miss_qual = _compute_gaps(have_map)

            # Refresh existing card ONLY if files were added (never spawns unverified text-only cards)
            all_have_tags = [f"S{sn:02d}E{en:02d}" for sn, el in have_map.items() if sn >= 1 for en in el]
            if all_have_tags and (cons["forwarded_files"] > 0 or ch_copied_now > 0 or target_title):
                await update_series_index_card(
                    {**meta, "is_series": True}, sorted(all_have_tags)[0],
                    alias_titles=aliases, upgrade_to_landscape=False
                )

            # Tier 3: Queue remaining episode gaps + missing 360p/480p/720p/1080p x264/x265 variants to Resource Bots
            bot_notes = []
            if use_bot_resources and not REFILL_STOP:
                for sn, (missing, total_o) in sorted(miss_partial.items()):
                    TITLE_QUEUE.append((
                        {
                            "raw": f"{pub} S{sn:02d}", "title": pub, "year": meta.get("year"),
                            "media_type": "series", "seasons": [sn], "season": sn,
                            "episodes": missing, "all_qualities": True, "manual": True
                        }, True
                    ))
                    bot_notes.append(f"S{sn:02d} ({len(missing)}/{total_o} eps)")
                    queued_items.append(f"{pub} S{sn:02d} ({len(missing)} eps)")

                if miss_whole:
                    TITLE_QUEUE.append((
                        {
                            "raw": f"{pub} S{miss_whole}", "title": pub, "year": meta.get("year"),
                            "media_type": "series", "seasons": miss_whole, "season": miss_whole[0],
                            "episodes": None, "all_qualities": True, "manual": True
                        }, True
                    ))
                    s_lbl = ", ".join(f"S{s:02d}" for s in miss_whole)
                    bot_notes.append(f"Full: {s_lbl}")
                    queued_items.append(f"{pub} [{s_lbl}]")

                qual_only_seasons = sorted(s for s in miss_qual if s not in miss_partial and s not in miss_whole)
                if qual_only_seasons:
                    TITLE_QUEUE.append((
                        {
                            "raw": f"{pub} S{qual_only_seasons} qualities", "title": pub, "year": meta.get("year"),
                            "media_type": "series", "seasons": qual_only_seasons, "season": qual_only_seasons[0],
                            "episodes": None, "all_qualities": True, "manual": True
                        }, True
                    ))
                    q_lbl = ", ".join(f"S{s:02d}" for s in qual_only_seasons)
                    bot_notes.append(f"Qualities(360-1080 x264/x265): {q_lbl}")
                    queued_items.append(f"{pub} [Qualities: {q_lbl}]")

                if queued_items and not CURRENT_PIPELINE_ACTIVE:
                    asyncio.create_task(process_queue())

            if target_title or cons["forwarded_files"] > 0 or ch_copied_now > 0 or bot_notes:
                have_summary = ", ".join(
                    f"S{s:02d}:{len(e)}eps" for s, e in sorted(have_map.items())
                    if s >= 1 and (not seasons_filter or s in seasons_filter)
                ) or "None yet"
                lines.append(
                    f"📺 <b>{idx}. {pub}</b>\n"
                    f"   • Storage: <code>{cons['found_files']}</code> ({have_summary}) | Consolidated: <code>+{cons['forwarded_files']}</code>\n"
                    f"   • Channels: <code>+{ch_copied_now}</code> | Bots: <code>{', '.join(bot_notes) if bot_notes else 'Complete ✅'}</code>"
                )
            await asyncio.sleep(0.2)

        if queued_items and use_bot_resources and not REFILL_STOP:
            asyncio.create_task(process_queue())

        lines.append(
            f"\n🏁 <b>Summary:</b> Audited <code>{len(targets)}</code> verified series | "
            f"Consolidated: <code>+{total_forwarded}</code> | "
            f"Channels Filled: <code>+{total_ch_copied}</code> | "
            f"Bots Queued: <code>{len(queued_items)}</code> job(s)."
            + (f"\nℹ️ <i>{ch_blocked_note}</i>" if ch_blocked_note else "")
        )
        return {
            "ok": True,
            "series_audited": len(targets),
            "found_existing": total_found,
            "forwarded": total_forwarded,
            "channel_filled": total_ch_copied,
            "queued": queued_items,
            "summary": "\n".join(lines[:35])
        }
    finally:
        REFILL_RUNNING = False
        LIVE_STATUS["refill"] = "Idle"


def _repair_stored_series_titles_in_db() -> int:
    """Re-normalizes existing episode titles in media_mirror & indexed_files_v4 so split episodes collapse into 1 series."""
    conn = sqlite3.connect("storage_index.db")
    fixed = 0
    try:
        for rid, old_ct, ep, raw_fn in conn.execute(
            "SELECT id, clean_title, ep_tag, raw_filename FROM media_mirror WHERE ep_tag LIKE 'S%E%'"
        ).fetchall():
            new_ct = _strip_ep_from_title(normalize_title_key(raw_fn or old_ct), ep)
            if not new_ct or new_ct == "unknown":
                new_ct = _strip_ep_from_title(normalize_title_key(old_ct or ""), ep)
            if new_ct and new_ct != "unknown" and new_ct != old_ct:
                conn.execute("UPDATE media_mirror SET clean_title=? WHERE id=?", (new_ct, rid))
                fixed += 1

        for rid, old_ct, old_slug, ep, fn in conn.execute(
            "SELECT id, clean_title, slug_key, ep_tag, file_name FROM indexed_files_v4 WHERE ep_tag LIKE 'S%E%'"
        ).fetchall():
            new_ct = _strip_ep_from_title(normalize_title_key(fn or old_ct), ep)
            if not new_ct or new_ct == "unknown":
                new_ct = _strip_ep_from_title(normalize_title_key(old_ct or ""), ep)
            if new_ct and new_ct != "unknown":
                new_slug = make_slug_key(new_ct)
                if new_ct != old_ct or new_slug != old_slug:
                    try:
                        conn.execute(
                            "UPDATE indexed_files_v4 SET clean_title=?, slug_key=? WHERE id=?",
                            (new_ct, new_slug, rid),
                        )
                        fixed += 1
                    except sqlite3.IntegrityError:
                        conn.execute("DELETE FROM indexed_files_v4 WHERE id=?", (rid,))
        conn.commit()
    finally:
        conn.close()
    return fixed


async def rebuild_series_index_channel(refill_missing: bool = True, force_recreate_all: bool = False) -> dict:
    """
    Fast, Complete Series Index Rebuild (16:9 Landscape):
    1. Scans EVERY registered storage channel completely (zero channels skipped).
    2. Pre-groups aliases & verifies all candidates concurrently (8x faster, zero dropped cards on 429).
    3. Builds/updates 16:9 Landscape Series Index Cards for every series found in storage.
    4. Optionally starts 1st->Last 3-Tier Refill in background without blocking.
    """
    global REBUILD_RUNNING, REBUILD_STOP
    if REBUILD_RUNNING:
        return {"cards": 0, "summary": "⏳ Index rebuild is already running. Send <code>.stop</code> to cancel or <code>.status</code> to inspect."}
    REBUILD_RUNNING, REBUILD_STOP = True, False
    LIVE_STATUS["rebuild"] = "Phase 1/3: Scanning all storage channels"
    try:
        await client.send_message("me", "📡 <b>Rebuild Phase 1/3:</b> Deep-scanning every storage channel (none skipped)...", parse_mode="HTML")
        scan_results = await _ensure_all_storage_channels_scanned_full()
        if REBUILD_STOP:
            return {"cards": 0, "summary": "🛑 Rebuild stopped by owner during Phase 1."}

        ch_map = load_all_channels_from_db()
        index_ch = SERIES_INDEX_CHANNEL or ch_map.get("series_index", 0) or await get_or_create_genre_channel("series_index")

        if force_recreate_all:
            old_ids = [m.id async for m in iter_channel_messages_safe(index_ch, limit=None)]
            for i in range(0, len(old_ids), 100):
                if REBUILD_STOP:
                    break
                try:
                    await client.delete_messages(index_ch, old_ids[i:i + 100])
                    await asyncio.sleep(0.35)
                except Exception:
                    pass
            conn = sqlite3.connect("storage_index.db")
            conn.execute("DELETE FROM series_index_cards")
            conn.execute("DELETE FROM series_bot_assignments")
            conn.commit()
            conn.close()
            existing_cards = {}
        else:
            existing_cards = await _sync_existing_index_cards_from_channel(index_ch)

        conn = sqlite3.connect("storage_index.db")
        rows = conn.execute(
            "SELECT DISTINCT clean_title, ep_tag FROM media_mirror WHERE msg_id > 0 AND ep_tag LIKE 'S%E%' "
            "UNION SELECT DISTINCT clean_title, ep_tag FROM indexed_files_v4 WHERE message_id > 0 AND ep_tag LIKE 'S%E%'"
        ).fetchall()
        conn.close()

        # Pre-group raw titles by normalized base slug BEFORE TMDB calls (massive speedup)
        grouped = {}
        for ct, ep in rows:
            if not ct or ct == "unknown" or len(ct) < 2 or ct.isdigit():
                continue
            ep_u = (ep or "").upper()
            if not re.match(r"^S\d{2}E\d{2,4}$", ep_u):
                continue
            base_ct = re.sub(r"^the\s+", "", ct).strip() or ct
            gkey = make_slug_key(base_ct)
            g = grouped.setdefault(gkey, {"best_ct": ct, "aliases": set(), "eps": set()})
            g["aliases"].add(ct)
            g["eps"].add(ep_u)
            if len(ct) < len(g["best_ct"]) and not ct.startswith("the "):
                g["best_ct"] = ct

        total_groups = len(grouped)
        LIVE_STATUS["rebuild"] = f"Phase 2/3: Verifying 0/{total_groups} titles"
        await client.send_message(
            "me",
            f"⚡ <b>Rebuild Phase 2/3:</b> Scanned <code>{len(scan_results)}</code> storage channels. "
            f"Fast-verifying <code>{total_groups}</code> grouped series title(s)...",
            parse_mode="HTML"
        )

        # Concurrent fast verification (8 at a time)
        sem = asyncio.Semaphore(8)
        verified_series, movies_skipped, done_cnt = {}, 0, 0
        group_list = list(grouped.values())

        async def _verify_group(g):
            nonlocal done_cnt
            async with sem:
                if REBUILD_STOP:
                    return None
                ct, eps = g["best_ct"], g["eps"]
                if re.search(r"\b(?:the\s+movie|full\s+movie)\b", ct, re.I) and len(eps) < 2:
                    done_cnt += 1
                    return ("movie", g, None)
                m_tv = await fetch_meta(ct, force_type="series")
                if len(eps) == 1 and not m_tv.get("tmdb_id"):
                    done_cnt += 1
                    return ("movie", g, None)
                pub = m_tv.get("public_title") or ct.title()
                if score_title_match(pub, ct, expected_media_type="series") < 60.0:
                    m_tv = dict(m_tv)
                    m_tv["public_title"] = ct.title()
                    m_tv["title"] = ct
                m_tv["is_series"] = True
                done_cnt += 1
                if done_cnt % 50 == 0:
                    LIVE_STATUS["rebuild"] = f"Phase 2/3: Verified {done_cnt}/{total_groups}"
                return ("series", g, m_tv)

        for i in range(0, len(group_list), 40):
            if REBUILD_STOP:
                return {"cards": 0, "summary": "🛑 Rebuild stopped by owner during verification."}
            batch_res = await asyncio.gather(*(_verify_group(g) for g in group_list[i:i + 40]))
            for item in batch_res:
                if not item:
                    continue
                kind, g, meta = item
                if kind != "series":
                    movies_skipped += 1
                    continue
                pub = meta.get("public_title") or g["best_ct"].title()
                canon_ct = normalize_title_key(pub)
                if not canon_ct or canon_ct == "unknown":
                    canon_ct = g["best_ct"]
                canon_slug = make_slug_key(canon_ct)
                ent = verified_series.setdefault(
                    canon_slug,
                    {"clean_t": canon_ct, "meta": meta, "aliases": set(), "eps": set()}
                )
                ent["aliases"].update(g["aliases"])
                ent["eps"].update(g["eps"])

        sorted_verified = sorted(verified_series.items(), key=lambda kv: (kv[1]["meta"].get("public_title") or kv[0]).lower())
        created, updated, failed_cards, movie_cards_cleaned, movies_linked, verified_slugs = 0, 0, 0, 0, 0, set()
        created_names = []

        await client.send_message(
            "me",
            f"🖼️ <b>Publishing 16:9 Landscape Cards:</b> <code>{len(sorted_verified)}</code> verified series found (A→Z)...",
            parse_mode="HTML"
        )

        for idx, (canon_slug, ent) in enumerate(sorted_verified, 1):
            if REBUILD_STOP:
                break
            pub_n = ent["meta"].get("public_title") or ent["clean_t"]
            LIVE_STATUS["rebuild"] = f"Cards {idx}/{len(sorted_verified)}: {pub_n}"
            try:
                _unify_series_slug_in_db(ent["clean_t"], canon_slug, alias_titles=list(ent["aliases"]))
                lm = _find_linked_movies_for_series(ent["clean_t"])
                movies_linked += len(lm)

                need_fresh = force_recreate_all or (canon_slug not in existing_cards) or (not existing_cards[canon_slug].get("is_photo"))
                st = await update_series_index_card(
                    ent["meta"], sorted(list(ent["eps"]))[0],
                    force_resend=need_fresh, linked_movies=lm, alias_titles=list(ent["aliases"]),
                    upgrade_to_landscape=need_fresh
                )
                if st in ("created", "updated"):
                    verified_slugs.add(canon_slug)
                if st == "created":
                    created += 1
                    created_names.append(pub_n)
                    await asyncio.sleep(1.1)
                elif st == "updated":
                    updated += 1
                    await asyncio.sleep(0.35)
                else:
                    failed_cards += 1
            except Exception as card_err:
                failed_cards += 1
                print(f"⚠️ Rebuild card failed ({pub_n}): {redact_secrets(card_err)}")

            if idx % 25 == 0 and idx < len(sorted_verified):
                await client.send_message(
                    "me",
                    f"🖼️ <b>Cards Progress:</b> <code>{idx}/{len(sorted_verified)}</code> "
                    f"(New: <code>{created}</code> | Updated: <code>{updated}</code> | Failed: <code>{failed_cards}</code>)...",
                    parse_mode="HTML"
                )


        if not REBUILD_STOP:
            stale_mids, stale_slugs = [], []
            for ex_slug, ex_info in existing_cards.items():
                if ex_slug not in verified_slugs:
                    stale_mids.append(ex_info["msg_id"])
                    stale_slugs.append(ex_slug)
            if stale_mids:
                for i in range(0, len(stale_mids), 100):
                    try:
                        await client.delete_messages(index_ch, stale_mids[i:i + 100])
                        movie_cards_cleaned += len(stale_mids[i:i + 100])
                        await asyncio.sleep(0.35)
                    except Exception:
                        pass
                conn = sqlite3.connect("storage_index.db")
                conn.executemany("DELETE FROM series_index_cards WHERE slug_key=?", [(s,) for s in stale_slugs])
                conn.commit()
                conn.close()

        if refill_missing and not REBUILD_STOP:
            async def _bg_refill_after_rebuild():
                await client.send_message(
                    "me",
                    "🔁 <b>Rebuild Phase 3/3:</b> Background 3-Tier Refill (1st→Last, Episodes + 480p/720p/1080p) started...",
                    parse_mode="HTML"
                )
                refill_res = await refill_series_advanced(
                    target_title=None, target_season=None, scan_first=False,
                    use_channel_resources=True, use_bot_resources=True, fill_resolutions=True
                )
                await client.send_message("me", refill_res["summary"], parse_mode="HTML")

            _register_bg_task("refill", _bg_refill_after_rebuild())

        lines = [
            "📺 <b>Series Index Rebuild (16:9 Landscape) Complete</b>" + (" <i>(Stopped early)</i>" if REBUILD_STOP else ""),
            f"• <b>Storage Channels Scanned:</b> <code>{len(scan_results)}</code> | <b>Verified Series:</b> <code>{len(verified_slugs)}/{len(sorted_verified)}</code>",
            f"• <b>New Landscape Cards:</b> <code>{created}</code> | <b>Updated:</b> <code>{updated}</code>" + (f" | <b>Failed:</b> <code>{failed_cards}</code>" if failed_cards else ""),
            f"• <b>Movies Excluded:</b> <code>{movies_skipped}</code> | <b>Empty/Stale Cleaned:</b> <code>{movie_cards_cleaned}</code>",
            f"• <b>Linked Franchise Movies:</b> <code>{movies_linked}</code>",
        ]
        if created_names:
            lines.append(
                f"• <b>Added:</b> {', '.join(f'<code>{x}</code>' for x in created_names[:10])}"
                + (f" (+{len(created_names) - 10} more)" if len(created_names) > 10 else "")
            )
        if refill_missing and not REBUILD_STOP:
            lines.append("• <b>Phase 3/3 Refill:</b> Running 1st→Last in background (use <code>.status</code> or <code>.stop</code>).")
        return {
            "cards": created + updated, "created": created, "updated": updated,
            "channels_scanned": len(scan_results), "movies_linked": movies_linked,
            "summary": "\n".join(lines)
        }
    finally:
        REBUILD_RUNNING = False
        LIVE_STATUS["rebuild"] = "Idle"


AZ_BUCKETS = ["0-9"] + [chr(c) for c in range(ord("A"), ord("Z") + 1)]
AZ_INDEX_LOCK = asyncio.Lock()
AZ_INDEX_TIMER = None
AZ_PENDING_BUCKETS = set()


def _az_bucket_for_title(title: str) -> str:
    s = strip_emojis_and_diacritics(str(title or "")).strip()
    if not s:
        return "0-9"
    ch = s[0].upper()
    return ch if ("A" <= ch <= "Z") else "0-9"


async def _az_resolve_target_channel():
    """Resolves AZ_SERIES_INDEX_CHANNEL (or @thebackroomseries fallback) -> (channel_id, public_username)."""
    spec = AZ_SERIES_INDEX_CHANNEL or BACKROOM_SERIES_CHANNEL
    if not spec:
        return 0, ""
    if re.fullmatch(r"-100\d{6,}", spec):
        cid = int(spec)
        try:
            ent = await client.get_entity(cid)
            return cid, (getattr(ent, "username", "") or "")
        except Exception:
            return cid, ""
    try:
        ent = await client.get_entity(spec.lstrip("@"))
        eid = int(getattr(ent, "id", 0) or 0)
        cid = int(f"-100{eid}") if eid > 0 and (getattr(ent, "broadcast", False) or getattr(ent, "megagroup", False)) else eid
        return cid, (getattr(ent, "username", "") or spec.lstrip("@"))
    except Exception:
        ms = await resolve_dialog_or_channel(spec)
        if ms:
            uname = ms[0][0] if (ms[0][0] and " " not in str(ms[0][0])) else ""
            return int(ms[0][1]), uname
    return 0, ""


def _az_msg_jump_url(channel_id: int, username: str, msg_id: int) -> str:
    if username:
        return f"https://t.me/{username.lstrip('@')}/{int(msg_id)}"
    raw_cid = str(abs(int(channel_id)))
    if raw_cid.startswith("100"):
        raw_cid = raw_cid[3:]
    return f"https://t.me/c/{raw_cid}/{int(msg_id)}"


async def _az_fetch_turso_series_ids() -> dict:
    """Fetches all available series from Turso in 1 HTTP call (returns lookup map + full list)."""
    by_key, records = {}, []
    if not TURSO_DATABASE_URL or not TURSO_AUTH_TOKEN:
        return {"by_key": by_key, "records": records}
    base = re.sub(r"^(?:libsql|turso)://", "https://", TURSO_DATABASE_URL.strip(), flags=re.I).rstrip("/")
    sql = (
        "SELECT m.id, m.title, m.normalized_title, m.slug_key, m.release_year FROM movies m "
        "WHERE (m.media_type='tv' OR m.content_type='series') "
        "AND COALESCE(json_extract(m.metadata_json, '$.Type'), 'series') != 'movie' "
        "AND m.title NOT IN ('English Subtitles','File Name:') "
        "AND EXISTS (SELECT 1 FROM movie_files mf2 WHERE mf2.movie_id=m.id AND mf2.is_available=1) "
        "ORDER BY m.title ASC"
    )
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{base}/v2/pipeline",
                headers={"Authorization": f"Bearer {TURSO_AUTH_TOKEN}", "Content-Type": "application/json"},
                json={"requests": [{"type": "execute", "stmt": {"sql": sql}}, {"type": "close"}]},
                timeout=15,
            ) as resp:
                if resp.status != 200:
                    return {"by_key": by_key, "records": records}
                data = await resp.json()
                res = (((data.get("results") or [{}])[0].get("response") or {}).get("result") or {})
                cols = [c.get("name") for c in (res.get("cols") or [])]
                for row in (res.get("rows") or []):
                    obj = {}
                    for i, c in enumerate(cols):
                        cell = row[i] if i < len(row) else {}
                        obj[c] = None if (not cell or cell.get("type") == "null") else cell.get("value")
                    mid = int(obj["id"]) if str(obj.get("id") or "").isdigit() else 0
                    title = str(obj.get("title") or "").strip()
                    if not mid or not title:
                        continue
                    rec = {
                        "id": mid,
                        "title": title,
                        "year": int(obj["release_year"]) if str(obj.get("release_year") or "").isdigit() and int(obj["release_year"]) > 1900 else None,
                    }
                    records.append(rec)
                    for k in (
                        str(obj.get("slug_key") or "").strip().lower(),
                        make_slug_key(obj.get("normalized_title") or title),
                        normalize_title_key(title),
                    ):
                        if k and k != "unknown" and k not in by_key:
                            by_key[k] = rec
    except Exception as e:
        print(f"⚠️ AZ Turso lookup skipped: {redact_secrets(e)}")
    return {"by_key": by_key, "records": records}


async def _az_fetch_web_series_fallback() -> dict:
    """Fallback if Turso env vars are not set on Render: pulls all TV Shows & Anime series from thebackroom.lol API."""
    by_key, records, seen_ids = {}, [], set()
    web_base = (WEB_API_URL or "https://thebackroom.lol").rstrip("/")
    try:
        async with aiohttp.ClientSession() as session:
            for cat in ("TV Show", "Anime"):
                for pg in range(1, 35):
                    url = f"{web_base}/api/v1/movies/search?category={quote_plus(cat)}&limit=60&page={pg}&sort=title&order=asc"
                    async with session.get(url, timeout=12) as resp:
                        if resp.status != 200:
                            break
                        payload = await resp.json(content_type=None)
                        data = (payload or {}).get("data") or {}
                        items = data.get("items") or []
                        if not items:
                            break
                        for it in items:
                            mid = int(it.get("id") or 0)
                            title = str(it.get("title") or "").strip()
                            if not mid or mid >= 600000 or not title or mid in seen_ids:
                                continue
                            if cat == "Anime" and str(it.get("media_type") or "").lower() == "movie":
                                continue
                            seen_ids.add(mid)
                            yr_v = it.get("release_year")
                            rec = {
                                "id": mid,
                                "title": title,
                                "year": int(yr_v) if str(yr_v or "").isdigit() and int(yr_v) > 1900 else None,
                            }
                            records.append(rec)
                            for k in (make_slug_key(title), normalize_title_key(title)):
                                if k and k != "unknown" and k not in by_key:
                                    by_key[k] = rec
                        if not data.get("has_more"):
                            break
                    await asyncio.sleep(0.15)
    except Exception as e:
        print(f"⚠️ AZ web API fallback skipped: {redact_secrets(e)}")
    return {"by_key": by_key, "records": records}


async def _az_recover_existing_posts(cid: int) -> dict:
    """Recovers existing A–Z letter posts & pinned NAV from the channel after a Render restart."""
    recovered = {}
    try:
        async for m in client.iter_messages(cid, limit=100):
            txt = (m.raw_text or m.text or "").strip()
            if not txt:
                continue
            first_ln = txt.splitlines()[0].strip()
            if "Alphabetical Series Index Navigation" in first_ln:
                recovered.setdefault("NAV", {})[0] = {"mid": int(m.id), "hash": ""}
                continue
            m_hdr = re.match(r"^[—–\-]+\s*(0\s*-\s*9|[A-Z])(?:\s*\(Part\s*(\d+)/\d+\))?\s*[—–\-]+", first_ln)
            if m_hdr:
                bk = "0-9" if m_hdr.group(1).startswith("0") else m_hdr.group(1).upper()
                pidx = max(0, int(m_hdr.group(2)) - 1) if m_hdr.group(2) else 0
                recovered.setdefault(bk, {}).setdefault(pidx, {"mid": int(m.id), "hash": ""})
    except Exception as e:
        print(f"⚠️ AZ post recovery skipped: {redact_secrets(e)}")
    return recovered


def _az_collect_storage_series(remote_data: dict) -> dict:
    """Merges ALL series from Turso/Website + local SQLite storage channels into {'0-9': [...], 'A': ..., 'Z': ...}."""
    web_base = (WEB_API_URL or "https://thebackroom.lol").rstrip("/")
    turso_map = (remote_data or {}).get("by_key") or {}
    remote_records = (remote_data or {}).get("records") or []

    conn = sqlite3.connect("storage_index.db", timeout=30.0)
    card_titles = {
        r[0]: (r[1], r[2])
        for r in conn.execute("SELECT slug_key, clean_title, public_title FROM series_index_cards").fetchall()
    }
    raw_rows = conn.execute(
        "SELECT DISTINCT clean_title FROM indexed_files_v4 WHERE ep_tag LIKE 'S%E%' AND message_id > 0 "
        "UNION SELECT DISTINCT clean_title FROM media_mirror WHERE ep_tag LIKE 'S%E%' AND msg_id > 0"
    ).fetchall()
    conn.close()

    by_slug = {}

    az_noise_re = re.compile(r"\b(?:manga|manhwa|extras?|making\s+of|behind\s+the\s+scenes|the\s+house\s+that\s+dragons\s+built|ova|recap)\b", re.I)

    def _az_dedup_key(t: str) -> str:
        s = re.sub(r"\s+\b(?:us|uk)\b$", "", normalize_title_key(t), flags=re.I).strip()
        s = re.sub(r"\s+0*\d{1,3}$", "", s).strip() if re.search(r"[a-z]{4,}\s+0*\d{1,3}$", s) else s
        return re.sub(r"[^a-z0-9]+", "", s).rstrip("s") or make_slug_key(t)

    # 1. Seed directly from Turso / Website catalog (works immediately even right after Render restarts)
    for rec in remote_records:
        disp_title = str(rec.get("title") or "").strip()
        if not disp_title or _is_junk_series_title(normalize_title_key(disp_title)) or az_noise_re.search(disp_title):
            continue
        # Skip episode-split entries like 'hackSIGN 10'..'hackSIGN 26'
        if re.search(r"[A-Za-z]{4,}\s+\d{1,3}$", disp_title) and not re.search(r"\b(?:part|season|19\d\d|20\d\d)\b", disp_title, re.I):
            base_no_ep = re.sub(r"\s+\d{1,3}$", "", disp_title).strip()
            if _az_dedup_key(base_no_ep) in by_slug:
                continue
        canon_slug = _az_dedup_key(disp_title)
        if canon_slug in by_slug:
            continue
        by_slug[canon_slug] = {
            "slug": canon_slug,
            "title": disp_title,
            "year": rec.get("year"),
            "url": f"{web_base}/?movie={int(rec['id'])}",
            "bucket": _az_bucket_for_title(disp_title),
        }

    # 2. Merge any newly uploaded series from local SQLite storage channels
    for (ct,) in raw_rows:
        if not ct or _is_junk_series_title(ct):
            continue
        base_ct = re.sub(r"^the\s+", "", ct).strip() or ct
        slug = make_slug_key(ct)
        base_slug = make_slug_key(base_ct)

        t_hit = turso_map.get(slug) or turso_map.get(base_slug) or turso_map.get(ct) or turso_map.get(base_ct)
        card_hit = card_titles.get(slug) or card_titles.get(base_slug)

        disp_title = (t_hit["title"] if t_hit and t_hit.get("title") else None) or (card_hit[1] if card_hit and card_hit[1] else ct.title())
        canon_slug = make_slug_key(disp_title)
        if canon_slug in by_slug:
            continue

        yr = t_hit.get("year") if t_hit else None
        url = f"{web_base}/?movie={t_hit['id']}" if (t_hit and t_hit.get("id")) else f"{web_base}/?q={quote_plus(disp_title)}"
        by_slug[canon_slug] = {
            "slug": canon_slug,
            "title": disp_title,
            "year": yr,
            "url": url,
            "bucket": _az_bucket_for_title(disp_title),
        }

    grouped = {b: [] for b in AZ_BUCKETS}
    for item in by_slug.values():
        grouped[item["bucket"]].append(item)
    for b in AZ_BUCKETS:
        grouped[b].sort(key=lambda x: strip_emojis_and_diacritics(x["title"]).lower())
    return grouped


def _az_render_bucket_chunks(bucket: str, items: list) -> list:
    """Renders 1+ HTML messages per letter bucket matching the clean '— A —' + '▶️ Title' hyperlink layout."""
    header = "0 - 9" if bucket == "0-9" else bucket
    if not items:
        return [f"— <b>{header}</b> —\n\n<i>No series indexed under {header} yet.</i>"]

    chunks, cur_lines, cur_len, prev_digit = [], [], 0, ""
    max_lines, max_chars = 75, 3400

    for it in items:
        line = f'▶️ <a href="{_esc_html(it["url"])}">{_esc_html(it["title"])}</a>'
        sep = ""
        if bucket == "0-9":
            lead = (it["title"][0] if it["title"] else "#")
            lead_grp = lead if lead.isdigit() else "#"
            if prev_digit and lead_grp != prev_digit and cur_lines:
                sep = "\n"
            prev_digit = lead_grp

        add_len = len(line) + len(sep) + 1
        if cur_lines and (len(cur_lines) >= max_lines or (cur_len + add_len) > max_chars):
            chunks.append(cur_lines)
            cur_lines, cur_len = [], 0
            sep = ""
        cur_lines.append(f"{sep}{line}")
        cur_len += len(line) + len(sep) + 1

    if cur_lines:
        chunks.append(cur_lines)

    out = []
    total_parts = len(chunks)
    for idx, lines in enumerate(chunks):
        part_tag = f" (Part {idx + 1}/{total_parts})" if total_parts > 1 else ""
        out.append(f"— <b>{header}{part_tag}</b> —\n\n" + "\n".join(lines))
    return out


async def sync_az_series_index(only_buckets: set = None, force_rebuild: bool = False) -> str:
    """
    Maintains an Alphabetical A–Z Series Index channel:
    - Pulls from Turso (or Website API fallback) + Local SQLite so it is never empty after restarts
    - Recovers existing channel post IDs automatically so posts edit in-place
    """
    if MOVIES_ONLY:
        return "⚠️ Skipped A–Z Series Index in MOVIES_ONLY mode."
    tok = (BOT_POOL[0]["token"] if BOT_POOL else "") or WEBSITE_BOT_TOKEN or BOT_TOKEN
    if not tok:
        return "⚠️ No Bot API token available to send inline buttons."

    async with AZ_INDEX_LOCK:
        cid, uname = await _az_resolve_target_channel()
        if not cid:
            return "⚠️ Set <code>AZ_SERIES_INDEX_CHANNEL</code> or join <code>@thebackroomseries</code> first."

        await promote_all_bots_in_channel(cid)
        remote_data = await _az_fetch_turso_series_ids()
        if not remote_data.get("records"):
            remote_data = await _az_fetch_web_series_fallback()
        grouped = _az_collect_storage_series(remote_data)

        conn = sqlite3.connect("storage_index.db", timeout=30.0)
        saved = {}
        for bk, pidx, mid, chash in conn.execute(
            "SELECT bucket_key, part_idx, message_id, content_hash FROM az_index_posts WHERE channel_id=?", (cid,)
        ).fetchall():
            saved.setdefault(bk, {})[int(pidx)] = {"mid": int(mid), "hash": chash}
        conn.close()

        if not saved:
            saved = await _az_recover_existing_posts(cid)

        if force_rebuild:
            old_mids = [p["mid"] for parts in saved.values() for p in parts.values() if p.get("mid")]
            conn = sqlite3.connect("storage_index.db", timeout=30.0)
            conn.execute("DELETE FROM az_index_posts WHERE channel_id=?", (cid,))
            conn.commit()
            conn.close()
            for i in range(0, len(old_mids), 100):
                try:
                    await client.delete_messages(cid, old_mids[i:i + 100])
                except Exception:
                    pass
            saved = {}

        target_buckets = [b for b in AZ_BUCKETS if (not only_buckets or b in only_buckets or b not in saved)]
        created_n, updated_n, nav_dirty = 0, 0, bool(force_rebuild or "NAV" not in saved)

        async with aiohttp.ClientSession() as session:
            for b in target_buckets:
                chunks = _az_render_bucket_chunks(b, grouped.get(b, []))
                prev_parts = saved.get(b, {})

                for pidx, html_txt in enumerate(chunks):
                    h = hashlib.sha1(html_txt.encode()).hexdigest()
                    old = prev_parts.get(pidx)
                    if old and old["hash"] == h and not force_rebuild:
                        continue

                    new_mid = 0
                    if old and old["mid"]:
                        res = await _bot_api_post_retry429(session, tok, "editMessageText", {
                            "chat_id": cid,
                            "message_id": old["mid"],
                            "text": html_txt,
                            "parse_mode": "HTML",
                            "disable_web_page_preview": "true",
                        })
                        desc = (res.get("description") or "").lower()
                        if res.get("ok") or "not modified" in desc:
                            new_mid = old["mid"]
                            updated_n += 1

                    if not new_mid:
                        res = await _bot_api_post_retry429(session, tok, "sendMessage", {
                            "chat_id": cid,
                            "text": html_txt,
                            "parse_mode": "HTML",
                            "disable_web_page_preview": "true",
                        })
                        if res.get("ok") and (res.get("result") or {}).get("message_id"):
                            new_mid = int(res["result"]["message_id"])
                            created_n += 1
                            if pidx == 0:
                                nav_dirty = True

                    if new_mid:
                        saved.setdefault(b, {})[pidx] = {"mid": new_mid, "hash": h}
                        conn = sqlite3.connect("storage_index.db", timeout=30.0)
                        conn.execute(
                            "INSERT OR REPLACE INTO az_index_posts (channel_id, bucket_key, part_idx, message_id, content_hash, updated_at) "
                            "VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
                            (cid, b, pidx, new_mid, h),
                        )
                        conn.commit()
                        conn.close()
                    await asyncio.sleep(0.45)

                extra_parts = [p for p in prev_parts if p >= len(chunks)]
                if extra_parts:
                    del_mids = [prev_parts[p]["mid"] for p in extra_parts if prev_parts[p]["mid"]]
                    if del_mids:
                        try:
                            await client.delete_messages(cid, del_mids)
                        except Exception:
                            pass
                    conn = sqlite3.connect("storage_index.db", timeout=30.0)
                    conn.executemany(
                        "DELETE FROM az_index_posts WHERE channel_id=? AND bucket_key=? AND part_idx=?",
                        [(cid, b, p) for p in extra_parts],
                    )
                    conn.commit()
                    conn.close()

            web_url = (WEB_API_URL or "https://thebackroom.lol").rstrip("/")
            def _btn(label):
                mid0 = ((saved.get(label) or {}).get(0) or {}).get("mid", 0)
                return {"text": label, "url": _az_msg_jump_url(cid, uname, mid0) if mid0 else web_url}

            kb_rows = [[_btn("0-9")]]
            letters = [chr(c) for c in range(ord("A"), ord("X") + 1)]
            for i in range(0, len(letters), 3):
                kb_rows.append([_btn(letters[i]), _btn(letters[i + 1]), _btn(letters[i + 2])])
            kb_rows.append([_btn("Y"), _btn("Z")])
            kb_rows.append([{"text": "ALL IN ONE WEBSITE", "url": web_url}])

            nav_text = "📍 <b>Alphabetical Series Index Navigation</b>"
            nav_markup = json.dumps({"inline_keyboard": kb_rows})
            nav_hash = hashlib.sha1(f"{nav_text}|{nav_markup}".encode()).hexdigest()
            prev_nav = (saved.get("NAV") or {}).get(0)

            if nav_dirty or not prev_nav or prev_nav["hash"] != nav_hash:
                nav_mid = 0
                if prev_nav and prev_nav["mid"]:
                    r_nav = await _bot_api_post_retry429(session, tok, "editMessageText", {
                        "chat_id": cid,
                        "message_id": prev_nav["mid"],
                        "text": nav_text,
                        "parse_mode": "HTML",
                        "reply_markup": nav_markup,
                    })
                    if r_nav.get("ok") or "not modified" in (r_nav.get("description") or "").lower():
                        nav_mid = prev_nav["mid"]
                if not nav_mid:
                    r_nav = await _bot_api_post_retry429(session, tok, "sendMessage", {
                        "chat_id": cid,
                        "text": nav_text,
                        "parse_mode": "HTML",
                        "reply_markup": nav_markup,
                    })
                    if r_nav.get("ok") and (r_nav.get("result") or {}).get("message_id"):
                        nav_mid = int(r_nav["result"]["message_id"])
                        await _bot_api_post_retry429(session, tok, "pinChatMessage", {
                            "chat_id": cid,
                            "message_id": nav_mid,
                            "disable_notification": "true",
                        })
                if nav_mid:
                    conn = sqlite3.connect("storage_index.db", timeout=30.0)
                    conn.execute(
                        "INSERT OR REPLACE INTO az_index_posts (channel_id, bucket_key, part_idx, message_id, content_hash, updated_at) "
                        "VALUES (?, 'NAV', 0, ?, ?, CURRENT_TIMESTAMP)",
                        (cid, nav_mid, nav_hash),
                    )
                    conn.commit()
                    conn.close()

        total_series = sum(len(v) for v in grouped.values())
        return (
            f"📍 <b>A–Z Series Index Synced</b>\n"
            f"• <b>Total Series Listed:</b> <code>{total_series}</code>\n"
            f"• <b>Created Posts:</b> <code>{created_n}</code> | <b>Updated Posts:</b> <code>{updated_n}</code>"
        )


def _schedule_az_index_update(title: str = "", delay_sec: float = 25.0):
    """Debounced auto-updater: batches new uploads & updates only affected letter post(s) after Turso sync."""
    global AZ_INDEX_TIMER
    if MOVIES_ONLY:
        return
    if title:
        AZ_PENDING_BUCKETS.add(_az_bucket_for_title(title))
    else:
        AZ_PENDING_BUCKETS.clear()

    if AZ_INDEX_TIMER and not AZ_INDEX_TIMER.done():
        AZ_INDEX_TIMER.cancel()

    async def _run_debounced():
        try:
            await asyncio.sleep(max(5.0, float(delay_sec)))
            buckets = set(AZ_PENDING_BUCKETS) if AZ_PENDING_BUCKETS else None
            AZ_PENDING_BUCKETS.clear()
            await sync_az_series_index(only_buckets=buckets, force_rebuild=False)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            print(f"⚠️ Auto A-Z index update skipped: {redact_secrets(e)}")

        AZ_INDEX_TIMER = asyncio.create_task(_run_debounced())


def handle_one_by_one_movie_command(raw_text: str):
    """Launches one protected MAX movie discovery job per command."""

    txt = (raw_text or "").strip()
    low = txt.lower()

    mode = None
    query = ""
    limit = 10000
    pages = 500

    m_hindi = re.match(
        r"^(?:[./!]?(?:all\s+)?(?:hindi|bollywood)(?:\s+movies?)?)(?:\s+(\d+))?$",
        low, flags=re.I
    )
    m_world = re.match(
        r"^(?:[./!]?(?:all\s+)?(?:world|global|all)(?:\s+movies?)?)(?:\s+(\d+))?$",
        low, flags=re.I
    )
    m_trend = re.match(
        r"^(?:[./!]?trending(?:\s+movies?)?)(?:\s+(\d+))?$",
        low, flags=re.I
    )
    m_fran = re.match(
        r"^(?:[./!]?franchise)\s+(.+)$",
        txt, flags=re.I
    )

    if m_hindi:
        mode = "hindi"
        limit = int(m_hindi.group(1) or 15000)
        pages = 500

    elif m_world:
        mode = "world"
        limit = int(m_world.group(1) or 25000)
        pages = 500

    elif m_trend:
        mode = "trending"
        limit = int(m_trend.group(1) or 500)
        pages = 25

    elif m_fran:
        mode = "franchise"
        query = m_fran.group(1).strip()
        limit = 200
        pages = 20

    else:
        return False

    # Prevent duplicate simultaneous commands.
    active_jobs = globals().setdefault(
        "_ACTIVE_MOVIE_DISCOVERY_COMMANDS", set()
    )

    job_key = f"{mode}:{query.strip().casefold()}"

    if job_key in active_jobs:
        return True

    active_jobs.add(job_key)

    async def _run_movie_job():
        try:
            await client.send_message(
                "me",
                f"🚀 Running MAX one-by-one movie discovery: "
                f"<code>{txt}</code>...",
                parse_mode="html"
            )

            if mode == "world":
                items = await discover_world_movies_one_by_one(
                    max_pages=pages,
                    limit=limit
                )

                res = await auto_look_enqueue_one_by_one(
                    items,
                    source_tag="world_max"
                )

                report = (
                    f"🌍 <b>MAX Worldwide Movies Queued One-by-One</b>\n"
                    f"• Discovered: <b>{len(items)}</b>\n"
                    f"• Queued: <b>{res.get('queued', 0)}</b>\n"
                    f"• Skipped: <b>{res.get('skipped', 0)}</b>"
                )

            else:
                report = await run_one_by_one_movie_action(
                    mode=mode,
                    query=query,
                    limit=limit,
                    pages=pages
                )

            await client.send_message(
                "me",
                report,
                parse_mode="html"
            )

        except asyncio.CancelledError:
            raise

        except Exception as e:
            await client.send_message(
                "me",
                f"❌ One-by-one movie command error: "
                f"<code>{redact_secrets(e)}</code>",
                parse_mode="html"
            )

        finally:
            active_jobs.discard(job_key)

    asyncio.create_task(_run_movie_job())
    return True


def handle_azindex_command(raw_text: str):
    """Launches manual .azindex commands in the background (tracks in ACTIVE_BG_TASKS so .stop cancels it)."""
    arg = re.sub(r"^\.azindex\b", "", (raw_text or "").strip(), flags=re.I).strip()
    arg_low = arg.lower()

    async def _run_manual():
        try:
            if arg_low == "scan":
                await client.send_message("me", "📡 <b>A–Z Index:</b> Scanning all storage channels first...", parse_mode="HTML")
                await _ensure_all_storage_channels_scanned_full()
                res = await sync_az_series_index(only_buckets=None, force_rebuild=False)
            elif arg_low in ("fresh", "rebuild", "reset"):
                await client.send_message("me", "♻️ <b>A–Z Index:</b> Rebuilding all 27 letter posts &amp; pinned navigation from scratch...", parse_mode="HTML")
                res = await sync_az_series_index(only_buckets=None, force_rebuild=True)
            elif arg and (arg_low in ("0-9", "09", "#") or re.fullmatch(r"[a-z]", arg_low)):
                b = "0-9" if arg_low in ("0-9", "09", "#") else arg.upper()
                await client.send_message("me", f"🔄 <b>A–Z Index:</b> Updating bucket <code>{b}</code>...", parse_mode="HTML")
                res = await sync_az_series_index(only_buckets={b}, force_rebuild=False)
            else:
                await client.send_message("me", "🔄 <b>A–Z Index:</b> Syncing changed letters &amp; pinned navigation...", parse_mode="HTML")
                res = await sync_az_series_index(only_buckets=None, force_rebuild=False)
            await client.send_message("me", res, parse_mode="HTML")
        except asyncio.CancelledError:
            await client.send_message("me", "🛑 <b>A–Z Index</b> cancelled by <code>.stop</code>.", parse_mode="HTML")
        except Exception as e:
            await client.send_message("me", f"⚠️ <b>A–Z Index Error:</b> <code>{redact_secrets(e)[:300]}</code>", parse_mode="HTML")

    _register_bg_task("azindex", _run_manual())

# ============================================================================
# 6. DELIVERY BOTS: EXACT REFERENCE MENU (SERIES & MOVIES) + PROFESSIONAL UI
# ============================================================================
async def _bot_api_post(session: aiohttp.ClientSession, token: str, method: str, data: dict) -> dict:
    try:
        async with session.post(f"https://api.telegram.org/bot{token}/{method}", data=data, timeout=12) as r: return await r.json()
    except Exception: return {}

def _build_delivery_complete_message(title_display: str, scope_label: str, quality_label: str, sent_count: int, mins: int) -> str:
    """Professional, clean, UI-friendly final card shown after delivering series/movie files."""
    return (
        f"✨ <b>DELIVERY COMPLETE</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🎬 <b>Title:</b> <code>{title_display}</code>\n"
        f"📦 <b>Selection:</b> <code>{scope_label}</code>  •  🎞 <b>Quality:</b> <code>{quality_label}</code>\n"
        f"📁 <b>Files Delivered:</b> <code>{sent_count}</code>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"⏳ <b>Auto-Delete Active:</b> Expires in <b>{mins} minutes</b>.\n"
        f"💡 <i>Forward or save to Saved Messages now to keep permanently.</i>"
    )

async def ensure_backroom_banner_ready():
    """Auto-finds Posters Channel by name, unlocks copying, promotes bots, and grabs latest photo ID."""
    global BANNER_CHANNEL_ID, BANNER_MSG_ID
    if not BANNER_CHANNEL_ID:
        matches = await resolve_dialog_or_channel(BANNER_SOURCE_CHANNEL)
        if not matches:
            print(f"⚠️ Banner channel '{BANNER_SOURCE_CHANNEL}' not found.")
            return
        _, BANNER_CHANNEL_ID, _ = matches[0]
    try:
        await client(ToggleNoForwardsRequest(peer=BANNER_CHANNEL_ID, enabled=False))
    except Exception:
        pass
    await promote_all_bots_in_channel(BANNER_CHANNEL_ID)
    try:
        async for m in client.iter_messages(BANNER_CHANNEL_ID, limit=15):
            if m.photo:
                BANNER_MSG_ID = m.id
                print(f"🖼️ Banner ready from {BANNER_SOURCE_CHANNEL} ({BANNER_CHANNEL_ID}, msg {m.id})")
                return
    except Exception as e:
        print(f"⚠️ Banner load skipped: {redact_secrets(e)}")


async def _send_banner_options_menu(session: aiohttp.ClientSession, tok: str, bot_username: str, chat_id: int, reply_to_msg_id: int, reply_markup: dict, title: str = "", scope_label: str = "", is_series: bool = True) -> dict:
    """Shows the real 16:9 Series/Movie widescreen artwork (Netflix-style) + 'Choose Options :' + blue quality buttons."""
    markup_json = json.dumps(reply_markup)
    art_url, pub_title, yr_str = "", title, ""

    if title:
        meta = await fetch_meta(title, force_type="series" if is_series else "movie")
        pub_title = meta.get("public_title") or title
        yr_str = f" ({meta['year']})" if meta.get("year") and str(meta["year"]) not in pub_title else ""
        art_url = meta.get("backdrop_url") or meta.get("poster_url") or ""

    if pub_title:
        icon = "📺" if is_series else "🎬"
        scope_part = f"  •  <code>{scope_label}</code>" if scope_label else ""
        caption_html = f"{icon} <b>{pub_title}{yr_str}</b>{scope_part}\n\n<b>Choose Options :</b>"
    else:
        caption_html = "<b>Choose Options :</b>"

    # 1. Send real 16:9 Series/Movie artwork (like Netflix Series reference!)
    if art_url:
        res = await _bot_api_post(session, tok, "sendPhoto", {
            "chat_id": chat_id,
            "photo": art_url,
            "caption": caption_html,
            "parse_mode": "HTML",
            "reply_to_message_id": reply_to_msg_id,
            "reply_markup": markup_json
        })
        if res.get("ok"):
            return res

    # 2. Fallback to Posters Channel Backroom banner if no TMDB art exists
    if not BANNER_MSG_ID:
        await ensure_backroom_banner_ready()
    if BANNER_MSG_ID:
        res = await _bot_api_post(session, tok, "copyMessage", {
            "chat_id": chat_id,
            "from_chat_id": BANNER_CHANNEL_ID,
            "message_id": BANNER_MSG_ID,
            "caption": caption_html,
            "parse_mode": "HTML",
            "reply_to_message_id": reply_to_msg_id,
            "reply_markup": markup_json
        })
        if res.get("ok"):
            return res

    return await _bot_api_post(session, tok, "sendMessage", {
        "chat_id": chat_id,
        "text": caption_html,
        "parse_mode": "HTML",
        "reply_to_message_id": reply_to_msg_id,
        "reply_markup": markup_json
    })

def _build_arc_menu_markup(slug: str, sc: str, arcs: list, page: int = 1, canon_only: bool = False) -> dict:
    filtered = [a for a in arcs if not (canon_only and a["is_filler"])] or arcs
    total_pages = max(1, (len(filtered) + ARCS_PER_PAGE - 1) // ARCS_PER_PAGE)
    page = max(1, min(page, total_pages))
    start_idx = (page - 1) * ARCS_PER_PAGE
    slice_arcs = filtered[start_idx : start_idx + ARCS_PER_PAGE]

    rows = []
    for offset, a in enumerate(slice_arcs, start_idx + 1):
        head_lbl = str(a["label"] or "").strip()
        if not head_lbl or GENERIC_ARC_SKIP_RE.fullmatch(head_lbl):
            head_lbl = f"Episodes {a['start_ep']}–{a['end_ep']}"
        elif not re.search(r"\b(?:arc|saga|chapter|filler)\b", head_lbl, re.I):
            head_lbl = f"{head_lbl} Arc"
        btn_lbl = f"{offset}. {head_lbl} [{a['start_ep']}–{a['end_ep']}]"
        rows.append([{
            "text": btn_lbl[:60],
            "callback_data": f"arco:{slug}:{sc}:{a['arc_idx']}:{page}:{int(canon_only)}",
            "style": "primary"
        }])

    nav = []
    if page > 1:
        nav.append({"text": "⬅️ Prev", "callback_data": f"arcp:{slug}:{sc}:{page-1}:{int(canon_only)}"})
    if total_pages > 1:
        nav.append({"text": f"📄 {page}/{total_pages}", "callback_data": f"arcp:{slug}:{sc}:{page}:{int(canon_only)}"})
    if page < total_pages:
        nav.append({"text": "Next ➡️", "callback_data": f"arcp:{slug}:{sc}:{page+1}:{int(canon_only)}"})
    if nav:
        rows.append(nav)

    if any(a["is_filler"] for a in arcs):
        toggle_lbl = "🎯 Showing: Canon Only (Show All)" if canon_only else "⚡ Hide Fillers (Canon Only)"
        rows.append([{"text": toggle_lbl, "callback_data": f"arcp:{slug}:{sc}:1:{int(not canon_only)}"}])

    return {"inline_keyboard": rows}

async def _send_season_or_arc_menu(session: aiohttp.ClientSession, tok: str, buname: str, cid: int, umid: int, slug: str, sc: str):
    snum = int(sc[1:]) if sc[1:].isdigit() else 1
    avail_eps = get_season_episode_numbers(slug, sc)
    if not avail_eps:
        em = await _bot_api_post(session, tok, "sendMessage", {
            "chat_id": cid, "reply_to_message_id": umid,
            "text": f"⚠️ <b>Season {snum:02d}</b> has no verified files uploaded yet.", "parse_mode": "HTML"
        })
        if em.get("ok"):
            schedule_bot_auto_delete(buname, cid, em["result"]["message_id"])
        return

    title_disp = lookup_title_for_slug(slug)
    if len(avail_eps) > LONG_SEASON_EP_THRESHOLD:
        arcs = await get_or_build_season_arcs(slug, sc, title_disp, avail_eps)
        markup = _build_arc_menu_markup(slug, sc, arcs, page=1, canon_only=False)
        mm = await _send_banner_options_menu(
            session, tok, buname, cid, umid, markup,
            title=title_disp, scope_label=f"Season {snum:02d} • {len(avail_eps)} Eps", is_series=True
        )
        if mm.get("ok"):
            schedule_bot_auto_delete(buname, cid, mm["result"]["message_id"])
        return

    vs = get_available_season_variants(slug, sc)
    if not vs:
        em = await _bot_api_post(session, tok, "sendMessage", {
            "chat_id": cid, "reply_to_message_id": umid,
            "text": f"⚠️ <b>Season {snum:02d}</b> has no verified files uploaded yet.", "parse_mode": "HTML"
        })
        if em.get("ok"):
            schedule_bot_auto_delete(buname, cid, em["result"]["message_id"])
        return

    qbtns = [[{
        "text": v["label"],
        "callback_data": f"dlq_{register_delivery_cb_token(slug, sc, v['variant_key'], v['label'])}",
        "style": "primary"
    }] for v in vs]
    mm = await _send_banner_options_menu(
        session, tok, buname, cid, umid, {"inline_keyboard": qbtns},
        title=title_disp, scope_label=f"Season {snum:02d}", is_series=True
    )
    if mm.get("ok"):
        schedule_bot_auto_delete(buname, cid, mm["result"]["message_id"])

async def _handle_delivery_callback(session: aiohttp.ClientSession, tok: str, buname: str, cb: dict, mins: int):
    cid = ((cb.get("message") or {}).get("chat") or {}).get("id")
    smid = (cb.get("message") or {}).get("message_id")
    cbd = (cb.get("data") or "").strip()
    if not cid:
        return

    # 1. Arc pagination & Canon-Only toggle
    m_page = re.fullmatch(r"arcp:([a-z0-9]+):(S\d{2}):(\d+):([01])", cbd, re.I)
    if m_page:
        slug, sc, page, canon_f = m_page.group(1).lower(), m_page.group(2).upper(), int(m_page.group(3)), bool(int(m_page.group(4)))
        avail_eps = get_season_episode_numbers(slug, sc)
        arcs = await get_or_build_season_arcs(slug, sc, lookup_title_for_slug(slug), avail_eps)
        await _bot_api_post(session, tok, "answerCallbackQuery", {"callback_query_id": cb.get("id")})
        if smid and arcs:
            markup = _build_arc_menu_markup(slug, sc, arcs, page=page, canon_only=canon_f)
            await _bot_api_post(session, tok, "editMessageReplyMarkup", {
                "chat_id": cid, "message_id": smid, "reply_markup": json.dumps(markup)
            })
        return

    # 2. Open an Arc -> show verified qualities for that arc only
    m_open = re.fullmatch(r"arco:([a-z0-9]+):(S\d{2}):(\d+):(\d+):([01])", cbd, re.I)
    if m_open:
        slug, sc = m_open.group(1).lower(), m_open.group(2).upper()
        arc_idx, page, canon_i = int(m_open.group(3)), int(m_open.group(4)), int(m_open.group(5))
        avail_eps = get_season_episode_numbers(slug, sc)
        arcs = await get_or_build_season_arcs(slug, sc, lookup_title_for_slug(slug), avail_eps)
        arc = next((a for a in arcs if a["arc_idx"] == arc_idx), None)
        if not arc:
            await _bot_api_post(session, tok, "answerCallbackQuery", {"callback_query_id": cb.get("id"), "text": "⚠️ Arc not found. Open the link again.", "show_alert": True})
            return
        vs = get_available_season_variants(slug, sc, start_ep=arc["start_ep"], end_ep=arc["end_ep"])
        if not vs:
            await _bot_api_post(session, tok, "answerCallbackQuery", {"callback_query_id": cb.get("id"), "text": "⚠️ No verified files in this arc yet.", "show_alert": True})
            return
        qbtns = [[{
            "text": f"{v['label']} ({v['ep_count']} eps)",
            "callback_data": f"dlq_{register_delivery_cb_token(slug, sc, v['variant_key'], v['label'], arc['start_ep'], arc['end_ep'])}",
            "style": "primary"
        }] for v in vs]
        qbtns.append([{"text": f"⬅️ Back to Arcs", "callback_data": f"arcp:{slug}:{sc}:{page}:{canon_i}"}])
        await _bot_api_post(session, tok, "answerCallbackQuery", {"callback_query_id": cb.get("id"), "text": f"📂 {arc['label']} [{arc['start_ep']}–{arc['end_ep']}]"})
        if smid:
            await _bot_api_post(session, tok, "editMessageReplyMarkup", {
                "chat_id": cid, "message_id": smid, "reply_markup": json.dumps({"inline_keyboard": qbtns})
            })
        return

    # 3. Deliver chosen quality (Movie, Full Season, or Single Arc)
    slug = sc = vf = lbl = None
    start_ep = end_ep = 0
    m1 = re.fullmatch(r"dlq_([a-f0-9]{12})", cbd)
    m3 = re.fullmatch(r"dlq_([a-z0-9]+)_(S\d{2}|MOVIE)_([A-Z0-9_]+)", cbd, re.I)
    if m1 and (rec := lookup_delivery_cb_token(m1.group(1))):
        slug, sc, vf, lbl = rec[0], rec[1], rec[2], rec[3]
        if len(rec) >= 6:
            start_ep, end_ep = int(rec[4] or 0), int(rec[5] or 0)
    elif m3:
        slug, sc, vf, lbl = m3.group(1).lower(), m3.group(2).upper(), m3.group(3).upper(), format_variant_key_human(m3.group(3))
    if not slug or not sc:
        await _bot_api_post(session, tok, "answerCallbackQuery", {"callback_query_id": cb.get("id"), "text": "⚠️ Menu expired. Open the link again.", "show_alert": True})
        return

    if sc == "MOVIE":
        rows = get_movie_messages_for_slug(slug, variant_filter=vf)
        scope_label = "Full Movie"
    else:
        rows = get_season_messages_for_slug(slug, sc, variant_filter=vf, start_ep=start_ep, end_ep=end_ep, include_meta=True)
        snum = int(sc[1:]) if sc[1:].isdigit() else 1
        scope_label = f"Season {snum:02d} • Eps {start_ep}–{end_ep}" if (start_ep and end_ep) else f"Season {snum:02d}"

    if not rows:
        await _bot_api_post(session, tok, "answerCallbackQuery", {"callback_query_id": cb.get("id"), "text": "⚠️ No verified files for this quality.", "show_alert": True})
        return
    await _bot_api_post(session, tok, "answerCallbackQuery", {"callback_query_id": cb.get("id"), "text": f"📥 Sending {len(rows)} file(s)..."})
    if smid:
        schedule_bot_auto_delete(buname, cid, smid)
    sent_ids = []
    title_display = lookup_title_for_slug(slug)
    is_anime_dl = False
    arcs_dl = []
    if sc != "MOVIE":
        dl_meta = await fetch_meta(title_display, force_type="series")
        is_anime_dl = detect_category(title_display, "", dl_meta) == "anime"
        avail_dl_eps = get_season_episode_numbers(slug, sc)
        if avail_dl_eps:
            await ensure_season_episode_titles(
                slug, sc, title_display, ep_num=max(avail_dl_eps), meta=dl_meta, is_anime_hint=is_anime_dl
            )
        if is_anime_dl or len(avail_dl_eps) >= 16 or (start_ep and end_ep):
            arcs_dl = await get_or_build_season_arcs(slug, sc, title_display, avail_dl_eps, meta_override=dl_meta, is_anime_hint=is_anime_dl)

    for row in rows:
        sch, sm, ep_c, b_key_c, rt_c = row[:5]
        at_c = row[5] if len(row) > 5 else (2 if "DUAL" in (b_key_c or "") else (3 if "MULTI" in (b_key_c or "") else 1))
        fn_c = row[6] if len(row) > 6 else ""
        copy_payload = {
            "chat_id": cid, "from_chat_id": sch, "message_id": sm,
            "reply_markup": json.dumps(GREEN_BOT_API_MARKUP)
        }
        if sc != "MOVIE":
            ep_arc = lookup_episode_arc_label(slug, sc, episode_num_from_tag(ep_c), arcs_cache=arcs_dl)
            copy_payload["caption"] = build_clean_episode_caption(
                title_display, ep_c, res_tag=rt_c, codec=b_key_c,
                audio_tier=at_c, raw_fn=fn_c, is_anime=is_anime_dl, arc_title=ep_arc
            )
            copy_payload["parse_mode"] = "HTML"
        cp = {}
        for mk in (GREEN_BOT_API_MARKUP, PLAIN_BRAND_WITH_WEB_MARKUP, PLAIN_BRAND_MARKUP):
            copy_payload["reply_markup"] = json.dumps(mk)
            cp = await _bot_api_post(session, tok, "copyMessage", copy_payload)
            if not cp.get("ok") and (cp.get("parameters") or {}).get("retry_after"):
                await asyncio.sleep(min(int(cp["parameters"]["retry_after"]) + 1, 20))
                cp = await _bot_api_post(session, tok, "copyMessage", copy_payload)
            if cp.get("ok"):
                break
            desc_c = (cp.get("description") or "").lower()
            if not any(k in desc_c for k in ("style", "reply markup", "button")):
                break
        if cp.get("ok") and (cp.get("result") or {}).get("message_id"):
            mid = cp["result"]["message_id"]
            sent_ids.append(mid)
            schedule_bot_auto_delete(buname, cid, mid)
        await asyncio.sleep(0.45)

    if sent_ids:
        title_display = lookup_title_for_slug(slug)
        done_rows = []
        if sc != "MOVIE" and start_ep and end_ep:
            avail_eps = get_season_episode_numbers(slug, sc)
            arcs = await get_or_build_season_arcs(slug, sc, title_display, avail_eps)
            nxt_arc = next((a for a in arcs if a["start_ep"] > end_ep), None)
            if nxt_arc:
                done_rows.append([{
                    "text": f"➡️ Next Arc: {nxt_arc['label']} [{nxt_arc['start_ep']}–{nxt_arc['end_ep']}]"[:60],
                    "callback_data": f"arco:{slug}:{sc}:{nxt_arc['arc_idx']}:1:0",
                    "style": "primary"
                }])
        done_rows.append(GREEN_BRAND_ROW)
        wn = await _bot_api_post(session, tok, "sendMessage", {
            "chat_id": cid,
            "text": _build_delivery_complete_message(title_display, scope_label, lbl, len(sent_ids), mins),
            "parse_mode": "HTML",
            "reply_markup": json.dumps({"inline_keyboard": done_rows})
        })
        if wn.get("ok"):
            schedule_bot_auto_delete(buname, cid, wn["result"]["message_id"])


async def poll_single_delivery_bot(bot_obj: dict):
    tok, buname, off = bot_obj["token"], bot_obj.get("username", ""), 0
    mins = max(1, round(AUTO_DELETE_SECONDS / 60))
    async with aiohttp.ClientSession() as session:
        try: await session.get(f"https://api.telegram.org/bot{tok}/deleteWebhook?drop_pending_updates=false", timeout=8)
        except Exception: pass
        while True:
            try:
                async with session.get(f"https://api.telegram.org/bot{tok}/getUpdates?offset={off}&timeout=20", timeout=25) as resp:
                    if resp.status != 200: await asyncio.sleep(4); continue
                    for upd in ((await resp.json()).get("result") or []):
                        off = upd["update_id"] + 1

                        cb = upd.get("callback_query")
                        if cb:
                            await _handle_delivery_callback(session, tok, buname, cb, mins)
                            continue

                        msg = upd.get("message") or {}
                        text, cid, umid = (msg.get("text") or "").strip(), (msg.get("chat") or {}).get("id"), msg.get("message_id")
                        if not cid or not text.startswith("/start"): continue

                        m_mov = re.match(r"^/start\s+movie_([a-z0-9]+)", text, re.I)
                        if m_mov:
                            mslug = m_mov.group(1).lower()
                            mvs = get_available_movie_variants(mslug)
                            if not mvs:
                                em = await _bot_api_post(session, tok, "sendMessage", {"chat_id": cid, "reply_to_message_id": umid, "text": "⚠️ No verified movie files found yet."})
                                if em.get("ok"): schedule_bot_auto_delete(buname, cid, em["result"]["message_id"])
                                continue
                            # Exact reference UI: Banner + "Choose Options :" + clean full-width blue quality buttons ONLY
                            qbtns = [[{
                                "text": v["label"],
                                "callback_data": f"dlq_{register_delivery_cb_token(mslug, 'MOVIE', v['variant_key'], v['label'])}",
                                "style": "primary"
                            }] for v in mvs]
                            mm = await _send_banner_options_menu(session, tok, buname, cid, umid, {"inline_keyboard": qbtns}, title=lookup_title_for_slug(mslug), scope_label="Movie", is_series=False)
                            if mm.get("ok"):
                                schedule_bot_auto_delete(buname, cid, mm["result"]["message_id"])
                            continue

                        m = re.match(r"^/start\s+season_([a-z0-9]+)_(S\d{2})", text, re.I)
                        if not m:
                            im = await _bot_api_post(session, tok, "sendMessage", {"chat_id": cid, "reply_to_message_id": umid, "text": "🎬 Tap a Season or Movie button in our Channels to choose your quality."})
                            if im.get("ok"): schedule_bot_auto_delete(buname, cid, im["result"]["message_id"])
                            continue

                        slug, sc = m.group(1).lower(), m.group(2).upper()               
                        await _send_season_or_arc_menu(session, tok, buname, cid, umid, slug, sc)
            except Exception:
                await asyncio.sleep(4)

def _chcrawl_get_daily_joins() -> int:
    conn = sqlite3.connect("storage_index.db")
    row = conn.execute(
        "SELECT private_joins FROM channel_crawl_daily WHERE day_utc=?",
        (current_utc_date_str(),),
    ).fetchone()
    conn.close()
    return int(row[0]) if row else 0


def _chcrawl_inc_daily_joins() -> int:
    day = current_utc_date_str()
    conn = sqlite3.connect("storage_index.db")
    conn.execute(
        "INSERT INTO channel_crawl_daily (day_utc, private_joins) VALUES (?, 1) "
        "ON CONFLICT(day_utc) DO UPDATE SET private_joins = private_joins + 1",
        (day,),
    )
    row = conn.execute(
        "SELECT private_joins FROM channel_crawl_daily WHERE day_utc=?", (day,)
    ).fetchone()
    conn.commit()
    conn.close()
    return int(row[0]) if row else 1


CHCRAWL_TABLES_READY = False
CHCRAWL_LAST_PRIVATE_JOIN_TS = 0.0
GLOBAL_FLOOD_UNTIL = 0.0
CHCRAWL_ADAPTIVE_MULTIPLIER = 1.0


def _chcrawl_ensure_tables():
    global CHCRAWL_TABLES_READY
    if CHCRAWL_TABLES_READY:
        return
    conn = sqlite3.connect("storage_index.db")
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS channel_crawl_join_log ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, joined_at REAL NOT NULL)"
        )
        try:
            conn.execute("ALTER TABLE channel_crawl_state ADD COLUMN channel_id INTEGER DEFAULT 0")
        except Exception:
            pass
        conn.commit()
        CHCRAWL_TABLES_READY = True
    finally:
        conn.close()


def _chcrawl_get_state(url: str) -> dict:
    _chcrawl_ensure_tables()
    conn = sqlite3.connect("storage_index.db")
    row = conn.execute(
        "SELECT status, last_msg_id, copied_count, COALESCE(channel_id, 0) "
        "FROM channel_crawl_state WHERE url=?",
        (url,),
    ).fetchone()
    conn.close()
    if not row:
        return {"status": "pending", "last_msg_id": 0, "copied_count": 0, "channel_id": 0}
    return {
        "status": row[0],
        "last_msg_id": int(row[1] or 0),
        "copied_count": int(row[2] or 0),
        "channel_id": int(row[3] or 0),
    }


def _chcrawl_save_state(
    url: str,
    source_kind: str,
    title: str,
    status: str,
    last_msg_id: int = 0,
    copied_count: int = 0,
    channel_id: int = 0,
):
    _chcrawl_ensure_tables()
    conn = sqlite3.connect("storage_index.db")
    conn.execute(
        "INSERT INTO channel_crawl_state "
        "(url, source_kind, title, status, last_msg_id, copied_count, updated_at, channel_id) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(url) DO UPDATE SET "
        "source_kind=excluded.source_kind, title=excluded.title, status=excluded.status, "
        "last_msg_id=excluded.last_msg_id, copied_count=excluded.copied_count, "
        "updated_at=excluded.updated_at, "
        "channel_id=CASE WHEN excluded.channel_id != 0 THEN excluded.channel_id ELSE channel_crawl_state.channel_id END",
        (url, source_kind, title, status, int(last_msg_id or 0), int(copied_count or 0), time.time(), int(channel_id or 0)),
    )
    conn.commit()
    conn.close()


def _chcrawl_save_cached_cid(url: str, entity):
    if not url or not entity:
        return
    eid = getattr(entity, "id", 0)
    if not eid:
        return
    cid = (
        int(f"-100{eid}")
        if eid > 0 and (getattr(entity, "broadcast", False) or getattr(entity, "megagroup", False))
        else int(eid)
    )
    _chcrawl_ensure_tables()
    conn = sqlite3.connect("storage_index.db")
    cur = conn.execute("UPDATE channel_crawl_state SET channel_id=? WHERE url=?", (cid, url))
    if cur.rowcount == 0:
        conn.execute(
            "INSERT OR IGNORE INTO channel_crawl_state "
            "(url, source_kind, title, status, last_msg_id, copied_count, updated_at, channel_id) "
            "VALUES (?, 'series', '', 'pending', 0, 0, ?, ?)",
            (url, time.time(), cid),
        )
    conn.commit()
    conn.close()


def _chcrawl_hourly_joins_info() -> tuple:
    """Returns (joins_in_last_hour, seconds_until_next_slot) persisted across restarts."""
    _chcrawl_ensure_tables()
    now = time.time()
    cutoff = now - 3600.0
    conn = sqlite3.connect("storage_index.db")
    conn.execute("DELETE FROM channel_crawl_join_log WHERE joined_at < ?", (cutoff,))
    rows = conn.execute("SELECT joined_at FROM channel_crawl_join_log ORDER BY joined_at ASC").fetchall()
    conn.commit()
    conn.close()
    cnt = len(rows)
    wait_s = max(60, int((rows[0][0] + 3600.0) - now) + 5) if cnt >= CHCRAWL_MAX_PRIVATE_JOINS_PER_HOUR else 0
    return cnt, wait_s


def _chcrawl_record_private_join():
    global CHCRAWL_LAST_PRIVATE_JOIN_TS
    _chcrawl_ensure_tables()
    now = time.time()
    CHCRAWL_LAST_PRIVATE_JOIN_TS = now
    _chcrawl_inc_daily_joins()
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT INTO channel_crawl_join_log (joined_at) VALUES (?)", (now,))
    conn.commit()
    conn.close()



def _chcrawl_btn_url(btn) -> str:
    """Extracts URL across both Telethon <1.45 (btn.url) and Telethon 1.45+ / Layer 229 (btn.type.url)."""
    url = getattr(btn, "url", None)
    if url:
        return str(url)
    btype = getattr(btn, "type", None)
    if btype:
        url = getattr(btype, "url", None)
        if url:
            return str(url)
    inner = getattr(btn, "button", None)
    if inner:
        url = getattr(inner, "url", None) or getattr(getattr(inner, "type", None), "url", None)
        if url:
            return str(url)
    return ""


def _chcrawl_parse_tg_url(raw_url: str):
    if not raw_url:
        return None
    u = re.sub(r"[\u200b-\u200f\u2060\ufeff]+", "", str(raw_url)).strip()
    m_tg_inv = re.match(r"^tg://join\?invite=([A-Za-z0-9_-]+)", u, re.I)
    if m_tg_inv:
        return {"kind": "invite", "hash": m_tg_inv.group(1), "url": f"https://t.me/+{m_tg_inv.group(1)}"}
    m_tg_res = re.match(r"^tg://resolve\?domain=([A-Za-z][A-Za-z0-9_]{3,})(?:&post=(\d+))?", u, re.I)
    if m_tg_res:
        uname = m_tg_res.group(1)
        if not uname.lower().endswith("bot"):
            mid = int(m_tg_res.group(2)) if m_tg_res.group(2) else 0
            return {"kind": "public", "username": uname, "msg_id": mid, "url": f"https://t.me/{uname}"}
    u_clean = u.split("?")[0].rstrip("/")
    m_inv = re.match(
        r"^(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me|telegram\.dog)/(?:\+|joinchat/)([A-Za-z0-9_-]+)",
        u_clean,
        re.I,
    )
    if m_inv:
        return {"kind": "invite", "hash": m_inv.group(1), "url": f"https://t.me/+{m_inv.group(1)}"}
    m_priv = re.match(
        r"^(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me|telegram\.dog)/c/(\d+)(?:/(\d+))?$",
        u_clean,
        re.I,
    )
    if m_priv:
        cid = int(f"-100{m_priv.group(1)}")
        mid = int(m_priv.group(2)) if m_priv.group(2) else 0
        return {"kind": "private_id", "channel_id": cid, "msg_id": mid, "url": f"https://t.me/c/{m_priv.group(1)}"}
    m_pub = re.match(
        r"^(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me|telegram\.dog)/(?:s/)?([A-Za-z][A-Za-z0-9_]{3,})(?:/(\d+))?$",
        u_clean,
        re.I,
    )
    if m_pub:
        uname = m_pub.group(1)
        if uname.lower() in {"addstickers", "proxy", "socks", "share", "iv", "c", "s", "addlist"}:
            return None
        if uname.lower().endswith("bot"):
            return None
        mid = int(m_pub.group(2)) if m_pub.group(2) else 0
        return {"kind": "public", "username": uname, "msg_id": mid, "url": f"https://t.me/{uname}"}
    return None


BAD_MEDIA_TITLE_NOISE_RE = re.compile(
    r"\b(?:manga|manhwa|webtoon|light\s*novel|making\s+of|behind\s+the\s+scenes|soundtrack|ost|trailer|teaser|preview)\b",
    re.I,
)

def _clean_junk_title_suffix(title: str, raw_user_input: str = "") -> str:
    """Strips accidental 'manga'/'soundtrack' pollution unless the user explicitly asked for it."""
    t = re.sub(r"\s+", " ", str(title or "")).strip()
    if not t:
        return t
    if not BAD_MEDIA_TITLE_NOISE_RE.search(raw_user_input or ""):
        t = re.sub(r"\s+\b(?:manga|manhwa|webtoon|light\s*novel|ost|soundtrack)\b$", "", t, flags=re.I).strip()
    return t

async def resolve_corrected_title(raw_query: str, target_year: int = None, prefer_kind: str = None) -> dict:
    """
    Corrects typos & lookalikes (e.g. 'hajime no lppo' -> 'Hajime no Ippo', 'bluelock' -> 'Blue Lock')
    via Jikan (anime), TMDB, and Gemini BEFORE searching bots or channels.
    Never returns bogus 'manga' titles unless explicitly requested.
    """
    raw = re.sub(r"\s+", " ", str(raw_query or "").strip())
    if not raw:
        return {"official_title": "", "variants": [], "year": target_year, "media_type": prefer_kind, "meta": {}}

    force_mt = "series" if prefer_kind in ("anime", "series", "tv", "tvhome", "web", "both") else ("movie" if prefer_kind == "movie" else None)
    is_anime_hint = prefer_kind == "anime"

    # Generate lookalike candidate for l/I confusion (e.g. 'hajime no lppo' -> 'hajime no ippo')
    lookalike_i = re.sub(r"\bl([a-z]{2,})\b", r"i\1", raw)
    seed_queries = list(dict.fromkeys(q for q in (raw, lookalike_i) if q and len(q) >= 2))

    jikan_titles, jikan_best = [], ""
    # 1. For anime (or when TMDB fails), check Jikan v4 (handles typos, Romaji & English titles cleanly)
    async with aiohttp.ClientSession() as session:
        if is_anime_hint or force_mt in ("series", None):
            for sq in seed_queries:
                try:
                    async with session.get(
                        f"https://api.jikan.moe/v4/anime?q={quote_plus(sq)}&limit=5&sfw=true",
                        timeout=6,
                    ) as r:
                        if r.status == 200:
                            data = (await r.json()).get("data") or []
                            if data:
                                top = data[0]
                                main_t = (top.get("title") or "").strip()
                                eng_t = (top.get("title_english") or "").strip()
                                syns = [s.strip() for s in (top.get("title_synonyms") or []) if isinstance(s, str)]
                                cand_all = [x for x in [main_t, eng_t] + syns if x and re.search(r"[A-Za-z]", x)]
                                # Accept Jikan hit if fuzzy similarity to user input is strong (handles lppo -> Ippo, lpo -> Ippo)
                                best_r = max(
                                    (difflib.SequenceMatcher(None, normalize_title_key(sq), normalize_title_key(c)).ratio() for c in cand_all),
                                    default=0.0,
                                )
                                if best_r >= 0.72 or is_anime_hint:
                                    jikan_best = main_t or eng_t
                                    jikan_titles.extend(cand_all)
                                    break
                except Exception:
                    pass

    # 2. Gemini fast spell/title correction when user input has typos or TMDB/Jikan didn't match strongly
    corrected_seed = jikan_best or raw
    best_sim_so_far = difflib.SequenceMatcher(None, normalize_title_key(raw), normalize_title_key(corrected_seed)).ratio()
    if GEMINI_KEYS and (not jikan_best or best_sim_so_far < 0.78):
        kind_hint = "anime series" if is_anime_hint else (force_mt or "movie or TV series")
        ai = await ask_gemini_json(
            f'Correct any spelling/typo/l-vs-I mistake in this {kind_hint} title query: "{raw}". '
            f'Do NOT return manga, soundtrack, or making-of titles. '
            f'Return JSON: {{"official_title":"","alt_titles":[],"year":null,"media_type":"movie|series"}}',
            cache_key=f"corr:{normalize_title_key(raw)}:{prefer_kind or 'any'}",
        )
        if isinstance(ai, dict) and ai.get("official_title"):
            ai_clean = _clean_junk_title_suffix(ai["official_title"], raw)
            if ai_clean and not BAD_MEDIA_TITLE_NOISE_RE.search(ai_clean):
                corrected_seed = ai_clean
                for a in (ai.get("alt_titles") or []):
                    if isinstance(a, str) and a.strip():
                        jikan_titles.append(a.strip())
                if not target_year and str(ai.get("year") or "").isdigit():
                    target_year = int(ai["year"])
                if not force_mt and ai.get("media_type") in ("movie", "series"):
                    force_mt = ai["media_type"]

    # 3. Verify against TMDB using the corrected seed (and reject any 'manga' pollution)
    meta = await fetch_meta(corrected_seed, target_year=target_year, force_type=force_mt)
    pub = _clean_junk_title_suffix(meta.get("public_title") or corrected_seed, raw)
    if BAD_MEDIA_TITLE_NOISE_RE.search(pub) and not BAD_MEDIA_TITLE_NOISE_RE.search(raw):
        pub = corrected_seed
        meta = dict(meta)
        meta["public_title"] = pub
        meta["title"] = normalize_title_key(pub)

    # Merge official + Jikan Romaji/English + TMDB alt titles into deduplicated variants
    meta = dict(meta)
    merged_alts = list(dict.fromkeys([t for t in (meta.get("alt_titles") or []) + jikan_titles if t and not BAD_MEDIA_TITLE_NOISE_RE.search(t)]))
    meta["alt_titles"] = merged_alts[:18]
    meta["public_title"] = pub
    meta["title"] = normalize_title_key(pub)

    variants = build_alt_title_variants(pub, raw_query=raw, meta=meta)
    return {
        "official_title": pub,
        "variants": variants,
        "year": target_year or meta.get("year"),
        "media_type": force_mt or ("series" if meta.get("is_series") else "movie"),
        "meta": meta,
        "corrected": normalize_title_key(pub) != normalize_title_key(raw),
    }

def _chcrawl_title_matches(entry_title: str, filt) -> bool:
    """Supports single string OR list of corrected/alt title variants with typo-tolerant fuzzy matching."""
    if not filt:
        return True
    variants = [filt] if isinstance(filt, str) else list(filt)
    norm_vars = [normalize_title_key(v) for v in variants if v]
    norm_vars = [v for v in norm_vars if v and v != "unknown"]
    if not norm_vars:
        return True
    nt = normalize_title_key(entry_title)
    if not nt or nt == "unknown":
        return False
    t_entry = _translit_key(nt)
    for fv in norm_vars:
        if nt == fv:
            return True
        if len(fv) <= 3:
            if fv in nt.split():
                return True
            continue
        if fv in nt or (len(nt) >= 4 and re.search(rf"\b{re.escape(nt)}\b", fv)):
            return True
        if difflib.SequenceMatcher(None, nt, fv).ratio() >= 0.84:
            return True
        tf = _translit_key(fv)
        if tf and t_entry and len(tf) >= 5 and difflib.SequenceMatcher(None, t_entry, tf).ratio() >= 0.88:
            return True
    return False



def _chcrawl_extract_buttons(msg) -> list:
    out = []
    skip_words = (
        "ads", "backup", "request", "how to", "main channel",
        "join our", "contact", "anime starts with", "series starts with",
    )
    index_chans = {c.lower() for v in CHCRAWL_SOURCES.values() for c in v}
    seen_local = set()

    def _add_candidate(raw_txt: str, url: str):
        parsed = _chcrawl_parse_tg_url(url)
        if not parsed:
            dl = _chcrawl_parse_bot_deeplink(url)
            if dl and dl.get("payload"):
                parsed = {
                    "kind": "bot_deeplink",
                    "bot": dl["bot"],
                    "payload": dl["payload"],
                    "url": f"https://t.me/{dl['bot']}?start={dl['payload']}",
                }
            else:
                return
        if parsed["kind"] == "public" and parsed["username"].lower() in index_chans:
            return
        if parsed["kind"] == "private_id" and getattr(msg, "chat_id", None) == parsed["channel_id"]:
            return
        clean_txt = unicodedata.normalize("NFKC", raw_txt or "")
        clean_txt = re.sub(r"^[^\w]+", "", clean_txt).strip()
        if not clean_txt or len(clean_txt) < 2:
            return
        low = clean_txt.lower()
        if any(w in low for w in skip_words) or low.startswith("@"):
            return
        if parsed["url"] not in seen_local:
            seen_local.add(parsed["url"])
            out.append({"title": clean_txt, "url": parsed["url"], "parsed": parsed})

    rm = getattr(msg, "reply_markup", None)
    if rm and getattr(rm, "rows", None):
        for row in rm.rows:
            for btn in getattr(row, "buttons", []):
                url = _chcrawl_btn_url(btn)
                if url:
                    _add_candidate(getattr(btn, "text", "") or "", url)
    elif getattr(msg, "buttons", None):
        for row in msg.buttons:
            for btn in row:
                url = _chcrawl_btn_url(btn)
                if url:
                    _add_candidate(getattr(btn, "text", "") or "", url)

    for lk in extract_message_hyperlinks(msg):
        _add_candidate(lk.get("label", ""), lk.get("url", ""))

    return out



async def _chcrawl_resolve_source(spec: str):
    raw = (spec or "").strip()
    if not raw:
        return None
    if re.fullmatch(r"-?\d+", raw):
        try:
            return await client.get_entity(int(raw))
        except Exception:
            pass
    if " " not in raw and not any(ord(c) > 127 for c in raw):
        try:
            return await client.get_entity(raw.lstrip("@"))
        except Exception:
            pass

    target_exact = raw.lower()
    has_tv_emoji = "📺" in raw
    target_plain = re.sub(r"[^a-z0-9]+", " ", target_exact).strip()

    fallback_ent = None
    async for d in client.iter_dialogs():
        if not (d.is_channel or d.is_group):
            continue
        title = (d.name or "").strip()
        t_low = title.lower()
        uname = (getattr(d.entity, "username", "") or "").lower()
        if uname and uname == target_exact.lstrip("@"):
            return d.entity
        if t_low == target_exact:
            return d.entity
        t_plain = re.sub(r"[^a-z0-9]+", " ", t_low).strip()
        # Prevent "TV Series index 📺" and "Tv Series Index" from colliding
        if t_plain == target_plain and (("📺" in title) == has_tv_emoji):
            return d.entity
        if not fallback_ent and target_plain and target_plain in t_plain and (("📺" in title) == has_tv_emoji):
            fallback_ent = d.entity
    return fallback_ent


async def _chcrawl_collect_catalog(source_kind: str = "all", title_filter: str = "") -> list:
    from telethon.tl.functions.channels import GetFullChannelRequest
    from telethon.tl.types import InputMessagesFilterPinned

    idx_sources = []
    targets = []
    if source_kind in ("all", "both", "tvhome", "series"):
        idx_sources += [("tvhome", ch) for ch in CHCRAWL_SOURCES.get("tvhome_index", [])]
        targets += [("tvhome", ch) for ch in CHCRAWL_SOURCES.get("tvhome", [])]
    if source_kind in ("all", "both", "web", "hislordship"):
        idx_sources += [("web", ch) for ch in CHCRAWL_SOURCES.get("web_index", [])]
        idx_sources += [("web", ch) for ch in CHCRAWL_SOURCES.get("web", [])]
        targets += [("web", ch) for ch in CHCRAWL_SOURCES.get("web", [])]
    if source_kind in ("all", "anime"):
        idx_sources += [("anime", ch) for ch in CHCRAWL_SOURCES.get("anime", [])]
        targets += [("anime", ch) for ch in CHCRAWL_SOURCES.get("anime", [])]


    seen_urls = set()
    items = []
    filt_variants = []
    filt = normalize_title_key(title_filter) if title_filter else ""
    if title_filter and title_filter.strip():
        corr = await resolve_corrected_title(title_filter, prefer_kind="anime" if source_kind == "anime" else "series")
        if corr.get("official_title"):
            if corr.get("corrected"):
                await client.send_message(
                    "me",
                    f"✨ <b>Title Auto-Corrected:</b> <code>{_esc_html(title_filter)}</code> → <code>{_esc_html(corr['official_title'])}</code>",
                    parse_mode="HTML",
                )
            filt = normalize_title_key(corr["official_title"])
            filt_variants = corr.get("variants") or [corr["official_title"], title_filter]
        else:
            filt_variants = [title_filter]
    errors = []
    jumped_kinds = set()

    # 1. Fast A-Z jump across ALL first letters of official + alt titles (e.g. 'Hajime no Ippo' -> H, 'Fighting Spirit' -> F)
    if filt and filt != "unknown" and idx_sources:
        letters_set = set()
        for fv in (filt_variants or [filt]):
            nk_v = normalize_title_key(fv)
            if nk_v and nk_v != "unknown":
                fc = nk_v[0].upper()
                letters_set.add(fc if fc.isalpha() else "0-9")
        for skind, idx_ch in idx_sources:
            try:
                idx_ent = await _chcrawl_resolve_source(idx_ch)
                if not idx_ent:
                    errors.append(f"{idx_ch}: channel not found/joined")
                    continue
                cand_msgs, seen_mids = [], set()
                try:
                    full = await client(GetFullChannelRequest(idx_ent))
                    pmid = getattr(getattr(full, "full_chat", None), "pinned_msg_id", None)
                    if pmid:
                        pm_obj = await client.get_messages(idx_ent, ids=pmid)
                        if pm_obj:
                            cand_msgs.append(pm_obj)
                            seen_mids.add(pm_obj.id)
                except Exception:
                    pass
                async for m in client.iter_messages(idx_ent, filter=InputMessagesFilterPinned(), limit=5):
                    if m.id not in seen_mids:
                        cand_msgs.append(m)
                        seen_mids.add(m.id)
                async for m in client.iter_messages(idx_ent, limit=12):
                    if m.id not in seen_mids:
                        cand_msgs.append(m)
                        seen_mids.add(m.id)

                found_for_kind = 0
                for pm in cand_msgs:
                    nav_pairs = []
                    rm = getattr(pm, "reply_markup", None)
                    if rm and getattr(rm, "rows", None):
                        for row in rm.rows:
                            for btn in getattr(row, "buttons", []):
                                nav_pairs.append((getattr(btn, "text", "") or "", _chcrawl_btn_url(btn)))
                    for lk in extract_message_hyperlinks(pm):
                        nav_pairs.append((lk.get("label", ""), lk.get("url", "")))

                    for raw_lbl, burl in nav_pairs:
                        btxt = unicodedata.normalize("NFKC", raw_lbl)
                        btxt = re.sub(r"[^A-Za-z0-9-]+", "", btxt).strip().upper()
                        if any(btxt == lt or btxt.endswith(f"WITH{lt}") for lt in letters_set) and burl:
                            p = _chcrawl_parse_tg_url(burl)
                            if p and p.get("msg_id"):
                                if p["kind"] == "public":
                                    home_ent = await _chcrawl_resolve_source(p["username"])
                                elif p["kind"] == "private_id":
                                    try:
                                        home_ent = await client.get_entity(p["channel_id"])
                                    except Exception:
                                        home_ent = idx_ent
                                else:
                                    home_ent = None
                                if not home_ent:
                                    continue
                                id_list = list(range(max(1, p["msg_id"] - 2), p["msg_id"] + 45))
                                msgs = await client.get_messages(home_ent, ids=id_list)
                                for m in (msgs or []):
                                    if not m:
                                        continue
                                    for entry in _chcrawl_extract_buttons(m):
                                        if entry["url"] not in seen_urls and _chcrawl_title_matches(entry["title"], filt_variants or filt):
                                            seen_urls.add(entry["url"])
                                            entry["source_kind"] = skind
                                            items.append(entry)
                                            found_for_kind += 1
                if found_for_kind > 0:
                    jumped_kinds.add(skind)
            except Exception as e:
                errors.append(f"{idx_ch}: {e}")

    # 2. Full catalog scan (for "all" downloads or if A-Z jump didn't find the title)
    for skind, ch_uname in targets:
        if filt and skind in jumped_kinds:
            continue
        try:
            ch_ent = await _chcrawl_resolve_source(ch_uname)
            if not ch_ent:
                errors.append(f"{ch_uname}: channel not found/joined")
                continue
            async for msg in client.iter_messages(ch_ent, reverse=True):
                if CHCRAWL_STOP:
                    return items
                for entry in _chcrawl_extract_buttons(msg):
                    if entry["url"] in seen_urls:
                        continue
                    seen_urls.add(entry["url"])
                    if filt and filt != "unknown" and not _chcrawl_title_matches(entry["title"], filt_variants or filt):
                        continue
                    entry["source_kind"] = skind
                    items.append(entry)
        except Exception as e:
            errors.append(f"{ch_uname}: {e}")

    if items and filt:
        items.sort(key=lambda e: (normalize_title_key(e["title"]) != filt, len(e["title"])))
    if not items and errors:
        await client.send_message(
            "me",
            f"⚠️ <b>Channel Read Error:</b>\n<code>{redact_secrets(' | '.join(errors))[:400]}</code>",
            parse_mode="HTML",
        )
    return items


CHCRAWL_ENTITY_CACHE = {}


async def _chcrawl_open_channel_safe(url_or_parsed):
    """Cache-first channel opener with adaptive 1-4 min join pacing and FloodWait/PeerFlood breaker."""
    global GLOBAL_FLOOD_UNTIL, CHCRAWL_ADAPTIVE_MULTIPLIER
    from telethon.errors import PeerFloodError
    from telethon.tl.functions.messages import CheckChatInviteRequest, ImportChatInviteRequest
    from telethon.tl.types import ChatInviteAlready, ChatInvitePeek

    p = url_or_parsed if isinstance(url_or_parsed, dict) else _chcrawl_parse_tg_url(url_or_parsed)
    if not p:
        return None, False, "BAD_URL"

    now = time.time()
    if GLOBAL_FLOOD_UNTIL > now:
        rem = int(GLOBAL_FLOOD_UNTIL - now)
        if rem <= 120:
            await asyncio.sleep(rem + 2)
        else:
            return None, False, f"REAL_FLOOD:{rem}"

    url_norm = p["url"]
    cache_key = url_norm.lower()
    if cache_key in CHCRAWL_ENTITY_CACHE:
        return CHCRAWL_ENTITY_CACHE[cache_key], False, ""

    # 1. Persistent SQLite channel_id cache -> zero invite API calls across restarts
    st = _chcrawl_get_state(url_norm)
    if st["channel_id"]:
        try:
            ent = await client.get_entity(st["channel_id"])
            CHCRAWL_ENTITY_CACHE[cache_key] = ent
            return ent, False, ""
        except Exception:
            pass

    # 2. Public channels (read without joining)
    if p["kind"] == "public":
        try:
            await asyncio.sleep(random.uniform(1.5, 3.0))
            ent = await client.get_entity(p["username"])
            CHCRAWL_ENTITY_CACHE[cache_key] = ent
            _chcrawl_save_cached_cid(url_norm, ent)
            return ent, False, ""
        except PeerFloodError:
            return None, False, "PEER_FLOOD"
        except FloodWaitError as fw:
            GLOBAL_FLOOD_UNTIL = time.time() + fw.seconds + 5
            CHCRAWL_ADAPTIVE_MULTIPLIER = min(2.5, CHCRAWL_ADAPTIVE_MULTIPLIER * 1.5)
            if fw.seconds <= 120:
                await asyncio.sleep(fw.seconds + 3)
                try:
                    ent = await client.get_entity(p["username"])
                    CHCRAWL_ENTITY_CACHE[cache_key] = ent
                    _chcrawl_save_cached_cid(url_norm, ent)
                    return ent, False, ""
                except Exception as e:
                    return None, False, f"PUBLIC_ERR:{e}"
            return None, False, f"REAL_FLOOD:{fw.seconds}"
        except Exception as e:
            return None, False, f"PUBLIC_ERR:{e}"

    if p["kind"] == "private_id":
        try:
            ent = await client.get_entity(p["channel_id"])
            CHCRAWL_ENTITY_CACHE[cache_key] = ent
            return ent, False, ""
        except FloodWaitError as fw:
            GLOBAL_FLOOD_UNTIL = time.time() + fw.seconds + 5
            return None, False, f"REAL_FLOOD:{fw.seconds}"
        except Exception as e:
            return None, False, f"PRIV_ID_ERR:{e}"

    # 3. Private invite links
    if p["kind"] in ("invite", "private_invite"):
        inv_hash = p["hash"]
        chk_title = ""
        try:
            await asyncio.sleep(random.uniform(2.0, 4.0))
            chk = await client(CheckChatInviteRequest(inv_hash))
            chk_title = getattr(chk, "title", "") or ""
            if isinstance(chk, (ChatInviteAlready, ChatInvitePeek)):
                CHCRAWL_ENTITY_CACHE[cache_key] = chk.chat
                _chcrawl_save_cached_cid(url_norm, chk.chat)
                return chk.chat, False, ""
            if getattr(chk, "request_needed", False):
                return None, False, "JOIN_APPROVAL_REQUIRED"
        except PeerFloodError:
            return None, False, "PEER_FLOOD"
        except FloodWaitError as fw:
            GLOBAL_FLOOD_UNTIL = time.time() + fw.seconds + 5
            CHCRAWL_ADAPTIVE_MULTIPLIER = min(2.5, CHCRAWL_ADAPTIVE_MULTIPLIER * 1.5)
            if fw.seconds <= 120:
                await asyncio.sleep(fw.seconds + 3)
            else:
                return None, False, f"REAL_FLOOD:{fw.seconds}"
        except Exception as e:
            if "INVITE_HASH_EXPIRED" in str(e).upper():
                return None, False, "INVITE_EXPIRED"

        if _chcrawl_get_daily_joins() >= CHCRAWL_MAX_PRIVATE_JOINS_PER_DAY:
            return None, False, "DAILY_JOIN_LIMIT"

        hr_cnt, hr_wait = _chcrawl_hourly_joins_info()
        if hr_cnt >= CHCRAWL_MAX_PRIVATE_JOINS_PER_HOUR:
            return None, False, f"HOURLY_COOLDOWN:{hr_wait}"

        # Adaptive 1.25-3.5 min spacing BEFORE the next private join
        if CHCRAWL_LAST_PRIVATE_JOIN_TS > 0:
            base_wait = random.uniform(75.0, 210.0) * CHCRAWL_ADAPTIVE_MULTIPLIER
            elapsed = time.time() - CHCRAWL_LAST_PRIVATE_JOIN_TS
            if elapsed < base_wait:
                await asyncio.sleep(base_wait - elapsed)

        try:
            upd = await client(ImportChatInviteRequest(inv_hash))
            _chcrawl_record_private_join()

            chats = getattr(upd, "chats", None) or []
            ent = chats[0] if chats else None

            # Fix for NO_CHAT_RETURNED when Telegram replies with UpdatesTooLong
            if not ent:
                await asyncio.sleep(2.0)
                try:
                    chk2 = await client(CheckChatInviteRequest(inv_hash))
                    ent = getattr(chk2, "chat", None)
                except Exception:
                    pass
            if not ent and chk_title:
                try:
                    dlgs = await client.get_dialogs(limit=15)
                    for d in dlgs:
                        if d.is_channel and (d.name or "").strip().lower() == chk_title.strip().lower():
                            ent = d.entity
                            break
                except Exception:
                    pass

            if ent:
                CHCRAWL_ENTITY_CACHE[cache_key] = ent
                _chcrawl_save_cached_cid(url_norm, ent)
                return ent, True, ""
            return None, True, "NO_CHAT_RETURNED"
        except PeerFloodError:
            return None, False, "PEER_FLOOD"
        except FloodWaitError as fw:
            GLOBAL_FLOOD_UNTIL = time.time() + fw.seconds + 5
            CHCRAWL_ADAPTIVE_MULTIPLIER = min(2.5, CHCRAWL_ADAPTIVE_MULTIPLIER * 1.5)
            return None, False, f"REAL_FLOOD:{fw.seconds}"
        except Exception as e:
            msg_e = str(e).upper()
            if "INVITE_HASH_EXPIRED" in msg_e:
                return None, False, "INVITE_EXPIRED"
            if "USER_ALREADY_PARTICIPANT" in msg_e:
                try:
                    chk = await client(CheckChatInviteRequest(inv_hash))
                    if getattr(chk, "chat", None):
                        CHCRAWL_ENTITY_CACHE[cache_key] = chk.chat
                        _chcrawl_save_cached_cid(url_norm, chk.chat)
                        return chk.chat, False, ""
                except Exception:
                    pass
            return None, False, f"JOIN_ERR:{e}"

    return None, False, "UNSUPPORTED_URL"







async def _chcrawl_leave_channel_safe(entity):
    from telethon.tl.functions.channels import LeaveChannelRequest

    if not entity:
        return
    try:
        await asyncio.sleep(2.5)
        await client(LeaveChannelRequest(entity))
    except Exception:
        pass

BOT_TUTORIAL_SKIP_RE = re.compile(
    r"(?:tutorial\s+video|click\s+first\s+button|watch\s+an?\s+ads?|how\s+to\s+(?:download|open))",
    re.I,
)
BOT_AD_CONFIRM_RE = re.compile(
    r"(?:i\s+have\s+clicked\s+ads?|clicked\s+ads?|verify|get\s+files?|continue|done)",
    re.I,
)
BOT_AD_URL_RE = re.compile(r"(?:watch\s+ads?|click\s+ads?|open\s+ad|5s|verify)", re.I)
BOT_BURST_FOOTER_RE = re.compile(
    r"(?:files\s+not\s+playing|get\s+our\s+apps|all\s+files\s+sent|join\s+our\s+backup)",
    re.I,
)
BOT_FSUB_TEXT_RE = re.compile(
    r"(?:need\s+to\s+join|must\s+join|please\s+join|kindly\s+(?:please\s+)?join|"
    r"join\s+(?:in\s+)?(?:my|our|the|all)\s+(?:channel|group|backup)|subscribe\s+to\s+use|"
    r"not\s+joined|force\s*sub)",
    re.I,
)
BOT_FSUB_JOIN_BTN_RE = re.compile(
    r"(?:join\s*(?:channel|group|backup|now|here|main|updates?|\d+)|subscribe|channel\s*\d+|backup\s*\d+)",
    re.I,
)
BOT_FSUB_RETRY_BTN_RE = re.compile(
    r"(?:try\s*again|refresh|i\s*(?:have\s*)?joined|check\s*again|reload|retry|get\s*file|continue)",
    re.I,
)
GENERIC_LINK_LABEL_RE = re.compile(
    r"^(?:click\s*here|download(?:\s*here)?|link\s*\d*|here|watch(?:\s*now)?|get\s*files?|open|"
    r"360p|480p|720p|1080p|2160p|4k|x264|x265|hevc|hd|sd)$",
    re.I,
)
FSUB_JOINED_CACHE = set()
CHCRAWL_AUTO_LEAVE_FSUB = False


def _chcrawl_parse_bot_deeplink(raw_url: str):
    if not raw_url:
        return None
    u = re.sub(r"[\u200b-\u200f\u2060\ufeff]+", "", str(raw_url)).strip()
    if u.lower().startswith("tg://resolve"):
        q = parse_qs(urlparse(u).query)
        dom = (q.get("domain") or [""])[0].lstrip("@")
        sp = (q.get("start") or [""])[0]
        if dom and (sp or dom.lower().endswith("bot")):
            return {"bot": dom, "payload": sp, "url": u}
        return None
    if re.search(r"(?:t\.me|telegram\.me|telegram\.dog)/", u, re.I):
        p = urlparse(u if "://" in u else f"https://{u}")
        parts = [seg for seg in p.path.strip("/").split("/") if seg]
        if not parts:
            return None
        bot_u = parts[0].lstrip("@")
        sp = (parse_qs(p.query).get("start") or [""])[0]
        if bot_u and sp:
            return {"bot": bot_u, "payload": sp, "url": u}
    return None


def _chcrawl_extract_bot_buttons(msg) -> list:
    from telethon.tl.types import MessageEntityUrl

    out, seen = [], set()
    exact_skip = {
        "movies", "movie", "anime", "dramas", "drama", "series", "website",
        "backup", "request", "faq", "channel", "join", "home", "index", "help",
        "main channel", "join channel", "how to download", "tutorial", "support",
    }
    bad_substrings = (
        "how to download", "how to open", "tutorial", "backup channel",
        "join our", "main channel", "request group", "contact admin", "dmca",
    )
    se_link_re = re.compile(
        r"\b(?:season\s*0*\d{1,2}|s\s*0*\d{1,2}(?:\s*e\s*0*\d{1,4})?|ep(?:isode)?\.?\s*0*\d{1,4}|e\s*0*\d{1,4})\b",
        re.I,
    )
    movie_hint_re = re.compile(r"\b(?:movie|film|ova|oav|special|recap|prologue)\b", re.I)
    raw_lines = [
        ln.strip()
        for ln in (getattr(msg, "raw_text", "") or getattr(msg, "text", "") or "").splitlines()
        if ln.strip()
    ]

    def _context_for_label(lbl: str) -> str:
        clean_l = re.sub(r"^[^\w\u1200-\u137F]+", "", unicodedata.normalize("NFKC", lbl or "")).strip()
        if clean_l and not GENERIC_LINK_LABEL_RE.fullmatch(clean_l):
            return clean_l
        for ln in raw_lines:
            if lbl and lbl in ln:
                cand = re.sub(r"https?://\S+", " ", ln)
                cand = re.sub(r"^[^\w\u1200-\u137F]+", "", unicodedata.normalize("NFKC", cand)).strip()
                if len(cand) >= 2:
                    return cand
        return clean_l

    def _add_bot_link(raw_lbl: str, url: str):
        if not url:
            return
        dl = _chcrawl_parse_bot_deeplink(url)
        if not dl or not dl.get("payload"):
            return
        txt = _context_for_label(raw_lbl)
        if not txt or len(txt) < 2:
            return
        low = txt.lower().strip()
        if low.startswith("@") or low in exact_skip:
            return
        if any(w in low for w in AD_PROMO_WORDS) or any(w in low for w in bad_substrings):
            return

        key = f"{dl['bot'].lower()}:{dl['payload']}"
        if key in seen:
            return
        seen.add(key)

        sm = re.search(r"\b(?:season|s)\s*0*(\d{1,2})\b", txt, re.I)
        season_num = int(sm.group(1)) if sm else None
        if season_num is not None or se_link_re.search(txt):
            link_kind = "season"
        elif movie_hint_re.search(txt):
            link_kind = "movie"
        else:
            link_kind = "title"

        clean_link_title = re.sub(
            r"\(\s*(?:360|480|720|1080|2160)p?[^)]*\)", "", txt, flags=re.I
        ).strip(" -:|·•")
        out.append({
            "text": txt,
            "title": clean_link_title or txt,
            "bot": dl["bot"],
            "payload": dl["payload"],
            "season_num": season_num,
            "link_kind": link_kind,
        })

    rm = getattr(msg, "reply_markup", None)
    for row in (getattr(rm, "rows", None) or []):
        for btn in getattr(row, "buttons", []):
            _add_bot_link(getattr(btn, "text", "") or "", _chcrawl_btn_url(btn))

    try:
        for ent, ent_text in msg.get_entities_text(MessageEntityTextUrl):
            _add_bot_link(ent_text, getattr(ent, "url", "") or "")
    except Exception:
        for lk in extract_message_hyperlinks(msg):
            _add_bot_link(lk.get("label", ""), lk.get("url", ""))

    try:
        for _, url_text in msg.get_entities_text(MessageEntityUrl):
            _add_bot_link(url_text, url_text)
    except Exception:
        pass

    return out


async def _chcrawl_start_bot_payload(bot_ent, start_payload: str = ""):
    from telethon.tl.functions.messages import StartBotRequest

    payload = (start_payload or "").strip()
    try:
        if payload:
            await client(StartBotRequest(bot=bot_ent, peer=bot_ent, start_param=payload))
            return True
    except FloodWaitError as fw:
        if fw.seconds <= 60:
            await asyncio.sleep(fw.seconds + 2)
            try:
                await client(StartBotRequest(bot=bot_ent, peer=bot_ent, start_param=payload))
                return True
            except Exception:
                pass
    except Exception:
        pass

    try:
        await client.send_message(bot_ent, f"/start {payload}".strip())
        return True
    except Exception as e:
        print(f"⚠️ Failed starting bot: {redact_secrets(e)}")
        return False


async def _chcrawl_join_fsub_target(raw_target: str, joined_entities: list = None) -> str:
    from telethon.tl.functions.messages import CheckChatInviteRequest
    from telethon.tl.types import ChatInviteAlready, ChatInvitePeek

    t = (raw_target or "").strip()
    if not t:
        return "invalid"
    if t.startswith("@"):
        t = f"https://t.me/{t.lstrip('@')}"

    p = _chcrawl_parse_tg_url(t)
    if not p:
        return "invalid"

    cache_key = p["url"].lower()
    if cache_key in FSUB_JOINED_CACHE:
        return "already"

    if p["kind"] == "public":
        uname = p["username"]
        try:
            ent = await client.get_entity(uname)
            if not getattr(ent, "left", True):
                FSUB_JOINED_CACHE.add(cache_key)
                return "already"
            await client(JoinChannelRequest(ent))
            FSUB_JOINED_CACHE.add(cache_key)
            if joined_entities is not None:
                joined_entities.append(ent)
            await asyncio.sleep(random.uniform(1.8, 3.2))
            return "joined"
        except FloodWaitError as fw:
            if fw.seconds <= 90:
                await asyncio.sleep(fw.seconds + 2)
                try:
                    ent = await client.get_entity(uname)
                    await client(JoinChannelRequest(ent))
                    FSUB_JOINED_CACHE.add(cache_key)
                    if joined_entities is not None:
                        joined_entities.append(ent)
                    return "joined"
                except Exception:
                    return "error"
            return f"FLOOD_LONG:{fw.seconds}"
        except Exception as e:
            if "USER_ALREADY_PARTICIPANT" in str(e).upper():
                FSUB_JOINED_CACHE.add(cache_key)
                return "already"
            return "error"

    if p["kind"] in ("invite", "private_invite"):
        inv_hash = p["hash"]
        try:
            chk = await client(CheckChatInviteRequest(inv_hash))
            if isinstance(chk, ChatInviteAlready):
                FSUB_JOINED_CACHE.add(cache_key)
                return "already"
            if isinstance(chk, ChatInvitePeek) and not getattr(chk.chat, "left", True):
                FSUB_JOINED_CACHE.add(cache_key)
                return "already"
        except Exception as e:
            if "INVITE_HASH_EXPIRED" in str(e).upper():
                return "expired"

        if _chcrawl_get_daily_joins() >= CHCRAWL_MAX_PRIVATE_JOINS_PER_DAY:
            return "DAILY_JOIN_LIMIT"

        try:
            upd = await client(ImportChatInviteRequest(inv_hash))
            _chcrawl_inc_daily_joins()
            FSUB_JOINED_CACHE.add(cache_key)
            chats = getattr(upd, "chats", None) or []
            if chats and joined_entities is not None:
                joined_entities.append(chats[0])
            await asyncio.sleep(random.uniform(4.0, 7.5))
            return "joined"
        except FloodWaitError as fw:
            if fw.seconds <= 90:
                await asyncio.sleep(fw.seconds + 2)
                try:
                    upd = await client(ImportChatInviteRequest(inv_hash))
                    _chcrawl_inc_daily_joins()
                    FSUB_JOINED_CACHE.add(cache_key)
                    chats = getattr(upd, "chats", None) or []
                    if chats and joined_entities is not None:
                        joined_entities.append(chats[0])
                    return "joined"
                except Exception:
                    return "error"
            return f"FLOOD_LONG:{fw.seconds}"
        except Exception as e:
            msg_e = str(e).upper()
            if "USER_ALREADY_PARTICIPANT" in msg_e:
                FSUB_JOINED_CACHE.add(cache_key)
                return "already"
            if "INVITE_REQUEST_SENT" in msg_e:
                _chcrawl_inc_daily_joins()
                FSUB_JOINED_CACHE.add(cache_key)
                await asyncio.sleep(3.0)
                return "requested"
            return "error"

    return "unsupported"


async def _chcrawl_handle_force_sub(
    msg, bot_ent, bot_username: str, orig_payload: str, joined_entities: list = None
) -> dict:
    txt = (msg.text or "").strip()
    btns_flat = [b for row in (getattr(msg, "buttons", None) or []) for b in row]
    has_join_btn = any(BOT_FSUB_JOIN_BTN_RE.search(getattr(b, "text", "") or "") for b in btns_flat)
    has_retry_btn = any(BOT_FSUB_RETRY_BTN_RE.search(getattr(b, "text", "") or "") for b in btns_flat)

    if not (BOT_FSUB_TEXT_RE.search(txt) or (has_join_btn and has_retry_btn)):
        return {"is_fsub": False}

    join_targets, retry_btn, retry_url = [], None, ""
    bot_u_low = (bot_username or "").lstrip("@").lower()

    for b in btns_flat:
        bt = (getattr(b, "text", "") or "").strip()
        burl = _chcrawl_btn_url(b)
        if BOT_FSUB_RETRY_BTN_RE.search(bt):
            retry_btn, retry_url = b, burl
            continue
        if burl and _chcrawl_parse_tg_url(burl):
            if BOT_FSUB_JOIN_BTN_RE.search(bt) or not _chcrawl_parse_bot_deeplink(burl):
                if burl not in join_targets:
                    join_targets.append(burl)

    for m_at in re.findall(r"@([A-Za-z][A-Za-z0-9_]{3,})", txt):
        if m_at.lower() != bot_u_low and not m_at.lower().endswith("bot"):
            cand_u = f"https://t.me/{m_at}"
            if cand_u not in join_targets:
                join_targets.append(cand_u)

    joined_now, stop_reason = 0, ""
    for jt in join_targets:
        res = await _chcrawl_join_fsub_target(jt, joined_entities=joined_entities)
        if res in ("joined", "requested"):
            joined_now += 1
        elif res in ("DAILY_JOIN_LIMIT",) or res.startswith("FLOOD_LONG:"):
            stop_reason = res
            break

    if stop_reason:
        return {"is_fsub": True, "stop": stop_reason, "joined": joined_now, "clicked_cb": False}

    await client.send_message(
        "me",
        f"🔐 <b>Force-Sub on @{bot_username}:</b> checked <code>{len(join_targets)}</code> channel(s) "
        f"(<code>+{joined_now}</code> newly joined) → triggering <b>Try Again</b>...",
        parse_mode="HTML",
    )
    await asyncio.sleep(2.5 if joined_now else 1.2)

    clicked_cb = False
    if retry_url:
        dl = _chcrawl_parse_bot_deeplink(retry_url)
        if dl:
            target_ent = bot_ent if dl["bot"].lower() == bot_u_low else await client.get_entity(dl["bot"])
            await _chcrawl_start_bot_payload(target_ent, dl.get("payload") or orig_payload)
        else:
            await _chcrawl_start_bot_payload(bot_ent, orig_payload)
    elif retry_btn is not None:
        try:
            await asyncio.wait_for(retry_btn.click(), timeout=10.0)
            clicked_cb = True
        except Exception:
            await _chcrawl_start_bot_payload(bot_ent, orig_payload)
    else:
        await _chcrawl_start_bot_payload(bot_ent, orig_payload)

    return {"is_fsub": True, "stop": "", "joined": joined_now, "clicked_cb": clicked_cb}


async def _chcrawl_visit_ad_url(ad_url: str, wait_sec: float = 7.5, use_playwright: bool = True) -> dict:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    if use_playwright:
        try:
            from playwright.async_api import async_playwright
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
                ctx = await browser.new_context(user_agent=headers["User-Agent"])
                page = await ctx.new_page()
                try:
                    await page.goto(ad_url, wait_until="networkidle", timeout=20000)
                except Exception:
                    try:
                        await page.goto(ad_url, wait_until="domcontentloaded", timeout=15000)
                    except Exception:
                        pass
                await asyncio.sleep(wait_sec)
                await browser.close()
            return {"ok": True, "mode": "playwright"}
        except Exception as e:
            print(f"⚠️ Playwright ad visit fallback to HTTP: {redact_secrets(e)}")

    try:
        jar = aiohttp.CookieJar()
        async with aiohttp.ClientSession(headers=headers, cookie_jar=jar) as session:
            async with session.get(ad_url, allow_redirects=True, timeout=15) as resp:
                body = await resp.text()
            m_ref = re.search(r'http-equiv=["\']refresh["\'][^>]*url=([^"\'>\s]+)', body or "", re.I)
            if m_ref:
                next_u = m_ref.group(1).strip()
                if next_u.startswith("http"):
                    await asyncio.sleep(2.0)
                    async with session.get(next_u, allow_redirects=True, timeout=15) as r2:
                        await r2.text()
        await asyncio.sleep(wait_sec)
        return {"ok": True, "mode": "http"}
    except Exception as e:
        print(f"⚠️ HTTP ad visit failed: {redact_secrets(e)}")
        return {"ok": False, "mode": "error"}


def _chcrawl_find_ad_buttons(msg):
    if not msg or not getattr(msg, "buttons", None):
        return None, None
    ad_url, confirm_btn = None, None
    for row in msg.buttons:
        for b in row:
            bt = (getattr(b, "text", "") or "").strip()
            burl = _chcrawl_btn_url(b)
            if burl and not burl.lower().startswith(("https://t.me/", "http://t.me/", "tg://")):
                if BOT_AD_URL_RE.search(bt) or "watch an ad" in (msg.text or "").lower():
                    ad_url = burl
            elif not burl and BOT_AD_CONFIRM_RE.search(bt):
                confirm_btn = b
    return ad_url, confirm_btn


async def _chcrawl_ingest_single_media(
    m, meta: dict, pub_title: str, dest_ch: int,
    cur_season: str = "S01", season_filter=None, ep_filter=None,
    force_movie: bool = False,
    parent_series_title: str = "",
    parent_series_meta: dict = None,
) -> tuple:
    raw_txt = (m.text or "").strip()
    if BOT_TUTORIAL_SKIP_RE.search(raw_txt):
        return "skipped", ""

    sz = (m.file.size if m.file else 0) or 0
    raw_fn = (m.file.name if m.file else "") or ""
    mime = (m.file.mime_type if m.file else "") or ""
    if mime.startswith(("image/", "audio/")) or raw_fn.lower().endswith(
        (".srt", ".sub", ".ass", ".txt", ".jpg", ".jpeg", ".png", ".webp", ".zip", ".rar", ".pdf")
    ):
        return "skipped", ""
    if sz < MIN_VIDEO_SIZE_BYTES:
        return "skipped", ""

    dur_sec = int(getattr(m.file, "duration", 0) or 0) if m.file else 0
    rfn = extract_real_filename(raw_fn, raw_txt)
    comb = f"{rfn}\n{raw_txt}"

    # Advanced match against main series (even if file has a different title or arrived under a movie link!)
    main_series_ref = parent_series_title or pub_title
    main_series_m = parent_series_meta or meta
    adv_ep = await match_episode_against_main_series(
        main_series_title=main_series_ref,
        raw_fn=raw_fn or rfn,
        raw_caption=raw_txt,
        cur_season=cur_season if (cur_season and cur_season != "MOVIE") else "S01",
        meta=main_series_m,
        duration_seconds=dur_sec,
        force_movie=force_movie,
        is_anime_hint=(detect_category(main_series_ref, "", main_series_m) == "anime"),
    )

    if adv_ep.get("matched"):
        ep_tag = adv_ep["ep_tag"]
        pub_title = adv_ep["pub_title"]
        meta = adv_ep["meta"]
        if force_movie:
            # Re-route to series/anime channel if a movie-labeled link actually delivered series episodes
            s_cat = "anime" if adv_ep.get("is_anime") else "series"
            dest_ch = await get_or_create_genre_channel(s_cat)
    else:
        ident = await extract_verified_media_identity(
            raw_filename=raw_fn or rfn,
            raw_caption=raw_txt,
            file_size_bytes=sz,
            duration_seconds=dur_sec,
            hint_media_type="movie" if force_movie else "series",
            hint_season=cur_season,
        )
        ep_tag = "MOVIE" if force_movie else ident["ep_tag"]
        if force_movie and ident.get("meta"):
            meta = ident["meta"]
            pub_title = ident["official_title"]

    if season_filter or ep_filter:
        sm_f = re.match(r"^S(\d{2})E(\d{2,4})$", ep_tag or "")
        if not sm_f:
            return "skipped", ""
        if season_filter and int(sm_f.group(1)) not in season_filter:
            return "skipped", ""
        if ep_filter and int(sm_f.group(2)) not in ep_filter:
            return "skipped", ""

    rt = extract_resolution_tag(comb, "")
    if not rt and m.file and getattr(m.file, "height", None):
        vh = int(m.file.height)
        rt = "2160P" if vh >= 2000 else ("1080P" if vh >= 1000 else ("720P" if vh >= 680 else ("480P" if vh >= 440 else "360P")))
        raw_txt = f"{raw_txt} {rt.lower()}".strip()
    rt = rt or "STD"
    if not _is_allowed_resolution(rt) or not _is_allowed_codec(comb):
        return "skipped", ""

    at = extract_audio_tier(comb)
    b_key, _, _ = canonical_quality_bucket(extract_movie_variant_key(comb, rt, at), rt)
    vk = b_key if b_key != "STANDARD" else rt
    f_uid = str(getattr(getattr(m, "document", None), "id", "") or "")

    if await exists_live_in_storage(pub_title, ep_tag, vk, file_unique_id=f_uid, file_size=sz):
        return "skipped", ""

    if ep_tag and ep_tag != "MOVIE":
        is_an_m = detect_category(pub_title, "", meta) == "anime"
        await resolve_episode_title(pub_title, ep_tag, meta=meta, is_anime_hint=is_an_m)
        await resolve_legit_arc_for_episode(pub_title, ep_tag, meta=meta, is_anime_hint=is_an_m)
    final_cap = build_final_caption(raw_fn or rfn, raw_txt, meta, sz, ep_tag, duration_seconds=dur_sec)
    try:
        sent = await publish_file_with_green_buttons(
            dest_ch, m.media, final_cap, is_series=(ep_tag != "MOVIE")
        )
    except ChatForwardsRestrictedError:
        return "PROTECTED", ""
    except FloodWaitError as fw:
        if fw.seconds <= 1800:
            await asyncio.sleep(fw.seconds + 15)
            try:
                sent = await publish_file_with_green_buttons(
                    dest_ch, m.media, final_cap, is_series=(ep_tag != "MOVIE")
                )
            except Exception:
                return "RETRY_LATER", ""
        else:
            return f"FLOOD_LONG:{fw.seconds}", ""
    except Exception as e:
        print(f"⚠️ chcrawl ingest error ({pub_title} msg {m.id}): {redact_secrets(e)}")
        return "error", ""

    if sent:
        pk = normalize_title_key(pub_title)
        record_indexed_file(dest_ch, sent.id, pk, ep_tag, rt, vk, at, rfn)
        conn = sqlite3.connect("storage_index.db")
        _flush_mirror_and_index(conn, [(
            dest_ch, sent.id, f_uid or str(sent.id), sz,
            "video" if m.video else "document", rfn, raw_txt[:1500],
            pk, ep_tag, rt, vk, at, int(time.time())
        )])
        conn.close()
        return "copied", (ep_tag if ep_tag != "MOVIE" else "")
    return "error", ""


async def _chcrawl_collect_from_store_bot(
    bot_username: str,
    start_payload: str,
    meta: dict,
    pub_title: str,
    dest_ch: int,
    default_season: str = "S01",
    season_filter=None,
    ep_filter=None,
    depth: int = 0,
    force_movie: bool = False,
    joined_fsub_entities: list = None,
    parent_series_title: str = "",
    parent_series_meta: dict = None,
) -> dict:
    if depth > 2:
        return {"copied": 0, "skipped": 0, "last_ep": "", "stop": ""}

    try:
        bot_ent = await client.get_entity(bot_username)
    except Exception as e:
        print(f"⚠️ Cannot resolve store bot @{bot_username}: {redact_secrets(e)}")
        return {"copied": 0, "skipped": 0, "last_ep": "", "stop": ""}

    last_msgs = await client.get_messages(bot_ent, limit=1)
    min_id = last_msgs[0].id if last_msgs else 0

    await _chcrawl_start_bot_payload(bot_ent, start_payload)

    copied, skipped, last_ep, stop_reason = 0, 0, "", ""
    seen_ids, ad_attempts, fsub_attempts = set(), {}, {}
    fsub_total_cycles = 0
    nested_triggered = set()
    edited_watch_ids = set()
    last_activity = time.time()
    saw_footer_at = 0.0
    max_end = time.time() + 210.0

    while time.time() < max_end:
        if CHCRAWL_STOP or (REFILL_RUNNING and REFILL_STOP):
            stop_reason = "STOPPED"
            break

        await asyncio.sleep(1.8)
        new_msgs = []
        async for m in client.iter_messages(bot_ent, min_id=min_id, reverse=True):
            if m.out:
                continue
            if m.id not in seen_ids:
                seen_ids.add(m.id)
                new_msgs.append(m)
            min_id = max(min_id, m.id)

        if not new_msgs and edited_watch_ids:
            try:
                refreshed = await client.get_messages(bot_ent, ids=list(edited_watch_ids))
                for rm_msg in (refreshed or []):
                    if rm_msg and not BOT_FSUB_TEXT_RE.search(rm_msg.text or ""):
                        new_msgs.append(rm_msg)
                        edited_watch_ids.discard(rm_msg.id)
            except Exception:
                pass

        if new_msgs:
            last_activity = time.time()

        for m in new_msgs:
            txt = (m.text or "").strip()

            if fsub_total_cycles < 3 and fsub_attempts.get(m.id, 0) < 2:
                fsub_res = await _chcrawl_handle_force_sub(
                    m, bot_ent, bot_username, start_payload, joined_entities=joined_fsub_entities
                )
                if fsub_res.get("is_fsub"):
                    fsub_attempts[m.id] = fsub_attempts.get(m.id, 0) + 1
                    fsub_total_cycles += 1
                    last_activity = time.time()
                    if fsub_res.get("clicked_cb"):
                        edited_watch_ids.add(m.id)
                    if fsub_res.get("stop"):
                        stop_reason = fsub_res["stop"]
                        break
                    continue

            ad_url, confirm_btn = _chcrawl_find_ad_buttons(m)
            if ad_url and confirm_btn:
                attempts = ad_attempts.get(m.id, 0)
                if attempts < 2:
                    ad_attempts[m.id] = attempts + 1
                    await client.send_message(
                        "me",
                        f"⏳ <b>5s Ad Gate on @{bot_username}:</b> opening ad &amp; waiting 7.5s...",
                        parse_mode="HTML",
                    )
                    visit = await _chcrawl_visit_ad_url(ad_url, wait_sec=7.5, use_playwright=True)
                    try:
                        cb_res = await asyncio.wait_for(confirm_btn.click(), timeout=10.0)
                        cb_msg = (getattr(cb_res, "message", "") or "").strip()
                        edited_watch_ids.add(m.id)
                        last_activity = time.time()
                        if cb_msg:
                            await client.send_message(
                                "me",
                                f"ℹ️ <b>@{bot_username} Ad Check ({visit['mode']}):</b> <code>{cb_msg[:180]}</code>",
                                parse_mode="HTML",
                            )
                    except Exception as e:
                        print(f"⚠️ Ad confirm click error: {redact_secrets(e)}")
                continue

            if "choose options" in txt.lower() and getattr(m, "buttons", None):
                for row in m.buttons:
                    for b in row:
                        bt = (getattr(b, "text", "") or "").strip()
                        burl = _chcrawl_btn_url(b)
                        qd = parse_quality_descriptor(bt)
                        if not qd:
                            continue
                        if not _is_allowed_resolution(qd.get("resolution", "")) or not _is_allowed_codec(bt):
                            continue
                        sub_dl = _chcrawl_parse_bot_deeplink(burl) if burl else None
                        if sub_dl and sub_dl["payload"] not in nested_triggered:
                            nested_triggered.add(sub_dl["payload"])
                            sub_r = await _chcrawl_collect_from_store_bot(
                                sub_dl["bot"], sub_dl["payload"], meta, pub_title, dest_ch,
                                default_season=default_season, season_filter=season_filter,
                                ep_filter=ep_filter, depth=depth + 1,
                                force_movie=force_movie, joined_fsub_entities=joined_fsub_entities,
                            )
                            copied += sub_r["copied"]
                            skipped += sub_r["skipped"]
                            if sub_r["last_ep"]:
                                last_ep = sub_r["last_ep"]
                            if sub_r["stop"]:
                                stop_reason = sub_r["stop"]
                                break
                        elif not burl:
                            try:
                                await asyncio.wait_for(b.click(), timeout=7.0)
                                last_activity = time.time()
                            except Exception:
                                pass
                if nested_triggered:
                    return {"copied": copied, "skipped": skipped, "last_ep": last_ep, "stop": stop_reason}
                continue

            if not (m.video or m.document) and (getattr(m, "entities", None) or getattr(m, "reply_markup", None)):
                nested_links = _chcrawl_extract_bot_buttons(m)
                if nested_links:
                    followed_any = False
                    for lk in nested_links:
                        if CHCRAWL_STOP or (REFILL_RUNNING and REFILL_STOP):
                            stop_reason = "STOPPED"
                            break
                        if lk["bot"].lower() == bot_username.lower() and lk["payload"] == start_payload:
                            continue
                        s_num = lk.get("season_num")
                        if season_filter and s_num is not None and s_num not in season_filter:
                            continue
                        qd = parse_quality_descriptor(lk["text"])
                        if qd and (
                            not _is_allowed_resolution(qd.get("resolution", ""))
                            or not _is_allowed_codec(lk["text"])
                        ):
                            continue
                        lkey = f"{lk['bot'].lower()}:{lk['payload']}"
                        if lkey in nested_triggered:
                            continue
                        nested_triggered.add(lkey)
                        followed_any = True
                        sub_r = await _chcrawl_collect_from_store_bot(
                            lk["bot"],
                            lk["payload"],
                            meta,
                            pub_title,
                            dest_ch,
                            default_season=f"S{s_num:02d}" if s_num else default_season,
                            season_filter=season_filter,
                            ep_filter=ep_filter,
                            depth=depth + 1,
                            force_movie=(lk.get("link_kind") == "movie") or force_movie,
                            joined_fsub_entities=joined_fsub_entities,
                        )
                        copied += sub_r["copied"]
                        skipped += sub_r["skipped"]
                        if sub_r["last_ep"]:
                            last_ep = sub_r["last_ep"]
                        if sub_r["stop"]:
                            stop_reason = sub_r["stop"]
                            break
                        await asyncio.sleep(random.uniform(2.0, 3.5))
                    if followed_any:
                        return {
                            "copied": copied,
                            "skipped": skipped,
                            "last_ep": last_ep,
                            "stop": stop_reason,
                        }

            if m.video or m.document:
                st, ep_t = await _chcrawl_ingest_single_media(
                    m, meta, pub_title, dest_ch,
                    cur_season=default_season, season_filter=season_filter,
                    ep_filter=ep_filter, force_movie=force_movie,
                    parent_series_title=parent_series_title,
                    parent_series_meta=parent_series_meta,
                )
                if st == "copied":
                    copied += 1
                    if ep_t:
                        last_ep = ep_t
                    await asyncio.sleep(random.uniform(*CHCRAWL_FILE_DELAY_RANGE))
                elif st == "skipped":
                    skipped += 1
                elif st.startswith("FLOOD_LONG:") or st == "PROTECTED":
                    stop_reason = st
                    break
                continue

            if BOT_BURST_FOOTER_RE.search(txt):
                saw_footer_at = time.time()

        if stop_reason:
            break

        idle_for = time.time() - last_activity
        if saw_footer_at and (time.time() - saw_footer_at) >= 4.0 and idle_for >= 4.0:
            break
        if (copied + skipped > 0 and idle_for >= 12.0) or (copied + skipped == 0 and idle_for >= 20.0):
            break

    return {"copied": copied, "skipped": skipped, "last_ep": last_ep, "stop": stop_reason}


async def _chcrawl_crawl_single_show(
    entry: dict,
    force_recheck: bool = False,
    target_seasons: list = None,
    target_eps: set = None
) -> dict:
    url = entry["url"]
    title = entry["title"]
    skind = entry.get("source_kind", "series")
    season_filter = {int(s) for s in (target_seasons or []) if str(s).isdigit()} or None
    ep_filter = {int(e) for e in (target_eps or []) if str(e).isdigit()} or None
    is_partial_filter = bool(season_filter or ep_filter)

    st = _chcrawl_get_state(url)
    if not force_recheck and not is_partial_filter and st["status"] in ("done", "expired", "protected"):
        return {"status": "skipped_done", "title": title, "copied": 0, "skipped": 0}

    last_msg_id = 0 if (force_recheck or is_partial_filter) else st["last_msg_id"]
    total_copied = st["copied_count"]

    if entry.get("parsed", {}).get("kind") == "bot_deeplink":
        p_dl = entry["parsed"]
        meta = await fetch_meta(title, extract_year_from_text(title), force_type="series")
        pub_title = meta.get("public_title") or title
        if score_title_match_any(title, build_alt_title_variants(pub_title, meta=meta), expected_media_type="series") < 60.0:
            meta = dict(meta)
            meta["public_title"] = title
            meta["title"] = normalize_title_key(title)
            pub_title = title
        meta["is_series"] = True

        cat = "anime" if skind == "anime" else detect_category(pub_title, "", meta)
        if cat not in ("series", "anime"):
            cat = "series"
        dest_ch = await get_or_create_genre_channel(cat)

        joined_fsub_dl = []
        try:
            bot_res = await _chcrawl_collect_from_store_bot(
                bot_username=p_dl["bot"],
                start_payload=p_dl["payload"],
                meta=meta,
                pub_title=pub_title,
                dest_ch=dest_ch,
                default_season="S01",
                season_filter=season_filter,
                ep_filter=ep_filter,
                depth=0,
                force_movie=False,
                joined_fsub_entities=joined_fsub_dl,
            )
        finally:
            if CHCRAWL_AUTO_LEAVE_FSUB and joined_fsub_dl:
                for fe in joined_fsub_dl:
                    try:
                        await asyncio.shield(_chcrawl_leave_channel_safe(fe))
                    except Exception:
                        pass

        copied_now = int(bot_res.get("copied", 0))
        skipped_now = int(bot_res.get("skipped", 0))
        last_ep_tag = bot_res.get("last_ep", "")
        stop_reason = bot_res.get("stop", "")

        if last_ep_tag and re.match(r"^S\d{2}E\d{2,4}$", last_ep_tag):
            await update_series_index_card({**meta, "is_series": True}, last_ep_tag, alias_titles=[title], upgrade_to_landscape=True)

        total_copied += copied_now
        if stop_reason or is_partial_filter:
            _chcrawl_save_state(url, skind, pub_title, "in_progress", 0, total_copied)
        else:
            _chcrawl_save_state(url, skind, pub_title, "done", 1, total_copied)
        return {"status": stop_reason or "done", "title": pub_title, "copied": copied_now, "skipped": skipped_now}

    entity, joined_now, err = await _chcrawl_open_channel_safe(entry["parsed"])
    if err or not entity:
        if err == "INVITE_EXPIRED":
            _chcrawl_save_state(url, skind, title, "expired", last_msg_id, total_copied)
        return {"status": err or "OPEN_FAILED", "title": title, "copied": 0, "skipped": 0}
    mode_lbl = "🔐 Joined private (will auto-leave)" if joined_now else "🔓 Public (no join)"
    await client.send_message(
        "me",
        f"📂 <b>Crawling:</b> {title} [{skind.upper()}]\n• {mode_lbl}",
        parse_mode="HTML",
    )
    meta = await fetch_meta(title, extract_year_from_text(title), force_type="series")
    pub_title = meta.get("public_title") or title
    if score_title_match_any(title, build_alt_title_variants(pub_title, meta=meta), expected_media_type="series") < 60.0:
        meta = dict(meta)
        meta["public_title"] = title
        meta["title"] = normalize_title_key(title)
        pub_title = title
    meta["is_series"] = True

    cat = "anime" if skind == "anime" else detect_category(pub_title, "", meta)
    if cat not in ("series", "anime"):
        cat = "series"
    dest_ch = await get_or_create_genre_channel(cat)

    copied_now, skipped_now, last_ep_tag, stop_reason = 0, 0, "", ""
    touched_cards = {}

    direct_files_seen, direct_seasons_seen = 0, set()
    cur_season = "S01"
    bot_buttons = []
    joined_fsub_entities = []
    try:
        async for m in client.iter_messages(entity, reverse=True, min_id=last_msg_id):
            if CHCRAWL_STOP or (REFILL_RUNNING and REFILL_STOP):
                stop_reason = "STOPPED"
                break
            if getattr(m, "reply_markup", None) or getattr(m, "entities", None):
                bot_buttons.extend(_chcrawl_extract_bot_buttons(m))
            raw_txt = (m.text or "").strip()
            if not (m.video or m.document):
                if raw_txt and len(raw_txt) <= 45:
                    sm_hdr = re.search(r"\b(?:season\s*|s\s*)0*(\d{1,2})\b", raw_txt, re.I)
                    if sm_hdr:
                        cur_season = f"S{int(sm_hdr.group(1)):02d}"
                last_msg_id = max(last_msg_id, m.id)
                continue

            sz = (m.file.size if m.file else 0) or 0
            raw_fn = (m.file.name if m.file else "") or ""
            mime = (m.file.mime_type if m.file else "") or ""
            if mime.startswith(("image/", "audio/")) or raw_fn.lower().endswith(
                (".srt", ".sub", ".ass", ".txt", ".jpg", ".jpeg", ".png", ".webp", ".zip", ".rar", ".pdf")
            ):
                last_msg_id = max(last_msg_id, m.id)
                continue
            if sz < MIN_VIDEO_SIZE_BYTES:
                last_msg_id = max(last_msg_id, m.id)
                continue

            dur_sec_ch = int(getattr(m.file, "duration", 0) or 0) if m.file else 0
            rfn = extract_real_filename(raw_fn, raw_txt)
            comb = f"{rfn}\n{raw_txt}"
            adv_ch = await match_episode_against_main_series(
                main_series_title=pub_title,
                raw_fn=raw_fn or rfn,
                raw_caption=raw_txt,
                cur_season=cur_season,
                meta=meta,
                duration_seconds=dur_sec_ch,
                force_movie=False,
                is_anime_hint=(cat == "anime" or skind == "anime"),
            )
            file_pub_title, file_meta, file_dest_ch = pub_title, meta, dest_ch
            if adv_ch.get("matched"):
                ep_tag = adv_ch["ep_tag"]
                file_pub_title = adv_ch.get("pub_title") or pub_title
                file_meta = adv_ch.get("meta") or meta
                if normalize_title_key(file_pub_title) != normalize_title_key(pub_title):
                    file_cat = "anime" if adv_ch.get("is_anime") else "series"
                    file_dest_ch = await get_or_create_genre_channel(file_cat)
            else:
                ep_tag = extract_season_ep_tag(comb, cur_season)
            if ep_tag == "MOVIE":
                    m_dot = re.search(r"(?<![A-Za-z0-9])S0*(\d{1,2})[\s._-]*E0*(\d{1,4})(?![A-Za-z0-9])", comb, re.I)
                    if m_dot:
                        ep_tag = f"S{int(m_dot.group(1)):02d}E{int(m_dot.group(2)):02d}"
                    else:
                        lep = detect_loose_episode_num(comb, allow_unpadded=True)
                        if lep is not None:
                            ep_tag = f"{cur_season}E{lep:02d}"


            if is_partial_filter:
                sm_f = re.match(r"^S(\d{2})E(\d{2,4})$", ep_tag or "")
                if not sm_f:
                    last_msg_id = max(last_msg_id, m.id)
                    continue
                if season_filter and int(sm_f.group(1)) not in season_filter:
                    last_msg_id = max(last_msg_id, m.id)
                    continue
                if ep_filter and int(sm_f.group(2)) not in ep_filter:
                    last_msg_id = max(last_msg_id, m.id)
                    continue

            rt = extract_resolution_tag(comb, "") or "STD"
            if rt and rt.upper() not in ("UNKNOWN", "HD", "STANDARD", "STD") and not _is_allowed_resolution(rt):
                skipped_now += 1
                last_msg_id = max(last_msg_id, m.id)
                continue

            at = extract_audio_tier(comb)
            b_key, _, _ = canonical_quality_bucket(extract_movie_variant_key(comb, rt, at), rt)
            vk = b_key if b_key != "STANDARD" else rt
            f_uid = str(getattr(getattr(m, "document", None), "id", "") or "")

            direct_files_seen += 1
            sm_seen = re.match(r"^S(\d{2})E\d{2,4}$", ep_tag or "")
            if sm_seen:
                direct_seasons_seen.add(int(sm_seen.group(1)))

          
            if await exists_live_in_storage(file_pub_title, ep_tag, vk, file_unique_id=f_uid, file_size=sz):
                skipped_now += 1
                last_msg_id = max(last_msg_id, m.id)
                continue

            if ep_tag and ep_tag != "MOVIE":
                an_flag = (detect_category(file_pub_title, "", file_meta) == "anime" or (file_pub_title == pub_title and skind == "anime"))
                await resolve_episode_title(file_pub_title, ep_tag, meta=file_meta, is_anime_hint=an_flag)
                await resolve_legit_arc_for_episode(file_pub_title, ep_tag, meta=file_meta, is_anime_hint=an_flag)
            dur_sec = int(getattr(m.file, "duration", 0) or 0) if m.file else 0
            final_cap = build_final_caption(raw_fn or rfn, raw_txt, file_meta, sz, ep_tag, duration_seconds=dur_sec)
            sent = None
            try:
                sent = await publish_file_with_green_buttons(
                    file_dest_ch, m.media, final_cap, is_series=(ep_tag != "MOVIE")
                )
            except ChatForwardsRestrictedError:
                stop_reason = "PROTECTED"
                break
            except FloodWaitError as fw:
                if fw.seconds <= 1800:
                    await asyncio.sleep(fw.seconds + 15)
                    try:
                        sent = await publish_file_with_green_buttons(
                            file_dest_ch, m.media, final_cap, is_series=(ep_tag != "MOVIE")
                        )
                    except Exception:
                        stop_reason = "RETRY_LATER"
                        break
                else:
                    stop_reason = f"FLOOD_LONG:{fw.seconds}"
                    break
            except Exception as e:
                print(f"⚠️ chcrawl copy error ({file_pub_title} msg {m.id}): {redact_secrets(e)}")
                if copied_now == 0 and skipped_now == 0:
                    await client.send_message(
                        "me",
                        f"⚠️ <b>Copy error in {file_pub_title} (msg {m.id}):</b> <code>{redact_secrets(e)[:200]}</code>",
                        parse_mode="HTML",
                    )
                last_msg_id = max(last_msg_id, m.id)
                continue

            if sent:
                pk = normalize_title_key(file_pub_title)
                record_indexed_file(file_dest_ch, sent.id, pk, ep_tag, rt, vk, at, rfn)
                conn = sqlite3.connect("storage_index.db")
                _flush_mirror_and_index(conn, [(
                    file_dest_ch, sent.id, f_uid or str(sent.id), sz,
                    "video" if m.video else "document", rfn, raw_txt[:1500],
                    pk, ep_tag, rt, vk, at, int(time.time())
                )])
                conn.close()
                copied_now += 1
                total_copied += 1
                if ep_tag != "MOVIE":
                    last_ep_tag = ep_tag
                    touched_cards[make_slug_key(pk)] = (file_meta, ep_tag, [title, file_pub_title])
                last_msg_id = max(last_msg_id, m.id)
                if not is_partial_filter and copied_now % 5 == 0:
                    _chcrawl_save_state(url, skind, pub_title, "in_progress", last_msg_id, total_copied)
                if copied_now % 25 == 0:
                    await asyncio.sleep(20.0)
                else:
                    await asyncio.sleep(random.uniform(*CHCRAWL_FILE_DELAY_RANGE))

        if direct_files_seen > 0 and bot_buttons:
            # Files first: only fall back to bot links for seasons/movies NOT already in channel files
            bot_buttons = [
                b for b in bot_buttons
                if (b.get("link_kind") == "movie")
                or (b.get("season_num") is not None and b["season_num"] not in direct_seasons_seen)
            ]

        if bot_buttons and not stop_reason:
            seen_btn_keys = set()
            await client.send_message(
                "me",
                f"🔗 <b>Found <code>{len(bot_buttons)}</code> Bot Link(s) in {pub_title}:</b> "
                + ", ".join(f"<code>{b['title'][:28]}</code>" for b in bot_buttons[:8]),
                parse_mode="HTML",
            )
            for btn_info in bot_buttons:
                if CHCRAWL_STOP or (REFILL_RUNNING and REFILL_STOP):
                    stop_reason = "STOPPED"
                    break

                link_kind = btn_info.get("link_kind", "season")
                s_num = btn_info.get("season_num")
                if season_filter:
                    if link_kind == "movie":
                        continue
                    if s_num is not None and s_num not in season_filter:
                        continue

                b_key = f"{btn_info['bot'].lower()}:{btn_info['payload']}"
                if b_key in seen_btn_keys:
                    continue
                seen_btn_keys.add(b_key)

                qd_btn = parse_quality_descriptor(btn_info["text"])
                if qd_btn:
                    if not _is_allowed_resolution(qd_btn.get("resolution", "")) or not _is_allowed_codec(btn_info["text"]):
                        continue

                if link_kind == "movie":
                    m_title = btn_info.get("title") or btn_info["text"]
                    m_meta = await fetch_meta(m_title, extract_year_from_text(m_title), force_type="movie")
                    m_pub = m_meta.get("public_title") or m_title
                    m_cat = detect_category(m_pub, "", {**m_meta, "is_series": False})
                    m_dest = await get_or_create_genre_channel(m_cat)
                    bot_res = await _chcrawl_collect_from_store_bot(
                        btn_info["bot"], btn_info["payload"],
                        m_meta, m_pub, m_dest,
                        default_season="MOVIE",
                        force_movie=True,
                        joined_fsub_entities=joined_fsub_entities,
                        parent_series_title=pub_title,
                        parent_series_meta=meta,
                    )
                else:
                    def_s = f"S{s_num:02d}" if s_num else "S01"
                    bot_res = await _chcrawl_collect_from_store_bot(
                        btn_info["bot"], btn_info["payload"],
                        meta, pub_title, dest_ch,
                        default_season=def_s,
                        season_filter=season_filter,
                        ep_filter=ep_filter,
                        force_movie=False,
                        joined_fsub_entities=joined_fsub_entities,
                    )

                copied_now += bot_res["copied"]
                total_copied += bot_res["copied"]
                skipped_now += bot_res["skipped"]
                if bot_res["last_ep"]:
                    last_ep_tag = bot_res["last_ep"]
                if bot_res["stop"]:
                    stop_reason = bot_res["stop"]
                    break
                await asyncio.sleep(random.uniform(2.5, 4.5))

        if touched_cards:
            for tc_meta, tc_ep, tc_aliases in touched_cards.values():
                if tc_ep and re.match(r"^S\d{2}E\d{2,4}$", tc_ep):
                    await update_series_index_card({**tc_meta, "is_series": True}, tc_ep, alias_titles=tc_aliases, upgrade_to_landscape=True)
        elif last_ep_tag and re.match(r"^S\d{2}E\d{2,4}$", last_ep_tag):
            await update_series_index_card({**meta, "is_series": True}, last_ep_tag, alias_titles=[title], upgrade_to_landscape=True)

        if stop_reason == "PROTECTED":
            _chcrawl_save_state(url, skind, pub_title, "protected", last_msg_id, total_copied)
        elif stop_reason or is_partial_filter:
            _chcrawl_save_state(url, skind, pub_title, "in_progress", 0 if is_partial_filter else last_msg_id, total_copied)
        else:
            _chcrawl_save_state(url, skind, pub_title, "done", last_msg_id, total_copied)

        return {"status": stop_reason or "done", "title": pub_title, "copied": copied_now, "skipped": skipped_now}
    finally:
        if CHCRAWL_AUTO_LEAVE_SHOW and joined_now and entity:
            try:
                await asyncio.shield(_chcrawl_leave_channel_safe(entity))
            except Exception:
                pass
        if CHCRAWL_AUTO_LEAVE_FSUB and joined_fsub_entities:
            for fsub_ent in joined_fsub_entities:
                try:
                    await asyncio.shield(_chcrawl_leave_channel_safe(fsub_ent))
                except Exception:
                    pass



async def run_channel_crawler(
    source_kind: str = "all",
    title_filter: str = "",
    force_recheck: bool = False,
    target_seasons: list = None,
    target_eps: list = None
):
    global CHCRAWL_RUNNING, CHCRAWL_STOP
    if CHCRAWL_RUNNING:
        await client.send_message("me", "⏳ Channel crawler is already running. Send <code>.stop</code> to pause.", parse_mode="HTML")
        return
    CHCRAWL_RUNNING, CHCRAWL_STOP = True, False
    LIVE_STATUS["chcrawl"] = f"Crawling {title_filter or source_kind}"
    shows_done, shows_skipped, shows_opened, files_copied, files_skipped = 0, 0, 0, 0, 0
    stop_note = ""
    try:
        items = await _chcrawl_collect_catalog(source_kind=source_kind, title_filter=title_filter)
        if not items:
            await client.send_message(
                "me",
                f"⚠️ No matching show links found in <code>{source_kind}</code>"
                + (f" for <code>{title_filter}</code>." if title_filter else "."),
                parse_mode="HTML",
            )
            return

        filt_key = normalize_title_key(title_filter) if title_filter else ""
        if filt_key and filt_key != "unknown":
            # If exact title match(es) exist (e.g. "Dark"), crawl ONLY those instead of "Darknet", etc.
            exact_hits = [e for e in items if normalize_title_key(e["title"]) == filt_key]
            if exact_hits:
                items = exact_hits
            # Prefer already-cached/joined direct-file channels first, then private, then public bot-link channels
            items.sort(key=lambda e: (
                0 if _chcrawl_get_state(e["url"])["channel_id"] else (1 if e["parsed"]["kind"] != "public" else 2),
                len(e["title"]),
            ))
        else:
            # Bulk ".webget all" / ".animeget all": crawl public, direct bot-links & cached channels first (zero private joins)
            items.sort(key=lambda e: (
                0 if (e["parsed"]["kind"] in ("public", "bot_deeplink") or _chcrawl_get_state(e["url"])["channel_id"]) else 1
            ))

      

        scope_bits = []
        if target_seasons:
            scope_bits.append("Seasons: " + ", ".join(f"S{int(s):02d}" for s in target_seasons))
        if target_eps:
            scope_bits.append(f"Eps: {min(target_eps)}–{max(target_eps)}" if len(target_eps) > 1 else f"Ep: {target_eps[0]}")
        scope_line = f"\n• <b>Scope:</b> <code>{' | '.join(scope_bits)}</code>" if scope_bits else ""

        used_today = _chcrawl_get_daily_joins()
        await client.send_message(
            "me",
            f"🚀 <b>Channel Crawler Started</b>\n"
            f"• <b>Source:</b> <code>{source_kind.upper()}</code>"
            + (f" | <b>Filter:</b> <code>{title_filter}</code>" if title_filter else "")
            + scope_line
            + f"\n• <b>Shows Found:</b> <code>{len(items)}</code>\n"
            f"• <b>Private Joins Today:</b> <code>{used_today}/{CHCRAWL_MAX_PRIVATE_JOINS_PER_DAY}</code>",
            parse_mode="HTML",
        )

        for entry in items:
            if CHCRAWL_STOP:
                stop_note = "🛑 Paused by <code>.stop</code>."
                break
            LIVE_STATUS["chcrawl"] = f"Copying {entry['title']}"
            res = await _chcrawl_crawl_single_show(
                entry,
                force_recheck=force_recheck or bool(target_seasons or target_eps),
                target_seasons=target_seasons,
                target_eps=set(target_eps) if target_eps else None
            )
            st = res["status"]
            files_copied += res["copied"]
            files_skipped += res["skipped"]

            if st == "skipped_done":
                shows_skipped += 1
                continue
            if st == "PEER_FLOOD":
                stop_note = "🚨 <b>Telegram PeerFloodError detected!</b> Crawler halted immediately to protect your account. Rest 24h."
                break
            if st == "DAILY_JOIN_LIMIT":
                stop_note = f"🛡️ Reached safe daily cap (<code>{CHCRAWL_MAX_PRIVATE_JOINS_PER_DAY}</code> private joins/day). Resume tomorrow."
                break
            if st.startswith("HOURLY_COOLDOWN:"):
                secs = int(st.split(":", 1)[1])
                mins = max(1, round(secs / 60))
                stop_note = f"🛡️ Private-join hourly safety cap (<code>{CHCRAWL_MAX_PRIVATE_JOINS_PER_HOUR}/hr</code>). Next private join slot opens in ~<code>{mins} min</code> (progress saved)."
                break
            if st.startswith(("REAL_FLOOD:", "FLOOD_LONG:")):
                secs = st.split(":", 1)[1]
                stop_note = f"⏳ Real Telegram FloodWait (<code>{secs}s</code>). Global breaker active; paused safely with progress saved."
                break
            if st == "STOPPED":
                stop_note = "🛑 Paused by <code>.stop</code>."
                break
            if st == "done":
                shows_done += 1
                shows_opened += 1
                if res["copied"] > 0:
                    await client.send_message(
                        "me",
                        f"✅ <b>Crawled:</b> <code>{res['title']}</code> — <code>+{res['copied']}</code> copied, <code>{res['skipped']}</code> skipped",
                        parse_mode="HTML",
                    )
            else:
                await client.send_message(
                    "me",
                    f"⚠️ <b>Skipped <code>{entry['title']}</code>:</b> <code>{st}</code>",
                    parse_mode="HTML",
                )
            if not title_filter and shows_opened >= CHCRAWL_MAX_SHOWS_PER_RUN:
                stop_note = f"🛡️ Safe batch limit reached (<code>{CHCRAWL_MAX_SHOWS_PER_RUN}</code> shows this run). Wait 30–60 min and run again to continue."
                break
            await asyncio.sleep(random.uniform(*CHCRAWL_SHOW_DELAY_RANGE))

        await client.send_message(
            "me",
            f"🏁 <b>Channel Crawler Report ({source_kind.upper()})</b>\n"
            f"• <b>Shows Completed:</b> <code>{shows_done}</code> | <b>Already Done Skipped:</b> <code>{shows_skipped}</code>\n"
            f"• <b>Files Copied:</b> <code>{files_copied}</code> | <b>Duplicates/Filtered Skipped:</b> <code>{files_skipped}</code>\n"
            f"• <b>Private Joins Today:</b> <code>{_chcrawl_get_daily_joins()}/{CHCRAWL_MAX_PRIVATE_JOINS_PER_DAY}</code>"
            + (f"\n\n{stop_note}" if stop_note else ""),
            parse_mode="HTML",
        )

        should_auto_resume = False
        if not title_filter and stop_note and not CHCRAWL_STOP:
            sn_low = stop_note.lower()
            fw_m = re.search(r"floodwait\s*\((\d+)s\)", sn_low)
            if fw_m:
                wait_s = int(fw_m.group(1)) + 30
            elif "daily" in sn_low or "today" in sn_low:
                wait_s = 3600
            elif "hour" in sn_low or "batch" in sn_low:
                wait_s = 1800
            else:
                wait_s = 0

            if wait_s > 0:
                mins = max(1, wait_s // 60)
                LIVE_STATUS["chcrawl"] = f"Auto-resuming in ~{mins}m"
                await client.send_message(
                    "me",
                    f"⏳ <b>Auto-Resume Scheduled:</b> Resuming in <code>~{mins} min</code> (send <code>.stop</code> anytime to cancel).",
                    parse_mode="HTML",
                )
                for _ in range(0, wait_s, 10):
                    if CHCRAWL_STOP:
                        break
                    await asyncio.sleep(10)
                if not CHCRAWL_STOP:
                    should_auto_resume = True

    except asyncio.CancelledError:
        pass
    except Exception as e:
        await client.send_message("me", f"⚠️ <b>Channel Crawler Error:</b> <code>{redact_secrets(e)[:300]}</code>", parse_mode="HTML")
    finally:
        CHCRAWL_RUNNING = False
        LIVE_STATUS["chcrawl"] = "Idle"

        if locals().get("should_auto_resume") and not CHCRAWL_STOP:
            asyncio.create_task(run_channel_crawler(source_kind))





def _parse_advanced_target_args(raw_arg: str) -> dict:
    """Parses '<title> s1', '<title> s1-s3', '<title> s2 e1-e6', '<title> s1 1080p' cleanly."""
    s = (raw_arg or "").strip()
    seasons, eps = [], set()
    q_pref = None

    qm = re.search(r"\b(360p|480p|720p|1080p|best)(?:\s+(x264|x265|hevc))?\b", s, re.I)
    if qm:
        q_pref = qm.group(0).strip()
        s = (s[:qm.start()] + " " + s[qm.end():]).strip()

    m_sr = re.search(r"\b(?:seasons?|s)\s*0*(\d{1,2})\s*(?:\-|–|to)\s*(?:s(?:eason)?\s*)?0*(\d{1,2})\b", s, re.I)
    if m_sr:
        a, b = int(m_sr.group(1)), int(m_sr.group(2))
        if a <= b and (b - a) <= 30:
            seasons = list(range(a, b + 1))
        s = (s[:m_sr.start()] + " " + s[m_sr.end():]).strip()
    else:
        m_sl = re.search(r"\b(?:seasons?|s)\s*0*(\d{1,2})(?:\s*(?:,|&|and)\s*(?:s(?:eason)?\s*)?0*(\d{1,2}))*", s, re.I)
        if m_sl:
            nums = [int(x) for x in re.findall(r"\d+", m_sl.group(0))]
            seasons = sorted(set(nums))
            s = (s[:m_sl.start()] + " " + s[m_sl.end():]).strip()

    for m_er in list(re.finditer(r"\b(?:ep?(?:isode)?\.?\s*)0*(\d{1,4})\s*(?:\-|–|to)\s*(?:ep?(?:isode)?\.?\s*)?0*(\d{1,4})\b", s, re.I)):
        a, b = int(m_er.group(1)), int(m_er.group(2))
        if a <= b and (b - a) <= 200:
            eps.update(range(a, b + 1))
        s = s.replace(m_er.group(0), " ")
    for m_e1 in list(re.finditer(r"\b(?:ep?(?:isode)?\.?\s*)0*(\d{1,4})\b", s, re.I)):
        eps.add(int(m_e1.group(1)))
        s = s.replace(m_e1.group(0), " ")

    title = re.sub(r"\s+", " ", s).strip(" ,-:|")
    return {
        "title": title,
        "seasons": seasons or None,
        "season": seasons[0] if seasons else None,
        "episodes": sorted(list(eps)) if eps else None,
        "quality_pref": q_pref,
    }


async def delete_series_card_only(title_query: str) -> str:
    """Deletes ONLY the Series Index Card (keeps all video files inside storage channels)."""
    index_ch = SERIES_INDEX_CHANNEL or load_all_channels_from_db().get("series_index", 0)
    if not index_ch:
        return "⚠️ Series Index channel is not configured."
    await _sync_existing_index_cards_from_channel(index_ch)
    nq = normalize_title_key(title_query)
    if not nq or nq == "unknown":
        return "⚠️ Provide a valid series title."
    slug = make_slug_key(nq)

    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute("SELECT slug_key, clean_title, public_title, index_channel_id, index_message_id FROM series_index_cards").fetchall()
    hits = [
        r for r in rows
        if r[0] == slug or r[1] == nq or nq in (r[1] or "") or score_title_match(r[2] or "", title_query) >= 75.0
    ]
    if not hits:
        conn.close()
        return f"⚠️ No Series Index card found for <code>{title_query}</code>."

    deleted_names = []
    for sk, ct, pub, ich, mid in hits:
        try:
            await client.delete_messages(ich or index_ch, [mid])
        except Exception:
            pass
        conn.execute("DELETE FROM series_index_cards WHERE slug_key=?", (sk,))
        conn.execute("DELETE FROM series_bot_assignments WHERE slug_key=?", (sk,))
        deleted_names.append(pub or ct)
    conn.commit()
    conn.close()
    return f"🗑️ <b>Deleted Series Index Card(s):</b> {', '.join(f'<code>{x}</code>' for x in deleted_names)} (storage files kept)."


async def purge_empty_series_cards() -> str:
    """Deletes every card in Series Index Cards that has 0 verified playable episodes in storage."""
    index_ch = SERIES_INDEX_CHANNEL or load_all_channels_from_db().get("series_index", 0)
    if not index_ch:
        return "⚠️ Series Index channel is not configured."
    await _sync_existing_index_cards_from_channel(index_ch)
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute("SELECT slug_key, public_title, index_message_id FROM series_index_cards").fetchall()
    removed = []
    for sk, pub, mid in rows:
        has_any = conn.execute(
            "SELECT 1 FROM indexed_files_v4 WHERE slug_key=? AND ep_tag LIKE 'S%E%' AND message_id > 0 LIMIT 1",
            (sk,)
        ).fetchone()
        if not has_any:
            _hydrate_slug_from_mirror(sk)
            has_any = conn.execute(
                "SELECT 1 FROM indexed_files_v4 WHERE slug_key=? AND ep_tag LIKE 'S%E%' AND message_id > 0 LIMIT 1",
                (sk,)
            ).fetchone()
        if not has_any:
            try:
                await client.delete_messages(index_ch, [mid])
            except Exception:
                pass
            conn.execute("DELETE FROM series_index_cards WHERE slug_key=?", (sk,))
            conn.execute("DELETE FROM series_bot_assignments WHERE slug_key=?", (sk,))
            removed.append(pub or sk)
    conn.commit()
    conn.close()
    if not removed:
        return "✅ <b>All Series Index Cards have verified files.</b> Zero empty cards found."
    return f"🧹 <b>Purged <code>{len(removed)}</code> Empty Card(s):</b> {', '.join(f'<code>{x}</code>' for x in removed[:15])}"


async def delete_series_complete(raw_arg: str) -> str:
    """Deletes a full series (files + card + crawl state + arcs) OR specific seasons/episodes and refreshes the card."""
    parsed = _parse_advanced_target_args(raw_arg)
    title = parsed["title"]
    if not title:
        return "⚠️ Usage: <code>.delseries &lt;title&gt;</code> or <code>.delseries &lt;title&gt; s2</code>"

    seasons = parsed["seasons"]
    eps = parsed["episodes"]
    reports = []

    if seasons:
        for sn in seasons:
            reports.append(await delete_targeted_media(title, season=sn, episodes=eps))
        meta = await fetch_meta(title, force_type="series")
        pub = meta.get("public_title") or title.title()
        ct = normalize_title_key(pub)
        rem_map = get_indexed_seasons_and_eps(ct)
        rem_tags = [f"S{s:02d}E{e:02d}" for s, el in rem_map.items() for e in el]
        if rem_tags:
            await update_series_index_card({**meta, "is_series": True}, sorted(rem_tags)[0], alias_titles=[title])
            reports.append(f"🔄 Refreshed Series Index card for <code>{pub}</code>.")
        else:
            reports.append(await delete_series_card_only(title))
    else:
        reports.append(await delete_targeted_media(title, season=None, episodes=None))
        reports.append(await delete_series_card_only(title))
        nq = normalize_title_key(title)
        slug = make_slug_key(nq)
        conn = sqlite3.connect("storage_index.db")
        conn.execute("DELETE FROM series_episode_arcs WHERE slug_key=?", (slug,))
        conn.execute("DELETE FROM delivery_cb_tokens WHERE slug_key=?", (slug,))
        conn.execute("DELETE FROM channel_crawl_state WHERE lower(title) LIKE ?", (f"%{nq}%",))
        conn.commit()
        conn.close()

    return "\n\n".join(reports)


async def run_trending_via_channels(raw_arg: str = ""):
    """Fetches Top Trending Series/Anime from TMDB and crawls missing ones from TV_Series_Index / TVSeries_Home / All_Anime_Home."""
    global CHCRAWL_RUNNING, CHCRAWL_STOP
    if CHCRAWL_RUNNING:
        await client.send_message("me", "⏳ Channel crawler is already running. Send <code>.stop</code> first.", parse_mode="HTML")
        return
    parts = (raw_arg or "").lower().split()
    media_kind = "anime" if "anime" in parts else "tv"
    src_kind = "anime" if media_kind == "anime" else "all"
    yr = next((int(p) for p in parts if re.fullmatch(r"20[1-3]\d", p)), None)
    lim = next((int(p) for p in parts if p.isdigit() and 1 <= int(p) <= 25), 10)

    trending = await tmdb_discover_or_trending(media_type=media_kind, year=yr, limit=lim)
    if not trending:
        await client.send_message("me", "⚠️ Could not fetch TMDB trending list (check TMDB_API_KEY).", parse_mode="HTML")
        return

    await client.send_message(
        "me",
        f"🔥 <b>Top Trending ({'ANIME' if media_kind == 'anime' else 'SERIES'}{f' • {yr}' if yr else ''}) via Channel Resources</b>\n"
        + "\n".join(f"  {i}. <code>{t['title']}</code> ({t.get('year') or 'N/A'}) ⭐ {t.get('rating') or '-'}" for i, t in enumerate(trending, 1))
        + "\n\n<i>Searching TV_Series_Index / TVSeries_Home / All_Anime_Home...</i>",
        parse_mode="HTML"
    )

    CHCRAWL_RUNNING, CHCRAWL_STOP = True, False
    LIVE_STATUS["chcrawl"] = f"Trending ({len(trending)} titles)"
    matched_n, copied_n, skipped_n, not_in_ch = 0, 0, 0, []
    stop_note = ""
    try:
        for t in trending:
            if CHCRAWL_STOP:
                stop_note = "🛑 Stopped by <code>.stop</code>."
                break
            tn = t["title"]
            LIVE_STATUS["chcrawl"] = f"Trending: {tn}"
            entries = await _chcrawl_collect_catalog(source_kind=src_kind, title_filter=tn)
            if not entries:
                not_in_ch.append(tn)
                continue
            matched_n += 1
            res = await _chcrawl_crawl_single_show(entries[0], force_recheck=False)
            copied_n += res.get("copied", 0)
            skipped_n += res.get("skipped", 0)
            st = res.get("status", "")
            if st == "DAILY_JOIN_LIMIT":
                stop_note = f"🛡️ Reached safe daily cap ({CHCRAWL_MAX_PRIVATE_JOINS_PER_DAY} private joins/day)."
                break
            if st.startswith("FLOOD_LONG:") or st == "STOPPED":
                stop_note = f"⏸️ Paused ({st})."
                break
            await asyncio.sleep(1.2)

        await client.send_message(
            "me",
            f"🏁 <b>Trending Channel Crawl Done</b>\n"
            f"• <b>Matched in Channels:</b> <code>{matched_n}/{len(trending)}</code>\n"
            f"• <b>Episodes Copied:</b> <code>+{copied_n}</code> | <b>Skipped:</b> <code>{skipped_n}</code>\n"
            + (f"• <b>Not in Channels (try <code>.bottrend</code>):</b> {', '.join(f'<code>{x}</code>' for x in not_in_ch[:8])}\n" if not_in_ch else "")
            + (f"\n{stop_note}" if stop_note else ""),
            parse_mode="HTML"
        )
    except asyncio.CancelledError:
        pass
    finally:
        CHCRAWL_RUNNING = False
        LIVE_STATUS["chcrawl"] = "Idle"


async def run_trending_via_bots(raw_arg: str = ""):
    """Fetches Top Trending Series/Movies/Anime from TMDB and queues missing ones directly to Resource Search Bots."""
    parts = (raw_arg or "").lower().split()
    if MOVIES_ONLY or "movie" in parts or "movies" in parts:
        mtype = "movie"
    elif "anime" in parts:
        mtype = "anime"
    else:
        mtype = "tv"
    yr = next((int(p) for p in parts if re.fullmatch(r"20[1-3]\d", p)), None)
    lim = next((int(p) for p in parts if p.isdigit() and 1 <= int(p) <= 25), 10)

    trending = await tmdb_discover_or_trending(media_type=mtype, year=yr, limit=lim)
    if not trending:
        await client.send_message("me", "⚠️ Could not fetch TMDB trending list.", parse_mode="HTML")
        return

    queued = []
    for t in trending:
        tn = t["title"]
        TITLE_QUEUE.append((
            {
                "raw": tn, "title": tn, "year": t.get("year") or yr,
                "media_type": "movie" if mtype == "movie" else "series",
                "all_qualities": True, "manual": True
            }, True
        ))
        queued.append(f"{tn} ({t.get('year') or 'N/A'})")

    if queued:
        asyncio.create_task(process_queue())

    await client.send_message(
        "me",
        f"🤖 <b>Queued Top Trending ({mtype.upper()}) to Resource Bots:</b>\n"
        + "\n".join(f"  {i}. <code>{q}</code>" for i, q in enumerate(queued, 1)),
        parse_mode="HTML"
    )


ADV_CMD_HELP = (
    "📖 <b>Advanced Manual Commands</b>\n\n"
    "<b>⚡ Queue, Live Status &amp; Instant Stop</b>\n"
    "• <code>.status</code> — Real-time progress (Rebuild, Refill, Crawl, Scan, Queue, DB)\n"
    "• <code>.queue</code> / <code>.q</code> — Show active job &amp; full waiting queue\n"
    "• <code>.qtop &lt;title&gt; [s1|1080p]</code> — Jump/Add title straight to #1 of Queue\n"
    "• <code>.qdel &lt;num|title&gt;</code> — Remove an item from Queue\n"
    "• <code>.qskip</code> — Skip currently running download immediately\n"
    "• <code>.qclear</code> — Clear all waiting Queue items\n"
    "• <code>.stop</code> / <code>.stopall</code> — Instant hard-stop for ALL tasks &amp; locks\n\n"
    "<b>📡 Channel Resources (TV_Series_Index / TVSeries_Home / All_Anime_Home)</b>\n"
    "• <code>.chget &lt;title&gt; [s1|s1-s3|s2 e1-e6]</code> — Crawl show/season/eps\n"
    "• <code>.chrefill &lt;title|all&gt; [s1]</code> — Refill from channels only\n"
    "• <code>.chtrend [series|anime] [year] [count]</code> — Crawl TMDB Top Trending\n"
    "• <code>.chsearch &lt;title&gt;</code> — Preview matching channel links\n"
    "• <code>.chstatus</code> / <code>.chstop</code> — Crawler status or pause\n\n"
    "<b>🤖 Resource Search Bots</b>\n"
    "• <code>.botget &lt;title&gt; [s1|s1-s2] [480p|720p|1080p]</code> — Download from bots\n"
    "• <code>.botrefill &lt;title|all&gt; [s1]</code> — Refill using bots only\n"
    "• <code>.bottrend [series|movies|anime] [year] [count]</code> — Queue Top Trending\n"
    "• <code>.bots</code> — View active search &amp; delivery bots\n\n"
    "<b>🔁 3-Tier Refill &amp; Fast 16:9 Landscape Rebuild</b>\n"
    "• <code>.refill &lt;title&gt; [s1|s1-s3]</code> — Fill episodes + 480p/720p/1080p\n"
    "• <code>.refill all</code> — Refill ALL series 1st→Last (Storage→Channels→Bots)\n"
    "• <code>.rebuild</code> — Scan every channel + build 16:9 cards + auto-refill\n"
    "• <code>.rebuild cards</code> — Scan every channel + 16:9 cards only (fastest)\n"
    "• <code>.rebuild fresh</code> — Wipe &amp; recreate all 16:9 cards + refill\n\n"
    "<b>📍 Alphabetical A–Z Website Index</b>\n"
    "• <code>.azindex</code> — Sync changed A–Z posts &amp; pinned nav\n"
    "• <code>.azindex fresh</code> — Wipe &amp; rebuild all A–Z posts cleanly\n"
    "• <code>.azindex A</code> / <code>.azindex 0-9</code> — Update a single letter\n"
    "• <code>.azindex scan</code> — Scan storage channels then sync A–Z\n\n"
    "<b>🗑️ Delete Commands</b>\n"
    "• <code>.delcard &lt;title&gt;</code> — Delete Series Index card only\n"
    "• <code>.delcards empty</code> — Purge cards with 0 verified files\n"
    "• <code>.delseries &lt;title&gt; [s2 e1-e4]</code> — Delete full series or season/eps"
)


RELEASE_CHECK_RUNNING = False
RELEASE_CHECK_STOP = False
PENDING_WIPE_CONFIRM = None
NEXT_PAGE_BTN_RE = re.compile(r"^(?:next(?:\s*page)?\s*[»>➡️⏩▶️]*|[»>➡️⏩▶️]+|\d+\s*/\s*\d+\s*[»⏩])$", re.I)

def _rc_get_cfg() -> dict:
    conn = sqlite3.connect("storage_index.db", timeout=30.0)
    r = conn.execute(
        "SELECT enabled, interval_seconds, last_run_at, next_run_at, active_run_id, current_title_idx, current_bot, current_page "
        "FROM release_checker_config WHERE id=1"
    ).fetchone()
    conn.close()
    return {
        "enabled": bool(r[0]), "interval_seconds": int(r[1] or 21600),
        "last_run_at": float(r[2] or 0), "next_run_at": float(r[3] or 0),
        "active_run_id": r[4] or "", "current_title_idx": int(r[5] or 0),
        "current_bot": r[6] or "", "current_page": int(r[7] or 1),
    }

def _rc_update_cfg(**kwargs):
    if not kwargs:
        return
    cols = ", ".join(f"{k}=?" for k in kwargs)
    conn = sqlite3.connect("storage_index.db", timeout=30.0)
    conn.execute(f"UPDATE release_checker_config SET {cols} WHERE id=1", list(kwargs.values()))
    conn.commit()
    conn.close()

def _parse_size_bytes(text: str) -> int:
    m = re.search(r"\b(\d+(?:\.\d+)?)\s*(GB|MB)\b", text or "", re.I)
    if not m:
        return 0
    val = float(m.group(1))
    return int(val * (1024 ** 3 if m.group(2).upper() == "GB" else 1024 ** 2))

async def _rc_fetch_verified_new_movies(limit: int = 30) -> list:
    if not TMDB_API_KEY:
        return []
    today = current_utc_date_str()
    cur_yr = current_utc_year()
    urls = [
        f"https://api.themoviedb.org/3/movie/now_playing?api_key={TMDB_API_KEY}&language=en-US&page=1",
        f"https://api.themoviedb.org/3/discover/movie?api_key={TMDB_API_KEY}&language=en-US&sort_by=primary_release_date.desc"
        f"&primary_release_date.lte={today}&primary_release_year={cur_yr}&vote_count.gte=25&page=1",
    ]
    seen_ids, out = set(), []
    async with aiohttp.ClientSession() as session:
        for url in urls:
            async with TMDB_SEMAPHORE:
                try:
                    async with session.get(url, timeout=8) as r:
                        if r.status != 200:
                            continue
                        for it in ((await r.json()).get("results") or []):
                            tid = it.get("id")
                            rel = (it.get("release_date") or "").strip()
                            title = (it.get("title") or "").strip()
                            if not tid or tid in seen_ids or not title or len(rel) < 10 or rel > today:
                                continue
                            seen_ids.add(tid)
                            out.append({"tmdb_id": int(tid), "title": title, "year": int(rel[:4]), "release_date": rel})
                except Exception:
                    pass
    return out[:limit]

async def _rc_search_bot_all_pages(bot_username: str, title: str, year: int, max_pages: int = 15) -> list:
    """Searches a healthy resource bot and inspects EVERY results page (not just page 1)."""
    candidates = []
    try:
        bot_ent = await client.get_entity(bot_username)
    except Exception:
        record_bot_outcome(bot_username, "movie", success=False)
        return candidates

    last_msgs = await client.get_messages(bot_ent, limit=1)
    min_id = last_msgs[0].id if last_msgs else 0
    await client.send_message(bot_ent, f"{title} {year}")
    await asyncio.sleep(3.5)

    resp_msg = None
    async for m in client.iter_messages(bot_ent, min_id=min_id, limit=8):
        if not m.out and (m.buttons or m.text):
            resp_msg = m
            break
    if not resp_msg:
        record_bot_outcome(bot_username, "movie", success=False)
        return candidates

    seen_page_sigs = set()
    page = 1
    while page <= max_pages and resp_msg and not RELEASE_CHECK_STOP:
        raw_rows = resp_msg.buttons or []
        page_sig = hashlib.sha1(
            ((resp_msg.text or "") + "|" + "|".join((b.text or "") for r in raw_rows for b in r)).encode()
        ).hexdigest()
        if page_sig in seen_page_sigs:
            break
        seen_page_sigs.add(page_sig)

        hdr_ok = score_title_match((resp_msg.text or "")[:220], title, target_year=year, expected_media_type="movie") >= 65.0
        next_btn = None
        num_page_btns = {}
        for row in raw_rows:
            for b in row:
                bt = (getattr(b, "text", "") or "").strip()
                if not bt:
                    continue
                low_bt = bt.lower()
                if any(ad in low_bt for ad in AD_PROMO_WORDS):
                    continue
                if NEXT_PAGE_BTN_RE.match(bt) or ("next" in low_bt and len(bt) <= 14):
                    next_btn = b
                    continue
                if re.fullmatch(r"\d{1,3}", bt):
                    num_page_btns[int(bt)] = b
                    continue
                if re.search(r"\b\d+\s*parts?\b", bt, re.I):
                    continue
                is_pure_qual = normalize_title_key(bt) == "unknown"
                if is_pure_qual:
                    if not hdr_ok:
                        continue
                elif score_title_match(bt, title, target_year=year, expected_media_type="movie") < 65.0:
                    continue
                qd = parse_quality_descriptor(bt)
                if not qd:
                    continue
                if qd.get("source") in ("CAM", "HDTS") or not _is_allowed_resolution(qd.get("resolution", "")) or not _is_allowed_codec(bt):
                    continue
                candidates.append({
                    "bot": bot_username,
                    "page": page,
                    "btn_text": bt,
                    "btn_url": _chcrawl_btn_url(b),
                    "resolution": qd.get("resolution") or "STD",
                    "codec": qd.get("codec") or "x264",
                    "source": qd.get("source") or "",
                    "languages": qd.get("languages") or ["English"],
                    "audio_tier": qd.get("audio_tier", 1),
                    "variant_key": qd.get("variant_key") or "STD",
                    "size_bytes": _parse_size_bytes(bt),
                    "rank": qd.get("rank", 0),
                })

        if not next_btn and (page + 1) in num_page_btns:
            next_btn = num_page_btns[page + 1]
        if not next_btn:
            break
        try:
            await asyncio.wait_for(next_btn.click(), timeout=8.0)
            await asyncio.sleep(2.2)
            refreshed = await client.get_messages(bot_ent, ids=resp_msg.id)
            if refreshed:
                resp_msg = refreshed
            page += 1
            _rc_update_cfg(current_page=page)
        except FloodWaitError:
            record_bot_outcome(bot_username, "movie", success=False, rate_limited=True)
            break
        except Exception:
            break

    if candidates:
        record_bot_outcome(bot_username, "movie", success=True)
    return candidates

def _select_approved_unique_candidates(clean_title: str, all_cands: list) -> list:
    best_per_bucket = {}
    for c in all_cands:
        b_key, _, _ = canonical_quality_bucket(c["variant_key"], c["resolution"])
        if is_already_in_any_channel(clean_title, "MOVIE", b_key, min_audio_tier=c["audio_tier"]):
            continue
        prev = best_per_bucket.get(b_key)
        c_score = (c["rank"], c["audio_tier"], -(c["size_bytes"] or 9_999_999_999))
        if prev is None or c_score > prev[0]:
            best_per_bucket[b_key] = (c_score, b_key, c)
    return [(b_key, c) for _, b_key, c in best_per_bucket.values()]

async def run_release_checker_cycle(force_new_run: bool = False):
    global RELEASE_CHECK_RUNNING, RELEASE_CHECK_STOP
    if RELEASE_CHECK_RUNNING:
        return
    RELEASE_CHECK_RUNNING, RELEASE_CHECK_STOP = True, False
    try:
        cfg = _rc_get_cfg()
        run_id = cfg["active_run_id"]
        conn = sqlite3.connect("storage_index.db", timeout=30.0)
        pending_rows = []
        if run_id and not force_new_run:
            pending_rows = conn.execute(
                "SELECT idx, tmdb_id, official_title, release_year FROM release_checker_queue "
                "WHERE run_id=? AND status IN ('pending', 'in_progress') ORDER BY idx ASC",
                (run_id,),
            ).fetchall()

        if not pending_rows:
            movies = await _rc_fetch_verified_new_movies(limit=30)
            run_id = f"rc_{int(time.time())}"
            for idx, mv in enumerate(movies, 1):
                conn.execute(
                    "INSERT OR REPLACE INTO release_checker_queue (run_id, idx, tmdb_id, official_title, release_year, status, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, 'pending', ?)",
                    (run_id, idx, mv["tmdb_id"], mv["title"], mv["year"], time.time()),
                )
            conn.commit()
            pending_rows = [(i, m["tmdb_id"], m["title"], m["year"]) for i, m in enumerate(movies, 1)]
            _rc_update_cfg(active_run_id=run_id, current_title_idx=0, current_bot="", current_page=1)
        conn.close()

        healthy_bots = get_all_healthy_search_bots("movie")
        if not healthy_bots:
            await client.send_message("me", "⚠️ <b>Release Checker:</b> No healthy search bots available.", parse_mode="HTML")
            return

        total_approved, skipped_stored = 0, 0
        for idx, _tmdb_id, title, year in pending_rows:
            if RELEASE_CHECK_STOP:
                break
            ct = normalize_title_key(title)
            _rc_update_cfg(current_title_idx=idx)

            have_res = get_existing_resolutions(ct, "MOVIE")
            if {"720P", "1080P"}.issubset(have_res):
                skipped_stored += 1
                conn = sqlite3.connect("storage_index.db", timeout=30.0)
                conn.execute("UPDATE release_checker_queue SET status='already_stored', updated_at=? WHERE run_id=? AND idx=?", (time.time(), run_id, idx))
                conn.commit()
                conn.close()
                continue

            all_cands = []
            for bot_u in healthy_bots:
                if RELEASE_CHECK_STOP:
                    break
                _rc_update_cfg(current_bot=bot_u, current_page=1)
                all_cands.extend(await _rc_search_bot_all_pages(bot_u, title, year, max_pages=15))
                await asyncio.sleep(1.5)

            approved = _select_approved_unique_candidates(ct, all_cands)
            meta = await fetch_meta(title, target_year=year, force_type="movie")
            cat = detect_category(title, "", meta)
            dest_ch = await get_or_create_genre_channel(cat)
            delivery_bot = pick_bot_for_role("movies")

            sent_now = 0
            for b_key, cand in approved:
                if RELEASE_CHECK_STOP:
                    break
                dl = _chcrawl_parse_bot_deeplink(cand["btn_url"]) if cand["btn_url"] else None
                if dl:
                    res = await _chcrawl_collect_from_store_bot(
                        dl["bot"], dl["payload"], meta, meta.get("public_title") or title, dest_ch,
                        default_season="MOVIE", force_movie=True,
                    )
                    sent_now += int(res.get("copied", 0))
                else:
                    TITLE_QUEUE.append((
                        {
                            "raw": f"{title} {year} {b_key}", "title": title, "year": year,
                            "media_type": "movie", "quality_pref": cand["resolution"],
                            "preferred_bot": cand["bot"], "delivery_bot": delivery_bot.get("username", ""),
                            "manual": False,
                        },
                        False,
                    ))
                    sent_now += 1
                await asyncio.sleep(1.2)

            if TITLE_QUEUE and not CURRENT_PIPELINE_ACTIVE:
                asyncio.create_task(process_queue())

            total_approved += sent_now
            conn = sqlite3.connect("storage_index.db", timeout=30.0)
            conn.execute(
                "UPDATE release_checker_queue SET status='done', approved_count=?, updated_at=? WHERE run_id=? AND idx=?",
                (sent_now, time.time(), run_id, idx),
            )
            conn.commit()
            conn.close()

        if not RELEASE_CHECK_STOP:
            now = time.time()
            _rc_update_cfg(last_run_at=now, next_run_at=now + cfg["interval_seconds"], active_run_id="", current_bot="", current_page=1)
            await client.send_message(
                "me",
                f"🎬 <b>6h Release Checker Completed</b>\n"
                f"• <b>Checked:</b> <code>{len(pending_rows)}</code> releases | <b>Already Stored:</b> <code>{skipped_stored}</code>\n"
                f"• <b>Approved &amp; Routed:</b> <code>{total_approved}</code> | <b>Healthy Bots:</b> <code>{len(healthy_bots)}</code>",
                parse_mode="HTML",
            )
    except asyncio.CancelledError:
        pass
    finally:
        RELEASE_CHECK_RUNNING = False

async def release_checker_scheduler_loop():
    await asyncio.sleep(15.0)
    while True:
        try:
            cfg = _rc_get_cfg()
            if cfg["enabled"] and not RELEASE_CHECK_RUNNING:
                if cfg["active_run_id"] or time.time() >= cfg["next_run_at"]:
                    await run_release_checker_cycle(force_new_run=False)
                    await check_tracked_franchises_for_new_releases(notify_if_none=False)
        except Exception as e:
            print(f"⚠️ release_checker_scheduler_loop error: {redact_secrets(e)}")
        await asyncio.sleep(60.0)

async def _execute_channel_wipe(targets: list, include_index: bool = False, status_msg=None) -> list:
    total_deleted = 0
    lines = ["🧹 <b>Channel Wipe Report</b>"]
    ich = SERIES_INDEX_CHANNEL or load_all_channels_from_db().get("series_index", 0)
    total_ch = len(targets)
    dialogs_refreshed = False

    async def _edit_progress(txt: str):
        if not status_msg:
            return
        try:
            await status_msg.edit(txt, parse_mode="HTML")
        except Exception:
            pass

    for idx, (cid, name) in enumerate(targets, 1):
        safe_name = _esc_html(name or str(cid))
        if not include_index and (cid == ich or cid == BANNER_CHANNEL_ID):
            lines.append(f"🛡️ Skipped protected: <b>{safe_name}</b>")
            continue

        await _edit_progress(
            f"🧹 <b>Wiping Channel <code>{idx}/{total_ch}</code>:</b> <b>{safe_name}</b>\n"
            f"• <b>Deleted so far:</b> <code>{total_deleted}</code> msg(s)..."
        )

        try:
            peer = await client.get_input_entity(cid)
        except Exception:
            if not dialogs_refreshed:
                try:
                    await client.get_dialogs(limit=None)
                    dialogs_refreshed = True
                except Exception:
                    pass
            try:
                peer = await client.get_input_entity(cid)
            except Exception as e:
                lines.append(f"⚠️ <b>{safe_name}</b>: unreachable (<code>{_esc_html(redact_secrets(e)[:80])}</code>)")
                continue

        ch_deleted = 0
        ch_err = ""
        batch = []

        async def _flush_delete_batch(ids_batch: list):
            nonlocal ch_deleted, total_deleted, ch_err
            if not ids_batch:
                return
            for _ in range(3):
                try:
                    await client.delete_messages(peer, ids_batch)
                    ch_deleted += len(ids_batch)
                    total_deleted += len(ids_batch)
                    return
                except FloodWaitError as fw:
                    wait_s = min(fw.seconds + 3, 60)
                    await _edit_progress(
                        f"⏳ <b>FloodWait ({wait_s}s)</b> on <b>{safe_name}</b> (<code>{idx}/{total_ch}</code>)\n"
                        f"• <b>Deleted so far:</b> <code>{total_deleted}</code> msg(s)"
                    )
                    await asyncio.sleep(wait_s)
                except Exception as e:
                    ch_err = redact_secrets(e)[:90]
                    return

        try:
            async for m in client.iter_messages(peer, limit=None):
                if m.id <= 1:
                    continue  # skip channel creation service message
                batch.append(m.id)
                if len(batch) >= 100:
                    await _flush_delete_batch(batch)
                    batch.clear()
                    if ch_err:
                        break
                    if ch_deleted % 500 == 0:
                        await _edit_progress(
                            f"🧹 <b>Wiping <code>{idx}/{total_ch}</code>:</b> <b>{safe_name}</b>\n"
                            f"• <b>This channel:</b> <code>{ch_deleted}</code> | <b>Total:</b> <code>{total_deleted}</code>"
                        )
                    await asyncio.sleep(0.45)
            if batch and not ch_err:
                await _flush_delete_batch(batch)
        except FloodWaitError as fw:
            await asyncio.sleep(min(fw.seconds + 3, 60))
            ch_err = f"FloodWait({fw.seconds}s)"
        except Exception as e:
            ch_err = redact_secrets(e)[:90]

        conn = sqlite3.connect("storage_index.db", timeout=30.0)
        conn.execute("DELETE FROM indexed_files_v4 WHERE channel_id=?", (cid,))
        conn.execute("DELETE FROM media_mirror WHERE channel_id=?", (cid,))
        conn.execute("DELETE FROM synced_to_web_bot WHERE channel_id=?", (cid,))
        conn.execute("DELETE FROM pending_button_repairs WHERE channel_id=?", (cid,))
        conn.execute("DELETE FROM channel_scan_state WHERE channel_id=?", (cid,))
        conn.execute("UPDATE storage_channels SET last_scanned_message_id=0, last_full_scan_at=0 WHERE channel_id=?", (cid,))
        if cid == ich:
            conn.execute("DELETE FROM series_index_cards")
            conn.execute("DELETE FROM series_bot_assignments")
        conn.commit()
        conn.close()

        err_tag = f" ⚠️ <code>{_esc_html(ch_err)}</code>" if ch_err else ""
        lines.append(f"🗑️ <b>{safe_name}</b>: <code>{ch_deleted}</code> wiped{err_tag}")
        await asyncio.sleep(0.3)

    lines.append(f"\n🏁 <b>Total Wiped:</b> <code>{total_deleted}</code> msg(s) across <code>{total_ch}</code> channel(s).")

    # Split into Telegram-safe chunks (<3800 chars each)
    chunks, cur = [], ""
    for ln in lines:
        if len(cur) + len(ln) + 1 > 3800:
            chunks.append(cur)
            cur = ln
        else:
            cur = f"{cur}\n{ln}" if cur else ln
    if cur:
        chunks.append(cur)
    return chunks

@client.on(events.NewMessage(chats="me"))
async def _advanced_manual_commands_router(event):
    global RELEASE_CHECK_STOP, PENDING_WIPE_CONFIRM
    raw = (event.raw_text or "").strip()
    if raw.startswith(". "):
        raw = "." + raw[2:].lstrip()
    if not raw.startswith("."):
        return
    low_raw = re.sub(r"\s+", " ", raw.lower()).strip()
    alias_rewrites = {
        ".webgetall": ".webget all",
        ".web get all": ".webget all",
        ".tvgetall": ".tvget all",
        ".tv get all": ".tvget all",
        ".animegetall": ".animeget all",
        ".anime get all": ".animeget all",
        ".chgetall": ".chget all",
    }
    if low_raw in alias_rewrites:
        raw = alias_rewrites[low_raw]

    parts = raw.split(None, 1)
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""

    if MOVIES_ONLY and cmd in {
        ".tvget", ".webget", ".hlget", ".chget", ".bothget", ".animeget",
        ".tvsearch", ".websearch", ".hlsearch", ".chsearch", ".bothsearch", ".animesearch",
        ".chrefill", ".chtrend", ".chstatus", ".chstop",
        ".refill", ".botrefill", ".rebuild", ".delcard", ".delcards", ".delseries", ".fixarcs", ".azindex",
    }:
        await client.send_message(
            "me",
            "🎬 <b>Movies-Only Account:</b> Series &amp; channel-crawler commands are disabled here.",
            parse_mode="HTML",
        )
        raise events.StopPropagation

    if cmd in (".releasecheck", ".rc"):
        sub = arg.lower().strip()
        if sub == "on":
            RELEASE_CHECK_STOP = False
            _rc_update_cfg(enabled=1, next_run_at=time.time() + 5)
            await client.send_message("me", "✅ <b>6-Hour Release Checker: ON</b> (checkpoint-persistent).", parse_mode="HTML")
        elif sub == "off":
            RELEASE_CHECK_STOP = True
            _rc_update_cfg(enabled=0)
            await client.send_message("me", "🛑 <b>6-Hour Release Checker: OFF</b> (progress saved).", parse_mode="HTML")
        elif sub == "now":
            RELEASE_CHECK_STOP = False
            _register_bg_task("releasecheck", run_release_checker_cycle(force_new_run=True))
            await client.send_message("me", "🚀 <b>Release Checker started immediately.</b>", parse_mode="HTML")
        else:
            c = _rc_get_cfg()
            nxt = datetime.fromtimestamp(c["next_run_at"], timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if c["next_run_at"] else "Not scheduled"
            await client.send_message(
                "me",
                f"🎬 <b>Release Checker Status</b>\n"
                f"• <b>Enabled:</b> <code>{'ON' if c['enabled'] else 'OFF'}</code> | <b>Running:</b> <code>{'YES' if RELEASE_CHECK_RUNNING else 'NO'}</code>\n"
                f"• <b>Interval:</b> <code>{c['interval_seconds'] // 3600}h</code> | <b>Next:</b> <code>{nxt}</code>\n"
                f"• <b>Checkpoint:</b> Run <code>{c['active_run_id'] or 'None'}</code> | Title #<code>{c['current_title_idx']}</code> | Bot <code>{c['current_bot'] or '-'}</code> (p.{c['current_page']})\n"
                f"• <b>Usage:</b> <code>.releasecheck on|off|now|status</code>",
                parse_mode="HTML",
            )
        raise events.StopPropagation

    if cmd == ".fixbuttons":
        target_b = arg or "all"
        await client.send_message("me", f"🔘 <b>Backfilling missing inline buttons:</b> <code>{_esc_html(target_b)}</code>...", parse_mode="HTML")
        async def _run_fixbuttons():
            try:
                rep = await backfill_missing_buttons(target_b)
                await client.send_message("me", rep, parse_mode="HTML")
            except Exception as e:
                await client.send_message("me", f"⚠️ <b>FixButtons Error:</b> <code>{_esc_html(redact_secrets(e)[:250])}</code>", parse_mode="HTML")
        _register_bg_task("fixbuttons", _run_fixbuttons())
        raise events.StopPropagation

    if cmd == ".fixarcs":
        if not arg:
            await client.send_message("me", "Usage: <code>.fixarcs hajime no ippo</code>", parse_mode="HTML")
            raise events.StopPropagation
        await client.send_message("me", f"🏷️ <b>Rebuilding legit arcs &amp; mono captions for:</b> <code>{_esc_html(arg)}</code>...", parse_mode="HTML")
        async def _run_fixarcs():
            try:
                corr = await resolve_corrected_title(arg, prefer_kind="anime")
                pub = corr.get("official_title") or arg.title()
                meta_a = corr.get("meta") or await fetch_meta(pub, force_type="series")
                slug = make_slug_key(normalize_title_key(pub))
                is_an = detect_category(pub, "", meta_a) == "anime"

                conn = sqlite3.connect("storage_index.db", timeout=30.0)
                rows = conn.execute(
                    "SELECT channel_id, message_id, ep_tag, res_tag, variant_key, audio_tier, COALESCE(file_name, '') "
                    "FROM indexed_files_v4 WHERE slug_key=? AND ep_tag LIKE 'S%E%' AND message_id > 0 ORDER BY ep_tag ASC",
                    (slug,),
                ).fetchall()
                conn.close()
                if not rows:
                    await client.send_message("me", f"⚠️ No indexed episodes found for <code>{_esc_html(pub)}</code>.", parse_mode="HTML")
                    return

                by_season = {}
                for r in rows:
                    sc_r = r[2][:3].upper()
                    by_season.setdefault(sc_r, []).append(episode_num_from_tag(r[2]))
                for sc_r, eps_l in by_season.items():
                    ARC_RESOLVE_TRIED.discard((slug, sc_r))
                    for pb in {max(1, ((max(1, e) - 1) // 100) + 1) for e in eps_l}:
                        EP_TITLE_FETCHED.discard((slug, sc_r, pb))
                        await ensure_season_episode_titles(
                            slug, sc_r, pub, ep_num=((pb - 1) * 100) + 1,
                            meta=meta_a, is_anime_hint=is_an, force_refresh=True,
                        )
                    await get_or_build_season_arcs(
                        slug, sc_r, pub, list(range(1, max(eps_l) + 1)),
                        force_rebuild=True, meta_override=meta_a, is_anime_hint=is_an,
                    )

                tok = _pick_admin_bot_token()
                edited = 0
                async with aiohttp.ClientSession() as session:
                    for cid_r, mid_r, ep_r, rt_r, vk_r, at_r, fn_r in rows:
                        new_cap = build_clean_episode_caption(
                            pub_title=pub, ep_tag=ep_r, res_tag=rt_r, codec=vk_r,
                            audio_tier=at_r, raw_fn=fn_r, is_anime=is_an,
                        )
                        ok = False
                        if tok:
                            res = await _bot_api_post(session, tok, "editMessageCaption", {
                                "chat_id": cid_r, "message_id": mid_r, "caption": new_cap,
                                "parse_mode": "HTML", "reply_markup": json.dumps(GREEN_BOT_API_MARKUP),
                            })
                            ok = bool(res.get("ok") or "not modified" in (res.get("description") or "").lower())
                        if not ok:
                            try:
                                await client.edit_message(cid_r, mid_r, new_cap, parse_mode="html")
                                ok = True
                            except Exception:
                                pass
                        if ok:
                            edited += 1
                        await asyncio.sleep(0.35)
                if "sync_arcs_to_web" in globals():
                    try:
                        await sync_arcs_to_web(silent=True)
                    except Exception:
                        pass
                await client.send_message("me", f"✅ <b>Updated <code>{edited}/{len(rows)}</code> captions</b> for <code>{_esc_html(pub)}</code> with mono font + legit Arc titles (and synced arcs to website).", parse_mode="HTML")
            except Exception as e:
                await client.send_message("me", f"⚠️ <b>FixArcs Error:</b> <code>{_esc_html(redact_secrets(e)[:250])}</code>", parse_mode="HTML")
        _register_bg_task("fixarcs", _run_fixarcs())
        raise events.StopPropagation

    if cmd in (".wipechannel", ".wipeall"):
        wipe_t = ACTIVE_BG_TASKS.get("wipe")
        if wipe_t and not wipe_t.done():
            await client.send_message("me", "⏳ A wipe is already running! Send <code>.stop</code> first if you want to cancel it.", parse_mode="HTML")
            raise events.StopPropagation
        include_index = "--include-index" in arg.lower()
        clean_arg = re.sub(r"--include-index", "", arg, flags=re.I).strip()
        if cmd == ".wipechannel":
            if not clean_arg:
                await client.send_message("me", "Usage: <code>.wipechannel &lt;channel_name_or_id&gt;</code>", parse_mode="HTML")
                raise events.StopPropagation
            ms = await resolve_dialog_or_channel(clean_arg)
            if not ms:
                await client.send_message("me", f"⚠️ Channel not found: <code>{_esc_html(clean_arg)}</code>", parse_mode="HTML")
                raise events.StopPropagation
            targets = [(int(ms[0][1]), ms[0][2])]
        else:
            ich = SERIES_INDEX_CHANNEL or load_all_channels_from_db().get("series_index", 0)
            targets = [(int(r[0]), r[1] or str(r[0])) for r in get_all_registered_storage_channels(include_disabled=False)]
            if include_index and ich:
                targets.append((int(ich), "Series Index Cards"))

        tok = hashlib.sha1(f"wipe:{time.time()}:{len(targets)}".encode()).hexdigest()[:6].upper()
        PENDING_WIPE_CONFIRM = {"token": tok, "targets": targets, "include_index": include_index, "expires_at": time.time() + 90.0}
        preview = ", ".join(f"<code>{_esc_html(n)}</code>" for _, n in targets[:10]) + (f" (+{len(targets) - 10} more)" if len(targets) > 10 else "")
        await client.send_message(
            "me",
            f"⚠️ <b>CONFIRM CHANNEL WIPE (IRREVERSIBLE)</b>\n"
            f"• <b>Targets ({len(targets)}):</b> {preview}\n"
            f"• <b>Index/Posters:</b> <code>{'INCLUDED' if include_index else 'PROTECTED'}</code>\n\n"
            f"Send <code>.confirmwipe {tok}</code> within <b>90s</b> or <code>.cancelwipe</code>.",
            parse_mode="HTML",
        )
        raise events.StopPropagation

    if cmd == ".confirmwipe":
        if not PENDING_WIPE_CONFIRM or time.time() > PENDING_WIPE_CONFIRM["expires_at"]:
            PENDING_WIPE_CONFIRM = None
            await client.send_message("me", "⚠️ No active wipe confirmation (or expired).", parse_mode="HTML")
            raise events.StopPropagation
        if arg.strip().upper() != PENDING_WIPE_CONFIRM["token"]:
            await client.send_message("me", "⛔ Invalid confirmation token.", parse_mode="HTML")
            raise events.StopPropagation
        plan = PENDING_WIPE_CONFIRM
        PENDING_WIPE_CONFIRM = None
        status_msg = await client.send_message(
            "me",
            f"🧹 <b>Starting Wipe of <code>{len(plan['targets'])}</code> channel(s)...</b>",
            parse_mode="HTML",
        )
        async def _run_wipe():
            try:
                chunks = await _execute_channel_wipe(
                    plan["targets"],
                    include_index=plan["include_index"],
                    status_msg=status_msg,
                )
                for chunk in chunks:
                    await client.send_message("me", chunk, parse_mode="HTML")
            except asyncio.CancelledError:
                await client.send_message("me", "🛑 <b>Channel wipe stopped.</b>", parse_mode="HTML")
            except Exception as e:
                await client.send_message("me", f"⚠️ <b>Channel Wipe Crashed:</b> <code>{_esc_html(redact_secrets(e)[:300])}</code>", parse_mode="HTML")
        _register_bg_task("wipe", _run_wipe())
        raise events.StopPropagation

    if cmd == ".cancelwipe":
        PENDING_WIPE_CONFIRM = None
        await client.send_message("me", "✅ Channel wipe canceled.", parse_mode="HTML")
        raise events.StopPropagation

    if cmd == ".resetclicks":
        conn = sqlite3.connect("storage_index.db", timeout=30.0)
        if arg.strip():
            tslug = make_slug_key(normalize_title_key(arg))
            cur = conn.execute("DELETE FROM clicked_bot_buttons WHERE title_slug=?", (tslug,))
            msg_r = f"♻️ Cleared <code>{cur.rowcount}</code> clicked button record(s) for <code>{_esc_html(arg)}</code>."
        else:
            cur = conn.execute("DELETE FROM clicked_bot_buttons")
            msg_r = f"♻️ Cleared all <code>{cur.rowcount}</code> clicked button record(s)."
        conn.commit()
        conn.close()
        await client.send_message("me", msg_r, parse_mode="HTML")
        raise events.StopPropagation


    if cmd in (".cmdhelp", ".help"):
        await client.send_message("me", ADV_CMD_HELP, parse_mode="HTML")
        raise events.StopPropagation

    if cmd in (".status", ".stat"):
        await client.send_message("me", build_live_status_text(), parse_mode="HTML")
        raise events.StopPropagation

    if cmd in (".stop", ".stopall", ".cancelall"):
        await client.send_message("me", await _stop_everything_now(), parse_mode="HTML")
        raise events.StopPropagation

    if cmd in (".queue", ".q"):
        await client.send_message("me", build_queue_text(), parse_mode="HTML")
        raise events.StopPropagation

    if cmd in (".qtop", ".topqueue", ".topq"):
        if not arg:
            await client.send_message("me", "Usage: <code>.qtop accused</code> or <code>.qtop ozark s1 1080p</code>", parse_mode="HTML")
            raise events.StopPropagation
        p = _parse_advanced_target_args(arg)
        nt_want = normalize_title_key(p["title"])
        moved = None
        remaining = deque()
        for item in list(TITLE_QUEUE):
            c = item[0] if isinstance(item, tuple) else item
            ct_i = normalize_title_key(c.get("title", "") if isinstance(c, dict) else str(c))
            if moved is None and (ct_i == nt_want or nt_want in ct_i):
                moved = item
            else:
                remaining.append(item)
        TITLE_QUEUE.clear()
        TITLE_QUEUE.extend(remaining)
        if moved is not None:
            TITLE_QUEUE.appendleft(moved)
            msg_txt = f"⬆️ <b>Moved to #1 (Top of Queue):</b> <code>{p['title']}</code>"
        else:
            TITLE_QUEUE.appendleft((
                {
                    "raw": arg, "title": p["title"], "year": extract_year_from_text(arg),
                    "media_type": "series" if (p["seasons"] or p["episodes"]) else None,
                    "seasons": p["seasons"], "season": p["season"], "episodes": p["episodes"],
                    "quality_pref": p["quality_pref"], "all_qualities": not bool(p["quality_pref"]), "manual": True
                }, True
            ))
            msg_txt = f"⚡ <b>Added to #1 (Top of Queue):</b> <code>{p['title']}</code>"
        asyncio.create_task(process_queue())
        await client.send_message("me", msg_txt, parse_mode="HTML")
        raise events.StopPropagation

    if cmd in (".qdel", ".qremove"):
        if not arg:
            await client.send_message("me", "Usage: <code>.qdel 2</code> or <code>.qdel ozark</code>", parse_mode="HTML")
            raise events.StopPropagation
        items_list = list(TITLE_QUEUE)
        removed_lbl = ""
        if arg.isdigit():
            idx = int(arg) - 1
            if 0 <= idx < len(items_list):
                rem_item = items_list.pop(idx)
                c = rem_item[0] if isinstance(rem_item, tuple) else rem_item
                removed_lbl = c.get("title", str(c)) if isinstance(c, dict) else str(c)
        else:
            nt = normalize_title_key(arg)
            for idx, it in enumerate(items_list):
                c = it[0] if isinstance(it, tuple) else it
                t = c.get("title", str(c)) if isinstance(c, dict) else str(c)
                if nt in normalize_title_key(t):
                    items_list.pop(idx)
                    removed_lbl = t
                    break
        TITLE_QUEUE.clear()
        TITLE_QUEUE.extend(items_list)
        await client.send_message(
            "me",
            f"🗑️ <b>Removed from Queue:</b> <code>{removed_lbl}</code>" if removed_lbl else f"⚠️ No queue item matching <code>{arg}</code>.",
            parse_mode="HTML"
        )
        raise events.StopPropagation

    if cmd == ".qskip":
        global SKIP_CURRENT_TITLE
        SKIP_CURRENT_TITLE = True
        await client.send_message("me", "⏭️ <b>Skipping current active download...</b>", parse_mode="HTML")
        raise events.StopPropagation

    if cmd == ".qclear":
        cnt = len(TITLE_QUEUE)
        TITLE_QUEUE.clear()
        await client.send_message("me", f"🧹 <b>Cleared <code>{cnt}</code> waiting item(s) from Queue.</b>", parse_mode="HTML")
        raise events.StopPropagation

    if cmd in (".tvget", ".webget", ".hlget", ".chget", ".bothget", ".animeget"):
        if not arg:
            await client.send_message(
                "me",
                "<b>Channel Crawler Usage:</b>\n"
                "• <b>TV Series Home:</b> <code>.tvget age 18</code> | <code>.tvget all</code>\n"
                "• <b>TV/WEB Series Index:</b> <code>.webget the cage</code> | <code>.webget all</code>\n"
                "• <b>All Anime Home:</b> <code>.animeget 3d girlfriend</code> | <code>.animeget all</code>\n"
                "• <b>Both TV Channels:</b> <code>.chget age 18</code> | <code>.chget all</code>",
                parse_mode="HTML",
            )
            raise events.StopPropagation
        src_map = {
            ".tvget": "tvhome",
            ".webget": "web",
            ".hlget": "web",
            ".chget": "both",
            ".bothget": "both",
            ".animeget": "anime",
        }
        skind = src_map[cmd]
        p = _parse_advanced_target_args(arg)
        t_filt = "" if p["title"].lower() in ("all", "*") else p["title"]
        await client.send_message(
            "me",
            f"🔎 <b>{skind.upper()} Crawl:</b> <code>{t_filt or 'ALL SHOWS'}</code>"
            + (f" ({', '.join(f'S{s:02d}' for s in p['seasons'])})" if p["seasons"] else ""),
            parse_mode="HTML",
        )
        _register_bg_task(
            "chcrawl",
            run_channel_crawler(
                skind,
                title_filter=t_filt,
                force_recheck=bool(t_filt),
                target_seasons=p["seasons"],
                target_eps=p["episodes"],
            ),
        )
        raise events.StopPropagation

    if cmd in (".tvsearch", ".websearch", ".hlsearch", ".chsearch", ".bothsearch", ".animesearch"):
        if not arg:
            await client.send_message("me", f"Usage: <code>{cmd} age 18</code>", parse_mode="HTML")
            raise events.StopPropagation
        skind = (
            "tvhome" if cmd == ".tvsearch"
            else "web" if cmd in (".websearch", ".hlsearch")
            else "anime" if cmd == ".animesearch"
            else "both"
        )
        hits = await _chcrawl_collect_catalog(skind, title_filter=arg)
        if not hits:
            await client.send_message(
                "me",
                f"⚠️ No links found in <code>{skind.upper()}</code> for <code>{arg}</code>.",
                parse_mode="HTML",
            )
        else:
            msg_lines = [f"🔍 <b>{skind.upper()} Matches for <code>{arg}</code> ({len(hits)}):</b>"] + [
                f"• [{h.get('source_kind', '?').upper()}] <b>{h['title']}</b> — <code>{h['url']}</code>"
                for h in hits[:15]
            ]
            await client.send_message("me", "\n".join(msg_lines), parse_mode="HTML")
        raise events.StopPropagation

    if cmd == ".chget":
        if not arg:
            await client.send_message("me", "Usage: <code>.chget ozark</code> or <code>.chget accused s1</code> or <code>.chget accused s1-s2</code>", parse_mode="HTML")
            raise events.StopPropagation
        p = _parse_advanced_target_args(arg)
        await client.send_message("me", f"🔎 <b>Channel Crawl:</b> <code>{p['title']}</code>" + (f" ({', '.join(f'S{s:02d}' for s in p['seasons'])})" if p["seasons"] else ""), parse_mode="HTML")
        _register_bg_task("chcrawl", run_channel_crawler("all", title_filter=p["title"], force_recheck=True, target_seasons=p["seasons"], target_eps=p["episodes"]))
        raise events.StopPropagation

    if cmd == ".chrefill":
        if not arg:
            await client.send_message("me", "Usage: <code>.chrefill accused</code> or <code>.chrefill all</code>", parse_mode="HTML")
            raise events.StopPropagation
        p = _parse_advanced_target_args(arg)
        await client.send_message("me", f"🔁 <b>Channel-Only Refill Started:</b> <code>{p['title']}</code>...", parse_mode="HTML")
        async def _run_chrefill():
            res = await refill_series_advanced(
                target_title=None if p["title"].lower() == "all" else p["title"],
                target_seasons=p["seasons"], target_eps=p["episodes"],
                scan_first=True, use_channel_resources=True, use_bot_resources=False, fill_resolutions=True
            )
            await client.send_message("me", res["summary"], parse_mode="HTML")
        _register_bg_task("refill", _run_chrefill())
        raise events.StopPropagation

    if cmd == ".chtrend":
        _register_bg_task("chcrawl", run_trending_via_channels(arg))
        raise events.StopPropagation

    if cmd == ".chsearch":
        if not arg:
            await client.send_message("me", "Usage: <code>.chsearch ozark</code>", parse_mode="HTML")
            raise events.StopPropagation
        hits = await _chcrawl_collect_catalog("all", title_filter=arg)
        if not hits:
            await client.send_message("me", f"⚠️ No links found in channel resources for <code>{arg}</code>.", parse_mode="HTML")
        else:
            msg_lines = [f"🔍 <b>Channel Matches for <code>{arg}</code> ({len(hits)}):</b>"] + [
                f"• <b>{h['title']}</b> [{h['source_kind']}] — <code>{h['url']}</code>" for h in hits[:12]
            ]
            await client.send_message("me", "\n".join(msg_lines), parse_mode="HTML")
        raise events.StopPropagation

    if cmd == ".chstatus":
        await client.send_message("me", get_chcrawl_status_text(), parse_mode="HTML")
        raise events.StopPropagation

    if cmd == ".chstop":
        global CHCRAWL_STOP
        CHCRAWL_STOP = True
        t = ACTIVE_BG_TASKS.pop("chcrawl", None)
        if t and not t.done():
            t.cancel()
        await client.send_message("me", "🛑 Channel crawler stopped.", parse_mode="HTML")
        raise events.StopPropagation

    if cmd == ".botget":
        if not arg:
            await client.send_message("me", "Usage: <code>.botget accused s1 1080p</code>", parse_mode="HTML")
            raise events.StopPropagation
        p = _parse_advanced_target_args(arg)
        TITLE_QUEUE.append((
            {
                "raw": arg, "title": p["title"], "year": extract_year_from_text(arg),
                "media_type": "series" if (p["seasons"] or p["episodes"]) else None,
                "seasons": p["seasons"], "season": p["season"], "episodes": p["episodes"],
                "quality_pref": p["quality_pref"], "all_qualities": not bool(p["quality_pref"]), "manual": True
            }, True
        ))
        asyncio.create_task(process_queue())
        await client.send_message("me", f"🤖 <b>Queued to Resource Bots:</b> <code>{p['title']}</code> (Position #{len(TITLE_QUEUE)})", parse_mode="HTML")
        raise events.StopPropagation

    if cmd == ".botrefill":
        if not arg:
            await client.send_message("me", "Usage: <code>.botrefill accused s2</code> or <code>.botrefill all</code>", parse_mode="HTML")
            raise events.StopPropagation
        p = _parse_advanced_target_args(arg)
        await client.send_message("me", f"🤖 <b>Bot-Only Refill Started:</b> <code>{p['title']}</code>...", parse_mode="HTML")
        async def _run_botrefill():
            res = await refill_series_advanced(
                target_title=None if p["title"].lower() == "all" else p["title"],
                target_seasons=p["seasons"], target_eps=p["episodes"],
                scan_first=True, use_channel_resources=False, use_bot_resources=True, fill_resolutions=True
            )
            await client.send_message("me", res["summary"], parse_mode="HTML")
        _register_bg_task("refill", _run_botrefill())
        raise events.StopPropagation

    if cmd == ".bottrend":
        asyncio.create_task(run_trending_via_bots(arg))
        raise events.StopPropagation

    if cmd == ".bots":
        sb = get_configured_search_bots()
        db = [f"@{b['username']}" for b in BOT_POOL if b.get("username")]
        await client.send_message(
            "me",
            f"🤖 <b>Active Bot Resources</b>\n"
            f"• <b>Delivery Bots:</b> {', '.join(db) or 'None'}\n"
            f"• <b>Search Bot Pool:</b> {', '.join(f'@{x}' for x in sb) or 'None'}\n"
            f"• <b>Channel Sources:</b> <code>TV_Series_Index</code>, <code>TVSeries_Home</code>, <code>All_Anime_Home</code>",
            parse_mode="HTML"
        )
        raise events.StopPropagation

    if cmd == ".refill":
        target_arg = arg or "all"
        p = _parse_advanced_target_args(target_arg)
        is_all = p["title"].lower() in ("all", "*", "")
        await client.send_message(
            "me",
            f"🔁 <b>3-Tier Advanced Refill Started:</b> <code>{'ALL SERIES (1st→Last)' if is_all else p['title']}</code>\n"
            f"<i>Scope: Missing Episodes + 480p/720p/1080p (x264/x265, Multi/Dual + Sub) • Zero Duplicates</i>",
            parse_mode="HTML"
        )
        async def _run_full_refill():
            res = await refill_series_advanced(
                target_title=None if is_all else p["title"],
                target_seasons=p["seasons"], target_eps=p["episodes"],
                scan_first=True, use_channel_resources=True, use_bot_resources=True, fill_resolutions=True
            )
            await client.send_message("me", res["summary"], parse_mode="HTML")
        _register_bg_task("refill", _run_full_refill())
        raise events.StopPropagation

    if cmd == ".rebuild":
        low_a = arg.lower()
        fresh = "fresh" in low_a or "reset" in low_a
        cards_only = "card" in low_a or "norefill" in low_a
        await client.send_message(
            "me",
            f"📺 <b>Fast Full-Storage Series Index Rebuild (16:9 Landscape)...</b>"
            + (" <i>(Cards only)</i>" if cards_only else " <i>(Cards + 1st→Last Auto-Refill)</i>"),
            parse_mode="HTML"
        )
        async def _run_rebuild():
            try:
                res = await rebuild_series_index_channel(refill_missing=not cards_only, force_recreate_all=fresh)
                await client.send_message("me", res["summary"], parse_mode="HTML")
            except Exception as e:
                await client.send_message("me", f"⚠️ <b>Rebuild Crashed:</b> <code>{redact_secrets(e)[:300]}</code>", parse_mode="HTML")
        _register_bg_task("rebuild", _run_rebuild())
        raise events.StopPropagation

    if cmd == ".azindex":
        handle_azindex_command(f".azindex {arg}".strip())
        raise events.StopPropagation

    if cmd == ".delcard":
        if not arg:
            await client.send_message("me", "Usage: <code>.delcard one piece</code>", parse_mode="HTML")
            raise events.StopPropagation
        await client.send_message("me", await delete_series_card_only(arg), parse_mode="HTML")
        raise events.StopPropagation

    if cmd == ".delcards":
        if arg.lower() in ("empty", "clean", "broken"):
            await client.send_message("me", await purge_empty_series_cards(), parse_mode="HTML")
        else:
            await client.send_message("me", "Usage: <code>.delcards empty</code>", parse_mode="HTML")
        raise events.StopPropagation

    if cmd == ".delseries":
        if not arg:
            await client.send_message("me", "Usage: <code>.delseries accused</code> or <code>.delseries accused s2</code>", parse_mode="HTML")
            raise events.StopPropagation
        await client.send_message("me", await delete_series_complete(arg), parse_mode="HTML")
        raise events.StopPropagation

    if cmd in (".franchise", ".franchises", ".fran", ".collection"):
        global FRANCHISE_STOP
        low_a = arg.lower().strip()
        if not low_a or low_a == "help":
            await client.send_message(
                "me",
                "🏆 <b>Advanced Franchise Downloader</b>\n"
                "• <code>.franchise &lt;name&gt;</code> — Download Part 1 → latest released date (all qualities) &amp; auto-track\n"
                "• <code>.franchise &lt;name&gt; until 2025-12-31</code> — Download released entries up to a custom date\n"
                "• <code>.franchise &lt;name&gt; preview</code> — Preview chronological list &amp; storage status without queueing\n"
                "• <code>.franchise &lt;name&gt; 1080p</code> — Download specific quality only\n"
                "• <code>.franchise auto [2024] [8]</code> — Auto-discover trending franchises &amp; queue all released parts\n"
                "• <code>.franchise list</code> — Show tracked franchises &amp; last released date\n"
                "• <code>.franchise check</code> — Re-check all tracked franchises for new releases right now\n"
                "• <code>.franchise untrack &lt;name&gt;</code> — Stop auto-tracking a franchise",
                parse_mode="HTML",
            )
            raise events.StopPropagation

        if low_a == "stop":
            FRANCHISE_STOP = True
            await client.send_message("me", "🛑 Stopping franchise discovery.", parse_mode="HTML")
            raise events.StopPropagation

        if low_a == "list":
            conn = sqlite3.connect("storage_index.db", timeout=30.0)
            rows = conn.execute(
                "SELECT franchise_name, last_released_date, total_released, total_upcoming, auto_track "
                "FROM tracked_franchises ORDER BY franchise_name ASC"
            ).fetchall()
            conn.close()
            if not rows:
                await client.send_message("me", "ℹ️ No tracked franchises yet. Try <code>.franchise saw</code> or <code>.franchise mcu</code>.", parse_mode="HTML")
            else:
                lines = [f"🏆 <b>Tracked Franchises ({len(rows)}):</b>"] + [
                    f"• {'🟢' if r[4] else '⚪'} <b>{_esc_html(r[0])}</b> — <code>{r[2]}</code> released (last: <code>{r[1] or '-'}</code>) | <code>{r[3]}</code> upcoming"
                    for r in rows[:30]
                ]
                await client.send_message("me", "\n".join(lines), parse_mode="HTML")
            raise events.StopPropagation

        if low_a == "check":
            await client.send_message("me", "🔎 <b>Checking all tracked franchises for new releases up to today...</b>", parse_mode="HTML")
            async def _run_fchk():
                rep = await check_tracked_franchises_for_new_releases(notify_if_none=True)
                if rep and not rep.startswith("🏆"):
                    await client.send_message("me", rep, parse_mode="HTML")
            _register_bg_task("franchise_check", _run_fchk())
            raise events.StopPropagation

        if low_a.startswith("untrack "):
            tgt = make_slug_key(arg.split(None, 1)[1].strip())
            conn = sqlite3.connect("storage_index.db", timeout=30.0)
            cur = conn.execute("UPDATE tracked_franchises SET auto_track=0 WHERE franchise_key=? OR lower(franchise_name) LIKE ?", (tgt, f"%{arg.split(None, 1)[1].strip().lower()}%"))
            conn.commit()
            conn.close()
            await client.send_message("me", f"✅ Untracked <code>{cur.rowcount}</code> franchise(s).", parse_mode="HTML")
            raise events.StopPropagation

        if low_a.startswith(("auto", "trending")):
            toks = low_a.split()
            yr_from = next((int(t) for t in toks if re.fullmatch(r"20[1-3]\d", t)), 2024)
            cnt = next((int(t) for t in toks if t.isdigit() and 1 <= int(t) <= 20), 8)
            q_m = re.search(r"\b(480p|720p|1080p)\b", low_a, re.I)
            await client.send_message("me", f"🏆 <b>Auto-Discovering Trending Movie Franchises ({yr_from}–{current_utc_date_str()})...</b>", parse_mode="HTML")
            async def _run_fauto():
                rep = await discover_and_queue_trending_franchises(from_year=yr_from, max_franchises=cnt, quality_pref=q_m.group(1) if q_m else None)
                await client.send_message("me", rep, parse_mode="HTML")
            _register_bg_task("franchise_auto", _run_fauto())
            raise events.StopPropagation

        # Parse optional: "until YYYY-MM-DD", "preview", quality ("480p"/"720p"/"1080p"), "notrack"
        dry = bool(re.search(r"\b(?:preview|list|check)\b", low_a))
        auto_tr = not bool(re.search(r"\b(?:notrack|no-track)\b", low_a))
        m_until = re.search(r"\b(?:until|till|upto)\s+(\d{4}-\d{2}-\d{2})\b", arg, re.I)
        cutoff = m_until.group(1) if m_until else current_utc_date_str()
        m_qual = re.search(r"\b(480p|720p|1080p)\b", arg, re.I)
        q_pref = m_qual.group(1) if m_qual else None

        clean_fq = re.sub(r"\b(?:until|till|upto)\s+\d{4}-\d{2}-\d{2}\b", " ", arg, flags=re.I)
        clean_fq = re.sub(r"\b(?:preview|notrack|no-track|480p|720p|1080p)\b", " ", clean_fq, flags=re.I)
        clean_fq = re.sub(r"\s+", " ", clean_fq).strip()

        await client.send_message("me", f"🔎 <b>Resolving Franchise:</b> <code>{_esc_html(clean_fq)}</code> (till <code>{cutoff}</code>)...", parse_mode="HTML")
        async def _run_fran():
            res = await queue_franchise_movies(clean_fq, cutoff_date=cutoff, quality_pref=q_pref, auto_track=auto_tr, dry_run=dry)
            await client.send_message("me", res["summary"], parse_mode="HTML")
        _register_bg_task("franchise", _run_fran())
        raise events.StopPropagation

    if cmd == ".syncweb":
        global WEBSYNC_STOP
        low_arg = arg.lower().strip()
        if low_arg == "stop":
            WEBSYNC_STOP = True
            await client.send_message("me", "🛑 Stopping web sync after current batch...", parse_mode="HTML")
            raise events.StopPropagation
        if low_arg == "arcs":
            _register_bg_task("websync", sync_arcs_to_web(silent=False))
            raise events.StopPropagation
        do_reset = low_arg in ("reset", "all", "full")

        async def _run_syncweb_and_arcs():
            await sync_mirror_to_web(reset_first=do_reset, silent=False)
            if not WEBSYNC_STOP:
                await sync_arcs_to_web(silent=True)

        _register_bg_task("websync", _run_syncweb_and_arcs())
        raise events.StopPropagation



FRANCHISE_STOP = False
FRANCHISE_TARGET_BUCKETS = {"480P_X264", "720P_X264", "720P_X265", "1080P_X264", "1080P_X265"}

# Multi-collection / studio-universe hubs (any other franchise resolves dynamically via TMDB /search/collection + belongs_to_collection)
FRANCHISE_UNIVERSE_SPECS = {
    "mcu": {"name": "Marvel Cinematic Universe", "companies": "420"},
    "marvel": {"name": "Marvel Cinematic Universe", "companies": "420"},
    "marvel cinematic universe": {"name": "Marvel Cinematic Universe", "companies": "420"},
    "dcu": {"name": "DC Universe", "companies": "9993|128064|429"},
    "dc": {"name": "DC Universe", "companies": "9993|128064|429"},
    "dc universe": {"name": "DC Universe", "companies": "9993|128064|429"},
    "middle earth": {"name": "Middle-earth (LOTR & The Hobbit)", "collections": [119, 121938]},
    "lord of the rings": {"name": "Middle-earth (LOTR & The Hobbit)", "collections": [119, 121938]},
    "conjuring": {"name": "The Conjuring Universe", "collections": [313086, 402074, 968052]},
    "conjuring universe": {"name": "The Conjuring Universe", "collections": [313086, 402074, 968052]},
    "spider-man": {"name": "Spider-Man (All Film Series)", "collections": [556, 125574, 531241, 573436]},
    "spiderman": {"name": "Spider-Man (All Film Series)", "collections": [556, 125574, 531241, 573436]},
    "monsterverse": {"name": "MonsterVerse (Godzilla & Kong)", "collections": [535313, 1280074]},
    "wizarding world": {"name": "Wizarding World (Harry Potter & Fantastic Beasts)", "collections": [1241, 435259]},
    "harry potter": {"name": "Wizarding World (Harry Potter & Fantastic Beasts)", "collections": [1241, 435259]},
}

async def _tmdb_api_get_json(session: aiohttp.ClientSession, path: str, timeout: int = 8):
    """Supports both TMDB v3 api_key and v4 Bearer Read Access Token."""
    if not TMDB_API_KEY:
        return None
    is_bearer = TMDB_API_KEY.startswith("eyJ") or len(TMDB_API_KEY) > 45
    sep = "&" if "?" in path else "?"
    url = f"https://api.themoviedb.org/3{path}" + ("" if is_bearer else f"{sep}api_key={quote_plus(TMDB_API_KEY)}")
    headers = {"Accept": "application/json"}
    if is_bearer:
        headers["Authorization"] = f"Bearer {TMDB_API_KEY}"
    async with TMDB_SEMAPHORE:
        try:
            async with session.get(url, headers=headers, timeout=timeout) as r:
                if r.status == 200:
                    return await r.json()
        except Exception:
            pass
    return None

async def resolve_franchise_catalog(query: str, cutoff_date: str = None) -> dict:
    """
    Resolves ANY movie franchise or universe dynamically via TMDB up to `cutoff_date` (default: today UTC).
    Returns released movies sorted Part 1 -> latest released date, plus upcoming sequels separately.
    """
    q_raw = re.sub(r"\s+", " ", (query or "").strip())
    cutoff = cutoff_date if (cutoff_date and re.fullmatch(r"\d{4}-\d{2}-\d{2}", cutoff_date)) else current_utc_date_str()
    if not q_raw or not TMDB_API_KEY:
        return {"ok": False, "error": "Missing query or TMDB_API_KEY", "released": [], "upcoming": []}

    q_low = q_raw.lower().strip()
    collection_ids = []
    franchise_name = q_raw.title()
    raw_parts = []

    async with aiohttp.ClientSession() as session:
        uni = FRANCHISE_UNIVERSE_SPECS.get(q_low)
        if uni:
            franchise_name = uni["name"]
            if uni.get("collections"):
                collection_ids.extend(uni["collections"])
            if uni.get("companies"):
                # Discover every released movie for the universe company chronologically (all pages)
                for pg in range(1, 8):
                    d = await _tmdb_api_get_json(
                        session,
                        f"/discover/movie?with_companies={quote_plus(uni['companies'])}"
                        f"&sort_by=primary_release_date.asc&include_adult=false&vote_count.gte=15&page={pg}",
                    )
                    res_list = (d or {}).get("results") or []
                    if not res_list:
                        break
                    raw_parts.extend(res_list)
                    if pg >= int((d or {}).get("total_pages") or 1):
                        break
        else:
            # 1. Search TMDB official collections directly (e.g., "Saw", "Scream", "Fast & Furious", "John Wick")
            cs = await _tmdb_api_get_json(session, f"/search/collection?query={quote_plus(q_raw)}&include_adult=false&language=en-US")
            c_hits = (cs or {}).get("results") or []
            if c_hits:
                best_c = max(c_hits, key=lambda x: score_title_match(x.get("name", ""), q_raw))
                if score_title_match(best_c.get("name", ""), q_raw) >= 55.0 or len(c_hits) == 1:
                    collection_ids.append(int(best_c["id"]))
                    franchise_name = re.sub(r"\s*Collection$", "", best_c.get("name") or q_raw, flags=re.I).strip()

            # 2. Also resolve via movie -> belongs_to_collection (handles single-entry queries like "Tokyo Drift" or "Iron Man")
            if not collection_ids:
                ms = await _tmdb_api_get_json(session, f"/search/movie?query={quote_plus(q_raw)}&include_adult=false&language=en-US")
                for m_hit in ((ms or {}).get("results") or [])[:5]:
                    mid = m_hit.get("id")
                    if not mid:
                        continue
                    det = await _tmdb_api_get_json(session, f"/movie/{mid}?language=en-US")
                    btc = (det or {}).get("belongs_to_collection")
                    if isinstance(btc, dict) and btc.get("id"):
                        collection_ids.append(int(btc["id"]))
                        franchise_name = re.sub(r"\s*Collection$", "", btc.get("name") or q_raw, flags=re.I).strip()
                        break

        # Fetch all parts from every resolved collection_id
        for cid in dict.fromkeys(collection_ids):
            cd = await _tmdb_api_get_json(session, f"/collection/{cid}?language=en-US")
            if cd and cd.get("parts"):
                if len(collection_ids) == 1 and cd.get("name"):
                    franchise_name = re.sub(r"\s*Collection$", "", cd["name"], flags=re.I).strip()
                raw_parts.extend(cd["parts"])

    if not raw_parts:
        return {"ok": False, "error": f"No TMDB franchise/collection found for '{q_raw}'.", "released": [], "upcoming": []}

    seen_tmdb, released, upcoming = set(), [], []
    for p in raw_parts:
        tid = p.get("id")
        title = (p.get("title") or p.get("original_title") or "").strip()
        if not tid or tid in seen_tmdb or not title:
            continue
        seen_tmdb.add(tid)
        rel = (p.get("release_date") or "").strip()
        yr = int(rel[:4]) if (len(rel) >= 4 and rel[:4].isdigit()) else None
        entry = {
            "tmdb_id": int(tid),
            "title": title,
            "year": yr,
            "release_date": rel or "TBA",
            "rating": round(float(p.get("vote_average") or 0), 1),
        }
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", rel) and rel <= cutoff:
            released.append(entry)
        else:
            upcoming.append(entry)

    # TMDB collection parts are unsorted; sort strictly chronologically (Part 1 -> latest released date)
    released.sort(key=lambda x: (x["release_date"], x["tmdb_id"]))
    upcoming.sort(key=lambda x: (x["release_date"] if x["release_date"] != "TBA" else "9999-12-31", x["tmdb_id"]))

    return {
        "ok": True,
        "franchise_key": make_slug_key(franchise_name),
        "franchise_name": franchise_name,
        "collection_ids": list(dict.fromkeys(collection_ids)),
        "cutoff_date": cutoff,
        "last_released_date": released[-1]["release_date"] if released else "",
        "released": released,
        "upcoming": upcoming,
    }

def _save_tracked_franchise(cat_data: dict, query_seed: str, auto_track: bool = True):
    conn = sqlite3.connect("storage_index.db", timeout=30.0)
    conn.execute(
        "INSERT OR REPLACE INTO tracked_franchises "
        "(franchise_key, franchise_name, collection_ids_json, query_seed, last_released_date, "
        "total_released, total_upcoming, auto_track, last_checked_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
        (
            cat_data["franchise_key"],
            cat_data["franchise_name"],
            json.dumps(cat_data.get("collection_ids") or []),
            query_seed,
            cat_data.get("last_released_date") or "",
            len(cat_data.get("released") or []),
            len(cat_data.get("upcoming") or []),
            1 if auto_track else 0,
            time.time(),
        ),
    )
    conn.commit()
    conn.close()

def _is_movie_already_queued(clean_t: str, year=None) -> bool:
    for item in list(TITLE_QUEUE):
        c = item[0] if isinstance(item, tuple) else item
        if isinstance(c, dict):
            if normalize_title_key(c.get("title", "")) == clean_t and (not year or not c.get("year") or int(c["year"]) == int(year)):
                return True
    return False

async def queue_franchise_movies(
    query: str,
    cutoff_date: str = None,
    quality_pref: str = None,
    auto_track: bool = True,
    dry_run: bool = False,
) -> dict:
    """Queues every released movie in a franchise chronologically up to `cutoff_date` (skipping complete ones in storage)."""
    cat = await resolve_franchise_catalog(query, cutoff_date=cutoff_date)
    if not cat.get("ok"):
        return {"ok": False, "summary": f"⚠️ {cat.get('error', 'Franchise lookup failed.')}"}

    _save_tracked_franchise(cat, query, auto_track=auto_track)

    queued, complete_stored, partial_refill = [], [], []
    want_res = extract_resolution_tag(quality_pref or "", "") if quality_pref else ""

    for mv in cat["released"]:
        ct = normalize_title_key(mv["title"])
        slug = make_slug_key(ct)
        have_b = {v["variant_key"] for v in get_available_movie_variants(slug)}
        if want_res:
            need_b = {b for b in FRANCHISE_TARGET_BUCKETS if b.startswith(f"{want_res}_")} - have_b
        else:
            need_b = FRANCHISE_TARGET_BUCKETS - have_b

        if not need_b:
            complete_stored.append(mv)
            continue

        if have_b:
            partial_refill.append(mv)

        if not dry_run and not _is_movie_already_queued(ct, mv["year"]):
            TITLE_QUEUE.append((
                {
                    "raw": f"{mv['title']} {mv['year'] or ''}".strip(),
                    "title": mv["title"],
                    "year": mv["year"],
                    "media_type": "movie",
                    "quality_pref": quality_pref,
                    "all_qualities": not bool(quality_pref),
                    "franchise": cat["franchise_name"],
                    "manual": True,
                },
                True,
            ))
            queued.append(mv)

    if queued and not dry_run and not CURRENT_PIPELINE_ACTIVE:
        asyncio.create_task(process_queue())

    rel_lines = []
    for i, mv in enumerate(cat["released"], 1):
        st_ic = "✅" if mv in complete_stored else ("🔁" if mv in partial_refill else "⏳")
        rel_lines.append(f"  {i}. {st_ic} <code>{_esc_html(mv['title'])}</code> ({mv['release_date']})")

    up_lines = [
        f"  • 🗓️ <code>{_esc_html(u['title'])}</code> ({u['release_date']})"
        for u in cat["upcoming"][:5]
    ]

    summary = (
        f"🏆 <b>Franchise: {_esc_html(cat['franchise_name'])}</b>\n"
        f"• <b>Cutoff Date:</b> <code>{cat['cutoff_date']}</code> | <b>Last Released:</b> <code>{cat['last_released_date'] or 'None'}</code>\n"
        f"• <b>Released:</b> <code>{len(cat['released'])}</code> | <b>Complete in Vault:</b> <code>{len(complete_stored)}</code> | "
        f"<b>{'Would Queue' if dry_run else 'Queued'}:</b> <code>{len(queued) if not dry_run else len(cat['released']) - len(complete_stored)}</code>"
        + (f" (<code>{len(partial_refill)}</code> quality refill)" if partial_refill else "")
        + f"\n• <b>Auto-Track New Releases:</b> <code>{'ON' if auto_track else 'OFF'}</code>\n\n"
        + "<b>Chronological Release Order:</b>\n" + "\n".join(rel_lines[:25])
        + (f"\n<i>...and {len(rel_lines) - 25} more</i>" if len(rel_lines) > 25 else "")
        + ("\n\n<b>Upcoming (Auto-Queued on Release Date):</b>\n" + "\n".join(up_lines) if up_lines else "")
    )
    return {"ok": True, "queued": len(queued), "complete": len(complete_stored), "upcoming": len(cat["upcoming"]), "summary": summary}

async def discover_and_queue_trending_franchises(from_year: int = 2024, max_franchises: int = 8, quality_pref: str = None) -> str:
    """Autonomously discovers trending/popular movie franchises (from_year..today) missing from storage and queues Part 1 -> latest released."""
    global FRANCHISE_STOP
    FRANCHISE_STOP = False
    if not TMDB_API_KEY:
        return "⚠️ TMDB_API_KEY is required for franchise discovery."

    today = current_utc_date_str()
    discovered_cols = {}
    async with aiohttp.ClientSession() as session:
        endpoints = [
            "/trending/movie/week?language=en-US",
            f"/discover/movie?primary_release_date.gte={int(from_year)}-01-01&primary_release_date.lte={today}&sort_by=popularity.desc&vote_count.gte=80&page=1",
            f"/discover/movie?primary_release_date.gte={int(from_year)}-01-01&primary_release_date.lte={today}&sort_by=popularity.desc&vote_count.gte=80&page=2",
        ]
        seen_mids = set()
        for ep in endpoints:
            if FRANCHISE_STOP or len(discovered_cols) >= max_franchises * 2:
                break
            d = await _tmdb_api_get_json(session, ep)
            for m in ((d or {}).get("results") or []):
                mid = m.get("id")
                if not mid or mid in seen_mids:
                    continue
                seen_mids.add(mid)
                det = await _tmdb_api_get_json(session, f"/movie/{mid}?language=en-US")
                btc = (det or {}).get("belongs_to_collection")
                if isinstance(btc, dict) and btc.get("id") and int(btc["id"]) not in discovered_cols:
                    cname = re.sub(r"\s*Collection$", "", btc.get("name") or "", flags=re.I).strip()
                    if cname:
                        discovered_cols[int(btc["id"])] = cname
                if len(discovered_cols) >= max_franchises * 2:
                    break

    if not discovered_cols:
        return "⚠️ No trending movie franchises discovered right now."

    lines = [f"🏆 <b>Auto-Discovered Movie Franchises ({from_year}–{today})</b>"]
    added_franchises, total_queued = 0, 0
    for cid, cname in discovered_cols.items():
        if FRANCHISE_STOP or added_franchises >= max_franchises:
            break
        res = await queue_franchise_movies(cname, cutoff_date=today, quality_pref=quality_pref, auto_track=True, dry_run=False)
        if res.get("ok") and res.get("queued", 0) > 0:
            added_franchises += 1
            total_queued += res["queued"]
            lines.append(f"• <b>{_esc_html(cname)}</b>: queued <code>{res['queued']}</code> missing | <code>{res['complete']}</code> already complete")
        await asyncio.sleep(0.4)

    lines.append(f"\n🏁 <b>Queued <code>{total_queued}</code> movie(s) across <code>{added_franchises}</code> franchise(s).</b>")
    return "\n".join(lines)

async def check_tracked_franchises_for_new_releases(notify_if_none: bool = False) -> str:
    """Checks all auto-tracked franchises and queues any newly released movie (release_date <= today) missing from storage."""
    conn = sqlite3.connect("storage_index.db", timeout=30.0)
    rows = conn.execute(
        "SELECT franchise_key, franchise_name, query_seed FROM tracked_franchises WHERE auto_track=1 ORDER BY last_checked_at ASC"
    ).fetchall()
    conn.close()
    if not rows:
        return "ℹ️ No tracked franchises yet. Add one with <code>.franchise &lt;name&gt;</code>."

    today = current_utc_date_str()
    new_hits = []
    for _fkey, fname, qseed in rows:
        res = await queue_franchise_movies(qseed or fname, cutoff_date=today, auto_track=True, dry_run=False)
        if res.get("ok") and res.get("queued", 0) > 0:
            new_hits.append(f"• <b>{_esc_html(fname)}</b>: <code>+{res['queued']}</code> queued")
        await asyncio.sleep(0.5)

    if new_hits:
        msg = f"🏆 <b>Tracked Franchise Update ({today})</b>\n" + "\n".join(new_hits)
        await client.send_message("me", msg, parse_mode="HTML")
        return msg
    if notify_if_none:
        return f"✅ All <code>{len(rows)}</code> tracked franchise(s) are up to date through <code>{today}</code>."
    return ""

def get_chcrawl_status_text() -> str:
    conn = sqlite3.connect("storage_index.db")
    rows = conn.execute(
        "SELECT status, COUNT(*), COALESCE(SUM(copied_count), 0) FROM channel_crawl_state GROUP BY status"
    ).fetchall()
    conn.close()
    counts = {r[0]: (r[1], r[2]) for r in rows}
    total_files = sum(r[2] for r in rows)
    return (
        f"📊 <b>Channel Crawler Status</b>\n"
        f"• <b>Running:</b> <code>{'YES' if CHCRAWL_RUNNING else 'NO'}</code>\n"
        f"• <b>Done Shows:</b> <code>{counts.get('done', (0, 0))[0]}</code> | "
        f"<b>In Progress:</b> <code>{counts.get('in_progress', (0, 0))[0]}</code>\n"
        f"• <b>Expired / Protected:</b> <code>{counts.get('expired', (0, 0))[0]}</code> / <code>{counts.get('protected', (0, 0))[0]}</code>\n"
        f"• <b>Total Files Copied:</b> <code>{total_files}</code>\n"
        f"• <b>Private Joins Today:</b> <code>{_chcrawl_get_daily_joins()}/{CHCRAWL_MAX_PRIVATE_JOINS_PER_DAY}</code>"
    )

  
async def init_all_delivery_bots():
    global BOT_POOL
    roles = ["series", "movies", "backup"]
    async with aiohttp.ClientSession() as s:
        for i, tok in enumerate(RAW_BOT_TOKENS):
            try:
                async with s.get(f"https://api.telegram.org/bot{tok}/getMe", timeout=8) as r:
                    d = await r.json()
                    if d.get("ok"):
                        uname = d["result"].get("username", "")
                        b = {"token": tok, "username": uname, "role": roles[i] if i < 3 else "backup"}
                        BOT_POOL.append(b)
                        # Let poll_store_bot() own @Backroomstorebot so Telegram never throws 409 Conflict
                        if ENABLE_DELIVERY_POLLING and uname.lower() != STORE_BOT_USERNAME.lower() and tok != STORE_BOT_TOKEN:
                            asyncio.create_task(poll_single_delivery_bot(b))
            except Exception:
                pass
        if os.environ.get("PROMOTE_BOTS_ON_BOOT", "").strip().lower() in ("1", "true", "yes"):
            _series_chs = globals().get("SERIES_CHANNELS") or set()
            for cid in set(load_all_channels_from_db() or []):
                if MOVIES_ONLY and int(cid) in _series_chs:
                    continue
                await promote_all_bots_in_channel(cid)
                await asyncio.sleep(1.5)
        asyncio.create_task(button_repair_worker())

# ============================================================================
# 6B. @BACKROOMSTOREBOT — MULTI-FILE/SERIES BATCH UPLOADER & LIVE EDIT STUDIO
# ============================================================================
STOREBOT_BURST_BUFFER = {}   # chat_id -> {"items": [...], "timer": Task}
STOREBOT_EDIT_STATE = {}     # chat_id -> {"mode": "single"|"batch", "rec_id": str, "field": str, "panel_mid": int}
STOREBOT_RECORDS = {}        # rec_id -> record dict
STOREBOT_BATCHES = {}        # batch_id -> [rec_id, ...]
STOREBOT_PENDING_DRAFTS = {} # draft_id -> draft dict (waits for owner confirm before uploading)
STOREBOT_ACTIVE_DRAFT = {}   # chat_id -> draft_id (merges late-arriving forwarded files)

def _extract_item_info(m: dict) -> dict:
    is_vid = bool(m.get("video"))
    fobj = m.get("video") or m.get("document") or {}
    raw_fn = fobj.get("file_name") or (m.get("caption") or "Media.mkv").splitlines()[0]
    raw_cap = m.get("caption") or ""
    comb = f"{raw_fn}\n{raw_cap}"
    return {
        "msg": m,
        "msg_id": int(m.get("message_id") or 0),
        "is_vid": is_vid,
        "file_id": fobj.get("file_id") or "",
        "file_unique_id": fobj.get("file_unique_id") or "",
        "file_size": int(fobj.get("file_size") or 0),
        "raw_fn": raw_fn,
        "raw_cap": raw_cap,
        "comb": comb,
        "clean_k": normalize_title_key(extract_real_filename(raw_fn, raw_cap)),
    }

def _assign_draft_episodes(draft: dict):
    """Auto-detects and assigns collision-free SxxExx tags across 2+ files so none are skipped."""
    items = draft["items"]
    season_num = max(1, int(draft.get("season") or 1))
    start_ep = max(1, int(draft.get("start_ep") or 1))
    manual_seq = bool(draft.get("manual_seq"))

    if not draft["is_series"]:
        for it in items:
            it["ep_tag"] = "MOVIE"
        return

    parsed = []
    detected_count = 0
    for it in items:
        s_i, e_i = None, None
        ep_strict = extract_season_ep_tag(it["comb"], f"S{season_num:02d}")
        if ep_strict != "MOVIE":
            sm = re.match(r"^S(\d{2})E(\d{2,4})$", ep_strict)
            if sm:
                s_i, e_i = int(sm.group(1)), int(sm.group(2))
        if e_i is None:
            lep = detect_loose_episode_num(it["comb"], allow_unpadded=True)
            if lep is not None:
                s_i, e_i = season_num, lep
        if e_i is not None:
            detected_count += 1
        parsed.append((it, s_i, e_i))

    if detected_count >= max(1, len(items) // 2) and not manual_seq:
        parsed.sort(key=lambda x: (x[1] or season_num, x[2] if x[2] is not None else 99999, x[0]["msg_id"]))
    else:
        parsed.sort(key=lambda x: x[0]["msg_id"])

    draft["items"] = [x[0] for x in parsed]
    used_tags, next_ep = set(), start_ep
    for it, s_i, e_i in parsed:
        if not manual_seq and e_i is not None:
            cand = f"S{(s_i or season_num):02d}E{e_i:02d}"
            if cand not in used_tags:
                it["ep_tag"] = cand
                used_tags.add(cand)
                next_ep = max(next_ep, e_i + 1)
                continue
        while f"S{season_num:02d}E{next_ep:02d}" in used_tags:
            next_ep += 1
        tag = f"S{season_num:02d}E{next_ep:02d}"
        it["ep_tag"] = tag
        used_tags.add(tag)
        next_ep += 1

def _build_draft_confirm_markup(draft_id: str, draft: dict) -> dict:
    cnt = len(draft["items"])
    switch_lbl = "🎬 Switch to Movie" if draft["is_series"] else "📺 Switch to Series"
    rows = [
        [{"text": f"✅ Confirm & Upload ({cnt} file{'s' if cnt != 1 else ''})", "callback_data": f"sb_go:{draft_id}", "style": "success"}],
        [{"text": switch_lbl, "callback_data": f"sb_mode:{draft_id}"}, {"text": "📂 Channel", "callback_data": f"sb_dch:{draft_id}"}],
        [{"text": "✏️ Edit Title", "callback_data": f"sb_ded:{draft_id}:title"}, {"text": "📅 Edit Year", "callback_data": f"sb_ded:{draft_id}:year"}],
    ]
    if draft["is_series"]:
        rows.append([
            {"text": f"📺 Season ({draft['season']})", "callback_data": f"sb_ded:{draft_id}:season"},
            {"text": f"🔢 Start Ep ({draft['start_ep']})", "callback_data": f"sb_ded:{draft_id}:start_ep"},
        ])
    rows.append([
        {"text": "🔄 Re-Fetch TMDB", "callback_data": f"sb_dtmdb:{draft_id}"},
        {"text": "❌ Cancel", "callback_data": f"sb_dcancel:{draft_id}", "style": "danger"},
    ])
    return {"inline_keyboard": rows}

import html

def _format_draft_preview(draft: dict) -> str:
    m = draft["meta"]
    items = draft["items"]
    mode_lbl = f"📺 SERIES ({len(items)} files)" if draft["is_series"] else f"🎬 MOVIE ({len(items)} file{'s' if len(items) != 1 else ''})"
    tags = [it["ep_tag"] for it in items]
    tag_range = f"{tags[0]} → {tags[-1]}" if (draft["is_series"] and len(tags) >= 2) else (tags[0] if tags else "MOVIE")
    preview_lines = []
    for i, it in enumerate(items[:6], 1):
        safe_fn = html.escape(str(it["raw_fn"])[:36])
        preview_lines.append(f"  {i}. <code>{html.escape(it['ep_tag'])}</code> — <code>{safe_fn}</code>")
    if len(items) > 6:
        preview_lines.append(f"  <i>...and {len(items) - 6} more file(s)</i>")

    safe_title = html.escape(str(m.get("public_title") or "Unknown"))
    safe_genres = html.escape(str(m.get("genres") or "N/A"))
    safe_rating = html.escape(str(m.get("rating") or "N/A"))
    safe_cat = html.escape(str(draft.get("cat") or "other").upper())

    return (
        f"📥 <b>Confirm Before Forwarding to Channel</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Detected:</b> <code>{mode_lbl}</code>\n"
        f"• <b>Title:</b> <code>{safe_title}</code> ({m.get('year') or 'N/A'})\n"
        f"• <b>Tags:</b> <code>{html.escape(tag_range)}</code>\n"
        f"• <b>Genre:</b> <code>{safe_genres}</code> | ⭐ <code>{safe_rating}</code>\n"
        f"• <b>Target Channel:</b> <code>{safe_cat}</code>\n\n"
        f"<b>Files Queue:</b>\n" + "\n".join(preview_lines) + "\n\n"
        f"👇 <i>Nothing has been forwarded yet. Review or edit, then tap Confirm:</i>"
    )


async def _send_draft_panel_safe(session: aiohttp.ClientSession, tok: str, chat_id: int, did: str, draft: dict, replace_mid: int = 0) -> dict:
    """Sends (or replaces) the confirmation panel with automatic fallback if style/HTML fails."""
    text = _format_draft_preview(draft)
    markup = _build_draft_confirm_markup(did, draft)

    if replace_mid:
        await _bot_api_post(session, tok, "deleteMessage", {"chat_id": chat_id, "message_id": replace_mid})

    res = await _bot_api_post(session, tok, "sendMessage", {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "reply_markup": json.dumps(markup)
    })
    if not res.get("ok"):
        plain_kb = [[{k: v for k, v in b.items() if k != "style"} for b in row] for row in markup["inline_keyboard"]]
        res = await _bot_api_post(session, tok, "sendMessage", {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "reply_markup": json.dumps({"inline_keyboard": plain_kb})
        })
    if not res.get("ok"):
        err = html.escape(str(res.get("description") or "Unknown Bot API error")[:250])
        await _bot_api_post(session, tok, "sendMessage", {
            "chat_id": chat_id,
            "text": f"⚠️ <b>Failed to render confirmation card:</b> <code>{err}</code>",
            "parse_mode": "HTML"
        })
    return res



def _is_store_owner(user_id: int) -> bool:
    if STORE_BOT_OWNER_IDS:
        return int(user_id) in STORE_BOT_OWNER_IDS
    return ME_USER_ID is not None and int(user_id) == int(ME_USER_ID)

def _build_edit_studio_markup(rec_id: str) -> dict:
    return {"inline_keyboard": [
        [{"text": "✏️ Title", "callback_data": f"sb_ed:{rec_id}:title"}, {"text": "📅 Year", "callback_data": f"sb_ed:{rec_id}:year"}],
        [{"text": "🎭 Genre", "callback_data": f"sb_ed:{rec_id}:genres"}, {"text": "⭐ Rating", "callback_data": f"sb_ed:{rec_id}:rating"}],
        [{"text": "🗣 Language", "callback_data": f"sb_ed:{rec_id}:language"}, {"text": "⏱ Duration", "callback_data": f"sb_ed:{rec_id}:runtime"}],
        [{"text": "📺 Season/Ep", "callback_data": f"sb_ed:{rec_id}:ep_tag"}, {"text": "🎞 Quality/Specs", "callback_data": f"sb_ed:{rec_id}:quality"}],
        [{"text": "🎙 Audio/Dub", "callback_data": f"sb_ed:{rec_id}:audio"}, {"text": "📝 Custom Caption", "callback_data": f"sb_ed:{rec_id}:raw_cap"}],
        [{"text": "📂 Move Channel", "callback_data": f"sb_mv:{rec_id}"}, {"text": "🖼 Send Poster", "callback_data": f"sb_ed:{rec_id}:poster"}],
        [{"text": "🔄 Re-Fetch TMDB", "callback_data": f"sb_tmdb:{rec_id}"}, {"text": "🗑 Delete Post", "callback_data": f"sb_del:{rec_id}"}],
        [{"text": "✅ Done", "callback_data": f"sb_done:{rec_id}"}]
    ]}

def _build_batch_edit_markup(batch_id: str, rec_ids: list) -> dict:
    rows = [
        [{"text": "✏️ Batch Title (All)", "callback_data": f"sb_bed:{batch_id}:title"}, {"text": "📅 Batch Year (All)", "callback_data": f"sb_bed:{batch_id}:year"}],
        [{"text": "📺 Batch Season (All)", "callback_data": f"sb_bed:{batch_id}:season"}, {"text": "📂 Move All to Channel", "callback_data": f"sb_bmv:{batch_id}"}],
        [{"text": "🔄 Re-Fetch TMDB (All)", "callback_data": f"sb_btmdb:{batch_id}"}, {"text": "🗑 Delete Batch", "callback_data": f"sb_bdel:{batch_id}"}]
    ]
    for rid in rec_ids[:10]:
        r = STOREBOT_RECORDS.get(rid)
        if r:
            rows.append([{"text": f"🛠 Edit: {r['meta']['public_title'][:20]} [{r['ep_tag']}]", "callback_data": f"sb_open:{rid}"}])
    rows.append([{"text": "✅ Done", "callback_data": f"sb_done:{batch_id}"}])
    return {"inline_keyboard": rows}

def _format_studio_status(rec: dict) -> str:
    m = rec["meta"]
    mode_lbl = "Raw Amharic" if rec.get("amharic_raw") else ("Amharic Dubbed" if rec.get("amharic_dubbed") else ("Hindi Dubbed" if rec.get("hindi_dubbed") else "Standard"))
    return (
        f"🛠 <b>Live Manual Edit Studio</b>\n"
        f"• <b>Title:</b> <code>{m.get('public_title')}</code> ({m.get('year') or 'N/A'})\n"
        f"• <b>Tag:</b> <code>{rec['ep_tag']}</code> | <b>Mode:</b> <code>{mode_lbl}</code>\n"
        f"• <b>Genre:</b> <code>{m.get('genres') or 'N/A'}</code> | ⭐ <code>{m.get('rating') or 'N/A'}</code>\n"
        f"• <b>Lang:</b> <code>{m.get('language') or 'N/A'}</code> | <b>Dur:</b> <code>{m.get('runtime') or 'N/A'}</code>\n"
        f"• <b>Channel:</b> <code>{rec.get('cat', rec['channel_id'])}</code> | <b>Msg:</b> <code>{rec['msg_id']}</code>\n\n"
        f"👇 <i>Tap any option below to edit live inside the channel:</i>"
    )

async def _apply_live_channel_edit(session: aiohttp.ClientSession, tok: str, rec: dict) -> bool:
    """Edits the live channel post caption in real time and syncs SQLite + FTS5 + Series Index."""
    if rec.get("custom_caption") is not None:
        cap = rec["custom_caption"]
    elif rec.get("amharic_raw"):
        cap = rec.get("raw_cap", "")
    else:
        cap = build_final_caption(
            rec["raw_fn"], rec["raw_cap"], rec["meta"], rec["file_size"], rec["ep_tag"], amharic_dubbed=rec.get("amharic_dubbed", False)
        )
    res = await _bot_api_post(session, tok, "editMessageCaption", {
        "chat_id": rec["channel_id"],
        "message_id": rec["msg_id"],
        "caption": cap,
        "parse_mode": "HTML",
        "reply_markup": json.dumps(GREEN_BOT_API_MARKUP)
    })
    ok = bool(res.get("ok") or "not modified" in (res.get("description") or "").lower())
    if ok:
        comb = f"{rec['raw_fn']}\n{cap}"
        rt = extract_resolution_tag(comb, "HD") or "HD"
        at = 2 if (rec.get("amharic_dubbed") or rec.get("hindi_dubbed")) else extract_audio_tier(comb)
        b_key, _, _ = canonical_quality_bucket(extract_movie_variant_key(comb, rt, at), rt)
        vk = b_key if b_key != "STANDARD" else rt
        record_indexed_file(rec["channel_id"], rec["msg_id"], rec["meta"]["public_title"], rec["ep_tag"], rt, vk, at, rec["raw_fn"])
        conn = sqlite3.connect("storage_index.db")
        conn.execute(
            "UPDATE media_mirror SET clean_title=?, ep_tag=?, res_tag=?, variant_key=?, caption=? WHERE channel_id=? AND msg_id=?",
            (normalize_title_key(rec["meta"]["public_title"]), rec["ep_tag"], rt, vk, cap[:1500], rec["channel_id"], rec["msg_id"])
        )
        conn.commit()
        conn.close()
        if rec["ep_tag"] != "MOVIE":
            await update_series_index_card(rec["meta"], rec["ep_tag"])
    return ok

async def _refresh_draft_metadata(draft: dict, keep_title: bool = False):
    first = draft["items"][0]
    comb = first["comb"]
    is_amh_dub = bool(re.search(r"በትርጉም|ትርጉም|hindi_amharic|amharic\s*dub", comb, re.I))
    is_hin_dub = bool(re.search(r"\b(?:hindi\s*dub(?:bed)?|hin\s*dub|dubbed\s*in\s*hindi)\b", comb, re.I))
    is_amh_raw = bool(re.search(r"[\u1200-\u137F]", comb) and not is_amh_dub and not is_hin_dub and not draft["is_series"])
    draft["amharic_dubbed"], draft["hindi_dubbed"], draft["amharic_raw"] = is_amh_dub, is_hin_dub, is_amh_raw

    title_seed = (draft["meta"].get("public_title") if keep_title else "") or first["clean_k"]
    if not title_seed or title_seed == "unknown":
        title_seed = first["raw_fn"].rsplit(".", 1)[0]
    yr_seed = draft["meta"].get("year") if keep_title else extract_year_from_text(comb)
    ftype = "series" if draft["is_series"] else "movie"

    if is_amh_raw:
        meta = {"public_title": title_seed, "title": normalize_title_key(title_seed), "year": yr_seed, "genres": "Amharic", "rating": "", "language": "am", "runtime": "", "is_series": False}
    elif is_amh_dub or is_hin_dub:
        meta = await fetch_exact_dub_meta(title_seed, yr_seed, force_type=ftype)
    else:
        meta = await fetch_meta(title_seed, yr_seed, force_type=ftype)

    if keep_title and draft["meta"].get("public_title"):
        meta["public_title"] = draft["meta"]["public_title"]
        meta["title"] = normalize_title_key(meta["public_title"])
    if keep_title and draft["meta"].get("year"):
        meta["year"] = draft["meta"]["year"]
    meta["is_series"] = bool(draft["is_series"])
    draft["meta"] = meta

    if not draft.get("channel_locked"):
        cat = "amharic" if is_amh_raw else detect_category(first["raw_fn"], first["raw_cap"], meta, amharic_dubbed=is_amh_dub)
        draft["cat"] = cat
        draft["dest_ch"] = await get_or_create_genre_channel(cat)

async def _process_storebot_burst(session: aiohttp.ClientSession, tok: str, chat_id: int):
    """Collects forwarded files, shows immediate feedback, and safely posts the confirmation card."""
    try:
        await asyncio.sleep(3.5)
        entry = STOREBOT_BURST_BUFFER.pop(chat_id, None)
        if not entry or not entry["items"]:
            return

        new_items = [_extract_item_info(m) for m in entry["items"] if (m.get("video") or m.get("document"))]
        new_items = [x for x in new_items if x["file_id"]]
        if not new_items:
            return

        wait_res = await _bot_api_post(session, tok, "sendMessage", {
            "chat_id": chat_id,
            "text": f"⏳ <b>Received <code>{len(new_items)}</code> file(s).</b> Fetching metadata...",
            "parse_mode": "HTML"
        })
        wait_mid = (wait_res.get("result") or {}).get("message_id", 0)

        existing_did = STOREBOT_ACTIVE_DRAFT.get(chat_id)
        if existing_did and existing_did in STOREBOT_PENDING_DRAFTS:
            draft = STOREBOT_PENDING_DRAFTS[existing_did]
            seen_mids = {x["msg_id"] for x in draft["items"]}
            for x in new_items:
                if x["msg_id"] not in seen_mids:
                    draft["items"].append(x)
                    seen_mids.add(x["msg_id"])
            if len(draft["items"]) >= 2 and not draft.get("mode_locked"):
                draft["is_series"] = True
                await _refresh_draft_metadata(draft, keep_title=draft.get("title_locked", False))
            _assign_draft_episodes(draft)

            old_mid = draft.get("panel_mid", 0)
            if old_mid:
                await _bot_api_post(session, tok, "deleteMessage", {"chat_id": chat_id, "message_id": old_mid})
            sent = await _send_draft_panel_safe(session, tok, chat_id, existing_did, draft, replace_mid=wait_mid)
            if sent.get("ok"):
                draft["panel_mid"] = sent["result"]["message_id"]
            else:
                STOREBOT_PENDING_DRAFTS.pop(existing_did, None)
                STOREBOT_ACTIVE_DRAFT.pop(chat_id, None)
            return

        any_ep_sig = any(
            extract_season_ep_tag(x["comb"], "S01") != "MOVIE"
            or detect_loose_episode_num(x["comb"], allow_unpadded=True) is not None
            for x in new_items
        )
        first_season = 1
        for x in new_items:
            sm = re.search(r"\bS(?:eason)?[\s\-]*0*(\d{1,2})\b", x["comb"], re.I)
            if sm:
                first_season = int(sm.group(1))
                break

        is_series = bool(len(new_items) >= 2 or any_ep_sig)
        did = hashlib.sha1(f"draft:{chat_id}:{time.time()}".encode()).hexdigest()[:10]
        draft = {
            "draft_id": did, "chat_id": chat_id, "items": new_items,
            "is_series": is_series, "season": first_season, "start_ep": 1,
            "manual_seq": False, "mode_locked": False, "title_locked": False, "channel_locked": False,
            "meta": {"public_title": "", "title": "", "year": None, "genres": "", "rating": "", "language": "", "runtime": ""},
            "cat": "series" if is_series else "other", "dest_ch": 0, "panel_mid": 0,
            "amharic_dubbed": False, "hindi_dubbed": False, "amharic_raw": False,
        }
        await _refresh_draft_metadata(draft, keep_title=False)
        _assign_draft_episodes(draft)

        sent = await _send_draft_panel_safe(session, tok, chat_id, did, draft, replace_mid=wait_mid)
        if sent.get("ok"):
            draft["panel_mid"] = sent["result"]["message_id"]
            STOREBOT_PENDING_DRAFTS[did] = draft
            STOREBOT_ACTIVE_DRAFT[chat_id] = did
    except asyncio.CancelledError:
        raise
    except Exception as e:
        err_txt = html.escape(redact_secrets(str(e))[:300])
        print(f"⚠️ _process_storebot_burst crashed: {err_txt}")
        await _bot_api_post(session, tok, "sendMessage", {
            "chat_id": chat_id,
            "text": f"⚠️ <b>StoreBot batch error:</b>\n<code>{err_txt}</code>",
            "parse_mode": "HTML"
        })


async def _execute_confirmed_storebot_draft(session: aiohttp.ClientSession, tok: str, chat_id: int, draft: dict):
    """Forwards/uploads ALL files in the confirmed draft into the target channel cleanly."""
    items = draft["items"]
    is_series = draft["is_series"]
    meta_base = dict(draft["meta"])
    dest_ch = draft["dest_ch"] or await get_or_create_genre_channel(draft["cat"])
    cat_name = draft["cat"].upper()
    is_amh_dub = draft.get("amharic_dubbed", False)
    is_hin_dub = draft.get("hindi_dubbed", False)
    is_amh_raw = draft.get("amharic_raw", False)

    status_msg = await _bot_api_post(session, tok, "sendMessage", {
        "chat_id": chat_id,
        "text": f"⚡ <b>Uploading confirmed batch of <code>{len(items)}</code> file(s) to <code>{cat_name}</code>...</b>",
        "parse_mode": "HTML"
    })
    status_mid = (status_msg.get("result") or {}).get("message_id")

    uploaded_rids, skipped_dups, series_cards_to_update, seen_in_batch = [], 0, {}, set()

    for it in items:
        file_id, f_uid, is_vid = it["file_id"], it["file_unique_id"], it["is_vid"]
        raw_fn, raw_cap, fsize, comb = it["raw_fn"], it["raw_cap"], it["file_size"], it["comb"]
        ep_tag = it["ep_tag"] if is_series else "MOVIE"

        if f_uid and f_uid in seen_in_batch:
            skipped_dups += 1
            continue
        if f_uid:
            seen_in_batch.add(f_uid)

        # In multi-file Movie mode (if title not locked), fetch per-file movie metadata
        if not is_series and len(items) >= 2 and not draft.get("title_locked"):
            item_meta = await fetch_meta(it["clean_k"] or raw_fn, extract_year_from_text(comb), force_type="movie")
            item_cat = draft["cat"] if draft.get("channel_locked") else detect_category(raw_fn, raw_cap, item_meta, amharic_dubbed=is_amh_dub)
            item_dest = dest_ch if draft.get("channel_locked") else await get_or_create_genre_channel(item_cat)
        else:
            item_meta, item_cat, item_dest = dict(meta_base), draft["cat"], dest_ch

        rt = extract_resolution_tag(comb, "HD") or "HD"
        at = 2 if (is_amh_dub or is_hin_dub) else extract_audio_tier(comb)
        b_key, _, _ = canonical_quality_bucket(extract_movie_variant_key(comb, rt, at), rt)
        vk = ("AMH_DUB_" if is_amh_dub else ("AMH_" if is_amh_raw else "")) + (b_key if b_key != "STANDARD" else rt)

        method = "sendVideo" if is_vid else "sendDocument"
        key_field = "video" if is_vid else "document"

        if is_amh_raw:
            sent = await _bot_api_post(session, tok, method, {
                "chat_id": item_dest, key_field: file_id, "caption": raw_cap,
                "reply_markup": json.dumps(GREEN_BOT_API_MARKUP)
            })
        else:
            final_cap = build_final_caption(raw_fn, raw_cap, item_meta, fsize, ep_tag, amharic_dubbed=is_amh_dub)
            if is_amh_dub and not is_series and item_meta.get("poster_url"):
                await _bot_api_post(session, tok, "sendPhoto", {
                    "chat_id": item_dest, "photo": item_meta["poster_url"],
                    "caption": f"🎬 <b>{item_meta['public_title']}</b>" + (f" ({item_meta['year']})" if item_meta.get("year") else "") + "\n🎙️ <b>Amharic Dubbed (በትርጉም)</b>",
                    "parse_mode": "HTML"
                })
                await asyncio.sleep(0.4)
            sent = await _bot_api_post(session, tok, method, {
                "chat_id": item_dest, key_field: file_id, "caption": final_cap,
                "parse_mode": "HTML", "reply_markup": json.dumps(GREEN_BOT_API_MARKUP)
            })

        if sent.get("ok") and (sent.get("result") or {}).get("message_id"):
            smid = sent["result"]["message_id"]
            record_indexed_file(item_dest, smid, item_meta["public_title"], ep_tag, rt, vk, at, raw_fn)
            conn = sqlite3.connect("storage_index.db")
            _flush_mirror_and_index(conn, [(item_dest, smid, str(f_uid or file_id), fsize, "video" if is_vid else "document", raw_fn, raw_cap[:1500], normalize_title_key(item_meta["public_title"]), ep_tag, rt, vk, at, int(time.time()))])
            conn.close()
            if ep_tag != "MOVIE":
                series_cards_to_update[make_slug_key(item_meta["public_title"])] = (item_meta, ep_tag)

            rid = hashlib.sha1(f"{item_dest}:{smid}:{time.time()}".encode()).hexdigest()[:10]
            STOREBOT_RECORDS[rid] = {
                "channel_id": item_dest, "msg_id": smid, "file_id": file_id, "is_vid": is_vid,
                "meta": item_meta, "ep_tag": ep_tag, "raw_fn": raw_fn, "raw_cap": raw_cap,
                "file_size": fsize, "amharic_dubbed": is_amh_dub, "hindi_dubbed": is_hin_dub,
                "amharic_raw": is_amh_raw, "cat": item_cat.upper()
            }
            uploaded_rids.append(rid)
        await asyncio.sleep(0.55)

    for _, (smeta, sep) in series_cards_to_update.items():
        await update_series_index_card({**smeta, "is_series": True}, sep)

    if status_mid:
        await _bot_api_post(session, tok, "deleteMessage", {"chat_id": chat_id, "message_id": status_mid})

    if len(uploaded_rids) == 1:
        rid = uploaded_rids[0]
        rec = STOREBOT_RECORDS[rid]
        await _bot_api_post(session, tok, "sendMessage", {
            "chat_id": chat_id,
            "text": f"✅ <b>Uploaded to <code>{rec['cat']}</code>!</b>\n\n{_format_studio_status(rec)}",
            "parse_mode": "HTML",
            "reply_markup": json.dumps(_build_edit_studio_markup(rid))
        })
    elif uploaded_rids:
        bid = hashlib.sha1(f"batch:{chat_id}:{time.time()}".encode()).hexdigest()[:8]
        STOREBOT_BATCHES[bid] = uploaded_rids
        summary_txt = (
            f"✅ <b>Confirmed Batch Forwarded to <code>{cat_name}</code>!</b>\n"
            f"• <b>Uploaded:</b> <code>{len(uploaded_rids)}/{len(items)}</code> file(s)\n"
            + (f"• <b>Exact Duplicates Skipped:</b> <code>{skipped_dups}</code>\n" if skipped_dups else "")
            + (f"• <b>Series Index Cards Updated:</b> <code>{len(series_cards_to_update)}</code>\n" if series_cards_to_update else "")
            + "\n👇 <i>Edit the whole batch at once OR tap any file for Live Manual Edit Studio:</i>"
        )
        await _bot_api_post(session, tok, "sendMessage", {
            "chat_id": chat_id, "text": summary_txt, "parse_mode": "HTML",
            "reply_markup": json.dumps(_build_batch_edit_markup(bid, uploaded_rids))
        })
    else:
        await _bot_api_post(session, tok, "sendMessage", {"chat_id": chat_id, "text": "⚠️ No files were uploaded.", "parse_mode": "HTML"})


async def poll_store_bot():
    """Owns @Backroomstorebot: Multi-File/Series Uploader + Live Manual Edit Studio + Reference Delivery Menus."""
    if not ENABLE_STORE_BOT:
        return
    tok = STORE_BOT_TOKEN or next((b["token"] for b in BOT_POOL if (b.get("username") or "").lower() == STORE_BOT_USERNAME.lower()), "")
    if not tok:
        print(f"ℹ️ Set STORE_BOT_TOKEN (or add @{STORE_BOT_USERNAME} token to BOT_TOKEN_*) to enable @Backroomstorebot Studio.")
        return
    buname = STORE_BOT_USERNAME
    mins = max(1, round(AUTO_DELETE_SECONDS / 60))
    offset = 0
    async with aiohttp.ClientSession() as session:
        try: await session.get(f"https://api.telegram.org/bot{tok}/deleteWebhook?drop_pending_updates=false", timeout=8)
        except Exception: pass
        while True:
            try:
                async with session.get(f"https://api.telegram.org/bot{tok}/getUpdates?offset={offset}&timeout=20", timeout=25) as resp:
                    if resp.status != 200:
                        await asyncio.sleep(4); continue
                    for upd in ((await resp.json()).get("result") or []):
                        offset = upd["update_id"] + 1

                        # 1. CALLBACK QUERIES (Delivery quality clicks + Live Edit Studio)
                        cb = upd.get("callback_query")
                        if cb:
                            uid = (cb.get("from") or {}).get("id", 0)
                            cid = ((cb.get("message") or {}).get("chat") or {}).get("id")
                            mid = (cb.get("message") or {}).get("message_id")
                            data = (cb.get("data") or "").strip()
                            if not cid: continue

                            # A. Regular user quality button click (series & movies)
                            if data.startswith(("dlq_", "arcp:", "arco:")):
                                await _handle_delivery_callback(session, tok, buname, cb, mins)
                                continue

                            # B. Owner-only Live Edit Studio controls
                            if not _is_store_owner(uid):
                                await _bot_api_post(session, tok, "answerCallbackQuery", {"callback_query_id": cb["id"], "text": "⛔ Owner only.", "show_alert": True})
                                continue
                            await _bot_api_post(session, tok, "answerCallbackQuery", {"callback_query_id": cb["id"]})

                            if data.startswith("sb_go:"):
                                did = data.split(":")[1]
                                draft = STOREBOT_PENDING_DRAFTS.pop(did, None)
                                if STOREBOT_ACTIVE_DRAFT.get(cid) == did:
                                    STOREBOT_ACTIVE_DRAFT.pop(cid, None)
                                if draft:
                                    await _bot_api_post(session, tok, "editMessageText", {"chat_id": cid, "message_id": mid, "text": f"✅ <b>Confirmed!</b> Forwarding <code>{len(draft['items'])}</code> file(s) to <code>{draft['cat'].upper()}</code>...", "parse_mode": "HTML"})
                                    asyncio.create_task(_execute_confirmed_storebot_draft(session, tok, cid, draft))
                                else:
                                    await _bot_api_post(session, tok, "editMessageText", {"chat_id": cid, "message_id": mid, "text": "⚠️ Draft already processed or canceled.", "parse_mode": "HTML"})
                            elif data.startswith("sb_dcancel:"):
                                did = data.split(":")[1]
                                STOREBOT_PENDING_DRAFTS.pop(did, None)
                                if STOREBOT_ACTIVE_DRAFT.get(cid) == did:
                                    STOREBOT_ACTIVE_DRAFT.pop(cid, None)
                                await _bot_api_post(session, tok, "editMessageText", {"chat_id": cid, "message_id": mid, "text": "❌ <b>Upload canceled.</b> Nothing was forwarded to any channel.", "parse_mode": "HTML"})
                            elif data.startswith("sb_dopen:"):
                                did = data.split(":")[1]
                                draft = STOREBOT_PENDING_DRAFTS.get(did)
                                if draft:
                                    await _bot_api_post(session, tok, "editMessageText", {"chat_id": cid, "message_id": mid, "text": _format_draft_preview(draft), "parse_mode": "HTML", "reply_markup": json.dumps(_build_draft_confirm_markup(did, draft))})
                            elif data.startswith("sb_mode:"):
                                did = data.split(":")[1]
                                draft = STOREBOT_PENDING_DRAFTS.get(did)
                                if draft:
                                    draft["is_series"] = not draft["is_series"]
                                    draft["mode_locked"] = True
                                    await _refresh_draft_metadata(draft, keep_title=draft.get("title_locked", False))
                                    _assign_draft_episodes(draft)
                                    await _bot_api_post(session, tok, "editMessageText", {"chat_id": cid, "message_id": mid, "text": _format_draft_preview(draft), "parse_mode": "HTML", "reply_markup": json.dumps(_build_draft_confirm_markup(did, draft))})
                            elif data.startswith("sb_dtmdb:"):
                                did = data.split(":")[1]
                                draft = STOREBOT_PENDING_DRAFTS.get(did)
                                if draft:
                                    await _refresh_draft_metadata(draft, keep_title=False)
                                    await _bot_api_post(session, tok, "editMessageText", {"chat_id": cid, "message_id": mid, "text": _format_draft_preview(draft), "parse_mode": "HTML", "reply_markup": json.dumps(_build_draft_confirm_markup(did, draft))})
                            elif data.startswith("sb_ded:"):
                                _, did, field = data.split(":")
                                STOREBOT_EDIT_STATE[cid] = {"mode": "draft", "rec_id": did, "field": field, "panel_mid": mid}
                                d_prompts = {
                                    "title": "✏️ Send the exact <b>Series/Movie Title</b> before upload:",
                                    "year": "📅 Send the <b>Year</b> (e.g. <code>2024</code>):",
                                    "season": "📺 Send the <b>Season Number</b> (e.g. <code>1</code> or <code>2</code>):",
                                    "start_ep": "🔢 Send the <b>Starting Episode Number</b> (e.g. <code>1</code> or <code>13</code>):",
                                }
                                await _bot_api_post(session, tok, "sendMessage", {"chat_id": cid, "text": d_prompts.get(field, "Send new value:"), "parse_mode": "HTML"})
                            elif data.startswith("sb_dch:"):
                                did = data.split(":")[1]
                                ckeys = sorted(load_all_channels_from_db().keys())
                                cbtns = [[{"text": f"📂 {k.upper()}", "callback_data": f"sb_dchgo:{did}:{k}"} for k in ckeys[i:i + 2]] for i in range(0, len(ckeys), 2)]
                                cbtns.append([{"text": "⬅️ Back", "callback_data": f"sb_dopen:{did}"}])
                                await _bot_api_post(session, tok, "editMessageText", {"chat_id": cid, "message_id": mid, "text": "📂 <b>Choose Target Channel Before Uploading:</b>", "parse_mode": "HTML", "reply_markup": json.dumps({"inline_keyboard": cbtns})})
                            elif data.startswith("sb_dchgo:"):
                                _, did, new_cat = data.split(":")
                                draft = STOREBOT_PENDING_DRAFTS.get(did)
                                if draft:
                                    draft["cat"] = new_cat
                                    draft["dest_ch"] = await get_or_create_genre_channel(new_cat)
                                    draft["channel_locked"] = True
                                    await _bot_api_post(session, tok, "editMessageText", {"chat_id": cid, "message_id": mid, "text": _format_draft_preview(draft), "parse_mode": "HTML", "reply_markup": json.dumps(_build_draft_confirm_markup(did, draft))})
                            elif data.startswith("sb_open:"):

                                rid = data.split(":")[1]
                                rec = STOREBOT_RECORDS.get(rid)
                                if rec:
                                    await _bot_api_post(session, tok, "editMessageText", {"chat_id": cid, "message_id": mid, "text": _format_studio_status(rec), "parse_mode": "HTML", "reply_markup": json.dumps(_build_edit_studio_markup(rid))})
                            elif data.startswith("sb_ed:"):
                                _, rid, field = data.split(":")
                                STOREBOT_EDIT_STATE[cid] = {"mode": "single", "rec_id": rid, "field": field, "panel_mid": mid}
                                prompts = {
                                    "title": "✏️ Send the exact new <b>Title</b>:",
                                    "year": "📅 Send the <b>Release Year</b> (e.g. <code>2024</code>):",
                                    "genres": "🎭 Send the <b>Genres</b> (e.g. <code>Action, Thriller</code>):",
                                    "rating": "⭐ Send the <b>Rating</b> (e.g. <code>8.4/10</code>):",
                                    "language": "🗣 Send the <b>Language code/name</b> (e.g. <code>hi</code>, <code>en</code>, <code>ko</code>, <code>am</code>):",
                                    "runtime": "⏱ Send the <b>Duration</b> (e.g. <code>2h 15m</code>):",
                                    "ep_tag": "📺 Send <b>Season/Ep</b> (e.g. <code>S02E05</code> or <code>MOVIE</code>):",
                                    "quality": "🎞 Send <b>Quality/Specs</b> (e.g. <code>1080p WEB-DL x265</code>):",
                                    "audio": "🎙 Send audio mode: <code>amharic_dub</code>, <code>hindi_dub</code>, <code>dual</code>, <code>multi</code>, <code>raw_amharic</code>, or <code>original</code>:",
                                    "raw_cap": "📝 Send the complete custom <b>HTML caption</b>:",
                                    "poster": "🖼 Send a <b>Photo</b> or <b>Image URL</b> to post as poster:"
                                }
                                await _bot_api_post(session, tok, "sendMessage", {"chat_id": cid, "text": prompts.get(field, "Send new value:"), "parse_mode": "HTML"})
                            elif data.startswith("sb_mv:"):
                                rid = data.split(":")[1]
                                ckeys = sorted(load_all_channels_from_db().keys())
                                cbtns = [[{"text": f"📂 {k.upper()}", "callback_data": f"sb_mvgo:{rid}:{k}"} for k in ckeys[i:i + 2]] for i in range(0, len(ckeys), 2)]
                                cbtns.append([{"text": "⬅️ Back", "callback_data": f"sb_open:{rid}"}])
                                await _bot_api_post(session, tok, "editMessageText", {"chat_id": cid, "message_id": mid, "text": "📂 <b>Move Post to Channel:</b>", "parse_mode": "HTML", "reply_markup": json.dumps({"inline_keyboard": cbtns})})
                            elif data.startswith("sb_mvgo:"):
                                _, rid, new_cat = data.split(":")
                                rec = STOREBOT_RECORDS.get(rid)
                                if rec:
                                    new_cid = await get_or_create_genre_channel(new_cat)
                                    cp = await _bot_api_post(session, tok, "copyMessage", {"chat_id": new_cid, "from_chat_id": rec["channel_id"], "message_id": rec["msg_id"], "reply_markup": json.dumps(GREEN_BOT_API_MARKUP)})
                                    if cp.get("ok"):
                                        await _bot_api_post(session, tok, "deleteMessage", {"chat_id": rec["channel_id"], "message_id": rec["msg_id"]})
                                        conn = sqlite3.connect("storage_index.db")
                                        conn.execute("DELETE FROM media_mirror WHERE channel_id=? AND msg_id=?", (rec["channel_id"], rec["msg_id"]))
                                        conn.execute("DELETE FROM indexed_files_v4 WHERE channel_id=? AND message_id=?", (rec["channel_id"], rec["msg_id"]))
                                        conn.commit(); conn.close()
                                        rec["channel_id"], rec["msg_id"], rec["cat"] = new_cid, cp["result"]["message_id"], new_cat.upper()
                                        await _apply_live_channel_edit(session, tok, rec)
                                    await _bot_api_post(session, tok, "editMessageText", {"chat_id": cid, "message_id": mid, "text": f"✅ Moved to <code>{new_cat.upper()}</code>!\n\n{_format_studio_status(rec)}", "parse_mode": "HTML", "reply_markup": json.dumps(_build_edit_studio_markup(rid))})
                            elif data.startswith("sb_tmdb:"):
                                rid = data.split(":")[1]
                                rec = STOREBOT_RECORDS.get(rid)
                                if rec:
                                    rec["meta"] = await (fetch_exact_dub_meta if (rec.get("amharic_dubbed") or rec.get("hindi_dubbed")) else fetch_meta)(
                                        rec["meta"]["public_title"], rec["meta"].get("year"), force_type="series" if rec["ep_tag"] != "MOVIE" else "movie"
                                    )
                                    rec.pop("custom_caption", None)
                                    await _apply_live_channel_edit(session, tok, rec)
                                    await _bot_api_post(session, tok, "editMessageText", {"chat_id": cid, "message_id": mid, "text": f"🔄 Refreshed from TMDB!\n\n{_format_studio_status(rec)}", "parse_mode": "HTML", "reply_markup": json.dumps(_build_edit_studio_markup(rid))})
                            elif data.startswith("sb_del:"):
                                rid = data.split(":")[1]
                                rec = STOREBOT_RECORDS.pop(rid, None)
                                if rec:
                                    await _bot_api_post(session, tok, "deleteMessage", {"chat_id": rec["channel_id"], "message_id": rec["msg_id"]})
                                    conn = sqlite3.connect("storage_index.db")
                                    conn.execute("DELETE FROM indexed_files_v4 WHERE channel_id=? AND message_id=?", (rec["channel_id"], rec["msg_id"]))
                                    conn.execute("DELETE FROM media_mirror WHERE channel_id=? AND msg_id=?", (rec["channel_id"], rec["msg_id"]))
                                    conn.commit(); conn.close()
                                    await _bot_api_post(session, tok, "editMessageText", {"chat_id": cid, "message_id": mid, "text": "🗑 <b>Deleted post from channel & SQLite.</b>", "parse_mode": "HTML"})
                            elif data.startswith("sb_bed:"):
                                _, bid, field = data.split(":")
                                STOREBOT_EDIT_STATE[cid] = {"mode": "batch", "rec_id": bid, "field": field, "panel_mid": mid}
                                b_prompts = {"title": "✏️ Send new <b>Title</b> for ALL files in this batch:", "year": "📅 Send new <b>Year</b> for ALL files:", "season": "📺 Send <b>Season number</b> (e.g. <code>2</code>) for ALL files:"}
                                await _bot_api_post(session, tok, "sendMessage", {"chat_id": cid, "text": b_prompts.get(field, "Send value for batch:"), "parse_mode": "HTML"})
                            elif data.startswith("sb_bmv:"):
                                bid = data.split(":")[1]
                                ckeys = sorted(load_all_channels_from_db().keys())
                                cbtns = [[{"text": f"📂 {k.upper()}", "callback_data": f"sb_bmvgo:{bid}:{k}"} for k in ckeys[i:i + 2]] for i in range(0, len(ckeys), 2)]
                                await _bot_api_post(session, tok, "editMessageText", {"chat_id": cid, "message_id": mid, "text": "📂 <b>Move Entire Batch to Channel:</b>", "parse_mode": "HTML", "reply_markup": json.dumps({"inline_keyboard": cbtns})})
                            elif data.startswith("sb_bmvgo:"):
                                _, bid, new_cat = data.split(":")
                                rids = STOREBOT_BATCHES.get(bid, [])
                                new_cid, moved = await get_or_create_genre_channel(new_cat), 0
                                for rid in rids:
                                    rec = STOREBOT_RECORDS.get(rid)
                                    if not rec: continue
                                    cp = await _bot_api_post(session, tok, "copyMessage", {"chat_id": new_cid, "from_chat_id": rec["channel_id"], "message_id": rec["msg_id"], "reply_markup": json.dumps(GREEN_BOT_API_MARKUP)})
                                    if cp.get("ok"):
                                        await _bot_api_post(session, tok, "deleteMessage", {"chat_id": rec["channel_id"], "message_id": rec["msg_id"]})
                                        rec["channel_id"], rec["msg_id"], rec["cat"] = new_cid, cp["result"]["message_id"], new_cat.upper()
                                        await _apply_live_channel_edit(session, tok, rec); moved += 1
                                    await asyncio.sleep(0.35)
                                await _bot_api_post(session, tok, "editMessageText", {"chat_id": cid, "message_id": mid, "text": f"✅ Moved <code>{moved}</code> file(s) to <code>{new_cat.upper()}</code>!", "parse_mode": "HTML", "reply_markup": json.dumps(_build_batch_edit_markup(bid, rids))})
                            elif data.startswith("sb_btmdb:"):
                                bid = data.split(":")[1]
                                rids = STOREBOT_BATCHES.get(bid, [])
                                if rids and (first := STOREBOT_RECORDS.get(rids[0])):
                                    fresh = await fetch_meta(first["meta"]["public_title"], first["meta"].get("year"), force_type="series" if first["ep_tag"] != "MOVIE" else "movie")
                                    for rid in rids:
                                        if (rec := STOREBOT_RECORDS.get(rid)):
                                            rec["meta"] = dict(fresh); rec.pop("custom_caption", None)
                                            await _apply_live_channel_edit(session, tok, rec); await asyncio.sleep(0.35)
                                await _bot_api_post(session, tok, "editMessageText", {"chat_id": cid, "message_id": mid, "text": f"🔄 Refreshed TMDB metadata across <code>{len(rids)}</code> file(s)!", "parse_mode": "HTML", "reply_markup": json.dumps(_build_batch_edit_markup(bid, rids))})
                            elif data.startswith("sb_bdel:"):
                                bid = data.split(":")[1]
                                rids = STOREBOT_BATCHES.pop(bid, [])
                                conn = sqlite3.connect("storage_index.db")
                                for rid in rids:
                                    rec = STOREBOT_RECORDS.pop(rid, None)
                                    if rec:
                                        await _bot_api_post(session, tok, "deleteMessage", {"chat_id": rec["channel_id"], "message_id": rec["msg_id"]})
                                        conn.execute("DELETE FROM indexed_files_v4 WHERE channel_id=? AND message_id=?", (rec["channel_id"], rec["msg_id"]))
                                        conn.execute("DELETE FROM media_mirror WHERE channel_id=? AND msg_id=?", (rec["channel_id"], rec["msg_id"]))
                                        await asyncio.sleep(0.25)
                                conn.commit(); conn.close()
                                await _bot_api_post(session, tok, "editMessageText", {"chat_id": cid, "message_id": mid, "text": f"🗑 <b>Deleted entire batch (<code>{len(rids)}</code> files).</b>", "parse_mode": "HTML"})
                            elif data.startswith("sb_done:"):
                                await _bot_api_post(session, tok, "editMessageText", {"chat_id": cid, "message_id": mid, "text": "✅ <b>Edits finalized & live!</b>", "parse_mode": "HTML"})
                            continue

                        # 2. INCOMING MESSAGES
                        msg = upd.get("message") or {}
                        cid, uid, umid = (msg.get("chat") or {}).get("id"), (msg.get("from") or {}).get("id", 0), msg.get("message_id")
                        if not cid: continue
                        txt = (msg.get("text") or "").strip()

                        # A. Public /start movie_... or /start season_... (Exact Reference Banner + "Choose Options :" + blue buttons ONLY)
                        if txt.startswith("/start"):
                            m_mov = re.match(r"^/start\s+movie_([a-z0-9]+)", txt, re.I)
                            if m_mov:
                                mslug = m_mov.group(1).lower()
                                mvs = get_available_movie_variants(mslug)
                                if not mvs:
                                    em = await _bot_api_post(session, tok, "sendMessage", {"chat_id": cid, "reply_to_message_id": umid, "text": "⚠️ No verified movie files found yet."})
                                    if em.get("ok"): schedule_bot_auto_delete(buname, cid, em["result"]["message_id"])
                                else:
                                    qbtns = [[{"text": v["label"], "callback_data": f"dlq_{register_delivery_cb_token(mslug, 'MOVIE', v['variant_key'], v['label'])}", "style": "primary"}] for v in mvs]
                                    mm = await _send_banner_options_menu(session, tok, buname, cid, umid, {"inline_keyboard": qbtns}, title=lookup_title_for_slug(mslug), scope_label="Movie", is_series=False)
                                    if mm.get("ok"): schedule_bot_auto_delete(buname, cid, mm["result"]["message_id"])
                                continue
                            m_s = re.match(r"^/start\s+season_([a-z0-9]+)_(S\d{2})", txt, re.I)
                            if m_s:
                                slug, sc = m_s.group(1).lower(), m_s.group(2).upper()
                                await _send_season_or_arc_menu(session, tok, buname, cid, umid, slug, sc)
                                continue
                            if _is_store_owner(uid):
                                STOREBOT_EDIT_STATE.pop(cid, None)
                                old_did = STOREBOT_ACTIVE_DRAFT.pop(cid, None)
                                if old_did:
                                    STOREBOT_PENDING_DRAFTS.pop(old_did, None)
                                await _bot_api_post(session, tok, "sendMessage", {
                                    "chat_id": cid,
                                    "text": "🎬 <b>@Backroomstorebot Studio Ready!</b>\n• Forward <b>1 or 50+ files at once</b> to auto-fetch metadata &amp; upload.\n• Send <code>/edit &lt;title&gt;</code> to live-edit any file across all 10k+ channels.",
                                    "parse_mode": "HTML"
                                })
                            continue

                        if not _is_store_owner(uid):
                            continue

                        # B. Pending Live Edit Reply (Single or Batch)
                        if cid in STOREBOT_EDIT_STATE and not (msg.get("video") or msg.get("document")):

                            st = STOREBOT_EDIT_STATE.pop(cid)
                            f, val = st["field"], txt
                            if st["mode"] == "draft":
                                did = st["rec_id"]
                                draft = STOREBOT_PENDING_DRAFTS.get(did)
                                if draft:
                                    if f == "title":
                                        draft["meta"]["public_title"] = val
                                        draft["meta"]["title"] = normalize_title_key(val)
                                        draft["title_locked"] = True
                                        await _refresh_draft_metadata(draft, keep_title=True)
                                    elif f == "year" and val.isdigit():
                                        draft["meta"]["year"] = int(val)
                                    elif f == "season" and val.isdigit():
                                        draft["season"] = max(1, int(val))
                                        draft["manual_seq"] = True
                                        _assign_draft_episodes(draft)
                                    elif f == "start_ep" and val.isdigit():
                                        draft["start_ep"] = max(1, int(val))
                                        draft["manual_seq"] = True
                                        _assign_draft_episodes(draft)
                                    sent = await _bot_api_post(session, tok, "sendMessage", {
                                        "chat_id": cid, "text": _format_draft_preview(draft), "parse_mode": "HTML",
                                        "reply_markup": json.dumps(_build_draft_confirm_markup(did, draft))
                                    })
                                    if sent.get("ok"):
                                        draft["panel_mid"] = sent["result"]["message_id"]
                            elif st["mode"] == "batch":

                                rids = STOREBOT_BATCHES.get(st["rec_id"], [])
                                for rid in rids:
                                    rec = STOREBOT_RECORDS.get(rid)
                                    if not rec: continue
                                    if f == "title": rec["meta"]["public_title"] = val; rec["meta"]["title"] = normalize_title_key(val)
                                    elif f == "year" and val.isdigit(): rec["meta"]["year"] = int(val)
                                    elif f == "season" and val.isdigit():
                                        em = re.search(r"E(\d{2,4})", rec["ep_tag"])
                                        rec["ep_tag"] = f"S{int(val):02d}E{em.group(1)}" if em else f"S{int(val):02d}E01"
                                    await _apply_live_channel_edit(session, tok, rec); await asyncio.sleep(0.35)
                                await _bot_api_post(session, tok, "sendMessage", {"chat_id": cid, "text": f"✅ Updated <code>{f}</code> across <code>{len(rids)}</code> files live!", "parse_mode": "HTML", "reply_markup": json.dumps(_build_batch_edit_markup(st["rec_id"], rids))})
                            else:
                                rec = STOREBOT_RECORDS.get(st["rec_id"])
                                if rec:
                                    if f == "title": rec["meta"]["public_title"] = val; rec["meta"]["title"] = normalize_title_key(val)
                                    elif f == "year" and val.isdigit(): rec["meta"]["year"] = int(val)
                                    elif f == "genres": rec["meta"]["genres"] = val
                                    elif f == "rating": rec["meta"]["rating"] = val
                                    elif f == "language": rec["meta"]["language"] = val.lower()[:2]
                                    elif f == "runtime": rec["meta"]["runtime"] = val
                                    elif f == "ep_tag": rec["ep_tag"] = val.upper()
                                    elif f == "quality": rec["raw_fn"] += f" {val}"
                                    elif f == "audio":
                                        lv = val.lower()
                                        rec["amharic_dubbed"] = "amharic_dub" in lv
                                        rec["amharic_raw"] = "raw_amharic" in lv
                                        rec["hindi_dubbed"] = "hindi_dub" in lv
                                        rec["raw_fn"] += f" {val}"
                                    elif f == "raw_cap": rec["custom_caption"] = val
                                    elif f == "poster":
                                        pref = (msg.get("photo")[-1]["file_id"] if msg.get("photo") else val)
                                        if pref:
                                            rec["meta"]["poster_url"] = pref
                                            await _bot_api_post(session, tok, "sendPhoto", {"chat_id": rec["channel_id"], "photo": pref, "caption": f"🎬 <b>{rec['meta']['public_title']}</b>", "parse_mode": "HTML"})
                                    if f != "poster":
                                        await _apply_live_channel_edit(session, tok, rec)
                                    await _bot_api_post(session, tok, "sendMessage", {"chat_id": cid, "text": f"✅ Updated <code>{f}</code> live!\n\n{_format_studio_status(rec)}", "parse_mode": "HTML", "reply_markup": json.dumps(_build_edit_studio_markup(st["rec_id"]))})
                            continue

                        # C. /edit <query> -> Search all 10k+ channels instantly via FTS5
                        if txt.lower().startswith("/edit "):
                            hits = search_all_channels_fts(txt[6:].strip(), limit=12)
                            if not hits:
                                await _bot_api_post(session, tok, "sendMessage", {"chat_id": cid, "text": "⚠️ No matching files found in your FTS5 index."})
                                continue
                            btns = []
                            for h in hits:
                                rid = hashlib.sha1(f"{h['channel_id']}:{h['msg_id']}".encode()).hexdigest()[:10]
                                STOREBOT_RECORDS[rid] = {
                                    "channel_id": h["channel_id"], "msg_id": h["msg_id"], "file_id": "", "is_vid": True,
                                    "meta": {"public_title": h["title"].title(), "title": h["title"], "year": extract_year_from_text(h["file_name"]), "genres": "", "rating": "", "language": "", "runtime": ""},
                                    "ep_tag": h["ep"], "raw_fn": h["file_name"], "raw_cap": "", "file_size": int(h["size_mb"] * 1048576),
                                    "amharic_dubbed": False, "hindi_dubbed": False, "amharic_raw": False, "cat": str(h["channel_id"])
                                }
                                btns.append([{"text": f"✏️ {h['title'].title()[:22]} [{h['ep']} • {h['res']}]", "callback_data": f"sb_open:{rid}"}])
                            await _bot_api_post(session, tok, "sendMessage", {"chat_id": cid, "text": "🔍 <b>Tap any file to open Live Manual Edit Studio:</b>", "parse_mode": "HTML", "reply_markup": json.dumps({"inline_keyboard": btns})})
                            continue

                        # D. Forwarded Video/Document(s) -> Buffer into Multi-File/Series Batch Uploader
                        if msg.get("video") or msg.get("document"):
                            buf = STOREBOT_BURST_BUFFER.setdefault(cid, {"items": [], "timer": None})
                            buf["items"].append(msg)
                            if buf["timer"] and not buf["timer"].done():
                                buf["timer"].cancel()
                            buf["timer"] = asyncio.create_task(_process_storebot_burst(session, tok, cid))
            except Exception:
                await asyncio.sleep(4)


# ============================================================================
# 7. STORAGE OPS, ADVANCED ZERO-DUP DEDUP, MANUAL CHECK LATEST, .SYNCBOT & .SYNCTURSO
# ============================================================================
def stage_or_register_capability(cap_name: str, description: str, python_code: str, auto_activate: bool = False) -> str:
    try: ast.parse(python_code)
    except SyntaxError as se: return f"❌ Syntax error: {se}"
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    bf = f"backups/userbot_backup_{ts}.py"
    try:
        if os.path.exists(__file__): shutil.copy2(__file__, bf)
    except Exception: pass
    with open(f"development/{cap_name}_{ts}.py", "w", encoding="utf-8") as f: f.write(python_code)
    conn = sqlite3.connect("storage_index.db")
    conn.execute("INSERT OR REPLACE INTO custom_capabilities (cap_name, description, python_code, active, version, updated_at) VALUES (?, ?, ?, ?, 1, CURRENT_TIMESTAMP)", (cap_name, description, python_code, 1 if auto_activate else 0))
    conn.execute("INSERT INTO evolution_history (change_type, summary, backup_path, status) VALUES (?, ?, ?, ?)", ("SKILL", f"{cap_name}: {description}", bf, "ACTIVE" if auto_activate else "WAITING"))
    conn.commit(); conn.close()
    if auto_activate: load_approved_capabilities()
    return f"🧬 Skill <code>{cap_name}</code> staged — send <code>.approve</code> to activate."

async def search_account_intelligence(query: str) -> str:
    hits = []
    for name, cid in list(load_all_channels_from_db().items())[:14]:
        try:
            async for m in client.iter_messages(cid, search=query, limit=5):
                fn = (m.file.name if m.file else "") or (m.text or "").splitlines()[0]
                if fn: hits.append(f"• <b>{name.upper()}:</b> <code>{fn[:65]}</code>")
                if len(hits) >= 15: break
        except Exception: pass
        if len(hits) >= 15: break
    return "\n".join(hits) if hits else f"No matching files found for <code>{query}</code>."

async def inspect_website_intelligence(target_title: str = None) -> str:
    base = (WEB_API_URL or "https://thebackroom.lol").rstrip("/")
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get(f"{base}/api/v1/search?q={quote_plus(target_title)}" if target_title else f"{base}/", timeout=8) as r:
                return f"🌐 <b>Website ({base}):</b> HTTP {r.status}" + (f"\n<code>{(await r.text())[:260]}</code>" if r.status == 200 and target_title else "")
    except Exception as e: return f"⚠️ Website error: <code>{redact_secrets(e)}</code>"

async def list_storage_files_summary(target_channel_key: str = "") -> str:
    ch_map = load_all_channels_from_db(); ck = (target_channel_key or "").strip().lower()
    scans = [(ck, ch_map[ck])] if ck in ch_map else list(ch_map.items())[:12]
    lines = ["📂 <b>Files In Storage Channels:</b>"]
    for kn, cid in scans:
        try:
            ts = []
            async for m in client.iter_messages(cid, limit=20):
                if m.video or m.document:
                    t = normalize_title_key(extract_real_filename(m.file.name if m.file else "", m.text or "")).title()
                    if t != "Unknown" and t not in ts: ts.append(t)
            if ts: lines.append(f"• <b>{kn.upper()}</b>: {', '.join(f'<code>{x}</code>' for x in ts[:8])}")
        except Exception: pass
    return "\n".join(lines) if len(lines) > 1 else "ℹ️ No video files found."

async def count_matching_media_for_delete(title: str, season: int = None, episodes: list = None, channel_key: str = None) -> tuple:
    """Instant FTS5/media_mirror match across 10k+ channels (with live Telegram fallback if mirror is still backfilling)."""
    await sync_created_channels_from_dialogs()
    cq = normalize_title_key(title)
    if not cq or cq == "unknown":
        return 0, []
    ch_map = load_all_channels_from_db()
    if channel_key and channel_key.lower() in ch_map:
        cids = [ch_map[channel_key.lower()]]
    else:
        cids = sorted(list(set(ch_map.values()) | {int(r[0]) for r in get_all_registered_storage_channels(include_disabled=False)}))
    ep_set = {int(e) for e in episodes} if episodes else None

    targets_map = {}
    if cids:
        conn = sqlite3.connect("storage_index.db")
        ph = ",".join("?" for _ in cids)
        rows = conn.execute(
            f"SELECT channel_id, msg_id, raw_filename, caption, ep_tag, file_size FROM media_mirror "
            f"WHERE channel_id IN ({ph}) AND (clean_title=? OR clean_title LIKE ?)",
            (*cids, cq, f"%{cq}%")
        ).fetchall()
        conn.close()
        for cid, mid, rfn, cap, ep, sz in rows:
            if not is_strict_title_and_year_match(f"{rfn}\n{cap}", cq):
                continue
            if season is not None:
                sm = re.match(r"^S(\d{2})E(\d{2,4})$", ep or "")
                if not sm or int(sm.group(1)) != int(season) or (ep_set is not None and int(sm.group(2)) not in ep_set):
                    continue
            elif ep_set is not None:
                sm = re.match(r"^S(\d{2})E(\d{2,4})$", ep or "")
                if not sm or int(sm.group(2)) not in ep_set:
                    continue
            targets_map.setdefault(cid, []).append((mid, sz or 0))

    if not targets_map:
        for cid in cids:
            try:
                async for m in client.iter_messages(cid, search=title, limit=250):
                    txt = f"{m.file.name if m.file else ''}\n{m.text or ''}"
                    if not is_strict_title_and_year_match(txt, cq):
                        continue
                    ep = extract_season_ep_tag(txt, "S01")
                    if season is not None:
                        sm = re.match(r"^S(\d{2})E(\d{2,4})$", ep)
                        if not sm or int(sm.group(1)) != int(season) or (ep_set is not None and int(sm.group(2)) not in ep_set):
                            continue
                    elif ep_set is not None:
                        sm = re.match(r"^S(\d{2})E(\d{2,4})$", ep)
                        if not sm or int(sm.group(2)) not in ep_set:
                            continue
                    targets_map.setdefault(cid, []).append((m.id, (m.file.size if m.file else 0) or 0))
            except Exception:
                pass

    targets = [(cid, [x[0] for x in items], sum(x[1] for x in items)) for cid, items in targets_map.items() if items]
    return sum(len(x[1]) for x in targets), targets

async def delete_targeted_media(title: str, season: int = None, episodes: list = None, channel_key: str = None, precomputed: list = None) -> str:
    """Deletes matched files from Telegram + media_mirror + indexed_files_v4 and returns a detailed per-channel report."""
    cq = normalize_title_key(title)
    if precomputed is None:
        _, precomputed = await count_matching_media_for_delete(title, season, episodes, channel_key)
    if not precomputed:
        return f"⚠️ No matching files found to delete for <code>{title}</code>."

    ch_map = load_all_channels_from_db()
    id_to_name = {v: k.upper() for k, v in ch_map.items()}
    deleted_total, freed_bytes, lines = 0, 0, [f"🗑️ <b>Detailed Delete Report — <code>{title}</code></b>"]
    conn = sqlite3.connect("storage_index.db")

    for entry in precomputed:
        cid = entry[0]
        ids = entry[1]
        sz_bytes = entry[2] if len(entry) > 2 else 0
        ch_del = 0
        for i in range(0, len(ids), 100):
            chunk = ids[i:i + 100]
            try:
                await client.delete_messages(cid, chunk)
                ch_del += len(chunk)
                conn.executemany("DELETE FROM media_mirror WHERE channel_id=? AND msg_id=?", [(cid, x) for x in chunk])
                conn.executemany("DELETE FROM indexed_files_v4 WHERE channel_id=? AND message_id=?", [(cid, x) for x in chunk])
                await asyncio.sleep(0.35)
            except FloodWaitError as fw:
                await asyncio.sleep(fw.seconds + 2)
                try:
                    await client.delete_messages(cid, chunk)
                    ch_del += len(chunk)
                    conn.executemany("DELETE FROM media_mirror WHERE channel_id=? AND msg_id=?", [(cid, x) for x in chunk])
                    conn.executemany("DELETE FROM indexed_files_v4 WHERE channel_id=? AND message_id=?", [(cid, x) for x in chunk])
                except Exception:
                    pass
            except Exception:
                pass
        deleted_total += ch_del
        freed_bytes += sz_bytes
        lines.append(f"• <b>{id_to_name.get(cid, cid)}</b>: deleted <code>{ch_del}</code> file(s)" + (f" (~<code>{sz_bytes / 1048576:.1f} MB</code>)" if sz_bytes else ""))

    slug, ep_set = make_slug_key(cq), ({int(e) for e in episodes} if episodes else None)
    if season is None and ep_set is None:
        conn.execute("DELETE FROM indexed_files_v4 WHERE clean_title=? OR slug_key=?", (cq, slug))
        conn.execute("DELETE FROM series_index_cards WHERE slug_key=?", (slug,))
        conn.execute("DELETE FROM crawler_history WHERE clean_title=?", (cq,))
    elif season is not None and ep_set is None:
        conn.execute("DELETE FROM indexed_files_v4 WHERE (clean_title=? OR slug_key=?) AND ep_tag LIKE ?", (cq, slug, f"S{int(season):02d}%"))
    else:
        for e in (ep_set or []):
            conn.execute("DELETE FROM indexed_files_v4 WHERE (clean_title=? OR slug_key=?) AND ep_tag LIKE ?", (cq, slug, f"S{int(season):02d}E{int(e):02d}" if season is not None else f"%E{int(e):02d}"))
    conn.commit()
    conn.close()

    scope = f"S{int(season):02d}" + (f" Eps {sorted(list(ep_set))}" if ep_set else "") if season is not None else "All matching files"
    lines.append(f"\n✅ <b>Total Deleted:</b> <code>{deleted_total}</code> file(s) ({scope}) | <b>Freed:</b> ~<code>{freed_bytes / 1048576:.1f} MB</code>")
    return "\n".join(lines)


async def collect_files_for_advanced_delete(channels: list = None, titles: list = None, seasons: list = None, episodes: list = None, qualities: list = None, msg_ids: list = None, purge_all: bool = False) -> tuple:
    """
    Advanced file selector — NEVER deletes channels, ONLY selects matching files/messages inside them!
    Supports: purge_all in channel(s), multiple titles together, seasons, episodes, qualities (e.g. 360p/480p), or exact msg_ids.
    """
    await sync_created_channels_from_dialogs()
    ch_map = load_all_channels_from_db()
    id_to_name = {v: k.upper() for k, v in ch_map.items()}
    ich = SERIES_INDEX_CHANNEL or ch_map.get("series_index", 0)

    if channels and not any(str(c).lower() in ("all", "*") for c in channels):
        cids = []
        for c in channels:
            ms = await resolve_dialog_or_channel(str(c))
            for m in ms:
                if m[1] not in cids:
                    cids.append(m[1])
    else:
        cids = list(dict.fromkeys([int(r[0]) for r in get_all_registered_storage_channels(include_disabled=False)] + [cid for cid in ch_map.values() if cid and cid != ich]))

    norm_titles = [normalize_title_key(t) for t in (titles or []) if normalize_title_key(t) != "unknown"]
    season_set = {int(s) for s in (seasons or []) if str(s).isdigit()}
    ep_set = {int(e) for e in (episodes or []) if str(e).isdigit()}
    qual_list = [str(q).upper().strip() for q in (qualities or []) if str(q).strip()]
    mid_set = {int(x) for x in (msg_ids or []) if str(x).isdigit()}

    if not purge_all and not norm_titles and not season_set and not ep_set and not qual_list and not mid_set:
        return 0, [], []

    targets, ch_names = [], []
    for cid in cids:
        matched_ids = []
        async for m in iter_channel_messages_safe(cid, limit=None):
            if mid_set and m.id not in mid_set:
                continue
            if purge_all and not norm_titles and not season_set and not ep_set and not qual_list and not mid_set:
                matched_ids.append(m.id)
                continue
            if not (m.video or m.document or m.photo):
                continue
            fn = (m.file.name if m.file else "") or ""
            txt = f"{fn}\n{m.text or ''}"
            if norm_titles and not any(is_strict_title_and_year_match(txt, nt) for nt in norm_titles):
                continue
            ep = extract_season_ep_tag(txt, "S01")
            if season_set:
                sm = re.match(r"^S(\d{2})E(\d{2,4})$", ep)
                if not sm or int(sm.group(1)) not in season_set:
                    continue
            if ep_set:
                sm = re.match(r"^S(\d{2})E(\d{2,4})$", ep)
                if not sm or int(sm.group(2)) not in ep_set:
                    continue
            if qual_list:
                up_txt = txt.upper()
                if not any(q in up_txt for q in qual_list):
                    continue
            matched_ids.append(m.id)
        if matched_ids:
            targets.append((cid, matched_ids))
            ch_names.append(f"{id_to_name.get(cid, str(cid))} ({len(matched_ids)})")
    return sum(len(x[1]) for x in targets), targets, ch_names

async def execute_advanced_file_delete(targets: list, purge_all: bool = False) -> str:
    """Deletes ONLY the selected messages inside channels (never deletes any channel!) & cleans SQLite."""
    deleted = 0
    conn = sqlite3.connect("storage_index.db")
    for cid, ids in targets:
        for i in range(0, len(ids), 100):
            chunk = ids[i:i + 100]
            try:
                await client.delete_messages(cid, chunk)
                deleted += len(chunk)
                if purge_all:
                    conn.execute("DELETE FROM indexed_files_v4 WHERE channel_id=?", (cid,))
                    conn.execute("DELETE FROM media_mirror WHERE channel_id=?", (cid,))
                else:
                    conn.executemany("DELETE FROM indexed_files_v4 WHERE channel_id=? AND message_id=?", [(cid, mid) for mid in chunk])
                    conn.executemany("DELETE FROM media_mirror WHERE channel_id=? AND msg_id=?", [(cid, mid) for mid in chunk])
                await asyncio.sleep(0.4)
            except FloodWaitError as fw:
                await asyncio.sleep(fw.seconds + 2)
                try:
                    await client.delete_messages(cid, chunk)
                    deleted += len(chunk)
                except Exception:
                    pass
            except Exception:
                pass
    conn.commit()
    conn.close()
    return f"🗑️ <b>Deleted <code>{deleted}</code> file(s)</b> safely inside your channel(s) (no channels deleted) and cleaned SQLite!"

async def rename_targeted_media_or_channel(target_type: str, target: str, new_name: str = None, season: int = None, episode: int = None) -> str:
    if (target_type or "").lower() == "channel":
        ms = await resolve_dialog_or_channel(target)
        if not ms: return f"⚠️ No channel matching <code>{target}</code>."
        _, cid, old = ms[0]
        try:
            await client(EditTitleRequest(channel=cid, title=new_name.strip()))
            conn = sqlite3.connect("storage_index.db")
            conn.execute("UPDATE dynamic_channels SET title=? WHERE channel_id=?", (new_name.strip(), cid))
            conn.execute("UPDATE storage_channels SET channel_title=? WHERE channel_id=?", (new_name.strip(), cid))
            conn.commit(); conn.close()
            return f"✏️ Renamed channel <code>{old}</code> ➔ <code>{new_name.strip()}</code>"
        except Exception as e: return f"⚠️ Rename failed: <code>{redact_secrets(e)}</code>"
    await sync_created_channels_from_dialogs()
    meta = await fetch_meta(new_name or target)
    if new_name: meta["public_title"] = new_name.strip()
    upd = 0
    for cid in sorted(list(set(load_all_channels_from_db().values()))):
        try:
            async for m in client.iter_messages(cid, search=target, limit=60):
                if not (m.video or m.document): continue
                fn, txt = (m.file.name if m.file else "") or "", m.text or ""
                if not is_strict_title_and_year_match(f"{fn}\n{txt}", target): continue
                ep = extract_season_ep_tag(f"{fn}\n{txt}", "S01")
                if (season is not None and not ep.startswith(f"S{int(season):02d}")) or (episode is not None and not ep.endswith(f"E{int(episode):02d}")): continue
                try: await client.edit_message(cid, m.id, build_final_caption(fn, txt, meta, m.file.size if m.file else 0, ep), buttons=INLINE_BUTTONS, parse_mode="HTML"); upd += 1; await asyncio.sleep(0.8)
                except Exception: pass
        except Exception: pass
    return f"✏️ Updated <code>{upd}</code> post(s) to <code>{meta['public_title']}</code>."

async def wipe_and_reupload_storage_channel(target_channel_str: str, redownload_from_bots: bool = False) -> str:
    await sync_created_channels_from_dialogs()
    ms = await resolve_dialog_or_channel(target_channel_str)
    if not ms: return f"⚠️ No channel matching <code>{target_channel_str}</code>."
    _, cid, fname = ms[0]; collected, titles = [], set()
    conn = sqlite3.connect("storage_index.db")
    for (ct,) in conn.execute("SELECT DISTINCT clean_title FROM indexed_files_v4 WHERE channel_id=?", (cid,)).fetchall():
        if ct and ct != "unknown": titles.add(ct)
    async for m in client.iter_messages(cid, limit=500):
        if m.video or m.document:
            tk = normalize_title_key(extract_real_filename(m.file.name if m.file else "", m.text or ""))
            if tk != "unknown": titles.add(tk)
            collected.append(m)
    conn.execute("DELETE FROM indexed_files_v4 WHERE channel_id=?", (cid,))
    conn.execute("DELETE FROM media_mirror WHERE channel_id=?", (cid,))
    conn.commit(); conn.close()
    if redownload_from_bots or not collected:
        ids = [m.id for m in collected]
        for i in range(0, len(ids), 100):
            try: await client.delete_messages(cid, ids[i:i + 100]); await asyncio.sleep(0.5)
            except Exception: pass
        for tn in sorted(list(titles)): TITLE_QUEUE.append(({"raw": tn.title(), "title": tn, "year": None, "manual": True}, True))
        if titles: asyncio.create_task(process_queue())
        return f"🗑️ Wiped <code>{fname}</code> ({len(ids)} posts) & queued <code>{len(titles)}</code> title(s)!"
    collected.reverse(); reup = 0
    for m in collected:
        try:
            fn, txt = (m.file.name if m.file else "") or "", m.text or ""; rfn = extract_real_filename(fn, txt)
            meta = await fetch_meta(rfn, extract_year_from_text(rfn))
            if meta.get("title") == "unknown": continue
            ep, rt, at = extract_season_ep_tag(f"{rfn}\n{txt}", "S01"), extract_resolution_tag(f"{rfn}\n{txt}", ""), extract_audio_tier(f"{rfn}\n{txt}")
            sent = await publish_file_with_green_buttons(cid, m.media, build_final_caption(fn or rfn, txt, meta, m.file.size if m.file else 0, ep), is_series=(ep != "MOVIE"))
            if sent:
                await client.delete_messages(cid, [m.id]); record_indexed_file(cid, sent.id, meta["public_title"], ep, rt or "STD", extract_movie_variant_key(f"{rfn}\n{txt}", rt, at), at, rfn)
                if ep != "MOVIE": await update_series_index_card(meta, ep)
                reup += 1; await asyncio.sleep(2.2)
        except Exception: pass
    return f"♻️ Re-uploaded <code>{reup}</code> files in <code>{fname}</code>!"

async def resync_files_for_website(target_query: str = None, max_items: int = 8) -> int:
    await sync_created_channels_from_dialogs()
    cq, seen, cnt = (normalize_title_key(target_query) if target_query else None), set(), 0
    for cid in list(dict.fromkeys(load_all_channels_from_db().values())):
        if cnt >= max_items: break
        try:
            kw = {"limit": 45, **({"search": target_query} if cq and cq != "unknown" else {})}
            async for m in client.iter_messages(cid, **kw):
                if cnt >= max_items: break
                if not (m.video or m.document) or (m.file and (m.file.size or 0) < MIN_VIDEO_SIZE_BYTES): continue
                fn, txt = (m.file.name if m.file else "") or "", m.text or ""; rfn = extract_real_filename(fn, txt); tk = normalize_title_key(rfn)
                if tk == "unknown" or (cq and cq not in tk and tk not in cq): continue
                ep = extract_season_ep_tag(f"{rfn}\n{txt}", "S01"); gk = f"{tk}:{ep[:3] if ep != 'MOVIE' else 'MOVIE'}"
                if not target_query and gk in seen: continue
                seen.add(gk); meta = await fetch_meta(rfn, extract_year_from_text(rfn))
                dc = await get_or_create_genre_channel(detect_category(rfn, txt, meta))
                rt, at = extract_resolution_tag(f"{rfn}\n{txt}", ""), extract_audio_tier(f"{rfn}\n{txt}")
                sent = await publish_file_with_green_buttons(dc, m.media, build_final_caption(fn or rfn, txt, meta, m.file.size if m.file else 0, ep), is_series=(ep != "MOVIE"))
                if sent:
                    await client.delete_messages(cid, [m.id]); record_indexed_file(dc, sent.id, meta["public_title"], ep, rt or "STD", extract_movie_variant_key(f"{rfn}\n{txt}", rt, at), at, rfn)
                    if ep != "MOVIE": await update_series_index_card(meta, ep, force_resend=True)
                    cnt += 1; await asyncio.sleep(2.2)
        except Exception: pass
    return cnt

async def rename_and_readjust_all_channels() -> int:
    await sync_created_channels_from_dialogs()
    fixed, ich = 0, SERIES_INDEX_CHANNEL or load_all_channels_from_db().get("series_index", 0)
    for cid in sorted(list(set(load_all_channels_from_db().values()))):
        if cid == ich: continue
        try:
            async for m in client.iter_messages(cid, limit=45):
                if not (m.video or m.document) or (m.file and (m.file.size or 0) < MIN_VIDEO_SIZE_BYTES): continue
                fn, txt = (m.file.name if m.file else "") or "", m.text or ""; rfn = extract_real_filename(fn, txt)
                if normalize_title_key(rfn) == "unknown": continue
                meta = await fetch_meta(rfn, extract_year_from_text(rfn)); pub = meta.get("public_title") or ""
                cch = await get_or_create_genre_channel(detect_category(rfn, txt, meta))
                if cid != cch or "🎬" not in txt or (pub and pub.lower() not in txt.lower()):
                    ep, rt, at = extract_season_ep_tag(f"{rfn}\n{txt}", "S01"), extract_resolution_tag(f"{rfn}\n{txt}", ""), extract_audio_tier(f"{rfn}\n{txt}")
                    sent = await publish_file_with_green_buttons(cch, m.media, build_final_caption(fn or rfn, txt, meta, m.file.size if m.file else 0, ep), is_series=(ep != "MOVIE"))
                    if sent: await client.delete_messages(cid, [m.id]); record_indexed_file(cch, sent.id, pub, ep, rt or "STD", extract_movie_variant_key(f"{rfn}\n{txt}", rt, at), at, rfn); fixed += 1; await asyncio.sleep(2.2)
        except Exception: pass
    return fixed

async def iter_channel_messages_safe(channel_id: int, limit=None):
    """Scans 100% of a channel safely: sleeps & resumes on FloodWaitError instead of aborting!"""
    offset_id, yielded, retries = 0, 0, 0
    while True:
        batch_size = 200 if limit is None else min(200, limit - yielded)
        if batch_size <= 0:
            break
        try:
            msgs = await client.get_messages(channel_id, limit=batch_size, offset_id=offset_id)
            retries = 0
            if not msgs:
                break
            for m in msgs:
                yield m
                yielded += 1
                offset_id = m.id
                if limit is not None and yielded >= limit:
                    return
            if len(msgs) < batch_size:
                break
            await asyncio.sleep(0.35)
        except FloodWaitError as fw:
            print(f"⏳ FloodWait {fw.seconds}s on {channel_id} at msg {offset_id} — resuming...")
            await asyncio.sleep(fw.seconds + 2)
        except Exception as e:
            retries += 1
            if retries > 3:
                print(f"⚠️ Stopped channel {channel_id} after 3 retries: {redact_secrets(e)}")
                break
            await asyncio.sleep(3.0)

def batch_record_indexed_files(rows: list):
    """Writes 100+ indexed files in ONE SQLite commit (50x faster on Render)."""
    if not rows:
        return
    conn = sqlite3.connect("storage_index.db")
    conn.executemany(
        "INSERT OR REPLACE INTO indexed_files_v4 (channel_id, message_id, clean_title, slug_key, ep_tag, res_tag, variant_key, audio_tier, file_name) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        rows
    )
    conn.commit()
    conn.close()

async def deduplicate_storage_channels(target_filter: str = None) -> dict:
    """
    Advanced Zero-Duplicates Engine across ALL registered storage channels (intra-channel & cross-channel):
    - Deduplicates by:
      1) Exact Telegram document/file_unique_id across ANY channel
      2) Same (clean_title, ep_tag, canonical_quality_bucket) across ANY channel
      3) Same (clean_title, ep_tag, rounded file_size) across ANY channel
      4) Redundant untagged resolution copies (e.g. 720P vs 720P_X264) for the same title+ep
    - Keeps the single highest-ranked copy: non-'other' canonical channel > higher audio_tier > formatted caption > larger size > newest msg_id.
    - Also deduplicates any duplicate cards in the Series Index channel!
    """
    global DEDUP_RUNNING
    if DEDUP_RUNNING:
        return {"already_running": True, "scanned": 0, "deleted": 0, "channels": 0, "summary": "⏳ Deduplication is already running."}
    DEDUP_RUNNING = True
    try:
        await scan_all_channels_detailed(target_filter or "all", force_full=False, silent=True)
        ch_map = load_all_channels_from_db()
        id_to_name = {v: k.upper() for k, v in ch_map.items()}
        for r in get_all_registered_storage_channels(include_disabled=True):
            id_to_name.setdefault(int(r[0]), (r[1] or str(r[0])).upper())
        ich = SERIES_INDEX_CHANNEL or ch_map.get("series_index", 0)
        other_cid = ch_map.get("other", DEFAULT_CHANNELS["other"])

        if target_filter and target_filter.lower() not in ("all", "*"):
            cids = list(dict.fromkeys([m[1] for m in await resolve_dialog_or_channel(target_filter)]))
        else:
            cids = list(dict.fromkeys(
                [int(r[0]) for r in get_all_registered_storage_channels(include_disabled=False)]
                + [cid for cid in ch_map.values() if cid and cid != ich and cid != BANNER_CHANNEL_ID]
            ))
        if not cids:
            return {"scanned": 0, "deleted": 0, "channels": 0, "summary": "⚠️ No matching storage channels found."}

        conn = sqlite3.connect("storage_index.db")
        ph = ",".join("?" for _ in cids)
        rows = conn.execute(
            f"SELECT channel_id, msg_id, file_unique_id, clean_title, ep_tag, res_tag, variant_key, file_size, audio_tier, raw_filename, caption "
            f"FROM media_mirror WHERE channel_id IN ({ph})",
            cids
        ).fetchall()

        # Rank rows so the BEST single copy always wins
        def _rank_row(r):
            cid, mid, fuid, ct, ep, rt, vk, sz, at, rfn, cap = r
            b_key, _, _ = canonical_quality_bucket(f"{vk or ''} {rfn or ''}", rt or "")
            has_codec = 1 if ("_" in b_key and b_key != "STANDARD") else 0
            has_fmt_cap = 1 if ("File Name:" in (cap or "") or "🎬" in (cap or "")) else 0
            not_fallback_other = 1 if cid != other_cid else 0
            return (not_fallback_other, int(at or 1), has_codec, has_fmt_cap, int(sz or 0), int(mid or 0))

        rows.sort(key=_rank_row, reverse=True)

        seen_fuid, seen_bucket, seen_size, seen_tagged_res = set(), set(), set(), set()
        to_delete, saved_mb, dup_reasons = {}, {}, {"file_id": 0, "quality": 0, "size": 0, "untagged": 0}

        for r in rows:
            cid, mid, fuid, ct, ep, rt, vk, sz, at, rfn, cap = r
            ep_u = (ep or "MOVIE").upper()
            b_key, _, _ = canonical_quality_bucket(f"{vk or ''} {rfn or ''}", rt or "")
            res_u = extract_resolution_tag(f"{b_key} {rt or ''} {rfn or ''}", "") or "STD"
            # 1. Exact Telegram document ID duplicate (even if title wasn't parsed)
            is_real_fuid = bool(fuid and len(str(fuid)) >= 12 and not str(fuid).startswith("fwd_"))
            if is_real_fuid and fuid in seen_fuid:
                to_delete.setdefault(cid, []).append(mid)
                saved_mb[cid] = saved_mb.get(cid, 0.0) + ((sz or 0) / 1048576.0)
                dup_reasons["file_id"] += 1
                continue

            if not ct or ct == "unknown":
                if is_real_fuid: seen_fuid.add(fuid)
                continue

            kb = (ct, ep_u, b_key)
            # Size bucket rounded to nearest 2MB to catch identical re-uploads with slightly different mux headers
            ks = (ct, ep_u, round(int(sz or 0) / (2 * 1024 * 1024))) if int(sz or 0) >= MIN_VIDEO_SIZE_BYTES else None
            is_untagged_res = ("_" not in b_key and b_key != "STANDARD")

            if kb in seen_bucket:
                to_delete.setdefault(cid, []).append(mid)
                saved_mb[cid] = saved_mb.get(cid, 0.0) + ((sz or 0) / 1048576.0)
                dup_reasons["quality"] += 1
            elif ks and ks in seen_size:
                to_delete.setdefault(cid, []).append(mid)
                saved_mb[cid] = saved_mb.get(cid, 0.0) + ((sz or 0) / 1048576.0)
                dup_reasons["size"] += 1
            elif is_untagged_res and (ct, ep_u, res_u) in seen_tagged_res:
                to_delete.setdefault(cid, []).append(mid)
                saved_mb[cid] = saved_mb.get(cid, 0.0) + ((sz or 0) / 1048576.0)
                dup_reasons["untagged"] += 1
            else:
                if is_real_fuid: seen_fuid.add(fuid)
                seen_bucket.add(kb)
                if ks: seen_size.add(ks)
                if "_" in b_key: seen_tagged_res.add((ct, ep_u, res_u))

        total_deleted, lines = 0, ["🧹 <b>Advanced Zero-Duplicate Report (Cross-Channel)</b>"]
        for cid, mids in to_delete.items():
            ch_del = 0
            for i in range(0, len(mids), 100):
                chunk = mids[i:i + 100]
                try:
                    await client.delete_messages(cid, chunk)
                    conn.executemany("DELETE FROM media_mirror WHERE channel_id=? AND msg_id=?", [(cid, x) for x in chunk])
                    conn.executemany("DELETE FROM indexed_files_v4 WHERE channel_id=? AND message_id=?", [(cid, x) for x in chunk])
                    ch_del += len(chunk)
                    total_deleted += len(chunk)
                    await asyncio.sleep(0.4)
                except FloodWaitError as fw:
                    await asyncio.sleep(fw.seconds + 2)
                    try:
                        await client.delete_messages(cid, chunk)
                        conn.executemany("DELETE FROM media_mirror WHERE channel_id=? AND msg_id=?", [(cid, x) for x in chunk])
                        conn.executemany("DELETE FROM indexed_files_v4 WHERE channel_id=? AND message_id=?", [(cid, x) for x in chunk])
                        ch_del += len(chunk)
                        total_deleted += len(chunk)
                    except Exception:
                        pass
                except Exception:
                    pass
            conn.commit()
            lines.append(f"• <b>{id_to_name.get(cid, cid)}</b>: deleted <code>{ch_del}</code> dup(s) (~<code>{saved_mb.get(cid, 0.0):.1f} MB</code>)")
        conn.close()

        # Also clean duplicate Series Index cards if scanning all
        if (not target_filter or target_filter.lower() in ("all", "*")) and ich:
            await _sync_existing_index_cards_from_channel(ich)

        if not to_delete:
            lines.append("• <i>Zero duplicates found anywhere across all storage channels!</i>")
        else:
            lines.append(
                f"• <b>Breakdown:</b> FileID=<code>{dup_reasons['file_id']}</code> | Quality=<code>{dup_reasons['quality']}</code> | "
                f"Size=<code>{dup_reasons['size']}</code> | Untagged=<code>{dup_reasons['untagged']}</code>"
            )
        lines.append(f"\n✅ <b>Scanned:</b> <code>{len(rows)}</code> files | <b>Deleted:</b> <code>{total_deleted}</code> dup(s) across <code>{len(cids)}</code> channel(s).")
        return {"scanned": len(rows), "deleted": total_deleted, "channels": len(cids), "summary": "\n".join(lines)}
    finally:
        DEDUP_RUNNING = False

async def check_latest_releases(media_kind: str = "all", year: int = None, limit: int = 10) -> dict:
    """
    Manual Latest Release Checker (.checklatest / "check latest"):
    1. Scans all registered storage channels first so we know 100% of every uploaded title.
    2. Queries TMDB for the newest popular movies & TV series of `year or current_utc_year()`.
    3. Strictly skips every title ALREADY present in media_mirror or indexed_files_v4 (zero re-uploads!).
    4. Queues ONLY genuinely missing latest releases to fill.
    """
    global CHECKLATEST_RUNNING
    if CHECKLATEST_RUNNING:
        return {"ok": False, "summary": "⏳ Latest release check is already running."}
    CHECKLATEST_RUNNING = True
    try:
        yr = int(year) if year else current_utc_year()
        lim = min(max(1, int(limit or 10)), 25)
        await scan_all_channels_detailed("all", force_full=False, silent=True)

        # Load every existing normalized title across ALL storage channels
        conn = sqlite3.connect("storage_index.db")
        have_titles = {
            r[0] for r in conn.execute(
                "SELECT DISTINCT clean_title FROM media_mirror WHERE clean_title != 'unknown' "
                "UNION SELECT DISTINCT clean_title FROM indexed_files_v4 WHERE clean_title != 'unknown' AND message_id>0"
            ).fetchall() if r[0]
        }
        conn.close()

        mk = "movie" if MOVIES_ONLY else (media_kind or "all").lower()
        candidates = []
        if mk in ("all", "movie", "movies"):
            candidates += await tmdb_discover_or_trending(media_type="movie", year=yr, limit=18)
        if mk in ("all", "tv", "series", "show", "shows"):
            candidates += await tmdb_discover_or_trending(media_type="tv", year=yr, limit=18)
        if mk == "anime":
            candidates += await tmdb_discover_or_trending(media_type="anime", year=yr, limit=18)

        already_have, queued, seen_keys = [], [], set()
        for it in candidates:
            tn = (it.get("title") or "").strip()
            ct = normalize_title_key(tn)
            if not ct or ct == "unknown" or ct in seen_keys:
                continue
            seen_keys.add(ct)
            # Check exact + fuzzy match against existing storage titles
            if ct in have_titles or any(score_title_match(h, ct) >= 84.0 for h in have_titles):
                already_have.append(tn)
                continue
            if len(queued) < lim:
                TITLE_QUEUE.append((
                    {
                        "raw": tn, "title": tn, "year": it.get("year") or yr,
                        "media_type": it.get("media_type"), "all_qualities": True, "manual": True
                    }, True
                ))
                queued.append(f"{tn} ({it.get('year') or yr}, {'Series' if it.get('media_type') == 'series' else 'Movie'})")

        if queued:
            asyncio.create_task(process_queue())

        lines = [
            f"🆕 <b>Manual Latest Release Check ({yr} • {mk.upper()})</b>",
            f"• <b>Already in Your Channels (Skipped):</b> <code>{len(already_have)}</code>",
            f"• <b>New Missing Releases Queued:</b> <code>{len(queued)}</code>",
        ]
        if queued:
            lines.append("\n📥 <b>Queued to Fill:</b>\n" + "\n".join(f"• <code>{q}</code>" for q in queued))
        else:
            lines.append("\n✅ <i>Your channels already have all checked latest releases!</i>")
        return {"ok": True, "skipped": len(already_have), "queued": queued, "summary": "\n".join(lines)}
    finally:
        CHECKLATEST_RUNNING = False


WEBSYNC_RUNNING = False
WEBSYNC_STOP = False
WEBSYNC_TIMER = None


def _norm_web_title(title: str) -> str:
    s = str(title or "").lower().replace("&", " and ").replace("'", "").replace("’", "")
    s = re.sub(r"[^a-z0-9\u1200-\u137f\u0600-\u06ff\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _schedule_web_sync(delay_sec: float = 12.0):
    global WEBSYNC_TIMER
    if not WEBHOOK_SECRET:
        return
    if WEBSYNC_TIMER and not WEBSYNC_TIMER.done():
        WEBSYNC_TIMER.cancel()

    async def _delayed():
        try:
            await asyncio.sleep(delay_sec)
            await sync_mirror_to_web(silent=True)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            print(f"⚠️ Auto web sync error: {redact_secrets(e)}")

    WEBSYNC_TIMER = asyncio.create_task(_delayed())


async def sync_arcs_to_web(silent: bool = False) -> str:
    """Pushes all cached anime/series episode arcs from SQLite to Cloudflare D1 episode_arcs."""
    if MOVIES_ONLY:
        return "🎬 Movies-only mode: episode arcs sync skipped."
    if not WEBHOOK_SECRET:
        return "⚠️ <code>TELEGRAM_WEBHOOK_SECRET</code> is not set."
    conn = sqlite3.connect("storage_index.db", timeout=30)
    rows = conn.execute(
        "SELECT slug_key, season_code, arc_idx, label, start_ep, end_ep, COALESCE(is_filler, 0) "
        "FROM series_episode_arcs ORDER BY slug_key ASC, season_code ASC, arc_idx ASC"
    ).fetchall()
    conn.close()
    if not rows:
        return "ℹ️ No cached episode arcs in <code>series_episode_arcs</code> yet."

    payload_arcs = []
    for slug_k, sc, a_idx, lbl, s_ep, e_ep, is_f in rows:
        m_s = re.search(r"(\d+)", str(sc or "1"))
        payload_arcs.append({
            "slug_key": slug_k,
            "season_num": int(m_s.group(1)) if m_s else 1,
            "arc_idx": int(a_idx),
            "label": str(lbl),
            "start_ep": int(s_ep),
            "end_ep": int(e_ep),
            "is_filler": bool(is_f),
        })

    base_url = (WEB_API_URL or "https://thebackroom.lol").rstrip("/")
    endpoint = f"{base_url}/api/v1/admin/bulk-sync"
    headers = {
        "X-Sync-Secret": WEBHOOK_SECRET,
        "X-Requested-With": "XMLHttpRequest",
        "Content-Type": "application/json",
    }
    pushed = 0
    async with aiohttp.ClientSession() as session:
        for i in range(0, len(payload_arcs), 40):
            chunk = payload_arcs[i:i + 40]
            try:
                async with session.post(
                    endpoint,
                    headers=headers,
                    json={"items": [], "arcs": chunk, "finalize": False},
                    timeout=25,
                ) as resp:
                    data = await resp.json(content_type=None)
                    if resp.status == 200 and data and data.get("success"):
                        pushed += len(chunk)
                    else:
                        print(f"⚠️ arc-sync HTTP {resp.status}: {str(data)[:180]}")
            except Exception as exc:
                print(f"⚠️ arc sync error: {redact_secrets(exc)}")
            await asyncio.sleep(0.25)

    summary = f"🗂️ <b>Arcs Synced to Cloudflare:</b> <code>{pushed}/{len(payload_arcs)}</code>"
    if not silent:
        await client.send_message("me", summary, parse_mode="HTML")
    return summary


async def sync_mirror_to_web(reset_first: bool = False, silent: bool = False) -> str:
    """Pushes all unsynced files from local media_mirror across all enabled storage channels to Web.js /api/v1/admin/bulk-sync."""
    global WEBSYNC_RUNNING, WEBSYNC_STOP
    if not WEBHOOK_SECRET:
        return "⚠️ <code>TELEGRAM_WEBHOOK_SECRET</code> is not set in Render environment variables."
    if WEBSYNC_RUNNING:
        return "⏳ Web sync is already running. Send <code>.syncweb stop</code> to pause."

    WEBSYNC_RUNNING = True
    WEBSYNC_STOP = False
    try:
        if reset_first:
            reset_synced_to_web()

        conn = sqlite3.connect("storage_index.db", timeout=30)
        rows = conn.execute(
            "SELECT m.channel_id, m.msg_id, m.file_size, m.media_type, m.raw_filename, "
            "m.caption, m.clean_title, m.ep_tag, m.res_tag, m.variant_key "
            "FROM media_mirror m "
            "INNER JOIN storage_channels sc ON sc.channel_id = m.channel_id AND sc.enabled = 1 "
            "WHERE m.clean_title IS NOT NULL AND m.clean_title != '' AND m.clean_title != 'unknown' "
            + ("AND m.ep_tag = 'MOVIE' " if MOVIES_ONLY else "")
            + "AND NOT EXISTS ("
            "  SELECT 1 FROM synced_to_web_bot s "
            "  WHERE s.channel_id = m.channel_id AND s.message_id = m.msg_id"
            ") "
            "ORDER BY m.clean_title ASC, m.ep_tag ASC, m.msg_id ASC"
        ).fetchall()
        conn.close()

        total_due = len(rows)
        if total_due == 0:
            return "✅ <b>Website is already 100% synced</b> with all storage channels (<code>0</code> pending files)."

        if not silent:
            await client.send_message(
                "me",
                f"🌐 <b>Web Sync Started</b>\n"
                f"• <b>Pending Files:</b> <code>{total_due}</code> (from local mirror — 0 Telegram API calls)\n"
                f"• <b>Target:</b> <code>{(WEB_API_URL or 'https://thebackroom.lol').rstrip('/')}/api/v1/admin/bulk-sync</code>",
                parse_mode="HTML",
            )

        base_url = (WEB_API_URL or "https://thebackroom.lol").rstrip("/")
        endpoint = f"{base_url}/api/v1/admin/bulk-sync"
        headers = {
            "X-Sync-Secret": WEBHOOK_SECRET,
            "X-Requested-With": "XMLHttpRequest",
            "Content-Type": "application/json",
        }
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        meta_local = {}
        batch_items = []
        batch_keys = []
        synced_ok = 0
        failed_batches = 0
        batch_size = 40

        async with aiohttp.ClientSession() as session:
            async def _flush_batch(finalize_flag: bool) -> bool:
                nonlocal synced_ok, failed_batches
                if not batch_items:
                    return True
                try:
                    async with session.post(
                        endpoint,
                        headers=headers,
                        json={"items": batch_items, "finalize": finalize_flag},
                        timeout=30,
                    ) as resp:
                        data = await resp.json(content_type=None)
                        ok = resp.status == 200 and bool(data and data.get("success"))
                        if not ok:
                            print(f"⚠️ bulk-sync HTTP {resp.status}: {str(data)[:180]}")
                except Exception as exc:
                    print(f"⚠️ bulk-sync batch error: {redact_secrets(exc)}")
                    ok = False

                if ok:
                    c2 = sqlite3.connect("storage_index.db", timeout=30)
                    c2.executemany(
                        "INSERT OR IGNORE INTO synced_to_web_bot (channel_id, message_id) VALUES (?, ?)",
                        batch_keys,
                    )
                    c2.commit()
                    c2.close()
                    synced_ok += len(batch_keys)
                else:
                    failed_batches += 1

                batch_items.clear()
                batch_keys.clear()
                await asyncio.sleep(0.35)
                return ok

            for idx, r in enumerate(rows, 1):
                if WEBSYNC_STOP:
                    break
                cid, mid, sz, mtype, raw_fn, cap, clean_t, ep_tag, res_tag, variant_key = r
                ep_u = (ep_tag or "MOVIE").upper().strip()
                se_m = re.match(r"^S(\d{2})E(\d{2,4})$", ep_u)
                is_series = bool(se_m)
                s_num = int(se_m.group(1)) if se_m else None
                e_num = int(se_m.group(2)) if se_m else None

                cap_first = re.sub(r"<[^>]+>", "", (cap or "").splitlines()[0] if cap else "").strip()
                cap_ep_m = re.match(r"^(.+?)\s+[—–\-]\s+(?:S\d{1,2}\s*E\d{1,4}|Ep\.?\s*\d{1,4})\b", cap_first, re.I)
                eff_clean = normalize_title_key(cap_ep_m.group(1)) if cap_ep_m else clean_t
                if not eff_clean or eff_clean == "unknown":
                    eff_clean = clean_t

                yr_hint = extract_year_from_text(f"{raw_fn or ''} {cap or ''}")
                mkey = f"{eff_clean}|{'tv' if is_series else 'mv'}"
                if mkey not in meta_local:
                    meta_local[mkey] = await fetch_meta(
                        eff_clean,
                        target_year=yr_hint,
                        force_type="series" if is_series else "movie",
                    )
                meta = meta_local[mkey] or {}
                pub_title = (meta.get("public_title") or eff_clean.title()).strip()
                norm_pub = _norm_web_title(pub_title) or _norm_web_title(eff_clean)
                if not norm_pub or norm_pub == "unknown":
                    continue

                raw_res = extract_resolution_tag(f"{res_tag or ''} {variant_key or ''} {raw_fn or ''}", "720P") or "720P"
                res_lbl = "4K" if raw_res == "2160P" else raw_res.lower()
                if is_series:
                    qual_label = f"SEASON {s_num} · EP {e_num} ({res_lbl})"
                else:
                    qual_label = res_lbl

                rating_clean = re.sub(r"/10$", "", str(meta.get("rating") or "")).strip() or None
                lang_full = ORIG_LANG_MAP.get((meta.get("language") or "").lower(), "—")
                raw_meta_obj = {
                    "Type": "series" if is_series else "movie",
                    "tmdbId": meta.get("tmdb_id"),
                    "tmdbRating": rating_clean,
                    "backdropUrl": meta.get("backdrop_url") or meta.get("poster_url"),
                    "Runtime": meta.get("runtime") or "—",
                    "Language": lang_full,
                    "sourcesAttribution": ["TMDB"] if meta.get("tmdb_id") else ["Catalog"],
                }

                batch_items.append({
                    "pub_title": pub_title,
                    "norm_pub": norm_pub,
                    "pk": _translit_key(pub_title),
                    "final_yr": meta.get("year") or yr_hint,
                    "genre": meta.get("genres") or None,
                    "plot": meta.get("plot") or None,
                    "tmdb_rating": rating_clean,
                    "poster": meta.get("poster_url") or None,
                    "content_type": "series" if is_series else "movie",
                    "source": "TMDB" if meta.get("tmdb_id") else "Catalog",
                    "now_iso": now_iso,
                    "raw_meta": json.dumps(raw_meta_obj),
                    "copy_uid": f"copy_{cid}_{mid}",
                    "cid": int(cid),
                    "mid": int(mid),
                    "real_fn": raw_fn or pub_title,
                    "sz": int(sz or 0),
                    "media_type": mtype or "document",
                    "mime": "video/x-matroska" if str(raw_fn or "").lower().endswith(".mkv") else "video/mp4",
                    "qual_label": qual_label,
                    "raw_caption": (cap or "")[:1500],
                    "s_num": s_num,
                    "e_num": e_num,
                })
                batch_keys.append((int(cid), int(mid)))

                if len(batch_items) >= batch_size:
                    is_last = idx == total_due
                    ok = await _flush_batch(finalize_flag=is_last)
                    if not ok and failed_batches >= 3:
                        break
                    if not silent and synced_ok > 0 and synced_ok % 600 == 0:
                        await client.send_message(
                            "me",
                            f"🌐 <b>Web Sync Progress:</b> <code>{synced_ok}/{total_due}</code> files pushed...",
                            parse_mode="HTML",
                        )

            if batch_items and failed_batches < 3:
                await _flush_batch(finalize_flag=True)
            elif synced_ok > 0 and failed_batches < 3:
                try:
                    async with session.post(
                        endpoint,
                        headers=headers,
                        json={"items": [], "finalize": True},
                        timeout=25,
                    ) as _rfin:
                        pass
                except Exception:
                    pass

        summary = (
            "🏁 <b>Web Sync Complete</b>"
            + (" <i>(Stopped early)</i>" if WEBSYNC_STOP else "")
            + f"\n• <b>Pushed to Website:</b> <code>{synced_ok}/{total_due}</code> file(s)"
            + (f"\n• <b>Failed Batches:</b> <code>{failed_batches}</code> (run <code>.syncweb</code> again to resume)" if failed_batches else "")
        )
        if not silent:
            await client.send_message("me", summary, parse_mode="HTML")
        return summary
    finally:
        WEBSYNC_RUNNING = False


def _turso_arg(v):
    if v is None: return {"type": "null"}
    if isinstance(v, bool): return {"type": "integer", "value": "1" if v else "0"}
    if isinstance(v, int): return {"type": "integer", "value": str(v)}
    if isinstance(v, float): return {"type": "float", "value": v}
    return {"type": "text", "value": str(v)}

async def send_worker_bulk_batch(session, items, finalize=False) -> bool:
    if not WEBHOOK_SECRET: return False
    try:
        async with session.post(f"{(WEB_API_URL or 'https://thebackroom.lol').rstrip('/')}/api/v1/admin/bulk-sync", headers={"Content-Type": "application/json", "X-Sync-Secret": WEBHOOK_SECRET, "X-Requested-With": "XMLHttpRequest"}, json={"items": items, "finalize": finalize}, timeout=30) as r:
            return r.status == 200 and bool((await r.json()).get("success"))
    except Exception: return False

async def turso_pipeline_batch(session, stmts) -> bool:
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
    use_w = bool(WEBHOOK_SECRET)
    if not use_w and (not TURSO_DATABASE_URL or not TURSO_AUTH_TOKEN): return {"ok": False, "msg": "Missing TELEGRAM_WEBHOOK_SECRET or Turso env vars."}
    SYNCTURSO_RUNNING, SYNCTURSO_STOP = True, False
    idx_f, uniq, b_ok, b_err = 0, set(), 0, 0
    try:
        await sync_created_channels_from_dialogs()
        ch_map = load_all_channels_from_db(); ich = SERIES_INDEX_CHANNEL or ch_map.get("series_index", 0); vch = int(os.environ.get("VERIFY_CHANNEL_ID", "0") or "0")
        cids = list(dict.fromkeys([m[1] for m in await resolve_dialog_or_channel(target_filter)])) if (target_filter and target_filter.lower() not in ("all", "*")) else list(dict.fromkeys([int(r[0]) for r in get_all_registered_storage_channels(include_disabled=False)] + [cid for cid in ch_map.values() if cid and cid != ich and cid != vch]))
        now_iso, now_ep, sb, wb = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), int(time.time()), [], []
        async with aiohttp.ClientSession() as session:
            for cid in cids:
                if SYNCTURSO_STOP: break
                async for m in client.iter_messages(cid, limit=limit_per_channel):
                    if SYNCTURSO_STOP: break
                    if not (m.video or m.document): continue
                    fn, mime, sz = (m.file.name if m.file else "") or "", (m.file.mime_type if m.file else "") or "video/mp4", (m.file.size if m.file else 0) or 0
                    if mime.startswith(("image/", "audio/")) or fn.lower().endswith((".srt", ".sub", ".ass", ".txt", ".jpg", ".png", ".webp")) or (not m.video and sz < 1024 * 1024): continue
                    txt = f"{fn}\n{m.text or ''}"; rfn = extract_real_filename(fn, m.text or ""); ct = normalize_title_key(rfn)
                    if ct == "unknown": continue
                    ep, rt, yr = extract_season_ep_tag(txt, "S01"), extract_resolution_tag(txt, "HD") or "HD", extract_year_from_text(txt)
                    is_ep = ep != "MOVIE"; sm = re.match(r"S(\d+)E(\d+)", ep) if is_ep else None
                    sn, en = (int(sm.group(1)), int(sm.group(2))) if sm else (None, None)
                    meta = await fetch_meta(ct, yr, force_type="series" if is_ep else "movie")
                    pub, npub, pk, fyr = meta["public_title"], normalize_title_key(meta["public_title"]), _translit_key(meta["public_title"]), meta["year"] or yr
                    poster = meta.get("poster_url") or f"/api/v1/poster-svg?title={quote_plus(pub)}&year={fyr or ''}"
                    rm = json.dumps({"v107": True, "updatedAtEpoch": now_ep, "last_enriched_at": now_iso, "tmdbId": meta.get("tmdb_id"), "Type": "series" if meta.get("is_series") else "movie"})
                    uid, ql = f"copy_{cid}_{m.id}", (f"SEASON {sn or 1} · EP {en or 1} ({rt})" if is_ep else rt); uniq.add((npub, fyr))
                    if use_w:
                        wb.append({"pub_title": pub, "norm_pub": npub, "pk": pk, "final_yr": fyr, "genre": meta.get("genres"), "plot": meta.get("plot"), "tmdb_rating": (meta.get("rating") or "").split("/")[0] or None, "poster": poster, "content_type": "series" if meta.get("is_series") else "movie", "source": "TMDB" if meta.get("tmdb_id") else "Catalog", "now_iso": now_iso, "raw_meta": rm, "copy_uid": uid, "cid": int(cid), "mid": int(m.id), "real_fn": rfn, "sz": int(sz), "media_type": "video" if m.video else "document", "mime": mime, "qual_label": ql, "raw_caption": (m.text or "")[:1500], "s_num": sn, "e_num": en})
                        if len(wb) >= 35:
                            if await send_worker_bulk_batch(session, wb, False): b_ok += 1
                            else: b_err += 1
                            wb.clear()
                    else:
                        sb.append(("INSERT INTO movies (title, normalized_title, phonetic_key, original_title, official_title, release_year, genre, plot, tmdb_rating, poster_url, content_type, metadata_source, metadata_verified_at, metadata_json) SELECT ?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11,?12,?13,?14 WHERE NOT EXISTS (SELECT 1 FROM movies WHERE normalized_title=?2 AND COALESCE(release_year,0)=COALESCE(?6,0))", [pub, npub, pk, pub, pub, fyr, meta.get("genres"), meta.get("plot"), (meta.get("rating") or "").split("/")[0] or None, poster, "series" if meta.get("is_series") else "movie", "TMDB" if meta.get("tmdb_id") else "Catalog", now_iso, rm]))
                        sb.append(("INSERT INTO movie_files (movie_id, file_id, file_unique_id, storage_channel_id, storage_message_id, file_name, file_size, media_type, mime_type, quality, raw_caption, season_num, episode_num, is_available) SELECT id, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12, ?13, ?14, 1 FROM movies WHERE normalized_title=?1 AND COALESCE(release_year,0)=COALESCE(?2,0) LIMIT 1 ON CONFLICT(file_unique_id) DO UPDATE SET storage_channel_id=excluded.storage_channel_id, storage_message_id=excluded.storage_message_id, quality=excluded.quality, is_available=1", [npub, fyr, uid, uid, int(cid), int(m.id), rfn, int(sz), "video" if m.video else "document", mime, ql, (m.text or "")[:1500], sn, en]))
                        if len(sb) >= 100:
                            if await turso_pipeline_batch(session, sb): b_ok += 1
                            else: b_err += 1
                            sb.clear()
                    idx_f += 1
            if use_w: b_ok += int(await send_worker_bulk_batch(session, wb, True))
            else:
                if sb: b_ok += int(await turso_pipeline_batch(session, sb))
                await turso_pipeline_batch(session, [("INSERT INTO movies_fts(movies_fts) VALUES('rebuild')", []), ("DELETE FROM metadata_cache WHERE cache_key IN ('catalog_4h_snapshot','home_rails_snapshot')", [])])
        return {"ok": True, "mode": "Dual D1+Turso" if use_w else "Turso", "files": idx_f, "titles": len(uniq), "batches": b_ok, "errors": b_err, "channels": len(cids)}
    finally: SYNCTURSO_RUNNING = False

async def sync_channels_to_website_bot(target_filter: str = None, limit_per_channel: int = 500):
    global SYNCBOT_RUNNING, SYNCBOT_STOP
    if SYNCBOT_RUNNING: return {"ok": False, "msg": "Already running! Send .syncbot stop."}
    if not WEBSITE_BOT_USERNAME: return {"ok": False, "msg": "Set WEBSITE_BOT_USERNAME in env vars."}
    SYNCBOT_RUNNING, SYNCBOT_STOP = True, False
    fwd, skp, fail, dups, seen = 0, 0, 0, 0, set()
    try:
        await sync_created_channels_from_dialogs()
        ch_map = load_all_channels_from_db(); ich = SERIES_INDEX_CHANNEL or ch_map.get("series_index", 0); vch = int(os.environ.get("VERIFY_CHANNEL_ID", "0") or "0")
        cids = list(dict.fromkeys([m[1] for m in await resolve_dialog_or_channel(target_filter)])) if (target_filter and target_filter.lower() not in ("all", "*")) else list(dict.fromkeys([int(r[0]) for r in get_all_registered_storage_channels(include_disabled=False)] + [cid for cid in ch_map.values() if cid and cid != ich and cid != vch]))
        for cid in cids:
            if SYNCBOT_STOP: break
            unlocked = False
            try:
                async for m in client.iter_messages(cid, limit=limit_per_channel):
                    if SYNCBOT_STOP: break
                    if not (m.video or m.document): continue
                    fn, mime, sz = (m.file.name if m.file else "") or "", (m.file.mime_type if m.file else "") or "", (m.file.size if m.file else 0) or 0
                    if mime.startswith(("image/", "audio/")) or fn.lower().endswith((".srt", ".sub", ".ass", ".txt", ".jpg", ".png", ".webp")) or (not m.video and sz < 1024 * 1024): continue
                    txt = f"{fn}\n{m.text or ''}"; rfn = extract_real_filename(fn, m.text or ""); tk = normalize_title_key(rfn)
                    ep, rt, at = extract_season_ep_tag(txt, "S01"), extract_resolution_tag(txt, ""), extract_audio_tier(txt)
                    vk = extract_movie_variant_key(txt, rt, at); sig = f"{tk}:{ep}:{vk}:{sz}"
                    if tk != "unknown" and sig in seen:
                        try: await client.delete_messages(cid, [m.id]); dups += 1
                        except Exception: pass
                        continue
                    if tk != "unknown":
                        seen.add(sig); record_indexed_file(cid, m.id, tk, ep, rt or "STD", vk, at, rfn)
                        if ep != "MOVIE": await update_series_index_card(await fetch_meta(tk, force_type="series"), ep)
                    if is_msg_synced_to_web(cid, m.id): skp += 1; continue
                    try: await client.forward_messages(WEBSITE_BOT_USERNAME, m.id, cid); mark_msg_synced_to_web(cid, m.id); fwd += 1
                    except ChatForwardsRestrictedError:
                        try: await client(ToggleNoForwardsRequest(peer=cid, enabled=False)); unlocked = True; await asyncio.sleep(1.0); await client.forward_messages(WEBSITE_BOT_USERNAME, m.id, cid); mark_msg_synced_to_web(cid, m.id); fwd += 1
                        except Exception: fail += 1
                    except FloodWaitError as fw:
                        await asyncio.sleep(fw.seconds + 3)
                        try: await client.forward_messages(WEBSITE_BOT_USERNAME, m.id, cid); mark_msg_synced_to_web(cid, m.id); fwd += 1
                        except Exception: fail += 1
                    except Exception: fail += 1
                    await asyncio.sleep(2.5)
            finally:
                if unlocked:
                    try: await client(ToggleNoForwardsRequest(peer=cid, enabled=True))
                    except Exception: pass
        return {"ok": True, "forwarded": fwd, "skipped": skp, "failed": fail, "dups_deleted": dups, "channels": len(cids)}
    finally: SYNCBOT_RUNNING = False

# ============================================================================
# 8. ATOMIC TELEGRAM PRIMITIVES + TV SERIES INDEX-4 USER NAVIGATOR + BURST WAIT
# ============================================================================
def parse_size_mb(text: str) -> float:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(GB|MB|KB)", text or "", re.I)
    return 0.0 if not m else (float(m.group(1)) * 1024.0 if m.group(2).upper() == "GB" else (float(m.group(1)) / 1024.0 if m.group(2).upper() == "KB" else float(m.group(1))))

def extract_message_hyperlinks(msg) -> list:
    """UTF-16 safe hyperlink extractor — works accurately even with hundreds of ▶️ emojis!"""
    if not msg or not msg.message or not msg.entities:
        return []
    raw_utf16 = msg.message.encode("utf-16-le")
    out = []
    for ent in msg.entities:
        if isinstance(ent, MessageEntityTextUrl) and getattr(ent, "url", None):
            start = ent.offset * 2
            end = (ent.offset + ent.length) * 2
            lbl = raw_utf16[start:end].decode("utf-16-le", errors="ignore").strip()
            if lbl:
                out.append({"label": lbl, "url": ent.url})
    return out

def serialize_message_ui(msg, include_links: bool = True) -> dict:
    btns = []
    if msg and msg.buttons:
        for r_i, row in enumerate(msg.buttons):
            for c_i, b in enumerate(row):
                u = getattr(b, "url", None) or ""
                if any(w in (b.text or "").lower() for w in AD_PROMO_WORDS): continue
                btns.append({"id": f"r{r_i}c{c_i}", "text": (b.text or "").strip(), "kind": "url" if u else "callback", "url": u})
    out = {"msg_id": msg.id, "text": (msg.text or "")[:600], "file_name": (msg.file.name if msg.file else ""), "file_size_mb": round(((msg.file.size or 0) / (1024 * 1024)), 1) if msg.file else 0.0, "buttons": btns}
    if include_links: out["links"] = extract_message_hyperlinks(msg)[:40]
    return out

async def tg_list_dialogs_primitive(query: str = "", limit: int = 20) -> list:
    q, out = (query or "").strip().lower(), []
    async for d in client.iter_dialogs(limit=None):
        nm, un = (d.name or "").strip(), (getattr(d.entity, "username", "") or "")
        if not q or q in nm.lower() or q in un.lower() or q == str(d.id):
            out.append({"id": int(d.id), "name": nm, "username": un, "type": "channel" if d.is_channel else ("group" if d.is_group else "user_or_bot")})
            if len(out) >= min(limit, 30): break
    return out

async def tg_read_messages_primitive(peer: str, limit: int = 8, search: str = None, include_links: bool = True) -> list:
    ms = await resolve_dialog_or_channel(peer)
    tgt = ms[0][1] if ms else peer.lstrip("@")
    out = []
    kw = {"limit": min(max(1, int(limit or 8)), 25)}
    if search: kw["search"] = search
    try:
        async for m in client.iter_messages(tgt, **kw):
            out.append(serialize_message_ui(m, include_links=include_links))
    except Exception as e:
        return [{"error": redact_secrets(e)}]
    return out

async def auto_join_channel(url: str):
    """Normal-user channel resolver/joiner; returns joined entity if possible."""
    try:
        if "+" in url or "joinchat" in url:
            h = url.split("+")[-1].split("/")[-1].split("?")[0].strip()
            try:
                upd = await client(ImportChatInviteRequest(h))
                return upd.chats[0] if getattr(upd, "chats", None) else None
            except Exception:
                return None
        un = url.split("t.me/")[-1].split("/")[0].split("?")[0].strip()
        if un:
            try: await client(JoinChannelRequest(un))
            except Exception: pass
            try: return await client.get_entity(un)
            except Exception: pass
    except Exception: pass
    return None

async def resolve_tme_channel_link(url: str):
    """Opens any t.me/<channel> or t.me/+invite or t.me/c/<id>/<msg> link as a normal user."""
    if not url or "t.me/" not in url.lower(): return None, None
    m_priv = re.search(r"t\.me/c/(\d+)(?:/(\d+))?", url, re.I)
    if m_priv: return int(f"-100{m_priv.group(1)}"), (int(m_priv.group(2)) if m_priv.group(2) else None)
    m_pub = re.search(r"t\.me/([A-Za-z0-9_]{4,})(?:/(\d+))?(?:\?|$)", url, re.I)
    if m_pub and not m_pub.group(1).lower().startswith("joinchat"):
        ent = await auto_join_channel(f"https://t.me/{m_pub.group(1)}")
        return (ent or m_pub.group(1)), (int(m_pub.group(2)) if m_pub.group(2) else None)
    ent = await auto_join_channel(url)
    return ent, None

async def smart_click_button(btn, bot_entity: str = None) -> dict:
    url = getattr(btn, "url", None)
    if url:
        if "t.me/" in url.lower() and "start=" in url.lower():
            p = urlparse(url); tb = p.path.strip("/").split("/")[0] or bot_entity or SOURCE_BOT
            sp = parse_qs(p.query).get("start", [""])[0]
            if tb and sp: await client.send_message(tb, f"/start {sp}"); return {"ok": True, "switched_bot": tb, "external_url": None}
        if "t.me/" in url.lower():
            ent, mid = await resolve_tme_channel_link(url)
            return {"ok": bool(ent), "switched_channel": ent, "target_msg_id": mid, "switched_bot": None, "external_url": None}
        return {"ok": False, "switched_bot": None, "external_url": url}
    try:
        res = await asyncio.wait_for(btn.click(), timeout=7.0)
        ru = getattr(res, "url", None)
        if ru and "t.me/" in ru.lower() and "start=" in ru.lower():
            p = urlparse(ru); tb = p.path.strip("/").split("/")[0] or bot_entity or SOURCE_BOT
            sp = parse_qs(p.query).get("start", [""])[0]
            if tb and sp: await client.send_message(tb, f"/start {sp}"); return {"ok": True, "switched_bot": tb, "external_url": None}
        if ru and "t.me/" not in ru.lower(): return {"ok": False, "switched_bot": None, "external_url": ru}
        return {"ok": True, "switched_bot": None, "external_url": None}
    except asyncio.TimeoutError: return {"ok": True, "switched_bot": None, "external_url": None}
    except FloodWaitError as fw:
        await asyncio.sleep(min(fw.seconds + 3, 95))
        try:
            await asyncio.wait_for(btn.click(), timeout=7.0)
            return {"ok": True, "switched_bot": None, "external_url": None}
        except Exception:
            return {"ok": False, "rate_limited": True}
    except Exception as e:
        print(f"⚠️ smart_click_button error ({bot_entity}): {redact_secrets(e)}")
        return {"ok": False}


NEXT_PAGE_RE = re.compile(
    r"(?:\bnext\b|\bmore\b|\bload\s*more\b|\bshow\s*more\b|\bview\s*more\b|\bnext\s*page\b|⏩|⏭|➡️|➡|▶|»|›|->|>>)",
    re.I
)
SEND_ALL_RE = re.compile(r"(?:\bsend\s*all\b|\bget\s*all\b|\bdownload\s*all\b|\ball\s*episodes\b)", re.I)
BACK_EXPLORE_RE = re.compile(r"(?:\bback\b|\breturn\b|\bqualit(?:y|ies)\b|\bseasons?\b|\blanguages?\b|🔙|⬅️|◀️)", re.I)

ACTIVE_PAGE_RE = re.compile(r"^[·•\-«\[\(]\s*(\d{1,3})\s*[·•\-»\]\)]$")

def find_next_page_button(msg, expected_page: int = None):
    if not msg or not getattr(msg, "buttons", None): return None
    # 1. Standard Next / » / ⏩ buttons
    for row in msg.buttons:
        for b in row:
            t = (b.text or "").strip()
            if t and not re.search(r"\b(?:prev|previous|back)\b|⏪|⬅️|◀️|«", t, re.I) and NEXT_PAGE_RE.search(t):
                return b
    # 2. Numbered pagination bar like: [ ·1· ] [ 2 ] [ 3 ] [ 4 ] [ ... ] [ 11 ]
    cur_page = None
    num_btns = {}
    for row in msg.buttons:
        for b in row:
            t = (b.text or "").strip()
            m_act = ACTIVE_PAGE_RE.match(t)
            if m_act:
                cur_page = int(m_act.group(1))
            elif re.fullmatch(r"\d{1,3}", t):
                num_btns[int(t)] = b
    base_p = cur_page if cur_page is not None else expected_page
    if base_p is not None and (base_p + 1) in num_btns:
        return num_btns[base_p + 1]

    return None


def find_send_all_button(msg):
    if not msg or not getattr(msg, "buttons", None):
        return None
    for row in msg.buttons:
        for b in row:
            if SEND_ALL_RE.search((b.text or "").strip()):
                return b
    return None

async def click_next_and_refresh(msg, bot_entity=None, wait_sec: float = 2.0):
    nxt = find_next_page_button(msg)
    if not nxt:
        return None
    old_sig = [(b.text or "") for r in (msg.buttons or []) for b in r]
    try:
        await smart_click_button(nxt, bot_entity)
    except Exception:
        try:
            await nxt.click()
        except Exception:
            return None
    await asyncio.sleep(wait_sec)
    updated = await client.get_messages(msg.chat_id, ids=msg.id)
    if not updated or not getattr(updated, "buttons", None):
        return None
    new_sig = [(b.text or "") for r in updated.buttons for b in r]
    return updated if new_sig != old_sig else None


async def tg_interact_primitive(peer: str, action: str, value: str = "", msg_id: int = None, wait_seconds: float = 5.0) -> dict:
    ms = await resolve_dialog_or_channel(peer)
    tgt = ms[0][1] if ms else peer.lstrip("@")
    act = (action or "send").lower()
    if act == "send":
        await client.send_message(tgt, value)
        await asyncio.sleep(min(max(1.5, float(wait_seconds)), 12.0))
        return {"ok": True, "latest": await tg_read_messages_primitive(peer, limit=3, include_links=True)}
    if act == "join_url":
        ent, mid = await resolve_tme_channel_link(value)
        return {"ok": bool(ent), "target_msg_id": mid}
    if act == "click" and msg_id:
        m = await client.get_messages(tgt, ids=int(msg_id))
        if not m or not m.buttons: return {"ok": False, "error": "Message has no buttons"}
        btn = None
        rcm = re.fullmatch(r"r(\d+)c(\d+)", value.strip(), re.I)
        if rcm:
            ri, ci = int(rcm.group(1)), int(rcm.group(2))
            if ri < len(m.buttons) and ci < len(m.buttons[ri]): btn = m.buttons[ri][ci]
        if not btn:
            btn = next((b for r in m.buttons for b in r if value.strip().lower() in (b.text or "").lower()), None)
        if not btn: return {"ok": False, "error": f"Button '{value}' not found"}
        cr = await smart_click_button(btn, str(tgt))
        await asyncio.sleep(min(max(2.0, float(wait_seconds)), 12.0))
        obs_peer = cr.get("switched_bot") or (cr.get("switched_channel") if cr.get("switched_channel") else peer)
        return {"ok": cr.get("ok"), "switched_bot": cr.get("switched_bot"), "latest": await tg_read_messages_primitive(str(obs_peer), limit=3, include_links=True)}
    return {"ok": False, "error": "Unsupported action"}

async def wait_for_media_burst(start_ts: float, initial_wait: float = 22.0, quiet_gap: float = 11.0, max_total: float = 180.0) -> int:
    """Waits for multi-episode bot bursts (e.g. Disney+ Store / File Store streaming S01E01..E12) until quiet for `quiet_gap` seconds."""
    t0, last_seen_ts, count = time.time(), start_ts, 0
    while (time.time() - t0) < max_total and not SKIP_CURRENT_TITLE:
        FILE_COMPLETED_EVENT.clear()
        timeout = initial_wait if count == 0 else quiet_gap
        try:
            await asyncio.wait_for(FILE_COMPLETED_EVENT.wait(), timeout=timeout)
            cur_ts = LAST_DELIVERED_MEDIA.get("ts", 0)
            if cur_ts > last_seen_ts and LAST_DELIVERED_MEDIA.get("verified"):
                last_seen_ts = cur_ts; count += 1
        except asyncio.TimeoutError:
            break
    return count

async def search_tv_series_index_as_user(title: str, target_seasons: list = None, quality_pref: str = None, index_hint: str = None) -> dict:
    """
    Self-deciding Normal-User Navigator for TV Series Index channels:
    - Handles multiple quality buttons per season (e.g. 'SEASON 1 (720p x265)' + 'SEASON 1 (1080p x265)').
    - Handles Force-Join gates ('Join, Movies | Series' + '♻️ Try Again') automatically.
    - Handles 'Choose Options :' multi-quality menus AND direct episode bursts.
    - Detects external Watch-Ads / verification gates safely, notifies owner, and pivots cleanly.
    - Uses live AI button reading (ai_choose_button_from_live_menu) for unfamiliar Telegram menus.
    """
    idx_matches = await resolve_dialog_or_channel(index_hint or TV_SERIES_INDEX_HINT)
    if not idx_matches:
        return {"found": False, "verified": 0, "reason": "TV Series Index channel not found in dialogs."}
    _, idx_cid, idx_name = idx_matches[0]

    series_url = None
    first_ch = normalize_title_key(title)[:1].upper()
    letter_lbl = first_ch if first_ch.isalpha() else "0-9"
    letter_msg_id = None
    try:
        from telethon.tl.types import InputMessagesFilterPinned
        pinned_msgs = [m async for m in client.iter_messages(idx_cid, filter=InputMessagesFilterPinned(), limit=8)]
        recent_msgs = [m async for m in client.iter_messages(idx_cid, limit=15)]
        for pm in pinned_msgs + recent_msgs:
            if pm.buttons and any((b.text or "").strip().upper() == letter_lbl for r in pm.buttons for b in r):
                for r in pm.buttons:
                    for b in r:
                        if (b.text or "").strip().upper() == letter_lbl and getattr(b, "url", None):
                            _, letter_msg_id = await resolve_tme_channel_link(b.url)
                            break
                    if letter_msg_id:
                        break
            if letter_msg_id:
                break
    except Exception:
        pass

    scan_msgs, seen_mids = [], set()
    if letter_msg_id:
        try:
            batch = await client.get_messages(idx_cid, ids=list(range(letter_msg_id, letter_msg_id + 12)))
            for lm in (batch or []):
                if lm and lm.id not in seen_mids:
                    scan_msgs.append(lm)
                    seen_mids.add(lm.id)
        except Exception:
            pass

    compact_q = re.sub(r"[^a-zA-Z0-9]+", "", title)
    search_variants = list(dict.fromkeys(q for q in [title, compact_q, title.split()[0] if len(title.split()[0]) >= 4 else ""] if q))
    for sq in search_variants:
        try:
            async for m in client.iter_messages(idx_cid, search=sq, limit=12):
                if m and m.id not in seen_mids:
                    scan_msgs.append(m)
                    seen_mids.add(m.id)
        except Exception:
            pass

    best_sc = 0.0
    for m in scan_msgs:
        for lk in extract_message_hyperlinks(m):
            sc = score_title_match(lk["label"], title, expected_media_type="series")
            if sc > best_sc and sc >= 65.0:
                best_sc, series_url = sc, lk["url"]

    if not series_url:
        return {"found": False, "verified": 0, "reason": f"'{title}' link not found in {idx_name} (scanned {len(scan_msgs)} index pages)."}

    show_ent, _ = await resolve_tme_channel_link(series_url)
    if not show_ent:
        return {"found": False, "verified": 0, "reason": "Could not open series channel link."}
    await asyncio.sleep(1.0)

    season_btn_map = {}
    try:
        async for sm in client.iter_messages(show_ent, limit=20):
            if not sm.buttons:
                continue
            for r in sm.buttons:
                for b in r:
                    btxt = (b.text or "").strip()
                    if "latest episode" in btxt.lower() or "the movie" in btxt.lower():
                        continue
                    m_s = re.search(r"\bseason\s*0*(\d{1,2})\b", btxt, re.I)
                    if m_s and getattr(b, "url", None):
                        s_int = int(m_s.group(1))
                        existing_urls = [getattr(x, "url", "") for x in season_btn_map.get(s_int, [])]
                        if b.url not in existing_urls:
                            season_btn_map.setdefault(s_int, []).append(b)
    except Exception:
        pass

    if not season_btn_map:
        return {"found": False, "verified": 0, "reason": "No SEASON download buttons found in series channel."}

    seasons_to_get = [s for s in target_seasons if s in season_btn_map] if target_seasons else sorted(season_btn_map.keys())
    total_verified = 0

    for s_num in seasons_to_get:
        if SKIP_CURRENT_TITLE:
            break
        s_buttons = season_btn_map[s_num]
        if quality_pref and len(s_buttons) > 1:
            s_buttons = [max(s_buttons, key=lambda b: score_quality_for_preferences(None, b.text or "", quality_pref))]

        for s_btn in s_buttons:
            if SKIP_CURRENT_TITLE:
                break
            b_label = (s_btn.text or "").strip()
            if ACTIVE_JOB is not None:
                ACTIVE_JOB["season_tag"] = f"S{s_num:02d}"
                ACTIVE_JOB["res_tag"] = extract_resolution_tag(b_label, "")

            tb = urlparse(s_btn.url).path.strip("/").split("/")[0] if "t.me/" in (s_btn.url or "").lower() else None
            min_id = 0
            if tb:
                try:
                    prev_m = await client.get_messages(tb, limit=1)
                    if prev_m:
                        min_id = prev_m[0].id
                except Exception:
                    pass

            start_ts = time.time()
            cr = await smart_click_button(s_btn, tb)
            watch_bot = cr.get("switched_bot") or tb
            if not watch_bot:
                continue

            cur_msg = await wait_for_bot_response(watch_bot, min_msg_id=min_id, max_wait=9.0)
            clicked_local = set()
            for _ in range(6):
                if SKIP_CURRENT_TITLE:
                    break
                insp = inspect_bot_message(cur_msg) if cur_msg else {"state": "EMPTY", "text": "", "buttons": [], "by_kind": {}, "sig": ""}
                st = insp["state"]
                txt_low = (insp.get("text") or "").lower()

                has_ad_gate = (
                    st == "CAPTCHA_BLOCKED"
                    or "watch an ad" in txt_low
                    or any(any(k in (b["text"] or "").lower() for k in ("watch ads", "clicked ads", "verify")) for b in insp.get("buttons", []))
                )
                if has_ad_gate:
                    await client.send_message(
                        "me",
                        f"🛑 <b>External Ad / Verification Gate on @{watch_bot}</b> for <code>{title} S{s_num:02d}</code> ({b_label}).\n"
                        f"<i>Skipped auto-bypass for safety — pivoting to other clean sources automatically.</i>",
                        parse_mode="HTML"
                    )
                    break

                if st == "JOIN_GATE" or "join in my main channel" in txt_low or "please join channel" in txt_low:
                    for jb in insp["by_kind"].get("join_channel", []):
                        if jb.get("url"):
                            await auto_join_channel(jb["url"])
                            await asyncio.sleep(1.5)
                    for b in insp.get("buttons", []):
                        if b.get("url") and "t.me/" in b["url"].lower() and "start=" not in b["url"].lower() and "join" in (b["text"] or "").lower():
                            await auto_join_channel(b["url"])
                            await asyncio.sleep(1.2)
                    rb = insp["by_kind"].get("retry_join", [])
                    if rb:
                        osig = insp["sig"]
                        start_ts = time.time()
                        await smart_click_button(rb[0]["btn"], watch_bot)
                        cur_msg = await wait_for_bot_response(watch_bot, cur_msg.id if cur_msg else None, osig, max_wait=8.0)
                        continue
                    break

                if st == "QUALITY_MENU":
                    q_opts = await collect_confirmed_qualities_across_pages(watch_bot, cur_msg, max_pages=3)
                    if quality_pref and q_opts:
                        q_opts = [max(q_opts, key=lambda o: score_quality_for_preferences(o["descriptor"], o["text"], quality_pref))]
                    for opt in q_opts:
                        if SKIP_CURRENT_TITLE:
                            break
                        if ACTIVE_JOB is not None:
                            ACTIVE_JOB["res_tag"] = opt["descriptor"].get("resolution") or ""
                        if opt.get("url") and "start=" in opt["url"].lower():
                            p = urlparse(opt["url"])
                            qbot = p.path.strip("/").split("/")[0] or watch_bot
                            qsp = parse_qs(p.query).get("start", [""])[0]
                            ts_q = time.time()
                            await client.send_message(qbot, f"/start {qsp}")
                            total_verified += await wait_for_media_burst(ts_q, initial_wait=24.0, quiet_gap=11.0)
                        else:
                            fm = await client.get_messages(watch_bot, ids=opt["msg_id"])
                            bc = next((b for r in (fm.buttons or []) for b in r if (b.text or "").strip() == opt["text"]), None) if fm else None
                            if bc:
                                ts_q = time.time()
                                await smart_click_button(bc, watch_bot)
                                total_verified += await wait_for_media_burst(ts_q, initial_wait=24.0, quiet_gap=11.0)
                        await asyncio.sleep(2.0)
                    break

                if st in ("FILE_DELIVERED", "TEXT_ONLY", "EMPTY"):
                    total_verified += await wait_for_media_burst(start_ts, initial_wait=24.0, quiet_gap=12.0)
                    break

                safe_btns = [b for b in insp.get("buttons", []) if not (b.get("url") and "t.me/" not in b["url"].lower())]
                if safe_btns:
                    ai_btn = await ai_choose_button_from_live_menu({**insp, "buttons": safe_btns}, f"Get {title} Season {s_num} files (skip ads/website buttons)", clicked_local)
                    if ai_btn and f"{cur_msg.id}:{ai_btn['text']}" not in clicked_local:
                        clicked_local.add(f"{cur_msg.id}:{ai_btn['text']}")
                        osig = insp["sig"]
                        start_ts = time.time()
                        rc = await smart_click_button(ai_btn["btn"], watch_bot)
                        if rc.get("switched_bot"):
                            watch_bot = rc["switched_bot"]
                            cur_msg = await wait_for_bot_response(watch_bot, max_wait=7.0)
                        else:
                            cur_msg = await wait_for_bot_response(watch_bot, cur_msg.id, osig, max_wait=7.0)
                        continue
                total_verified += await wait_for_media_burst(start_ts, initial_wait=16.0, quiet_gap=10.0)
                break
            await asyncio.sleep(2.0)

    return {"found": True, "verified": total_verified, "seasons_available": sorted(season_btn_map.keys()), "source": idx_name}

# ============================================================================
# 9. BUTTON CLASSIFIER, INCOMING MEDIA HANDLER & CLOSED-LOOP SERIES DOWNLOADER
# ============================================================================
def extract_menu_breadcrumb(msg_text: str) -> dict:
    """Reads lines like 'ℹ️ Season 1 > 1080p > Blu-ray > H.265' or 'ℹ️ 1080p > WEB-DL > H.264'."""
    out = {"season_num": None, "resolution": "", "source": "", "codec": "", "raw": ""}
    for line in reversed((msg_text or "").splitlines()):
        ln = line.strip()
        if not ln:
            continue
        if ln.startswith(("ℹ", "i ")) or " > " in ln or re.search(r"^(?:ℹ️?\s*)?(?:season\s*\d+|4k|1080p|720p|480p)\b", ln, re.I):
            out["raw"] = ln
            sm = re.search(r"\bseason\s*0*(\d{1,2})\b", ln, re.I)
            if sm:
                out["season_num"] = int(sm.group(1))
            qd = parse_quality_descriptor(ln)
            if qd:
                out["resolution"] = qd.get("resolution") or ""
                out["source"] = qd.get("source") or ""
                out["codec"] = qd.get("codec") or ""
            break
    return out

def classify_button(btn, msg_text: str = "") -> dict:
    txt, url = (getattr(btn, "text", None) or "").strip(), getattr(btn, "url", None) or ""
    low, msg_low = txt.lower(), (msg_text or "").lower()
    plain_low = strip_emojis_and_diacritics(txt).strip().lower()
    raw_cb = getattr(btn, "data", None)
    cb_str = raw_cb.decode("utf-8", errors="ignore") if isinstance(raw_cb, (bytes, bytearray)) else str(raw_cb or "")
    has_ep_or_season_header = bool(re.search(r"\b(?:total\s+episodes?|season\s*0*\d+|select\s+season|select\s+quality|choose\s+options?)\b", msg_low))
    is_search_page = bool(
        (re.search(r"\b(?:found\s+[\d,]+\s+results?|[\d,]+\s+titles?|search\s+results|choose\s+the\s+correct\s+title|page\s+\d+\s+of\s+\d+)\b", msg_low)
         or msg_text.strip().startswith(("🔍", "🔎")))
        and not has_ep_or_season_header
    )

    info = {"text": txt, "url": url, "cb_str": cb_str, "btn": btn, "kind": "unknown", "season_num": None, "ep_num": None, "quality": None, "size_mb": parse_size_mb(txt)}
    if any(w in low for w in AD_PROMO_WORDS): info["kind"] = "ad_promo"; return info
    if any(w in low for w in ["captcha", "verify", "i am not a robot", "human", "shortlink", "unlock token", "buy premium", "pay "]) or (url and "t.me/" not in url.lower() and any(w in low for w in ["verify", "token", "unlock"])):
        info["kind"] = "captcha_or_verify"; return info
    if url and "t.me/" in url.lower() and "start=" not in url.lower() and any(w in low for w in ["join", "subscribe", "backup", "updates"]) and "adult" not in low:
        info["kind"] = "join_channel"; return info
    if any(w in low for w in ["try again", "i joined", "joined", "refresh", "check again"]): info["kind"] = "retry_join"; return info
    if re.search(r"\bback\b|🔙|go\s+back", low): info["kind"] = "back"; return info
    if re.search(r"\b(?:prev|previous)\b|⏪|⬅|⏮|◀|«", low): info["kind"] = "prev_page"; return info
    if NEXT_PAGE_RE.search(txt): info["kind"] = "next_page"; return info
    if any(k in low for k in ["close", "❌", "cancel", "auto-delete", "subtitles", "about file", "report issue"]): info["kind"] = "close"; return info
    if SEND_ALL_RE.search(txt): info["kind"] = "download"; return info
    if (
        ACTIVE_PAGE_RE.match(txt)
        or re.fullmatch(r"(?:pages?\s*)?\d{1,3}\s*/\s*\d{1,3}", low)
        or re.fullmatch(r"(?:\d{1,3}|\.{2,3}|…)", txt)
    ):
        info["kind"] = "page_num"; return info
    if re.fullmatch(r"all(?:\s+qualit\w*)?", low): info["kind"] = "quality_filter"; return info
    if re.search(r"\b(?:pdf|epub|cbz|cbr|chapter\s*\d+|manga|novel|zip|rar)\b", low):
        info["kind"] = "non_video"; return info
    if re.search(r"\bwatch\s+show\b", plain_low):
        info["kind"] = "close"; return info
    if re.fullmatch(r"episodes?\s*[·•:\-]\s*\d+", plain_low):
        info["kind"] = "all_episodes_btn"; return info
    if is_search_page: info["kind"] = "title"; info["quality"] = parse_quality_descriptor(txt); return info
    if not re.search(r"\bS\d{1,2}M\d{1,2}\b", txt, re.I):
        em = re.search(r"\b(?:S0*(\d{1,2})\s*)?(?:E|EP\.?|Episode\s*)0*(\d{1,3})\b", txt, re.I)
        if em: info["kind"], info["season_num"], info["ep_num"], info["quality"] = "episode", (int(em.group(1)) if em.group(1) else None), int(em.group(2)), parse_quality_descriptor(txt); return info
    if re.search(r"^(?:season\s*0*\d{1,2}|s0*\d{1,2}(?:\s*[·•\-]\s*\d+\s*eps?)?)\b", plain_low) or ("season" in plain_low and re.search(r"\b0*\d{1,2}\b", plain_low) and "seasons" not in plain_low and len(plain_low) <= 34):
        nm = re.search(r"(?:season\s*|s)0*(\d{1,2})", plain_low)
        info["kind"], info["season_num"] = "season", (int(nm.group(1)) if nm else None); return info
    if not is_search_page:
        lep = detect_loose_episode_num(txt, allow_unpadded=True)
        if lep is not None:
            info["kind"], info["ep_num"], info["quality"] = "episode", lep, parse_quality_descriptor(txt)
            return info
    qd = parse_quality_descriptor(txt)
    if qd:
        leftover = re.sub(
            r"\b(?:4k|uhd|144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|"
            r"blu-?ray|bdrip|brrip|remux|web-?dl|webrip|hdrip|dvdrip|hdts|ts|cam|camrip|hdcam|"
            r"h\.?264|h\.?265|x264|x265|hevc|av1|vp9|10-?bit|hdr10\+?|hdr|dv|standard|other)\b",
            " ", strip_emojis_and_diacritics(txt), flags=re.I
        )
        leftover = re.sub(r"[^a-zA-Z0-9]+", "", leftover).strip()
        if info["size_mb"] == 0 and (
            len(leftover) <= 3
            or any(w in msg_low for w in ["select quality", "choose options", "quality", "resolution", "select format"])
            or " > " in msg_text
        ):
            info["kind"], info["quality"] = "quality", qd
            return info
        if info["size_mb"] > 0:
            info["kind"], info["quality"] = "download", qd
            return info
        info["quality"] = qd
    if re.fullmatch(r"(?:🇬🇧|🇮🇳|🇯🇵|🇰🇷|🇪🇹|🇹🇷|🎧|🔊|\s)*(?:english|hindi|japanese|korean|amharic|turkish|dual\s*audio|multi\s*audio|dubbed|subbed)(?:\s*↗)?", low):
        info["kind"], info["quality"] = "language", qd; return info
    if info["size_mb"] > 0 or any(w in low for w in ["get file", "download", "send all", "watch now"]): info["kind"] = "download"; return info
    if len(txt) >= 2: info["kind"] = "title"
    return info


def inspect_bot_message(msg) -> dict:
    if not msg: return {"msg": None, "text": "", "buttons": [], "by_kind": {}, "state": "EMPTY", "sig": ""}
    txt, low, items, by_kind = (msg.text or msg.message or "").strip(), (msg.text or msg.message or "").strip().lower(), [], {}
    if msg.buttons:
        for ri, row in enumerate(msg.buttons):
            for ci, btn in enumerate(row):
                c = classify_button(btn, txt)
                if c["kind"] == "ad_promo": continue
                c["row"], c["col"] = ri, ci; items.append(c); by_kind.setdefault(c["kind"], []).append(c)
    has_media = bool(msg.video or (msg.document and (msg.file.size or 0) >= MIN_VIDEO_SIZE_BYTES))
    if has_media: st = "FILE_DELIVERED"
    elif by_kind.get("captcha_or_verify") or any(w in low for w in ["complete the captcha", "verify you are human", "solve captcha", "buy premium"]): st = "CAPTCHA_BLOCKED"
    elif by_kind.get("join_channel") or "must join" in low: st = "JOIN_GATE"
    elif any(w in low for w in ["no results", "not found", "couldn't find", "no matching", "0 results", "no files found"]): st = "NO_RESULT"
    elif by_kind.get("season") and not by_kind.get("episode"): st = "SEASON_MENU"
    elif by_kind.get("quality") and not by_kind.get("episode") and len(by_kind.get("quality", [])) >= max(1, len(by_kind.get("title", []))): st = "QUALITY_MENU"
    elif by_kind.get("language") and not by_kind.get("title"): st = "LANGUAGE_MENU"
    elif by_kind.get("title") and not by_kind.get("episode"): st = "TITLE_LIST"
    elif by_kind.get("episode") or by_kind.get("download"): st = "EPISODE_OR_FILE_GRID"
    elif items: st = "UNKNOWN_MENU"
    else: st = "TEXT_ONLY"
    return {"msg": msg, "text": txt, "buttons": items, "by_kind": by_kind, "state": st, "sig": f"{msg.id}:{txt[:120]}:{'|'.join(x['text'] for x in items)}"}

async def ai_choose_button_from_live_menu(insp: dict, goal: str, clicked: set):
    if not GEMINI_KEYS or not insp.get("buttons"): return None
    mid = insp["msg"].id
    bl = []
    for i, b in enumerate(insp["buttons"]):
        btxt = b["text"]
        used = " [USED]" if f"{mid}:{btxt}" in clicked else ""
        bl.append(f'  {i}: "{btxt}" (kind={b["kind"]}){used}')
    res = await ask_gemini_json(f"Goal: {goal}\nBot Message:\n{insp['text'][:350]}\nButtons:\n" + "\n".join(bl) + '\nPick best index (or -1). JSON: {"button_index": 0}')
    if isinstance(res, dict) and isinstance(res.get("button_index"), int) and 0 <= res["button_index"] < len(insp["buttons"]):
        return insp["buttons"][res["button_index"]]
    return None

FILE_FOOTER_BTNS = ("auto-delete", "close", "subtitles", "about file", "report issue")

def _is_file_footer_only(msg) -> bool:
    if not msg or not msg.buttons:
        return False
    btexts = [(b.text or "").strip().lower() for r in msg.buttons for b in r]
    return bool(btexts) and all(any(k in t for k in FILE_FOOTER_BTNS) for t in btexts)

async def find_latest_bot_message(bot_entity: str, tracked_msg_id: int = None, min_msg_id: int = 0, prefer_new_after: int = 0, old_sig: str = ""):
    floor_id = max(min_msg_id or 0, prefer_new_after or 0)
    if floor_id > 0 or not tracked_msg_id:
        try:
            for m in await client.get_messages(bot_entity, limit=8):
                if not m or m.out or m.id <= floor_id:
                    continue
                if m.video or (m.document and (m.file.size or 0) >= MIN_VIDEO_SIZE_BYTES):
                    continue
                if m.buttons and not _is_file_footer_only(m):
                    return m
                if not tracked_msg_id and m.text and len(m.text.strip()) > 3 and not re.match(r"^(?:checking|loading|searching|fetching|please\s+wait|wait\b|processing)", strip_emojis_and_diacritics(m.text).strip(), re.I):
                    return m
        except Exception:
            pass

    if tracked_msg_id:
        try:
            m = await client.get_messages(bot_entity, ids=tracked_msg_id)
            if m and (m.buttons or m.video or m.document):
                return m
        except Exception:
            pass
    return None


async def wait_for_bot_response(bot_entity: str, tracked_msg_id: int = None, old_sig: str = "", min_msg_id: int = 0, max_wait: float = 6.5):
    anchor_id = max(min_msg_id or 0, tracked_msg_id or 0)
    fallback_text_msg = None
    for _ in range(max(1, int(max_wait / 0.5))):
        if SKIP_CURRENT_TITLE:
            return None
        await asyncio.sleep(0.5)
        m = await find_latest_bot_message(bot_entity, tracked_msg_id, min_msg_id, prefer_new_after=anchor_id, old_sig=old_sig)
        if m:
            mi = inspect_bot_message(m)
            if mi["sig"] != old_sig:
                if mi["state"] == "TEXT_ONLY" and not m.buttons:
                    fallback_text_msg = m
                    continue
                return m
    return await find_latest_bot_message(bot_entity, tracked_msg_id, min_msg_id, prefer_new_after=anchor_id, old_sig=old_sig) or fallback_text_msg



def score_quality_for_preferences(qd: dict, btn_text: str, q_pref: str = None, l_pref: str = None, a_pref: str = None) -> float:
    qd, low = qd or parse_quality_descriptor(btn_text) or {}, (btn_text or "").lower()
    sc = float(qd.get("rank", 0))
    res = (qd.get("resolution") or "").upper()
    codec = (qd.get("codec") or "").lower()

    if not _is_allowed_resolution(res, q_pref):
        sc -= 5000.0
    elif res in ALLOWED_RESOLUTIONS:
        sc += 300.0
    if codec in ("x264", "x265"):
        sc += 180.0
    elif codec in ("av1", "vp9"):
        sc -= 300.0
    if qd.get("audio_tier", 1) == 3:
        sc += 260.0
    elif qd.get("audio_tier", 1) == 2:
        sc += 180.0
    if qd.get("is_sub") or re.search(r"\b(?:esub|msub|sub(?:s|bed)?)\b", low):
        sc += 90.0

    if q_pref:
        qp = q_pref.lower().strip()
        if qp == "best":
            sc += float(qd.get("rank", 0)) * 0.5
        elif all(tok in low for tok in re.split(r"[\s_\-]+", qp) if tok):
            sc += 2000.0
        elif res and res.lower() in qp:
            sc += 1200.0
    if l_pref and (l_pref.lower() in [l.lower() for l in qd.get("languages", [])] or l_pref.lower() in low):
        sc += 900.0
    if a_pref == "dubbed" and (qd.get("is_dub") or qd.get("audio_tier", 1) >= 2):
        sc += 800.0
    elif a_pref == "dual" and qd.get("audio_tier", 1) >= 2:
        sc += 800.0
    elif a_pref == "multi" and qd.get("audio_tier", 1) == 3:
        sc += 800.0
    return sc


async def collect_confirmed_qualities_across_pages(bot_entity: str, start_msg, max_pages: int = 5) -> list:
    confirmed, seen, cur = [], set(), start_msg
    for pi in range(max_pages):
        if not cur or SKIP_CURRENT_TITLE: break
        insp = inspect_bot_message(cur)
        for item in insp["by_kind"].get("quality", []) + [d for d in insp["by_kind"].get("download", []) if d.get("quality")]:
            qd = item.get("quality") or parse_quality_descriptor(item["text"])
            if not qd or qd["variant_key"] in seen: continue
            seen.add(qd["variant_key"])
            confirmed.append({"bot_entity": bot_entity, "msg_id": cur.id, "text": item["text"], "url": item["url"], "cb_str": item["cb_str"], "descriptor": qd, "label": qd["display_label"] or item["text"]})
        nxt = insp["by_kind"].get("next_page", [])
        if nxt and pi + 1 < max_pages:
            osig = insp["sig"]; await smart_click_button(nxt[0]["btn"], bot_entity)
            cur = await wait_for_bot_response(bot_entity, cur.id, osig, max_wait=4.5)
            if not cur or inspect_bot_message(cur)["sig"] == osig: break
        else: break
    confirmed.sort(key=lambda x: (x["descriptor"].get("rank", 0), x["label"]))
    return confirmed

async def exists_live_in_storage(pub_title: str, ep_tag: str, vk: str, dest_ch: int = None, file_unique_id: str = None, file_size: int = 0, live_tg_fallback: bool = False) -> bool:
    """Fast SQLite zero-duplicate check (<1ms); optional live Telegram search only when explicitly requested."""
    clean_t = normalize_title_key(pub_title)
    b_vk, _, _ = canonical_quality_bucket(vk, extract_resolution_tag(vk, ""))
    chk_vk = b_vk if b_vk != "STANDARD" else (vk or "STD").upper()

    if is_already_in_any_channel(pub_title, ep_tag, chk_vk) or is_already_in_any_channel(pub_title, ep_tag, vk):
        return True

    conn = sqlite3.connect("storage_index.db")
    try:
        if file_unique_id and len(str(file_unique_id)) >= 12:
            if conn.execute("SELECT 1 FROM media_mirror WHERE file_unique_id=? LIMIT 1", (str(file_unique_id),)).fetchone():
                conn.close(); return True
        if clean_t != "unknown" and file_size and int(file_size) >= MIN_VIDEO_SIZE_BYTES:
            lo, hi = int(file_size * 0.985), int(file_size * 1.015)
            if conn.execute("SELECT 1 FROM media_mirror WHERE clean_title=? AND ep_tag=? AND file_size BETWEEN ? AND ? LIMIT 1", (clean_t, ep_tag.upper(), lo, hi)).fetchone():
                conn.close(); return True
    except Exception:
        pass
    conn.close()

    if not live_tg_fallback:
        return False

    cids = [dest_ch] if dest_ch else list(dict.fromkeys([int(r[0]) for r in get_all_registered_storage_channels(include_disabled=False)] + list(load_all_channels_from_db().values())))
    target_res = extract_resolution_tag(vk, "")
    for cid in cids:
        if not cid:
            continue
        try:
            async for m in client.iter_messages(cid, search=pub_title, limit=25):
                if not (m.video or m.document):
                    continue
                fn = (m.file.name if m.file else "") or ""
                txt = f"{fn}\n{m.text or ''}"
                if not is_strict_title_and_year_match(txt, clean_t):
                    continue
                m_ep = extract_season_ep_tag(txt, "S01")
                if m_ep != ep_tag.upper():
                    continue
                m_res = extract_resolution_tag(txt, "") or "STD"
                mb_key, _, _ = canonical_quality_bucket(extract_movie_variant_key(txt, m_res, extract_audio_tier(txt)), m_res)
                m_vk = mb_key if mb_key != "STANDARD" else m_res
                if m_vk == chk_vk or m_vk == vk.upper() or (m_ep == "MOVIE" and target_res and m_res == target_res):
                    record_indexed_file(cid, m.id, clean_t, m_ep, m_res, m_vk, extract_audio_tier(txt), fn or pub_title)
                    return True
        except Exception:
            pass
    return False

async def startup_hydrate_index():
    """Hydrates 100% of every storage channel into SQLite after Render redeploys using batched commits."""
    await asyncio.sleep(6.0)
    ch_map = load_all_channels_from_db()
    ich = SERIES_INDEX_CHANNEL or ch_map.get("series_index", 0)
    hydrated = 0
    for cid in list(dict.fromkeys([int(r[0]) for r in get_all_registered_storage_channels(include_disabled=False)] + [c for c in ch_map.values() if c and c != ich])):
        db_batch = []
        async for m in iter_channel_messages_safe(cid, limit=None):
            if not (m.video or m.document):
                continue
            fn = (m.file.name if m.file else "") or ""
            txt = f"{fn}\n{m.text or ''}"
            rfn = extract_real_filename(fn, m.text or "")
            ct = normalize_title_key(rfn)
            if ct == "unknown":
                continue
            ep = extract_season_ep_tag(txt, "S01")
            rt = extract_resolution_tag(txt, "") or "STD"
            at = extract_audio_tier(txt)
            b_key, _, _ = canonical_quality_bucket(extract_movie_variant_key(txt, rt, at), rt)
            vk = b_key if b_key != "STANDARD" else rt
            db_batch.append((cid, m.id, ct, make_slug_key(ct), ep, rt, vk, at, rfn))
            hydrated += 1
            if len(db_batch) >= 100:
                batch_record_indexed_files(db_batch)
                db_batch.clear()
        if db_batch:
            batch_record_indexed_files(db_batch)
    print(f"📦 Startup hydration indexed 100% of channels ({hydrated} files).")

@client.on(events.NewMessage(incoming=True))
async def on_media_arrival(event):
    global LAST_DELIVERED_MEDIA
    if CHCRAWL_RUNNING: return
    if not event.is_private: return
    sender = await event.get_sender()
    if not getattr(sender, "bot", False) or not (event.video or event.document): return
    msg = event.message
    sz = (msg.file.size if msg.file else 0) or 0
    raw_fn = (msg.file.name if msg.file else None) or (msg.text or "Media.mkv").split("\n")[0]
    if sz < MIN_VIDEO_SIZE_BYTES or raw_fn.lower().endswith((".srt", ".sub", ".ass", ".zip", ".rar", ".txt")): return
    f_uid = str(getattr(getattr(msg, "document", None), "id", "") or "")
    fid = f"{msg.id}_{sz}"
    if fid in CAPTURED_FILES: return
    CAPTURED_FILES.add(fid)

    cap = msg.text or ""; rfn = extract_real_filename(raw_fn, cap); comb = f"{rfn}\n{cap}"
    job = ACTIVE_JOB or {}
    job_clean = job.get("clean_title", "")
    job_year = job.get("year")
    sender_uname = (getattr(sender, "username", "") or "").lower()
    is_active_bot_ep = bool(
        job_clean
        and job.get("ep_tag", "").startswith("S")
        and sender_uname in {b.lower() for b in get_configured_search_bots()}
        and extract_season_ep_tag(comb, job.get("season_tag", "S01")) != "MOVIE"
    )
    if job_clean and not is_active_bot_ep and not is_strict_title_and_year_match(rfn, job_clean, job_year):
        FILE_COMPLETED_EVENT.set(); return

    t_meta = job_clean or normalize_title_key(rfn)
    if not t_meta or t_meta == "unknown": FILE_COMPLETED_EVENT.set(); return

    # ALWAYS trust the actual episode tag inside the incoming file/caption FIRST (fixes S02E01 stamped as S02E06!)
    detected_ep = extract_season_ep_tag(comb, job.get("season_tag", "S01"))
    if MOVIES_ONLY and (detected_ep != "MOVIE" or detect_series_signal(comb)):
        FILE_COMPLETED_EVENT.set()
        return
    ep = "MOVIE" if MOVIES_ONLY else (detected_ep if detected_ep != "MOVIE" else (job.get("ep_tag") or "MOVIE"))

    is_hindi_dub = bool(re.search(r"\b(?:hindi\s*dub(?:bed)?|hin\s*dub|dubbed\s*in\s*hindi)\b", f"{raw_fn} {cap}", re.I))
    is_amh_dub = bool(re.search(r"ትርጉም|በትርጉም|hindi_amharic", f"{raw_fn} {cap} {getattr(sender, 'first_name', '')}".lower()))
    if is_hindi_dub or is_amh_dub:
        meta = await fetch_exact_dub_meta(rfn, job_year or extract_year_from_text(rfn), force_type="movie" if MOVIES_ONLY else ("series" if ep != "MOVIE" else "movie"))
    else:
        meta = await fetch_meta(t_meta, job_year or extract_year_from_text(rfn), force_type="movie" if MOVIES_ONLY else ("series" if ep != "MOVIE" else None))
    if is_amh_dub and (meta.get("language") or "").lower() == "am":
        is_amh_dub = False
    pk = normalize_title_key(meta.get("public_title") or t_meta)
    if pk == "unknown": FILE_COMPLETED_EVENT.set(); return

    sp = extract_tech_specs(raw_fn, cap, sz, meta, amharic_dubbed=is_amh_dub)
    cat = detect_category(rfn, cap, meta, amharic_dubbed=is_amh_dub)
    dest = await get_or_create_genre_channel(cat)
    rt = extract_resolution_tag(comb, job.get("res_tag", "")) or "STD"
    tk = job_clean or pk
    b_key, _, _ = canonical_quality_bucket(extract_movie_variant_key(comb, rt, sp["audio_tier"]), rt)
    vk = ("AMH_DUB_" if is_amh_dub else "") + (b_key if b_key != "STANDARD" else rt)

    flight_key = f"{pk}:{ep}:{vk}"
    if flight_key in IN_FLIGHT_UPLOADS:
        FILE_COMPLETED_EVENT.set()
        return
    IN_FLIGHT_UPLOADS.add(flight_key)
    try:
        if await exists_live_in_storage(meta["public_title"], ep, vk, dest_ch=None, file_unique_id=f_uid, file_size=sz):
            LAST_DELIVERED_MEDIA = {"verified": True, "title": meta["public_title"], "ep_tag": ep, "variant": vk, "ts": time.time()}
            FILE_COMPLETED_EVENT.set()
            return
        if cat == "amharic" and not is_amh_dub:
            sent = await publish_raw_amharic_with_buttons(dest, msg)
        elif is_amh_dub:
            sent = await publish_poster_and_movie(dest, msg.media, None, build_final_caption(raw_fn, cap, meta, sz, ep, amharic_dubbed=True), meta, amharic_dubbed=True)
        else:
            sent = await publish_file_with_green_buttons(dest, msg.media, build_final_caption(raw_fn, cap, meta, sz, ep), is_series=(ep != "MOVIE"))

        sid = sent.id if sent else 0
        record_indexed_file(dest, sid, tk, ep, rt, vk, sp["audio_tier"], rfn)
        record_indexed_file(dest, sid, pk, ep, rt, vk, sp["audio_tier"], rfn)
        if sid:
            conn = sqlite3.connect("storage_index.db")
            _flush_mirror_and_index(conn, [(dest, sid, f_uid or str(sid), sz, "video" if event.video else "document", rfn, (cap or "")[:1500], pk, ep, rt, vk, sp["audio_tier"], int(time.time()))])
            conn.close()
        if ep != "MOVIE" and re.match(r"^S\d{2}E\d{2,4}$", ep):
            await update_series_index_card({**meta, "is_series": True}, ep)
        LAST_DELIVERED_MEDIA = {"verified": True, "title": meta["public_title"], "ep_tag": ep, "variant": vk, "ts": time.time()}
        await client.send_message("me", f"✅ <b>Published:</b> <code>{meta['public_title']}</code> [{ep} • {format_variant_key_human(vk, rt)}] ➔ {CATEGORY_EMOJIS.get(cat, '📁')} <code>{cat.upper()}</code>", parse_mode="HTML")
    except FloodWaitError as fw:
        await asyncio.sleep(min(fw.seconds + 2, 30))
    except Exception as e:
        print(f"⚠️ Publish error: {redact_secrets(e)}")
    finally:
        IN_FLIGHT_UPLOADS.discard(flight_key)
        FILE_COMPLETED_EVENT.set()

async def _walk_single_grid_pages(initial_msg, query: str, season_num: int, active_res: str, target_eps: set = None, target_year: int = None, bot_entity: str = None, q_pref: str = None, l_pref: str = None, a_pref: str = None, pick_best_movie_only: bool = False) -> int:
    bot_entity = bot_entity or SOURCE_BOT
    if ACTIVE_JOB is not None:
        ACTIVE_JOB["season_tag"], ACTIVE_JOB["res_tag"] = f"S{season_num:02d}", (active_res or "")
    mid, cur, page, verified, rem = initial_msg.id, initial_msg, 1, 0, (set(target_eps) if target_eps else None)
    clean_title = (ACTIVE_JOB or {}).get("clean_title", query)

    seen_page_sigs = set()
    while not SKIP_CURRENT_TITLE and cur and page <= 250:
        insp = inspect_bot_message(cur)
        if insp["state"] == "CAPTCHA_BLOCKED":
            await client.send_message("me", f"🛑 <b>CAPTCHA/Verification on @{bot_entity}</b> — paused.", parse_mode="HTML")
            break

        skip_kinds = ("next_page", "prev_page", "back", "close", "join_channel", "captcha_or_verify", "page_num", "quality_filter", "quality", "non_video")
        bmap, order, has_labelled_res_for_ep = {}, [], set()
        for it in insp["buttons"]:
            if it["kind"] in skip_kinds:
                continue
            if any(skip in (it["text"] or "").lower() for skip in ("send all", "seasons", "watch show", "back", "close")):
                continue
            if it.get("ep_num") is not None and extract_resolution_tag(it["text"], ""):
                has_labelled_res_for_ep.add(it["ep_num"])

        for it in insp["buttons"]:
            if it["kind"] in skip_kinds:
                continue
            txt, low_t, en = it["text"], (it["text"] or "").lower(), it.get("ep_num")
            if any(skip in low_t for skip in ("send all", "seasons", "watch show", "back", "close")):
                continue
            if target_year and en is None and (yrs := [int(y) for y in re.findall(r"\b(19[5-9]\d|20[0-3]\d)\b", txt)]) and target_year not in yrs:
                continue
            if en is not None:
                if rem is not None and en not in rem:
                    continue
                ep = f"S{season_num:02d}E{en:02d}"
                if not extract_resolution_tag(txt, "") and en in has_labelled_res_for_ep:
                    continue
            else:
                if rem is not None:
                    continue
                ep = "MOVIE"
            bc_raw = extract_menu_breadcrumb(insp["text"])["raw"]
            meta_txt = f"{txt} {bc_raw}".strip()
            br = extract_resolution_tag(meta_txt, active_res or "") or "STD"
            if not _is_allowed_resolution(br, q_pref):
                continue
            bt = extract_audio_tier(meta_txt)
            b_key, _, _ = canonical_quality_bucket(extract_movie_variant_key(meta_txt, br, bt), br)
            vk = b_key if b_key != "STANDARD" else br
            sc = score_quality_for_preferences(it.get("quality"), meta_txt, q_pref, l_pref, a_pref) + it.get("size_mb", 0.0) * 0.05
            ik = (ep, br, vk, en)
            if ik not in bmap:
                order.append(ik)
                bmap[ik] = (sc, it["btn"], bt)
            elif sc > bmap[ik][0]:
                bmap[ik] = (sc, it["btn"], bt)

        is_movie_only_page = bool(order) and all(x[0] == "MOVIE" for x in order)
        if (q_pref or pick_best_movie_only) and order:
            order.sort(key=lambda k: bmap[k][0], reverse=True)
            if is_movie_only_page:
                order = order[:1]


        missing_order = []
        for ep, br, vk, en in order:
            if await exists_live_in_storage(clean_title, ep, vk):
                if rem is not None and en in rem:
                    rem.discard(en)
                verified += 1
            else:
                missing_order.append((ep, br, vk, en))

        send_all_btn = next((it["btn"] for it in insp["buttons"] if SEND_ALL_RE.search(it["text"] or "")), None) if (rem is None and len(missing_order) >= 2) else None
        if send_all_btn:
            ts0 = time.time()
            await smart_click_button(send_all_btn, bot_entity)
            verified += await wait_for_media_burst(ts0, initial_wait=30.0, quiet_gap=18.0, max_total=900.0)
        else:
            for ep, br, vk, en in missing_order:
                if SKIP_CURRENT_TITLE:
                    break
                _, btn, bt = bmap[(ep, br, vk, en)]
                if ACTIVE_JOB is not None:
                    ACTIVE_JOB["ep_tag"], ACTIVE_JOB["res_tag"] = ep, br
                for _attempt in range(2):
                    FILE_COMPLETED_EVENT.clear()
                    pts = LAST_DELIVERED_MEDIA.get("ts", 0)
                    click_btn = btn
                    if _attempt > 0:
                        try:
                            ref_m = await client.get_messages(bot_entity, ids=mid)
                            if ref_m and ref_m.buttons:
                                fresh_b = next((b for r in ref_m.buttons for b in r if (b.text or "").strip() == (btn.text or "").strip()), None)
                                if fresh_b:
                                    click_btn = fresh_b
                        except Exception:
                            pass
                    cr = await smart_click_button(click_btn, bot_entity)
                    if cr.get("external_url"):
                        return verified
                    try:
                        await asyncio.wait_for(FILE_COMPLETED_EVENT.wait(), timeout=28 if _attempt == 0 else 35)
                        if LAST_DELIVERED_MEDIA.get("ts", 0) > pts and LAST_DELIVERED_MEDIA.get("verified"):
                            verified += 1
                            if rem is not None and en in rem:
                                rem.discard(en)
                            break
                    except asyncio.TimeoutError:
                        await asyncio.sleep(1.5)
                await asyncio.sleep(1.5)


        if (rem is not None and len(rem) == 0) or (pick_best_movie_only and is_movie_only_page and verified > 0):

            break

        try:
            ref = await client.get_messages(bot_entity, ids=mid)
            if ref and ref.buttons:
                cur = ref
        except Exception:
            pass
        cur_insp = inspect_bot_message(cur)
        seen_page_sigs.add(cur_insp["sig"])
        nxt_list = cur_insp["by_kind"].get("next_page", [])
        nxt_btn = nxt_list[0]["btn"] if nxt_list else find_next_page_button(cur, expected_page=page)
        if not nxt_btn:
            break

        osig, advanced = cur_insp["sig"], False
        for _retry in range(3):
            if _retry > 0:
                await asyncio.sleep(4.0)
            await smart_click_button(nxt_btn, bot_entity)
            for _w in range(14):
                await asyncio.sleep(0.5)
                try:
                    edited = await client.get_messages(bot_entity, ids=mid)
                except Exception:
                    edited = None
                if edited and edited.buttons:
                    nsig = inspect_bot_message(edited)["sig"]
                    if nsig != osig and nsig not in seen_page_sigs:
                        cur = edited
                        advanced = True
                        break
                newer = await find_latest_bot_message(bot_entity, min_msg_id=cur.id)
                if newer and newer.buttons:
                    nsig = inspect_bot_message(newer)["sig"]
                    if nsig != osig and nsig not in seen_page_sigs:
                        cur = newer
                        mid = newer.id
                        advanced = True
                        break
            if advanced:
                break
        if not advanced:
            break
        page += 1
    return verified


async def download_from_grid(initial_msg, query: str, season_num: int, active_res: str, target_eps: set = None, target_year: int = None, bot_entity: str = None, q_pref: str = None, l_pref: str = None, a_pref: str = None, pick_best_movie_only: bool = False) -> int:
    """Walks ALL resolution filter tabs (480p -> 540p -> 720p -> 1080p) AND all pages (1..100)."""
    bot_entity = bot_entity or SOURCE_BOT
    insp0 = inspect_bot_message(initial_msg)
    res_tabs = [it for it in insp0["by_kind"].get("quality", []) if extract_resolution_tag(it["text"], "")]

    if len(res_tabs) >= 2 and insp0["by_kind"].get("episode"):
        if q_pref:
            res_tabs = [max(res_tabs, key=lambda t: score_quality_for_preferences(t.get("quality"), t["text"], q_pref, l_pref, a_pref))]
        total_v, cur_msg = 0, initial_msg
        for tab in res_tabs:
            if SKIP_CURRENT_TITLE:
                break
            tab_res = extract_resolution_tag(tab["text"], "")
            try:
                fresh = await client.get_messages(bot_entity, ids=cur_msg.id) or cur_msg
                tbtn = next((b for r in (fresh.buttons or []) for b in r if (b.text or "").strip().lower() == tab["text"].strip().lower()), None)
                if tbtn:
                    osig = inspect_bot_message(fresh)["sig"]
                    await smart_click_button(tbtn, bot_entity)
                    for _ in range(10):
                        await asyncio.sleep(0.5)
                        try:
                            ed = await client.get_messages(bot_entity, ids=fresh.id)
                        except Exception:
                            ed = None
                        if ed and ed.buttons and inspect_bot_message(ed)["sig"] != osig:
                            cur_msg = ed
                            break
                        nw = await find_latest_bot_message(bot_entity, min_msg_id=fresh.id)
                        if nw and nw.buttons and inspect_bot_message(nw)["sig"] != osig:
                            cur_msg = nw
                            break
            except Exception:
                pass
            total_v += await _walk_single_grid_pages(cur_msg, query, season_num, tab_res or active_res, target_eps, target_year, bot_entity, q_pref, l_pref, a_pref, pick_best_movie_only=pick_best_movie_only)
        return total_v

    return await _walk_single_grid_pages(initial_msg, query, season_num, active_res, target_eps, target_year, bot_entity, q_pref, l_pref, a_pref, pick_best_movie_only=pick_best_movie_only)



def _menu_branch_sig(insp: dict) -> str:
    st = insp.get("state", "")
    bc_raw = extract_menu_breadcrumb(insp.get("text", ""))["raw"]
    items = [
        b["text"] for b in insp.get("buttons", [])
        if b.get("kind") not in ("back", "next_page", "prev_page", "close", "page_num")
    ]
    return f"{st}:{bc_raw}:{','.join(items[:6])}"


def _new_nav_state(max_transitions: int = 25) -> dict:
    return {
        "visited_branches": set(),
        "completed_branches": set(),
        "transitions": 0,
        "max_transitions": max(5, int(max_transitions or 25)),
    }


async def _click_go_back(bot_entity: str, cur_msg, nav_state: dict):
    """Marks current branch done, presses Go back (kind == 'back'), and returns the parent menu."""
    if not cur_msg or SKIP_CURRENT_TITLE or nav_state["transitions"] >= nav_state["max_transitions"]:
        return None
    try:
        live = await client.get_messages(bot_entity, ids=cur_msg.id) or cur_msg
    except Exception:
        live = cur_msg
    insp = inspect_bot_message(live)
    cur_branch = _menu_branch_sig(insp)
    nav_state["visited_branches"].add(cur_branch)
    nav_state["completed_branches"].add(cur_branch)

    bk = insp["by_kind"].get("back", [])
    if not bk:
        return None

    osig = insp["sig"]
    nav_state["transitions"] += 1
    await smart_click_button(bk[0]["btn"], bot_entity)
    upd = await wait_for_bot_response(bot_entity, live.id, osig, max_wait=5.5)
    if upd and inspect_bot_message(upd)["sig"] != osig:
        return upd
    return None


async def _step_back_to_season_menu(bot_entity: str, cur_msg, nav_state: dict, max_hops: int = 6):
    """Steps Go back upward until reaching SEASON_MENU or hitting the transition cap."""
    cur = cur_msg
    for _ in range(max_hops):
        if not cur or SKIP_CURRENT_TITLE or nav_state["transitions"] >= nav_state["max_transitions"]:
            return None
        try:
            cur = await client.get_messages(bot_entity, ids=cur.id) or cur
        except Exception:
            pass
        if inspect_bot_message(cur)["state"] == "SEASON_MENU":
            return cur
        nxt = await _click_go_back(bot_entity, cur, nav_state)
        if not nxt:
            return None
        cur = nxt
        if inspect_bot_message(cur)["state"] == "SEASON_MENU":
            return cur
    return cur if (cur and inspect_bot_message(cur)["state"] == "SEASON_MENU") else None


async def drill_nested_quality_menu(
    bot_entity: str,
    cur_msg,
    task_ctx: dict,
    pick_best_only: bool = False,
    depth: int = 0,
    max_depth: int = 5,
    nav_state: dict = None
) -> int:
    """Recursively walks Quality -> Source -> Codec -> Episode Grid, then steps Go back to sibling branches."""
    if nav_state is None:
        nav_state = _new_nav_state(task_ctx.get("max_transitions", 25))
    if not cur_msg or SKIP_CURRENT_TITLE or depth > max_depth or nav_state["transitions"] >= nav_state["max_transitions"]:
        return 0

    query = task_ctx["public_title"] or task_ctx["title"]
    ty = task_ctx.get("year")
    ts = task_ctx.get("season") or 1
    teps = set(task_ctx["episodes"]) if task_ctx.get("episodes") else None
    qp, lp, ap = task_ctx.get("quality_pref"), task_ctx.get("language_pref"), task_ctx.get("audio_pref")

    insp = inspect_bot_message(cur_msg)
    bc = extract_menu_breadcrumb(insp["text"])
    if bc["season_num"]:
        ts = bc["season_num"]
    if ACTIVE_JOB is not None:
        if bc["season_num"]:
            ACTIVE_JOB["season_tag"] = f"S{bc['season_num']:02d}"
        if bc["resolution"]:
            ACTIVE_JOB["res_tag"] = bc["resolution"]

    node_sig = _menu_branch_sig(insp)
    if node_sig in nav_state["completed_branches"]:
        return 0
    nav_state["visited_branches"].add(node_sig)

    st = insp["state"]
    if st == "FILE_DELIVERED":
        nav_state["completed_branches"].add(node_sig)
        return 1

    if st == "JOIN_GATE":
        for jb in insp["by_kind"].get("join_channel", []):
            if jb.get("url"):
                await auto_join_channel(jb["url"])
                await asyncio.sleep(1.0)
        if (rb := insp["by_kind"].get("retry_join", [])):
            osig = insp["sig"]
            nav_state["transitions"] += 1
            await smart_click_button(rb[0]["btn"], bot_entity)
            nxt = await wait_for_bot_response(bot_entity, cur_msg.id, osig, max_wait=7.0)
            return await drill_nested_quality_menu(bot_entity, nxt, task_ctx, pick_best_only, depth + 1, max_depth, nav_state)
        return 0

    if st == "EPISODE_OR_FILE_GRID":
        active_res = bc["resolution"] or (ACTIVE_JOB or {}).get("res_tag", "")
        got = await download_from_grid(
            cur_msg, query, ts, active_res, teps, ty, bot_entity,
            qp or ("best" if pick_best_only else None), lp, ap,
            pick_best_movie_only=pick_best_only
        )
        nav_state["completed_branches"].add(node_sig)
        return got

    if st != "QUALITY_MENU":
        return 0

    total_verified = 0
    menu_msg = cur_msg
    while not SKIP_CURRENT_TITLE and nav_state["transitions"] < nav_state["max_transitions"]:
        try:
            fresh = await client.get_messages(bot_entity, ids=menu_msg.id) or menu_msg
        except Exception:
            fresh = menu_msg
        fresh_insp = inspect_bot_message(fresh)
        if fresh_insp["state"] != "QUALITY_MENU":
            break

        cur_sig = _menu_branch_sig(fresh_insp)
        nav_state["visited_branches"].add(cur_sig)

        q_items = [
            it for it in fresh_insp["by_kind"].get("quality", [])
            if f"{cur_sig}->{it['text']}" not in nav_state["completed_branches"]
            and f"{cur_sig}->{it['text']}" not in nav_state["visited_branches"]
        ]
        if not q_items:
            nxt_btns = fresh_insp["by_kind"].get("next_page", [])
            if nxt_btns and f"{cur_sig}->NEXT" not in nav_state["visited_branches"]:
                nav_state["visited_branches"].add(f"{cur_sig}->NEXT")
                osig = fresh_insp["sig"]
                nav_state["transitions"] += 1
                await smart_click_button(nxt_btns[0]["btn"], bot_entity)
                paged = await wait_for_bot_response(bot_entity, fresh.id, osig, max_wait=5.5)
                if paged and inspect_bot_message(paged)["sig"] != osig:
                    menu_msg = paged
                    continue
            nav_state["completed_branches"].add(cur_sig)
            break

        ranked = sorted(
            q_items,
            key=lambda it: score_quality_for_preferences(it.get("quality"), it["text"], qp, lp, ap),
            reverse=True
        )
        opt = ranked[0]
        edge_sig = f"{cur_sig}->{opt['text']}"
        nav_state["visited_branches"].add(edge_sig)

        live_btn = next(
            (b for r in (fresh.buttons or []) for b in r if (b.text or "").strip() == opt["text"]),
            opt["btn"]
        )
        qd = opt.get("quality") or {}
        if ACTIVE_JOB is not None and qd.get("resolution"):
            ACTIVE_JOB["res_tag"] = qd["resolution"]

        osig = fresh_insp["sig"]
        ts0 = time.time()
        nav_state["transitions"] += 1
        rc = await smart_click_button(live_btn, bot_entity)
        if rc.get("external_url"):
            nav_state["completed_branches"].add(edge_sig)
            continue

        target_bot = rc.get("switched_bot") or bot_entity
        switched = target_bot.lower() != bot_entity.lower()
        upd = await wait_for_bot_response(
            target_bot, None if switched else fresh.id, "" if switched else osig, max_wait=6.5
        )

        got = 0
        if upd and (switched or inspect_bot_message(upd)["sig"] != osig):
            ust = inspect_bot_message(upd)["state"]
            if ust in ("QUALITY_MENU", "EPISODE_OR_FILE_GRID", "JOIN_GATE", "FILE_DELIVERED"):
                got = await drill_nested_quality_menu(target_bot, upd, task_ctx, pick_best_only, depth + 1, max_depth, nav_state)
            else:
                got = await wait_for_media_burst(ts0, initial_wait=20.0, quiet_gap=10.0)
        else:
            got = await wait_for_media_burst(ts0, initial_wait=20.0, quiet_gap=10.0)

        nav_state["completed_branches"].add(edge_sig)
        total_verified += got
        if got > 0 and pick_best_only:
            return total_verified

        # Step Go back to parent menu so the loop can enter the next unvisited sibling (e.g. 720p or H.264)
        if not switched and upd and nav_state["transitions"] < nav_state["max_transitions"] and not SKIP_CURRENT_TITLE:
            try:
                cur_live = await client.get_messages(bot_entity, ids=upd.id) or upd
            except Exception:
                cur_live = upd
            if inspect_bot_message(cur_live)["sig"] != osig:
                back_msg = await _click_go_back(bot_entity, cur_live, nav_state)
                if back_msg:
                    menu_msg = back_msg
        await asyncio.sleep(0.8)

    nav_state["completed_branches"].add(node_sig)
    return total_verified


async def run_autonomous_bot_session(bot_entity: str, task_ctx: dict, initial_msg=None, send_search: bool = True) -> dict:
    global ACTIVE_QUALITY_OFFER
    query, raw_q, ty = task_ctx["public_title"] or task_ctx["title"], task_ctx["title"], task_ctx.get("year")
    etype, ts, teps = task_ctx.get("media_type"), task_ctx.get("season") or 1, (set(task_ctx["episodes"]) if task_ctx.get("episodes") else None)
    qp, lp, ap = task_ctx.get("quality_pref"), task_ctx.get("language_pref"), task_ctx.get("audio_pref")
    show_q = bool(task_ctx.get("show_qualities_only"))
    pick_best_only = bool(task_ctx.get("pick_best_only", False) or qp)
    req_seasons = [int(s) for s in (task_ctx.get("req_seasons") or [ts]) if str(s).isdigit()] or [ts]
    completed_seasons = set()
    active_season = req_seasons[0]
    nav_state = _new_nav_state(task_ctx.get("max_transitions", 25))

    active_bot, tid, min_id = bot_entity, (initial_msg.id if initial_msg else None), 0
    vsigs, clicked, retried_ny, verified, title_pages_walked = set(), set(), False, 0, 0

    if send_search and not initial_msg:
        try:
            p = await client.get_messages(active_bot, limit=1)
            if p: min_id = p[0].id
        except Exception: pass
        await client.send_message(active_bot, query if (etype == "series" or not ty) else f"{query} {ty}")
        cur = await wait_for_bot_response(active_bot, min_msg_id=min_id, max_wait=9.0)
    elif initial_msg:
        cur = initial_msg
    else:
        cur = await wait_for_bot_response(active_bot, min_msg_id=0, max_wait=9.0)

    goal = f"Find {'series' if etype == 'series' else 'movie'} '{query}'{f' Season {active_season}' if etype == 'series' else ''}{f' Quality: {qp}' if qp else ''}"

    for _ in range(36):
        if SKIP_CURRENT_TITLE:
            return {"status": "CANCELED", "bot": active_bot, "verified": verified, "completed_seasons": sorted(list(completed_seasons))}
        if nav_state["transitions"] >= nav_state["max_transitions"]:
            return {"status": "VERIFIED" if verified > 0 else "NO_RESULT", "bot": active_bot, "verified": verified, "completed_seasons": sorted(list(completed_seasons))}

        if not cur:
            if ty and not retried_ny:
                retried_ny = True; await client.send_message(active_bot, raw_q)
                cur = await wait_for_bot_response(active_bot, min_msg_id=min_id, max_wait=6.0); continue
            return {"status": "NO_RESULT", "bot": active_bot, "verified": verified}
        insp = inspect_bot_message(cur); tid, st = cur.id, insp["state"]
        save_agent_session({**task_ctx, "active_bot": active_bot, "last_msg_id": tid})
        if st == "FILE_DELIVERED": return {"status": "VERIFIED", "bot": active_bot, "verified": max(1, verified)}
        if st == "CAPTCHA_BLOCKED":
            await client.send_message("me", f"🛑 <b>Verification/CAPTCHA on @{active_bot}</b> — paused.", parse_mode="HTML")
            return {"status": "BLOCKED", "bot": active_bot, "verified": verified}
        if st == "NO_RESULT":
            if ty and not retried_ny:
                retried_ny = True; await client.send_message(active_bot, raw_q)
                cur = await wait_for_bot_response(active_bot, min_msg_id=cur.id, max_wait=6.0); continue
            return {"status": "NO_RESULT", "bot": active_bot, "verified": verified}
        if st == "JOIN_GATE":
            for jb in insp["by_kind"].get("join_channel", []):
                if jb.get("url"): await auto_join_channel(jb["url"]); await asyncio.sleep(1.0)
            if (rb := insp["by_kind"].get("retry_join", [])):
                osig = insp["sig"]; await smart_click_button(rb[0]["btn"], active_bot)
                cur = await wait_for_bot_response(active_bot, tid, osig, max_wait=6.0); continue
            return {"status": "BLOCKED", "bot": active_bot, "verified": verified}

        if st == "SEASON_MENU":
            remaining_seasons = [s for s in req_seasons if s not in completed_seasons]
            if not remaining_seasons:
                return {"status": "VERIFIED" if verified > 0 else "NO_RESULT", "bot": active_bot, "verified": verified, "completed_seasons": sorted(list(completed_seasons))}

            active_season = remaining_seasons[0]
            if ACTIVE_JOB is not None:
                ACTIVE_JOB["season_tag"] = f"S{active_season:02d}"
            s_btns = insp["by_kind"].get("season", [])
            chosen = next((b for b in s_btns if b.get("season_num") == active_season), None)
            if not chosen:
                nxt = insp["by_kind"].get("next_page", [])
                if nxt and insp["sig"] not in vsigs:
                    vsigs.add(insp["sig"]); osig = insp["sig"]; nav_state["transitions"] += 1
                    await smart_click_button(nxt[0]["btn"], active_bot)
                    cur = await wait_for_bot_response(active_bot, tid, osig, max_wait=7.0); continue
                all_ep_b = insp["by_kind"].get("all_episodes_btn", [])
                if all_ep_b and f"{cur.id}:{all_ep_b[0]['text']}" not in clicked:
                    chosen = all_ep_b[0]
                else:
                    chosen = await ai_choose_button_from_live_menu(insp, f"Select Season {active_season} ONLY of {query}", clicked)
                if not chosen:
                    completed_seasons.add(active_season)
                    continue

            ck = f"{cur.id}:S{active_season}:{chosen['text']}"
            if ck in clicked:
                completed_seasons.add(active_season)
                continue
            clicked.add(ck); osig = insp["sig"]; nav_state["transitions"] += 1
            for _attempt in range(2):
                click_btn = chosen["btn"]
                if _attempt > 0 and tid:
                    try:
                        ref_m = await client.get_messages(active_bot, ids=tid)
                        if ref_m and ref_m.buttons:
                            fresh_b = next((b for r in ref_m.buttons for b in r if (b.text or "").strip() == (chosen["btn"].text or "").strip()), None)
                            if fresh_b:
                                click_btn = fresh_b
                    except Exception:
                        pass
                rc = await smart_click_button(click_btn, active_bot)
                if rc.get("switched_bot") and rc["switched_bot"].lower() != active_bot.lower():
                    active_bot, tid = rc["switched_bot"], None
                    cur = await wait_for_bot_response(active_bot, max_wait=10.0)
                    break
                cur = await wait_for_bot_response(active_bot, tid, osig, max_wait=10.0)
                if cur and (cur.id != tid or inspect_bot_message(cur)["sig"] != osig):
                    break
                await asyncio.sleep(1.0)
            continue

        if st == "LANGUAGE_MENU":
            lb = sorted(insp["by_kind"].get("language", []), key=lambda b: score_quality_for_preferences(b.get("quality"), b["text"], qp, lp, ap), reverse=True)
            osig = insp["sig"]; nav_state["transitions"] += 1
            rc = await smart_click_button(lb[0]["btn"], active_bot)
            if rc.get("switched_bot") and rc["switched_bot"].lower() != active_bot.lower(): active_bot, tid = rc["switched_bot"], None; cur = await wait_for_bot_response(active_bot, max_wait=6.5)
            else: cur = await wait_for_bot_response(active_bot, tid, osig, max_wait=6.0)
            continue

        if st == "QUALITY_MENU":
            if show_q:
                cqs = await collect_confirmed_qualities_across_pages(active_bot, cur, max_pages=5)
                if not cqs: return {"status": "NO_RESULT", "bot": active_bot, "verified": verified, "completed_seasons": sorted(list(completed_seasons))}
                ACTIVE_QUALITY_OFFER = {"title": query, "year": ty, "season": active_season, "bot_entity": active_bot, "options": cqs, "task_ctx": task_ctx}
                await client.send_message("me", "\n".join([f"🎞️ <b>Confirmed Qualities for <code>{query}</code></b> (@{active_bot}):"] + [f"  <b>{i}.</b> <code>{o['label']}</code>" for i, o in enumerate(cqs, 1)] + ["\n👇 <i>Reply with a number or quality name to download!</i>"]), parse_mode="HTML")
                return {"status": "QUALITIES_SHOWN", "bot": active_bot, "verified": verified, "completed_seasons": sorted(list(completed_seasons))}

            season_ctx = {**task_ctx, "season": active_season, "episodes": teps if active_season == ts else None}
            verified += await drill_nested_quality_menu(active_bot, cur, season_ctx, pick_best_only=pick_best_only, nav_state=nav_state)
            if etype == "series":
                completed_seasons.add(active_season)
                remaining_seasons = [s for s in req_seasons if s not in completed_seasons]
                if remaining_seasons and nav_state["transitions"] < nav_state["max_transitions"] and not SKIP_CURRENT_TITLE:
                    back_to_seasons = await _step_back_to_season_menu(active_bot, cur, nav_state)
                    if back_to_seasons:
                        cur = back_to_seasons
                        continue
            return {"status": "VERIFIED" if verified > 0 else "NO_RESULT", "bot": active_bot, "verified": verified, "completed_seasons": sorted(list(completed_seasons))}

        if st == "EPISODE_OR_FILE_GRID":
            bc = extract_menu_breadcrumb(insp["text"])
            cur_season = bc["season_num"] or active_season
            active_res = bc["resolution"] or (ACTIVE_JOB or {}).get("res_tag", "")
            verified += await download_from_grid(
                cur, query, cur_season, active_res,
                teps if cur_season == ts else None, ty, active_bot,
                qp, lp, ap, pick_best_movie_only=pick_best_only
            )
            nav_state["completed_branches"].add(_menu_branch_sig(insp))

            if not pick_best_only and nav_state["transitions"] < nav_state["max_transitions"] and not SKIP_CURRENT_TITLE:
                parent_msg = await _click_go_back(active_bot, cur, nav_state)
                if parent_msg:
                    parent_insp = inspect_bot_message(parent_msg)
                    pst = parent_insp["state"]
                    if pst == "QUALITY_MENU" and _menu_branch_sig(parent_insp) not in nav_state["completed_branches"]:
                        cur = parent_msg
                        continue
                    if etype == "series":
                        completed_seasons.add(cur_season)
                        if any(s not in completed_seasons for s in req_seasons):
                            if pst == "SEASON_MENU":
                                cur = parent_msg
                                continue
                            back_to_seasons = await _step_back_to_season_menu(active_bot, parent_msg, nav_state)
                            if back_to_seasons:
                                cur = back_to_seasons
                                continue
            if etype == "series":
                completed_seasons.add(cur_season)
            return {"status": "VERIFIED" if verified > 0 else "NO_RESULT", "bot": active_bot, "verified": verified, "completed_seasons": sorted(list(completed_seasons))}


        if st == "TITLE_LIST":
            scored = []
            pref_yr = ty or task_ctx.get("preferred_year")
            nxt = insp["by_kind"].get("next_page", [])
            for it in insp["by_kind"].get("title", []):
                if f"{cur.id}:{it['text']}" in clicked: continue
                sc = score_title_match(it["text"], query, ty, etype)
                if sc < 60.0 and raw_q.lower() != query.lower(): sc = score_title_match(it["text"], raw_q, ty, etype)
                if sc >= 60.0:
                    cand_yrs = [int(y) for y in re.findall(r"\b(19[5-9]\d|20[0-3]\d)\b", it["text"] or "")]
                    yr_adj, exact_yr = 0.0, False
                    if pref_yr and cand_yrs:
                        if pref_yr in cand_yrs:
                            yr_adj, exact_yr = 18.0, True
                        elif any(abs(y - pref_yr) <= 1 for y in cand_yrs):
                            yr_adj, exact_yr = 6.0, True
                        else:
                            yr_adj = -35.0
                    is_ser_btn = detect_series_signal(it["text"])
                    if etype == "series" and is_ser_btn:
                        sc += 25.0
                    final_sc = sc + yr_adj + score_quality_for_preferences(it.get("quality"), it["text"], qp, lp, ap) * 0.02
                    if final_sc >= 55.0:
                        scored.append((final_sc, is_ser_btn, exact_yr, bool(cand_yrs), it))
            need_next_for_series = (
                etype == "series"
                and nxt
                and insp["sig"] not in vsigs
                and title_pages_walked < 8
                and not any(x[1] for x in scored)
            )
            need_next_for_year = (
                bool(pref_yr)
                and etype != "series"
                and nxt
                and insp["sig"] not in vsigs
                and title_pages_walked < 6
                and (not scored or (not any(x[2] for x in scored) and all(x[3] for x in scored)))
            )
            if need_next_for_series or need_next_for_year:
                title_pages_walked += 1
                vsigs.add(insp["sig"]); osig = insp["sig"]; await smart_click_button(nxt[0]["btn"], active_bot)
                cur = await wait_for_bot_response(active_bot, tid, osig, max_wait=6.5); continue
            if scored:
                chosen = sorted(scored, key=lambda x: x[0], reverse=True)[0][4]
            else:
                if nxt and insp["sig"] not in vsigs and title_pages_walked < 8:
                    title_pages_walked += 1
                    vsigs.add(insp["sig"]); osig = insp["sig"]; await smart_click_button(nxt[0]["btn"], active_bot)
                    cur = await wait_for_bot_response(active_bot, tid, osig, max_wait=6.5); continue
                chosen = await ai_choose_button_from_live_menu(insp, goal, clicked)

            if chosen and chosen["kind"] != "next_page":
                clicked.add(f"{cur.id}:{chosen['text']}"); osig = insp["sig"]
                for _attempt in range(2):
                    ts0 = time.time()
                    pre_latest = await client.get_messages(active_bot, limit=1)
                    pre_id = pre_latest[0].id if pre_latest else cur.id
                    click_btn = chosen["btn"]
                    if _attempt > 0 and tid:
                        try:
                            ref_m = await client.get_messages(active_bot, ids=tid)
                            if ref_m and ref_m.buttons:
                                fresh_b = next((b for r in ref_m.buttons for b in r if (b.text or "").strip() == (chosen["btn"].text or "").strip()), None)
                                if fresh_b:
                                    click_btn = fresh_b
                        except Exception:
                            pass
                    rc = await smart_click_button(click_btn, active_bot)
                    if rc.get("switched_bot") and rc["switched_bot"].lower() != active_bot.lower():
                        active_bot, tid = rc["switched_bot"], None
                        cur = await wait_for_bot_response(active_bot, max_wait=7.0)
                        break
                    upd = await wait_for_bot_response(active_bot, tid, osig, min_msg_id=pre_id, max_wait=7.0)
                    if upd and (upd.id != tid or inspect_bot_message(upd)["sig"] != osig):
                        cur, tid = upd, upd.id
                        break
                    got = await wait_for_media_burst(ts0, initial_wait=14.0 if _attempt == 0 else 24.0, quiet_gap=8.0)
                    if got > 0:
                        return {"status": "VERIFIED", "bot": active_bot, "verified": verified + got}
                    late = await find_latest_bot_message(active_bot, tid, prefer_new_after=pre_id)
                    if late and (late.id != tid or inspect_bot_message(late)["sig"] != osig):
                        cur, tid = late, late.id
                        break
                    cur = late
                    if _attempt == 0:
                        await asyncio.sleep(1.0)

                continue
            nxt = insp["by_kind"].get("next_page", [])
            if nxt and insp["sig"] not in vsigs:
                vsigs.add(insp["sig"]); osig = insp["sig"]; await smart_click_button(nxt[0]["btn"], active_bot)
                cur = await wait_for_bot_response(active_bot, tid, osig, max_wait=5.0); continue
            return {"status": "NO_RESULT", "bot": active_bot, "verified": verified}

        if insp["buttons"] and insp["sig"] not in vsigs:
            vsigs.add(insp["sig"]); ab = await ai_choose_button_from_live_menu(insp, goal, clicked)
            if ab:
                clicked.add(f"{cur.id}:{ab['text']}"); osig = insp["sig"]; rc = await smart_click_button(ab["btn"], active_bot)
                if rc.get("switched_bot") and rc["switched_bot"].lower() != active_bot.lower(): active_bot, tid = rc["switched_bot"], None; cur = await wait_for_bot_response(active_bot, max_wait=6.5)
                else: cur = await wait_for_bot_response(active_bot, tid, osig, max_wait=5.5)
                continue
        return {"status": "NO_RESULT", "bot": active_bot, "verified": verified}
    return {"status": "VERIFIED" if verified > 0 else "TIMEOUT", "bot": active_bot, "verified": verified}


# ============================================================================
# 10. CLOSED-LOOP SERIES & MOVIE QUEUE WORKER + CRAWLER + SCHEDULED JOBS
# ============================================================================
CLICK_GUARD_TTL_SEC = 21600  # 6 hours persistent memory per (bot, title, button)
CLICK_NAV_OR_TAB_RE = re.compile(
    r"^(?:next(?:\s*page)?\s*[»>➡️⏩▶️]*|prev(?:ious)?\s*[«<⬅️⏪]*|[»>➡️⏩▶️«<⬅️⏪]+|"
    r"[·•\[\(«]?\s*\d{1,3}\s*[·•\]\)»]?|\d{1,3}\s*/\s*\d{1,3}|"
    r"360p|480p|540p|720p|1080p|2160p|4k|all|send\s*all\s*via\s*pm|"
    r"[<«⬅️⏪🔙]?\s*back|❌?\s*close|try\s*again|refresh|retry|verify|continue|done|"
    r"i\s*(?:have\s*)?(?:clicked|joined).*|season\s*\d+|s\d{1,2})$",
    re.I,
)
AUTO_DELETE_BTN_RE = re.compile(r"(?:auto-?delete|forward\s+it|join\s+our|backup\s+channel)", re.I)

def _norm_click_btn_key(btn_text: str, cb_data=None, btn_url: str = "") -> str:
    txt_norm = re.sub(r"\s+", " ", strip_emojis_and_diacritics(btn_text or "").lower()).strip()
    if txt_norm:
        return hashlib.sha1(f"txt:{txt_norm}".encode()).hexdigest()[:16]
    if btn_url:
        return hashlib.sha1(f"url:{btn_url.strip().lower()}".encode()).hexdigest()[:16]
    if cb_data:
        raw_d = cb_data.decode("utf-8", "ignore") if isinstance(cb_data, (bytes, bytearray)) else str(cb_data)
        return hashlib.sha1(f"cb:{raw_d}".encode()).hexdigest()[:16]
    return ""

def _is_nav_or_control_btn(btn_text: str) -> bool:
    clean = re.sub(r"\s+", " ", strip_emojis_and_diacritics(btn_text or "")).strip()
    return not clean or bool(CLICK_NAV_OR_TAB_RE.fullmatch(clean))

def _was_button_clicked_recently(bot_username: str, title_slug: str, btn_text: str, cb_data=None, btn_url: str = "", ttl_sec: int = CLICK_GUARD_TTL_SEC) -> bool:
    if _is_nav_or_control_btn(btn_text):
        return False
    bk = (bot_username or "").lstrip("@").lower().strip()
    ts = (title_slug or "global").lower().strip()
    bkey = _norm_click_btn_key(btn_text, cb_data, btn_url)
    if not bk or not bkey:
        return False
    conn = sqlite3.connect("storage_index.db", timeout=30.0)
    try:
        row = conn.execute(
            "SELECT clicked_at FROM clicked_bot_buttons WHERE bot_username=? AND title_slug=? AND btn_key=?",
            (bk, ts, bkey),
        ).fetchone()
        return bool(row and (time.time() - float(row[0] or 0)) < ttl_sec)
    finally:
        conn.close()

def _record_button_clicked(bot_username: str, title_slug: str, btn_text: str, cb_data=None, btn_url: str = "", outcome: str = "clicked"):
    if _is_nav_or_control_btn(btn_text):
        return
    bk = (bot_username or "").lstrip("@").lower().strip()
    ts = (title_slug or "global").lower().strip()
    bkey = _norm_click_btn_key(btn_text, cb_data, btn_url)
    if not bk or not bkey:
        return
    conn = sqlite3.connect("storage_index.db", timeout=30.0)
    try:
        conn.execute(
            "INSERT OR REPLACE INTO clicked_bot_buttons (bot_username, title_slug, btn_key, btn_text, outcome, clicked_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (bk, ts, bkey, (btn_text or "")[:160], outcome, time.time()),
        )
        conn.commit()
    finally:
        conn.close()

if "smart_click_button" in globals() and not getattr(smart_click_button, "_click_guard_wrapped", False):
    _orig_smart_click_button = smart_click_button

    async def smart_click_button(btn, bot_entity=None, *args, **kwargs):
        bt = (getattr(btn, "text", "") or "").strip()
        cb_data = getattr(btn, "data", None)
        b_url = _chcrawl_btn_url(btn)
        if bt and not _is_nav_or_control_btn(bt):
            if AUTO_DELETE_BTN_RE.search(bt):
                return {"skipped_autodelete": True}
            explicit_pref = (ACTIVE_JOB or {}).get("explicit_quality_pref")
            qd = parse_quality_descriptor(bt)
            if qd and (
                qd.get("source") in ("CAM", "HDTS")
                or (qd.get("resolution") and not _is_allowed_resolution(qd["resolution"], explicit_pref))
                or not _is_allowed_codec(bt, explicit_pref)
            ):
                return {"skipped_blocked": True}

            bot_key = str(bot_entity or (PINNED_ENTITIES.get("last_bot") or "")).lstrip("@").lower().strip()
            t_slug = make_slug_key((ACTIVE_JOB or {}).get("clean_title") or (PINNED_ENTITIES.get("last_title") or "global"))
            if bot_key and _was_button_clicked_recently(bot_key, t_slug, bt, cb_data, b_url):
                return {"skipped_already_clicked": True}
            if bot_key:
                _record_button_clicked(bot_key, t_slug, bt, cb_data, b_url, outcome="clicked")

        return await _orig_smart_click_button(btn, bot_entity, *args, **kwargs)

    smart_click_button._click_guard_wrapped = True

async def process_queue():
    global CURRENT_PIPELINE_ACTIVE, ACTIVE_JOB, SKIP_CURRENT_TITLE
    if CURRENT_PIPELINE_ACTIVE: return
    CURRENT_PIPELINE_ACTIVE = True
    try:
        while TITLE_QUEUE:
            cmd = None
            try:
                SKIP_CURRENT_TITLE = False
                cmd, send_init = TITLE_QUEUE.popleft()
                if isinstance(cmd, str): cmd = parse_smart_user_command(cmd)
                if isinstance(cmd, dict) and cmd.get("auto_wanted"):
                    conn_auto = _p87_db()
                    conn_auto.execute("UPDATE p87_auto_jobs SET status='searching', updated_at=? WHERE media_type=? AND tmdb_id=?",
                                      (time.time(), "tv" if cmd.get("media_type") == "series" else "movie", int(cmd.get("wanted_tmdb_id") or 0)))
                    conn_auto.commit(); conn_auto.close()
                q, ty = cmd["title"], cmd.get("year")
                if MOVIES_ONLY and (cmd.get("media_type") == "series" or cmd.get("seasons") or cmd.get("episodes")):
                    if cmd.get("manual"):
                        await client.send_message(
                            "me",
                            f"🎬 <b>Movies-Only Mode:</b> Skipped series request <code>{_esc_html(q)}</code>.",
                            parse_mode="HTML",
                        )
                    continue
                prefer_kind = "movie" if MOVIES_ONLY else cmd.get("media_type")
                corr = await resolve_corrected_title(q, target_year=ty, prefer_kind=prefer_kind)
                meta = corr.get("meta") or await fetch_meta(q, ty, force_type=prefer_kind)
                pop = corr.get("official_title") or meta.get("public_title") or q
                ty = ty or corr.get("year")
                if corr.get("corrected") and cmd.get("manual"):
                    await client.send_message(
                        "me",
                        f"✨ <b>Title Auto-Corrected:</b> <code>{_esc_html(q)}</code> → <code>{_esc_html(pop)}</code>",
                        parse_mode="HTML",
                    )
                mtype = "movie" if MOVIES_ONLY else (cmd.get("media_type") or corr.get("media_type") or ("series" if (meta.get("is_series") or cmd.get("seasons") or cmd.get("season") or cmd.get("episodes")) else "movie"))
                clean_t = normalize_title_key(pop)
                if clean_t == "unknown": continue

                cat = await fetch_official_catalog(pop) if mtype == "series" else {"seasons": {}}
                off_seasons = sorted((cat.get("seasons") or {}).keys())
                req_s = cmd.get("seasons")
                if mtype == "series":
                    if req_s in ("remaining", "rest"):
                        have = set(get_indexed_seasons_and_eps(clean_t).keys())
                        req_seasons = [s for s in off_seasons if s not in have] or (off_seasons or [1])
                    elif isinstance(req_s, list) and req_s: req_seasons = [int(x) for x in req_s if str(x).isdigit()]
                    elif cmd.get("season"): req_seasons = [int(cmd["season"])]
                    else: req_seasons = off_seasons or [1]
                else:
                    req_seasons = [1]

                PINNED_ENTITIES.update({"last_title": pop, "last_year": ty, "last_media_type": mtype, "last_seasons": req_seasons})
                ACTIVE_JOB = {"clean_title": clean_t, "year": ty, "season_tag": f"S{req_seasons[0]:02d}", "ep_tag": "", "res_tag": ""}

                total_v, sources_used = 0, []
                if mtype == "series" and not cmd.get("show_qualities_only") and not cmd.get("bot_entity"):
                    tv_res = await search_tv_series_index_as_user(pop, target_seasons=req_seasons, quality_pref=cmd.get("quality_pref"))
                    if tv_res.get("found"):
                        sources_used.append(tv_res.get("source", "TV Series Index"))
                        total_v += tv_res.get("verified", 0)

                done_seasons = set()
                for si, sn in enumerate(req_seasons):
                    if SKIP_CURRENT_TITLE: break
                    if sn in done_seasons: continue
                    if mtype == "series" and not cmd.get("show_qualities_only"):
                        have_eps = set(get_indexed_seasons_and_eps(clean_t).get(sn, []))
                        off_eps = set((cat.get("seasons") or {}).get(sn, []))
                        if off_eps and off_eps.issubset(have_eps) and not cmd.get("all_qualities"): continue
                        missing_eps = sorted(list(off_eps - have_eps)) if (off_eps and have_eps) else cmd.get("episodes")
                    else:
                        missing_eps = cmd.get("episodes")

                    ACTIVE_JOB.update({
                        "season_tag": f"S{sn:02d}", "ep_tag": "", "res_tag": "",
                        "media_type": mtype, "explicit_quality_pref": cmd.get("quality_pref"),
                    })
                    remaining_for_session = [s for s in req_seasons if s not in done_seasons]
                    tctx = {
                        "title": q, "public_title": pop, "year": ty, "preferred_year": meta.get("year"),
                        "pick_best_only": bool(cmd.get("quality_pref")),
                        "media_type": mtype, "season": sn, "req_seasons": remaining_for_session,
                        "episodes": missing_eps, "quality_pref": cmd.get("quality_pref"),
                        "language_pref": cmd.get("language_pref"), "audio_pref": cmd.get("audio_pref"),
                        "show_qualities_only": bool(cmd.get("show_qualities_only")),
                        "all_qualities": not bool(cmd.get("quality_pref")),
                        "max_transitions": 60
                    }
                    excl = {(b or "").lstrip("@").lower() for b in (cmd.get("exclude_bots") or [])}
                    forced = (cmd.get("bot_entity") or "").lstrip("@").strip() or None
                    is_anime_item = detect_category(pop, "", meta) == "anime"
                    healthy_pool = get_all_healthy_search_bots(mtype, exclude_bots=excl)
                    if not is_anime_item:
                        healthy_pool.sort(key=lambda b: 1 if any(k in b.lower() for k in ("otaku", "anime")) else 0)
                    ordered_bots = []
                    if forced:
                        ordered_bots.append(forced)
                    for b in healthy_pool:
                        if b.lower() not in {x.lower() for x in ordered_bots}:
                            ordered_bots.append(b)

                    slug_cur = make_slug_key(clean_t)
                    alt_variants = build_alt_title_variants(pop, raw_query=q, meta=meta)
                    alt_slugs = {slug_cur} | {make_slug_key(v) for v in alt_variants if v}
                    match_year = ty or meta.get("year")
                    bot_queries = build_bot_search_queries(pop, raw_query=q, year=match_year, media_type=mtype, meta=meta)
                    target_movie_buckets = {"480P_X264", "720P_X264", "720P_X265", "1080P_X264", "1080P_X265"}

                    def _compute_needed_buckets() -> set:
                        q_pref_u = (cmd.get("quality_pref") or "").upper()
                        if mtype == "movie":
                            have_b = set()
                            for sk_i in alt_slugs:
                                have_b.update(v["variant_key"] for v in get_available_movie_variants(sk_i))
                            if q_pref_u and q_pref_u != "BEST":
                                want_r = extract_resolution_tag(q_pref_u, "")
                                base = {b for b in target_movie_buckets if not want_r or b.startswith(f"{want_r}_")}
                                return base - have_b
                            return target_movie_buckets - have_b
                        oe_local = (cat.get("seasons") or {}).get(sn, [])
                        miss_q = _get_missing_target_qualities(slug_cur, sn, expected_eps=len(oe_local))
                        out_b = {q_i.upper().replace(" ", "_") for q_i in miss_q if not q_i.upper().startswith("360P")}
                        if q_pref_u and q_pref_u != "BEST":
                            want_r = extract_resolution_tag(q_pref_u, "")
                            out_b = {b for b in out_b if not want_r or b.startswith(f"{want_r}_")}
                        return out_b

                    def _count_stored_files_for_title() -> int:
                        slug_list = sorted(alt_slugs)
                        ph = ",".join("?" for _ in slug_list)
                        conn = sqlite3.connect("storage_index.db", timeout=30.0)
                        try:
                            r = conn.execute(
                                f"SELECT COUNT(*) FROM indexed_files_v4 WHERE slug_key IN ({ph}) AND message_id > 0",
                                slug_list,
                            ).fetchone()
                            return int(r[0] if r else 0)
                        finally:
                            conn.close()

                    async def _smart_needed_bot_sweep(bot_u: str, send_q: bool = True) -> dict:
                        """Needed-only multi-page, alt-title & resolution-tab navigator for FiLE Ai, Hislordship, Ruaan & Apple_moviebot."""
                        needed = _compute_needed_buckets()
                        if not needed and not cmd.get("show_qualities_only"):
                            return {"handled": True, "verified": 0, "done_all": True}

                        try:
                            bot_ent = await client.get_entity(bot_u)
                        except Exception:
                            return {"handled": False, "verified": 0, "done_all": False}

                        res_tab_re = re.compile(r"^(?:360p|480p|540p|720p|1080p|2160p|4k|all)$", re.I)
                        next_re = re.compile(r"^(?:next(?:\s*page)?\s*[»>➡️⏩▶️]*|[»>➡️⏩▶️]+)$", re.I)
                        prev_re = re.compile(r"^(?:[«<⬅️⏪◀️]*\s*prev(?:ious)?(?:\s*page)?\s*[«<⬅️⏪◀️]*|[«<⬅️⏪◀️]+)$", re.I)
                        nav_skip_re = re.compile(
                            r"^(?:[<«⬅️⏪🔙]\s*back|back|❌?\s*close|prev(?:ious)?|⬅️|⏪|«|<|send\s*all\s*via\s*pm|home|menu|cancel|\.\.\.|…|\d{1,3}\s*/\s*\d{1,3})$",
                            re.I,
                        )
                        multipart_re = re.compile(r"\b\d+\s*parts?\b", re.I)

                        def _msg_sig(msg_obj) -> str:
                            if not msg_obj:
                                return ""
                            rows_s = getattr(msg_obj, "buttons", None) or []
                            txt_s = (getattr(msg_obj, "raw_text", None) or getattr(msg_obj, "text", "") or "")
                            return hashlib.sha1(
                                (txt_s + "|" + "|".join((getattr(b, "text", "") or "") for r in rows_s for b in r)).encode()
                            ).hexdigest()

                        def _is_usable_menu_msg(msg_obj) -> bool:
                            rows_m = getattr(msg_obj, "buttons", None) or []
                            if not rows_m:
                                return False
                            real_btns = [
                                (getattr(b, "text", "") or "").strip()
                                for r in rows_m for b in r
                                if (getattr(b, "text", "") or "").strip()
                                and not AUTO_DELETE_BTN_RE.search(getattr(b, "text", "") or "")
                                and not nav_skip_re.match((getattr(b, "text", "") or "").strip())
                            ]
                            return bool(real_btns)

                        def _row_res_tabs(msg_obj) -> dict:
                            tabs = {}
                            for row in (getattr(msg_obj, "buttons", None) or []):
                                row_hits = {}
                                for b in row:
                                    bt = re.sub(r"[^\w]", "", (getattr(b, "text", "") or "").strip()).upper()
                                    if res_tab_re.fullmatch(bt):
                                        row_hits[bt] = b
                                if len(row_hits) >= 2:
                                    tabs.update(row_hits)
                                    break
                            return tabs

                        def _find_next_btn(msg_obj, cur_page: int):
                            target_nxt = cur_page + 1
                            num_btns = {}
                            detected_cur = cur_page
                            for row in (getattr(msg_obj, "buttons", None) or []):
                                for b in row:
                                    bt = (getattr(b, "text", "") or "").strip()
                                    if not bt:
                                        continue
                                    if next_re.match(bt) or ("next" in bt.lower() and len(bt) <= 14):
                                        return b, target_nxt
                                    m_act = re.fullmatch(r"[·•\[\(«]\s*(\d{1,3})\s*[·•\]\)»]", bt)
                                    if m_act:
                                        detected_cur = int(m_act.group(1))
                                        continue
                                    m_num = re.fullmatch(r"(\d{1,3})", bt)
                                    if m_num:
                                        num_btns[int(m_num.group(1))] = b
                            want = detected_cur + 1
                            if want in num_btns:
                                return num_btns[want], want
                            higher = sorted(k for k in num_btns if k > detected_cur)
                            if higher:
                                return num_btns[higher[0]], higher[0]
                            return None, cur_page

                        def _find_prev_btn(msg_obj, cur_page: int):
                            num_btns = {}
                            detected_cur = cur_page
                            for row in (getattr(msg_obj, "buttons", None) or []):
                                for b in row:
                                    bt = (getattr(b, "text", "") or "").strip()
                                    if not bt:
                                        continue
                                    if prev_re.match(bt) or ("prev" in bt.lower() and len(bt) <= 14):
                                        return b, max(1, cur_page - 1)
                                    m_act = re.fullmatch(r"[·•\[\(«]\s*(\d{1,3})\s*[·•\]\)»]", bt)
                                    if m_act:
                                        detected_cur = int(m_act.group(1))
                                        continue
                                    m_num = re.fullmatch(r"(\d{1,3})", bt)
                                    if m_num:
                                        num_btns[int(m_num.group(1))] = b
                            want = detected_cur - 1
                            if want >= 1 and want in num_btns:
                                return num_btns[want], want
                            return None, cur_page

                        async def _click_and_refresh(msg_obj, btn_obj, max_wait_s: float = 5.5):
                            """Clicks inline button and polls fast (0.35s) until message edits or a new menu arrives."""
                            old_sig = _msg_sig(msg_obj)
                            try:
                                await asyncio.wait_for(btn_obj.click(), timeout=8.0)
                            except FloodWaitError as fw:
                                await asyncio.sleep(min(fw.seconds + 2, 30))
                            except Exception:
                                return None

                            deadline = time.time() + max(1.8, max_wait_s)
                            while time.time() < deadline:
                                await asyncio.sleep(0.35)
                                try:
                                    upd = await client.get_messages(bot_ent, ids=msg_obj.id)
                                    if upd and _is_usable_menu_msg(upd) and _msg_sig(upd) != old_sig:
                                        return upd
                                except Exception:
                                    pass
                                async for nm in client.iter_messages(bot_ent, min_id=msg_obj.id, limit=4):
                                    if not nm.out and _is_usable_menu_msg(nm) and _msg_sig(nm) != old_sig:
                                        return nm
                            try:
                                upd = await client.get_messages(bot_ent, ids=msg_obj.id)
                                if upd and _is_usable_menu_msg(upd):
                                    return upd
                            except Exception:
                                pass
                            return msg_obj

                        def _header_matches_target(msg_obj) -> bool:
                            htxt = (getattr(msg_obj, "raw_text", None) or getattr(msg_obj, "text", "") or "").strip()
                            if not htxt:
                                return False
                            for ln in htxt.splitlines()[:6]:
                                clean_ln = re.sub(
                                    r"^[\*\s_`]*(?:movie|title|series|result\s*for|search(?:ing)?|🎬|🔍|📺|📝)[\*\s_`:]*",
                                    "", ln, flags=re.I,
                                ).strip(" *_`")
                                if clean_ln and score_title_match_any(clean_ln, alt_variants, target_year=ty, expected_media_type=mtype) >= 65.0:
                                    return True
                            return score_title_match_any(htxt[:260], alt_variants, target_year=ty, expected_media_type=mtype) >= 65.0

                        async def _query_bot_once(q_text: str):
                            lm = await client.get_messages(bot_ent, limit=1)
                            mid0 = lm[0].id if lm else 0
                            await client.send_message(bot_ent, q_text)
                            for _w in range(20):
                                await asyncio.sleep(0.4)
                                async for m in client.iter_messages(bot_ent, min_id=mid0, limit=8):
                                    if not m.out and _is_usable_menu_msg(m):
                                        return m
                            return None

                        def _classify_bot_screen(msg_obj) -> str:
                            """Explicitly distinguishes Category -> Title Picker -> Season Picker -> Resolution Page -> File List."""
                            txt_low = (getattr(msg_obj, "raw_text", None) or getattr(msg_obj, "text", "") or "").lower()
                            btns_flat = [
                                (getattr(b, "text", "") or "").strip()
                                for r in (getattr(msg_obj, "buttons", None) or []) for b in r
                                if (getattr(b, "text", "") or "").strip()
                            ]
                            if not btns_flat:
                                return "EMPTY"
                            if _row_res_tabs(msg_obj):
                                return "RES_TABS"

                            # 1. Category Picker (matches FiLE Ai 'What are you looking for? Choose one option below:' + Movies / TV Shows / Series)
                            has_mov_cat = any(re.search(r"\bmovies?\b", bt, re.I) and len(bt) <= 24 for bt in btns_flat)
                            has_tv_cat = any(re.search(r"\b(?:tv\s*shows?|series)\b", bt, re.I) and len(bt) <= 28 for bt in btns_flat)
                            if (has_mov_cat and has_tv_cat) or any(
                                k in txt_low for k in ("what are you looking for", "choose one option", "choose a category", "select a category", "select category")
                            ):
                                return "CATEGORY_PICKER"

                            # 2. Explicit Resolution / Quality selection page (FiLE Ai 'Select a quality for this title')
                            pure_q_cnt = sum(1 for bt in btns_flat if _is_pure_quality_button(bt))
                            if any(k in txt_low for k in ("select a quality", "choose quality", "choose options", "available qualities")) or pure_q_cnt >= 2:
                                return "RESOLUTION_PAGE"

                            # 3. Season Picker for Series (buttons like 'Season 1', 'Season 02', 'S01', 'Complete Season 1')
                            season_btn_cnt = sum(
                                1 for bt in btns_flat
                                if re.search(r"^(?:[^\w]*)(?:complete\s+)?(?:season|s)\s*0*\d{1,2}\b", bt, re.I)
                                and not re.search(r"\b(?:e|ep\.?|episode)\s*0*\d+\b", bt, re.I)
                                and not re.search(r"\b(?:360p|480p|720p|1080p|2160p|4k)\b", bt, re.I)
                            )
                            if season_btn_cnt >= 1 and any(k in txt_low for k in ("select a season", "choose a season", "choose season", "seasons")):
                                return "SEASON_PICKER"
                            if season_btn_cnt >= 2:
                                return "SEASON_PICKER"

                            # 4. Explicit Title Picker (FiLE Ai 'Please choose the correct title from the list below')
                            if any(k in txt_low for k in ("choose the correct title", "select a title", "choose a title", "which title")):
                                return "TITLE_PICKER"

                            # 5. Direct File List (buttons with resolution or file size — ignores 'Hindi' in titles)
                            real_file_cnt = sum(
                                1 for bt in btns_flat
                                if not nav_skip_re.match(bt)
                                and (
                                    re.search(r"\b(?:360p|480p|540p|720p|1080p|1440p|2160p|4k)\b", bt, re.I)
                                    or re.search(r"\b\d+(?:\.\d+)?\s*(?:GB|MB)\b", bt, re.I)
                                )
                            )
                            if real_file_cnt >= 1:
                                return "FILE_LIST"
                            return "TITLE_PICKER"

                        async def _advance_to_resolution_or_files(msg_obj):
                            """Walks Category -> Title Picker -> Season Picker -> Resolution Page / File List (up to 5 hops)."""
                            cur = msg_obj
                            verified_opened = False
                            for _hop in range(5):
                                if not cur or not _is_usable_menu_msg(cur):
                                    break
                                stype = _classify_bot_screen(cur)
                                if stype in ("RESOLUTION_PAGE", "FILE_LIST", "RES_TABS"):
                                    return cur, stype, verified_opened

                                if stype == "CATEGORY_PICKER":
                                    cat_btn = None
                                    want_kws = ("tv", "series", "show") if (mtype == "series" or is_anime_item) else ("movie", "film")
                                    for r in (cur.buttons or []):
                                        for b in r:
                                            bt_l = (getattr(b, "text", "") or "").lower()
                                            if any(k in bt_l for k in want_kws):
                                                cat_btn = b
                                                break
                                        if cat_btn:
                                            break
                                    if not cat_btn:
                                        break
                                    nxt = await _click_and_refresh(cur, cat_btn, max_wait_s=10.0)
                                    if not nxt or _msg_sig(nxt) == _msg_sig(cur):
                                        break
                                    cur = nxt
                                    continue

                                if stype == "TITLE_PICKER":
                                    best_btn, best_sc = None, 0.0
                                    want_lang = (cmd.get("language_pref") or "").lower()
                                    for r in (cur.buttons or []):
                                        for b in r:
                                            bt = (getattr(b, "text", "") or "").strip()
                                            low_bt = bt.lower()
                                            if not bt or any(ad in low_bt for ad in AD_PROMO_WORDS) or nav_skip_re.match(bt) or "change category" in low_bt:
                                                continue
                                            # Strip '- 3 Seasons' suffix before title scoring so 'Blue Lock - 3 Seasons' matches 'Blue Lock' cleanly
                                            bt_clean = re.sub(r"\s*[\-–—]\s*\d+\s*seasons?\b", "", bt, flags=re.I).strip()
                                            sc_b = score_title_match_any(bt_clean, alt_variants, target_year=ty, expected_media_type=mtype)
                                            # For series: prefer main entry with the most seasons (e.g. 'Blue Lock - 3 Seasons' over 'Bluelock - 2 Seasons')
                                            if mtype == "series":
                                                m_scnt = re.search(r"\b(\d{1,2})\s*seasons?\b", low_bt)
                                                if m_scnt and sc_b >= 65.0:
                                                    sc_b += min(10.0, int(m_scnt.group(1)) * 1.5)
                                                if re.search(r"\bvs\.?\b|\bmovie\b|\bova\b|\bspecial\b", low_bt) and not re.search(r"\bvs\.?\b", pop.lower()):
                                                    sc_b -= 18.0
                                            if re.search(r"\b(?:hindi|tamil|telugu|malayalam|kannada)\s+version\b", low_bt) and not (want_lang and want_lang in low_bt):
                                                sc_b -= 15.0
                                            if sc_b > best_sc:
                                                best_sc, best_btn = sc_b, b
                                    if not best_btn or best_sc < 62.0:
                                        break
                                    nxt = await _click_and_refresh(cur, best_btn, max_wait_s=10.0)
                                    if not nxt or _msg_sig(nxt) == _msg_sig(cur):
                                        break
                                    cur = nxt
                                    verified_opened = True
                                    continue

                                if stype == "SEASON_PICKER":
                                    s_btn = None
                                    for r in (cur.buttons or []):
                                        for b in r:
                                            bt = (getattr(b, "text", "") or "").strip()
                                            m_sn = re.search(r"\b(?:season|s)\s*0*(\d{1,2})\b", bt, re.I)
                                            if m_sn and int(m_sn.group(1)) == int(sn):
                                                s_btn = b
                                                break
                                        if s_btn:
                                            break
                                    if not s_btn:
                                        break
                                    nxt = await _click_and_refresh(cur, s_btn, max_wait_s=10.0)
                                    if not nxt or _msg_sig(nxt) == _msg_sig(cur):
                                        break
                                    cur = nxt
                                    verified_opened = True
                                    continue

                                break
                            return cur, _classify_bot_screen(cur), verified_opened

                        # Step 1: Query bot using ASCII + Alt-Title ladder and advance through Category/Title Picker to Resolution Page
                        resp_msg = None
                        winning_query = bot_queries[0] if bot_queries else _to_ascii_bot_query(pop)
                        init_tabs = {}
                        opened_verified_title = False
                        screen_kind = "EMPTY"
                        try_list = bot_queries[:4] if send_q else [""]

                        for q_try in try_list:
                            if SKIP_CURRENT_TITLE:
                                break
                            if q_try:
                                cand_msg = await _query_bot_once(q_try)
                            else:
                                cand_msg = None
                                for _w in range(8):
                                    async for m in client.iter_messages(bot_ent, limit=6):
                                        if not m.out and _is_usable_menu_msg(m):
                                            cand_msg = m
                                            break
                                    if cand_msg:
                                        break
                                    await asyncio.sleep(1.0)
                            if not cand_msg:
                                continue

                            cand_msg, stype, opened_here = await _advance_to_resolution_or_files(cand_msg)
                            c_tabs = _row_res_tabs(cand_msg)
                            if stype in ("RESOLUTION_PAGE", "FILE_LIST", "RES_TABS"):
                                resp_msg = cand_msg
                                init_tabs = c_tabs
                                screen_kind = stype
                                winning_query = q_try or winning_query
                                opened_verified_title = opened_here or (stype == "RESOLUTION_PAGE" and _header_matches_target(cand_msg))
                                break
                            await asyncio.sleep(1.0)

                        if not resp_msg or screen_kind not in ("RESOLUTION_PAGE", "FILE_LIST", "RES_TABS"):
                            return {"handled": False, "verified": 0, "done_all": False}

                        verified_here = 0
                        tried_btn_texts = set()
                        failed_bucket_counts = {}

                        async def _restore_quality_menu():
                            if not winning_query:
                                return None
                            restored = await _query_bot_once(winning_query)
                            if not restored:
                                return None
                            restored, st_r, _ = await _advance_to_resolution_or_files(restored)
                            return restored if st_r in ("RESOLUTION_PAGE", "FILE_LIST", "RES_TABS") else None

                        async def _walk_all_pages_on_current_view(start_msg, forced_res: str = "", trust_header: bool = False):
                            nonlocal verified_here
                            if mtype == "movie":
                                cur_msg = start_msg
                                cur_page = 1
                                seen_sigs = set()
                                all_cands = []
                                max_scan_pages = 8

                                # Pass 1: Fast-scan all pages to collect every candidate spec without clicking downloads yet
                                while cur_msg and cur_page <= max_scan_pages and not SKIP_CURRENT_TITLE:
                                    rows_now = getattr(cur_msg, "buttons", None) or []
                                    sig = _msg_sig(cur_msg)
                                    if sig in seen_sigs:
                                        break
                                    seen_sigs.add(sig)

                                    cur_stype = _classify_bot_screen(cur_msg)
                                    is_res_page = (cur_stype == "RESOLUTION_PAGE")
                                    hdr_match_now = trust_header or is_res_page or _header_matches_target(cur_msg)
                                    if not hdr_match_now and re.search(r"\bpage\s+\d+\s+of\s+\d+\b", (getattr(cur_msg, "raw_text", None) or cur_msg.text or ""), re.I):
                                        try:
                                            prev_ms = await client.get_messages(bot_ent, max_id=cur_msg.id, limit=2)
                                            for pm in (prev_ms or []):
                                                if not pm.out and _header_matches_target(pm):
                                                    hdr_match_now = True
                                                    break
                                        except Exception:
                                            pass

                                    for row in rows_now:
                                        for b in row:
                                            bt = (getattr(b, "text", "") or "").strip()
                                            if not bt or bt in tried_btn_texts:
                                                continue
                                            if AUTO_DELETE_BTN_RE.search(bt) or _was_button_clicked_recently(bot_u, slug_cur, bt, getattr(b, "data", None), _chcrawl_btn_url(b)):
                                                continue
                                            low_bt = bt.lower()
                                            if any(ad in low_bt for ad in AD_PROMO_WORDS) or "change category" in low_bt:
                                                continue
                                            if nav_skip_re.match(bt) or next_re.match(bt) or prev_re.match(bt):
                                                continue
                                            if re.fullmatch(r"[·•\[\(«]?\s*\d{1,3}\s*[·•\]\)»]?", bt):
                                                continue
                                            if res_tab_re.fullmatch(re.sub(r"[^\w]", "", bt)):
                                                continue
                                            if multipart_re.search(bt):
                                                continue

                                            qd = parse_quality_descriptor(bt)
                                            is_pure_qual_btn = is_res_page or _is_pure_quality_button(bt)
                                            if not qd:
                                                if is_pure_qual_btn or not re.search(r"\b\d+(?:\.\d+)?\s*(?:GB|MB)\b", bt, re.I):
                                                    continue
                                                qd = {"resolution": forced_res or "", "source": "", "codec": "", "audio_tier": extract_audio_tier(bt), "variant_key": forced_res or "STD", "rank": 200}

                                            res_b = qd.get("resolution") or forced_res
                                            if qd.get("source") in ("CAM", "HDTS") or not _is_allowed_resolution(res_b, cmd.get("quality_pref")) or not _is_allowed_codec(bt, cmd.get("quality_pref")):
                                                continue

                                            if is_pure_qual_btn:
                                                if not hdr_match_now or init_tabs:
                                                    continue
                                            elif score_title_match_any(bt, alt_variants, target_year=ty, expected_media_type="movie") < 65.0:
                                                continue

                                            b_key, _, _ = canonical_quality_bucket(qd.get("variant_key") or "", res_b)
                                            all_cands.append({
                                                "page": cur_page, "text": bt,
                                                "b_key": b_key, "res": res_b or "STD",
                                                "has_codec": bool(qd.get("codec")),
                                                "source": qd.get("source") or "",
                                                "audio_tier": qd.get("audio_tier", 1),
                                                "rank": qd.get("rank", 0),
                                                "size_b": _parse_size_bytes(bt),
                                            })

                                    nxt_btn, nxt_page = _find_next_btn(cur_msg, cur_page)
                                    if not nxt_btn:
                                        break
                                    next_msg = await _click_and_refresh(cur_msg, nxt_btn, max_wait_s=4.5)
                                    if not next_msg or _msg_sig(next_msg) == sig:
                                        break
                                    cur_msg = next_msg
                                    cur_page = nxt_page

                                # Pass 2: Pick ONLY the single best winner globally across all scanned pages
                                needed_now = _compute_needed_buckets()
                                if not needed_now or not all_cands:
                                    return not bool(needed_now)

                                tagged_res_present = {c["res"] for c in all_cands if c["has_codec"]}
                                best_per_bucket = {}
                                for c in all_cands:
                                    if not c["has_codec"] and c["res"] in tagged_res_present:
                                        continue
                                    if c["has_codec"] and "_" in c["b_key"]:
                                        is_needed = (c["b_key"] in needed_now) or (
                                            c["audio_tier"] >= 2
                                            and not is_already_in_any_channel(clean_t, "MOVIE", c["b_key"], min_audio_tier=c["audio_tier"])
                                        )
                                    elif c["res"] != "STD":
                                        is_needed = any(nb.startswith(f"{c['res']}_") for nb in needed_now)
                                    else:
                                        is_needed = bool(needed_now)
                                    if not is_needed:
                                        continue

                                    k = c["b_key"] if c["has_codec"] else f"{c['res']}_UNTAGGED"
                                    c_score = (
                                        c["audio_tier"],
                                        1 if c["source"] in ("BluRay", "WEB-DL") else 0,
                                        1 if (0 < c["size_b"] <= 2_500_000_000) else 0,
                                        c["rank"],
                                        -(c["size_b"] or 9_999_999_999),
                                    )
                                    if k not in best_per_bucket or c_score > best_per_bucket[k][0]:
                                        best_per_bucket[k] = (c_score, c)

                                winners_by_page = {}
                                for _, w in best_per_bucket.values():
                                    winners_by_page.setdefault(w["page"], []).append(w)
                                if not winners_by_page:
                                    return False

                                async def _goto_page(target_p: int):
                                    nonlocal cur_msg, cur_page
                                    for _ in range(max_scan_pages + 2):
                                        if not cur_msg or cur_page == target_p or SKIP_CURRENT_TITLE:
                                            return cur_page == target_p
                                        if target_p < cur_page:
                                            pb, pp = _find_prev_btn(cur_msg, cur_page)
                                            if pb:
                                                nm = await _click_and_refresh(cur_msg, pb, max_wait_s=4.5)
                                                if nm and _msg_sig(nm) != _msg_sig(cur_msg):
                                                    cur_msg, cur_page = nm, pp
                                                    continue
                                            restored = await _restore_quality_menu()
                                            if not restored:
                                                return False
                                            cur_msg, cur_page = restored, 1
                                        else:
                                            nb, np = _find_next_btn(cur_msg, cur_page)
                                            if not nb:
                                                return False
                                            nm = await _click_and_refresh(cur_msg, nb, max_wait_s=4.5)
                                            if not nm or _msg_sig(nm) == _msg_sig(cur_msg):
                                                return False
                                            cur_msg, cur_page = nm, np
                                    return cur_page == target_p

                                # Pass 3: Rapid-fire click winners (descending page order), then wait ONCE for all files
                                before_db = _count_stored_files_for_title()
                                burst_t0 = time.time()
                                clicks_sent = 0
                                ACTIVE_JOB["res_tag"] = forced_res or ""

                                for pg in sorted(winners_by_page.keys(), reverse=True):
                                    if SKIP_CURRENT_TITLE:
                                        break
                                    if not await _goto_page(pg):
                                        continue
                                    for w in winners_by_page[pg]:
                                        if SKIP_CURRENT_TITLE or w["text"] in tried_btn_texts:
                                            continue
                                        tried_btn_texts.add(w["text"])
                                        live_btn = None
                                        try:
                                            fm = await client.get_messages(bot_ent, ids=cur_msg.id)
                                            if fm and getattr(fm, "buttons", None):
                                                cur_msg = fm
                                                live_btn = next(
                                                    (bb for rr in fm.buttons for bb in rr if (getattr(bb, "text", "") or "").strip() == w["text"]),
                                                    None,
                                                )
                                        except Exception:
                                            pass
                                        if live_btn is None:
                                            restored = await _restore_quality_menu()
                                            if restored:
                                                cur_msg, cur_page = restored, 1
                                                if await _goto_page(pg):
                                                    live_btn = next(
                                                        (bb for rr in (cur_msg.buttons or []) for bb in rr if (getattr(bb, "text", "") or "").strip() == w["text"]),
                                                        None,
                                                    )
                                        if live_btn is None:
                                            continue
                                        rc = await smart_click_button(live_btn, bot_u)
                                        if rc and (rc.get("external_url") or rc.get("skipped_already_clicked") or rc.get("skipped_blocked")):
                                            continue
                                        clicks_sent += 1
                                        await asyncio.sleep(1.3)

                                if clicks_sent > 0:
                                    got = await wait_for_media_burst(burst_t0, initial_wait=16.0, quiet_gap=4.0, max_total=60.0)
                                    after_db = _count_stored_files_for_title()
                                    verified_here += max(got, max(0, after_db - before_db))
                                return not bool(_compute_needed_buckets())

                            cur_msg = start_msg
                            cur_page = 1
                            seen_sigs = set()
                            max_pages = 25

                            while cur_msg and cur_page <= max_pages and not SKIP_CURRENT_TITLE:
                                needed_now = _compute_needed_buckets()
                                if not needed_now:
                                    return True
                                if forced_res and not any(nb.startswith(f"{forced_res}_") for nb in needed_now):
                                    return False

                                rows_now = getattr(cur_msg, "buttons", None) or []
                                sig = _msg_sig(cur_msg)
                                if sig in seen_sigs:
                                    break
                                seen_sigs.add(sig)

                                cur_stype = _classify_bot_screen(cur_msg)
                                is_res_page = (cur_stype == "RESOLUTION_PAGE")
                                hdr_match_now = trust_header or is_res_page or _header_matches_target(cur_msg)
                                if not hdr_match_now and re.search(r"\bpage\s+\d+\s+of\s+\d+\b", (getattr(cur_msg, "raw_text", None) or cur_msg.text or ""), re.I):
                                    try:
                                        prev_ms = await client.get_messages(bot_ent, max_id=cur_msg.id, limit=2)
                                        for pm in (prev_ms or []):
                                            if not pm.out and _header_matches_target(pm):
                                                hdr_match_now = True
                                                break
                                    except Exception:
                                        pass

                                page_cands = []
                                for r_i, row in enumerate(rows_now):
                                    for c_i, b in enumerate(row):
                                        bt = (getattr(b, "text", "") or "").strip()
                                        if not bt or bt in tried_btn_texts:
                                            continue
                                        if AUTO_DELETE_BTN_RE.search(bt) or _was_button_clicked_recently(bot_u, slug_cur, bt, getattr(b, "data", None), _chcrawl_btn_url(b)):
                                            continue
                                        low_bt = bt.lower()
                                        if any(ad in low_bt for ad in AD_PROMO_WORDS) or "change category" in low_bt:
                                            continue
                                        if nav_skip_re.match(bt) or next_re.match(bt):
                                            continue
                                        if re.fullmatch(r"[·•\[\(«]?\s*\d{1,3}\s*[·•\]\)»]?", bt):
                                            continue
                                        if res_tab_re.fullmatch(re.sub(r"[^\w]", "", bt)):
                                            continue
                                        if multipart_re.search(bt):
                                            continue

                                        qd = parse_quality_descriptor(bt)
                                        is_pure_qual_btn = is_res_page or _is_pure_quality_button(bt)
                                        if not qd:
                                            if is_pure_qual_btn or not re.search(r"\b\d+(?:\.\d+)?\s*(?:GB|MB)\b", bt, re.I):
                                                continue
                                            qd = {"resolution": forced_res or "", "source": "", "codec": "", "audio_tier": extract_audio_tier(bt), "variant_key": forced_res or "STD", "rank": 200}

                                        res_b = qd.get("resolution") or forced_res
                                        if qd.get("source") in ("CAM", "HDTS") or not _is_allowed_resolution(res_b, cmd.get("quality_pref")) or not _is_allowed_codec(bt, cmd.get("quality_pref")):
                                            continue

                                        if is_pure_qual_btn:
                                            if not hdr_match_now or init_tabs:
                                                continue
                                        else:
                                            if score_title_match_any(bt, alt_variants, target_year=ty, expected_media_type=mtype) < 65.0:
                                                continue

                                        if mtype == "series":
                                            ep_b = extract_season_ep_tag(bt, f"S{sn:02d}")
                                            if ep_b == "MOVIE" or not ep_b.startswith(f"S{sn:02d}"):
                                                continue
                                            if missing_eps and episode_num_from_tag(ep_b) not in set(missing_eps):
                                                continue

                                        b_key, _, _ = canonical_quality_bucket(qd.get("variant_key") or "", res_b)
                                        if failed_bucket_counts.get(b_key, 0) >= 2:
                                            continue
                                        if qd.get("codec") and "_" in b_key:
                                            is_needed = (b_key in needed_now) or (
                                                mtype == "movie"
                                                and qd.get("audio_tier", 1) >= 2
                                                and not is_already_in_any_channel(clean_t, "MOVIE", b_key, min_audio_tier=qd["audio_tier"])
                                            )
                                        elif res_b:
                                            is_needed = any(nb.startswith(f"{res_b}_") for nb in needed_now)
                                        else:
                                            is_needed = bool(needed_now)
                                        if not is_needed:
                                            continue

                                        page_cands.append({
                                            "row": r_i, "col": c_i, "text": bt, "btn": b,
                                            "b_key": b_key, "res": res_b or "STD",
                                            "has_codec": bool(qd.get("codec")),
                                            "audio_tier": qd.get("audio_tier", 1),
                                            "rank": qd.get("rank", 0),
                                            "size_b": _parse_size_bytes(bt),
                                        })

                                tagged_res_present = {c["res"] for c in page_cands if c["has_codec"]}
                                bucket_lists = {}
                                for c in page_cands:
                                    if not c["has_codec"] and c["res"] in tagged_res_present:
                                        continue
                                    k = c["b_key"] if c["has_codec"] else f"{c['res']}_UNTAGGED"
                                    bucket_lists.setdefault(k, []).append(c)

                                ordered_buckets = sorted(
                                    bucket_lists.items(),
                                    key=lambda kv: (
                                        RESOLUTION_RANK.get(kv[1][0]["res"], 0),
                                        max(x["audio_tier"] for x in kv[1]),
                                        max(x["rank"] for x in kv[1]),
                                    ),
                                    reverse=True,
                                )

                                for _b_grp, grp_cands in ordered_buckets:
                                    if SKIP_CURRENT_TITLE:
                                        break
                                    grp_cands.sort(
                                        key=lambda x: (
                                            x["audio_tier"],
                                            1 if (0 < x["size_b"] <= 2_500_000_000) else 0,
                                            x["rank"],
                                        ),
                                        reverse=True,
                                    )
                                    for c in grp_cands[:2]:
                                        if SKIP_CURRENT_TITLE or c["text"] in tried_btn_texts:
                                            break
                                        if failed_bucket_counts.get(c["b_key"], 0) >= 2:
                                            break
                                        needed_chk = _compute_needed_buckets()
                                        if not needed_chk:
                                            return True
                                        if c["has_codec"] and "_" in c["b_key"] and c["b_key"] not in needed_chk and c["audio_tier"] < 2:
                                            break
                                        if not c["has_codec"] and c["res"] != "STD" and not any(nb.startswith(f"{c['res']}_") for nb in needed_chk):
                                            break

                                        tried_btn_texts.add(c["text"])
                                        live_btn = None
                                        try:
                                            fresh_m = await client.get_messages(bot_ent, ids=cur_msg.id)
                                            if fresh_m and getattr(fresh_m, "buttons", None):
                                                cur_msg = fresh_m
                                                for rr in fresh_m.buttons:
                                                    for bb in rr:
                                                        if (getattr(bb, "text", "") or "").strip() == c["text"]:
                                                            live_btn = bb
                                                            break
                                                    if live_btn:
                                                        break
                                        except Exception:
                                            pass
                                        if live_btn is None and cur_page == 1:
                                            restored = await _restore_quality_menu()
                                            if restored and getattr(restored, "buttons", None):
                                                cur_msg = restored
                                                for rr in restored.buttons:
                                                    for bb in rr:
                                                        if (getattr(bb, "text", "") or "").strip() == c["text"]:
                                                            live_btn = bb
                                                            break
                                                    if live_btn:
                                                        break
                                        if live_btn is None:
                                            failed_bucket_counts[c["b_key"]] = failed_bucket_counts.get(c["b_key"], 0) + 1
                                            continue

                                        ACTIVE_JOB["res_tag"] = "" if c["res"] == "STD" else c["res"]
                                        before_db = _count_stored_files_for_title()
                                        ts0 = time.time()
                                        rc = await smart_click_button(live_btn, bot_u)
                                        if rc and (rc.get("external_url") or rc.get("skipped_already_clicked") or rc.get("skipped_blocked")):
                                            failed_bucket_counts[c["b_key"]] = failed_bucket_counts.get(c["b_key"], 0) + 1
                                            continue
                                        got = await wait_for_media_burst(ts0, initial_wait=24.0, quiet_gap=7.0)
                                        after_db = _count_stored_files_for_title()
                                        gained = max(got, max(0, after_db - before_db))
                                        if gained > 0:
                                            _record_button_clicked(
                                                bot_u, slug_cur, c["text"],
                                                getattr(live_btn, "data", None), _chcrawl_btn_url(live_btn),
                                                outcome="delivered",
                                            )
                                            verified_here += gained
                                            break
                                        failed_bucket_counts[c["b_key"]] = failed_bucket_counts.get(c["b_key"], 0) + 1
                                        await asyncio.sleep(1.2)

                                if not _compute_needed_buckets():
                                    return True
                                if forced_res and not any(nb.startswith(f"{forced_res}_") for nb in _compute_needed_buckets()):
                                    return False

                                nxt_btn, nxt_page = _find_next_btn(cur_msg, cur_page)
                                if not nxt_btn:
                                    break
                                next_msg = await _click_and_refresh(cur_msg, nxt_btn, max_wait_s=7.0)
                                if not next_msg:
                                    break
                                cur_msg = next_msg
                                cur_page = nxt_page

                            return not bool(_compute_needed_buckets())

                        # Step 2: Resolution-tab bots (Ruaan Search) -> ONLY click tabs for STILL-NEEDED resolutions!
                        if init_tabs:
                            needed_res_order = []
                            for r_want in ("480P", "720P", "1080P", "540P"):
                                if any(nb.startswith(f"{r_want}_") for nb in _compute_needed_buckets()) and r_want in init_tabs:
                                    needed_res_order.append(r_want)
                            if not needed_res_order and "ALL" in init_tabs:
                                needed_res_order = ["ALL"]

                            for r_tab in needed_res_order:
                                if SKIP_CURRENT_TITLE or not _compute_needed_buckets():
                                    break
                                live_tabs = _row_res_tabs(resp_msg)
                                tab_btn = live_tabs.get(r_tab)
                                if not tab_btn:
                                    continue
                                switched = await _click_and_refresh(resp_msg, tab_btn, max_wait_s=7.0)
                                if switched:
                                    resp_msg = switched
                                    done_all = await _walk_all_pages_on_current_view(
                                        resp_msg, forced_res="" if r_tab == "ALL" else r_tab, trust_header=False
                                    )
                                    if done_all:
                                        return {"handled": True, "verified": verified_here, "done_all": True}
                            return {"handled": True, "verified": verified_here, "done_all": not bool(_compute_needed_buckets())}

                        # Step 3: Non-tab bots (FiLE Ai Resolution Page / Hislordship / Apple_moviebot) -> read Page 1 first, then Next only if needed
                        done_all = await _walk_all_pages_on_current_view(
                            resp_msg, forced_res="", trust_header=(opened_verified_title or screen_kind == "RESOLUTION_PAGE")
                        )
                        return {"handled": True, "verified": verified_here, "done_all": done_all}

                    for att, bu in enumerate(ordered_bots):
                        if SKIP_CURRENT_TITLE: break
                        if not bu: break
                        if not cmd.get("show_qualities_only") and not _compute_needed_buckets():
                            break

                        excl.add(bu.lower()); sources_used.append(f"@{bu}")
                        PINNED_ENTITIES["last_bot"], PINNED_ENTITIES["tried_bots"] = bu, list(excl)
                        if cmd.get("manual"):
                            rem_res = sorted({b.split("_")[0].lower() for b in _compute_needed_buckets()})
                            need_lbl = f" [Need: {', '.join(rem_res)}]" if rem_res else ""
                            await client.send_message(
                                "me",
                                f"🔎 <b>Searching @{bu} ({att + 1}/{len(ordered_bots)}):</b> <code>{pop}{f' S{sn:02d}' if mtype=='series' else ''}{f' ({ty})' if ty else ''}</code>{need_lbl}...",
                                parse_mode="HTML",
                            )

                        # Primary advanced sweep (handles FiLE Ai, Hislordship truncated titles, Ruaan needed-only tabs & all pages)
                        if not cmd.get("show_qualities_only"):
                            sw_res = await _smart_needed_bot_sweep(bu, send_q=(send_init if (si == 0 and att == 0) else True))
                            if sw_res.get("handled"):
                                if sw_res.get("verified", 0) > 0:
                                    total_v += sw_res["verified"]
                                    record_bot_outcome(bu, mtype, success=True)
                                else:
                                    record_bot_outcome(bu, mtype, success=False)
                                if sw_res.get("done_all") or not _compute_needed_buckets():
                                    if mtype == "series":
                                        done_seasons.add(sn)
                                    break
                                await asyncio.sleep(1.5)
                                continue

                        # Fallback to existing autonomous session for specialized Store/Series menus
                        season_finished_here = False
                        for _resume in range(4):
                            if SKIP_CURRENT_TITLE: break
                            prev_have = set(get_indexed_seasons_and_eps(clean_t).get(sn, [])) if mtype == "series" else set()
                            out = await run_autonomous_bot_session(
                                bu, tctx, initial_msg=None,
                                send_search=(send_init if (si == 0 and att == 0 and _resume == 0) else True)
                            )
                            st = out.get("status")
                            if st == "QUALITIES_SHOWN" or st in ("BLOCKED", "CANCELED"):
                                season_finished_here = True
                                break
                            if out.get("verified", 0) > 0:
                                total_v += out["verified"]; record_bot_outcome(bu, mtype, success=True)
                                if mtype == "series":
                                    oe = set((cat.get("seasons") or {}).get(sn, []))
                                    he = set(get_indexed_seasons_and_eps(clean_t).get(sn, []))
                                    if oe and len(he) > len(prev_have) and not oe.issubset(he):
                                        tctx["episodes"] = sorted(list(oe - he))
                                        await asyncio.sleep(3.0)
                                        continue
                                    if tctx["pick_best_only"] or not _compute_needed_buckets():
                                        done_seasons.update(out.get("completed_seasons") or [sn])
                                        season_finished_here = True
                                    break
                                else:
                                    if tctx["pick_best_only"] or not _compute_needed_buckets():
                                        season_finished_here = True
                                    break
                            else:
                                if _resume == 0:
                                    record_bot_outcome(bu, mtype, success=False)
                                break
                        if season_finished_here:
                            break
                        await asyncio.sleep(1.5)


                outcome_note = f"Finished {pop} ({mtype}, seasons={req_seasons}): {total_v} verified via {', '.join(dict.fromkeys(sources_used))}"
                if cmd.get("auto_wanted"):
                    conn_auto = _p87_db()
                    conn_auto.execute("UPDATE p87_auto_jobs SET status=?, updated_at=?, last_error=? WHERE media_type=? AND tmdb_id=?",
                                      ("imported" if total_v > 0 else "unavailable", time.time(), "" if total_v > 0 else "No verified matching file returned by configured resources", "tv" if mtype == "series" else "movie", int(cmd.get("wanted_tmdb_id") or 0)))
                    conn_auto.commit(); conn_auto.close()
                WORKING_MEMORY.append({"role": "system_event", "text": outcome_note})
                if total_v > 0:
                    if cmd.get("auto_wanted"):
                        # Keep the website mirror in step with successfully imported radar acquisitions.
                        asyncio.create_task(sync_mirror_to_web(silent=True))
                    await client.send_message("me", f"🏁 <b>Finished:</b> <code>{pop}</code> ({total_v} verified) | 📋 <b>Queue:</b> <code>{len(TITLE_QUEUE)}</code>", parse_mode="HTML")
                elif cmd.get("manual") and not ACTIVE_QUALITY_OFFER:
                    await client.send_message("me", f"⚠️ <b>Not Found:</b> <code>{pop}</code> (Checked: <code>{', '.join(dict.fromkeys(sources_used))}</code>)", parse_mode="HTML")
            except Exception as e:
                if isinstance(cmd, dict) and cmd.get("auto_wanted"):
                    try:
                        conn_auto = _p87_db()
                        conn_auto.execute("UPDATE p87_auto_jobs SET status='failed', updated_at=?, last_error=? WHERE media_type=? AND tmdb_id=?",
                                          (time.time(), redact_secrets(str(e))[:240], "tv" if cmd.get("media_type") == "series" else "movie", int(cmd.get("wanted_tmdb_id") or 0)))
                        conn_auto.commit(); conn_auto.close()
                    except Exception:
                        pass
                print(f"⚠️ Queue error: {redact_secrets(e)}"); await asyncio.sleep(2.0)
                try:
                    await client.send_message("me", f"⚠️ Queue error: {redact_secrets(str(e))[:300]}")
                except Exception:
                    pass

    finally:
        CURRENT_PIPELINE_ACTIVE, ACTIVE_JOB = False, None

CRAWLER_MODES = (
    ["movie", "animation", "bollywood", "korean", "turkish", "horror", "action", "scifi", "crime"]
    if MOVIES_ONLY else
    ["movie", "anime", "animation", "bollywood", "korean", "turkish", "horror", "action", "scifi", "crime", "tv"]
)

async def auto_discovery_crawler_worker():
    """Stays idle by default (AUTO_DISCOVERY_ENABLED=False). Only runs if owner explicitly enables `.auto on`."""
    await asyncio.sleep(12.0)
    while True:
        try:
            if not AUTO_DISCOVERY_ENABLED or CURRENT_PIPELINE_ACTIVE or len(TITLE_QUEUE) > 0: await asyncio.sleep(6.0); continue
            yr, pg, kd = get_crawler_progress()
            items = await tmdb_discover_or_trending(media_type="tv" if kd in ("tv", "anime") else "movie", year=yr, genre=kd if kd in GENRE_NAME_TO_ID else None, limit=8)
            queued = False
            for it in items:
                tn = it.get("title") or ""; ct = normalize_title_key(tn)
                if ct == "unknown" or is_title_crawled_recently(ct, 12): continue
                if is_already_in_any_channel(ct, "MOVIE", "ANY") or bool(get_indexed_seasons_and_eps(ct)):
                    mark_title_crawled(ct, it.get("year")); continue
                mark_title_crawled(ct, it.get("year"))
                if len(get_existing_resolutions(ct, "MOVIE")) >= 4: continue
                TITLE_QUEUE.append(({"raw": tn, "title": tn, "year": it.get("year"), "media_type": it.get("media_type")}, True))
                asyncio.create_task(process_queue()); queued = True; break
            if not queued:
                ni = (CRAWLER_MODES.index(kd) + 1) % len(CRAWLER_MODES) if kd in CRAWLER_MODES else 0
                save_crawler_progress(yr if ni else (yr - 1 if yr > 1995 else current_utc_year()), pg, CRAWLER_MODES[ni])
            await asyncio.sleep(8.0)
        except Exception: await asyncio.sleep(12.0)

async def scheduled_jobs_worker():
    """Executes due scheduled_jobs stored in SQLite cleanly in the background."""
    await asyncio.sleep(20.0)
    while True:
        try:
            now = time.time(); conn = sqlite3.connect("storage_index.db")
            jobs = conn.execute("SELECT job_id, task_prompt, interval_minutes, COALESCE(last_run, 0) FROM scheduled_jobs WHERE active=1").fetchall()
            for jid, prompt, mins, lr in jobs:
                if now - float(lr or 0) >= max(5, int(mins)) * 60:
                    conn.execute("UPDATE scheduled_jobs SET last_run=? WHERE job_id=?", (now, jid))
                    conn.commit()
                    asyncio.create_task(run_autonomous_ai_agent(prompt, None))
            conn.close()
        except Exception as e: print(f"⚠️ Scheduler error: {redact_secrets(e)}")
        await asyncio.sleep(60.0)

# ============================================================================
# 11. NATIVE MULTI-TURN GEMINI TOOL-CALLING BRAIN (PILLARS A, B, C, D)
# ============================================================================
def set_scan_stop(flag: bool):
    global SCAN_STOP
    SCAN_STOP = bool(flag)

def _pick_admin_bot_token() -> str:
    return STORE_BOT_TOKEN or WEBSITE_BOT_TOKEN or (BOT_POOL[0]["token"] if BOT_POOL else "")

def ai_search_storage(query: str, channel_filter: str = "", limit: int = 15) -> str:
    """Sub-15ms FTS5 search across all indexed storage channels; returns exact channel_id & msg_id for follow-up actions."""
    ch_map = load_all_channels_from_db()
    id_to_name = {cid: name.upper() for name, cid in ch_map.items()}
    for r in get_all_registered_storage_channels(include_disabled=True):
        id_to_name.setdefault(int(r[0]), (r[1] or str(r[0])).upper())
    target_cid = None
    if channel_filter:
        cf = channel_filter.strip().lower()
        for cname, cid in ch_map.items():
            if cf == cname.lower() or cf in cname.lower() or cf == str(cid):
                target_cid = cid
                break

    raw_hits = search_all_channels_fts(query, limit=max(1, min(int(limit or 15), 40)) * (3 if target_cid else 1))
    hits = [h for h in raw_hits if (not target_cid or int(h["channel_id"]) == int(target_cid))][:max(1, min(int(limit or 15), 40))]
    if not hits:
        return json.dumps({"found": 0, "query": query, "results": []})

    out = []
    for h in hits:
        out.append({
            "channel_id": h["channel_id"],
            "channel": id_to_name.get(h["channel_id"], str(h["channel_id"])),
            "msg_id": h["msg_id"],
            "title": h["title"],
            "ep_tag": h["ep"],
            "res": h["res"],
            "size_mb": h["size_mb"],
            "file_name": h["file_name"]
        })
    return json.dumps({"found": len(out), "query": query, "results": out}, ensure_ascii=False)

def ai_get_storage_overview() -> str:
    """Returns live counts from the FTS5 mirror, indexed_files_v4, series index cards, and storage_channels registry."""
    ch_map = load_all_channels_from_db()
    id_to_name = {cid: name.upper() for name, cid in ch_map.items()}
    for r in get_all_registered_storage_channels(include_disabled=True):
        id_to_name.setdefault(int(r[0]), (r[1] or str(r[0])).upper())
    conn = sqlite3.connect("storage_index.db")
    try:
        total_mirror = conn.execute("SELECT COUNT(*) FROM media_mirror").fetchone()[0]
        total_indexed = conn.execute("SELECT COUNT(*) FROM indexed_files_v4 WHERE message_id>0").fetchone()[0]
        total_series_cards = conn.execute("SELECT COUNT(*) FROM series_index_cards").fetchone()[0]
        total_reg_channels = conn.execute("SELECT COUNT(*) FROM storage_channels WHERE enabled=1").fetchone()[0]
        per_ch = conn.execute(
            "SELECT channel_id, COUNT(*) FROM media_mirror GROUP BY channel_id ORDER BY COUNT(*) DESC LIMIT 30"
        ).fetchall()
    except Exception as e:
        conn.close()
        return json.dumps({"error": str(e)})
    conn.close()
    breakdown = {id_to_name.get(cid, str(cid)): cnt for cid, cnt in per_ch}
    return json.dumps({
        "total_mirror_files": total_mirror,
        "total_indexed_files": total_indexed,
        "series_index_cards": total_series_cards,
        "registered_storage_channels": total_reg_channels,
        "per_channel_counts": breakdown
    }, ensure_ascii=False)

async def ai_live_edit_post(
    channel_id: int,
    msg_id: int,
    new_title: str = "",
    new_year: int = 0,
    new_genres: str = "",
    new_rating: str = "",
    new_ep_tag: str = "",
    custom_caption: str = "",
    move_to_category: str = "",
    delete_post: bool = False,
    refetch_tmdb: bool = False
) -> str:
    """Edits, moves, refreshes TMDB, or deletes any live storage channel post and syncs SQLite + FTS5 + Series Index."""
    channel_id, msg_id = int(channel_id), int(msg_id)
    tok = _pick_admin_bot_token()

    conn = sqlite3.connect("storage_index.db")
    row = conn.execute(
        "SELECT raw_filename, caption, clean_title, ep_tag, res_tag, variant_key, file_size FROM media_mirror WHERE channel_id=? AND msg_id=?",
        (channel_id, msg_id)
    ).fetchone()
    conn.close()

    raw_fn = (row[0] if row else "") or "Media.mkv"
    raw_cap = (row[1] if row else "") or ""
    old_title = (row[2] if row else "") or normalize_title_key(raw_fn)
    ep_tag = (new_ep_tag.strip().upper() if new_ep_tag else (row[3] if row else "MOVIE")) or "MOVIE"
    file_size = int(row[6] if row and row[6] else 0)

    async with aiohttp.ClientSession() as session:
        if delete_post:
            deleted = False
            if tok:
                r = await _bot_api_post(session, tok, "deleteMessage", {"chat_id": channel_id, "message_id": msg_id})
                deleted = bool(r.get("ok"))
            if not deleted:
                try:
                    await client.delete_messages(channel_id, [msg_id])
                    deleted = True
                except Exception:
                    pass
            conn = sqlite3.connect("storage_index.db")
            conn.execute("DELETE FROM media_mirror WHERE channel_id=? AND msg_id=?", (channel_id, msg_id))
            conn.execute("DELETE FROM indexed_files_v4 WHERE channel_id=? AND message_id=?", (channel_id, msg_id))
            conn.commit()
            conn.close()
            return json.dumps({"ok": deleted, "action": "deleted", "channel_id": channel_id, "msg_id": msg_id})

        target_cid, target_mid = channel_id, msg_id
        if move_to_category:
            new_cid = await get_or_create_genre_channel(move_to_category.strip().lower())
            if new_cid and new_cid != channel_id and tok:
                cp = await _bot_api_post(session, tok, "copyMessage", {
                    "chat_id": new_cid, "from_chat_id": channel_id, "message_id": msg_id,
                    "reply_markup": json.dumps(GREEN_BOT_API_MARKUP)
                })
                if cp.get("ok") and (cp.get("result") or {}).get("message_id"):
                    target_cid, target_mid = new_cid, cp["result"]["message_id"]
                    await _bot_api_post(session, tok, "deleteMessage", {"chat_id": channel_id, "message_id": msg_id})
                    conn = sqlite3.connect("storage_index.db")
                    conn.execute("UPDATE media_mirror SET channel_id=?, msg_id=? WHERE channel_id=? AND msg_id=?", (target_cid, target_mid, channel_id, msg_id))
                    conn.execute("DELETE FROM indexed_files_v4 WHERE channel_id=? AND message_id=?", (channel_id, msg_id))
                    conn.commit()
                    conn.close()

        title_seed = new_title.strip() or old_title.title()
        yr_seed = int(new_year) if new_year else extract_year_from_text(raw_fn)
        is_amh_dub = bool(re.search(r"በትርጉም|ትርጉም|hindi_amharic", f"{raw_fn} {raw_cap}", re.I))
        is_hin_dub = bool(re.search(r"\b(?:hindi\s*dub(?:bed)?|hin\s*dub)\b", f"{raw_fn} {raw_cap}", re.I))

        if refetch_tmdb or new_title or new_year or new_genres or new_rating or new_ep_tag:
            if is_amh_dub or is_hin_dub:
                meta = await fetch_exact_dub_meta(title_seed, yr_seed, force_type="series" if ep_tag != "MOVIE" else "movie")
            else:
                meta = await fetch_meta(title_seed, yr_seed, force_type="series" if ep_tag != "MOVIE" else "movie")
            if new_title.strip():
                meta["public_title"] = new_title.strip()
                meta["title"] = normalize_title_key(new_title.strip())
            if new_year:
                meta["year"] = int(new_year)
            if new_genres.strip():
                meta["genres"] = new_genres.strip()
            if new_rating.strip():
                meta["rating"] = new_rating.strip()
        else:
            meta = {"public_title": title_seed, "title": normalize_title_key(title_seed), "year": yr_seed, "genres": new_genres, "rating": new_rating, "language": "", "runtime": ""}

        final_cap = custom_caption.strip() if custom_caption.strip() else build_final_caption(
            raw_fn, raw_cap, meta, file_size, ep_tag, amharic_dubbed=is_amh_dub
        )

        edited = False
        if tok:
            res = await _bot_api_post(session, tok, "editMessageCaption", {
                "chat_id": target_cid, "message_id": target_mid, "caption": final_cap,
                "parse_mode": "HTML", "reply_markup": json.dumps(GREEN_BOT_API_MARKUP)
            })
            edited = bool(res.get("ok") or "not modified" in (res.get("description") or "").lower())
        if not edited:
            try:
                await client.edit_message(target_cid, target_mid, final_cap, parse_mode="html")
                edited = True
            except Exception as e:
                return json.dumps({"ok": False, "error": redact_secrets(e)[:120]})

    comb = f"{raw_fn}\n{final_cap}"
    rt = extract_resolution_tag(comb, "HD") or "HD"
    at = 2 if (is_amh_dub or is_hin_dub) else extract_audio_tier(comb)
    b_key, _, _ = canonical_quality_bucket(extract_movie_variant_key(comb, rt, at), rt)
    vk = ("AMH_DUB_" if is_amh_dub else "") + (b_key if b_key != "STANDARD" else rt)
    record_indexed_file(target_cid, target_mid, meta["public_title"], ep_tag, rt, vk, at, raw_fn)

    conn = sqlite3.connect("storage_index.db")
    conn.execute(
        "UPDATE media_mirror SET clean_title=?, ep_tag=?, res_tag=?, variant_key=?, caption=? WHERE channel_id=? AND msg_id=?",
        (normalize_title_key(meta["public_title"]), ep_tag, rt, vk, final_cap[:1500], target_cid, target_mid)
    )
    conn.commit()
    conn.close()

    if ep_tag != "MOVIE" and re.match(r"^S\d{2}E\d{2,4}$", ep_tag):
        await update_series_index_card({**meta, "is_series": True}, ep_tag)

    return json.dumps({
        "ok": True,
        "channel_id": target_cid,
        "msg_id": target_mid,
        "title": meta["public_title"],
        "ep_tag": ep_tag,
        "moved_to": move_to_category or None
    }, ensure_ascii=False)


AGENT_TOOL_DECLARATIONS = [
    {"name": "tmdb_discover_or_trending", "description": "Live TMDB API: get trending or top movies/series/anime by year, genre, language, or search query (e.g. 'trending series in 2025').", "parameters": {"type": "OBJECT", "properties": {"media_type": {"type": "STRING"}, "year": {"type": "INTEGER"}, "genre": {"type": "STRING"}, "language": {"type": "STRING"}, "query": {"type": "STRING"}, "limit": {"type": "INTEGER"}}}},
    {"name": "tg_list_dialogs", "description": "Find any Telegram channel, group, or bot in the owner's account by partial English/Amharic name, username, or ID.", "parameters": {"type": "OBJECT", "properties": {"query": {"type": "STRING"}, "limit": {"type": "INTEGER"}}}},
    {"name": "tg_read_messages", "description": "Read recent messages from any channel/bot including text, media info, embedded hyperlinks, and indexed inline buttons (r0c0, r1c0...).", "parameters": {"type": "OBJECT", "properties": {"peer": {"type": "STRING"}, "limit": {"type": "INTEGER"}, "search": {"type": "STRING"}, "include_links": {"type": "BOOLEAN"}}, "required": ["peer"]}},
    {"name": "tg_interact", "description": "Act as a normal user on any Telegram bot/channel: send a message, click an inline button ID (e.g. r0c1), or join a t.me URL and inspect the updated response.", "parameters": {"type": "OBJECT", "properties": {"peer": {"type": "STRING"}, "action": {"type": "STRING"}, "value": {"type": "STRING"}, "msg_id": {"type": "INTEGER"}, "wait_seconds": {"type": "NUMBER"}}, "required": ["peer", "action"]}},
    {"name": "storage_query", "description": "Run a safe read-only SQLite SELECT query against storage_index.db (tables: indexed_files_v4, media_mirror, storage_channels, dynamic_channels, series_index_cards, bot_health_stats, bot_playbooks, owner_preferences).", "parameters": {"type": "OBJECT", "properties": {"sql_query": {"type": "STRING"}}, "required": ["sql_query"]}},
    {"name": "queue_media_download", "description": "Download movie or TV series across TV Series Index-4 and search bots with multi-quality options. Omit 'seasons' to download ALL seasons of a series; pass seasons=[1] for 'season 1 only', or seasons=[3,4,5,6], or seasons='remaining'.", "parameters": {"type": "OBJECT", "properties": {"title": {"type": "STRING"}, "year": {"type": "INTEGER"}, "media_type": {"type": "STRING"}, "seasons": {"type": "ARRAY", "items": {"type": "INTEGER"}}, "seasons_mode": {"type": "STRING"}, "episodes": {"type": "ARRAY", "items": {"type": "INTEGER"}}, "preferred_bot": {"type": "STRING"}, "quality_pref": {"type": "STRING"}, "language_pref": {"type": "STRING"}, "audio_pref": {"type": "STRING"}, "show_qualities_only": {"type": "BOOLEAN"}}, "required": ["title"]}},
    {"name": "refill_series", "description": "Advanced series refill: scans ALL storage channels first, forwards/consolidates any already-found episodes cleanly, then queues ONLY genuinely missing seasons/episodes to complete the full series. Supports all series (omit title), a single series (e.g. 'Teen Wolf'), or a single season (title='Teen Wolf', season=1).", "parameters": {"type": "OBJECT", "properties": {"title": {"type": "STRING"}, "season": {"type": "INTEGER"}}}},
    {"name": "check_latest_releases", "description": "Manual latest release check ('check latest'): scans all storage channels first, skips every already-uploaded title, and queues only genuinely missing latest movies/series.", "parameters": {"type": "OBJECT", "properties": {"media_kind": {"type": "STRING"}, "year": {"type": "INTEGER"}, "limit": {"type": "INTEGER"}}}},
    {"name": "manage_storage_channels", "description": "Add, remove, or list channels in the permanent storage_channels scan registry.", "parameters": {"type": "OBJECT", "properties": {"action": {"type": "STRING"}, "target": {"type": "STRING"}}, "required": ["action"]}},
    {"name": "search_tv_series_index", "description": "Directly navigate TV Series Index-4 as a normal user to find and download a series (all seasons or specific seasons) with all available quality options.", "parameters": {"type": "OBJECT", "properties": {"title": {"type": "STRING"}, "seasons": {"type": "ARRAY", "items": {"type": "INTEGER"}}, "quality_pref": {"type": "STRING"}, "index_hint": {"type": "STRING"}}, "required": ["title"]}},
    {"name": "harvest_channel_or_bot", "description": "Read an Amharic Dubbed or Amharic Movies channel/bot, click Download buttons, fetch real TMDB/OMDb info + poster, and publish with exact original-movie caption parity (Audio changed to Amharic Dubbed).", "parameters": {"type": "OBJECT", "properties": {"source": {"type": "STRING"}, "mode": {"type": "STRING"}, "limit": {"type": "INTEGER"}}, "required": ["source"]}},
    {"name": "repopulate_series_index", "description": "Scan ALL storage channels, rebuild every Series Index Card (strictly series-only, never movies, 1 random balanced bot per series), and optionally run advanced refill for missing seasons/episodes.", "parameters": {"type": "OBJECT", "properties": {"refill_missing": {"type": "BOOLEAN"}}}},
    {"name": "delete_targeted_media", "description": "Delete a specific movie, series, season, or episode list from Telegram storage & SQLite (auto-confirms if >5 posts).", "parameters": {"type": "OBJECT", "properties": {"title": {"type": "STRING"}, "season": {"type": "INTEGER"}, "episodes": {"type": "ARRAY", "items": {"type": "INTEGER"}}, "channel_key": {"type": "STRING"}}, "required": ["title"]}},
    {"name": "rename_media_or_channel", "description": "Rename a Telegram channel OR re-caption/rename exact movie/series/episode posts using real TMDB metadata.", "parameters": {"type": "OBJECT", "properties": {"target_type": {"type": "STRING"}, "target": {"type": "STRING"}, "new_name": {"type": "STRING"}, "season": {"type": "INTEGER"}, "episode": {"type": "INTEGER"}}, "required": ["target_type", "target"]}},
    {"name": "memory_upsert", "description": "Save a learned bot playbook, owner preference, permanent rule, or memory to SQLite.", "parameters": {"type": "OBJECT", "properties": {"scope": {"type": "STRING"}, "key": {"type": "STRING"}, "value": {"type": "STRING"}}, "required": ["scope", "key", "value"]}},
    {"name": "system_control", "description": "System ops: stop, resume, switch_bot, dedup, syncbot, syncturso, add_bot, create_channel, delete_channel, list_files, search_account, inspect_website, repopulate_channel, reupload_media, rename_all_public, schedule_job, stage_skill, set_autodelete, crawler.", "parameters": {"type": "OBJECT", "properties": {"op": {"type": "STRING"}, "target": {"type": "STRING"}, "title": {"type": "STRING"}, "channel_key": {"type": "STRING"}, "seconds": {"type": "INTEGER"}, "year": {"type": "INTEGER"}, "mode": {"type": "STRING"}, "enabled": {"type": "BOOLEAN"}, "interval_minutes": {"type": "INTEGER"}, "task_prompt": {"type": "STRING"}, "cap_name": {"type": "STRING"}, "python_code": {"type": "STRING"}}, "required": ["op"]}},
    {"name": "search_storage_fts", "description": "Sub-15ms FTS5 search across all indexed storage channels. ALWAYS call first to check storage or get channel_id and msg_id before editing, moving, or deleting.", "parameters": {"type": "OBJECT", "properties": {"query": {"type": "STRING"}, "channel_filter": {"type": "STRING"}, "limit": {"type": "INTEGER"}}, "required": ["query"]}},
    {"name": "scan_channels_resumable", "description": "Starts, resumes, or stops the resumable background scanner for 10k-100k+ file channels.", "parameters": {"type": "OBJECT", "properties": {"target": {"type": "STRING"}, "force_full": {"type": "BOOLEAN"}, "stop": {"type": "BOOLEAN"}}, "required": ["target"]}},
    {"name": "live_edit_storage_post", "description": "Live-edits, refreshes TMDB, moves to another category channel, or deletes an existing storage post and syncs SQLite + FTS5 + Series Index.", "parameters": {"type": "OBJECT", "properties": {"channel_id": {"type": "INTEGER"}, "msg_id": {"type": "INTEGER"}, "new_title": {"type": "STRING"}, "new_year": {"type": "INTEGER"}, "new_genres": {"type": "STRING"}, "new_rating": {"type": "STRING"}, "new_ep_tag": {"type": "STRING"}, "custom_caption": {"type": "STRING"}, "move_to_category": {"type": "STRING"}, "refetch_tmdb": {"type": "BOOLEAN"}, "delete_post": {"type": "BOOLEAN"}}, "required": ["channel_id", "msg_id"]}},
    {"name": "get_storage_overview", "description": "Returns live file counts across FTS5 mirror, indexed_files_v4, series cards, and per-channel totals.", "parameters": {"type": "OBJECT", "properties": {}}},
    {"name": "download_franchise_movies", "description": "Resolves a movie franchise or universe (e.g. Saw, Scream, John Wick, Fast & Furious, MCU, DC, Conjuring) via TMDB, sorts chronologically from Part 1 up to the latest released date (skipping unreleased future films), skips already-complete vault titles, queues missing movies/qualities across all healthy bots, and auto-tracks future sequels. Set mode='auto' to discover trending missing franchises automatically.", "parameters": {"type": "OBJECT", "properties": {"franchise_name": {"type": "STRING"}, "mode": {"type": "STRING"}, "cutoff_date": {"type": "STRING"}, "quality_pref": {"type": "STRING"}, "from_year": {"type": "INTEGER"}, "max_franchises": {"type": "INTEGER"}}}},
]

if MOVIES_ONLY:
    AGENT_TOOL_DECLARATIONS = [
        t for t in AGENT_TOOL_DECLARATIONS
        if t["name"] not in {"refill_series", "search_tv_series_index", "repopulate_series_index"}
    ]

def build_dynamic_system_prompt() -> str:
    conn = sqlite3.connect("storage_index.db")
    prefs = "\n".join(f"- {k}: {v}" for k, v in conn.execute("SELECT pref_key, pref_value FROM owner_preferences").fetchall())
    plays = "\n".join(f"- {k}: {v}" for k, v in conn.execute("SELECT peer_key, playbook_text FROM bot_playbooks").fetchall())
    rules = "\n".join(f"- #{i}: {t}" for i, t in conn.execute("SELECT id, rule_text FROM behavior_rules WHERE active=1").fetchall())
    conn.close()
    return (
        f"You are THE BACKROOM AUTONOMOUS AI ASSISTANT (Date: {current_utc_date_str()}). You think, reason, and obey the owner naturally using your real tools.\n"
        + ("MODE: STRICTLY MOVIES-ONLY ACCOUNT. Never queue TV series, episodes, or Series Index actions; always pass media_type='movie'.\n" if MOVIES_ONLY else "")
        + f"LIVE STATE: ActiveJob={ACTIVE_JOB} | Queue={len(TITLE_QUEUE)} | AutoCrawler={'ON' if AUTO_DISCOVERY_ENABLED else 'OFF (Manual .checklatest)'} | SearchBots={get_configured_search_bots()} | DeliveryBots={[b['username'] for b in BOT_POOL]} | PinnedContext={json.dumps(PINNED_ENTITIES)}\n"
        f"OWNER PREFERENCES:\n{prefs}\n"
        f"LEARNED BOT PLAYBOOKS:\n{plays}\n"
        f"PERMANENT RULES:\n{rules or '- None'}\n"
        f"BEHAVIOR:\n"
        f"- For 'refill', 'refill <series>', or 'refill <series> season <N>', ALWAYS call refill_series tool (which scans every storage channel, forwards existing files, and queues missing episodes).\n"
        f"- For 'check latest', 'check latest movies/series', ALWAYS call check_latest_releases tool.\n"
        f"- If owner gives a new file/caption format template, convert it using placeholders {{file_name}}, {{title_line}}, {{genres}}, {{rating}}, {{language}}, {{duration}}, {{specs}}, {{audio_track}}, {{subtitles}}, {{audio_list}} and save it via memory_upsert(scope='preference', key='caption_template', value=...) so uploads use it immediately.\n"
        f"- NEVER invent search results, trending lists, or video qualities — ALWAYS call your real tools.\n"
        f"- When owner mentions ONLY a series title (e.g. 'Teen Wolf'), omit 'seasons' so ALL seasons & multi-quality options download automatically. When owner specifies 'season 1 only' or 'seasons 3,4,5,6', pass that exact list.\n"
        f"- Keep replies super short and direct (1-3 lines unless listing results). Use Telegram HTML (<b>, <code>, <i>), NEVER markdown **bold**. Never expose tokens or secrets."
    )

async def dispatch_native_tool(name: str, args: dict, raw_req: str) -> str:
    global SKIP_CURRENT_TITLE, AUTO_DISCOVERY_ENABLED, AUTO_DELETE_SECONDS, PENDING_CONFIRMATION
    args = args or {}
    log_audit_event(raw_req, name, "TIER1", "CALL")
    if name == "tmdb_discover_or_trending":
        return json.dumps(await tmdb_discover_or_trending(args.get("media_type", "tv"), args.get("year"), args.get("genre"), args.get("language"), args.get("query"), args.get("limit", 12)))
    if name == "tg_list_dialogs":
        return json.dumps(await tg_list_dialogs_primitive(args.get("query", ""), int(args.get("limit") or 20)))
    if name == "tg_read_messages":
        return json.dumps(await tg_read_messages_primitive(args["peer"], int(args.get("limit") or 8), args.get("search"), bool(args.get("include_links", True))))
    if name == "tg_interact":
        return json.dumps(await tg_interact_primitive(args["peer"], args["action"], args.get("value", ""), args.get("msg_id"), float(args.get("wait_seconds") or 5.0)))
    if name == "storage_query":
        return safe_readonly_storage_query(args.get("sql_query", ""))
    if name == "search_tv_series_index":
        res = await search_tv_series_index_as_user(args["title"], target_seasons=args.get("seasons"), quality_pref=args.get("quality_pref"), index_hint=args.get("index_hint"))
        return json.dumps(res)
    if name == "refill_series":
        if REFILL_RUNNING:
            return "An advanced refill is already running in the background."
        t_title = (args.get("title") or "").strip() or None
        t_season = int(args["season"]) if args.get("season") is not None else None
        async def _bg_refill():
            res = await refill_series_advanced(target_title=t_title, target_season=t_season, scan_first=True)
            await client.send_message("me", res["summary"], parse_mode="HTML")
        asyncio.create_task(_bg_refill())
        scope_txt = f"'{t_title}'" + (f" Season {t_season}" if t_season else " (all seasons)") if t_title else "ALL series"
        return f"Started advanced refill for {scope_txt}: scanning all storage channels, forwarding existing matches, and queueing missing episodes."
    if name == "check_latest_releases":
        if CHECKLATEST_RUNNING:
            return "A manual latest release check is already running."
        mk = str(args.get("media_kind") or "all")
        yr = int(args["year"]) if args.get("year") else None
        lim = int(args.get("limit") or 10)
        async def _bg_latest():
            res = await check_latest_releases(media_kind=mk, year=yr, limit=lim)
            await client.send_message("me", res["summary"], parse_mode="HTML")
        asyncio.create_task(_bg_latest())
        return f"Started manual latest release check ({mk}, year={yr or current_utc_year()}): scanning your channels first so already-uploaded titles are skipped."
    if name == "manage_storage_channels":
        act = (args.get("action") or "list").lower()
        tgt = (args.get("target") or "").strip()
        if act == "add" and tgt:
            ms = await resolve_dialog_or_channel(tgt)
            if not ms:
                return f"Channel '{tgt}' not found."
            _, cid, cname = ms[0]
            register_storage_channel(cid, cname, enabled=1)
            return f"Registered storage channel '{cname}' ({cid}) in storage_channels."
        if act == "remove" and tgt:
            ms = await resolve_dialog_or_channel(tgt)
            if not ms:
                return f"Channel '{tgt}' not found."
            _, cid, cname = ms[0]
            unregister_storage_channel(cid)
            return f"Disabled storage channel '{cname}' ({cid}) from scan registry."
        regs = get_all_registered_storage_channels(include_disabled=True)
        return json.dumps([{"channel_id": r[0], "title": r[1], "enabled": bool(r[2]), "last_msg_id": r[3]} for r in regs])
    if name == "queue_media_download":
        seasons_val = args.get("seasons_mode") if args.get("seasons_mode") in ("remaining", "rest", "all") else args.get("seasons")
        cmd = {"raw": args["title"], "title": args["title"], "year": args.get("year"), "media_type": args.get("media_type"), "seasons": seasons_val, "season": seasons_val[0] if isinstance(seasons_val, list) and seasons_val else None, "episodes": args.get("episodes"), "bot_entity": (args.get("preferred_bot") or "").lstrip("@").strip() or None, "quality_pref": args.get("quality_pref"), "language_pref": args.get("language_pref"), "audio_pref": args.get("audio_pref"), "show_qualities_only": bool(args.get("show_qualities_only")), "all_qualities": True, "manual": True}
        TITLE_QUEUE.append((cmd, True))
        asyncio.create_task(process_queue())
        return f"Queued '{args['title']}' (seasons={seasons_val or 'ALL_SEASONS'}, bot={cmd['bot_entity'] or 'TV Series Index + Bot Pool'})."
    if name == "harvest_channel_or_bot":
        return await harvest_channel_or_bot(args["source"], mode=args.get("mode", "auto"), limit=int(args.get("limit") or 15))
    if name == "search_storage_fts":
        return ai_search_storage(
            str(args.get("query", "")),
            channel_filter=str(args.get("channel_filter", "")),
            limit=int(args.get("limit", 15) or 15)
        )
    if name == "get_storage_overview":
        return ai_get_storage_overview()
    if name == "download_franchise_movies":
        if (args.get("mode") or "").lower() in ("auto", "trending"):
            return await discover_and_queue_trending_franchises(
                from_year=int(args.get("from_year") or 2024),
                max_franchises=int(args.get("max_franchises") or 8),
                quality_pref=args.get("quality_pref"),
            )
        res = await queue_franchise_movies(
            query=str(args.get("franchise_name") or ""),
            cutoff_date=args.get("cutoff_date"),
            quality_pref=args.get("quality_pref"),
            auto_track=True,
            dry_run=False,
        )
        return res["summary"]
    if name == "scan_channels_resumable":
        if bool(args.get("stop", False)):
            set_scan_stop(True)
            return json.dumps({"ok": True, "status": "Stop signal sent to active channel scanner."})
        set_scan_stop(False)
        target = str(args.get("target", "all") or "all")
        force_full = bool(args.get("force_full", False))
        async def _bg_scan():
            rep = await scan_all_channels_detailed(target, force_full=force_full)
            await client.send_message("me", rep, parse_mode="HTML")
        asyncio.create_task(_bg_scan())
        return json.dumps({"ok": True, "status": f"Started background scan for '{target}' (force_full={force_full}). Report will be sent to Saved Messages when finished."})
    if name == "live_edit_storage_post":
        return await ai_live_edit_post(
            channel_id=int(args["channel_id"]),
            msg_id=int(args["msg_id"]),
            new_title=str(args.get("new_title", "")),
            new_year=int(args.get("new_year", 0) or 0),
            new_genres=str(args.get("new_genres", "")),
            new_rating=str(args.get("new_rating", "")),
            new_ep_tag=str(args.get("new_ep_tag", "")),
            custom_caption=str(args.get("custom_caption", "")),
            move_to_category=str(args.get("move_to_category", "")),
            delete_post=bool(args.get("delete_post", False)),
            refetch_tmdb=bool(args.get("refetch_tmdb", False))
        )
    if name == "repopulate_series_index":
        if REBUILD_RUNNING:
            return "Series index rebuild is already running in the background."
        async def _bg_rebuild():
            global REBUILD_RUNNING
            REBUILD_RUNNING = True
            try:
                r = await rebuild_series_index_channel(refill_missing=bool(args.get("refill_missing", True)))
                await client.send_message("me", r["summary"], parse_mode="HTML")
            finally:
                REBUILD_RUNNING = False
        asyncio.create_task(_bg_rebuild())
        return "Started full-channel series-only index repopulation + missing-episode refill in the background. I will notify you when done!"
    if name == "delete_targeted_media":
        cnt, targets = await count_matching_media_for_delete(args["title"], args.get("season"), args.get("episodes"), args.get("channel_key"))
        if cnt > 5:
            PENDING_CONFIRMATION = {"kind": "delete_media", "args": args, "targets": targets, "count": cnt, "expires_at": time.time() + 60.0}
            return f"TIER2_CONFIRM_REQUIRED: Found {cnt} posts matching '{args['title']}'. Ask owner to reply 'confirm' within 60s to delete all {cnt} posts."
        return await delete_targeted_media(args["title"], args.get("season"), args.get("episodes"), args.get("channel_key"), precomputed=targets)
    if name == "rename_media_or_channel":
        return await rename_targeted_media_or_channel(args.get("target_type", "media"), args["target"], args.get("new_name"), args.get("season"), args.get("episode"))
    if name == "memory_upsert":
        return memory_upsert(args["scope"], args["key"], args["value"])
    if name == "system_control":
        op = (args.get("op") or "").lower()
        if op == "stop": AUTO_DISCOVERY_ENABLED = False; TITLE_QUEUE.clear(); SKIP_CURRENT_TITLE = True; FILE_COMPLETED_EVENT.set(); return "Stopped all searches & cleared queue."
        if op == "resume":
            sv = load_agent_session("last_task")
            if not sv: return "No paused task."
            sv["manual"] = True; TITLE_QUEUE.appendleft((sv, True)); asyncio.create_task(process_queue()); return f"Resumed {sv.get('title')}."
        if op == "switch_bot":
            if not PINNED_ENTITIES.get("last_title"): return "No prior title."
            tried = set(PINNED_ENTITIES.get("tried_bots") or [])
            if PINNED_ENTITIES.get("last_bot"): tried.add(PINNED_ENTITIES["last_bot"].lower())
            nb = select_eligible_search_bot(PINNED_ENTITIES.get("last_media_type") or "any", exclude_bots=tried)
            if not nb: return "All bots tried."
            TITLE_QUEUE.appendleft(({"raw": PINNED_ENTITIES["last_title"], "title": PINNED_ENTITIES["last_title"], "year": PINNED_ENTITIES.get("last_year"), "media_type": PINNED_ENTITIES.get("last_media_type"), "seasons": PINNED_ENTITIES.get("last_seasons"), "bot_entity": nb, "exclude_bots": list(tried), "manual": True}, True))
            asyncio.create_task(process_queue()); return f"Switched to @{nb}."
        if op == "dedup":
            if DEDUP_RUNNING:
                return "Deduplication is already running in the background."
            async def _bg_dedup():
                r = await deduplicate_storage_channels(args.get("target"))
                await client.send_message("me", r.get("summary") or f"🧹 Scanned <code>{r['scanned']}</code>, deleted <code>{r['deleted']}</code>.", parse_mode="HTML")
            asyncio.create_task(_bg_dedup())
            return "Started advanced cross-channel zero-duplicates cleanup in the background. I will report the exact count when finished!"
        if op == "syncbot": return json.dumps(await sync_channels_to_website_bot(args.get("target") or "all", 500))
        if op == "syncturso": return json.dumps(await bulk_sync_channels_to_turso(args.get("target") or "all", None))
        if op == "add_bot": return add_search_bot_to_pool(args.get("target", ""))
        if op == "create_channel":
            k = re.sub(r"[^a-z0-9_]+", "_", (args.get("channel_key") or args.get("target") or "custom").lower()).strip("_")
            return f"Channel '{k}' ready (id={await get_or_create_genre_channel(k, custom_title=args.get('title'))})"
        if op == "delete_channel":
            PENDING_CONFIRMATION = {"kind": "delete_channel", "target": args.get("target"), "expires_at": time.time() + 60.0}
            return f"TIER2_CONFIRM_REQUIRED: Ask owner to reply 'confirm' within 60s to permanently delete channel '{args.get('target')}'."
        if op == "list_files": return await list_storage_files_summary(args.get("target", ""))
        if op == "search_account": return await search_account_intelligence(args.get("target", ""))
        if op == "inspect_website": return await inspect_website_intelligence(args.get("target"))
        if op == "repopulate_channel": return await wipe_and_reupload_storage_channel(args.get("target", ""), redownload_from_bots=bool(args.get("enabled")))
        if op == "reupload_media": return f"Re-uploaded {await resync_files_for_website(args.get('target'), 8)} item(s)."
        if op == "rename_all_public": return f"Renamed/readjusted {await rename_and_readjust_all_channels()} file(s)."
        if op == "schedule_job":
            jid = f"job_{int(time.time())}"
            conn = sqlite3.connect("storage_index.db"); conn.execute("INSERT OR REPLACE INTO scheduled_jobs VALUES (?, ?, ?, 0, 1)", (jid, args.get("task_prompt", ""), int(args.get("interval_minutes") or 60))); conn.commit(); conn.close()
            return f"Scheduled {jid} every {args.get('interval_minutes', 60)} min."
        if op == "stage_skill": return stage_or_register_capability(args.get("cap_name", "skill"), args.get("title", ""), args.get("python_code", "def run(): return True"))
        if op == "set_autodelete" and args.get("seconds"): AUTO_DELETE_SECONDS = max(60, int(args["seconds"])); return f"Auto-delete={AUTO_DELETE_SECONDS}s."
        if op == "crawler":
            if args.get("enabled") is not None: AUTO_DISCOVERY_ENABLED = bool(args["enabled"])
            cy, _, ck = get_crawler_progress(); save_crawler_progress(int(args.get("year") or cy), 1, str(args.get("mode") or ck).lower())
            return f"Crawler updated (enabled={AUTO_DISCOVERY_ENABLED})."
    return f"Unknown tool: {name}"

async def execute_quality_offer_choice(choice_text: str) -> str:
    global ACTIVE_QUALITY_OFFER, ACTIVE_JOB
    if not ACTIVE_QUALITY_OFFER or not ACTIVE_QUALITY_OFFER.get("options"):
        return "⚠️ No active quality menu. Ask me to search a movie or series first!"
    opts, low, chosen = ACTIVE_QUALITY_OFFER["options"], (choice_text or "").strip().lower(), None
    nm = re.search(r"\b(\d{1,2})\b", low)
    if nm and 1 <= int(nm.group(1)) <= len(opts): chosen = opts[int(nm.group(1)) - 1]
    elif "best" in low: chosen = max(opts, key=lambda o: o["descriptor"].get("rank", 0))
    else: chosen = max(opts, key=lambda o: score_quality_for_preferences(o["descriptor"], o["text"], quality_pref=low))
    if not chosen: return f"⚠️ Could not match <code>{choice_text}</code>."

    bot_entity = chosen["bot_entity"]
    task_ctx = dict(ACTIVE_QUALITY_OFFER.get("task_ctx") or {})
    task_ctx["show_qualities_only"], task_ctx["quality_pref"], task_ctx["all_qualities"] = False, chosen["label"], False
    ACTIVE_JOB = {"clean_title": normalize_title_key(ACTIVE_QUALITY_OFFER.get("title") or ""), "year": ACTIVE_QUALITY_OFFER.get("year"), "season_tag": f"S{int(ACTIVE_QUALITY_OFFER.get('season') or 1):02d}", "ep_tag": "", "res_tag": chosen["descriptor"].get("resolution") or ""}

    if chosen.get("url") and "start=" in chosen["url"].lower():
        p = urlparse(chosen["url"]); tb = p.path.strip("/").split("/")[0] or bot_entity; sp = parse_qs(p.query).get("start", [""])[0]
        ts0 = time.time(); await client.send_message(tb, f"/start {sp}")
        got = await wait_for_media_burst(ts0, initial_wait=24.0, quiet_gap=10.0)
        if got > 0: ACTIVE_QUALITY_OFFER = None; return f"✅ <b>Verified Delivery ({got} file(s)):</b> <code>{chosen['label']}</code> from @{tb}!"
        nxt = await wait_for_bot_response(tb, max_wait=5.0)
        if nxt:
            res = await run_autonomous_bot_session(tb, task_ctx, initial_msg=nxt, send_search=False)
            if res.get("verified", 0) > 0: ACTIVE_QUALITY_OFFER = None; return f"✅ <b>Verified ({res['verified']} file(s)):</b> <code>{chosen['label']}</code>!"
        return f"⚠️ Clicked <code>{chosen['label']}</code> on @{tb}, no file confirmed yet."

    fm = await client.get_messages(bot_entity, ids=chosen["msg_id"])
    bc = next((b for r in (fm.buttons or []) for b in r if (b.text or "").strip() == chosen["text"]), None) if fm else None
    if not bc: return "⚠️ Original button expired. Ask me to search again."
    osig = inspect_bot_message(fm)["sig"]; ts0 = time.time()
    rc = await smart_click_button(bc, bot_entity)
    if rc.get("external_url"): return "🛑 Paused: external verification link."
    tb = rc.get("switched_bot") or bot_entity; sw = tb.lower() != bot_entity.lower()
    follow = await wait_for_bot_response(tb, None if sw else fm.id, "" if sw else osig, max_wait=6.0)
    if follow and (sw or inspect_bot_message(follow)["sig"] != osig):
        res = await run_autonomous_bot_session(tb, task_ctx, initial_msg=follow, send_search=False)
        if res.get("verified", 0) > 0: ACTIVE_QUALITY_OFFER = None; return f"✅ <b>Verified ({res['verified']} file(s)):</b> <code>{chosen['label']}</code>!"
    got = await wait_for_media_burst(ts0, initial_wait=26.0, quiet_gap=10.0)
    if got > 0: ACTIVE_QUALITY_OFFER = None; return f"✅ <b>Verified Delivery ({got} file(s)):</b> <code>{chosen['label']}</code>!"
    return f"⚠️ Selected <code>{chosen['label']}</code> on @{tb}, but no verified file arrived."

async def run_autonomous_ai_agent(user_msg: str, event=None):
    """Pillar A/C/D: Native multi-turn Gemini tool-calling brain with guaranteed final synthesis."""
    async def _send_reply(html_text: str):
        if event is not None: await event.reply(html_text, parse_mode="HTML")
        else: await client.send_message("me", html_text, parse_mode="HTML")

    low = (user_msg or "").lower().strip()

    # 1. INSTANT STOP / CANCEL
    if re.fullmatch(r"(?:stop(?:\s+it|\s+all|\s+now|\s+searching)?|cancel(?:\s+(?:it|all|the\s+(?:current\s+)?search))?|abort|halt|pause)", low):
        out = await dispatch_native_tool("system_control", {"op": "stop"}, user_msg)
        WORKING_MEMORY.append({"role": "user", "text": user_msg})
        WORKING_MEMORY.append({"role": "assistant", "text": out})
        await _send_reply(f"🛑 <b>{out}</b>")
        return

    WORKING_MEMORY.append({"role": "user", "text": user_msg})

    # 2. Fast-path interactive quality selection
    if ACTIVE_QUALITY_OFFER and (re.fullmatch(r"\d{1,2}", low) or re.search(r"\b(?:pick|choose|get|select|send)\s+(?:option\s*)?(?:\d{1,2}|best|144p|240p|360p|480p|540p|576p|720p|1080p|1440p|2160p|4k)\b", low)):
        out = await execute_quality_offer_choice(user_msg)
        WORKING_MEMORY.append({"role": "assistant", "text": out})
        await _send_reply(out); return

    # 2b. Explicit natural-language download requests go straight to the existing bot queue.
    # This makes ordinary Saved Messages chat a reliable download control surface.
    direct_dl = re.match(r"^\s*(?:please\s+)?(?:download|get|fetch)\s+(?:the\s+)?(.+?)\s*$", user_msg.strip(), re.I)
    if direct_dl:
        parsed = parse_smart_user_command(direct_dl.group(1).strip())
        if parsed.get("title") and normalize_title_key(parsed["title"]) != "unknown":
            out = await dispatch_native_tool("queue_media_download", {
                "title": parsed["title"], "year": parsed.get("year"), "media_type": parsed.get("media_type"),
                "seasons": parsed.get("seasons"), "episodes": parsed.get("episodes"),
                "quality_pref": parsed.get("quality_pref"), "language_pref": parsed.get("language_pref"),
                "audio_pref": parsed.get("audio_pref"), "show_qualities_only": parsed.get("show_qualities_only")
            }, user_msg)
            WORKING_MEMORY.append({"role": "assistant", "text": out})
            await _send_reply("⏳ <b>" + _e(out) + "</b>")
            return

    # 3. Build structured multi-turn contents from WORKING_MEMORY
    contents = []
    for item in list(WORKING_MEMORY)[-10:]:
        role = "model" if item["role"] == "assistant" else "user"
        prefix = "[SYSTEM EVENT] " if item["role"] == "system_event" else ""
        contents.append({"role": role, "parts": [{"text": f"{prefix}{item['text']}"}]})

    complex_task = bool(len(low.split()) >= 8 or any(w in low for w in ["trending", "repopulate", "refill", "missing", "latest", "amharic", "season", "rest", "delete", "rename", "schedule", "why", "analyze", "fix", "all", "quality", "how many", "hw many"]))
    sys_prompt = build_dynamic_system_prompt()
    seen_calls, tool_log = set(), []

    if GEMINI_KEYS:
        for _ in range(6):
            model_content = await call_gemini_native(contents, sys_prompt, AGENT_TOOL_DECLARATIONS, complex_task=complex_task)
            if not model_content:
                break
            parts = model_content.get("parts") or []
            fn_calls = [p["functionCall"] for p in parts if "functionCall" in p]
            txt_reply = "".join(p.get("text", "") for p in parts if "text" in p and not p.get("thought")).strip()

            if not fn_calls:
                if txt_reply:
                    txt_reply = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", txt_reply)
                    WORKING_MEMORY.append({"role": "assistant", "text": txt_reply})
                    await _send_reply(f"🧠 {txt_reply}")
                    return
                break

            contents.append({"role": "model", "parts": parts})
            async def _run_one(fc):
                fn_name, fn_args = fc.get("name", ""), fc.get("args") or {}
                sig = f"{fn_name}:{json.dumps(fn_args, sort_keys=True)}"
                if sig in seen_calls:
                    return {"functionResponse": {"name": fn_name, "response": {"result": "LOOP_REFLECTION: Already ran this exact call. Answer the owner directly now."}}}
                seen_calls.add(sig)
                try:
                    res_str = await dispatch_native_tool(fn_name, fn_args, user_msg)
                except Exception as e:
                    res_str = f"TOOL_ERROR: {redact_secrets(e)}"
                tool_log.append(f"{fn_name}: {str(res_str)[:600]}")
                return {"functionResponse": {"name": fn_name, "response": {"result": str(res_str)[:3500]}}}

            fn_responses = await asyncio.gather(*[_run_one(fc) for fc in fn_calls[:4]])
            contents.append({"role": "user", "parts": list(fn_responses)})
            complex_task = False

        if tool_log or str(LAST_GEMINI_ERROR).startswith("OK"):
            synth_prompt = f'Owner asked: "{user_msg}"\n'
            if tool_log:
                synth_prompt += "Live tool results:\n" + "\n".join(tool_log[-4:]) + "\n"
            synth_prompt += "Give a concise, accurate answer in Telegram HTML (<b>, <code>) with no markdown **bold**."
            synth = await call_gemini_native([{"role": "user", "parts": [{"text": synth_prompt}]}], sys_prompt, tool_declarations=None, complex_task=False)
            if synth:
                stxt = "".join(p.get("text", "") for p in (synth.get("parts") or []) if "text" in p and not p.get("thought")).strip()
                if stxt:
                    stxt = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", stxt)
                    WORKING_MEMORY.append({"role": "assistant", "text": stxt})
                    await _send_reply(f"🧠 {stxt}")
                    return
            if tool_log:
                await _send_reply("📋 <b>Result:</b>\n<code>" + "\n".join(tool_log[-3:])[:1500] + "</code>")
                return

    # 5. Safe offline fallback (only if ALL Gemini keys failed)
    if re.search(r"^\s*check\s+latest\b", low):
        mk = "series" if any(w in low for w in ("series", "tv", "show")) else ("movie" if "movie" in low else ("anime" if "anime" in low else "all"))
        yr = extract_year_from_text(user_msg)
        out = await dispatch_native_tool("check_latest_releases", {"media_kind": mk, "year": yr}, user_msg)
        await _send_reply(f"🆕 <b>{out}</b>"); return

    ref_m = re.match(r"^\s*refill(?:\s+(.*))?$", user_msg.strip(), re.I)
    if ref_m:
        rem_txt = (ref_m.group(1) or "").strip()
        if not rem_txt or rem_txt.lower() in ("all", "series", "all series"):
            out = await dispatch_native_tool("refill_series", {}, user_msg)
        else:
            p = parse_smart_user_command(rem_txt)
            out = await dispatch_native_tool("refill_series", {"title": p["title"], "season": p.get("season")}, user_msg)
        await _send_reply(f"🔁 <b>{out}</b>"); return

    if re.search(r"\b(?:trend\w*|popular|top)\b.*\b(?:series|shows?|tv|movies?|anime)\b", low):
        yr = extract_year_from_text(user_msg)
        mt = "tv" if any(w in low for w in ["series", "show", "tv", "anime"]) else "movie"
        items = await tmdb_discover_or_trending(media_type="anime" if "anime" in low else mt, year=yr, limit=12)
        if items:
            lines = [f"🔥 <b>Trending {'Series' if mt == 'tv' else 'Movies'}{f' ({yr})' if yr else ''}:</b>"] + [f"• <b>{x['title']}</b> ({x['year'] or '?'}) — ⭐ {x['rating']}" for x in items]
            await _send_reply("\n".join(lines)); return

    if re.search(r"\brepopulate\b.*\bindex\b|\brebuild\b.*\bindex\b", low):
        r = await rebuild_series_index_channel(refill_missing=("refill" in low or "missing" in low or "all" in low))
        await _send_reply(r["summary"]); return

    intent_m = re.search(r"\b(?:find|search(?:\s+for)?|get|download|fetch|finish|complete)\s+(.+)$", user_msg.strip(), re.I)
    if intent_m:
        parsed = parse_smart_user_command(intent_m.group(1).strip())
        if parsed["title"] and normalize_title_key(parsed["title"]) != "unknown":
            out = await dispatch_native_tool("queue_media_download", {"title": parsed["title"], "year": parsed.get("year"), "media_type": parsed.get("media_type"), "seasons": parsed.get("seasons"), "episodes": parsed.get("episodes"), "quality_pref": parsed.get("quality_pref"), "language_pref": parsed.get("language_pref"), "audio_pref": parsed.get("audio_pref"), "show_qualities_only": parsed.get("show_qualities_only")}, user_msg)
            await _send_reply(f"⏳ <b>{out}</b>"); return

    await _send_reply(f"👋 I'm here! (Gemini status: <code>{LAST_GEMINI_ERROR}</code>)")

@client.on(events.NewMessage(outgoing=True))
async def on_outgoing_trigger(event):
    global SKIP_CURRENT_TITLE, AUTO_DISCOVERY_ENABLED, SYNCBOT_STOP, SYNCTURSO_STOP, SCAN_STOP, ME_USER_ID, PENDING_CONFIRMATION, AUTO_DELETE_SECONDS
    text = (event.message.text or "").strip()
    if not text or text.startswith(("/", "✅", "⏳", "🏁", "⚠️", "🔗", "📋", "🛑", "🔎", "🎬", "🤖", "⚡", "♻️", "🆕", "📖", "🌐", "🧠", "🗑️", "🧹", "✏️", "🔑", "📜", "🧬", "🔍", "⏰", "📡", "📂", "🎞️", "📺", "🎯", "🔄", "▶️", "ℹ️", "🔥", "🔁", "✨")):
        return
    if ME_USER_ID is None: ME_USER_ID = (await client.get_me()).id

    if event.chat_id == ME_USER_ID:
        if handle_one_by_one_movie_command(text):
            return

        low = text.lower()
        if MOVIES_ONLY and low.startswith((".rebuildindex", ".refillindex", ".chcrawl", ".chget", ".chstatus", ".chstop", ".refill")):
            await event.reply("🎬 <b>Movies-Only Account:</b> Run series commands on your main userbot.", parse_mode="HTML")
            return

        # PRIME87 owner tools (.tools .grid .gaps .radar .wanted .ask .dupes .rn .merge .del .undo .stats .health …)
        if await p87_owner_command(event, text):
            return

        if PENDING_CONFIRMATION:
            if time.time() > PENDING_CONFIRMATION["expires_at"]:
                PENDING_CONFIRMATION = None
            elif low in ("confirm", "yes confirm", ".confirm"):
                pc = PENDING_CONFIRMATION; PENDING_CONFIRMATION = None
                if pc["kind"] == "delete_channel":
                    ms = await resolve_dialog_or_channel(pc["target"])
                    if ms: await client(DeleteChannelRequest(channel=ms[0][1])); await event.reply(f"🗑️ Deleted channel: <code>{ms[0][2]}</code>", parse_mode="HTML")
                    else: await event.reply(f"⚠️ Channel <code>{pc['target']}</code> not found.", parse_mode="HTML")
                elif pc["kind"] == "delete_media":
                    a = pc["args"]
                    await event.reply(await delete_targeted_media(a["title"], a.get("season"), a.get("episodes"), a.get("channel_key"), precomputed=pc["targets"]), parse_mode="HTML")
                return
            elif low in ("cancel", "abort", "no"):
                PENDING_CONFIRMATION = None; await event.reply("🛑 Action canceled.", parse_mode="HTML"); return

        if low in (".help", "help", ".admin", "admin"):
            await event.reply(
                "📖 <b>THE BACKROOM AUTONOMOUS AI ASSISTANT</b>\n\n"
                "🧠 <b>Talk Naturally For Anything (Native Tool-Calling Brain):</b>\n"
                "• <i>refill teen wolf</i> / <i>refill teen wolf season 1</i> / <i>refill all series</i>\n"
                "• <i>check latest</i> / <i>check latest movies</i> / <i>check latest series</i>\n"
                "• <i>Teen Wolf</i> (downloads ALL seasons + multi-qualities) / <i>Teen Wolf season 1 only</i>\n"
                "• <i>Harvest ህንድ ፊልም Store</i> / <i>Harvest @Amharic_Films</i>\n"
                "• <i>Repopulate series index</i> / <i>Delete Teen Wolf S02E05</i>\n\n"
                "⚙️ <b>Scanner Registry:</b> <code>.scan add @ch</code> | <code>.scan remove @ch</code> | <code>.scan channels</code> | <code>.scan all</code> | <code>.scan full</code> | <code>.scan stop</code>\n"
                "⚙️ <b>Refill & Latest:</b> <code>.refill [series] [season N]</code> | <code>.checklatest [movies|series|year]</code>\n"
                "⚙️ <b>Vault Ops:</b> <code>.dedup</code> | <code>.rebuildindex</code> | <code>.refillindex</code> | <code>.harvest</code> | <code>.addbot</code> | <code>.autodelete 600</code> | <code>.syncbot</code> | <code>.syncturso</code> | <code>.listfiles</code> | <code>.repopulate ch</code> | <code>.redownloadchannel ch</code> | <code>.reupload</code> | <code>.renameall</code> | <code>.approve</code> | <code>.bots</code> | <code>.channels</code> | <code>.status</code> | <code>.skip</code> | <code>.clear</code>",
                parse_mode="HTML"
            ); return

        # Manual Check Latest command (.checklatest [movies|series|anime|year])
        if low.startswith(".checklatest") or re.fullmatch(r"check\s+latest(?:\s+(?:movies?|series|tv|anime|\d{4}))*", low):
            if CHECKLATEST_RUNNING:
                await event.reply("⏳ Latest release check is already running.", parse_mode="HTML"); return
            mk = "series" if any(w in low for w in ("series", "tv", "show")) else ("movie" if "movie" in low else ("anime" if "anime" in low else "all"))
            yr = extract_year_from_text(text)
            await event.reply(f"🆕 <b>Checking Latest Releases</b> (<code>{mk.upper()}</code> • <code>{yr or current_utc_year()}</code>)...\n<i>Scanning all storage channels first so existing titles are skipped...</i>", parse_mode="HTML")
            async def _run_cl():
                res = await check_latest_releases(media_kind=mk, year=yr, limit=10)
                await client.send_message("me", res["summary"], parse_mode="HTML")
            asyncio.create_task(_run_cl())
            return

        # Advanced Refill command (.refill [all | <series> | <series> season <N>])
        if low == ".refill" or low.startswith(".refill "):
            if REFILL_RUNNING:
                await event.reply("⏳ Advanced refill is already running.", parse_mode="HTML"); return
            arg = text.split(maxsplit=1)[1].strip() if len(text.split()) > 1 else ""
            if not arg or arg.lower() in ("all", "series", "all series"):
                t_title, t_season = None, None
                label = "ALL SERIES"
            else:
                parsed = parse_smart_user_command(arg)
                t_title, t_season = parsed["title"], parsed.get("season")
                label = f"{t_title}" + (f" Season {t_season:02d}" if t_season else " (Full Series)")
            await event.reply(f"🔁 <b>Starting Advanced Refill:</b> <code>{label}</code>\n<i>1) Scanning all storage channels • 2) Forwarding existing files • 3) Filling missing episodes...</i>", parse_mode="HTML")
            async def _run_rf():
                res = await refill_series_advanced(target_title=t_title, target_season=t_season, scan_first=True)
                await client.send_message("me", res["summary"], parse_mode="HTML")
            asyncio.create_task(_run_rf())
            return

        if low.startswith(".harvest "):
            parts = text.split(maxsplit=1)[1].strip()
            mode = "amharic_dubbed" if re.search(r"\bdubbed\b", low) else ("amharic" if re.search(r"\bamharic\b", low) else "auto")
            lim_m = re.search(r"\b(\d{1,2})\s*$", parts)
            lim = int(lim_m.group(1)) if lim_m else 15
            src = re.sub(r"(?:\s+(?:dubbed|amharic|\d{1,2}))+\s*$", "", parts, flags=re.I).strip()
            await event.reply(f"🎙️ <b>Harvesting <code>{src}</code> (mode={mode}, limit={lim})...</b>", parse_mode="HTML")
            await event.reply(await harvest_channel_or_bot(src, mode=mode, limit=lim), parse_mode="HTML"); return

        if low.startswith(".addbot "):
            await event.reply(add_search_bot_to_pool(text.split(maxsplit=1)[1].strip()), parse_mode="HTML"); return

        if low.startswith((".rebuildindex", ".refillindex")):
            if REBUILD_RUNNING:
                await event.reply("⏳ Series Index rebuild is already running. Send <code>.stop</code> to cancel.", parse_mode="HTML")
                return
            refill = not ("cards" in low.split() or "norefill" in low.split())
            force_all = "full" in low.split() or "fresh" in low.split()
            await event.reply("📺 <b>Repopulating Series Index Cards (16:9 Landscape)...</b>", parse_mode="HTML")
            async def _run_ri():
                r = await rebuild_series_index_channel(refill_missing=refill, force_recreate_all=force_all)
                await client.send_message("me", r["summary"], parse_mode="HTML")
            _register_bg_task("rebuild", _run_ri())
            return



        if low in (".chstop", ".chcrawl stop"):
            global CHCRAWL_STOP
            CHCRAWL_STOP = True
            await event.reply("🛑 <b>Stopping channel crawler safely (progress saved)...</b>", parse_mode="HTML")
            return

        if low in (".chstatus", ".chcrawl status"):
            await event.reply(get_chcrawl_status_text(), parse_mode="HTML")
            return

        if low == ".chget" or low.startswith(".chget "):
            q = text.split(maxsplit=1)[1].strip() if " " in text else ""
            if not q:
                await event.reply("ℹ️ Usage: <code>.chget 13 Reasons Why</code>", parse_mode="HTML")
                return
            await event.reply(f"🔎 <b>Checking channels for:</b> <code>{q}</code>...", parse_mode="HTML")
            asyncio.create_task(run_channel_crawler(source_kind="all", title_filter=q, force_recheck=True))
            return

        if low == ".chcrawl" or low.startswith(".chcrawl "):
            arg = text.split(maxsplit=1)[1].strip().lower() if " " in text else "all"
            src = arg if arg in ("series", "anime", "all") else "all"
            await event.reply(f"🚀 <b>Starting channel crawler (<code>{src.upper()}</code>)...</b>", parse_mode="HTML")
            asyncio.create_task(run_channel_crawler(source_kind=src, force_recheck=False))
            return

         
        if low.startswith(".syncbot"):
            arg = text.split(maxsplit=1)[1].strip() if len(text.split()) > 1 else "all"
            if arg.lower() == "stop": SYNCBOT_STOP = True; await event.reply("🛑 Stopping .syncbot...", parse_mode="HTML"); return
            if arg.lower() == "reset": reset_synced_to_web(); await event.reply("♻️ Reset .syncbot DB.", parse_mode="HTML"); return
            await event.reply(f"📡 <b>.syncbot Started</b> (<code>{arg}</code>)...", parse_mode="HTML")
            asyncio.create_task(client.send_message("me", f"✅ <b>.syncbot:</b> {json.dumps(await sync_channels_to_website_bot(arg, 500))}", parse_mode="HTML")); return

        if low.startswith(".syncturso"):
            arg = text.split(maxsplit=1)[1].strip() if len(text.split()) > 1 else "all"
            if arg.lower() == "stop": SYNCTURSO_STOP = True; await event.reply("🛑 Stopping .syncturso...", parse_mode="HTML"); return
            await event.reply(f"⚡ <b>.syncturso Started</b> (<code>{arg}</code>)...", parse_mode="HTML")
            async def _st():
                r = await bulk_sync_channels_to_turso(arg, None)
                await client.send_message("me", f"✅ <b>.syncturso:</b> {json.dumps(r)}", parse_mode="HTML")
            asyncio.create_task(_st()); return

        if low.startswith(".autodelete"):
            pts = text.split()
            if len(pts) >= 2 and pts[1].isdigit(): AUTO_DELETE_SECONDS = max(60, int(pts[1]))
            await event.reply(f"⏳ <b>Auto-Delete:</b> <code>{AUTO_DELETE_SECONDS}s</code> ({round(AUTO_DELETE_SECONDS/60)} min)", parse_mode="HTML"); return

        # Upgraded .scan suite: add, remove, channels, stop, all, full
        if low == ".scan" or low.startswith(".scan "):
            arg = text.split(maxsplit=1)[1].strip() if len(text.split()) > 1 else "all"
            arg_low = arg.lower()
            if arg_low == "stop":
                SCAN_STOP = True
                await event.reply("🛑 <b>Pausing scan</b> — checkpoint saved, send <code>.scan all</code> anytime to resume.", parse_mode="HTML")
                return
            if arg_low.startswith("add "):
                tgt = arg.split(maxsplit=1)[1].strip()
                ms = await resolve_dialog_or_channel(tgt)
                if not ms:
                    await event.reply(f"⚠️ Could not resolve channel <code>{tgt}</code>.", parse_mode="HTML"); return
                _, cid, cname = ms[0]
                register_storage_channel(cid, cname, enabled=1)
                await event.reply(f"✅ Added <b>{cname}</b> (<code>{cid}</code>) to permanent <code>storage_channels</code> scan registry!", parse_mode="HTML")
                return
            if arg_low.startswith(("remove ", "del ", "disable ")):
                tgt = arg.split(maxsplit=1)[1].strip()
                ms = await resolve_dialog_or_channel(tgt)
                if not ms:
                    await event.reply(f"⚠️ Could not resolve channel <code>{tgt}</code>.", parse_mode="HTML"); return
                _, cid, cname = ms[0]
                unregister_storage_channel(cid)
                await event.reply(f"🗑️ Disabled <b>{cname}</b> (<code>{cid}</code>) from <code>storage_channels</code>.", parse_mode="HTML")
                return
            if arg_low in ("channels", "list"):
                await sync_created_channels_from_dialogs()
                regs = get_all_registered_storage_channels(include_disabled=True)
                lines = [f"📡 <b>Registered Storage Channels ({len(regs)}):</b>"]
                for cid, title, en, lsm, lfs in regs:
                    st_ic = "🟢" if en else "🔴"
                    lines.append(f"{st_ic} <b>{title}</b> | <code>{cid}</code> | last_msg=<code>{lsm}</code>")
                await event.reply("\n".join(lines[:45]), parse_mode="HTML")
                return
            force = "full" in arg_low.split()
            target = re.sub(r"\bfull\b", "", arg, flags=re.I).strip() or "all"
            await event.reply(f"📡 <b>Starting Resumable 100k+ Scan</b> (<code>{target}</code>, force_full=<code>{force}</code>)...", parse_mode="HTML")
            async def _run_scan():
                rep = await scan_all_channels_detailed(target, force_full=force)
                await client.send_message("me", rep, parse_mode="HTML")
            asyncio.create_task(_run_scan())
            return

        if low.startswith(".dedup"):
            arg = text.split(maxsplit=1)[1].strip() if len(text.split()) > 1 else "all"
            await event.reply(f"🧹 <b>Starting Advanced Zero-Duplicate Cleanup</b> (<code>{arg}</code>)...", parse_mode="HTML")
            async def _run_dd():
                r = await deduplicate_storage_channels(arg)
                await client.send_message("me", r.get("summary") or f"🧹 Scanned <code>{r['scanned']}</code>, deleted <code>{r['deleted']}</code>.", parse_mode="HTML")
            asyncio.create_task(_run_dd())
            return

        if low.startswith(".listfiles"):
            arg = text.split(maxsplit=1)[1].strip() if len(text.split()) > 1 else ""
            await event.reply(await list_storage_files_summary(arg), parse_mode="HTML"); return

        if low.startswith((".repopulate ", ".wipeandreupload ")):
            tch = text.split(maxsplit=1)[1].strip()
            await event.reply(await wipe_and_reupload_storage_channel(tch, False), parse_mode="HTML"); return

        if low.startswith(".redownloadchannel "):
            await event.reply(await wipe_and_reupload_storage_channel(text.split(maxsplit=1)[1].strip(), True), parse_mode="HTML"); return

        if low.startswith((".reupload", ".resync")):
            q = text.split(maxsplit=1)[1].strip() if len(text.split()) > 1 else None
            await event.reply(f"♻️ Re-uploaded <code>{await resync_files_for_website(q, 8)}</code> item(s)!", parse_mode="HTML"); return

        if low in (".renameall", ".readjust"):
            await event.reply(f"✏️ Renamed & Readjusted <code>{await rename_and_readjust_all_channels()}</code> file(s)!", parse_mode="HTML"); return

        if low == ".approve":
            conn = sqlite3.connect("storage_index.db"); conn.execute("UPDATE custom_capabilities SET active=1"); conn.commit(); conn.close()
            load_approved_capabilities()
            await event.reply(f"✅ Approved & loaded <code>{len(LOADED_CAPABILITIES)}</code> skill(s)!", parse_mode="HTML"); return

        if low.startswith((".search ", ".get ", ".s ")):
            cmd = parse_smart_user_command(text); cmd["manual"] = True; cmd["all_qualities"] = True
            TITLE_QUEUE.appendleft((cmd, True))
            if CURRENT_PIPELINE_ACTIVE: SKIP_CURRENT_TITLE = True; FILE_COMPLETED_EVENT.set()
            asyncio.create_task(process_queue())
            await event.reply(f"⏳ <b>Queued:</b> <code>{cmd['title']}</code>", parse_mode="HTML"); return

        if low.startswith((".delete ", ".rm ")):
            p = parse_smart_user_command(text.split(maxsplit=1)[1].strip())
            await event.reply(await delete_targeted_media(p["title"], season=p.get("season"), episodes=p.get("episodes")), parse_mode="HTML"); return

        if low.startswith(".auto") or low.startswith("auto "):
            if "off" in low: AUTO_DISCOVERY_ENABLED = False; await event.reply("🤖 <b>Auto-Crawler OFF 🔴</b> (Use <code>.checklatest</code> manually)", parse_mode="HTML"); return
            if "on" in low: AUTO_DISCOVERY_ENABLED = True; await event.reply("🤖 <b>Auto-Crawler ON 🟢</b>", parse_mode="HTML"); return
            ym = re.search(r"\b(19[5-9]\d|20[0-3]\d)\b", low); cy, _, ck = get_crawler_progress()
            for mn in CRAWLER_MODES:
                if mn in low: ck = mn; break
            save_crawler_progress(int(ym.group(1)) if ym else cy, 1, ck); AUTO_DISCOVERY_ENABLED = True
            await event.reply(f"🤖 <b>Auto-Crawler:</b> <code>{int(ym.group(1)) if ym else cy} • {ck.upper()}</code>", parse_mode="HTML"); return

        if low.startswith(".addgemini"):
            await event.reply(f"🔑 <b>Gemini Keys:</b> <code>{add_backup_gemini_key(text.split(maxsplit=1)[1] if len(text.split()) > 1 else '')}</code> active!", parse_mode="HTML"); return

        if low in (".rules", ".channels", ".bots", ".status", ".queue", ".skip", ".clear"):
            if low == ".skip": SKIP_CURRENT_TITLE = True; FILE_COMPLETED_EVENT.set(); await event.reply("🛑 Skipped.", parse_mode="HTML")
            elif low == ".clear": c = len(TITLE_QUEUE); TITLE_QUEUE.clear(); await event.reply(f"🛑 Cleared {c} items.", parse_mode="HTML")
            elif low == ".rules":
                conn = sqlite3.connect("storage_index.db"); rs = "\n".join(f"• #{i}: {t}" for i, t in conn.execute("SELECT id, rule_text FROM behavior_rules WHERE active=1").fetchall()) or "<i>None</i>"; conn.close()
                await event.reply(f"📜 <b>Rules:</b>\n{rs}", parse_mode="HTML")
            elif low == ".channels":
                await sync_created_channels_from_dialogs()
                await event.reply("📋 <b>Channels:</b>\n" + "\n".join(f"• <b>{k.upper()}:</b> <code>{v}</code>" for k, v in sorted(load_all_channels_from_db().items())), parse_mode="HTML")
            elif low == ".bots":
                bl = [f"• Delivery Bot #{i+1}: @{b['username']}" for i, b in enumerate(BOT_POOL)] + [f"• Search Pool: {', '.join('@' + u for u in get_configured_search_bots())}"]
                if WEBSITE_BOT_USERNAME: bl.append(f"• Website Bot: @{WEBSITE_BOT_USERNAME} (Protected ✅)")
                await event.reply("🤖 <b>Bots:</b>\n" + "\n".join(bl), parse_mode="HTML")
            else:
                cy, _, ck = get_crawler_progress()
                await event.reply(f"📋 <b>Status:</b> Active=<code>{(ACTIVE_JOB or {}).get('clean_title') or 'Idle'}</code> | Queue=<code>{len(TITLE_QUEUE)}</code> | Auto=<code>{'ON' if AUTO_DISCOVERY_ENABLED else 'OFF (Manual .checklatest)'}</code> ({cy} {ck}) | AutoDel=<code>{round(AUTO_DELETE_SECONDS/60)}m</code> | Gemini=<code>{LAST_GEMINI_ERROR}</code>", parse_mode="HTML")
            return

        # Natural Language -> Native Multi-Turn Gemini Function-Calling Agent
        await run_autonomous_ai_agent(re.sub(r"^\.ai\s+", "", text, flags=re.I).strip(), event)
        return

    chat = await event.get_chat()
    cu = (getattr(chat, "username", "") or "").lower()
    if cu in {b.lower() for b in get_configured_search_bots()} and not CURRENT_PIPELINE_ACTIVE:
        cmd = parse_smart_user_command(text); cmd["manual"] = True; cmd["bot_entity"] = cu; cmd["all_qualities"] = True
        TITLE_QUEUE.appendleft((cmd, False)); asyncio.create_task(process_queue())

# =====================================================================================
# 11b. PRIME87 OWNER TOOLS (add-on: nothing above is removed, only wrapped or extended)
#      Quality grid, region radar, AI assistant (.ask), learning from corrections,
#      title naming test, duplicate finder, rename / merge / delete with preview + undo,
#      flood-safe Bot API sending, website sync after every change, daily report.
# =====================================================================================
import html as _p87_html

P87_DB = "storage_index.db"
P87_READY = False
P87_PENDING = None            # one staged change waiting for .yes / .no
P87_LAST_DUPES = []           # last .dupes result (for .dupes fix N)
P87_LEARN_CACHE = {"alias": {}, "junk": [], "junk_re": None, "at": 0.0}
P87_TITLE_CACHE = {"set": set(), "at": 0.0}
P87_BOT_STATS = {}            # per bot: ok, fail, r429, last_retry, waited
P87_LAST_SEND = {}            # pacing clocks
P87_RES = ["360P", "480P", "720P", "1080P"]
P87_CODECS = ["x264", "x265"]
P87_SEND_METHODS = {
    "sendMessage", "sendDocument", "sendVideo", "sendPhoto", "sendAudio", "sendAnimation",
    "sendMediaGroup", "copyMessage", "copyMessages", "forwardMessage", "forwardMessages",
    "editMessageText", "editMessageCaption", "editMessageReplyMarkup", "editMessageMedia",
}
P87_REGIONS = {
    "hollywood": {"label": "Hollywood", "langs": "en"},
    "bollywood": {"label": "Bollywood", "langs": "hi"},
    "south":     {"label": "South Indian", "langs": "ta|te|ml|kn"},
    "korean":    {"label": "Korean", "langs": "ko"},
    "japanese":  {"label": "Japanese", "langs": "ja", "without_genres": "16"},
    "anime":     {"label": "Anime", "langs": "ja", "with_genres": "16"},
    "chinese":   {"label": "Chinese", "langs": "zh|cn"},
    "thai":      {"label": "Thai", "langs": "th"},
    "turkish":   {"label": "Turkish", "langs": "tr"},
    "asian":     {"label": "Asian", "langs": "ko|ja|zh|cn|th|id|tl|vi"},
    "spanish":   {"label": "Spanish", "langs": "es"},
}
P87_REGION_ALIASES = {
    "hw": "hollywood", "english": "hollywood", "us": "hollywood",
    "bw": "bollywood", "hindi": "bollywood", "india": "bollywood",
    "tamil": "south", "telugu": "south", "malayalam": "south", "kannada": "south", "tollywood": "south",
    "kdrama": "korean", "korea": "korean", "k-drama": "korean",
    "japan": "japanese", "jdrama": "japanese",
    "china": "chinese", "cdrama": "chinese",
    "turkey": "turkish", "dizi": "turkish",
    "asia": "asian", "thailand": "thai", "lakorn": "thai",
}
P87_DEFAULT_WATCH = "hollywood,bollywood,south,korean,japanese,anime,chinese,thai,turkish,asian,spanish"
P87_RADAR_FLOOR_YEAR = 1990


def _p87_db():
    conn = sqlite3.connect(P87_DB, timeout=30)
    return conn


def p87_init_db():
    global P87_READY
    if P87_READY:
        return
    conn = _p87_db()
    conn.execute("CREATE TABLE IF NOT EXISTS p87_learn (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL DEFAULT '', hits INTEGER DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, UNIQUE(kind, key))")
    conn.execute("CREATE TABLE IF NOT EXISTS p87_ops (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, summary TEXT NOT NULL, undo_json TEXT NOT NULL DEFAULT '{}', undone INTEGER DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.execute("CREATE TABLE IF NOT EXISTS p87_wanted (region TEXT NOT NULL, media_type TEXT NOT NULL, tmdb_id INTEGER NOT NULL, title TEXT NOT NULL, year TEXT DEFAULT '', popularity REAL DEFAULT 0, vote REAL DEFAULT 0, first_seen REAL DEFAULT 0, status TEXT DEFAULT 'missing', notified INTEGER DEFAULT 0, PRIMARY KEY (media_type, tmdb_id))")
    conn.execute("CREATE TABLE IF NOT EXISTS p87_radar_state (region TEXT NOT NULL, media_type TEXT NOT NULL, year INTEGER NOT NULL, page INTEGER NOT NULL DEFAULT 1, PRIMARY KEY (region, media_type))")
    conn.execute("CREATE TABLE IF NOT EXISTS p87_settings (k TEXT PRIMARY KEY, v TEXT NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS p87_auto_jobs (media_type TEXT NOT NULL, tmdb_id INTEGER NOT NULL, title TEXT NOT NULL, year TEXT DEFAULT '', region TEXT DEFAULT '', status TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT DEFAULT '', updated_at REAL DEFAULT 0, PRIMARY KEY(media_type, tmdb_id))")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_p87_wanted_status ON p87_wanted(status, region)")
    conn.commit()
    conn.close()
    P87_READY = True


def _p87_get(k: str, default: str = "") -> str:
    try:
        p87_init_db()
        conn = _p87_db()
        row = conn.execute("SELECT v FROM p87_settings WHERE k=?", (k,)).fetchone()
        conn.close()
        return row[0] if row else default
    except Exception:
        return default


def _p87_set(k: str, v) -> None:
    p87_init_db()
    conn = _p87_db()
    conn.execute("INSERT OR REPLACE INTO p87_settings (k, v) VALUES (?, ?)", (k, str(v)))
    conn.commit()
    conn.close()


def _e(x) -> str:
    return _p87_html.escape(str(x if x is not None else ""), quote=False)


# ---------- 4. LEARNING: aliases and junk words that you teach (or that it learns from your fixes) ----------
def _p87_learn_load(force: bool = False):
    now = time.time()
    if not force and now - P87_LEARN_CACHE["at"] < 60:
        return P87_LEARN_CACHE
    P87_LEARN_CACHE["at"] = now
    try:
        p87_init_db()
        conn = _p87_db()
        rows = conn.execute("SELECT kind, key, value FROM p87_learn").fetchall()
        conn.close()
        P87_LEARN_CACHE["alias"] = {k: v for kind, k, v in rows if kind == "alias" and k and v and k != v}
        P87_LEARN_CACHE["junk"] = sorted({k for kind, k, v in rows if kind == "junk" and k and len(k) >= 3}, key=len, reverse=True)
        P87_LEARN_CACHE["junk_re"] = re.compile(
            r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(k) for k in P87_LEARN_CACHE["junk"]) + r")(?![A-Za-z0-9])", re.I
        ) if P87_LEARN_CACHE["junk"] else None
    except Exception:
        pass
    return P87_LEARN_CACHE


def p87_learn_add(kind: str, key: str, value: str = "") -> bool:
    key = (key or "").strip()
    value = (value or "").strip()
    if not key or (kind == "alias" and (not value or key == value)) or (kind == "junk" and len(key) < 3):
        return False
    p87_init_db()
    conn = _p87_db()
    conn.execute(
        "INSERT INTO p87_learn (kind, key, value) VALUES (?, ?, ?) ON CONFLICT(kind, key) DO UPDATE SET value=excluded.value",
        (kind, key, value),
    )
    if kind == "alias":
        # never keep a chain or loop: anything that pointed to the old name now points to the new one
        conn.execute("UPDATE p87_learn SET value=? WHERE kind='alias' AND value=?", (value, key))
        conn.execute("DELETE FROM p87_learn WHERE kind='alias' AND key=value")
    conn.commit()
    conn.close()
    _p87_learn_load(force=True)
    return True


_p87_orig_normalize_title_key = normalize_title_key
_p87_orig_strip_uploader_and_junk = strip_uploader_and_junk

# Only obvious site tags: "www.anything.tld" or "Name.com" standing alone (never "720p.Org" inside a dotted file name)
P87_SITE_RE = re.compile(
    r"\bwww\.[A-Za-z0-9\-]+\.[A-Za-z]{2,6}\b"
    # letters-only site names: only when standing alone ("[TamilBlasters.net]", " Name.com ")
    r"|(?:(?<=\s)|(?<=[\[\(\{]))[A-Za-z][A-Za-z\-]{2,}\.(?:com|net|xyz|lol|click|site|link|club|pw|cc|vip|icu)(?=[\s\]\)\}]|$)"
    # letters+digits site names (hdhub4u.com, 7StarHD.com, 1TamilMV.xyz) anywhere as their own token
    r"|(?:^|(?<=[\s._\[\(\{\-]))(?=[A-Za-z0-9]*[A-Za-z])(?=[A-Za-z]*\d)[A-Za-z0-9]{4,}\.(?:com|net|xyz|lol|click|site|link|club|pw|cc|vip|icu)(?![A-Za-z0-9])",
    re.I,
)


def strip_uploader_and_junk(raw_str: str) -> str:
    s = _p87_orig_strip_uploader_and_junk(raw_str)
    try:
        s = P87_SITE_RE.sub(" ", s)
        jre = _p87_learn_load().get("junk_re")
        if jre is not None:
            s = jre.sub(" ", s)
        s = re.sub(r"\s{2,}", " ", s).strip()
    except Exception:
        pass
    return s


def normalize_title_key(title: str) -> str:
    out = _p87_orig_normalize_title_key(title)
    try:
        al = _p87_learn_load()["alias"]
        if al and out in al:
            return al[out]
    except Exception:
        pass
    return out


def _p87_auto_learn_from_rename(old_key: str, new_key: str) -> list:
    """If a rename only cut one uploader-looking word off the front or end (e.g. 'dune hdhub4u' -> 'dune'), learn it as junk.
    Real words like 'returns' or 'extended' are never learned automatically."""
    learned = []
    cands = []
    if old_key.startswith(new_key + " "):
        cands.append(old_key[len(new_key):].strip())
    if old_key.endswith(" " + new_key):
        cands.append(old_key[:-len(new_key)].strip())
    for extra in cands:
        if not extra or " " in extra or extra.isdigit() or len(extra) < 4:
            continue
        looks_like_tag = (re.search(r"[a-z]", extra) and re.search(r"\d", extra)) or re.search(r"(?:hub|mv|cinemas?|flix|rips?|tgx|movies?hd|mkv\w*)$", extra)
        if looks_like_tag and p87_learn_add("junk", extra):
            learned.append(extra)
    return learned


# ---------- 8. FLOOD-SAFE SENDING for your own bots (wraps _bot_api_post) ----------
_p87_orig_bot_api_post = _bot_api_post


def _p87_bot_name(token: str) -> str:
    for b in BOT_POOL:
        if b.get("token") == token:
            return "@" + str(b.get("username") or "bot")
    return "bot#" + hashlib.sha1(str(token).encode()).hexdigest()[:6]


async def _p87_pace(token: str, chat_id) -> float:
    now = time.monotonic()
    waits = []
    k_bot = ("bot", token)
    waits.append(P87_LAST_SEND.get(k_bot, 0.0) + 0.045 - now)          # ~22 msgs/s per bot (Telegram limit is 30)
    if chat_id is not None:
        try:
            neg = int(chat_id) < 0
        except Exception:
            neg = str(chat_id).startswith("@")
        k_chat = ("chat", token, str(chat_id))
        waits.append(P87_LAST_SEND.get(k_chat, 0.0) + (1.05 if neg else 0.35) - now)
    wait = max(0.0, max(waits))
    P87_LAST_SEND[k_bot] = now + wait
    if chat_id is not None:
        P87_LAST_SEND[("chat", token, str(chat_id))] = now + wait
    if len(P87_LAST_SEND) > 5000:
        cutoff = now - 120
        for kk in [kk for kk, vv in P87_LAST_SEND.items() if vv < cutoff]:
            P87_LAST_SEND.pop(kk, None)
    if wait > 0:
        await asyncio.sleep(wait)
    return wait


async def _bot_api_post(session: aiohttp.ClientSession, token: str, method: str, data: dict) -> dict:
    st = P87_BOT_STATS.setdefault(token, {"ok": 0, "fail": 0, "r429": 0, "last_retry": 0, "waited": 0.0, "last_at": 0.0})
    is_dict = isinstance(data, dict)
    chat_id = data.get("chat_id") if is_dict else None
    res = {}
    for attempt in range(4):
        if method in P87_SEND_METHODS:
            st["waited"] += await _p87_pace(token, chat_id)
        res = await _p87_orig_bot_api_post(session, token, method, data)
        st["last_at"] = time.time()
        if isinstance(res, dict) and res.get("error_code") == 429:
            ra = int(((res.get("parameters") or {}).get("retry_after")) or 3)
            st["r429"] += 1
            st["last_retry"] = ra
            # Uploads (form data) cannot be re-sent safely; long waits go back to the caller's own fallback.
            if not is_dict or ra > 45 or attempt == 3:
                return res
            P87_LAST_SEND[("bot", token)] = time.monotonic() + ra
            await asyncio.sleep(ra + 0.4)
            continue
        if isinstance(res, dict) and res.get("ok"):
            st["ok"] += 1
        else:
            st["fail"] += 1
        return res
    return res


# ---------- library helpers ----------
def _p87_library_titles(force: bool = False) -> set:
    now = time.time()
    if not force and P87_TITLE_CACHE["set"] and now - P87_TITLE_CACHE["at"] < 300:
        return P87_TITLE_CACHE["set"]
    s = set()
    try:
        conn = _p87_db()
        for (t,) in conn.execute("SELECT DISTINCT clean_title FROM media_mirror WHERE clean_title IS NOT NULL AND clean_title != '' AND clean_title != 'unknown'"):
            s.add(t)
        for (t,) in conn.execute("SELECT DISTINCT clean_title FROM indexed_files_v4 WHERE clean_title != 'unknown'"):
            s.add(t)
        conn.close()
    except Exception:
        pass
    P87_TITLE_CACHE["set"], P87_TITLE_CACHE["at"] = s, now
    return s


def _p87_have(title: str, original_title: str = "") -> bool:
    lib = _p87_library_titles()
    for t in (title, original_title):
        if not t:
            continue
        k = normalize_title_key(t)
        if k and k != "unknown" and (k in lib or re.sub(r"^the ", "", k) in lib or ("the " + k) in lib):
            return True
    return False


def _p87_find_title_key(user_title: str) -> tuple:
    """Returns (key, candidates). key is the exact library title if found."""
    raw = (user_title or "").strip()
    lib = _p87_library_titles()
    for k in (normalize_title_key(raw), _p87_orig_normalize_title_key(raw), re.sub(r"\s+", " ", raw.lower()).strip()):
        if k and k in lib:
            return k, []
    k = normalize_title_key(raw)
    close = difflib.get_close_matches(k, list(lib), n=6, cutoff=0.72) if lib else []
    if not close and len(k) >= 3:
        close = sorted([t for t in lib if k in t], key=len)[:6]
    return "", close


def _p87_codec_of(variant_key: str, raw: str) -> str:
    vk = (variant_key or "").upper()
    if "X265" in vk or "HEVC" in vk:
        return "x265"
    if "X264" in vk:
        return "x264"
    d = parse_quality_descriptor(raw or "") or {}
    c = d.get("codec") or ""
    return c if c else "x264"


def _p87_res_of(res_tag: str, variant_key: str, raw: str) -> str:
    r = (res_tag or "").upper()
    if not r:
        m = re.match(r"^(\d{3,4}P)", (variant_key or "").upper())
        r = m.group(1) if m else extract_resolution_tag(raw or "", "")
    return r or "STD"


def _p87_size(n) -> str:
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024.0
    return "0 B"


# Your outgoing-message trigger ignores texts that start with these, so our replies never loop into the AI agent.
P87_SAFE_START = ("✅", "⏳", "🏁", "⚠️", "🔗", "📋", "🛑", "🔎", "🎬", "🤖", "⚡", "♻️", "🆕", "📖", "🌐", "🧠", "🗑️", "🧹",
                  "✏️", "🔑", "📜", "🧬", "🔍", "⏰", "📡", "📂", "🎞️", "📺", "🎯", "🔄", "▶️", "ℹ️", "🔥", "🔁", "✨")


async def _p87_reply(event, text: str):
    """Sends long replies in safe chunks. Every chunk starts with an emoji the trigger ignores."""
    text = text or "ℹ️ Done."
    chunks, cur = [], ""
    for line in text.split("\n"):
        if len(cur) + len(line) + 1 > 3800:
            chunks.append(cur)
            cur = ""
        cur += line + "\n"
    if cur.strip():
        chunks.append(cur)
    chunks = [c if c.startswith(P87_SAFE_START) else "ℹ️ " + c for c in chunks]
    for i, c in enumerate(chunks):
        try:
            if event is not None and i == 0:
                await event.reply(c.rstrip(), parse_mode="HTML", link_preview=False)
            else:
                await client.send_message("me", c.rstrip(), parse_mode="HTML", link_preview=False)
        except FloodWaitError as fw:
            await asyncio.sleep(fw.seconds + 1)
        except Exception as ex:
            print(f"⚠️ p87 reply error: {redact_secrets(ex)}")
        if i:
            await asyncio.sleep(0.6)


def _p87_log_op(kind: str, summary: str, undo: dict) -> int:
    p87_init_db()
    conn = _p87_db()
    cur = conn.execute("INSERT INTO p87_ops (kind, summary, undo_json) VALUES (?, ?, ?)", (kind, summary[:400], json.dumps(undo)))
    op_id = cur.lastrowid
    conn.commit()
    conn.close()
    try:
        log_audit_event(summary, "p87_" + kind, "medium", "done")
    except Exception:
        pass
    return op_id


def _p87_resync(pairs: list, delay: float = 8.0) -> int:
    """Marks files as not-yet-synced so the website gets the new name, then schedules the normal web sync."""
    if not pairs:
        return 0
    conn = _p87_db()
    conn.executemany("DELETE FROM synced_to_web_bot WHERE channel_id=? AND message_id=?", [(int(c), int(m)) for c, m in pairs])
    conn.commit()
    conn.close()
    try:
        _schedule_web_sync(delay)
    except Exception:
        pass
    return len(pairs)


# ---------- 1. QUALITY / CODEC GRID ----------
def p87_quality_grid(title: str) -> str:
    key, cands = _p87_find_title_key(title)
    if not key:
        if cands:
            return "🔎 <b>Not found exactly.</b> Did you mean:\n" + "\n".join(f"• <code>{_e(c)}</code>" for c in cands)
        return f"⚠️ <b>{_e(title)}</b> is not in your library yet."
    conn = _p87_db()
    rows = conn.execute(
        "SELECT ep_tag, res_tag, variant_key, raw_filename, COALESCE(file_size,0) FROM media_mirror WHERE clean_title=?",
        (key,),
    ).fetchall()
    if not rows:
        rows = [(ep, rs, vk, fn, 0) for ep, rs, vk, fn in conn.execute(
            "SELECT ep_tag, res_tag, variant_key, file_name FROM indexed_files_v4 WHERE clean_title=?", (key,)).fetchall()]
    conn.close()
    groups = {}
    extra = {}
    total = 0
    for ep, rs, vk, fn, sz in rows:
        ep = (ep or "MOVIE").upper()
        grp = "Movie" if ep == "MOVIE" else (ep[:3] if re.match(r"^S\d{2}", ep) else ep)
        r = _p87_res_of(rs, vk, fn)
        c = _p87_codec_of(vk, fn)
        g = groups.setdefault(grp, {})
        cell = g.setdefault((r, c), {"n": 0, "eps": set(), "size": 0})
        cell["n"] += 1
        cell["size"] += int(sz or 0)
        if ep != "MOVIE":
            cell["eps"].add(ep)
        if r not in P87_RES or c not in P87_CODECS:
            extra.setdefault(grp, set()).add(f"{r.lower()} {c}")
        total += 1
    lines = [f"🎯 <b>{_e(key.title())}</b> • <code>{total}</code> file(s)"]
    missing_total = 0
    for grp in sorted(groups):
        g = groups[grp]
        all_eps = set()
        for cell in g.values():
            all_eps |= cell["eps"]
        lines.append(f"\n<b>{_e(grp)}</b>" + (f" • {len(all_eps)} ep" if all_eps else ""))
        lines.append("<code>       x264    x265</code>")
        for r in P87_RES:
            parts = []
            for c in P87_CODECS:
                cell = g.get((r, c))
                if not cell:
                    parts.append("❌".ljust(8))
                    missing_total += 1
                elif all_eps and len(cell["eps"]) < len(all_eps):
                    parts.append(f"◐{len(cell['eps'])}/{len(all_eps)}".ljust(8))
                else:
                    parts.append(f"✅{cell['n']}".ljust(8))
            lines.append(f"<code>{r.lower():>5}  {parts[0]}{parts[1]}</code>")
        if extra.get(grp):
            lines.append("➕ Also: " + ", ".join(sorted(extra[grp]))[:300])
    lines.append(f"\n❌ = missing slot ({missing_total}) • ◐ = some episodes only")
    return "\n".join(lines)


def p87_quality_gaps(args: str) -> str:
    a = (args or "").lower().split()
    want_res = next((x.upper() if x.endswith("p") else x.upper() + "P" for x in a if re.fullmatch(r"(360|480|720|1080)p?", x)), None)
    want_codec = next((("x265" if x in ("x265", "265", "hevc") else "x264") for x in a if x in ("x264", "264", "x265", "265", "hevc")), None)
    kind = "series" if any(x in ("series", "tv", "shows") for x in a) else ("movies" if any(x in ("movies", "movie", "films") for x in a) else "all")
    conn = _p87_db()
    q = "SELECT clean_title, ep_tag, res_tag, variant_key, raw_filename FROM media_mirror WHERE clean_title IS NOT NULL AND clean_title != '' AND clean_title != 'unknown'"
    if kind == "movies":
        q += " AND ep_tag='MOVIE'"
    elif kind == "series":
        q += " AND ep_tag != 'MOVIE'"
    have = {}
    for t, ep, rs, vk, fn in conn.execute(q):
        have.setdefault(t, set()).add((_p87_res_of(rs, vk, fn), _p87_codec_of(vk, fn)))
    conn.close()
    slots = [(r, c) for r in ([want_res] if want_res else P87_RES) for c in ([want_codec] if want_codec else P87_CODECS)]
    miss = []
    for t, got in have.items():
        m = [s for s in slots if s not in got]
        if m:
            miss.append((len(m), t, m))
    miss.sort(key=lambda x: (-x[0], x[1]))
    label = " ".join(x for x in [want_res.lower() if want_res else "", want_codec or "", kind if kind != "all" else ""] if x) or "all slots"
    lines = [f"🎯 <b>Missing qualities</b> ({_e(label)}): <code>{len(miss)}</code> of <code>{len(have)}</code> titles"]
    for n, t, m in miss[:40]:
        lines.append(f"• <b>{_e(t.title())}</b> — " + ", ".join(f"{r.lower()} {c}" for r, c in m[:8]))
    if len(miss) > 40:
        lines.append(f"… and {len(miss) - 40} more. Narrow it: <code>.gaps 1080p x265 movies</code>")
    return "\n".join(lines)


# ---------- 2. REAL-TIME REGION RADAR (TMDB) ----------
def _p87_region(word: str):
    w = (word or "").lower().strip()
    w = P87_REGION_ALIASES.get(w, w)
    return w if w in P87_REGIONS else None


async def _p87_tmdb(path: str, params: dict) -> dict:
    if not TMDB_API_KEY:
        return {}
    qs = "&".join(f"{k}={quote_plus(str(v))}" for k, v in params.items() if v not in (None, ""))
    url = f"https://api.themoviedb.org/3/{path}?api_key={TMDB_API_KEY}&language=en-US" + (("&" + qs) if qs else "")
    for attempt in range(3):
        try:
            async with TMDB_SEMAPHORE:
                async with aiohttp.ClientSession() as s:
                    async with s.get(url, timeout=12) as r:
                        if r.status == 429:
                            await asyncio.sleep(2 + attempt * 2)
                            continue
                        if r.status != 200:
                            return {}
                        return await r.json()
        except Exception:
            await asyncio.sleep(1 + attempt)
    return {}


def _p87_item(it: dict, mtype: str) -> dict:
    title = str(it.get("title") or it.get("name") or "").strip()
    orig = str(it.get("original_title") or it.get("original_name") or "").strip()
    rel = str(it.get("release_date") or it.get("first_air_date") or "")
    return {
        "tmdb_id": int(it.get("id") or 0), "title": title, "original": orig, "year": rel[:4] if rel[:4].isdigit() else "",
        "date": rel, "lang": (it.get("original_language") or "").lower(), "pop": float(it.get("popularity") or 0),
        "vote": round(float(it.get("vote_average") or 0), 1), "media_type": mtype, "genres": it.get("genre_ids") or [],
    }


def _p87_region_ok(item: dict, reg: dict) -> bool:
    if item["lang"] not in reg["langs"].split("|"):
        return False
    if reg.get("with_genres") and int(reg["with_genres"]) not in item["genres"]:
        return False
    if reg.get("without_genres") and int(reg["without_genres"]) in item["genres"]:
        return False
    return True


async def p87_radar_fetch(region: str, mtype: str = "movie", mode: str = "now", year: int = None, page: int = 1) -> list:
    """mode now = trending this week + newest releases; mode year = popular titles of that year."""
    reg = P87_REGIONS[region]
    m = "tv" if mtype == "tv" else "movie"
    datek = "first_air_date" if m == "tv" else "primary_release_date"
    base = {"with_original_language": reg["langs"], "with_genres": reg.get("with_genres"), "without_genres": reg.get("without_genres"), "include_adult": "false"}
    out, seen = [], set()

    def add(results):
        for it in results or []:
            x = _p87_item(it, m)
            if x["tmdb_id"] and x["title"] and x["tmdb_id"] not in seen and _p87_region_ok(x, reg):
                seen.add(x["tmdb_id"])
                out.append(x)

    if mode == "now":
        for pg in (1, 2, 3):
            add((await _p87_tmdb(f"trending/{m}/week", {"page": pg})).get("results"))
        today = datetime.now(timezone.utc).date()
        since = today.fromordinal(today.toordinal() - 60)
        p = dict(base, sort_by="popularity.desc", page=1)
        p[f"{datek}.gte"] = since.isoformat()
        p[f"{datek}.lte"] = today.isoformat()
        add((await _p87_tmdb(f"discover/{m}", p)).get("results"))
        p["page"] = 2
        add((await _p87_tmdb(f"discover/{m}", p)).get("results"))
    else:
        p = dict(base, sort_by="popularity.desc", page=max(1, int(page or 1)))
        p["vote_count.gte"] = 15
        if m == "tv":
            p["first_air_date_year"] = int(year)
        else:
            p["primary_release_year"] = int(year)
        add((await _p87_tmdb(f"discover/{m}", p)).get("results"))
    return out


def _p87_record_wanted(region: str, items: list) -> tuple:
    """Saves missing titles in the wanted list. Returns (have, missing, new_missing)."""
    p87_init_db()
    have, missing, new_missing = [], [], []
    conn = _p87_db()
    now = time.time()
    for x in items:
        if _p87_have(x["title"], x["original"]):
            have.append(x)
            conn.execute("UPDATE p87_wanted SET status='have' WHERE media_type=? AND tmdb_id=? AND status='missing'", (x["media_type"], x["tmdb_id"]))
            continue
        missing.append(x)
        row = conn.execute("SELECT status FROM p87_wanted WHERE media_type=? AND tmdb_id=?", (x["media_type"], x["tmdb_id"])).fetchone()
        if not row:
            conn.execute(
                "INSERT INTO p87_wanted (region, media_type, tmdb_id, title, year, popularity, vote, first_seen, status) VALUES (?,?,?,?,?,?,?,?,'missing')",
                (region, x["media_type"], x["tmdb_id"], x["title"], x["year"], x["pop"], x["vote"], now),
            )
            new_missing.append(x)
        else:
            conn.execute("UPDATE p87_wanted SET popularity=?, vote=? WHERE media_type=? AND tmdb_id=?", (x["pop"], x["vote"], x["media_type"], x["tmdb_id"]))
    conn.commit()
    conn.close()
    return have, missing, new_missing


async def p87_radar(args: str) -> str:
    if not TMDB_API_KEY:
        return "⚠️ <b>Radar needs TMDB_API_KEY</b> in your environment."
    a = (args or "").lower().split()
    if not a or a[0] in ("list", "regions", "help"):
        return ("📡 <b>Radar regions:</b> " + ", ".join(f"<code>{k}</code>" for k in P87_REGIONS) +
                "\n\n<code>.radar korean</code> — trending + newest now\n<code>.radar korean tv</code> — series\n"
                "<code>.radar korean 2016</code> — popular titles of a year\n<code>.radar korean next</code> — keep walking back to 1990\n"
                "<code>.radar watch on|off</code> • <code>.radar watch walk on|off</code> — latest + 1990 back-catalogue auto scan\n"
                "<code>.radar watch korean,turkish</code> — choose regions (6-hour cycle)")
    if a[0] == "watch":
        if len(a) == 1:
            on = _p87_get("radar_watch", "1") == "1"
            walk = _p87_get("radar_walk", "1") == "1"
            return (f"📡 <b>Latest radar:</b> {'ON' if on else 'OFF'} • "
                    f"<b>1990 back-catalogue:</b> {'ON' if walk else 'OFF'} • "
                    f"regions: <code>{_e(_p87_get('radar_regions', P87_DEFAULT_WATCH))}</code>")
        if a[1] in ("on", "off"):
            _p87_set("radar_watch", "1" if a[1] == "on" else "0")
            return f"✅ <b>Latest radar {a[1].upper()}</b> (checks every 6 hours)."
        if a[1] == "walk" and len(a) >= 3 and a[2] in ("on", "off"):
            _p87_set("radar_walk", "1" if a[2] == "on" else "0")
            return f"✅ <b>1990 back-catalogue walk {a[2].upper()}</b> (one bounded page per region/media type every 6 hours)."
        regs = [r for r in (_p87_region(x) for x in re.split(r"[,\s]+", " ".join(a[1:]))) if r]
        if not regs:
            return "⚠️ No valid regions. Try <code>.radar watch korean,turkish,bollywood</code>"
        _p87_set("radar_regions", ",".join(dict.fromkeys(regs)))
        return f"✅ <b>Radar watch regions:</b> <code>{_e(','.join(dict.fromkeys(regs)))}</code>"
    region = _p87_region(a[0])
    if not region:
        return f"⚠️ Unknown region <code>{_e(a[0])}</code>. Send <code>.radar list</code>"
    mtype = "tv" if any(x in ("tv", "series", "show", "shows", "drama") for x in a[1:]) else "movie"
    yr_arg = next((int(x) for x in a[1:] if re.fullmatch(r"(19|20)\d\d", x)), None)
    nxt = "next" in a[1:]
    reset = "reset" in a[1:]
    reg = P87_REGIONS[region]
    label = f"{reg['label']} {'Series' if mtype == 'tv' else 'Movies'}"
    if reset:
        conn = _p87_db()
        conn.execute("DELETE FROM p87_radar_state WHERE region=? AND media_type=?", (region, mtype))
        conn.commit()
        conn.close()
        return f"🔄 <b>{_e(label)}</b> back-catalogue walk restarted from {current_utc_year()}."
    if nxt:
        p87_init_db()
        conn = _p87_db()
        row = conn.execute("SELECT year, page FROM p87_radar_state WHERE region=? AND media_type=?", (region, mtype)).fetchone()
        year, page = (row if row else (current_utc_year(), 1))
        if year < P87_RADAR_FLOOR_YEAR:
            conn.close()
            return f"🏁 <b>{_e(label)}</b>: reached {P87_RADAR_FLOOR_YEAR}. Send <code>.radar {region} {'tv ' if mtype == 'tv' else ''}reset</code> to start again."
        items = await p87_radar_fetch(region, mtype, "year", year, page)
        if page >= 3 or len(items) < 8:
            n_year, n_page = year - 1, 1
        else:
            n_year, n_page = year, page + 1
        conn.execute("INSERT OR REPLACE INTO p87_radar_state (region, media_type, year, page) VALUES (?,?,?,?)", (region, mtype, n_year, n_page))
        conn.commit()
        conn.close()
        head = f"{label} • {year} (page {page})"
    elif yr_arg:
        items = await p87_radar_fetch(region, mtype, "year", yr_arg, 1)
        head = f"{label} • {yr_arg}"
    else:
        items = await p87_radar_fetch(region, mtype, "now")
        items.sort(key=lambda x: -x["pop"])
        head = f"{label} • trending + newest"
    if not items:
        return f"ℹ️ <b>{_e(head)}</b>: nothing returned right now. Try again in a minute."
    have, missing, new_m = _p87_record_wanted(region, items)
    lines = [f"📡 <b>{_e(head)}</b>", f"✅ Have <code>{len(have)}</code> • ❌ Missing <code>{len(missing)}</code>" + (f" • 🆕 <code>{len(new_m)}</code> new" if new_m else "")]
    for x in missing[:18]:
        lines.append(f"❌ {_e(x['title'])}" + (f" ({x['year']})" if x["year"] else "") + (f" ⭐{x['vote']}" if x["vote"] else ""))
    if have:
        lines.append("✅ " + ", ".join(_e(x["title"]) for x in have[:12]) + (" …" if len(have) > 12 else ""))
    if nxt:
        lines.append(f"\n▶️ Continue: <code>.radar {region}{' tv' if mtype == 'tv' else ''} next</code>")
    lines.append("📋 Full list: <code>.wanted " + region + "</code>")
    return "\n".join(lines)



# ---------- autonomous wanted-title acquisition (isolated add-on) ----------
P87_AUTO_QUEUE_LOCK = asyncio.Lock()

async def p87_auto_enqueue(scope: str = "configured", retry: bool = False) -> dict:
    """Queue missing radar titles through the existing verified resource-bot pipeline."""
    p87_init_db()
    if not _p87_get("wanted_auto_enabled", "0") == "1":
        return {"queued": 0, "reason": "disabled"}
    if scope not in ("configured", "korean", "all"):
        scope = "configured"
    regions = None
    if scope == "korean":
        regions = ["korean"]
    elif scope == "configured":
        regions = [r for r in (_p87_region(x) for x in _p87_get("radar_regions", P87_DEFAULT_WATCH).split(",")) if r]
    async with P87_AUTO_QUEUE_LOCK:
        conn = _p87_db()
        sql = "SELECT region, media_type, tmdb_id, title, year FROM p87_wanted WHERE status='missing'"
        params = ()
        if regions:
            sql += " AND region IN (" + ",".join("?" for _ in regions) + ")"
            params = tuple(regions)
        rows = conn.execute(sql + " ORDER BY popularity DESC LIMIT 250", params).fetchall()
        queued = 0
        for region, mt, tid, title, year in rows:
            prior = conn.execute("SELECT status FROM p87_auto_jobs WHERE media_type=? AND tmdb_id=?", (mt, tid)).fetchone()
            if prior and prior[0] in ("queued", "searching", "imported") and not retry:
                continue
            if retry and prior and prior[0] not in ("failed", "unavailable"):
                continue
            conn.execute(
                "INSERT INTO p87_auto_jobs(media_type,tmdb_id,title,year,region,status,attempts,last_error,updated_at) VALUES(?,?,?,?,?,'queued',1,'',?) "
                "ON CONFLICT(media_type,tmdb_id) DO UPDATE SET status='queued', attempts=attempts+1, last_error='', updated_at=excluded.updated_at",
                (mt, tid, title, year or "", region, time.time()),
            )
            cmd = {"raw": f"{title} {year or ''}".strip(), "title": title, "year": int(year) if str(year).isdigit() else None,
                   "media_type": "series" if mt == "tv" else "movie", "all_qualities": True, "manual": True,
                   "auto_wanted": True, "wanted_tmdb_id": int(tid), "wanted_region": region}
            TITLE_QUEUE.append((cmd, True))
            queued += 1
        conn.commit()
        conn.close()
        if queued:
            asyncio.create_task(process_queue())
        return {"queued": queued, "scope": scope}


def p87_auto_status() -> str:
    p87_init_db()
    conn = _p87_db()
    rows = conn.execute("SELECT status, COUNT(*) FROM p87_auto_jobs GROUP BY status").fetchall()
    conn.close()
    counts = {k: int(v) for k, v in rows}
    enabled = _p87_get("wanted_auto_enabled", "0") == "1"
    scope = _p87_get("wanted_auto_scope", "configured")
    return ("🤖 <b>Wanted auto-acquisition</b>\n"
            f"• Mode: <b>{'ON' if enabled else 'OFF'}</b> • Scope: <code>{_e(scope)}</code>\n"
            f"• Queued: <code>{counts.get('queued',0)}</code> • Searching: <code>{counts.get('searching',0)}</code>\n"
            f"• Imported: <code>{counts.get('imported',0)}</code> • Unavailable: <code>{counts.get('unavailable',0)}</code> • Failed: <code>{counts.get('failed',0)}</code>\n"
            f"• Active queue size: <code>{len(TITLE_QUEUE)}</code>")


def p87_auto_report() -> str:
    p87_init_db()
    conn = _p87_db()
    rows = conn.execute("SELECT status,title,year,attempts,last_error FROM p87_auto_jobs ORDER BY updated_at DESC LIMIT 30").fetchall()
    conn.close()
    if not rows:
        return "📋 No autonomous wanted-title jobs have been queued yet."
    out = ["📋 <b>Recent wanted-title jobs</b>"]
    for st, title, year, attempts, err in rows:
        out.append(f"• <b>{_e(title)}</b>{f' ({_e(year)})' if year else ''} — <code>{_e(st)}</code> · tries {attempts}" + (f" · {_e(err[:90])}" if err else ""))
    return "\n".join(out)

def p87_wanted(args: str) -> str:
    p87_init_db()
    a = (args or "").lower().split()
    conn = _p87_db()
    if a and a[0] == "clear":
        region = _p87_region(a[1]) if len(a) > 1 else None
        if region:
            n = conn.execute("DELETE FROM p87_wanted WHERE status='missing' AND region=?", (region,)).rowcount
        else:
            n = conn.execute("DELETE FROM p87_wanted WHERE status='missing'").rowcount
        conn.commit()
        conn.close()
        return f"🧹 Cleared <code>{n}</code> wanted title(s)."
    if a and a[0] in ("skip", "done") and len(a) > 1 and a[1].isdigit():
        n = conn.execute("UPDATE p87_wanted SET status=? WHERE tmdb_id=?", ("skip" if a[0] == "skip" else "have", int(a[1]))).rowcount
        conn.commit()
        conn.close()
        return f"✅ Updated <code>{n}</code> wanted title(s)."
    region = _p87_region(a[0]) if a else None
    # refresh: anything that arrived since is moved to 'have'
    rows = conn.execute(
        "SELECT region, media_type, tmdb_id, title, year, vote FROM p87_wanted WHERE status='missing'"
        + (" AND region=?" if region else "") + " ORDER BY popularity DESC LIMIT 400",
        (region,) if region else (),
    ).fetchall()
    still, arrived = [], []
    for r in rows:
        (arrived if _p87_have(r[3]) else still).append(r)
    if arrived:
        conn.executemany("UPDATE p87_wanted SET status='have' WHERE media_type=? AND tmdb_id=?", [(r[1], r[2]) for r in arrived])
        conn.commit()
    conn.close()
    lines = [f"📋 <b>Wanted</b>{(' • ' + _e(P87_REGIONS[region]['label'])) if region else ''}: <code>{len(still)}</code> missing" + (f" • ✅ {len(arrived)} arrived" if arrived else "")]
    for reg, mt, tid, t, y, v in still[:40]:
        lines.append(f"• {'📺' if mt == 'tv' else '🎬'} {_e(t)}" + (f" ({y})" if y else "") + (f" ⭐{v}" if v else "") + f" <code>{tid}</code>")
    if len(still) > 40:
        lines.append(f"… and {len(still) - 40} more")
    lines.append("<code>.wanted skip ID</code> hides one • <code>.wanted clear [region]</code>")
    return "\n".join(lines)


# ---------- 5. TITLE EXTRACTION / NAMING TEST ----------
def p87_name_test(raw: str) -> str:
    raw = (raw or "").strip()
    if not raw:
        return "ℹ️ Send <code>.name Some.Movie.2023.1080p.x265.mkv</code>"
    base = _p87_orig_normalize_title_key(raw)
    final = normalize_title_key(raw)
    d = parse_quality_descriptor(raw) or {}
    ep = extract_season_ep_tag(raw, "S01")
    if not detect_series_signal(raw) and not re.match(r"^S\d{2}E\d", ep or ""):
        ep = "MOVIE"
    yr = extract_year_from_text(raw)
    cleaned = strip_uploader_and_junk(raw)
    lines = [
        "🧬 <b>Name check</b>",
        f"• Title key: <code>{_e(final)}</code>" + (f" (learned from <code>{_e(base)}</code>)" if final != base else ""),
        f"• Shown as: <b>{_e(final.title())}</b>" + (f" ({yr})" if yr else ""),
        f"• Type: <code>{_e(ep)}</code>",
        f"• Quality: <code>{_e(d.get('display_label') or 'unknown')}</code> • codec <code>{_e(d.get('codec') or '-')}</code> • audio tier <code>{d.get('audio_tier', 1)}</code>",
        f"• Slug: <code>{_e(make_slug_key(raw))}</code>",
        f"• Cleaned text: <code>{_e(cleaned[:120])}</code>",
        f"• In library: {'✅ yes' if final in _p87_library_titles() else '❌ no'}",
        "Wrong? Teach it: <code>.learn alias " + _e(final) + " =&gt; correct name</code>",
    ]
    return "\n".join(lines)


# ---------- 6. DUPLICATES ----------
def _p87_compact(t: str) -> str:
    return re.sub(r"[^a-z0-9\u1200-\u137f]", "", re.sub(r"^the\s+|\s+the$", "", t or ""))


def p87_find_dupes(mode: str = "all") -> list:
    """Returns clusters: {'kind': 'file'|'title'|'index', 'items': [...], 'note': str}."""
    out = []
    conn = _p87_db()
    if mode in ("all", "files"):
        for fuid, n in conn.execute(
            "SELECT file_unique_id, COUNT(*) FROM media_mirror WHERE file_unique_id IS NOT NULL AND file_unique_id != '' GROUP BY file_unique_id HAVING COUNT(*) > 1 ORDER BY COUNT(*) DESC LIMIT 200"
        ).fetchall():
            rows = conn.execute("SELECT channel_id, msg_id, raw_filename, file_size, clean_title FROM media_mirror WHERE file_unique_id=? ORDER BY msg_id ASC", (fuid,)).fetchall()
            out.append({"kind": "file", "items": rows, "note": f"same file ×{n}"})
        seen_pairs = {(r[0], r[1]) for c in out for r in c["items"]}
        for t, ep, vk, sz, n in conn.execute(
            "SELECT clean_title, ep_tag, variant_key, file_size, COUNT(*) FROM media_mirror WHERE file_size > 1048576 AND clean_title != 'unknown' "
            "GROUP BY clean_title, ep_tag, variant_key, file_size HAVING COUNT(*) > 1 ORDER BY COUNT(*) DESC LIMIT 200"
        ).fetchall():
            rows = conn.execute(
                "SELECT channel_id, msg_id, raw_filename, file_size, clean_title FROM media_mirror WHERE clean_title=? AND ep_tag=? AND variant_key=? AND file_size=? ORDER BY msg_id ASC",
                (t, ep, vk, sz),
            ).fetchall()
            if all((r[0], r[1]) in seen_pairs for r in rows):
                continue
            out.append({"kind": "file", "items": rows, "note": f"same title/episode/quality/size ×{n}"})
    if mode in ("all", "titles"):
        counts = {}
        for t, n in conn.execute("SELECT clean_title, COUNT(*) FROM media_mirror WHERE clean_title IS NOT NULL AND clean_title != '' AND clean_title != 'unknown' GROUP BY clean_title"):
            counts[t] = n
        buckets = {}
        for t in counts:
            c = _p87_compact(t)
            if len(c) >= 3:
                buckets.setdefault(c[:3], []).append((t, c))
        used = set()
        for _, lst in buckets.items():
            if len(lst) < 2:
                continue
            for i in range(len(lst)):
                ti, ci = lst[i]
                if ti in used:
                    continue
                group = [ti]
                di = re.findall(r"\d+", ti)
                for j in range(i + 1, len(lst)):
                    tj, cj = lst[j]
                    if tj in used or re.findall(r"\d+", tj) != di:
                        continue
                    if ci == cj:
                        group.append(tj)
                        continue
                    if abs(len(ci) - len(cj)) > 3:
                        continue
                    sm = difflib.SequenceMatcher(None, ci, cj)
                    if sm.quick_ratio() >= 0.92 and sm.ratio() >= 0.92:
                        group.append(tj)
                if len(group) > 1:
                    used.update(group)
                    group.sort(key=lambda x: -counts.get(x, 0))
                    out.append({"kind": "title", "items": [(g, counts.get(g, 0)) for g in group], "note": "near-identical names"})
    if mode in ("all", "index"):
        try:
            rows = conn.execute("SELECT slug_key, clean_title, public_title, index_message_id FROM series_index_cards").fetchall()
            by = {}
            for slug, ct, pub, mid in rows:
                by.setdefault(_p87_compact(normalize_title_key(ct or pub)), []).append((slug, ct, pub, mid))
            for k, lst in by.items():
                if len(lst) > 1 and k:
                    out.append({"kind": "index", "items": lst, "note": "series index card doubles"})
        except Exception:
            pass
    conn.close()
    return out


def p87_dupes_text(mode: str) -> str:
    global P87_LAST_DUPES
    P87_LAST_DUPES = p87_find_dupes(mode)
    if not P87_LAST_DUPES:
        return "✅ <b>No duplicates found</b> (" + _e(mode) + ")."
    lines = [f"🧬 <b>Duplicates</b> ({_e(mode)}): <code>{len(P87_LAST_DUPES)}</code> group(s)"]
    for i, c in enumerate(P87_LAST_DUPES[:30], 1):
        if c["kind"] == "file":
            r0 = c["items"][0]
            lines.append(f"{i}. 📂 <b>{_e((r0[4] or '').title())}</b> — {_e(c['note'])} • {_p87_size(r0[3])}\n   <code>{_e((r0[2] or '')[:70])}</code>")
        elif c["kind"] == "title":
            lines.append(f"{i}. ✏️ " + " | ".join(f"<code>{_e(t)}</code> ({n})" for t, n in c["items"]))
        else:
            lines.append(f"{i}. 📺 Index: " + " | ".join(f"<code>{_e(s)}</code>" for s, _, _, _ in c["items"]))
    if len(P87_LAST_DUPES) > 30:
        lines.append(f"… and {len(P87_LAST_DUPES) - 30} more")
    lines.append("\n<code>.dupes fix N</code> — files: keep the oldest copy, delete the rest • names: merge into the biggest • index: shows the cards")
    return "\n".join(lines)


# ---------- 7. RENAME / MERGE / DELETE (preview -> .yes -> undo) ----------
def _p87_rows_for_title(key: str):
    conn = _p87_db()
    mm = conn.execute("SELECT id, channel_id, msg_id FROM media_mirror WHERE clean_title=?", (key,)).fetchall()
    iv = conn.execute("SELECT id, channel_id, message_id FROM indexed_files_v4 WHERE clean_title=?", (key,)).fetchall()
    conn.close()
    return mm, iv


def p87_stage_rename(old: str, new: str, kind: str = "rename", captions: bool = False) -> str:
    global P87_PENDING
    old_key, cands = _p87_find_title_key(old)
    if not old_key:
        if cands:
            return "🔎 <b>Which one?</b>\n" + "\n".join(f"• <code>{_e(c)}</code>" for c in cands)
        return f"⚠️ <code>{_e(old)}</code> is not in your library."
    new_key = _p87_orig_normalize_title_key(new)
    if not new_key or new_key == "unknown":
        return "⚠️ The new name is empty after cleaning."
    if new_key == old_key:
        return "ℹ️ Both names are already the same title."
    mm, iv = _p87_rows_for_title(old_key)
    lib = _p87_library_titles()
    if kind == "merge" and new_key not in lib:
        return f"⚠️ <code>{_e(new_key)}</code> does not exist yet. Use <code>.rn</code> to rename instead."
    P87_PENDING = {"kind": "rename", "old": old_key, "new": new_key, "new_display": new.strip(), "captions": captions,
                   "expires": time.time() + 300, "op": kind}
    return (f"✏️ <b>{'Merge' if kind == 'merge' else 'Rename'} preview</b>\n"
            f"<code>{_e(old_key)}</code> ➔ <code>{_e(new_key)}</code>" + (" (already exists, files will join it)" if new_key in lib else "") +
            f"\n• Files: <code>{len(mm)}</code> • index rows: <code>{len(iv)}</code>" +
            ("\n• Captions on your channel posts will be rewritten" if captions else "") +
            "\n• Future uploads named like the old title will use the new one" +
            "\n• Website gets the new name on the next sync" +
            "\n\n✅ Send <code>.yes</code> to apply or <code>.no</code> to cancel (5 min). Undo later with <code>.undo</code>.")


async def p87_apply_rename(p: dict) -> str:
    old_key, new_key = p["old"], p["new"]
    conn = _p87_db()
    mm = conn.execute("SELECT id, channel_id, msg_id FROM media_mirror WHERE clean_title=?", (old_key,)).fetchall()
    iv = conn.execute("SELECT id FROM indexed_files_v4 WHERE clean_title=?", (old_key,)).fetchall()
    conn.execute("UPDATE media_mirror SET clean_title=? WHERE clean_title=?", (new_key, old_key))
    new_slug = make_slug_key(new_key)
    old_slug = make_slug_key(old_key)
    moved_iv = []
    for (rid,) in iv:
        cur = conn.execute("UPDATE OR IGNORE indexed_files_v4 SET clean_title=?, slug_key=? WHERE id=?", (new_key, new_slug, rid))
        if cur.rowcount:
            moved_iv.append(rid)
    conn.commit()
    conn.close()
    learned_alias = p87_learn_add("alias", old_key, new_key)
    learned_junk = _p87_auto_learn_from_rename(old_key, new_key)
    P87_TITLE_CACHE["at"] = 0
    pairs = [(c, m) for _, c, m in mm]
    _p87_resync(pairs)
    op_id = _p87_log_op(p.get("op", "rename"), f"{p.get('op', 'rename')}: {old_key} -> {new_key} ({len(mm)} files)", {
        "old": old_key, "new": new_key, "old_slug": old_slug, "mm": [r[0] for r in mm], "iv": moved_iv,
        "alias": old_key if learned_alias else "", "junk": learned_junk, "pairs": pairs,
    })
    cap_note = ""
    if p.get("captions") and pairs:
        cap_note = "\n" + await _p87_rewrite_captions(pairs, p.get("new_display") or new_key)
    left = len(iv) - len(moved_iv)
    return (f"✅ <b>{'Merged' if p.get('op') == 'merge' else 'Renamed'}</b> <code>{_e(old_key)}</code> ➔ <code>{_e(new_key)}</code>\n"
            f"• Files moved: <code>{len(mm)}</code> • index rows: <code>{len(moved_iv)}</code>" + (f" (kept {left} that already existed under the new name)" if left else "") +
            (f"\n🧠 Learned junk word(s): <code>{_e(', '.join(learned_junk))}</code>" if learned_junk else "") +
            f"\n🌐 Website update queued • Undo: <code>.undo {op_id}</code>" + cap_note)


async def _p87_rewrite_captions(pairs: list, new_title: str) -> str:
    """Rewrites captions only on the exact posts we know about (your own storage channels)."""
    try:
        meta = await fetch_meta(new_title)
        if not isinstance(meta, dict):
            meta = {}
        meta["public_title"] = new_title.strip().title() if new_title.islower() else new_title.strip()
    except Exception:
        meta = {"public_title": new_title}
    by_ch = {}
    for c, m in pairs[:300]:
        by_ch.setdefault(c, []).append(m)
    done = 0
    for cid, ids in by_ch.items():
        for i in range(0, len(ids), 50):
            try:
                msgs = await client.get_messages(cid, ids=ids[i:i + 50])
            except Exception:
                continue
            for msg in msgs or []:
                if not msg or not (msg.video or msg.document):
                    continue
                fn, txt = (msg.file.name if msg.file else "") or "", msg.text or ""
                ep = extract_season_ep_tag(f"{fn}\n{txt}", "S01")
                try:
                    cap = build_final_caption(fn, txt, meta, msg.file.size if msg.file else 0, ep)
                    await client.edit_message(cid, msg.id, cap, buttons=INLINE_BUTTONS, parse_mode="HTML")
                    done += 1
                    await asyncio.sleep(1.2)
                except FloodWaitError as fw:
                    await asyncio.sleep(fw.seconds + 2)
                except Exception:
                    pass
    return f"✏️ Captions updated: <code>{done}</code>" + (" (first 300)" if len(pairs) > 300 else "")


def _p87_parse_filters(words: list) -> dict:
    f = {"season": None, "episode": None, "res": None, "codec": None}
    rest = []
    for w in words:
        lw = w.lower()
        m = re.fullmatch(r"s(\d{1,2})(?:e(\d{1,4}))?", lw)
        if m:
            f["season"] = int(m.group(1))
            if m.group(2):
                f["episode"] = int(m.group(2))
            continue
        m = re.fullmatch(r"e(?:p)?(\d{1,4})", lw)
        if m:
            f["episode"] = int(m.group(1))
            continue
        if re.fullmatch(r"(360|480|540|576|720|1080|2160)p", lw):
            f["res"] = lw.upper()
            continue
        if lw in ("x264", "x265", "hevc", "h264", "h265"):
            f["codec"] = "x265" if lw in ("x265", "hevc", "h265") else "x264"
            continue
        rest.append(w)
    f["title"] = " ".join(rest).strip()
    return f


def p87_stage_delete(arg: str) -> str:
    global P87_PENDING
    f = _p87_parse_filters((arg or "").split())
    if not f["title"]:
        return "ℹ️ <code>.del Title [S01] [E05] [720p] [x265]</code>"
    key, cands = _p87_find_title_key(f["title"])
    if not key:
        if cands:
            return "🔎 <b>Which one?</b>\n" + "\n".join(f"• <code>{_e(c)}</code>" for c in cands)
        return f"⚠️ <code>{_e(f['title'])}</code> is not in your library."
    conn = _p87_db()
    rows = conn.execute("SELECT channel_id, msg_id, raw_filename, file_size, ep_tag, res_tag, variant_key FROM media_mirror WHERE clean_title=? ORDER BY ep_tag, msg_id", (key,)).fetchall()
    conn.close()
    pick = []
    for cid, mid, fn, sz, ep, rs, vk in rows:
        ep = (ep or "MOVIE").upper()
        if f["season"] is not None and not ep.startswith(f"S{f['season']:02d}"):
            continue
        if f["episode"] is not None:
            m = re.match(r"^S\d{2}E0*(\d+)$", ep)
            if not m or int(m.group(1)) != f["episode"]:
                continue
        if f["res"] and _p87_res_of(rs, vk, fn) != f["res"]:
            continue
        if f["codec"] and _p87_codec_of(vk, fn) != f["codec"]:
            continue
        pick.append((cid, mid, fn, sz))
    if not pick:
        return f"ℹ️ No files of <b>{_e(key.title())}</b> match those filters."
    P87_PENDING = {"kind": "delete", "title": key, "pairs": [(c, m) for c, m, _, _ in pick], "expires": time.time() + 300}
    total = sum(int(s or 0) for _, _, _, s in pick)
    lines = [f"🗑️ <b>Delete preview</b> • <b>{_e(key.title())}</b>",
             f"• Files: <code>{len(pick)}</code> • size: <code>{_p87_size(total)}</code> • from your storage channels only"]
    for _, _, fn, sz in pick[:10]:
        lines.append(f"  – <code>{_e((fn or '')[:70])}</code> {_p87_size(sz)}")
    if len(pick) > 10:
        lines.append(f"  … and {len(pick) - 10} more")
    lines.append("\n⚠️ This cannot be undone. Send <code>.yes</code> to delete or <code>.no</code> to cancel (5 min).")
    return "\n".join(lines)


async def p87_apply_delete(p: dict) -> str:
    by = {}
    for c, m in p["pairs"]:
        by.setdefault(int(c), []).append(int(m))
    res = await execute_advanced_file_delete([(c, ids) for c, ids in by.items()])
    conn = _p87_db()
    conn.executemany("DELETE FROM synced_to_web_bot WHERE channel_id=? AND message_id=?", p["pairs"])
    conn.commit()
    conn.close()
    P87_TITLE_CACHE["at"] = 0
    _p87_log_op("delete", f"delete: {p['title']} ({len(p['pairs'])} files)", {"pairs": p["pairs"], "irreversible": True})
    return res + "\nℹ️ If the title still shows on the website, remove it there from the admin panel."


def p87_ops_text() -> str:
    p87_init_db()
    conn = _p87_db()
    rows = conn.execute("SELECT id, kind, summary, undone, created_at FROM p87_ops ORDER BY id DESC LIMIT 15").fetchall()
    conn.close()
    if not rows:
        return "ℹ️ No changes recorded yet."
    lines = ["📜 <b>Recent changes</b>"]
    for i, k, s, u, at in rows:
        lines.append(f"<code>{i}</code> {'↩️ ' if u else ''}{_e(s)} • {_e(str(at)[:16])}")
    lines.append("<code>.undo ID</code> reverses a rename or merge")
    return "\n".join(lines)


def p87_undo(arg: str) -> str:
    p87_init_db()
    conn = _p87_db()
    if arg and arg.strip().isdigit():
        row = conn.execute("SELECT id, kind, summary, undo_json, undone FROM p87_ops WHERE id=?", (int(arg),)).fetchone()
    else:
        row = conn.execute("SELECT id, kind, summary, undo_json, undone FROM p87_ops WHERE undone=0 AND kind IN ('rename','merge') ORDER BY id DESC LIMIT 1").fetchone()
    if not row:
        conn.close()
        return "ℹ️ Nothing to undo."
    op_id, kind, summ, uj, undone = row
    if undone:
        conn.close()
        return f"ℹ️ Change <code>{op_id}</code> was already undone."
    u = json.loads(uj or "{}")
    if kind not in ("rename", "merge"):
        conn.close()
        return f"⚠️ Change <code>{op_id}</code> ({_e(kind)}) cannot be undone."
    mm_ids, iv_ids = u.get("mm") or [], u.get("iv") or []
    for i in range(0, len(mm_ids), 500):
        ch = mm_ids[i:i + 500]
        conn.execute(f"UPDATE media_mirror SET clean_title=? WHERE id IN ({','.join('?' * len(ch))})", [u["old"]] + ch)
    for i in range(0, len(iv_ids), 500):
        ch = iv_ids[i:i + 500]
        conn.execute(f"UPDATE OR IGNORE indexed_files_v4 SET clean_title=?, slug_key=? WHERE id IN ({','.join('?' * len(ch))})", [u["old"], u.get("old_slug") or make_slug_key(u["old"])] + ch)
    if u.get("alias"):
        conn.execute("DELETE FROM p87_learn WHERE kind='alias' AND key=?", (u["alias"],))
    for j in u.get("junk") or []:
        conn.execute("DELETE FROM p87_learn WHERE kind='junk' AND key=?", (j,))
    conn.execute("UPDATE p87_ops SET undone=1 WHERE id=?", (op_id,))
    conn.commit()
    conn.close()
    _p87_learn_load(force=True)
    P87_TITLE_CACHE["at"] = 0
    _p87_resync([tuple(x) for x in (u.get("pairs") or [])])
    return f"🔄 <b>Undone:</b> {_e(summ)}\n🌐 Website update queued."


# ---------- stats / health ----------
def p87_stats() -> str:
    conn = _p87_db()
    tot, size = conn.execute("SELECT COUNT(*), COALESCE(SUM(file_size),0) FROM media_mirror").fetchone()
    mov = conn.execute("SELECT COUNT(DISTINCT clean_title) FROM media_mirror WHERE ep_tag='MOVIE' AND clean_title != 'unknown'").fetchone()[0]
    ser = conn.execute("SELECT COUNT(DISTINCT clean_title) FROM media_mirror WHERE ep_tag != 'MOVIE' AND clean_title != 'unknown'").fetchone()[0]
    unk = conn.execute("SELECT COUNT(*) FROM media_mirror WHERE clean_title IS NULL OR clean_title IN ('', 'unknown')").fetchone()[0]
    day = conn.execute("SELECT COUNT(*) FROM media_mirror WHERE msg_date > ?", (int(time.time()) - 86400,)).fetchone()[0]
    week = conn.execute("SELECT COUNT(*) FROM media_mirror WHERE msg_date > ?", (int(time.time()) - 7 * 86400,)).fetchone()[0]
    try:
        chans = conn.execute("SELECT COUNT(*) FROM storage_channels WHERE enabled=1").fetchone()[0]
    except Exception:
        chans = 0
    unsynced = conn.execute(
        "SELECT COUNT(*) FROM media_mirror m WHERE m.clean_title NOT IN ('', 'unknown') AND NOT EXISTS (SELECT 1 FROM synced_to_web_bot s WHERE s.channel_id=m.channel_id AND s.message_id=m.msg_id)"
    ).fetchone()[0]
    res_c, cod_c = {}, {}
    for rs, vk, fn in conn.execute("SELECT res_tag, variant_key, raw_filename FROM media_mirror"):
        r = _p87_res_of(rs, vk, fn)
        res_c[r] = res_c.get(r, 0) + 1
        c = _p87_codec_of(vk, fn)
        cod_c[c] = cod_c.get(c, 0) + 1
    try:
        wanted = conn.execute("SELECT COUNT(*) FROM p87_wanted WHERE status='missing'").fetchone()[0]
    except Exception:
        wanted = 0
    conn.close()
    order = ["2160P", "1080P", "720P", "480P", "360P"]
    res_line = " • ".join(f"{r.lower()} {res_c[r]}" for r in order if r in res_c)
    other = sum(v for k, v in res_c.items() if k not in order)
    return "\n".join([
        "📋 <b>Library dashboard</b>",
        f"• Files: <code>{tot}</code> • size <code>{_p87_size(size)}</code> • channels <code>{chans}</code>",
        f"• Movies: <code>{mov}</code> • Series: <code>{ser}</code> • Unnamed files: <code>{unk}</code>",
        f"• Added: 24h <code>{day}</code> • 7 days <code>{week}</code>",
        f"• Quality: {res_line}" + (f" • other {other}" if other else ""),
        "• Codec: " + " • ".join(f"{k} {v}" for k, v in sorted(cod_c.items(), key=lambda x: -x[1])),
        f"• Website: <code>{unsynced}</code> file(s) waiting to sync" + (" — send <code>.syncweb</code>" if unsynced else " ✅"),
        f"• Wanted (radar): <code>{wanted}</code>",
    ])


def p87_health() -> str:
    if not P87_BOT_STATS:
        return "ℹ️ <b>Bot sending:</b> no Bot API calls since start."
    lines = ["⚡ <b>Bot sending health</b> (since start)"]
    for tok, st in P87_BOT_STATS.items():
        lines.append(f"• {_e(_p87_bot_name(tok))}: ok <code>{st['ok']}</code> • fail <code>{st['fail']}</code> • slow-down hits <code>{st['r429']}</code>"
                     + (f" (last wait {st['last_retry']}s)" if st["r429"] else "") + f" • paced <code>{st['waited']:.0f}s</code>")
    lines.append("Sending is paced per bot and per chat; Telegram slow-downs are waited out and retried automatically.")
    return "\n".join(lines)


def p87_learned_text() -> str:
    p87_init_db()
    conn = _p87_db()
    rows = conn.execute("SELECT id, kind, key, value FROM p87_learn ORDER BY id DESC LIMIT 60").fetchall()
    conn.close()
    if not rows:
        return "🧠 Nothing learned yet. Teach: <code>.learn alias old name =&gt; new name</code> or <code>.learn junk WORD</code>"
    lines = ["🧠 <b>What I learned</b>"]
    for i, k, key, v in rows:
        lines.append(f"<code>{i}</code> " + (f"name <code>{_e(key)}</code> ➔ <code>{_e(v)}</code>" if k == "alias" else f"junk word <code>{_e(key)}</code>"))
    lines.append("<code>.forget ID</code> removes one")
    return "\n".join(lines)


P87_HELP = "\n".join([
    "📖 <b>Owner tools (PRIME87)</b>",
    "🎯 <code>.grid Title</code> — 360/480/720/1080 × x264/x265 grid (per season)",
    "🎯 <code>.gaps [1080p] [x265] [movies|series]</code> — titles missing qualities",
    "📡 <code>.radar korean [tv] [2016|next]</code> — trending/new vs your library (back to 1990)",
    "📡 <code>.radar watch on|off</code> • <code>.radar watch walk on|off</code> • <code>.wanted [region]</code>",
    "🤖 <code>.wanted auto on|off|status|korean|all|pause|resume|retry|report</code> — autonomous resource-bot queue",
    "🤖 <code>.ask …</code> — plain language, e.g. <code>.ask what turkish series am I missing</code>",
    "🧬 <code>.name file.name.2023.1080p.mkv</code> — how a name will be read",
    "🧠 <code>.learn alias old =&gt; new</code> • <code>.learn junk WORD</code> • <code>.learned</code> • <code>.forget ID</code>",
    "🧬 <code>.dupes [files|titles|index]</code> • <code>.dupes fix N</code>",
    "✏️ <code>.rn old =&gt; new [+captions]</code> • <code>.merge A =&gt; B</code>",
    "🗑️ <code>.del Title [S01] [E05] [720p] [x265]</code>",
    "✅ <code>.yes</code> / <code>.no</code> • ↩️ <code>.undo [ID]</code> • 📜 <code>.ops</code>",
    "📋 <code>.stats</code> — library dashboard • ⚡ <code>.health</code> — bot sending",
])


# ---------- 3. AI ASSISTANT (.ask) ----------
P87_ASK_ACTIONS = {
    "grid": ".grid {title}", "gaps": ".gaps {args}", "radar": ".radar {region} {args}", "wanted": ".wanted {region}",
    "dupes": ".dupes {args}", "rename": ".rn {title} => {new_title}", "merge": ".merge {title} => {new_title}",
    "delete": ".del {title} {args}", "stats": ".stats", "health": ".health", "name": ".name {title}",
    "learn_alias": ".learn alias {title} => {new_title}", "learn_junk": ".learn junk {args}", "ops": ".ops", "undo": ".undo",
    "help": ".tools", "download": ".botget {title} {args}",
    "wanted_auto": ".wanted auto {args}",
}


def _p87_ask_fallback(q: str) -> str:
    low = q.lower()
    reg = next((r for w in re.findall(r"[a-z\-]+", low) for r in [_p87_region(w)] if r), None)
    tv = any(w in low for w in ("series", "show", "drama", " tv"))
    if reg and any(w in low for w in ("missing", "new", "latest", "trending", "radar", "have")):
        return f".radar {reg}{' tv' if tv else ''}"
    if "duplicate" in low or "dupe" in low or "double" in low:
        return ".dupes"
    if "stat" in low or "how many" in low or "dashboard" in low:
        return ".stats"
    if "health" in low or "flood" in low or "429" in low:
        return ".health"
    if re.search(r"\b(?:download|get|fetch)\b", low):
        m = re.search(r"\b(?:download|get|fetch)\s+(?:the\s+)?(.+)$", q, re.I)
        if m:
            return ".botget " + m.group(1).strip()
    if "auto" in low and "wanted" in low:
        return ".wanted auto " + ("korean" if "korean" in low else "all" if "all" in low else "status")
    m = re.search(r"(?:rename|change)\s+(.+?)\s+(?:to|=>|->)\s+(.+)$", q, re.I)
    if m:
        return f".rn {m.group(1)} => {m.group(2)}"
    m = re.search(r"(?:delete|remove)\s+(.+)$", q, re.I)
    if m:
        return f".del {m.group(1)}"
    m = re.search(r"(?:quality|qualities|grid|which versions?)\s+(?:of|for)?\s*(.+)$", q, re.I)
    if m:
        return f".grid {m.group(1)}"
    if "missing" in low and ("quality" in low or "1080" in low or "x265" in low or "720" in low):
        return ".gaps " + " ".join(re.findall(r"\b(?:360p|480p|720p|1080p|x264|x265|movies|series)\b", low))
    return ""


async def p87_ask(q: str):
    q = (q or "").strip()
    if not q:
        return ".tools", "Tell me what you need, e.g. <code>.ask which korean movies am I missing</code>"
    cmd, say = "", ""
    try:
        prompt = (
            "You turn an owner's request about their Telegram movie/series library into ONE tool call.\n"
            f"Actions: {', '.join(P87_ASK_ACTIONS)}.\n"
            f"Regions: {', '.join(P87_REGIONS)}.\n"
            "Return JSON: {\"action\": str, \"title\": str, \"new_title\": str, \"region\": str, \"args\": str, \"say\": str}.\n"
            "args may hold: tv, a year like 2015, next, 720p, x265, S01, E05, movies, series, files, titles, index.\n"
            "say = one short friendly sentence. If nothing fits, action=help.\n"
            f"Request: {q}"
        )
        js = await asyncio.wait_for(ask_gemini_json(prompt), timeout=25)
        if isinstance(js, dict) and js.get("action") in P87_ASK_ACTIONS:
            tpl = P87_ASK_ACTIONS[js["action"]]
            cmd = tpl.format(title=str(js.get("title") or "").strip(), new_title=str(js.get("new_title") or "").strip(),
                             region=str(js.get("region") or "").strip(), args=str(js.get("args") or "").strip())
            cmd = re.sub(r"\s+", " ", cmd).strip()
            say = str(js.get("say") or "")[:200]
    except Exception:
        cmd = ""
    if not cmd or cmd.endswith("=>") or cmd in (".rn", ".del", ".grid", ".merge"):
        cmd = _p87_ask_fallback(q) or ".tools"
    return cmd, say


# ---------- command router (called first from on_outgoing_trigger for Saved Messages) ----------
P87_CMDS = {".tools", ".grid", ".gaps", ".radar", ".wanted", ".botget", ".ask", ".learn", ".learned", ".forget", ".name",
            ".dupes", ".rn", ".merge", ".del", ".yes", ".no", ".undo", ".ops", ".stats", ".health"}


def _p87_split_arrow(s: str):
    m = re.split(r"\s*(?:=>|->|➔|→)\s*", s or "", maxsplit=1)
    return (m[0].strip(), m[1].strip()) if len(m) == 2 else (s.strip(), "")


async def p87_owner_command(event, text: str, _depth: int = 0) -> bool:
    global P87_PENDING
    t = (text or "").strip()
    if t.startswith(". "):
        t = "." + t[2:].lstrip()
    if not t.startswith("."):
        return False
    parts = t.split(None, 1)
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""
    if cmd not in P87_CMDS:
        return False
    try:
        p87_init_db()
        if cmd == ".tools":
            await _p87_reply(event, P87_HELP)
        elif cmd == ".grid":
            await _p87_reply(event, p87_quality_grid(arg) if arg else "ℹ️ <code>.grid Title</code>")
        elif cmd == ".gaps":
            await _p87_reply(event, p87_quality_gaps(arg))
        elif cmd == ".radar":
            live = bool(arg) and not arg.lower().startswith(("watch", "list", "regions", "help")) and _p87_region(arg.split()[0]) is not None and bool(TMDB_API_KEY)
            if live:
                await _p87_reply(event, "📡 <b>Checking TMDB…</b>")
            await _p87_reply(None if live else event, await p87_radar(arg))
        elif cmd == ".wanted":
            wa = arg.lower().split()
            if wa and wa[0] == "auto":
                sub = wa[1] if len(wa) > 1 else "status"
                if sub == "on":
                    _p87_set("wanted_auto_enabled", "1")
                    _p87_set("wanted_auto_scope", "configured")
                    result = await p87_auto_enqueue("configured")
                    await _p87_reply(event, f"🤖 <b>Wanted auto ON.</b> Queued <code>{result['queued']}</code> configured-region title(s).")
                elif sub == "off":
                    _p87_set("wanted_auto_enabled", "0")
                    await _p87_reply(event, "🛑 <b>Wanted auto OFF.</b> Existing queue items are left untouched.")
                elif sub in ("pause", "resume"):
                    _p87_set("wanted_auto_enabled", "0" if sub == "pause" else "1")
                    await _p87_reply(event, f"{'⏸️ Paused' if sub == 'pause' else '▶️ Resumed'} wanted auto-acquisition.")
                elif sub in ("korean", "all"):
                    _p87_set("wanted_auto_enabled", "1")
                    _p87_set("wanted_auto_scope", sub)
                    result = await p87_auto_enqueue(sub)
                    await _p87_reply(event, f"🤖 <b>Wanted auto {sub.upper()}.</b> Queued <code>{result['queued']}</code> title(s).")
                elif sub == "retry":
                    scope = _p87_get("wanted_auto_scope", "configured")
                    result = await p87_auto_enqueue(scope, retry=True)
                    await _p87_reply(event, f"🔁 Retry queued <code>{result['queued']}</code> failed/unavailable title(s).")
                elif sub == "report":
                    await _p87_reply(event, p87_auto_report())
                else:
                    await _p87_reply(event, p87_auto_status())
            else:
                await _p87_reply(event, p87_wanted(arg))
        elif cmd == ".botget":
            if not arg:
                await _p87_reply(event, "ℹ️ <code>.botget Movie Title [year] [quality]</code>")
            else:
                pp = _parse_advanced_target_args(arg)
                qcmd = {"raw": arg, "title": pp["title"], "year": extract_year_from_text(arg),
                        "media_type": "series" if (pp["seasons"] or pp["episodes"]) else None,
                        "seasons": pp["seasons"], "season": pp["season"], "episodes": pp["episodes"],
                        "quality_pref": pp["quality_pref"], "all_qualities": not bool(pp["quality_pref"]), "manual": True}
                TITLE_QUEUE.append((qcmd, True))
                asyncio.create_task(process_queue())
                await _p87_reply(event, f"🤖 <b>Queued to configured resource bots:</b> <code>{_e(pp['title'])}</code> (queue #{len(TITLE_QUEUE)}).")
        elif cmd == ".name":
            await _p87_reply(event, p87_name_test(arg))
        elif cmd == ".learn":
            sub, _, rest = arg.partition(" ")
            sub = sub.lower()
            if sub == "alias":
                a, b = _p87_split_arrow(rest)
                ka, kb = _p87_orig_normalize_title_key(a), _p87_orig_normalize_title_key(b)
                ok = bool(a and b) and p87_learn_add("alias", ka, kb)
                await _p87_reply(event, f"🧠 Learned: <code>{_e(ka)}</code> ➔ <code>{_e(kb)}</code>\nExisting files keep their name; use <code>.rn</code> to move them." if ok else "⚠️ <code>.learn alias old name =&gt; new name</code>")
            elif sub == "junk":
                tok = rest.strip()
                ok = p87_learn_add("junk", tok)
                await _p87_reply(event, f"🧠 Learned junk word <code>{_e(tok)}</code> — it will be cut from new file names." if ok else "⚠️ <code>.learn junk WORD</code> (3+ letters)")
            else:
                await _p87_reply(event, "ℹ️ <code>.learn alias old =&gt; new</code> or <code>.learn junk WORD</code>")
        elif cmd == ".learned":
            await _p87_reply(event, p87_learned_text())
        elif cmd == ".forget":
            if arg.isdigit():
                conn = _p87_db()
                n = conn.execute("DELETE FROM p87_learn WHERE id=?", (int(arg),)).rowcount
                conn.commit()
                conn.close()
                _p87_learn_load(force=True)
                await _p87_reply(event, f"🧹 Forgot <code>{n}</code> item.")
            else:
                await _p87_reply(event, "ℹ️ <code>.forget ID</code> (see <code>.learned</code>)")
        elif cmd == ".dupes":
            a = arg.lower().split()
            if a and a[0] == "fix":
                await _p87_reply(event, await p87_dupes_fix(int(a[1]) if len(a) > 1 and a[1].isdigit() else 0))
            else:
                mode = a[0] if a and a[0] in ("files", "titles", "index") else "all"
                await _p87_reply(event, "🔍 <b>Scanning for duplicates…</b>")
                res = await asyncio.get_running_loop().run_in_executor(None, p87_dupes_text, mode)
                await _p87_reply(None, res)
        elif cmd in (".rn", ".merge"):
            captions = bool(re.search(r"\s\+captions?\s*$", arg, re.I))
            arg2 = re.sub(r"\s\+captions?\s*$", "", arg, flags=re.I)
            a, b = _p87_split_arrow(arg2)
            if not a or not b:
                await _p87_reply(event, "ℹ️ <code>.rn old name =&gt; new name [+captions]</code>")
            else:
                await _p87_reply(event, p87_stage_rename(a, b, "merge" if cmd == ".merge" else "rename", captions))
        elif cmd == ".del":
            await _p87_reply(event, p87_stage_delete(arg))
        elif cmd == ".yes":
            p = P87_PENDING
            P87_PENDING = None
            if not p or time.time() > p.get("expires", 0):
                await _p87_reply(event, "ℹ️ Nothing is waiting for confirmation.")
            elif p["kind"] == "rename":
                await _p87_reply(event, "⏳ Applying…")
                await _p87_reply(None, await p87_apply_rename(p))
            elif p["kind"] == "delete":
                await _p87_reply(event, "⏳ Deleting…")
                await _p87_reply(None, await p87_apply_delete(p))
        elif cmd == ".no":
            P87_PENDING = None
            await _p87_reply(event, "🛑 Canceled.")
        elif cmd == ".undo":
            await _p87_reply(event, p87_undo(arg))
        elif cmd == ".ops":
            await _p87_reply(event, p87_ops_text())
        elif cmd == ".stats":
            await _p87_reply(event, await asyncio.get_running_loop().run_in_executor(None, p87_stats))
        elif cmd == ".health":
            await _p87_reply(event, p87_health())
        elif cmd == ".ask":
            if _depth > 0:
                await _p87_reply(event, P87_HELP)
                return True
            routed, say = await p87_ask(arg)
            await _p87_reply(event, "🤖 " + (_e(say) + "\n" if say else "") + f"➡️ <code>{_e(routed)}</code>")
            if routed.split()[0] in P87_CMDS and routed.split()[0] != ".ask":
                await p87_owner_command(None, routed, _depth + 1)
    except Exception as ex:
        await _p87_reply(event, f"⚠️ <b>{_e(cmd)} failed:</b> <code>{_e(redact_secrets(str(ex))[:300])}</code>")
    return True


async def p87_dupes_fix(n: int) -> str:
    if not P87_LAST_DUPES:
        return "ℹ️ Run <code>.dupes</code> first."
    if n < 1 or n > len(P87_LAST_DUPES):
        return f"⚠️ Pick a number from 1 to {len(P87_LAST_DUPES)}."
    c = P87_LAST_DUPES[n - 1]
    global P87_PENDING
    if c["kind"] == "file":
        keep = c["items"][0]
        extra = c["items"][1:]
        P87_PENDING = {"kind": "delete", "title": keep[4] or "duplicate", "pairs": [(r[0], r[1]) for r in extra], "expires": time.time() + 300}
        return (f"🗑️ <b>Duplicate fix preview</b>\nKeep: <code>{_e((keep[2] or '')[:70])}</code> (first copy)\n"
                f"Delete: <code>{len(extra)}</code> extra copy(ies) • {_p87_size(sum(int(r[3] or 0) for r in extra))}\n\n"
                "⚠️ Cannot be undone. <code>.yes</code> to delete • <code>.no</code> to cancel")
    if c["kind"] == "title":
        target = c["items"][0][0]
        others = [t for t, _ in c["items"][1:]]
        if len(others) == 1:
            return p87_stage_rename(others[0], target, "merge")
        return ("✏️ <b>Several names</b> — merge them one at a time:\n" +
                "\n".join(f"<code>.merge {_e(o)} =&gt; {_e(target)}</code>" for o in others))
    return ("📺 <b>Index card doubles</b>:\n" + "\n".join(f"• <code>{_e(s)}</code> — {_e(pub)} (post {mid})" for s, ct, pub, mid in c["items"]) +
            "\nRemove the wrong card with <code>.delcard SLUG</code>.")


# ---------- background: radar watch every 6h + arrivals + daily report ----------
async def p87_background_worker():
    await asyncio.sleep(120)
    try:
        p87_init_db()
    except Exception as ex:
        print(f"⚠️ p87 init: {redact_secrets(ex)}")
        return
    while True:
        try:
            now = time.time()
            # Mark imported titles from the live storage index, then feed newly discovered missing titles.
            conn_jobs = _p87_db()
            job_rows = conn_jobs.execute("SELECT media_type,tmdb_id,title FROM p87_auto_jobs WHERE status IN ('queued','searching')").fetchall()
            imported_jobs = [(mt, tid) for mt, tid, title in job_rows if _p87_have(title)]
            if imported_jobs:
                conn_jobs.executemany("UPDATE p87_auto_jobs SET status='imported', updated_at=? WHERE media_type=? AND tmdb_id=?", [(now, mt, tid) for mt, tid in imported_jobs])
            conn_jobs.close()
            if _p87_get("wanted_auto_enabled", "0") == "1":
                await p87_auto_enqueue(_p87_get("wanted_auto_scope", "configured"))
            latest_due = (TMDB_API_KEY and _p87_get("radar_watch", "1") == "1"
                          and now - float(_p87_get("radar_last", "0") or 0) > 6 * 3600)
            walk_due = (TMDB_API_KEY and _p87_get("radar_walk", "1") == "1"
                        and now - float(_p87_get("radar_walk_last", "0") or 0) > 6 * 3600)
            if TMDB_API_KEY and (latest_due or walk_due):
                if latest_due:
                    _p87_set("radar_last", now)
                if walk_due:
                    _p87_set("radar_walk_last", now)
                _p87_library_titles(force=True)
                fresh = []
                for reg in [r for r in (_p87_region(x) for x in _p87_get("radar_regions", P87_DEFAULT_WATCH).split(",")) if r]:
                    for mt in ("movie", "tv"):
                        if latest_due:
                            try:
                                items = await p87_radar_fetch(reg, mt, "now")
                                _, _, new_m = _p87_record_wanted(reg, items)
                                for x in new_m:
                                    fresh.append((reg, x))
                            except Exception as ex:
                                print(f"⚠️ p87 radar {reg}/{mt}: {redact_secrets(ex)}")
                        # Bounded historical crawl: one page per region/media type per six-hour cycle.
                        if walk_due:
                            try:
                                p87_init_db()
                                conn_walk = _p87_db()
                                state = conn_walk.execute(
                                    "SELECT year, page FROM p87_radar_state WHERE region=? AND media_type=?",
                                    (reg, mt),
                                ).fetchone()
                                walk_year, walk_page = state if state else (current_utc_year(), 1)
                                if int(walk_year) >= P87_RADAR_FLOOR_YEAR:
                                    old_items = await p87_radar_fetch(reg, mt, "year", int(walk_year), int(walk_page))
                                    _, _, old_new = _p87_record_wanted(reg, old_items)
                                    for old_item in old_new:
                                        fresh.append((reg, old_item))
                                    if int(walk_page) >= 3 or len(old_items) < 8:
                                        next_year, next_page = int(walk_year) - 1, 1
                                    else:
                                        next_year, next_page = int(walk_year), int(walk_page) + 1
                                    conn_walk.execute(
                                        "INSERT OR REPLACE INTO p87_radar_state (region, media_type, year, page) VALUES (?,?,?,?)",
                                        (reg, mt, next_year, next_page),
                                    )
                                    conn_walk.commit()
                                conn_walk.close()
                            except Exception as walk_ex:
                                print(f"⚠️ p87 back-catalogue {reg}/{mt}: {redact_secrets(walk_ex)}")
                        await asyncio.sleep(2)
                conn = _p87_db()
                rows = conn.execute("SELECT media_type, tmdb_id, title, year FROM p87_wanted WHERE status='missing'").fetchall()
                arrived = [r for r in rows if _p87_have(r[2])]
                if arrived:
                    conn.executemany("UPDATE p87_wanted SET status='have' WHERE media_type=? AND tmdb_id=?", [(r[0], r[1]) for r in arrived])
                    conn.commit()
                conn.close()
                if fresh or arrived:
                    lines = ["📡 <b>Radar update</b>"]
                    if fresh:
                        fresh.sort(key=lambda z: -z[1]["pop"])
                        lines.append(f"❌ <b>{len(fresh)}</b> new trending title(s) you don't have yet:")
                        for reg, x in fresh[:15]:
                            lines.append(f"• {'📺' if x['media_type'] == 'tv' else '🎬'} {_e(x['title'])}" + (f" ({x['year']})" if x["year"] else "") + f" — {_e(P87_REGIONS[reg]['label'])}")
                    if arrived:
                        lines.append(f"✅ Now in your library: " + ", ".join(_e(r[2]) for r in arrived[:12]))
                    lines.append("📋 <code>.wanted</code> for the full list")
                    await _p87_reply(None, "\n".join(lines))
            if _p87_get("daily_report", "1") == "1" and now - float(_p87_get("report_last", "0") or 0) > 24 * 3600:
                first = _p87_get("report_last", "") == ""
                _p87_set("report_last", now)
                if not first:
                    rep = await asyncio.get_running_loop().run_in_executor(None, p87_stats)
                    await _p87_reply(None, rep.replace("📋 <b>Library dashboard</b>", "📋 <b>Daily library report</b>", 1))
        except Exception as ex:
            print(f"⚠️ p87 worker: {redact_secrets(ex)}")
        await asyncio.sleep(600)


# ============================================================================
# 12. KEEP-ALIVE SERVER & MAIN ENTRYPOINT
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
    return web.json_response({"status": "online", "system": "THE BACKROOM AUTONOMOUS AI AGENT", "auto_delete_seconds": AUTO_DELETE_SECONDS, "auto_crawler": AUTO_DISCOVERY_ENABLED, "search_bots": len(get_configured_search_bots()), "delivery_bots": len(BOT_POOL), "gemini_status": LAST_GEMINI_ERROR, "crawler": f"{cy} {ck} P{cp}", "queue": len(TITLE_QUEUE)})

async def main():
    global ME_USER_ID
    import signal
    from telethon.errors import AuthKeyDuplicatedError, AuthKeyUnregisteredError

    app = web.Application(); app.router.add_get("/", handle_ping)
    runner = web.AppRunner(app); await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    if not SESSION_STRING:
        print("❌ Missing SESSION_STRING!")
        return

    shutting_down = asyncio.Event()

    def _on_shutdown_signal():
        if not shutting_down.is_set():
            shutting_down.set()
            print("🛑 Shutdown signal received — disconnecting Telegram client immediately...")
            asyncio.create_task(client.disconnect())

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, _on_shutdown_signal)
        except NotImplementedError:
            pass

    start_delay = int(os.environ.get("TELEGRAM_START_DELAY", "25" if os.environ.get("RENDER") else "0"))
    if start_delay > 0:
        print(f"⏳ Waiting {start_delay}s for previous Render instance to disconnect before connecting Telegram...")
        try:
            await asyncio.wait_for(shutting_down.wait(), timeout=start_delay)
            return
        except asyncio.TimeoutError:
            pass

    if shutting_down.is_set():
        return

    try:
        await client.connect()
        if not await client.is_user_authorized():
            print("❌ SESSION_STRING is unauthorized or expired. Generate a fresh StringSession in Termux.")
            await shutting_down.wait()
            return
    except AuthKeyDuplicatedError:
        print("❌ AuthKeyDuplicatedError: SESSION_STRING was used by two IPs simultaneously. Generate a new unique StringSession per service.")
        await shutting_down.wait()
        return

    ME_USER_ID = (await client.get_me()).id
    await sync_created_channels_from_dialogs()
    await init_all_delivery_bots()
    await ensure_backroom_banner_ready()
    asyncio.create_task(poll_store_bot())
    asyncio.create_task(auto_delete_worker())
    # Live indexing fallback: periodic_incremental_scan_worker()
    # handles storage updates until live event listeners are registered.
    async def _delayed_startup_scan():
        await asyncio.sleep(45.0)
        if not shutting_down.is_set():
            await scan_all_channels_detailed("all", force_full=False, silent=True)

    asyncio.create_task(_delayed_startup_scan())
    asyncio.create_task(periodic_incremental_scan_worker())
    asyncio.create_task(scheduled_jobs_worker())
    asyncio.create_task(keep_alive_worker())
    asyncio.create_task(auto_discovery_crawler_worker())
    asyncio.create_task(p87_background_worker())
    print(f"🚀 THE BACKROOM AUTONOMOUS AI AGENT LIVE! Delivery Bots: {len(BOT_POOL)} | Search Pool: {get_configured_search_bots()} | AutoDelete: {AUTO_DELETE_SECONDS}s | AutoCrawler: {AUTO_DISCOVERY_ENABLED}")
    try:
        await client.run_until_disconnected()
    except (AuthKeyUnregisteredError, AuthKeyDuplicatedError) as auth_err:
        print(f"❌ Telegram session revoked ({type(auth_err).__name__}). Generate a fresh unique SESSION_STRING in Termux and update Render.")
        await shutting_down.wait()


if __name__ == "__main__":
    loop.run_until_complete(main())
