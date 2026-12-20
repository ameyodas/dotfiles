"""Transforms (the fourth group in Super+;): reshape text you already have, the clipboard or the text
selected in your app (pasting over a selection replaces it).

Each one is fn(text, raw) -> the result. text is the input as text (None when it isn't text, e.g. an
image); raw its bytes. Hashes, base64 and hex work on any bytes; everything else needs text. A transform
that can't apply raises NotApplicable with the reason, which the list shows in place of a result.
"""
import base64
import datetime
import hashlib
import html
import json
import re
import unicodedata
import urllib.parse


class NotApplicable(ValueError):
    pass


def need(text):
    if text is None:
        raise NotApplicable("needs text, and this is an image or other data")
    if not text.strip():
        raise NotApplicable("nothing to work on")
    return text


# ── case ──
def words(text):
    """Words, also split inside camelCase / PascalCase / snake_case / kebab-case / ALLCAPSWord."""
    out = []
    for chunk in re.findall(r"[^\W_]+", text):
        out += re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+|[^\W\d_A-Za-z]+", chunk)
    return out


def title(text):
    return re.sub(r"[^\W_]+(?:'[^\W_]+)?", lambda m: m.group(0)[:1].upper() + m.group(0)[1:].lower(), text)


def sentence(text):
    low = text.lower()
    return re.sub(r"(^\s*|[.!?]\s+)([^\W\d_])", lambda m: m.group(1) + m.group(2).upper(), low)


def camel(text, upper_first=False):
    w = words(text)
    if not w:
        raise NotApplicable("no words in it")
    s = "".join(x[:1].upper() + x[1:].lower() for x in w)
    return s if upper_first else s[:1].lower() + s[1:]


def joined(text, sep, case=str.lower):
    w = words(text)
    if not w:
        raise NotApplicable("no words in it")
    return sep.join(case(x) for x in w)


def slug(text):
    ascii_ = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", ascii_.lower()).strip("-")
    if not s:
        raise NotApplicable("no letters or digits in it")
    return s


# ── lines ──
def lines(text):
    return text.split("\n")


def count(text):
    n = len(text)
    w = len(text.split())
    ln = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
    return f"{w} word{'s' if w != 1 else ''}, {n} character{'s' if n != 1 else ''}, {ln} line{'s' if ln != 1 else ''}"


def unique(text):
    seen, out = set(), []
    for line in lines(text):
        if line not in seen:
            seen.add(line)
            out.append(line)
    return "\n".join(out)


# ── encoding ──
def unbase64(text):
    t = re.sub(r"\s+", "", need(text))
    try:
        data = base64.b64decode(t + "=" * (-len(t) % 4), altchars=b"-_" if re.search(r"[-_]", t) else None,
                                validate=True)
    except ValueError:
        raise NotApplicable("not base64") from None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise NotApplicable("decodes to binary data, not text") from None


# ── data ──
def load_json(text):
    try:
        return json.loads(need(text))
    except json.JSONDecodeError as e:
        raise NotApplicable(f"not valid JSON ({e.msg}, line {e.lineno})") from None


def when(ts):
    """A Unix time as the snippets' date format: 21/12/2026, 1:48:58 AM."""
    return datetime.datetime.fromtimestamp(ts).astimezone().strftime("%d/%m/%Y, %-I:%M:%S %p")


def ago(ts):
    d = ts - datetime.datetime.now().timestamp()
    s, past = abs(int(d)), d < 0
    for unit, n in (("day", 86400), ("hour", 3600), ("minute", 60)):
        if s >= n:
            v = s // n
            span = f"{v} {unit}{'s' if v != 1 else ''}"
            break
    else:
        span = f"{s} second{'s' if s != 1 else ''}"
    return f"{span} ago" if past else f"in {span}"


def b64url_json(part):
    try:
        return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    except ValueError:
        raise NotApplicable("not a JWT (a part isn't base64 JSON)") from None


def jwt(text):
    t = need(text).strip()
    if t.lower().startswith("bearer "):
        t = t[7:].strip()
    parts = t.split(".")
    if len(parts) != 3:
        raise NotApplicable("not a JWT (needs three parts separated by dots)")
    head, body = b64url_json(parts[0]), b64url_json(parts[1])
    if not isinstance(body, dict):
        raise NotApplicable("not a JWT (the payload isn't an object)")
    out = ["header", json.dumps(head, indent=2, ensure_ascii=False), "", "payload",
           json.dumps(body, indent=2, ensure_ascii=False)]
    times = [(k, label) for k, label in (("iat", "issued"), ("nbf", "valid from"), ("exp", "expires"))
             if isinstance(body.get(k), (int, float))]
    if times:
        out += [""] + [f"{label}: {when(body[k])} ({ago(body[k])})" for k, label in times]
    out += ["", "(decoded only: the signature isn't checked)"]
    return "\n".join(out)


