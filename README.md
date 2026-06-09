# 🤖 Naukri Java-Developer Auto-Apply Agent

An automation agent that reads the skills from **your resume**, searches
[Naukri.com](https://www.naukri.com) for **Java Developer** roles that match
those skills, filters by **experience (6–8 years)** and **salary (15–20 LPA)**,
and applies on your behalf — running on **your own logged-in account**.

> ⚠️ **Read this first — responsible use**
>
> - This tool drives **your** Naukri account to apply to jobs **you** would apply to anyway. It is personal automation, not scraping-at-scale.
> - Naukri's Terms of Service restrict automated access and the site uses bot detection. Use this on your own account, at a human pace, at your own risk.
> - It **defaults to a safe dry-run**: it shows you exactly which jobs it *would* apply to. Real applications only happen when you pass `--apply`.
> - Auto-applying contacts real recruiters. There is a **per-run cap** and an **already-applied ledger** so it never spams. Review matches before going live.

## ✨ What it does

```
resume.pdf ──▶ extract skills ──▶ search Naukri ──▶ rank by skill match
                                                      │
                                   filter: 6–8 yrs, 15–20 LPA, must mention Java/Spring
                                                      │
                            dry-run report  ─or─  apply (capped, deduped, human-paced)
```

1. **Parse resume** (`.pdf` / `.docx` / `.txt`) → detect skills & total experience.
2. **Build a query** from the role keyword + your strongest skills.
3. **Scrape & rank** search results, keeping only jobs that match:
   - experience range overlaps **6–8 years**
   - posted CTC overlaps **15–20 LPA** (undisclosed salaries are allowed through)
   - title/description mentions at least one of Java / Spring / Microservices / J2EE
   - at least **3** of your resume skills appear
4. **Apply** (only with `--apply`) — skipping external "apply on company site" links
   and flagging jobs that require a recruiter questionnaire.

## 🚀 Setup

```bash
# 1. Create a virtual environment (recommended)
python -m venv .venv
source .venv/Scripts/activate     # Windows Git Bash
# source .venv/bin/activate       # macOS/Linux

# 2. Install dependencies
python -m pip install -r requirements.txt

# 3. Install the Playwright browser
python -m playwright install chromium

# 4. Add your Naukri credentials (only needed for --apply)
cp .env.example .env
# then edit .env with your NAUKRI_EMAIL / NAUKRI_PASSWORD
```

## ▶️ Usage

**Dry run (safe, default)** — see what it *would* apply to, no login needed:

```bash
python -m src.agent --resume data/sample_resume.txt
```

**Live apply** — logs in and actually applies (respects the per-run cap):

```bash
python -m src.agent --resume /path/to/your_resume.pdf --apply
```

Useful flags:

| Flag | Description |
| ---- | ----------- |
| `--resume PATH` | Resume file (`.pdf`, `.docx`, `.txt`) — **required** |
| `--apply` | Actually submit applications (omit for dry-run) |
| `--headless` | Run the browser without a visible window |
| `--config PATH` | Use a different config file (default `config.yaml`) |

## ⚙️ Configuration (`config.yaml`)

All criteria live in `config.yaml` — edit it to tune the search:

```yaml
search:
  role_keyword: "Java Developer"
  experience_min: 6
  experience_max: 8
  salary_min_lpa: 15
  salary_max_lpa: 20
  locations: []          # e.g. ["Bengaluru", "Pune"]
  freshness_days: 15
matching:
  min_skill_matches: 3
  must_include_any: ["java", "spring", "spring boot", "microservices", "j2ee"]
limits:
  max_applications_per_run: 15      # hard cap per run
  delay_between_applies: [8.0, 20.0]  # randomized, human-like
```

## 🧪 Tests

The decision logic (skill extraction, experience/salary filtering, ranking) is
fully unit-tested without needing a browser:

```bash
python -m pytest -q
```

## 📁 Project structure

```
naukri-auto-apply/
├── src/
│   ├── agent.py            # CLI orchestrator (the "agent")
│   ├── resume_parser.py    # PDF/DOCX/TXT → skills + experience
│   ├── matcher.py          # eligibility & ranking logic (pure, tested)
│   ├── naukri_client.py    # Playwright browser automation
│   └── application_log.py  # dedup ledger of applied jobs
├── tests/                  # pytest unit tests
├── data/
│   └── sample_resume.txt   # example resume for a dry run
├── config.yaml             # search & matching criteria
├── .env.example            # credential template
└── requirements.txt
```

## 🛠️ Notes & limitations

- **Selectors drift:** Naukri changes its HTML often. Selectors in
  `naukri_client.py` use fallbacks, but if scraping returns 0 cards, the
  selectors likely need updating — that's the first place to look.
- **Questionnaires:** Some postings ask recruiter questions after "Apply".
  The agent detects these and records them as `needs-questionnaire` rather than
  guessing answers — apply to those manually.
- **External applications:** Jobs that redirect to a company's own site are
  skipped (recorded as `external-apply-skipped`).
- **Salary filtering:** Many Naukri posts hide CTC ("Not disclosed"); these are
  allowed through rather than discarded, since excluding them would drop most
  results. Tighten `must_include_any` / `min_skill_matches` if you want stricter.

## 📄 License

MIT — for personal use. You are responsible for complying with Naukri's Terms of Service.
