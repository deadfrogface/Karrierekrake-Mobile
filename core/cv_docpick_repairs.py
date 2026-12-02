"""Ausgelagert aus cv_docpick_import.py (Dateigröße); cv_docpick_import importiert alles wieder, Aufrufer bleiben gleich."""

from __future__ import annotations
import re
from typing import Any
from core.cv_docpick_models import _DATE_RANGE_RE, _PRESENT_END_RE, _SOFT_SECTION_HEADING_RE, _STATION_RANGE_RE, _certificate_with_year, _drop_skills_that_are_software, _enrich_address_from_text, _enrich_dob_from_text, _enrich_education_from_text, _explicit_section_body, _fix_employment_pipe, _license_codes_from_source_text, _merge_split_employment, _name_from_email_local, _native_level_as_written, _norm_dob, _norm_licence, _norm_month_year, _normalize_person_apostrophes, _preserve_education_source_phrasing, _qualification_bracket_as_written, _repair_duty_as_title, _same_period_part, _software_as_listed, _split_street_house, _strip_skill_level, _table_end_date_for_job, _without_certificates_listed_as_education


def _norm_period_end(s: str | None) -> str:
    """Map common 'current job' spellings onto the scorer token ``heute``."""
    t = (s or "").strip()
    if not t:
        return ""
    if _PRESENT_END_RE.match(t):
        return "heute"
    low = t.lower()
    if "heute" in low or low in {"present", "current", "ongoing"}:
        return "heute"
    return _norm_month_year(t)


def _repair_invented_heute(
    entries: list[dict[str, str]], text: str
) -> list[dict[str, str]]:
    """Replace invented ``heute`` only when the same job block has a dated end.

    Guard (Round5): require the dated range's start to match the entry's
    ``start_date``, and search only inside the job block from the company/title
    line to the next markdown heading — never borrow a neighbour job's end.
    """
    if not text or not entries:
        return entries
    out: list[dict[str, str]] = []
    low_text = text.lower()
    for e in entries:
        end = (e.get("end_date") or "").strip()
        if end != "heute":
            out.append(e)
            continue
        start = (e.get("start_date") or "").strip()
        if not start:
            out.append(e)
            continue
        anchor = (e.get("company") or e.get("title") or "").strip()
        if not anchor:
            out.append(e)
            continue
        idx = low_text.find(anchor.lower())
        if idx < 0:
            out.append(e)
            continue
        line_start = text.rfind("\n", 0, idx) + 1
        # Include preceding lines in the same section so start|title then
        # end|company tables remain in the window when the anchor is the company.
        lookback = text.rfind("\n## ", 0, line_start)
        if lookback < 0:
            lookback = max(0, line_start - 400)
        else:
            lookback = lookback + 1
        rest = text[lookback:]
        block_end = len(rest)
        # End at the next markdown heading after the anchor line.
        anchor_rel = line_start - lookback
        for hm in re.finditer(r"\n#{1,6}\s+\S+", rest):
            if hm.start() > anchor_rel:
                block_end = hm.start()
                break
        window = rest[: min(block_end, anchor_rel + 350)]
        start_norm = _norm_month_year(start)
        repaired = None
        for m in _DATE_RANGE_RE.finditer(window):
            end_raw = m.group("end").strip()
            start_raw = m.group("start").strip()
            if _PRESENT_END_RE.match(end_raw) or end_raw.lower() in {
                "present",
                "current",
                "ongoing",
                "heute",
                "bis heute",
            }:
                continue
            if _norm_month_year(start_raw) != start_norm:
                continue
            candidate = _norm_month_year(end_raw)
            if candidate and candidate != "heute":
                repaired = candidate
                break
        if repaired:
            out.append({**e, "end_date": repaired})
        else:
            # Markdown/Docling tables often put start|title then end|company
            # on consecutive rows without a "start - end" range token.
            table_end = _table_end_date_for_job(e, window, start_norm)
            if table_end:
                out.append({**e, "end_date": table_end})
            else:
                out.append(e)
    return out


