"""Ausgelagert aus cv_parser.py (Dateigröße); cv_parser importiert alles wieder, Aufrufer bleiben gleich."""

from __future__ import annotations
import re
from core.config import LanguageEntry
from core.cv_sections import is_heading_value as _is_heading_value
from core.cv_parser_sections import LicenceReading, _KNOWN_LANGUAGES, _LEVEL, _LICENSE_DISPLAY_ORDER, _LICENSE_E_VARIANT, _SOFT_SKILL_COMPOUND, _evidence_using_licence_words, _flat_licence_tokens, _known_software_token_match, _looks_like_soft_skill, _looks_like_software, _one_digit, _order_license_codes, _single_char_fragment, _soft_skill_hint_match, _strip_software_proficiency, is_known_language_name


def read_driving_classes(raw: str | list | None) -> LicenceReading:
    """Normalise stored licence values for every reader.

    Accepts a list of sourced entries, a list of strings, or one string.
    Known classes are deduplicated and ordered. Unknown phrases stay verbatim
    (``B96``, ``Klasse 3``, ``CE 95``). A lone ``E`` is appended to ``B``, ``C``,
    ``C1``, ``D`` or ``D1`` directly before it, and that base stays.
    ``[B, E]`` is therefore ``B, BE``. A lone ``E`` with no such base is dropped,
    the same way a digit is dropped. A ``1`` directly after ``C`` or ``D``
    rebuilds ``C1`` or ``D1``; ``[C, 1, E]`` rebuilds the single class ``C1E``.
    ``A`` before ``1`` or ``2`` rebuilds ``A1`` or ``A2``. ``A`` before ``M``
    rebuilds ``AM``. When the list contains a one-digit remnant, a bare ``A``,
    ``C`` or ``D`` without that following digit is uncertain: it is not a
    display class, not a match and not letter evidence. A multi-digit token
    such as ``95`` does not make ``C`` uncertain. Pure digits never become
    their own class. ``CE 95`` is not rebuilt from leftover ``9`` and ``5``.

    Does not mutate ``raw`` and does not write the profile file.
    """
    tokens = _flat_licence_tokens(raw)
    if not tokens:
        return LicenceReading([], [], [], False)
    known = set(_LICENSE_DISPLAY_ORDER)
    has_digits = any(_one_digit(token) for token in tokens)
    recovered = any(_single_char_fragment(token) for token in tokens)
    recognised: list[str] = []
    recognised_direct: list[bool] = []
    unknown: list[str] = []
    seen_unknown: set[str] = set()
    uncertain: list[str] = []
    seen_uncertain: set[str] = set()
    previous: int | None = None

    def add_unknown(text: str) -> None:
        nonlocal previous
        key = text.casefold()
        if key not in seen_unknown:
            seen_unknown.add(key)
            unknown.append(text)
        previous = None

    def add_uncertain(code: str) -> None:
        nonlocal previous
        if code not in seen_uncertain:
            seen_uncertain.add(code)
            uncertain.append(code)
        previous = None

    stored_exact: set[str] = set()
    for token in tokens:
        if _single_char_fragment(token) or token.isdigit():
            continue
        folded = token.upper()
        stored_exact.add(folded if folded in known else token)

    i = 0
    while i < len(tokens):
        text = tokens[i]
        folded = text.upper()
        if folded.isdigit():
            previous = None
            i += 1
            continue
        if folded == "E":
            base = recognised[previous] if previous is not None else ""
            variant = _LICENSE_E_VARIANT.get(base)
            if variant and previous is not None:
                if recognised_direct[previous]:
                    recognised.append(variant)
                    recognised_direct.append(False)
                else:
                    # Fragments of one old token, such as C + 1 + E → C1E.
                    recognised[previous] = variant
                previous = None
            else:
                # A lone E with no base is a fragment, not a class.
                previous = None
            i += 1
            continue
        if folded == "M":
            previous = None
            i += 1
            continue
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        after = tokens[i + 2] if i + 2 < len(tokens) else ""
        if folded == "A" and nxt in {"1", "2"}:
            recognised.append(f"A{nxt}")
            recognised_direct.append(False)
            previous = None
            i += 2
            continue
        if folded == "A" and nxt.upper() == "M":
            recognised.append("AM")
            recognised_direct.append(False)
            previous = None
            i += 2
            continue
        if folded == "A" and has_digits:
            add_uncertain("A")
            i += 1
            continue
        if folded in {"C", "D"} and nxt == "1":
            code = f"{folded}1E" if after.upper() == "E" else f"{folded}1"
            recognised.append(code)
            recognised_direct.append(False)
            previous = None if code.endswith("E") else len(recognised) - 1
            i += 3 if code.endswith("E") else 2
            continue
        if folded in {"C", "D"} and has_digits:
            add_uncertain(folded)
            # The trailer fragment belonged to the class we will not assert.
            if i + 1 < len(tokens) and tokens[i + 1].upper() == "E":
                i += 2
            else:
                i += 1
            continue
        if folded in known:
            recognised.append(folded)
            recognised_direct.append(True)
            previous = len(recognised) - 1 if folded in _LICENSE_E_VARIANT else None
            i += 1
            continue
        add_unknown(text)
        i += 1

    display = _order_license_codes(recognised) + unknown
    if recovered:
        evidence = [code for code in display if code in stored_exact]
    else:
        # Display stays the stored phrase. Evidence uses the shared licence
        # words, so „Führerscheinklasse C“ and „Klassen B und C“ yield classes.
        evidence = _evidence_using_licence_words(display)
    return LicenceReading(display, evidence, uncertain, recovered)


