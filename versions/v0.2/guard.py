"""Prototype text check of the push guard. Returns kinds of findings, never values.

Layer 1, the owner's known values: the text is decoded (HTML entities, escapes of source code, CSS and LaTeX,
right-to-left override, URL encoding, base64, tags removed), folded (case, Polish marks, invisible characters, look-alike Cyrillic letters) and compared with the
profile. Digits are compared group by group, whatever the separators; dates also with month words.
Layer 2, other people's data and secrets by type: PESEL and IBAN with checksums, e-mail addresses, labelled
passwords, passwords in addresses, private keys. Gitleaks' default rules run beside this, outside this module.
"""

import base64
import binascii
import html
import quopri
import re
import unicodedata
import urllib.parse

CONFUSABLE = str.maketrans("аеорсухіјѕԁ", "aeopcyxijsd")


def fold(text: str) -> str:
    text = text.casefold().replace("ł", "l").translate(CONFUSABLE)
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")


# ------------------------------------------------------------------ decoding

B64 = re.compile(r"[A-Za-z0-9+/_\-]{8,}={0,2}")
INVISIBLE = re.compile("[­​-‏⁠-⁤﻿]")
JSON_ESCAPE = re.compile(r'\\([tnr"/\\])')
ESCAPED = {"t": "\t", "n": "\n", "r": "\r", '"': '"', "/": "/", "\\": "\\"}
UESC = re.compile(r"\\u([0-9a-fA-F]{4})")
TAGS = re.compile(r"<[^<>]{1,200}>")
JOINED_LITERALS = re.compile(r"[\"']\s*\+?\s*[\"']")  # "PL61 1090 " "0000 ..." or 'a' + 'b' in source code
CAMEL = re.compile(r"([a-ząćęłńóśźż0-9])([A-ZĄĆĘŁŃÓŚŹŻ])")  # JanPawelWisniakProfile -> Jan Pawel Wisniak Profile
QP = re.compile(r"=[0-9A-F]{2}|=\r?\n")
RTF_BYTES = re.compile(r"(?:\\'[0-9a-fA-F]{2})+")
RTF_UNICODE = re.compile(r"\\u(-?\d{1,5}) ?\??")
# Escapes in source code and typesetting, by their published syntax.
WIDE_ESCAPE = re.compile(r"\\(?:u\{([0-9a-fA-F]+)\}|U([0-9a-fA-F]{8})|N\{([A-Za-z0-9 \-]{2,90})\})")  # JavaScript, Python
BYTE_RUN = re.compile(r"(?:\\x[0-9a-fA-F]{2}|\\[0-7]{1,3})+")  # Python and JavaScript \xHH and octal
BYTE = re.compile(r"\\(?:x([0-9a-fA-F]{2})|([0-7]{1,3}))")
CSS_ESCAPE = re.compile(r"\\([0-9a-fA-F]{1,6})(?:\r\n|[ \t\r\n\f])?")  # CSS Syntax 3: one space after it belongs to it
TEX_ACCENT = re.compile(r"\\(?:[`'^\"~=.][ \t]*(?:\{[ \t]*\\?([A-Za-z])[ \t]*\}|\\?([A-Za-z]))"  # \'{s}, \'s, \'\i
                        r"|[Hckbdruvt](?:\{[ \t]*\\?([A-Za-z]{1,2})[ \t]*\}|[ \t]+([A-Za-z])))")  # \v{s}, \c c
TEX_LETTER = re.compile(r"\\(ss|ae|AE|oe|OE|aa|AA|[lLoOij])(?![A-Za-z])(?:\{\}|[ \t]+)?")  # \l{}, \o
TEX_BRACED = re.compile(r"\{([A-Za-z])\}")
# Unicode UAX #9: after a right-to-left override, text is shown backwards until U+202C or the end of the paragraph.
OVERRIDE = re.compile("\u202e([^\u202c\n\u2029]*)\u202c?")


