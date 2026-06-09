"""Unit tests for the pure matching logic (no browser needed)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.matcher import (
    Job,
    parse_range,
    ranges_overlap,
    experience_matches,
    salary_matches,
    must_include_matches,
    score_skills,
    rank_jobs,
)

CFG = {
    "search": {
        "role_keyword": "Java Developer",
        "experience_min": 6,
        "experience_max": 8,
        "salary_min_lpa": 15,
        "salary_max_lpa": 20,
    },
    "matching": {
        "min_skill_matches": 3,
        "fuzzy_threshold": 85,
        "must_include_any": ["java", "spring", "microservices"],
    },
}

SKILLS = ["Java", "Spring Boot", "Microservices", "Hibernate", "AWS", "Kafka"]


def test_parse_range_variants():
    assert parse_range("6-9 Yrs") == (6, 9)
    assert parse_range("7 Yrs") == (7, 7)
    assert parse_range("15 - 22 LPA") == (15, 22)
    assert parse_range("Not disclosed") is None
    assert parse_range("") is None


def test_ranges_overlap():
    assert ranges_overlap((6, 8), (7, 9))
    assert ranges_overlap((6, 8), (8, 10))      # touch at a point
    assert not ranges_overlap((6, 8), (9, 11))


def test_experience_matches_within_band():
    job = Job(job_id="1", title="Java Dev", company="X", experience_text="6-9 Yrs")
    assert experience_matches(job, 6, 8)


def test_experience_outside_band_rejected():
    job = Job(job_id="1", title="Java Dev", company="X", experience_text="10-14 Yrs")
    assert not experience_matches(job, 6, 8)


def test_experience_missing_is_allowed():
    job = Job(job_id="1", title="Java Dev", company="X", experience_text="")
    assert experience_matches(job, 6, 8)


def test_salary_matches_and_not_disclosed():
    in_band = Job(job_id="1", title="t", company="c", salary_text="16-19 LPA")
    out_band = Job(job_id="2", title="t", company="c", salary_text="30-40 LPA")
    undisclosed = Job(job_id="3", title="t", company="c", salary_text="Not disclosed")
    assert salary_matches(in_band, 15, 20)
    assert not salary_matches(out_band, 15, 20)
    assert salary_matches(undisclosed, 15, 20)  # don't exclude undisclosed


def test_must_include_guard_rejects_unrelated():
    js_only = Job(job_id="1", title="JavaScript Frontend Dev", company="c",
                  description="React Angular Node")
    assert not must_include_matches(js_only, CFG["matching"]["must_include_any"])

    java_role = Job(job_id="2", title="Senior Java Engineer", company="c",
                    description="Spring Boot microservices")
    assert must_include_matches(java_role, CFG["matching"]["must_include_any"])


def test_score_skills_counts_matches():
    job = Job(job_id="1", title="Java Backend", company="c",
              description="Spring Boot, Microservices, Hibernate and Kafka")
    score, matched = score_skills(job, SKILLS, fuzzy_threshold=85)
    assert score >= 4
    assert "Spring Boot" in matched
    assert "Kafka" in matched


def test_rank_jobs_filters_and_orders():
    good = Job(job_id="g", title="Senior Java Developer", company="Acme",
               experience_text="6-8 Yrs", salary_text="16-19 LPA",
               description="Java Spring Boot Microservices Hibernate AWS Kafka")
    wrong_exp = Job(job_id="e", title="Java Developer", company="B",
                    experience_text="2-4 Yrs", salary_text="16 LPA",
                    description="Java Spring Boot Microservices")
    wrong_sal = Job(job_id="s", title="Java Developer", company="C",
                    experience_text="6-8 Yrs", salary_text="40-50 LPA",
                    description="Java Spring Boot Microservices")
    unrelated = Job(job_id="u", title="Frontend Dev", company="D",
                    experience_text="6-8 Yrs", salary_text="18 LPA",
                    description="React Angular TypeScript")
    too_few = Job(job_id="f", title="Java Developer", company="E",
                  experience_text="6-8 Yrs", salary_text="18 LPA",
                  description="Java only")

    ranked = rank_jobs([good, wrong_exp, wrong_sal, unrelated, too_few], SKILLS, CFG)
    ids = [r.job.job_id for r in ranked]
    assert ids == ["g"]  # only the fully-eligible job survives
    assert ranked[0].skill_score >= 3
