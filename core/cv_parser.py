"""Structured German/English CV profile parsing.

Text extraction: ``core.cv_extract``. Section headings/split: ``core.cv_sections``.
This module never invents qualifications that are not present in the text. No paid AI.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from core.config import (
    CertificateEntry,
    LanguageEntry,
    QualificationsConfig,
    parse_qualifications,
)
from core.cv_sections import (
    is_document_title as _is_document_title,
    is_heading as _is_heading,
    is_heading_value as _is_heading_value,
    normalize_bullet as _normalize_bullet,
    split_named_sections as _split_named_sections,
)
from core.cv_parser_sections import (  # noqa: F401  (ausgelagert, Namen bleiben hier erreichbar)
    LicenceReading,
    MISSING_IN_DOCUMENT,
    _ABSCHLUSS,
    _AMBIGUOUS_LICENCE_CEFR,
    _BARE_PROFICIENCY,
    _CAREER_BREAK,
    _CITY_CHARS,
    _CITY_ONLY,
    _COUNTRY_INLINE,
    _COUNTRY_TOKEN,
    _DATE,
    _DATE_ONLY_LINE,
    _DEGREE_HINT,
    _DOB,
    _EDU_LINE_HINT,
    _END,
    _HEADING_LINE,
    _HYPHEN_KEEPS_CLASS,
    _KNOWN_LANGUAGES,
    _KNOWN_SOFTWARE_TOKENS,
    _LEADING_CLASS_PREFIX,
    _LEVEL,
    _LICENCE_CLASS_CODES,
    _LICENCE_CONTEXT,
    _LICENCE_LINE,
    _LICENSE_CLASS,
    _LICENSE_DELIM_SPLIT,
    _LICENSE_DISPLAY_ORDER,
    _LICENSE_E_VARIANT,
    _MONTH,
    _NAME_RE,
    _PERIOD,
    _POSTAL_AT_CH,
    _POSTAL_DE,
    _POSTAL_LU,
    _POSTAL_NL,
    _POSTAL_PL,
    _POSTAL_SPACED,
    _POSTAL_UK_IE,
    _QUAL_START,
    _RECOGNISED_LICENCE_CLASSES,
    _SINCE,
    _SINCE_INLINE,
    _SOFTWARE_PROFICIENCY,
    _SOFT_SKILL_COMPOUND,
    _SOFT_SKILL_HINTS,
    _STREET_OPT,
    _apply_postal_match,
    _as_sequence,
    _classes_spelled_after_licence_words,
    _clean_street_fragment,
    _contains_name,
    _evidence_using_licence_words,
    _extract_personal_from_lines,
    _flat_licence_tokens,
    _inline_licence_mentions,
    _is_career_break_line,
    _iter_licence_classes,
    _join_software_wrap_lines,
    _known_software_token_match,
    _licence_class_tail_rejects,
    _license_chunks,
    _looks_like_certificate_line,
    _looks_like_non_software_dump,
    _looks_like_soft_skill,
    _looks_like_software,
    _match_postal_line,
    _maybe_fill_country_from_line,
    _norm_simple,
    _one_digit,
    _order_license_codes,
    _parse_certificates,
    _parse_education,
    _parse_experience,
    _parse_personal_header,
    _single_char_fragment,
    _soft_skill_hint_match,
    _split_education_and_experience_body,
    _split_kenntnisse_list_items,
    _split_language_chunks,
    _split_licence_text,
    _strip_software_proficiency,
    field_confidence,
    is_known_language_name,
    leading_driving_class,
    licence_class_tokens,
    logger,
    normalize_driving_license,
)
from core.cv_parser_qualifications import (  # noqa: F401  (ausgelagert, Namen bleiben hier erreichbar)
    _normalize_lang_level,
    _parse_one_language,
    classify_non_language_token,
    driving_classes_for_display,
    read_driving_classes,
)


def _parse_languages(body: str) -> list[LanguageEntry]:
    results: list[LanguageEntry] = []
    pending_level: str | None = None
    for raw in body.splitlines():
        line = _normalize_bullet(raw)
        if not line:
            continue
        # Licence / mobility lines in mixed language sections are not languages.
        if re.match(
            r"(?i)^(führerschein|fuehrerschein|fahrerlaubnis|driving\s+licen)",
            line,
        ):
            pending_level = None
            continue
        # Orphan CEFR token on its own line — attach to the next language name.
        if re.fullmatch(r"[ABC][12]", line, re.I):
            pending_level = line.upper()
            continue
        for chunk in _split_language_chunks(line):
            amp = re.match(
                r"^(?P<langs>.+?)\s*[–\-—|:]\s*(?P<level>"
                r"[ABC][12]|Muttersprache|native(?:\s+speaker)?|"
                r"langue\s+maternelle|moedertaal|mother\s+tongue"
                r")\s*$",
                chunk,
                re.I,
            )
            if amp and ("&" in amp.group("langs") or " und " in amp.group("langs").lower()):
                level = _normalize_lang_level(amp.group("level"), full_line=chunk)
                parts = re.split(r"\s*(?:&| und )\s*", amp.group("langs"), flags=re.I)
                for part in parts:
                    name = re.sub(r"\(.*?\)", "", part).strip(" -–—|:")
                    if name and not _is_heading_value(name):
                        results.append(LanguageEntry(language=name, level=level))
                pending_level = None
                continue
            entry = _parse_one_language(chunk)
            if entry:
                if pending_level and not (entry.level or "").strip():
                    entry = LanguageEntry(language=entry.language, level=pending_level)
                    pending_level = None
                elif entry.level:
                    pending_level = None
                results.append(entry)
    seen: set[str] = set()
    unique: list[LanguageEntry] = []
    for item in results:
        key = item.normalized_key()
        if key and key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def _accept_software_item(item: str, *, had_proficiency: bool = False) -> bool:
    """Keep only tool-like values under a software section."""
    text = (item or "").strip()
    if not text or _looks_like_non_software_dump(text):
        return False
    # Bare year/version fragments from wrap splits ("365") are not products.
    if re.fullmatch(r"\d{2,4}", text):
        return False
    if _parse_one_language(text) is not None:
        return False
    kind = classify_non_language_token(text)
    if kind == "software":
        return True
    if kind == "certificate":
        return False
    # Proficiency-marked lines ("Revit - Basis") are tools even when the bare
    # name looks like a TitleCase skill token after stripping.
    if had_proficiency and 2 <= len(text) <= 60:
        return True
    # Multi-word English product names (Solid Edge, Trimble Business Center).
    if " " in text and not re.search(r"[äöüß]", text.lower()) and not _looks_like_soft_skill(text):
        return True
    # Single Latin TitleCase product token (Revit, Citavi, Notion) — not German
    # morphology skills (-ung/-keit/-schaft). Long -tion nouns (Organisation, …)
    # stay rejected; short product names ending in "tion" (Notion) are kept.
    if re.fullmatch(r"[A-Z][A-Za-z0-9+\-.]{1,30}", text):
        if re.search(r"(?i)(ung|keit|schaft)$", text):
            return False
        if re.search(r"(?i)tion$", text) and (
            len(text) >= 10 or _looks_like_soft_skill(text)
        ):
            return False
        return True
    if kind == "skill":
        return False
    # Under an explicit software section, keep remaining product-like unknowns.
    if _looks_like_software(text) or _known_software_token_match(text.lower()):
        return True
    if re.search(r"[a-z][A-Z]|\d", text):
        return True
    # Single TitleCase German/NL/FR noun → skill leak, not software.
    if re.fullmatch(r"[A-ZÀ-ÖØ-ÞÄÖÜ][a-zà-öø-ÿäöüß'’\-/]{2,}", text):
        return False
    # Multi-word prose with spaces and no product signal → reject.
    if " " in text and not re.search(r"[A-Z]{2,}|\d", text):
        return False
    return True


def _parse_software(body: str) -> list[str]:
    items: list[str] = []
    raw_lines = [_normalize_bullet(raw) for raw in body.splitlines()]
    raw_lines = [ln for ln in raw_lines if ln]
    for line in _join_software_wrap_lines(raw_lines):
        if not line or _is_heading_value(line):
            continue
        # Strip section-style labels pasted into a body line.
        line = re.sub(
            r"(?i)^(software|edv|it|tools|programme|anwendungen|logiciels|outils)\s*:\s*",
            "",
            line,
        ).strip()
        if not line:
            continue
        # Skip licence / mobility fragments accidentally mixed in.
        if re.match(r"(?i)^(führerschein|fuehrerschein|driving\s+licen)", line):
            continue
        if _looks_like_non_software_dump(line):
            continue
        # "LibreOffice Calc - Grundlagen" → name only (level is not the product).
        had_prof = _strip_software_proficiency(line) != line
        line = _strip_software_proficiency(line)
        if not line:
            continue
        m = re.match(r"^(?P<head>MS Office)\s*\((?P<inner>.+)\)$", line, re.I)
        if m:
            items.append(m.group("head"))
            inner = m.group("inner")
            chunks = re.split(r"\s*/\s*|,", inner)
            for chunk in chunks:
                chunk = chunk.strip()
                if not chunk:
                    continue
                if "excel" in chunk.lower():
                    items.append(
                        "Excel – fortgeschritten"
                        if "fortgeschritten" in chunk.lower() or "fortgeschritten" in inner.lower()
                        else "Excel"
                    )
                elif "word" in chunk.lower():
                    items.append("Word")
                else:
                    items.append(chunk)
            continue
        # Split on comma/pipe OR spaced slash lists — keep S/4HANA intact
        # (no spaces around the product slash).
        if re.search(r"[,|]|\s/\s", line) and not re.search(r"\(.+(?:[,|]|\s/\s).+\)", line):
            for part in re.split(r"\s*[,|]\s*|\s/\s", line):
                part_had = _strip_software_proficiency(part.strip()) != part.strip()
                part = _strip_software_proficiency(part.strip())
                if (
                    part
                    and not _is_heading_value(part)
                    and _accept_software_item(part, had_proficiency=part_had or had_prof)
                ):
                    items.append(part)
            continue
        paren = re.match(r"^(?P<desc>.+?)\s*\((?P<name>[^)]+)\)\s*$", line)
        if paren and len(paren.group("name")) < 40:
            # Keep a single canonical entry (name / description). Do NOT also
            # append the bare name — that creates ZA Office duplicates.
            cand = f"{paren.group('name').strip()} / {paren.group('desc').strip()}"
            if _accept_software_item(cand, had_proficiency=had_prof) or _accept_software_item(
                paren.group("name").strip(), had_proficiency=had_prof
            ):
                items.append(cand)
            continue
        if _accept_software_item(line, had_proficiency=had_prof):
            items.append(line)
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in items:
        key = item.lower()
        if key in seen:
            continue
        if item.lower() == "excel" and any(
            "excel" in c.lower() and "fortgeschritten" in c.lower() for c in items
        ):
            continue
        seen.add(key)
        cleaned.append(item)
    # Drop bare names that are already covered by a richer "Name / Desc" entry.
    richer_prefixes = set()
    for item in cleaned:
        if " / " in item:
            richer_prefixes.add(item.split(" / ", 1)[0].strip().lower())
    cleaned = [
        item
        for item in cleaned
        if (" / " in item) or (item.lower() not in richer_prefixes)
    ]
    return cleaned


def _parse_driving(body: str, *, section_context: bool = False) -> list[str]:
    """Extract licence class tokens only — never return raw body lines as licences.

    Accepts:
    * labelled phrases via ``_inline_licence_mentions`` (``Führerschein: B``)
    * bare class-token lists (``B, BE``) whose residual text is empty after
      removing known class tokens and licence keywords
    * under an explicit licence *section* (``section_context=True``), bare
      ambiguous tokens like ``C1`` / ``B1`` that would otherwise look like CEFR

    Language lines (``Englisch: B2``), software, skills, or headings never
    become licence values — that was the MH licence-blob failure mode.
    """
    lines = [_normalize_bullet(raw) for raw in body.splitlines() if _normalize_bullet(raw)]
    found: list[str] = []
    for line in lines:
        if _is_heading_value(line):
            continue
        # Language lines under composite "Sprachen & Fahrerlaubnis" must never
        # become licences (Türkisch→T, Dänisch→D false positives).
        if _parse_one_language(line) is not None:
            continue
        labelled = _inline_licence_mentions(line)
        if labelled:
            found.extend(labelled)
            continue
        probe = line
        if section_context and not _LICENCE_CONTEXT.search(line):
            # Section heading already established licence context.
            probe = f"Führerschein {line}"
        codes = normalize_driving_license(probe)
        if not codes:
            continue
        remainder = _LICENSE_CLASS.sub(" ", line)
        remainder = _LICENCE_CONTEXT.sub(" ", remainder)
        remainder = re.sub(r"[\s,;/&\-:·•]+", "", remainder)
        if remainder and not section_context:
            # Leftover words → not a pure licence list (e.g. "Englisch: B2").
            continue
        if remainder and section_context:
            # Under a licence heading still reject language/software sentences.
            if _parse_one_language(line) is not None:
                continue
            if len(remainder) > 3 and not re.fullmatch(r"[A-Z0-9]+", remainder, re.I):
                continue
        found.extend(codes)
    return list(dict.fromkeys(found))


def _parse_skills(body: str) -> list[str]:
    skills: list[str] = []
    # Employment / education lines that leaked into a Kenntnisse body.
    _EMP_LEAK = re.compile(
        r"(?i)^(?:"
        r"\d{1,2}/\d{4}\s*[-–]"  # 01/2018 - …
        r"|\d{4}\s*[-–]\s*(?:\d{4}|heute|ohne)"  # 2011 - 2014
        r"|.+\|\s*.+\|\s*.+"  # date|role|company style
        r")"
    )
    _NOISE_TOKEN = re.compile(
        r"(?i)^(?:"
        r"\d{1,2}"  # bare month
        r"|\d{4}"  # bare year
        r"|in|heute|praxis|bildungsweg|stationen|werdegang"
        r")$"
    )
    for raw in body.splitlines():
        line = _normalize_bullet(raw)
        if not line or _is_heading_value(line) or _is_heading(line):
            continue
        # Prefixed multi-category lines under Kenntnisse are handled elsewhere.
        if re.match(
            r"(?i)^(software|edv|it|tools|fachkenntnisse|hard\s*skills|soft\s*skills|"
            r"zertifikate|certificates|führerschein|fuehrerschein|driving\s+licen|"
            r"berufswunsch|ziel|target\s*role|languages?|sprachen)\s*:",
            line,
        ):
            continue
        # Reject employment/education leak lines BEFORE middot→pipe conversion
        # (otherwise "A • B • C" becomes pipe-separated and false-matches EMP_LEAK).
        if _EMP_LEAK.match(line):
            continue
        if re.search(r"(?i)\b(gmbh| ug| ag| kg|e\.?\s*v\.?|mbh)\b", line) and re.search(
            r"\d{4}", line
        ):
            continue
        # PDF extraction sometimes replaces middle-dots with control chars.
        line = re.sub(r"[\x00-\x1f\x7f•·∙⋅]+", "|", line)
        # Skip long prose / project descriptions
        if len(line) > 120 and not re.search(r"[,;|/]", line):
            continue
        # Licence lines belong in driving_license, not skills.
        if _LICENCE_LINE.match(line):
            continue
        # CEFR / native language lines under bare "Kenntnisse" belong in languages.
        if _LEVEL.search(line) and _parse_one_language(line) is not None:
            continue
        # "Deutsch: Muttersprache" style without relying solely on _LEVEL.
        if _parse_one_language(line) is not None:
            continue
        # Prefer semicolon/comma splits; keep "/" inside product names (S/4HANA)
        # but still split role forms like "Praktikant/in" only when not a tool line.
        if re.search(r"[,;|]", line):
            parts = re.split(r"\s*[,;|]\s*", line)
        elif re.search(r"(?i)\b(praktikant|aushilfe|mitarbeiter)/in\b", line):
            parts = re.split(r"/", line)
        else:
            parts = [line]
        for part in parts:
            part = part.strip(" .")
            if not part or _is_heading_value(part) or len(part) >= 80:
                continue
            if _NOISE_TOKEN.match(part):
                continue
            if _LICENCE_LINE.match(part):
                continue
            if _LEVEL.search(part) and _parse_one_language(part) is not None:
                continue
            if _parse_one_language(part) is not None:
                continue
            # Company-like leftovers
            if re.search(r"(?i)\b(gmbh| ug\b| ag\b| kg\b|e\.?\s*v\.?)\b", part):
                continue
            skills.append(part)
    return list(dict.fromkeys(skills))


def _route_labeled_kenntnisse_lines(body: str) -> dict[str, list]:
    """Split compact 'Kenntnisse' blocks with labeled lines into categories.

    General pattern (not fixture-specific):
      Software: DATEV, Jira
      Fachkenntnisse: …
      Zertifikate: …
      Führerschein: B
      Berufswunsch: …   (ignored for employment — future intent only)
      Deutsch: Muttersprache
    """
    out: dict[str, list] = {
        "skills": [],
        "software": [],
        "certificates": [],
        "languages": [],
        "licenses": [],
        "target_role": [],
    }
    pending_bucket: str | None = None
    for raw in (body or "").splitlines():
        line = _normalize_bullet(raw)
        if not line:
            continue
        # Continuation of a previous labeled list ending with a comma.
        if pending_bucket and not re.match(
            r"(?i)^(software|edv|it|tools|programme|fachkenntnisse|hard\s*skills|soft\s*skills|"
            r"kompetenzen|zertifikate|certificates|führerschein|fuehrerschein|"
            r"driving\s+licen|berufswunsch|ziel|sprachen|languages?)\s*:",
            line,
        ):
            items = _split_kenntnisse_list_items(line.rstrip(","))
            if pending_bucket == "languages":
                for item in items:
                    lang = _parse_one_language(item)
                    if lang is not None:
                        out["languages"].append(lang)
            else:
                if (
                    items
                    and out[pending_bucket]
                    and out[pending_bucket][-1].lower()
                    in {
                        "handwerkliches",
                        "technisches",
                        "kaufmännisches",
                        "kaufmaennisches",
                        "erste",
                    }
                    and " " not in items[0]
                ):
                    out[pending_bucket][-1] = f"{out[pending_bucket][-1]} {items[0]}"
                    items = items[1:]
                # "Microsoft" + "365, …" wrap under labeled Software: lines.
                if (
                    items
                    and pending_bucket == "software"
                    and out[pending_bucket]
                    and out[pending_bucket][-1].lower()
                    in {"microsoft", "adobe", "google", "ms office", "office"}
                    and re.match(r"^\d{2,4}\b", items[0])
                ):
                    out[pending_bucket][-1] = f"{out[pending_bucket][-1]} {items[0]}"
                    items = items[1:]
                # Drop bare version fragments that still slip through.
                if pending_bucket == "software":
                    items = [it for it in items if not re.fullmatch(r"\d{2,4}", it.strip())]
                out[pending_bucket].extend(items)
            pending_bucket = pending_bucket if line.rstrip().endswith(",") else None
            continue
        pending_bucket = None
        m = re.match(r"(?i)^(software|edv|it[- ]?kenntnisse|tools|programme)\s*:\s*(.+)$", line)
        if m:
            items = _split_kenntnisse_list_items(m.group(2).rstrip(","))
            out["software"].extend(items)
            if line.rstrip().endswith(",") or (
                items
                and items[-1].lower()
                in {
                    "handwerkliches",
                    "technisches",
                    "microsoft",
                    "adobe",
                    "sap",
                    "siemens",
                    "unreal",
                }
            ):
                pending_bucket = "software"
            continue
        m = re.match(r"(?i)^(fachkenntnisse|hard\s*skills|soft\s*skills|kompetenzen)\s*:\s*(.+)$", line)
        if m:
            items = _split_kenntnisse_list_items(m.group(2).rstrip(","))
            out["skills"].extend(items)
            if line.rstrip().endswith(",") or (
                items
                and items[-1].lower()
                in {
                    "handwerkliches",
                    "technisches",
                    "kaufmännisches",
                    "kaufmaennisches",
                    "erste",
                }
            ):
                pending_bucket = "skills"
            continue
        m = re.match(
            r"(?i)^(zertifikate|certificates?|certificaten|certificats?|weiterbildungen?)\s*:\s*(.+)$",
            line,
        )
        if m:
            items = _split_kenntnisse_list_items(m.group(2).rstrip(","))
            out["certificates"].extend(items)
            if line.rstrip().endswith(","):
                pending_bucket = "certificates"
            continue
        m = re.match(
            r"(?i)^(führerschein|fuehrerschein|driving\s+licen[cs]e?|"
            r"rijbewijs|permis\s+de\s+conduire)\s*:\s*(.+)$",
            line,
        )
        if m:
            out["licenses"].extend(_inline_licence_mentions(m.group(0)) or _parse_driving(m.group(2)))
            continue
        m = re.match(r"(?i)^(berufswunsch|ziel(?:beruf)?|target\s*role|desired\s*role)\s*:\s*(.+)$", line)
        if m:
            role = m.group(2).strip()
            if role:
                out["target_role"].append(role)
            continue
        # Language lines "Deutsch: Muttersprache" / "Englisch: A2"
        lang = _parse_one_language(line)
        if lang is not None:
            out["languages"].append(lang)
            continue
    for k, vals in list(out.items()):
        if k == "languages":
            continue
        out[k] = list(dict.fromkeys(vals))
    return out


def _parse_mixed_languages_tools_mobility(body: str) -> tuple[list[LanguageEntry], list[str], list[str]]:
    lang_lines: list[str] = []
    soft_lines: list[str] = []
    lic: list[str] = []
    for raw in body.splitlines():
        line = _normalize_bullet(raw)
        if not line:
            continue
        if re.match(r"(?i)^(führerschein|fuehrerschein|driving\s+licen)", line):
            lic.extend(_inline_licence_mentions(line))
            continue
        if _LEVEL.search(line) and re.search(r"[A-Za-zÄÖÜäöüß]{3,}", line):
            # Language-looking if CEFR/native tokens present and not pure tool list
            if not re.search(r"(?i)\b(excel|sap|outlook|teams|power\s*bi|jira)\b", line) or _LEVEL.search(line):
                # Prefer language parse when CEFR present with language names
                if re.search(
                    r"(?i)\b(deutsch|englisch|französisch|spanisch|türkisch|tschechisch|"
                    r"german|english|french|spanish|italian|arabic|dutch|polish)\b",
                    line,
                ):
                    lang_lines.append(line)
                    continue
        soft_lines.append(line)
    return _parse_languages("\n".join(lang_lines)), _parse_software("\n".join(soft_lines)), lic


def parse_cv_text(text: str) -> dict[str, Any]:
    """Heuristic extraction — never invents values not present in text."""
    empty = {
        "raw_text_preview": text[:2000],
        "skills": [],
        "software": [],
        "languages": [],
        "education": [],
        "work_experience": [],
        "certificates": [],
        "driving_license": [],
        "experience_lines": [],
        "emails": [],
        "phones": [],
        "personal": {},
        "uncertain": [],
        "uncertain_items": [],
        "confidence": {},
    }
    if not text.strip():
        empty["confidence"] = {
            k: MISSING_IN_DOCUMENT
            for k in (
                "skills",
                "software",
                "languages",
                "education",
                "work_experience",
                "certificates",
                "driving_license",
                "personal",
            )
        }
        return empty

    from core.text_normalize import extract_german_phones

    emails = re.findall(
        r"[A-Za-zÀ-ÖØ-öø-ÿÄÖÜäöüß0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
        text,
    )
    phones = extract_german_phones(text)
    sections = _split_named_sections(text)
    personal = _parse_personal_header(text, sections)
    if phones and not personal.get("phone"):
        personal["phone"] = phones[0]

    languages = _parse_languages(sections.get("languages", ""))
    # Composite / FR-NL mobility blocks also carry language rows.
    for extra_key in ("languages_tools_mobility", "skills", "profile", "software"):
        extra_langs = _parse_languages(sections.get(extra_key, ""))
        if extra_langs:
            known_l = {
                (lang.language.lower(), (lang.level or "").lower()) for lang in languages
            }
            for entry in extra_langs:
                key = (entry.language.lower(), (entry.level or "").lower())
                if key not in known_l:
                    languages.append(entry)
                    known_l.add(key)
    # Reclassify non-language lines that lived under Sprachen (Weiterbildung,
    # software, soft skills) — never leave Lean Management / Power BI as a language.
    # Licence lines stay out of certificates — they belong in driving_license.
    relocated_certs: list[CertificateEntry] = []
    relocated_skills: list[str] = []
    relocated_software: list[str] = []
    uncertain_tokens: list[str] = []
    languages_section_licences: list[str] = []
    for raw in (sections.get("languages") or "").splitlines():
        line = _normalize_bullet(raw)
        if not line or _is_heading_value(line) or _is_heading(line):
            continue
        if _LICENCE_LINE.match(line) or re.match(
            r"(?i)^(führerschein|fuehrerschein|fahrerlaubnis|driving\s+licen|"
            r"rijbewijs|permis\s+de\s+conduire)",
            line,
        ):
            languages_section_licences.extend(
                _inline_licence_mentions(line) or _parse_driving(line)
            )
            continue
        if _parse_one_language(line) is not None:
            continue
        # Ampersand language pairs already handled; skip orphan CEFR.
        if re.fullmatch(r"[ABC][12]", line, re.I):
            continue
        kind = classify_non_language_token(line)
        if kind == "software":
            relocated_software.append(_strip_software_proficiency(line))
        elif kind == "skill":
            relocated_skills.append(line)
        elif kind == "certificate":
            relocated_certs.append(CertificateEntry(name=line))
        else:
            uncertain_tokens.append(line)
            # Do not invent certificates from uncertain leftovers.
    # Drop any residual non-language entries that slipped past chunk parsing.
    languages = [lang for lang in languages if is_known_language_name(lang.language)]
    software = [
        s for s in _parse_software(sections.get("software", "")) if not _is_heading_value(s)
    ]
    if relocated_software:
        software = list(dict.fromkeys([*software, *relocated_software]))
    skills = _parse_skills(sections.get("skills", ""))
    if relocated_skills:
        skills = list(dict.fromkeys([*skills, *relocated_skills]))
    # Compact Kenntnisse blocks with "Software:" / "Fachkenntnisse:" / etc.
    routed = _route_labeled_kenntnisse_lines(sections.get("skills", ""))
    # Profile / "Weitere Angaben" often holds "Zertifikate: …" / "Certificates: …".
    routed_profile = _route_labeled_kenntnisse_lines(sections.get("profile", ""))
    for key in ("skills", "software", "certificates", "languages", "licenses", "target_role"):
        if routed_profile.get(key):
            routed[key] = list(dict.fromkeys([*(routed.get(key) or []), *routed_profile[key]]))
    if routed["software"]:
        software = list(dict.fromkeys([*software, *routed["software"]]))
    if routed["skills"]:
        skills = list(dict.fromkeys([*skills, *routed["skills"]]))
    if routed["languages"]:
        known_l = {(lang.language.lower(), (lang.level or "").lower()) for lang in languages}
        for entry in routed["languages"]:
            key = (entry.language.lower(), (entry.level or "").lower())
            if key not in known_l:
                languages.append(entry)
                known_l.add(key)
    routed_licenses = list(routed["licenses"])
    routed_cert_names = list(routed["certificates"])
    target_roles = list(routed["target_role"])
    # Strip leftover labeled lines that slipped into skills before routing.
    skills = [
        s
        for s in skills
        if not re.match(
            r"(?i)^(software|edv|fachkenntnisse|zertifikate|führerschein|berufswunsch)\s*:",
            s,
        )
    ]
    # Soft-skill lines under EDV/IT/"Weitere Kenntnisse" are rejected by
    # ``_accept_software_item`` and never reach the software list — always
    # recover them into skills (even when skills is already nonempty).
    soft_body = sections.get("software", "")
    recovered: list[str] = []
    for raw in soft_body.splitlines():
        line = _normalize_bullet(raw)
        if not line or _is_heading_value(line) or _is_heading(line):
            continue
        if _looks_like_non_software_dump(line):
            continue
        if _LEVEL.search(line) and _parse_one_language(line) is not None:
            continue
        # Proficiency-marked tool lines are software, never soft skills.
        if _strip_software_proficiency(line) != line:
            continue
        if _looks_like_software(line) and not _looks_like_soft_skill(line):
            continue
        if classify_non_language_token(line) == "software":
            continue
        parts = re.split(r"\s*[,;|/]\s*", line) if re.search(r"[,;|/]", line) else [line]
        for part in parts:
            part = part.strip(" .")
            if not part or len(part) > 80:
                continue
            if _looks_like_software(part) and not _looks_like_soft_skill(part):
                continue
            # Soft-skill phrases always; TitleCase fachkompetenz only when
            # skills was empty (avoid stealing product names like Revit).
            kind = classify_non_language_token(part)
            if _looks_like_soft_skill(part) or (not skills and kind == "skill"):
                recovered.append(part)
    if recovered:
        skills = list(dict.fromkeys([*skills, *recovered]))
        soft_drop = {s.lower() for s in recovered}
        # Remove recovered soft skills from software — keep all real tools,
        # including unknown product names (DocuWare, Microsoft 365, …).
        software = [s for s in software if s.lower() not in soft_drop]
    # Always strip soft-skill phrases that leaked into software and relocate them
    # into skills — even when the skills list is already nonempty.
    # Do NOT use classify==skill here: TitleCase product tokens (Revit, Ansys)
    # would be stolen from a confirmed software section.
    if software:
        relocated = [s for s in software if _looks_like_soft_skill(s)]
        software = [
            s
            for s in software
            if not _looks_like_soft_skill(s) and not _looks_like_non_software_dump(s)
        ]
        if relocated:
            skills = list(dict.fromkeys([*skills, *relocated]))
    # Inverse: tools/languages that leaked into skills after labeled-block parsing
    # (e.g. wrapped "Software: …,\nFigma" also seen by _parse_skills).
    if skills:
        kept_skills: list[str] = []
        for s in skills:
            lang_entry = _parse_one_language(s)
            if lang_entry is not None:
                key = (lang_entry.language.lower(), (lang_entry.level or "").lower())
                known_keys = {(lang.language.lower(), (lang.level or "").lower()) for lang in languages}
                if key not in known_keys:
                    languages.append(lang_entry)
                continue
            # Certificate fragments like bare "Sicherheitsunterweisung" — drop from
            # skills; the full "Role - Sicherheitsunterweisung" line is routed separately.
            if re.search(r"(?i)sicherheitsunterweisung", s) and len(s.split()) <= 4:
                continue
            if _looks_like_software(s) or classify_non_language_token(s) == "software":
                software.append(_strip_software_proficiency(s))
                continue
            kept_skills.append(s)
        soft_l = {x.lower() for x in software}
        skills = [s for s in kept_skills if s.lower() not in soft_l]
        software = list(
            dict.fromkeys(
                s for s in software if not _looks_like_non_software_dump(s)
            )
        )
    # Harvest language lines from remaining section bodies when Sprachen heading
    # was missing or multilingual (FR/NL) — never invent names not on a line.
    if True:
        harvest_bodies = [
            sections.get("general", ""),
            sections.get("profile", ""),
            sections.get("skills", ""),
            sections.get("software", ""),
            sections.get("languages_tools_mobility", ""),
        ]
        known_l = {
            (lang.language.lower(), (lang.level or "").lower()) for lang in languages
        }
        for body in harvest_bodies:
            for raw in (body or "").splitlines():
                line = _normalize_bullet(raw)
                if not line or _is_heading(line) or _is_heading_value(line):
                    continue
                entry = _parse_one_language(line)
                if entry is None:
                    continue
                key = (entry.language.lower(), (entry.level or "").lower())
                if key not in known_l:
                    languages.append(entry)
                    known_l.add(key)
    # Canonicalise software names: drop proficiency suffixes from every path.
    if software:
        software = list(
            dict.fromkeys(
                _strip_software_proficiency(s) for s in software if _strip_software_proficiency(s)
            )
        )
    # Drop wrap fragments ("Geschick") when a longer skill already contains them.
    if skills:
        lowered = [s.lower() for s in skills]
        skills = [
            s
            for s in skills
            if not any(
                s.lower() != t
                and (" " in t)
                and (s.lower() in t.split())
                for t in lowered
            )
        ]
    # Same for software product fragments ("S/4HANA" vs "SAP S/4HANA", "365" vs "Microsoft 365").
    # Require length >= 3 so single-letter tools like "R" are not dropped as substrings of
    # longer product names ("ProTool").
    if software:
        lowered = [s.lower() for s in software]
        software = [
            s
            for s in software
            if len(s.strip()) < 3
            or not any(
                s.lower() != t and s.lower() in t and len(s) + 2 <= len(t)
                for t in lowered
            )
        ]
    # Drop dangling compound heads that never got their noun (wrap leftovers).
    _DANGLING_SKILL_HEAD = frozenset(
        {
            "handwerkliches",
            "technisches",
            "kaufmännisches",
            "kaufmaennisches",
            "soziales",
            "erste",
        }
    )
    skills = [s for s in skills if s.lower() not in _DANGLING_SKILL_HEAD]
    # Bare orphan tails from wraps (only when clearly incomplete fragments).
    _DANGLING_SKILL_TAIL = frozenset({"geschick", "zeichnen", "hilfe", "portal", "365"})
    skills = [s for s in skills if s.lower() not in _DANGLING_SKILL_TAIL]
    # Bare "Kenntnisse" maps to skills — recover only CEFR/native language lines.
    known = {(lang.language.lower(), (lang.level or "").lower()) for lang in languages}
    for raw in sections.get("skills", "").splitlines():
        line = _normalize_bullet(raw)
        if not line or not _LEVEL.search(line):
            continue
        entry = _parse_one_language(line)
        if entry is None:
            continue
        key = (entry.language.lower(), (entry.level or "").lower())
        if key not in known:
            languages.append(entry)
            known.add(key)
    certificates = [
        c for c in _parse_certificates(sections.get("certificates", "")) if not _is_heading_value(c.name)
    ]
    if relocated_certs:
        existing = {c.name.lower() for c in certificates}
        for c in relocated_certs:
            if c.name.lower() not in existing:
                certificates.append(c)
                existing.add(c.name.lower())
    driving = _parse_driving(sections.get("license", ""), section_context=True)
    # Licence lines parked under Kenntnisse/Skills still count as driving licences.
    for raw in sections.get("skills", "").splitlines():
        line = _normalize_bullet(raw)
        if line and _LICENCE_LINE.match(line):
            for code in _inline_licence_mentions(line) or _parse_driving(line):
                if code not in driving:
                    driving.append(code)
    # Mixed "Sprachen & Fahrerlaubnis" bodies: harvest licences from language section.
    for code in languages_section_licences:
        if code not in driving:
            driving.append(code)
    for code in routed_licenses:
        if code not in driving:
            driving.append(code)
    if routed_cert_names:
        existing = {c.name.lower() for c in certificates}
        for name in routed_cert_names:
            nl = name.lower()
            if nl in existing:
                continue
            # Skip fragments already covered by a longer certificate name.
            if any(nl in ex or ex in nl for ex in existing if len(ex) >= 8):
                continue
            certificates.append(CertificateEntry(name=name))
            existing.add(nl)
    edu_body = sections.get("education", "")
    exp_body = sections.get("experience", "")
    combo = sections.get("education_and_experience", "")
    if combo:
        c_edu, c_exp, c_other = _split_education_and_experience_body(combo)
        edu_body = "\n".join(part for part in (edu_body, c_edu) if part)
        exp_body = "\n".join(part for part in (exp_body, c_exp) if part)
        if c_other:
            extra_soft = [
                s for s in _parse_software(c_other) if not _is_heading_value(s)
            ]
            if extra_soft:
                software = list(dict.fromkeys([*software, *extra_soft]))
    education, edu_certs = _parse_education(edu_body)
    # Safety net: never keep parental leave / unemployment as education.
    education = [
        e
        for e in education
        if not _is_career_break_line(e.qualification or "")
        and not _is_career_break_line(e.institution or "")
    ]
    career_notes: list[str] = []
    for raw in (sections.get("profile") or "").splitlines():
        line = _normalize_bullet(raw)
        if line and _is_career_break_line(line):
            career_notes.append(line)
    # Also scan full text for labeled career-break rows not under a profile heading.
    for raw in text.splitlines():
        line = _normalize_bullet(raw)
        if line and _is_career_break_line(line) and line not in career_notes:
            # Avoid pulling education/degree lines that merely mention a break keyword.
            if _DEGREE_HINT.search(line) and not re.search(
                r"(?i)^\d{2}/\d{4}\s*[–\-—]\s*\d{2}/\d{4}\s+\S+", line
            ):
                continue
            if _PERIOD.search(line) or re.match(r"^(?:19|20)\d{2}\b", line):
                career_notes.append(line)
    if edu_certs and not certificates:
        certificates.extend(edu_certs)
    elif edu_certs:
        existing = {c.name.lower() for c in certificates}
        for c in edu_certs:
            if c.name.lower() not in existing:
                certificates.append(c)
    experience = _parse_experience(exp_body)
    # Do not drop real jobs that share a title with Berufswunsch — only the
    # labeled intent line is excluded via Kenntnisse routing (target_role).

    if "languages_tools_mobility" in sections:
        m_langs, m_soft, m_lic = _parse_mixed_languages_tools_mobility(
            sections["languages_tools_mobility"]
        )
        if m_langs and not languages:
            languages = m_langs
        if m_soft and not software:
            software = m_soft
        if m_lic and not driving:
            driving = m_lic

    # Fallback: only explicit licence phrases — never scan CEFR from full text.
    if not driving:
        driving = _inline_licence_mentions(text)

    uncertain: list[str] = []
    if driving and not all(re.fullmatch(r"[A-Z0-9]{1,3}", d) for d in driving):
        uncertain.append("driving_license")
    if uncertain_tokens:
        uncertain.append("languages_reclassified")
        # Keep raw tokens visible for import review — never silent drop.
        result_uncertain_items = list(dict.fromkeys(uncertain_tokens))
    else:
        result_uncertain_items = []

    # Semantic confidence downgrades
    confidence = {
        "skills": field_confidence(skills),
        "software": field_confidence(software),
        "languages": field_confidence(languages),
        "education": field_confidence(education),
        "work_experience": field_confidence(experience),
        "certificates": field_confidence(certificates),
        "driving_license": field_confidence(driving),
        "personal": field_confidence(personal),
    }
    fn = (personal.get("first_name") or "").strip()
    ln = (personal.get("last_name") or "").strip()
    if fn and (_is_document_title(fn) or _is_heading_value(f"{fn} {ln}".strip()) or _is_document_title(f"{fn} {ln}")):
        confidence["personal"] = "low"
        uncertain.append("personal")
    for key in uncertain:
        if confidence.get(key) == "high":
            confidence[key] = "low"

    result = {
        "raw_text_preview": text[:2000],
        "skills": list(dict.fromkeys(skills)),
        "software": software,
        "languages": [
            {"language": lang.language, "level": lang.level, "source": "cv"}
            for lang in languages
        ],
        "education": [
            {
                "qualification": e.qualification,
                "institution": e.institution,
                "location": e.location,
                "start_date": e.start_date,
                "end_date": e.end_date,
                "completion_date": e.completion_date,
                "source": "cv",
            }
            for e in education
        ],
        "work_experience": [
            {
                "title": e.title,
                "company": e.company,
                "location": e.location,
                "start_date": e.start_date,
                "end_date": e.end_date,
                "responsibilities": e.responsibilities,
                "source": "cv",
            }
            for e in experience
        ],
        "certificates": [
            {"name": c.name, "issuer": c.issuer, "date": c.date, "source": "cv"}
            for c in certificates
        ],
        "driving_license": [{"value": d, "source": "cv"} for d in dict.fromkeys(driving)],
        "career_notes": list(dict.fromkeys(career_notes)),
        "experience_lines": [e.label() for e in experience],
        "emails": list(dict.fromkeys(emails)),
        "phones": list(dict.fromkeys(p.strip() for p in phones)),
        "personal": personal,
        "target_role": target_roles[0] if target_roles else "",
        "uncertain": uncertain,
        "uncertain_items": result_uncertain_items,
        "confidence": confidence,
    }
    return result


def parsed_to_qualifications(parsed: dict[str, Any]) -> QualificationsConfig:

    def _as_sourced(items: Any) -> list[dict[str, str]]:
        out = []
        for s in _as_sequence(items):
            if isinstance(s, dict):
                val = str(s.get("value") or s.get("name") or s.get("text") or "").strip()
                if val:
                    out.append({"value": val, "source": "cv"})
            elif str(s).strip():
                out.append({"value": str(s).strip(), "source": "cv"})
        return out

    return parse_qualifications(
        {
            "skills": _as_sourced(parsed.get("skills") or []),
            "software": _as_sourced(parsed.get("software") or []),
            # New imports persist this normalised list. A lone ``E`` after a
            # class with an E variant is stored together with that base class
            # (``[B, E]`` → ``B, BE``). This step does not undo an upstream
            # split of ``Klassen B und BE`` into ``[B, E]``; that stays with
            # the Data Engine. Unrecognised phrases such as ``Klasse 3`` and
            # ``CE 95`` are stored verbatim when they still reach this step.
            "driving_license": [
                {"value": code, "source": "cv"}
                for code in driving_classes_for_display(
                    _as_sequence(parsed.get("driving_license") or [])
                )
            ],
            "languages": _as_sequence(parsed.get("languages") or []),
            "education": parsed.get("education") or [],
            "work_experience": parsed.get("work_experience") or [],
            "certificates": parsed.get("certificates") or [],
        }
    )


def import_cv(
    path: Path,
    *,
    guenther_enabled: bool = False,
    manual_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Import CV via Docpick + sole production Qwen (no DET, no PHI_EXTRACT).

    ``guenther_enabled`` is accepted for old callers/configs but ignored.
    """
    from core.cv_intelligence import import_cv_canonical

    return import_cv_canonical(
        path,
        guenther_enabled=guenther_enabled,
        manual_profile=manual_profile,
    )