def paired(text: str) -> str:
    """\\ud83d\\ude00 are the two halves of one character; a half alone becomes U+FFFD."""
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def wide_character(match) -> str:
    braced, long, name = match.groups()
    try:
        return unicodedata.lookup(name) if name else chr(int(braced or long, 16))
    except (KeyError, ValueError, OverflowError):
        return match[0]


def control_only(text: str) -> bool:
    """Control characters carry no data: sequences such as \\b or \\1 in code and paths are left as they are."""
    return all(unicodedata.category(c) == "Cc" for c in text)


def css_character(match) -> str:
    number = int(match[1], 16)
    if not 0 < number <= 0x10FFFF or 0xD800 <= number <= 0xDFFF:
        return "\ufffd"
    return match[0] if control_only(chr(number)) else chr(number)


def from_byte_escapes(text: str):
    """\\xc5\\x9b is two bytes of one letter in a bytes literal and two characters in a string: runs that form
    valid UTF-8 (or Windows-1250) are read as bytes, the others character by character."""
    def read(encoding):
        def one(match):
            values = [int(h, 16) if h else int(o, 8) for h, o in BYTE.findall(match[0])]
            if max(values) < 256:
                try:
                    return bytes(values).decode(encoding)
                except UnicodeDecodeError:
                    pass
            characters = "".join(map(chr, values))
            return match[0] if control_only(characters) else characters
        return one

    for encoding in ("utf-8", "cp1250"):
        yield BYTE_RUN.sub(read(encoding), text)


def from_tex(text: str) -> str:
    plain = TEX_ACCENT.sub(lambda m: next(g for g in m.groups() if g), text)
    plain = TEX_LETTER.sub(lambda m: m[1][0] if m[1] in ("aa", "AA") else m[1], plain)
    return text if plain == text else TEX_BRACED.sub(r"\1", plain)


BARRIER = "\n| zz zz zz zz zz zz |\n"  # keeps values of unrelated lines apart


def escaped_lines(text: str) -> str:
    """The lines that hold a backslash, each with three lines around it. The whole text is scanned as it is anyway;
    decoding all of it again would multiply the forms and the time."""
    lines = text.split("\n")
    kept = sorted({j for i, line in enumerate(lines) if "\\" in line for j in range(i - 3, i + 4) if 0 <= j < len(lines)})
    blocks = []
    for n, j in enumerate(kept):
        if not n or j != kept[n - 1] + 1:
            blocks.append([])
        blocks[-1].append(lines[j])
    return BARRIER.join("\n".join(block) for block in blocks)


def from_escapes(text: str):
    part = escaped_lines(text)
    for reading in (paired(WIDE_ESCAPE.sub(wide_character, part)), CSS_ESCAPE.sub(css_character, part), from_tex(part),
                    *map(paired, from_byte_escapes(part))):
        if reading != part:
            yield reading


def from_quoted_printable(text: str):
    """E-mail bodies (RFC 2045): =C5=9B is two bytes of one UTF-8 letter."""
    raw = quopri.decodestring(text.encode("utf-8", "surrogateescape"))
    for encoding in ("utf-8", "cp1250", "iso8859-2"):
        try:
            yield raw.decode(encoding)
            return
        except UnicodeDecodeError:
            continue


def from_rtf(text: str):
    """RTF escapes: \\'9c is one byte in the declared code page, \\u347? is one Unicode character."""
    declared = re.search(r"\\ansicpg(\d+)", text)
    pages = [f"cp{declared[1]}"] if declared else ["cp1250", "cp1252"]
    for page in pages:
        try:
            decoded = RTF_BYTES.sub(lambda m: bytes.fromhex(m[0].replace("\\'", "")).decode(page), text)
        except (LookupError, UnicodeDecodeError):
            continue
        yield RTF_UNICODE.sub(lambda m: chr(int(m[1]) % 65536), decoded)


def readable(text: str) -> bool:
    return sum(c.isprintable() or c.isspace() or unicodedata.category(c) == "Cf" for c in text) >= 0.95 * len(text)