def _repair_dates_from_company_line(
    entries: list[dict[str, str]], text: str
) -> list[dict[str, str]]:
    """A station's period is the one that stands on its employer's line in the document.

    The model sometimes gives a station the period of the station next to it (seen with eight stations: the
    last two had each other's dates). Corrected only where the document leaves no choice: the employer is
    named in exactly one line, and that line has exactly one period. Anything else stays as the model wrote it.
    """
    if not text or not entries:
        return entries
    lines = text.splitlines()
    folded = [line.casefold() for line in lines]
    out: list[dict[str, str]] = []
    for entry in entries:
        company = (entry.get("company") or "").strip()
        if len(company) < 4:
            out.append(entry)
            continue
        hits = [index for index, line in enumerate(folded) if company.casefold() in line]
        if len(hits) != 1:
            out.append(entry)
            continue
        periods = list(_STATION_RANGE_RE.finditer(lines[hits[0]]))
        if len(periods) != 1:
            out.append(entry)
            continue
        start = _norm_month_year(periods[0].group("start").strip())
        end = _norm_period_end(periods[0].group("end").strip())
        mine_start = (entry.get("start_date") or "").strip()
        mine_end = (entry.get("end_date") or "").strip()
        if _same_period_part(mine_start, start) and _same_period_part(mine_end, end):
            out.append(entry)
            continue
        out.append({**entry, "start_date": start, "end_date": end})
    return out


def _enrich_software_from_text(
    software: list[str], text: str
) -> list[str]:
    """When software is empty, harvest tool lines under Applications/Software/EDV."""
    if software or not text:
        return software
    from core.cv_parser import _known_software_token_match, _looks_like_soft_skill

    lines = text.splitlines()
    found: list[str] = []
    i = 0
    while i < len(lines):
        if not _SOFT_SECTION_HEADING_RE.match(lines[i].strip()):
            i += 1
            continue
        i += 1
        while i < len(lines):
            stripped = lines[i].strip()
            if not stripped:
                i += 1
                continue
            if _SOFT_SECTION_HEADING_RE.match(stripped) or re.match(
                r"^#{1,6}\s+\S+", stripped
            ):
                break
            # Split glued "Minitab - Grundlagen Qlik Sense - gute Kenntnisse"
            parts: list[str] = []
            for m in re.finditer(
                r"([A-Za-z][\w+]*(?:\s+[A-Za-z][\w+]*){0,2})\s*[-–—]\s*"
                r"(Grundlagen|gute\s+Kenntnisse|sehr\s+gut|Kenntnisse|"
                r"Basics?|Beginner|Intermediate|Advanced|Expert|"
                r"basic\s+knowledge|good\s+knowledge|proficient|fluent)",
                stripped,
                flags=re.I,
            ):
                parts.append(m.group(0))
            if not parts:
                parts = re.split(r"\s{2,}|[,;|/]", stripped)
            for part in parts:
                raw_part = part.strip(" .")
                part = _strip_skill_level(raw_part)
                if not part or len(part) > 60:
                    continue
                low = part.lower()
                if _looks_like_soft_skill(part):
                    continue
                if _known_software_token_match(low) or re.search(
                    r"(?i)\b(minitab|qlik(?:\s+sense)?|tableau|power\s*bi|"
                    r"excel|word|sap|jira|confluence|figma|docker)\b",
                    part,
                ):
                    if low == "qlik" and re.search(r"(?i)qlik\s+sense", raw_part):
                        part = "Qlik Sense"
                    found.append(part)
            i += 1
        break
    return list(dict.fromkeys(found)) if found else software


