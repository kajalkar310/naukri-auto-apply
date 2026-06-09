"""Naukri auto-apply agent — CLI entry point.

Pipeline:
  1. Parse skills from your resume.
  2. Build a Java-role search using those skills + the configured experience/salary filters.
  3. Scrape & rank matching jobs.
  4. In --dry-run (default): print what it WOULD apply to.
     In --apply: log in and actually apply, respecting caps & dedup.

Safety defaults: dry-run unless --apply is passed; per-run application cap;
already-applied jobs are skipped; human-like randomized delays.
"""
from __future__ import annotations

import argparse
import os
import random
import sys
import time
from pathlib import Path

import yaml
from dotenv import load_dotenv

# Allow running both as `python -m src.agent` and `python src/agent.py`.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.application_log import ApplicationLog
from src.matcher import rank_jobs
from src.resume_parser import parse_resume

ROOT = Path(__file__).resolve().parent.parent


def load_config(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def build_keywords(role_keyword: str, skills: list[str], top_n: int = 4) -> str:
    """Combine the base role with the strongest resume skills into a query."""
    # Prioritise core Java backend skills if present.
    priority = ["Spring Boot", "Spring", "Microservices", "Hibernate", "J2EE", "REST"]
    ordered = [s for s in priority if s in skills]
    ordered += [s for s in skills if s not in ordered]
    picked = ordered[:top_n]
    return " ".join([role_keyword, *picked]).strip()


def print_banner(title: str) -> None:
    print("\n" + "=" * 64)
    print(f"  {title}")
    print("=" * 64)


def run(args: argparse.Namespace) -> int:
    cfg = load_config(Path(args.config))

    # 1. Resume → skills
    print_banner("1. Parsing resume")
    resume = parse_resume(args.resume)
    skills = resume["skills"]
    if not skills:
        print("✗ No skills detected in the resume. Check the file/format.")
        return 2
    print(f"  Detected experience : {resume['years_of_experience']} years")
    print(f"  Skills ({len(skills)}) : {', '.join(skills)}")

    # Sanity warning if resume experience falls outside the target band.
    yoe = resume["years_of_experience"]
    band = (cfg["search"]["experience_min"], cfg["search"]["experience_max"])
    if yoe is not None and not (band[0] <= yoe <= band[1]):
        print(f"  ⚠ Resume experience {yoe}y is outside target band {band[0]}-{band[1]}y.")

    keywords = build_keywords(cfg["search"]["role_keyword"], skills)
    print(f"  Search query        : {keywords!r}")

    # 2. Scrape + rank
    print_banner("2. Searching Naukri")
    # Import here so dry-run logic stays testable even without Playwright installed.
    from src.naukri_client import NaukriClient

    log = ApplicationLog()
    mode = "APPLY" if args.apply else "DRY-RUN"
    print(f"  Mode                : {mode}")
    print(f"  Already applied     : {log.count()} jobs on record")

    with NaukriClient(cfg, headless=args.headless) as client:
        if args.apply:
            email = os.getenv("NAUKRI_EMAIL")
            password = os.getenv("NAUKRI_PASSWORD")
            if not email or not password:
                print("✗ NAUKRI_EMAIL / NAUKRI_PASSWORD missing. Copy .env.example → .env")
                return 2
            print("  Logging in ...")
            client.login(email, password)
            print("  ✓ Logged in")

        jobs = list(client.iter_search_results(keywords))
        print(f"  Scraped {len(jobs)} job cards")

        ranked = rank_jobs(jobs, skills, cfg)
        print(f"  {len(ranked)} jobs match all criteria "
              f"(exp {band[0]}-{band[1]}y, "
              f"₹{cfg['search']['salary_min_lpa']}-{cfg['search']['salary_max_lpa']} LPA, "
              f"≥{cfg['matching']['min_skill_matches']} skills)")

        # 3. Apply / report
        print_banner(f"3. {'Applying' if args.apply else 'Would apply'} to matched jobs")
        cap = cfg["limits"]["max_applications_per_run"]
        applied = 0
        for i, r in enumerate(ranked, 1):
            job = r.job
            if log.has_applied(job.job_id):
                print(f"  [{i}] ⏭  already applied: {job.title} @ {job.company}")
                continue
            if applied >= cap:
                print(f"  Reached per-run cap of {cap}. Stopping.")
                break

            head = (f"  [{i}] {job.title} @ {job.company} | {job.experience_text} | "
                    f"{job.salary_text or 'CTC n/a'} | match={r.skill_score} "
                    f"({', '.join(r.matched_skills[:5])})")
            print(head)

            if not args.apply:
                continue

            ok, status = client.apply_to_job(job)
            log.record(job.job_id, job.title, job.company, status=status)
            symbol = "✓" if ok else "✗"
            print(f"        {symbol} {status}")
            if ok:
                applied += 1
            d = cfg["limits"]["delay_between_applies"]
            time.sleep(random.uniform(d[0], d[1]))

        print_banner("Summary")
        if args.apply:
            print(f"  Applied this run : {applied}")
        else:
            print(f"  Matches found    : {len(ranked)} (run again with --apply to submit)")
        print(f"  Total on record  : {log.count()}")

    return 0


def main(argv: list[str] | None = None) -> int:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="Naukri Java-developer auto-apply agent")
    parser.add_argument("--resume", required=True, help="Path to resume (.pdf/.docx/.txt)")
    parser.add_argument("--config", default=str(ROOT / "config.yaml"), help="Path to config.yaml")
    parser.add_argument("--apply", action="store_true",
                        help="Actually apply (default is a safe dry-run)")
    parser.add_argument("--headless", action="store_true",
                        help="Run the browser headless (default: visible window)")
    args = parser.parse_args(argv)

    try:
        return run(args)
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
