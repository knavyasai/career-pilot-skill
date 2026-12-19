---
name: career-pilot
description: Universal AI career assistant for discovering, normalizing, and deduplicating jobs (via Agensi.io tools like Indeed, Google Jobs, and Y Combinator listings), parsing resumes strictly from submitted facts, running explainable 7-dimension job matching that separates missing resume evidence from genuine skill gaps, rewriting ATS resumes in a fixed single-column format with zero fabrication, drafting grounded cover letters, and comparing multiple roles side by side. Use when the user asks to evaluate job fit, match a resume to a JD, rewrite/optimize a resume, draft a tailored cover letter, search/compare jobs across industries, or build a job-search strategy.
---

# CareerPilot

End-to-end, industry-agnostic career copilot designed for AI coding agents (Claude Code, Codex, Cursor) and **Agensi.io** tool workflows (Indeed, Google Jobs, Y Combinator jobs/company data).

Every output stays strictly grounded in verified candidate facts and deterministic script checks. Never fabricate employers, titles, dates, metrics, tools, certifications, or degrees when working with a real user's resume.

## When to Use

- Finding, normalizing, and deduplicating job listings across multiple sources (including Agensi.io Indeed, Google Jobs, and Y Combinator tools).
- Parsing a resume (`.pdf`, `.docx`, `.txt`, or pasted text) into structured JSON without inventing details.
- Scoring a candidate against 1 or more job descriptions using the 7-dimension explainable framework.
- Rewriting a resume for a specific JD in the exact single-column ATS pattern below without fabricating any facts.
- Comparing 2-5 evaluated roles side by side with clear strengths, missing evidence, and genuine skill gaps.
- Drafting tailored cover letters in one of four tones: `professional`, `concise`, `enthusiastic`, or `executive`.
- Producing career pipeline insights from recurring skill gaps and application status counts.

## Strict Grounding & Zero-Fabrication Rules

1. **Preserve all verified facts verbatim**: Employers, job titles, locations, dates, degrees, institutions, CGPAs, certifications, project names, tools, and numeric metrics MUST come strictly from the submitted resume.
2. **Never invent JD keywords into the resume**: If the JD asks for a tool or qualification the candidate does not have (for example `Kafka`, `GA4`, `SEO`, `Ahrefs`, `PowerPoint`, or `MS Access`), put it in `missingKeywords` / `genuineSkillGaps` — NEVER slip it into the candidate's Skills, Experience, or Projects.
3. **Separate evidence from gaps**:
   - `verifiedStrengths` - explicitly demonstrated in the resume.
   - `missingResumeEvidence` - likely possessed or partially implied, but underspecified in the resume text (fixable by clearer wording).
   - `genuineSkillGaps` - clearly absent from the resume (requires learning, project work, or honest reframing).
4. **Deterministic first**: Run `scripts/career_pilot.py` for HTML stripping, salary parsing (`USD`, `EUR`, `GBP`, `INR`/`Lacs`/`M`), deduplication, `matchId` hashing, word-boundary skill/token overlap pre-checks, and score clamping.
5. **Always include disclaimer** on every match report:
   > AI estimate based on submitted resume evidence and job description text. Not a guaranteed ATS score or hiring outcome.

## Workflow

### Step 1: Discover & Normalize Jobs

If the user asks to *find* jobs, call connected Agensi.io tools (Indeed, Google Jobs, Y Combinator jobs/company data), confirm per-call costs if prompted, and save raw listings to `raw_jobs.json`. Then normalize and deduplicate:

```bash
python3 scripts/career_pilot.py normalize-jobs \
  --input raw_jobs.json \
  --output normalized_jobs.json
```

### Step 2: Parse Resume into Structured Profile

Extract only explicit facts from the submitted resume into JSON:
- `headline`, `summary`, `skills` (list)
- `experience`: `[{ role, company, location, startDate, endDate, highlights[] }]`
- `education`: `[{ institution, degree, fieldOfStudy, graduationYear }]`
- `projects`: `[{ name, description, technologies[], url }]`
- `certifications` (list)

Leave arrays empty when sections are absent. See `samples/base_resume_user.json` for a strictly grounded example.

### Step 3: Deterministic Pre-Check

Before scoring, compute the canonical `matchId` and word-boundary skill/token overlap:

```bash
python3 scripts/career_pilot.py precheck-match \
  --resume resume.json \
  --job normalized_jobs.json \
  --job-index 0
```

Why this matters: exact skill matching uses word boundaries so short tokens like `CRO` never false-match inside `across` and `intern` never false-matches inside `Internet`.

### Step 4: Explainable 7-Dimension Evaluation