def _reroute_certs_software_skills(
    certs: list[dict[str, Any]],
    software: list[str],
    skills: list[str],
    *,
    source_text: str = "",
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """Move misplaced tool names / soft skills out of certificates."""
    from core.cv_parser import _known_software_token_match, _looks_like_soft_skill

    kept: list[dict[str, Any]] = []
    soft = list(software)
    sk = list(skills)
    soft_l = {s.lower() for s in soft}
    sk_l = {s.lower() for s in sk}
    cert_blob = " ".join(_explicit_section_body(source_text, "certificates").casefold().split())
    for c in certs:
        name = str(c.get("name") or "").strip()
        if not name:
            continue
        low = name.lower()
        # A course explicitly listed under Weiterbildungen remains a course,
        # even when its title contains a software product or a soft skill.
        if cert_blob and " ".join(name.casefold().split()) in cert_blob:
            kept.append(c)
            continue
        if _known_software_token_match(low) or re.search(
            r"(?i)\b(tia\s*portal|minitab|qlik|excel|sap|jira|figma|docker)\b",
            name,
        ):
            if low not in soft_l:
                soft.append(name)
                soft_l.add(low)
            continue
        if _looks_like_soft_skill(name) or re.search(
            r"(?i)\b(communication|aids|session\s+notes|family\s+communication)\b",
            name,
        ):
            # Competency phrases are skills, not certificates.
            if low not in sk_l and not re.search(
                r"(?i)\b(certificate|zertifikat|diploma|course|kurs|bls|"
                r"life\s+support|erste\s+hilfe)\b",
                name,
            ):
                sk.append(name)
                sk_l.add(low)
                continue
        kept.append(c)
    return kept, soft, sk


def suggestion_to_parsed(data: dict[str, Any], *, source_text: str = "") -> dict[str, Any]:
    name = data.get("name") if isinstance(data.get("name"), dict) else {}
    addr = data.get("address") if isinstance(data.get("address"), dict) else {}
    langs = []
    for item in data.get("languages") or []:
        if isinstance(item, dict):
            langs.append(
                {
                    "language": str(
                        item.get("language") or item.get("name") or ""
                    ),
                    "level": str(
                        item.get("level") or item.get("proficiency") or ""
                    ),
                }
            )
    if source_text:
        langs = _native_level_as_written(langs, source_text)
    work = []
    for e in data.get("employment") or []:
        if not isinstance(e, dict):
            continue
        work.append(
            {
                "title": str(e.get("position") or e.get("title") or ""),
                "company": str(e.get("company") or ""),
                "start_date": _norm_month_year(str(e.get("start_date") or "")),
                "end_date": _norm_period_end(str(e.get("end_date") or "")),
                "responsibilities": [],
            }
        )
    work = _fix_employment_pipe(work)
    work = _merge_split_employment(work)
    # Narrow same-block repair: only when start_date matches a dated range in
    # the job block (avoids Round5 neighbour-job over-correction).
    if source_text:
        work = _repair_dates_from_company_line(work, source_text)
        work = _repair_invented_heute(work, source_text)
        work = _repair_duty_as_title(work, source_text)
        from core.cv_employment_evidence import station_source_duties

        for entry in work:
            if not entry.get("responsibilities"):
                entry["responsibilities"] = station_source_duties(
                    entry["title"], entry["company"], source_text,
                    other_stations=[(other["title"], other["company"])
                                    for other in work if other is not entry],
                )
    edu = []
    for e in data.get("education") or []:
        if not isinstance(e, dict):
            continue
        end_raw = str(e.get("end_date") or "").strip()
        qual = str(e.get("qualification") or "")
        end_norm = end_raw
        if end_raw and re.search(r"ohne\s+abschluss", end_raw, re.I):
            end_norm = "ohne Abschluss"
        elif re.search(r"ohne\s+abschluss|abgebrochen|dropout", qual, re.I) and (
            not end_raw or _PRESENT_END_RE.match(end_raw) or "heute" in end_raw.lower()
        ):
            # LLM sometimes invents heute for incomplete education.
            end_norm = "ohne Abschluss"
        elif end_raw and (
            _PRESENT_END_RE.match(end_raw) or "heute" in end_raw.lower()
        ):
            end_norm = "heute"
        elif end_raw:
            end_norm = _norm_month_year(end_raw)
        else:
            end_norm = ""
        edu.append(
            {
                "institution": str(e.get("institution") or ""),
                "qualification": qual,
                "start_date": _norm_month_year(str(e.get("start_date") or "")),
                "end_date": end_norm,
            }
        )
    if source_text:
        edu = _enrich_education_from_text(edu, source_text)
        edu = _preserve_education_source_phrasing(edu, source_text)
    # Licences: reuse DET helper only for class-code normalization (no DET import path).
    from core.cv_parser import normalize_driving_license

    lic_codes = normalize_driving_license(
        [_norm_licence(str(x)) for x in (data.get("licenses") or [])]
    )
    certs = []
    for c in data.get("certificates") or []:
        if isinstance(c, dict):
            cname = str(c.get("name") or "")
        else:
            cname = str(c)
        # Driving-licence lines misplaced into certificates → licences.
        if re.search(r"führerschein|driving\s+licen[cs]e", cname, re.I):
            for code in normalize_driving_license(cname):
                if code not in lic_codes:
                    lic_codes.append(code)
            continue
        if isinstance(c, dict):
            certs.append(c)
        else:
            certs.append(_certificate_with_year(cname))
    edu = _without_certificates_listed_as_education(edu, certs)
    if source_text:
        edu = _qualification_bracket_as_written(edu, source_text)
    if source_text:
        for code in _license_codes_from_source_text(source_text):
            if code not in lic_codes:
                lic_codes.append(code)
    first = str(name.get("first_name") or "")
    last = str(name.get("last_name") or "")
    email = str(data["email"]) if data.get("email") else ""
    # When Docling replaces the name heading with an image, the LLM often
    # leaves name empty while the email local-part still carries first.last.
    if (not first.strip() or not last.strip()) and email:
        derived = _name_from_email_local(email)
        if derived:
            if not first.strip():
                first = derived[0]
            if not last.strip():
                last = derived[1]
    street = str(addr.get("street") or "")
    house = str(addr.get("house_number") or "")
    street, house = _split_street_house(street, house)
    personal = {
        "first_name": first,
        "last_name": last,
        "street": street,
        "house_number": house,
        "postal_code": str(addr.get("postal_code") or ""),
        "city": str(addr.get("city") or ""),
        "country": str(addr.get("country") or ""),
        "date_of_birth": _norm_dob(str(data.get("date_of_birth") or "")),
    }
    if source_text:
        personal = _enrich_address_from_text(personal, source_text)
        personal["street"], personal["house_number"] = _split_street_house(
            personal.get("street") or "", personal.get("house_number") or ""
        )
        personal = _enrich_dob_from_text(personal, source_text)
    personal = _normalize_person_apostrophes(personal)
    def _skill_text(item: Any) -> str:
        if isinstance(item, dict):
            return str(item.get("value") or item.get("name") or item.get("skill") or "")
        return str(item or "")

    skills = [
        s for s in (_strip_skill_level(_skill_text(x)) for x in (data.get("skills") or [])) if s
    ]
    software = [
        s
        for s in (_strip_skill_level(_skill_text(x)) for x in (data.get("software") or []))
        if s
    ]
    certs, software, skills = _reroute_certs_software_skills(
        certs, software, skills, source_text=source_text
    )
    if source_text:
        software = _enrich_software_from_text(software, source_text)
        software = _software_as_listed(software, source_text)
    skills = _drop_skills_that_are_software(skills, software)
    return {
        "personal": personal,
        "emails": [email] if email else [],
        "phones": [str(data["phone"])] if data.get("phone") else [],
        "languages": langs,
        "driving_license": list(lic_codes),
        "education": edu,
        "work_experience": work,
        "skills": skills,
        "software": software,
        "certificates": certs,
    }