DATE_FORMATS = ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y, %I:%M:%S %p", "%d/%m/%Y, %I:%M %p",
                "%d/%m/%Y %I:%M %p", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d")


def time_(text):
    t = need(text).strip()
    if re.fullmatch(r"-?\d{9,13}(\.\d+)?", t):                    # a Unix time (seconds, or ms with 13 digits)
        ts = float(t) / (1000 if len(t.split(".")[0].lstrip("-")) >= 13 else 1)
        return when(ts)
    try:
        d = datetime.datetime.fromisoformat(t.replace("Z", "+00:00"))
    except ValueError:
        for fmt in DATE_FORMATS:
            try:
                d = datetime.datetime.strptime(t, fmt)
                break
            except ValueError:
                continue
        else:
            raise NotApplicable("not a Unix time or a date (dd/mm/yyyy, ISO…)") from None
    if d.tzinfo is None:
        d = d.astimezone()
    return str(int(d.timestamp()))


def query(text):
    t = need(text).strip()
    q = urllib.parse.urlsplit(t).query if "://" in t or t.startswith("www.") else t.lstrip("?")
    pairs = urllib.parse.parse_qsl(q, keep_blank_values=True) if "=" in q else []
    if not pairs:
        raise NotApplicable("no query string (?a=1&b=2) in it")
    w = max(len(k) for k, _ in pairs)
    return "\n".join(f"{k.ljust(w)} = {v}" for k, v in pairs)


# ── writing ──
TRACKING = re.compile(r"^(utm_\w+|fbclid|gclid|gclsrc|dclid|msclkid|mc_cid|mc_eid|igshid|si|_hsenc|_hsmi|"
                      r"ref_src|ref_url|yclid|twclid|ttclid|li_fat_id|wickedid|vero_id|oly_\w+|__s|s_cid)$", re.I)
URL_RE = re.compile(r"https?://[^\s<>\"')\]]+")


def clean_one(url):
    parts = urllib.parse.urlsplit(url)
    kept = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True) if not TRACKING.match(k)]
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(kept)))


def cleanurl(text):
    t = need(text)
    if not URL_RE.search(t):
        raise NotApplicable("no links in it")
    return URL_RE.sub(lambda m: clean_one(m.group(0)), t)


PLAIN = {"‘": "'", "’": "'", "‚": "'", "“": '"', "”": '"', "„": '"',
         "–": "-", "—": "-", "…": "...", " ": " ", "•": "-", "−": "-"}


def plain(text):
    t = need(text).translate(str.maketrans(PLAIN))
    t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", t)            # [text](url), images
    t = re.sub(r"(\*\*|__)(.+?)\1", r"\2", t)                    # bold
    t = re.sub(r"(?<![\w*])([*_])(?!\s)(.+?)(?<!\s)\1(?![\w*])", r"\2", t)   # italic
    t = re.sub(r"`([^`]*)`", r"\1", t)                           # inline code
    t = re.sub(r"(?m)^\s{0,3}#{1,6}\s+", "", t)                  # headings
    t = re.sub(r"(?m)^\s*>\s?", "", t)                           # quotes
    return t


def extract(text, rx, what):
    found = list(dict.fromkeys(m.group(0).rstrip(".,;:") for m in rx.finditer(need(text))))
    if not found:
        raise NotApplicable(f"no {what} in it")
    return "\n".join(found)


EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")


def hashed(algo):
    return lambda text, raw: hashlib.new(algo, raw).hexdigest()


def t(fn):
    """A text-only transform."""
    return lambda text, raw: fn(need(text))


