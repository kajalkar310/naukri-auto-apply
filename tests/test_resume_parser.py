"""Unit tests for resume skill extraction."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.resume_parser import extract_skills, extract_years_of_experience

SAMPLE = """
Rahul Sharma — Senior Java Developer
7 years of experience building scalable backend systems.

Skills: Java, Spring Boot, Spring MVC, Hibernate, Microservices, REST APIs,
Kafka, Docker, Kubernetes, AWS, MySQL, PostgreSQL, Git, Jenkins, JUnit, Mockito.
"""


def test_extract_skills_finds_core_java_stack():
    skills = extract_skills(SAMPLE)
    for expected in ["Java", "Spring Boot", "Hibernate", "Microservices", "Kafka", "AWS"]:
        assert expected in skills


def test_extract_years_of_experience():
    assert extract_years_of_experience(SAMPLE) == 7.0
    assert extract_years_of_experience("8+ years of experience") == 8.0
    assert extract_years_of_experience("Experience: 6 yrs") == 6.0
    assert extract_years_of_experience("no number here") is None
