#!/usr/bin/env python3
"""
CareerPilot deterministic helper script (stdlib only, Python 3.9+).

Ports and extends CareerPilot's core deterministic pipeline:
  - normalize-jobs: HTML stripping, salary parsing (USD/EUR/GBP/INR/Lacs/M),
    experience/employment/work-arrangement/industry classification,
    cross-source deduplication, and relevance ranking.
  - precheck-match: Deterministic matchId hashing, exact/token keyword
    overlap analysis between a structured resume profile and a JD.
  - validate-match: Validates, clamps (0-100), and verifies weighted score
    consistency on an agent-generated 7-dimension match assessment JSON.
  - export-table: Generates a compact Markdown comparison table across 2+
    evaluated match reports.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

AI_MATCH_DISCLAIMER = (
    "AI estimate based on submitted resume evidence and job description text. "
    "Not a guaranteed ATS score or hiring outcome."
)

DIMENSION_WEIGHTS: dict[str, float] = {
    "technicalSkills": 0.25,
    "professionalExperience": 0.20,
    "responsibilities": 0.15,
    "requiredVsPreferred": 0.15,
    "education": 0.10,
    "industryKnowledge": 0.08,
    "relevantProjects": 0.07,
}

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "have", "has", "had", "will", "would", "could", "should", "can", "may",
    "into", "across", "about", "your", "our", "you", "who", "what", "when",
    "where", "how", "why", "all", "any", "not", "but", "more", "most", "other",
    "such", "only", "own", "same", "than", "too", "very", "also", "well",
    "able", "work", "working", "team", "teams", "role", "job", "company",
    "experience", "years", "year", "strong", "skills", "skill", "ability",
    "including", "related", "field", "preferred", "required", "plus", "good",
    "using", "build", "building", "support", "help", "drive", "ensure",
    "within", "based", "new", "high", "large", "global", "key", "business",
    "both", "well", "end", "part", "time", "full", "days", "week", "per",
}


def strip_html(raw: str, max_length: int = 24000) -> str:
    if not raw:
        return ""
    text = re.sub(r"<(br|/p|/div|/li|/h[1-6]|/tr)\b[^>]*>", "\n", raw, flags=re.I)
    text = re.sub(r"<li\b[^>]*>", "• ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text).strip()
    if len(text) > max_length:
        return text[: max_length - 1].rstrip() + "…"
    return text


def build_dedupe_key(company_name: str, title: str) -> str:
    clean_company = re.sub(
        r"\b(inc|llc|ltd|corp|gmbh|co|plc|group|technologies|india)\b",
        "",
        company_name.lower(),
    )
    clean_company = re.sub(r"[^a-z0-9]+", " ", clean_company).strip()

    clean_title = re.sub(
        r"\((m/f/d|f/m/d|m/w/d|all genders|remote|hybrid)\)",
        "",
        title.lower(),
    )
    clean_title = re.sub(r"[^a-z0-9]+", " ", clean_title).strip()

    raw_key = f"{clean_company}::{clean_title}"[:180]
    if clean_company or clean_title:
        return raw_key
    digest = hashlib.sha256(f"{company_name}:{title}".encode("utf-8")).hexdigest()[:32]
    return digest


def build_saved_job_id(dedupe_key: str) -> str:
    return f"job_{hashlib.sha256(dedupe_key.encode('utf-8')).hexdigest()[:24]}"


def build_match_id(resume_id: str, job_external_id: str) -> str:
    digest = hashlib.sha256(f"{resume_id}::{job_external_id}".encode("utf-8")).hexdigest()[:24]
    return f"match_{digest}"


def normalize_experience_level(hints: list[str], title: str) -> str | None:
    combined = " ".join([h for h in hints if h] + [title]).lower()
    if re.search(r"\b(intern|internship|co-op|student|working student|werkstudent|apprentice)\b", combined):
        return "student"
    if re.search(r"\b(vp|vice president|chief|cxo|ceo|cto|cfo|coo|ciso|executive|head of)\b", combined):
        return "executive"
    if re.search(r"\b(junior|jr\.?|entry[- ]level|graduate|fresher|associate|trainee)\b", title.lower()):
        return "entry"
    if re.search(r"\b(director|principal|staff|lead|manager|team lead)\b", combined):
        return "lead"
    if re.search(r"\b(senior|sr\.?|iii|iv)\b", combined):
        return "senior"
    if re.search(r"\b(junior|jr\.?|entry[- ]level|graduate|fresher|associate|trainee)\b", combined):
        return "entry"
    if re.search(r"\b(mid[- ]level|intermediate|ii)\b", combined):
        return "mid"
    # Fallback on explicit years mentioned in hints
    m = re.search(r"\b(\d+)\s*(?:\+|-\s*\d+)?\s*(?:years?|yrs?|exp)\b", combined)
    if m:
        yrs = int(m.group(1))
        if yrs == 0:
            return "student"
        if yrs <= 2:
            return "entry"
        if yrs <= 4:
            return "mid"
        if yrs <= 7:
            return "senior"
        return "lead"
    return None


def normalize_employment_type(values: list[str]) -> str | None:
    combined = " ".join(v for v in values if v).lower()
    if re.search(r"\bintern(?:ship)?\b", combined):
        return "internship"
    if re.search(r"part[-_ ]?time", combined):
        return "part_time"
    if re.search(r"contract|freelance|temporary|consulting", combined):
        return "contract"
    if re.search(r"full[-_ ]?time|permanent", combined):
        return "full_time"
    return None


def normalize_work_arrangement(
    explicit_remote: bool | None,
    location_text: str,
    title: str,
    description_sample: str = "",
) -> str:
    combined = f"{location_text} {title}".lower()
    if re.search(r"\bhybrid\b", combined):
        return "hybrid"
    if explicit_remote is True or re.search(r"\b(remote|anywhere|worldwide|work from home|telecommute)\b", combined):
        return "remote"
    sample = description_sample[:800].lower()
    if re.search(r"\bhybrid\b", sample) or re.search(r"work-from-home days", sample):
        return "hybrid"
    if re.search(r"\bon[- ]?site\b", combined) or re.search(r"\bon[- ]?site\b", sample):
        return "onsite"
    return "onsite"


def normalize_industry(categories: list[str], title: str) -> str:
    combined = " ".join([c for c in categories if c] + [title]).lower()
    rules = [
        (r"(health|medical|nurs|clinic|pharma|biotech|caregiver|therapy)", "Healthcare & Life Sciences"),
        (r"(human resources|recruit|talent|people ops|\bhr\b)", "Human Resources"),
        (r"(marketing|seo|content|copywrit|brand|growth|social media|communications)", "Marketing & Growth"),
        (r"(supply chain|logistics|procurement|inventory|operations|office assistant|admin)", "Operations & Supply Chain"),
        (r"(product manager|product management|project manager|program manager|scrum|agile)", "Product & Project"),
        (r"(finance|accounting|audit|tax|fintech|banking|treasury|bookkeep)", "Finance & Accounting"),
        (r"(legal|compliance|counsel|attorney|privacy|regulatory)", "Legal & Compliance"),
        (r"(education|teach|curriculum|academic|training|instructor)", "Education & Research"),
        (r"(customer support|customer service|customer success|helpdesk|support specialist)", "Customer Support"),
        (r"(sales|account executive|business development|partnerships|revenue|sdr|bdr)", "Sales & Business Dev"),
        (r"(design|ux|ui|creative|graphic|brand designer|illustrator|video)", "Design & Creative"),
        (r"(data|analytics|machine learning|scientist|\bbi\b|business intelligence|\bai\b)", "Data & Analytics"),
        (r"(software|developer|engineer|devops|cloud|security|qa|backend|frontend|fullstack|mobile|python)", "Engineering & IT"),
    ]
    for pattern, label in rules:
        if re.search(pattern, combined):
            return label
    return "General & Other"


def parse_salary_info(raw_text: str | None) -> dict[str, Any]:
    if not raw_text or not raw_text.strip():
        return {}
    text = raw_text.strip()
    lower = text.lower()

    # Currency detection (supports USD, EUR, GBP, INR, SGD, CAD, AUD)
    currency = None
    if "₹" in text or re.search(r"\b(inr|rs\.?|lacs?|lakhs?|lpa)\b", lower):
        currency = "INR"
    elif "€" in text or re.search(r"\beur\b", lower):
        currency = "EUR"
    elif "£" in text or re.search(r"\bgbp\b", lower):
        currency = "GBP"
    elif re.search(r"\b(sgd)\b", lower):
        currency = "SGD"
    elif re.search(r"\b(cad)\b", lower):
        currency = "CAD"
    elif re.search(r"\b(aud)\b", lower):
        currency = "AUD"
    elif "$" in text or re.search(r"\b(usd)\b", lower):
        currency = "USD"

    # Period detection
    period = "annual"
    if re.search(r"hour|/hr|\bhr\b", lower):
        period = "hourly"
    elif re.search(r"month|/mo|\bmo\b", lower):
        period = "monthly"
    elif re.search(r"year|annual|/yr|\byr\b|\bpa\b|\blpa\b", lower):
        period = "annual"

    # Multiplier detection for Indian Lacs/Lakhs or global M/k suffixes
    global_lakh = bool(re.search(r"\b(lacs?|lakhs?|lpa)\b", lower))

    matches: list[int] = []
    for m in re.finditer(r"(\d[\d,.]*)\s*([km])?\b", lower):
        num_str = m.group(1)
        suffix = m.group(2)
        # Strip thousands commas like 115,000
        num_str = re.sub(r",(?=\d{3}(?:[,.]|$))", "", num_str).replace(",", ".")
        try:
            val = float(num_str)
        except ValueError:
            continue
        if suffix == "m":
            val *= 1_000_000
        elif suffix == "k":
            val *= 1_000
        elif global_lakh and val < 1000:
            val *= 100_000
        rounded = int(round(val))
        if rounded >= 10:
            matches.append(rounded)

    if not matches:
        return {"salaryText": text[:120], "salaryCurrency": currency}

    low = matches[0]
    high = matches[1] if len(matches) >= 2 else matches[0]
    if low > high:
        low, high = high, low

    return {
        "salaryText": text[:120],
        "minSalary": low,
        "maxSalary": high,
        "salaryCurrency": currency,
        "salaryPeriod": period,
    }


def extract_salary_from_text(description: str) -> str | None:
    patterns = [
        r"(?:salary(?:\s+range)?|base\s+salary)\s*[:\-]?\s*([₹£€$A-Z]{1,4}\s*[\d,.]+\s*(?:[kKmM]|Lacs?|Lakhs?)?(?:\s*(?:to|[-–])\s*[₹£€$A-Z]{0,4}\s*[\d,.]+\s*(?:[kKmM]|Lacs?|Lakhs?)?)?(?:\s*(?:PA|per\s+year|/yr|including))?)",
        r"([\d.]+\s*M\s*INR/yr\s*[-–]\s*[\d.]+\s*M\s*INR/yr)",
        r"([£€$₹]\s*[\d,]{2,}(?:\s*(?:[-–]|to)\s*[£€$₹]?\s*[\d,]{2,})?)",
    ]
    for pat in patterns:
        m = re.search(pat, description, flags=re.I)
        if m:
            return m.group(1).strip()
    return None


def richness_score(job: dict[str, Any]) -> int:
    score = 0
    if job.get("minSalary") or job.get("maxSalary"):
        score += 4
    elif job.get("salaryText"):
        score += 2
    if job.get("experienceLevel"):
        score += 2
    if job.get("employmentType"):
        score += 2
    if job.get("industry") and job.get("industry") != "General & Other":
        score += 1
    score += min(3, len(job.get("description", "")) // 800)
    if job.get("publishedAt"):
        score += 1
    return score


def normalize_job_record(raw: dict[str, Any]) -> dict[str, Any]:
    title = str(raw.get("title", "")).strip()[:200]
    company = str(raw.get("companyName") or raw.get("company") or "Unknown Company").strip()[:200]
    location = str(raw.get("location", "")).strip()[:160]
    desc = strip_html(str(raw.get("description", "")))
    dedupe_key = build_dedupe_key(company, title)
    saved_job_id = build_saved_job_id(dedupe_key)

    raw_salary = raw.get("salaryText") or extract_salary_from_text(desc)
    salary_info = parse_salary_info(raw_salary)

    exp_hints = [
        str(raw.get("experienceLevel") or ""),
        str(raw.get("experienceHint") or ""),
        desc[:2000],
    ]
    emp_hints = [
        str(raw.get("employmentType") or ""),
        title,
        desc[:600],
    ]
    categories = raw.get("categories") or ([raw["industry"]] if raw.get("industry") else [])

    normalized: dict[str, Any] = {
        "externalId": str(raw.get("externalId") or saved_job_id),
        "savedJobId": saved_job_id,
        "dedupeKey": dedupe_key,
        "title": title,
        "companyName": company,
        "location": location,
        "industry": normalize_industry(categories, title),
        "experienceLevel": normalize_experience_level(exp_hints, title),
        "employmentType": normalize_employment_type(emp_hints),
        "workArrangement": normalize_work_arrangement(
            raw.get("remote"), location, title, desc
        ),
        "skills": list(raw.get("skills") or [])[:20],
        "excerpt": re.sub(r"\s+", " ", desc)[:280].rstrip(),
        "description": desc,
        "publishedAt": raw.get("publishedAt"),
        "fetchedAt": datetime.now(timezone.utc).isoformat(),
        "sourceProvider": str(raw.get("sourceProvider") or "manual"),
        "sourceUrl": str(raw.get("sourceUrl") or ""),
        "applicationUrl": str(raw.get("applicationUrl") or raw.get("sourceUrl") or ""),
    }
    normalized.update(salary_info)
    return normalized


def deduplicate_jobs(jobs: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    seen: dict[str, dict[str, Any]] = {}
    removed = 0
    for job in jobs:
        key = job["dedupeKey"]
        if key not in seen:
            seen[key] = job
            continue
        removed += 1
        existing = seen[key]
        primary, secondary = (
            (job, existing) if richness_score(job) > richness_score(existing) else (existing, job)
        )
        merged = dict(primary)
        merged["skills"] = list(dict.fromkeys(primary.get("skills", []) + secondary.get("skills", [])))[:20]
        for field in (
            "salaryText", "minSalary", "maxSalary", "salaryCurrency",
            "salaryPeriod", "experienceLevel", "employmentType", "publishedAt",
        ):
            if not merged.get(field) and secondary.get(field):
                merged[field] = secondary[field]
        seen[key] = merged
    return list(seen.values()), removed


def tokenize(text: str) -> set[str]:
    tokens = re.findall(r"[a-zA-Z0-9+#\.]{2,}", text.lower())
    cleaned = set()
    for t in tokens:
        t = t.strip(".")
        if len(t) >= 2 and t not in STOPWORDS and not t.isdigit():
            cleaned.add(t)
    return cleaned


def precheck_match(resume: dict[str, Any], job: dict[str, Any]) -> dict[str, Any]:
    resume_id = str(resume.get("resumeId") or resume.get("id") or "resume_default")
    job_ext_id = str(job.get("externalId") or job.get("savedJobId") or "job_default")

    profile = resume.get("structuredProfile", resume)
    resume_skills = [str(s).strip() for s in profile.get("skills", []) if str(s).strip()]
    resume_blob = " ".join([
        str(profile.get("headline", "")),
        str(profile.get("summary", "")),
        " ".join(resume_skills),
        " ".join(
            f"{e.get('role', '')} {e.get('company', '')} {' '.join(e.get('highlights', []))}"
            for e in profile.get("experience", [])
        ),
        " ".join(
            f"{ed.get('degree', '')} {ed.get('fieldOfStudy', '')}"
            for ed in profile.get("education", [])
        ),
        " ".join(
            f"{p.get('name', '')} {p.get('description', '')} {' '.join(p.get('technologies', []))}"
            for p in profile.get("projects", [])
        ),
        " ".join(str(c) for c in profile.get("certifications", [])),
    ])

    resume_lower = resume_blob.lower()
    resume_tokens = tokenize(resume_blob)

    jd_text = str(job.get("description", ""))
    jd_skills = [str(s).strip() for s in job.get("skills", []) if str(s).strip()]
    jd_tokens = tokenize(jd_text)

    def _skill_present(skill: str, text: str) -> bool:
        pattern = r"(?<![a-z0-9])" + re.escape(skill.lower()) + r"(?![a-z0-9])"
        return bool(re.search(pattern, text))

    exact_skill_hits = [s for s in jd_skills if _skill_present(s, resume_lower)]
    exact_skill_misses = [s for s in jd_skills if not _skill_present(s, resume_lower)]

    overlap_tokens = sorted(resume_tokens & jd_tokens)
    missing_tokens = sorted(
        [t for t in (jd_tokens - resume_tokens) if len(t) >= 3]
    )

    skill_ratio = (len(exact_skill_hits) / len(jd_skills)) if jd_skills else None
    token_ratio = (len(overlap_tokens) / max(1, len(jd_tokens))) if jd_tokens else 0.0

    return {
        "matchId": build_match_id(resume_id, job_ext_id),
        "resumeId": resume_id,
        "jobExternalId": job_ext_id,
        "jobTitle": job.get("title", ""),
        "companyName": job.get("companyName", ""),
        "normalizedIndustry": normalize_industry(
            [str(job.get("industry", ""))], str(job.get("title", ""))
        ),
        "skillMatchRatio": round(skill_ratio, 3) if skill_ratio is not None else None,
        "tokenOverlapRatio": round(token_ratio, 3),
        "exactSkillHits": exact_skill_hits,
        "exactSkillMisses": exact_skill_misses,
        "overlapTokenCount": len(overlap_tokens),
        "sampleOverlapTokens": overlap_tokens[:25],
        "sampleMissingTokens": missing_tokens[:25],
        "disclaimer": AI_MATCH_DISCLAIMER,
    }


def clamp_score(value: Any) -> int:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return 0
    return max(0, min(100, int(round(num))))


def validate_match(report: dict[str, Any]) -> dict[str, Any]:
    assessment = report.get("assessment", report)
    raw_breakdown = assessment.get("dimensionBreakdown", {})
    breakdown = {k: clamp_score(raw_breakdown.get(k, 0)) for k in DIMENSION_WEIGHTS}

    weighted_score = int(round(sum(breakdown[k] * w for k, w in DIMENSION_WEIGHTS.items())))
    reported_score = clamp_score(assessment.get("estimatedMatchScore", weighted_score))
    drift = reported_score - weighted_score

    out = dict(report)
    out_assessment = {
        "estimatedMatchScore": weighted_score if abs(drift) > 8 else reported_score,
        "weightedScoreReference": weighted_score,
        "scoreDriftAdjusted": abs(drift) > 8,
        "disclaimer": AI_MATCH_DISCLAIMER,
        "overallSummary": str(assessment.get("overallSummary", "")).strip()[:2000],
        "dimensionBreakdown": breakdown,
        "verifiedStrengths": [str(x).strip()[:400] for x in assessment.get("verifiedStrengths", []) if str(x).strip()][:20],
        "missingResumeEvidence": [str(x).strip()[:400] for x in assessment.get("missingResumeEvidence", []) if str(x).strip()][:20],
        "genuineSkillGaps": [str(x).strip()[:400] for x in assessment.get("genuineSkillGaps", []) if str(x).strip()][:20],
        "recommendations": [str(x).strip()[:500] for x in assessment.get("recommendations", []) if str(x).strip()][:15],
    }
    if "assessment" in out:
        out["assessment"] = out_assessment
    else:
        out = out_assessment
    return out


def export_comparison_markdown(reports: list[dict[str, Any]]) -> str:
    rows = [
        "| Role | Company | Score | Tech / Skills | Experience | Required vs Pref | Top Gap |",
        "|---|---|---|---|---|---|---|",
    ]
    sorted_reports = sorted(
        reports,
        key=lambda r: r.get("assessment", r).get("estimatedMatchScore", 0),
        reverse=True,
    )
    for r in sorted_reports:
        a = r.get("assessment", r)
        d = a.get("dimensionBreakdown", {})
        gaps = a.get("genuineSkillGaps", [])
        top_gap = gaps[0][:60] if gaps else "None identified"
        rows.append(
            f"| {r.get('jobTitle', 'Unknown')} | {r.get('companyName', 'Unknown')} "
            f"| {a.get('estimatedMatchScore', 0)}/100 "
            f"| {d.get('technicalSkills', 0)} "
            f"| {d.get('professionalExperience', 0)} "
            f"| {d.get('requiredVsPreferred', 0)} "
            f"| {top_gap} |"
        )
    return "\n".join(rows) + "\n"


def load_json(path: str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="CareerPilot deterministic helper CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_norm = sub.add_parser("normalize-jobs", help="Normalize and deduplicate raw job JSON array")
    p_norm.add_argument("--input", required=True, help="Path to JSON file containing list of raw jobs")
    p_norm.add_argument("--output", help="Optional output file path")

    p_pre = sub.add_parser("precheck-match", help="Compute matchId and keyword overlap")
    p_pre.add_argument("--resume", required=True, help="Path to structured resume JSON")
    p_pre.add_argument("--job", required=True, help="Path to single job JSON (or --jobs index)")
    p_pre.add_argument("--job-index", type=int, default=0, help="Index if --job file is a JSON list")

    p_val = sub.add_parser("validate-match", help="Validate and clamp a 7-dimension match JSON")
    p_val.add_argument("--input", required=True, help="Path to match assessment JSON")
    p_val.add_argument("--output", help="Optional output file path")

    p_cmp = sub.add_parser("export-table", help="Render Markdown comparison table for 2+ matches")
    p_cmp.add_argument("--input", required=True, help="Path to JSON list of match reports")

    args = parser.parse_args()

    if args.command == "normalize-jobs":
        raw_jobs = load_json(args.input)
        normalized = [normalize_job_record(j) for j in raw_jobs]
        deduped, removed = deduplicate_jobs(normalized)
        result = {
            "totalInput": len(raw_jobs),
            "duplicatesRemoved": removed,
            "totalUnique": len(deduped),
            "jobs": deduped,
        }
        payload = json.dumps(result, indent=2, ensure_ascii=False)
    elif args.command == "precheck-match":
        resume = load_json(args.resume)
        job_data = load_json(args.job)
        if isinstance(job_data, dict) and "jobs" in job_data:
            job = job_data["jobs"][args.job_index]
        elif isinstance(job_data, list):
            job = job_data[args.job_index]
        else:
            job = job_data
        payload = json.dumps(precheck_match(resume, job), indent=2, ensure_ascii=False)
    elif args.command == "validate-match":
        report = load_json(args.input)
        payload = json.dumps(validate_match(report), indent=2, ensure_ascii=False)
    elif args.command == "export-table":
        reports = load_json(args.input)
        payload = export_comparison_markdown(reports)
    else:
        return 1

    if getattr(args, "output", None):
        Path(args.output).write_text(payload + "\n", encoding="utf-8")
    else:
        sys.stdout.write(payload + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
