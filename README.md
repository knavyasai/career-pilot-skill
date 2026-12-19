# CareerPilot — AI Agent Skill

Universal, industry-agnostic career assistant skill for **Claude Code**, **Codex**, **Cursor**, and **Agensi.io**.

Pairs structured agent instructions (`SKILL.md`) with a zero-dependency Python helper (`scripts/career_pilot.py`) and 7 cross-industry benchmarks covering Marketing, Supply Chain, Data/AI Engineering, Product Management, Digital Marketing/SEO, Healthcare Operations, and HR Operations.

## What It Does

1. **Discover & Normalize Jobs** — Works with Agensi.io job tools (Indeed, Google Jobs, Y Combinator listings & company data) and cleans raw HTML, multi-currency salaries (`USD`, `EUR`, `GBP`, `INR`/`Lacs`/`M`), experience levels, work modes, and cross-source duplicates.
2. **Parse Resumes Strictly** — Extracts structured JSON from PDF, DOCX, TXT, or pasted resumes without inventing facts.
3. **Explainable 7-Dimension Matching** — Scores fit across `technicalSkills`, `professionalExperience`, `responsibilities`, `requiredVsPreferred`, `education`, `industryKnowledge`, and `relevantProjects`, separating *missing resume evidence* from *genuine skill gaps*.
4. **1-Page ATS Resume Rewrites** — Outputs clean, single-column ATS resumes using a fixed structure (Summary, Skills, Experience, Projects, Education, Certifications) with strict zero-fabrication rules.
5. **Cover Letters & Strategy** — Drafts grounded cover letters in 4 tones (`professional`, `concise`, `enthusiastic`, `executive`) and synthesizes application funnel insights.

## Folder Structure

```text
career-pilot/
├── SKILL.md                               # Main agent skill instructions + YAML frontmatter
├── README.md                              # Overview and usage guide
├── scripts/
│   └── career_pilot.py                    # Stdlib-only Python CLI (Python 3.9+)
├── samples/
│   ├── sample_jds.json                    # 7 distinct cross-industry job descriptions
│   └── base_resume_user.json              # Strictly grounded base resume JSON
└── examples/
    ├── normalized_jobs.json               # Verified output of normalize-jobs on all 7 JDs
    ├── five_jd_precheck_summary.json      # Verified per-JD overlap ratios (0.0%–33.3%)
    └── tailored_resumes/                  # 7 role-specific 1-page ATS format benchmarks
        ├── 01_puma_marketing_intern_resume.txt
        ├── 02_lowes_supply_chain_analyst_resume.txt
        ├── 03_apple_aidp_engineer_resume.txt
        ├── 04_raydar_associate_product_manager_resume.txt
        ├── 05_novami_digital_marketing_specialist_resume.txt
        ├── 06_bupa_health_services_manager_resume.txt
        └── 07_nvidia_hr_operations_specialist_resume.txt
```

## Quick CLI Usage

No `pip install` required (Python standard library only):

```bash
# Normalize and deduplicate job postings
python3 scripts/career_pilot.py normalize-jobs \
  --input samples/sample_jds.json \
  --output examples/normalized_jobs.json

# Run deterministic matchId + word-boundary keyword pre-check
python3 scripts/career_pilot.py precheck-match \
  --resume samples/base_resume_user.json \
  --job examples/normalized_jobs.json \
  --job-index 1

# Validate and clamp a 7-dimension match assessment JSON
python3 scripts/career_pilot.py validate-match \
  --input draft_match.json \
  --output validated_match.json

# Render a Markdown comparison table across 2+ evaluated matches
python3 scripts/career_pilot.py export-table \
  --input all_matches.json
```

## Disclaimer

All match scores are AI estimates based on submitted resume evidence and job description text. They are not guaranteed ATS scores or hiring outcomes.