Score each dimension `0-100` using Step 2 facts and Step 3 overlap output:

| Dimension | Weight | What to evaluate |
|---|---|---|
| `technicalSkills` | 25% | Hard skills, tools, frameworks, domain methods |
| `professionalExperience` | 20% | Years, seniority, scope, and track record |
| `responsibilities` | 15% | Prior ownership matching core day-to-day duties |
| `requiredVsPreferred` | 15% | Must-have requirements vs. nice-to-have bonuses |
| `education` | 10% | Required/preferred degrees and licenses |
| `industryKnowledge` | 8% | Domain familiarity (e.g., healthcare, fintech, retail) |
| `relevantProjects` | 7% | Portfolio/side/internal projects proving capability |

Validate and clamp the output JSON (auto-adjusts `estimatedMatchScore` if drift exceeds `8` pts from weighted average):

```bash
python3 scripts/career_pilot.py validate-match \
  --input draft_match.json \
  --output validated_match.json
```

### Step 5: Side-by-Side Comparison (2+ Jobs)

```bash
python3 scripts/career_pilot.py export-table \
  --input all_matches.json
```

### Step 6: Tailored 1-Page ATS Resume Rewrite (Exact Template)

Follow this exact single-column ATS pattern (see `examples/tailored_resumes/` for 7 role-specific 1-page format benchmarks across distinct industries):

```text
<City, State/Country>  |  <Phone>  |  <Email>  |  linkedin  |  github

**PROFESSIONAL SUMMARY**
<2-3 tight lines mirroring target role focus with quantified outcomes>

**SKILLS**
**<Most Relevant Category First>:** <Skill 1> · <Skill 2> · ...
**<Second Category>:** <Skill 1> · <Skill 2> · ...
**<Tools & Platforms>:** <Skill 1> · <Skill 2> · ...

**EXPERIENCE**
**<Exact Role>**  |  <Exact Company>  |  <Exact Location>          <Exact Dates>
•  <Action -> method -> quantified outcome>
•  <Action -> method -> quantified outcome>

**PROJECTS**
**<Most Relevant Project First>**  |  <Tech Stack>               <Date>
•  <Dataset/scope, method, and metric>
•  <Deliverable and business outcome>

**EDUCATION**
**<Degree>**  |  <Institution>  |  <CGPA/GPA>                    <Dates>

**CERTIFICATIONS**
<Cert 1> · <Cert 2> · ...
```

No Markdown tables, no multi-column layouts, no decorative emojis/icons, and no invented keywords when editing a real user's resume.

### Step 7: Cover Letter & Strategy (On Request)

- **Cover Letter Writer**: Match requested tone (`professional`, `concise`, `enthusiastic`, or `executive`), list `groundedHighlightsUsed`, and avoid inventing any unstated achievements.
- **Career Strategy Advisor**: Synthesize recurring gaps and application funnel counts into concrete `priorityActions`, `skillFocusAreas`, and a `pipelineHealthNote`.

## Included Reference Files

- `scripts/career_pilot.py` - Stdlib-only Python CLI (`normalize-jobs`, `precheck-match`, `validate-match`, `export-table`).
- `samples/sample_jds.json` - 7 distinct cross-industry JDs (Marketing, Supply Chain, Data/AI, Product Management, Digital Marketing/SEO, Healthcare Management, HR Operations).
- `samples/base_resume_user.json` - Strictly grounded structured JSON parsed from a real-style base ATS resume.
- `examples/normalized_jobs.json` - Verified normalized output across all 7 JDs.
- `examples/five_jd_precheck_summary.json` - Verified per-JD skill/token overlap ratios (`0.0%` to `33.3%` exact skill match).
- `examples/tailored_resumes/` - 7 distinct 1-page ATS resume format benchmarks (`01` through `07`), one per JD across 7 unique cities.

## Gotchas

- **Do not flatten scores**: Different JDs produce distinct exact skill overlaps (e.g., 33.3% for Lowe's Supply Chain vs. 0.0% for Novami Digital Marketing on the same base resume). Always report exact pre-check numbers honestly.
- **Multi-currency salaries**: JDs may quote `₹ 22-30 Lacs PA`, `USD 115,000 to 120,000`, or `£44,700`. Let `scripts/career_pilot.py normalize-jobs` parse them.
- **Title vs. body seniority**: Rely on explicit years and scope cues in the JD body as well as the title (e.g., "Associate Product Manager" is `entry`, not `lead`).
- **Duplicate reposts**: Cross-source scrapes often repeat roles with `(m/f/d)` or company suffixes (`Inc`, `India`, `Technologies`). Deduplication preserves the richest record and merges skills.