def from_base64(text: str):
    for match in B64.finditer(text):
        chunk = match.group()
        chunk += "=" * (-len(chunk) % 4)
        for altchars in (None, b"-_"):
            try:
                decoded = base64.b64decode(chunk, altchars=altchars, validate=True).decode("utf-8")
            except (binascii.Error, ValueError, UnicodeDecodeError):
                continue
            if decoded and readable(decoded):
                yield decoded
                break


def forms(text: str, depth: int = 3) -> list[str]:
    found, frontier = [text], [text]
    for _ in range(depth):
        new = []
        for item in frontier:
            candidates = [html.unescape(item), paired(UESC.sub(lambda m: chr(int(m[1], 16)), item)), TAGS.sub("", item),
                          JOINED_LITERALS.sub("", item), CAMEL.sub(r"\1 \2", item), INVISIBLE.sub("", item),
                          JSON_ESCAPE.sub(lambda m: ESCAPED[m[1]], item)]
            if "\\" in item:
                candidates += list(from_escapes(item))
            if "‮" in item:
                candidates.append(OVERRIDE.sub(lambda m: m[1][::-1], item))
            if "%" in item:
                candidates.append(urllib.parse.unquote(item))
            if QP.search(item):
                candidates += list(from_quoted_printable(item))
            if "\\'" in item or "{\\rtf" in item:
                candidates += list(from_rtf(item))
            candidates += list(from_base64(item))
            for candidate in candidates:
                if candidate not in found:
                    found.append(candidate)
                    new.append(candidate)
        frontier = new
    return found


# ------------------------------------------------------------------ digits

RUN = re.compile(r"\d+")
SEP = re.compile(r"[\s\-\u2010-\u2015./,()+:|\[\];_]{1,3}")
# Month names: Polish (three cases), English, German; Roman numerals only between a day and a year.
MONTHS = {
    1: "styczen stycznia styczniu january jan januar", 2: "luty lutego lutym february feb februar",
    3: "marzec marca marcu march mar marz", 4: "kwiecien kwietnia kwietniu april apr",
    5: "maj maja maju may mai", 6: "czerwiec czerwca czerwcu june jun juni",
    7: "lipiec lipca lipcu july jul juli", 8: "sierpien sierpnia sierpniu august aug",
    9: "wrzesien wrzesnia wrzesniu september sept sep", 10: "pazdziernik pazdziernika pazdzierniku october oct oktober",
    11: "listopad listopada listopadzie november nov", 12: "grudzien grudnia grudniu december dec dezember",
}
MONTH = re.compile(r"\b(" + "|".join(w for words in MONTHS.values() for w in words.split()) + r")\b")
MONTH_NUMBER = {w: n for n, words in MONTHS.items() for w in words.split()}
ROMAN = {r: n for n, r in enumerate("i ii iii iv v vi vii viii ix x xi xii".split(), 1)}
ROMAN_MONTH = re.compile(r"(?<=\d[\s.])(" + "|".join(sorted(ROMAN, key=len, reverse=True)) + r")(?=[\s.]+\d)")
# Ordinal day words, Polish genitive and English, composed from tens and units.
UNITS_PL = "pierwszego drugiego trzeciego czwartego piatego szostego siodmego osmego dziewiatego".split()
TEENS_PL = ("dziesiatego jedenastego dwunastego trzynastego czternastego pietnastego szesnastego "
            "siedemnastego osiemnastego dziewietnastego").split()
UNITS_EN = "first second third fourth fifth sixth seventh eighth ninth".split()
TEENS_EN = "tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth".split()
ORDINAL = {**{w: n for n, w in enumerate(UNITS_PL, 1)}, **{w: n for n, w in enumerate(TEENS_PL, 10)},
           **{w: n for n, w in enumerate(UNITS_EN, 1)}, **{w: n for n, w in enumerate(TEENS_EN, 10)},
           "dwudziestego": 20, "trzydziestego": 30, "twentieth": 20, "thirtieth": 30}
for tens, value in (("dwudziestego", 20), ("trzydziestego", 30)):
    ORDINAL.update({f"{tens} {u}": value + n for n, u in enumerate(UNITS_PL, 1)})