def driving_classes_for_display(raw: str | list | None) -> list[str]:
    """Display classes from :func:`read_driving_classes`. Does not write the file."""
    return read_driving_classes(raw).display


def _normalize_lang_level(level: str, meta: str = "", full_line: str = "") -> str:
    level = (level or "").strip()
    meta = (meta or "").strip()
    blob = f"{meta} {level} {full_line}"
    cefr = re.findall(r"\b([ABC][12])\b", blob, re.I)
    low = blob.lower()
    native = (
        "muttersprach" in low
        or "mother tongue" in low
        or "maternal language" in low
        or "langue maternelle" in low
        or "langue natale" in low
        or "moedertaal" in low
        or "lingua materna" in low
        or "língua materna" in low
        or "mammesprooch" in low
        or "ojczysty" in low
        or "modersmål" in low
        or "modersmal" in low
        or "materni jezik" in low
        or "materinski jezik" in low
        or "rodilý mluvčí" in low
        or "rodily mluvci" in low
        or re.search(r"\bnative(?:\s+speaker)?\b", low)
    )
    # Teamlead 19.10.2026: „Muttersprache (C2)“ keeps the native class next to
    # the CEFR level; C2 alone is never native for the cover guard.
    # Only with C2 (native and below C2 contradict) and never when the native
    # wording names another language („Englisch C2 (Muttersprache: Deutsch)“).
    if cefr:
        level_c = cefr[-1].upper()
        named = re.search(
            r"(?:muttersprach\w*|native(?:\s+speaker)?|mother\s+tongue)\s*(?:[:=\-–—]|ist|is)?\s*([a-zäöüß]+)", low
        )
        other = bool(named and named.group(1) in _KNOWN_LANGUAGES)
        return f"native ({level_c})" if native and level_c == "C2" and not other else level_c
    if native:
        return "native"
    if re.fullmatch(r"[ABC][12]", level, re.I):
        return level.upper()
    return level


