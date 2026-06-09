"""Job matching & eligibility logic, kept free of any browser/HTTP concerns so it
can be unit-tested directly."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz


@dataclass
class Job:
    """A normalized representation of a Naukri search result."""

    job_id: str
    title: str
    company: str
    location: str = ""
    experience_text: str = ""   # e.g. "6-9 Yrs"
    salary_text: str = ""       # e.g. "15-22 LPA" or "Not disclosed"
    description: str = ""
    url: str = ""


@dataclass
class MatchResult:
    job: Job
    matched_skills: list[str] = field(default_factory=list)
    skill_score: int = 0
    experience_ok: bool = False
    salary_ok: bool = False
    must_include_ok: bool = False

    @property
    def eligible(self) -> bool:
        return (
            self.experience_ok
            and self.salary_ok
            and self.must_include_ok
            and self.skill_score > 0
        )


def parse_range(text: str) -> tuple[float, float] | None:
    """Parse a numeric range like '6-9', '15 - 22', or a single '7' from text.

    Returns (low, high). A single number yields (n, n). Returns None if no
    number is found (e.g. 'Not disclosed')."""
    if not text:
        return None
    nums = re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))
    if not nums:
        return None
    values = [float(n) for n in nums]
    if len(values) == 1:
        return values[0], values[0]
    return min(values), max(values)


def ranges_overlap(a: tuple[float, float], b: tuple[float, float]) -> bool:
    """True if closed intervals [a] and [b] share any point."""
    return a[0] <= b[1] and b[0] <= a[1]


def experience_matches(job: Job, want_min: float, want_max: float) -> bool:
    rng = parse_range(job.experience_text)
    if rng is None:
        # No experience stated → don't block on it.
        return True
    return ranges_overlap(rng, (want_min, want_max))


def salary_matches(job: Job, want_min: float, want_max: float) -> bool:
    rng = parse_range(job.salary_text)
    if rng is None:
        # "Not disclosed" is common; treat as acceptable rather than excluding.
        return True
    return ranges_overlap(rng, (want_min, want_max))


def _haystack(job: Job) -> str:
    return f"{job.title}\n{job.description}".lower()


def must_include_matches(job: Job, must_include_any: list[str]) -> bool:
    if not must_include_any:
        return True
    hay = _haystack(job)
    # Use word boundaries so "java" does NOT match "javascript".
    for term in must_include_any:
        pattern = r"\b" + re.escape(term.lower()) + r"\b"
        if re.search(pattern, hay):
            return True
    return False


def score_skills(job: Job, skills: list[str], fuzzy_threshold: int) -> tuple[int, list[str]]:
    """Count how many resume skills appear in the job text (substring or fuzzy)."""
    hay = _haystack(job)
    # Tokenize the haystack once for fuzzy comparison.
    tokens = set(re.findall(r"[a-zA-Z0-9+#./]+", hay))

    matched: list[str] = []
    for skill in skills:
        s = skill.lower()
        # Word-boundary substring match so "Java" doesn't match "javascript".
        if re.search(r"\b" + re.escape(s) + r"\b", hay):
            matched.append(skill)
            continue
        # Fuzzy fallback for surface variations (e.g. "springboot" vs "spring boot").
        if any(fuzz.ratio(s, tok) >= fuzzy_threshold for tok in tokens):
            matched.append(skill)
    return len(matched), matched


def evaluate_job(job: Job, skills: list[str], cfg: dict) -> MatchResult:
    """Score a single job against resume skills and the configured criteria."""
    matching = cfg["matching"]
    search = cfg["search"]

    score, matched = score_skills(job, skills, matching["fuzzy_threshold"])
    return MatchResult(
        job=job,
        matched_skills=matched,
        skill_score=score,
        experience_ok=experience_matches(
            job, search["experience_min"], search["experience_max"]
        ),
        salary_ok=salary_matches(
            job, search["salary_min_lpa"], search["salary_max_lpa"]
        ),
        must_include_ok=must_include_matches(job, matching["must_include_any"]),
    )


def rank_jobs(jobs: list[Job], skills: list[str], cfg: dict) -> list[MatchResult]:
    """Evaluate and rank jobs best-first by skill score among the eligible ones."""
    min_matches = cfg["matching"]["min_skill_matches"]
    results = [evaluate_job(j, skills, cfg) for j in jobs]
    eligible = [
        r for r in results
        if r.experience_ok and r.salary_ok and r.must_include_ok
        and r.skill_score >= min_matches
    ]
    eligible.sort(key=lambda r: r.skill_score, reverse=True)
    return eligible