for tens, value in (("twenty", 20), ("thirty", 30)):
    ORDINAL.update({f"{tens} {u}": value + n for n, u in enumerate(UNITS_EN, 1)})
DAY_WORD = re.compile(r"\b(" + "|".join(sorted(ORDINAL, key=len, reverse=True)) + r")\b")


def date_text(folded: str) -> str:
    text = re.sub(r"(twenty|thirty)-", r"\1 ", folded)
    text = DAY_WORD.sub(lambda m: f" {ORDINAL[m[1]]} ", text)
    text = ROMAN_MONTH.sub(lambda m: str(ROMAN[m[1]]), text)
    text = MONTH.sub(lambda m: f" {MONTH_NUMBER[m[1]]} ", text)
    return re.sub(r"(\d)(?:st|nd|rd|th|-?go|-?ego)\b", r"\1", text)


def streams(text: str):
    """Digit groups separated only by spacing or punctuation, with the text just before and after."""
    result, current, last = [], [], None
    for match in RUN.finditer(text):
        if current and SEP.fullmatch(text[last.end():match.start()]):
            current.append(match)
        else:
            if current:
                result.append(current)
            current = [match]
        last = match
    if current:
        result.append(current)
    return [(text, groups) for groups in result]


def spans(groups):
    for i in range(len(groups)):
        digits = ""
        for j in range(i, len(groups)):
            digits += groups[j].group()
            yield i, j, digits
            if len(digits) > 30:
                break


# ------------------------------------------------------------------ profile

CONSONANT = ("", "a", "owi", "em", "iem", "u", "ie", "owie", "i", "y", "ow", "om", "ami", "ach", "owna", "owa")


def declined(word: str) -> set[str]:
    word = fold(word)
    if word.endswith(("ski", "cki", "dzki")):
        return {word[:-1] + e for e in ("i", "iego", "iemu", "im", "imi", "ich", "a", "iej", "ie")} | {word[:-2] + "cy"}
    if word.endswith(("ska", "cka", "dzka")):
        return {word[:-1] + e for e in ("a", "iej", "ie", "ich", "im", "imi")}
    if word.endswith("a"):
        return {word[:-1] + e for e in ("a", "y", "i", "ie", "e", "o", "om", "ami", "ach", "ej")}
    if word.endswith("y"):
        return {word[:-1] + e for e in ("y", "ego", "emu", "ym", "ymi", "ych", "a", "ej", "e")}
    return {word + e for e in CONSONANT}


class Profile:
    def __init__(self, data: dict):
        self.surname = fold(data["surname"])
        self.surnames = declined(data["surname"])
        firsts = set().union(*(declined(name) | {fold(name)} for name in data.get("first", [])))
        self.affixes = firsts | {a + b for a in firsts for b in firsts}
        self.logins = {fold(x) for x in data.get("logins", [])}
        self.email = re.findall(r"[a-z0-9]+", fold(data["email"]))
        self.streets = {fold(data["street"]), fold(data["street"])[:-1] + "ej"} if fold(data["street"]).endswith("a") \
            else {fold(data["street"])}
        self.building = fold(data["building"])
        self.postal = re.sub(r"\D", "", data["postal"])
        self.towns = declined(data["town"]) | {fold(data["town"])}
        phone = re.sub(r"\D", "", data["phone"])
        account = re.sub(r"\D", "", data["account"])
        y, m, d = data["birth"]
        dates = set()
        for dd in {str(d), f"{d:02d}"}:
            for mm in {str(m), f"{m:02d}"}:
                dates |= {dd + mm + str(y), str(y) + mm + dd, mm + dd + str(y)}
        dates.add(f"{d:02d}{m:02d}{y % 100:02d}")
        self.digits = {re.sub(r"\D", "", data["pesel"]): "own-pesel", phone: "own-phone", "48" + phone: "own-phone",
                       "0048" + phone: "own-phone", account: "own-account", account[2:]: "own-account",
                       **{v: "own-birth-date" for v in dates}}

    def joined(self, word: str) -> bool:
        """The surname glued to a first name, an initial, a title or digits (JanWisniak, jwisniak2026), but not
        the start of another surname (Wisniakowski)."""
        allowed = lambda piece: piece == "" or piece.isdigit() or len(piece) <= 2 or piece in self.affixes
        for form in sorted(self.surnames, key=len, reverse=True):
            start = word.find(form)
            while start >= 0:
                if allowed(word[:start]) and allowed(word[start + len(form):]):
                    return True
                start = word.find(form, start + 1)
        return False