# key, what it does, icon (Tabler), fn(text, raw)
CASE, LINES, CODE, DATA, HASH, WRITE = "", "", "", "", "", ""
TRANSFORMS = [
    ("upper", "UPPER CASE", CASE, t(str.upper)),
    ("lower", "lower case", CASE, t(str.lower)),
    ("title", "Title Case", CASE, t(title)),
    ("sentence", "Sentence case", CASE, t(sentence)),
    ("camel", "camelCase", CASE, t(camel)),
    ("pascal", "PascalCase", CASE, t(lambda s: camel(s, upper_first=True))),
    ("snake", "snake_case", CASE, t(lambda s: joined(s, "_"))),
    ("kebab", "kebab-case", CASE, t(lambda s: joined(s, "-"))),
    ("const", "CONSTANT_CASE", CASE, t(lambda s: joined(s, "_", str.upper))),
    ("slug", "a URL slug or branch name: my-new-feature", CASE, t(slug)),
    ("trim", "spaces and blank lines off both ends, and off each line's end", LINES,
     t(lambda s: "\n".join(x.rstrip() for x in lines(s.strip())))),
    ("oneline", "all on one line", LINES, t(lambda s: " ".join(s.split()))),
    ("sort", "lines sorted A to Z", LINES, t(lambda s: "\n".join(sorted(lines(s), key=str.casefold)))),
    ("unique", "repeated lines dropped (first one kept)", LINES, t(unique)),
    ("reverse", "lines in reverse order", LINES, t(lambda s: "\n".join(reversed(lines(s))))),
    ("noblank", "empty lines dropped", LINES, t(lambda s: "\n".join(x for x in lines(s) if x.strip()))),
    ("count", "words, characters and lines", LINES, t(count)),
    ("base64", "base64 (text, or an image's bytes: data URIs)", CODE,
     lambda text, raw: base64.b64encode(raw).decode()),
    ("unbase64", "base64 decoded back to text", CODE, lambda text, raw: unbase64(text)),
    ("urlencode", "URL-encoded: a%20b%26c", CODE, t(lambda s: urllib.parse.quote(s, safe=""))),
    ("urldecode", "URL-decoded back", CODE, t(urllib.parse.unquote_plus)),
    ("html", "HTML-escaped: &lt;b&gt;", CODE, t(html.escape)),
    ("unhtml", "HTML entities turned back into characters", CODE, t(html.unescape)),
    ("jsonstr", "a JSON string literal, quotes and escapes added", CODE,
     t(lambda s: json.dumps(s, ensure_ascii=False))),
    ("hex", "hex bytes", CODE, lambda text, raw: raw.hex()),
    ("json", "JSON, pretty-printed", DATA,
     lambda text, raw: json.dumps(load_json(text), indent=2, ensure_ascii=False)),
    ("jsonmin", "JSON on one line", DATA,
     lambda text, raw: json.dumps(load_json(text), separators=(",", ":"), ensure_ascii=False)),
    ("jsonsort", "JSON with its keys sorted", DATA,
     lambda text, raw: json.dumps(load_json(text), indent=2, sort_keys=True, ensure_ascii=False)),
    ("jwt", "a JWT's header and payload, with its dates (not verified)", "", lambda text, raw: jwt(text)),
    ("time", "Unix time ↔ date (dd/mm/yyyy), whichever it is", "", lambda text, raw: time_(text)),
    ("query", "a URL's query string, one parameter per line", "", lambda text, raw: query(text)),
    ("md5", "MD5 hash", HASH, hashed("md5")),
    ("sha1", "SHA-1 hash", HASH, hashed("sha1")),
    ("sha256", "SHA-256 hash (text, or an image's bytes)", HASH, hashed("sha256")),
    ("quote", "> before each line, for a reply", "", t(lambda s: "\n".join("> " + x for x in lines(s)))),
    ("codeblock", "in a markdown code block", "", t(lambda s: "```\n" + s.strip("\n") + "\n```")),
    ("cleanurl", "links without tracking parameters (utm_*, fbclid, gclid…)", "", t(cleanurl)),
    ("plain", "plain ASCII quotes and dashes, markdown removed", WRITE, t(plain)),
    ("urls", "every link in it, one per line", "", t(lambda s: extract(s, URL_RE, "links"))),
    ("emails", "every email address in it, one per line", "", t(lambda s: extract(s, EMAIL_RE, "email addresses"))),
]


def apply(fn, text, raw):
    """-> (True, result) or (False, why it doesn't apply)."""
    if not raw:
        return False, "the clipboard is empty"
    try:
        return True, fn(text, raw)
    except NotApplicable as e:
        return False, str(e)
    except Exception as e:                       # a bug in one transform shouldn't break the card
        return False, f"failed: {e}"