def classify_non_language_token(value: str) -> str:
    """Route a non-language token to software | skill | certificate | uncertain."""
    text = (value or "").strip()
    if not text:
        return "uncertain"
    # Tool + proficiency ("SAP MM - Grundlagen") under a mixed block → software.
    stripped = _strip_software_proficiency(text)
    if stripped != text and (len(stripped) >= 2):
        if _looks_like_software(stripped) or _known_software_token_match(stripped.lower()) or (
            # Unknown tools under proficiency syntax still look like software,
            # not certificates — never default proficiency lines to certs.
            not _looks_like_soft_skill(stripped)
            and not re.search(r"(?i)\b(zertifikat|certificate|weiterbildung|schulung)\b", stripped)
        ):
            return "software"
    # CamelCase / PascalCase product names (RStudio, PostgreSQL, NetSuite).
    if re.search(r"[a-z][A-Z]", text) or re.search(r"[A-Z]{2,}[a-z]", text):
        if not _looks_like_soft_skill(text):
            return "software"
    if _looks_like_software(text):
        return "software"
    low = text.lower()
    # Continuing education / compliance / methodology → certificates
    # (checked before soft-skill compounds so "Lean Management" is Weiterbildung).
    if any(
        hint in low
        for hint in (
            "lean",
            "six sigma",
            "datenschutz",
            "dsgvo",
            "gdpr",
            "zertifikat",
            "certificate",
            "weiterbildung",
            "schulung",
            "seminar",
            "ihk",
            "iso ",
            "first aid",
            "ersthelfer",
            "staplerschein",
            "beschwerdemanagement",
            "arbeitssicherheit",
        )
    ):
        return "certificate"
    if _looks_like_soft_skill(text):
        return "skill"
    # Bare product tokens (CRM, SAP, …). Multi-word competencies that merely
    # mention a product category stay skills ("CRM administration").
    if _known_software_token_match(low) or re.search(r"\b(bi|erp|crm|sap|datev)\b", low):
        if " " in low and re.search(
            r"\b(administration|management|support|analysis|mapping|communication|"
            r"success|reporting|fulfililment|fulfillment)\b",
            low,
        ):
            return "skill"
        return "software"
    # Competency-like single phrases (no year, no cert keyword) → skill, not cert.
    if 3 <= len(text) <= 60 and (
        " " not in text or (text.count(" ") <= 2 and not re.search(r"\d{4}", text))
    ):
        if not re.search(r"(?i)\b(zertifikat|certificate|certification)\b", text):
            # Prefer skill for compound fachkompetenz-style tokens.
            if _soft_skill_hint_match(low) or _SOFT_SKILL_COMPOUND.search(low):
                return "skill"
            # Plain lowercase/title single tokens under a skills section are skills;
            # mixed alphanumeric product codes stay uncertain/software.
            if re.fullmatch(r"[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß\-/]{2,}", text):
                if text[0].isupper() and text[1:].islower():
                    return "skill"
    # Do NOT default unknown tokens to certificates — that caused mass FPs
    # when software/skills leaked into a languages section.
    return "uncertain"


def _parse_one_language(chunk: str) -> LanguageEntry | None:
    line = chunk.strip().strip("•-–—*· ")
    if not line or _is_heading_value(line):
        return None
    # Bare CEFR token without a language name — never invent "C"/"B"/"A".
    if re.fullmatch(r"[ABC][12]", line, re.I):
        return None

    m = re.match(
        r"^(?P<lang>[^\W\d_](?:[^\W\d_]|[\-/'])*)\s*"
        r"(?:[–\-—|:]\s*)?(?P<body>.+)?$",
        line,
        re.I | re.UNICODE,
    )
    if m:
        lang = m.group("lang").strip(" :")
        body = (m.group("body") or "").strip()
        # "C1" splits as lang=C body=1 — reject single-letter fake languages.
        if re.fullmatch(r"[ABC]", lang, re.I) and re.fullmatch(r"[12]", body or ""):
            return None
        # Multi-word non-languages ("Lean Management", "Power BI") must not
        # collapse to the first token ("Lean", "Power").
        if body and not re.fullmatch(
            r"(?:[ABC][12]|Muttersprache|Muttersprachler(?:in)?|native(?:\s+speaker)?|"
            r"mother\s+tongue|maternal\s+language|"
            r"langue\s+maternelle|langue\s+natale|moedertaal|"
            r"l[ií]ngua\s+materna|mammesprooch|ojczysty|modersm[aå]l|"
            r"materni\s+jezik|materinski\s+jezik|"
            r"rodil[yý]\s+mluv[cč][ií]|"
            r"fließend|fliesend|gut|grundkenntnisse|verhandlungssicher).*$",
            body,
            re.I,
        ):
            # Likely "Name Level" only when body is a level phrase; otherwise
            # treat the whole line as a candidate below.
            if not is_known_language_name(lang):
                return None
        if lang and not _is_heading_value(lang):
            if not is_known_language_name(lang):
                return None
            level = _normalize_lang_level(body, full_line=line)
            if level or body:
                return LanguageEntry(language=lang, level=level)
            # Bare language name on its own line (level may follow/precede).
            if re.fullmatch(r"[^\W\d_](?:[^\W\d_]|[\-/']){1,}", lang, re.UNICODE):
                return LanguageEntry(language=lang, level="")
    level_m = _LEVEL.search(line)
    if level_m:
        lang = line[: level_m.start()].strip(" -–—|():")
        if lang and not _is_heading_value(lang) and is_known_language_name(lang):
            return LanguageEntry(
                language=lang,
                level=_normalize_lang_level(level_m.group(1), full_line=line),
            )
    # Whole-line known language without separators.
    if is_known_language_name(line) and not _LEVEL.search(line):
        # Prefer canonical first token capitalization from the line itself.
        return LanguageEntry(language=line.strip(), level="")
    return None