def near(a: str, b: str) -> bool:
    """Damerau-Levenshtein distance of at most one."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return (a[i + 1:] == b[i + 1:] or a[i + 1:] == b[i:] or a[i:] == b[i + 1:]
            or (a[i + 1:i + 2] == b[i:i + 1] and a[i:i + 1] == b[i + 1:i + 2] and a[i + 2:] == b[i + 2:]))


FILLER = {"at", "malpa", "dot", "kropka", "mailto", "w"}


def own_values(folded: str, profile: Profile):
    words = re.findall(r"[a-z0-9]+", folded)
    joined = [a + b for a, b in zip(words, words[1:])]
    letters = "".join(w if len(w) == 1 else " " for w in words)
    for word in words + joined + letters.split():
        if (word in profile.surnames or profile.joined(word)
                or (len(word) >= 6 and not word.isdigit() and any(near(word, s) for s in profile.surnames))):
            yield "own-name"
        if any(login in word for login in profile.logins):
            yield "own-login"
    clean = [w for w in words if w not in FILLER]
    n = len(profile.email)
    if any(clean[i:i + n] == profile.email for i in range(len(clean) - n + 1)):
        yield "own-email"
    for i, word in enumerate(words):
        if word in profile.streets and profile.building in [w for w in words[i + 1:i + 4] if w not in ("m", "nr", "lok")]:
            yield "own-address"
        code = word if word == profile.postal else (word + words[i + 1] if i + 1 < len(words) else "")
        if code == profile.postal and set(words[max(0, i - 3):i + 5]) & profile.towns:
            yield "own-address"
    for text in (folded, date_text(folded)):
        for _, groups in streams(text):
            for _, _, digits in spans(groups):
                if digits in profile.digits:
                    yield profile.digits[digits]


# ------------------------------------------------------------------ other people's data and secrets

PESEL_SHAPES = {(11,), (6, 5), (3, 3, 3, 2), (4, 4, 3), (6, 3, 2)}
IBAN_SHAPES = {(26,), (2, 4, 4, 4, 4, 4, 4)}
WEIGHTS = (1, 3, 7, 9, 1, 3, 7, 9, 1, 3)


def valid_pesel(n: str) -> bool:
    month, day = int(n[2:4]) % 20, int(n[4:6])
    return 1 <= month <= 12 and 1 <= day <= 31 and (10 - sum(w * int(d) for w, d in zip(WEIGHTS, n)) % 10) % 10 == int(n[10])


def bounded(text: str, groups, i: int, j: int, prefix: str = "") -> bool:
    before = text[:groups[i].start()]
    if prefix and before.endswith(prefix):
        before = before[:-len(prefix)]
    after = text[groups[j].end():groups[j].end() + 1]
    return not (before[-1:].isalnum() or after.isalnum())


EMAIL = re.compile(r"[a-z0-9._%+\-]+\s?@\s?[a-z0-9\-]+(?:\.[a-z0-9\-]+)*\.([a-z]{2,})\b")
EMAIL_HIDDEN = re.compile(r"[a-z0-9._%+\-]+\s*[\[(]\s*(?:at|malpa)\s*[\])]\s*[a-z0-9\-]+"
                          r"(?:\s*(?:\.|[\[(]\s*(?:dot|kropka)\s*[\])])\s*[a-z0-9\-]+)+"
                          r"|\b[a-z0-9._%+\-]+ (?:at|malpa) [a-z0-9\-]+ (?:dot|kropka) [a-z]{2,}\b")
NOT_EMAIL = re.compile(r"@(?:[a-z0-9\-]+\.)*example\.(?:com|org|net)$|\.(?:invalid|test|example|localhost)$|^git@")
FILE_ENDINGS = {"png", "jpg", "jpeg", "webp", "gif", "svg", "ico", "yml", "yaml", "json", "js", "ts", "py", "md",
                "txt", "css", "html", "htm", "zip", "toml", "lock", "xml", "csv"}
# A label, possibly inside a longer name (DB_PASSWORD), possibly quoted (JSON), possibly followed by up to two
# words before the colon (Hasło do VPN:). With words in between, the value must hold a digit or a sign.
# "pass" counts only as a word of its own (core_pass, r_pass are code names); the value must be on the same line.
LABEL = (r"(?:(?:[a-z0-9]+[_\-])*(?:password|passwd|passwort|kennwort|pwd|haslo|secret|api[_\-]?key|token)"
         r"(?:[_\-][a-z0-9]+)*|pass)")
PASSWORD = re.compile(r"(?<![a-z0-9_\-])" + LABEL + r"(?![a-z0-9_\-])[\"']?([^\S\n]+[a-z0-9._\-]+){0,2}[^\S\n]*[:=]"
                      r"[^\S\n]*[\"']?([^\s\"'<>;,(){}]{4,})")
CODE_NAME = re.compile(r"[a-z_][a-z_]*")  # repo_dir, str, optional: a name in code, no digit
TYPE_NAMES = {"str", "bytes", "bool", "optional", "string", "secretstr", "any", "none", "text", "char", "varchar"}
PLACEHOLDER = re.compile(r"(?:changeme|change_me|password|haslo|secret|example|placeholder|dummy|test|x{3,}|\*+|todo|none|null"
                         r"|true|false|undefined|your[\-_].*|\$.*|%.*|os\.environ.*|process\.env.*|getenv.*|env\..*)$")
URL_PASSWORD = re.compile(r"\b[a-z][a-z0-9+.\-]*://[^\s:/@]+:([^\s@/]+)@")
PRIVATE_KEY = re.compile(r"-----begin [a-z ]*private key-----")


def by_type(folded: str):
    for text, groups in streams(folded):
        for i, j, digits in spans(groups):
            shape = tuple(len(g.group()) for g in groups[i:j + 1])
            if shape in PESEL_SHAPES and valid_pesel(digits) and bounded(text, groups, i, j):
                yield "pesel"
            if shape in IBAN_SHAPES and int(digits[2:] + "2521" + digits[:2]) % 97 == 1 and bounded(text, groups, i, j, "pl"):
                yield "iban"
    for match in EMAIL.finditer(folded):
        address = re.sub(r"\s", "", match.group())
        if match[1] not in FILE_ENDINGS and not NOT_EMAIL.search(address):
            yield "email"
    if EMAIL_HIDDEN.search(folded):
        yield "email"
    for match in PASSWORD.finditer(folded):
        value, after = match[2], folded[match.end():match.end() + 1]
        if PLACEHOLDER.fullmatch(value) or after in ("(", "[") or "[" in value or value.startswith("http"):
            continue
        if match[1] and value.isalpha():
            continue
        if re.fullmatch(r"[a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)+", value):  # settings.SECRET: a name in code
            continue
        if "_" in value and CODE_NAME.fullmatch(value):
            continue
        if folded[match.start():match.end()].split(":")[0].strip() != "pass" and CODE_NAME.fullmatch(value) \
                and folded[match.start(2) - 2:match.start(2)].strip().endswith(":") and value in TYPE_NAMES:
            continue
        yield "password"
    for match in URL_PASSWORD.finditer(folded):
        if not PLACEHOLDER.fullmatch(match[1]):
            yield "password"
    if PRIVATE_KEY.search(folded):
        yield "private-key"


def check(text: str, profile: Profile) -> set[str]:
    found = set()
    for form in forms(text):
        folded = fold(form)
        found.update(own_values(folded, profile))
        found.update(by_type(folded))
    return found
