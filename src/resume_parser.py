"""Resume skill extraction.

Reads a PDF or DOCX resume and pulls out a set of technical skills by matching
the text against a curated dictionary of Java-ecosystem keywords. This keeps
the matching deterministic and avoids depending on an LLM at runtime.
"""
from __future__ import annotations

import re
from pathlib import Path

# A curated skill vocabulary for Java / backend roles. Each entry maps a
# canonical skill name to the surface forms we look for in resume text.
SKILL_VOCAB: dict[str, list[str]] = {
    "Java": [r"\bjava\b", r"\bjava\s?se\b", r"\bcore java\b"],
    "J2EE": [r"\bj2ee\b", r"\bjava ee\b", r"\bjakarta ee\b"],
    "Spring": [r"\bspring\b"],
    "Spring Boot": [r"\bspring ?boot\b"],
    "Spring MVC": [r"\bspring ?mvc\b"],
    "Spring Security": [r"\bspring ?security\b"],
    "Hibernate": [r"\bhibernate\b"],
    "JPA": [r"\bjpa\b"],
    "Microservices": [r"\bmicro ?services?\b"],
    "REST": [r"\brest(ful)?\b", r"\brest api\b"],
    "GraphQL": [r"\bgraphql\b"],
    "Kafka": [r"\bkafka\b"],
    "RabbitMQ": [r"\brabbit ?mq\b"],
    "Maven": [r"\bmaven\b"],
    "Gradle": [r"\bgradle\b"],
    "JUnit": [r"\bjunit\b"],
    "Mockito": [r"\bmockito\b"],
    "Docker": [r"\bdocker\b"],
    "Kubernetes": [r"\bkubernetes\b", r"\bk8s\b"],
    "AWS": [r"\baws\b", r"\bamazon web services\b"],
    "Azure": [r"\bazure\b"],
    "GCP": [r"\bgcp\b", r"\bgoogle cloud\b"],
    "MySQL": [r"\bmy ?sql\b"],
    "PostgreSQL": [r"\bpostgre ?sql\b", r"\bpostgres\b"],
    "Oracle": [r"\boracle\b"],
    "MongoDB": [r"\bmongo ?db\b"],
    "Redis": [r"\bredis\b"],
    "Elasticsearch": [r"\belastic ?search\b"],
    "Jenkins": [r"\bjenkins\b"],
    "CI/CD": [r"\bci/cd\b", r"\bci ?cd\b"],
    "Git": [r"\bgit\b", r"\bgithub\b", r"\bgitlab\b"],
    "Angular": [r"\bangular\b"],
    "React": [r"\breact(\.js)?\b"],
    "JavaScript": [r"\bjava ?script\b", r"\bjs\b"],
    "TypeScript": [r"\btype ?script\b"],
    "Python": [r"\bpython\b"],
    "Kotlin": [r"\bkotlin\b"],
    "Spark": [r"\bapache spark\b", r"\bspark\b"],
    "GraphDB": [r"\bneo4j\b"],
    "Terraform": [r"\bterraform\b"],
    "Linux": [r"\blinux\b"],
}


def _read_pdf(path: Path) -> str:
    import pdfplumber

    text_parts: list[str] = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text_parts.append(page.extract_text() or "")
    return "\n".join(text_parts)


def _read_docx(path: Path) -> str:
    import docx

    document = docx.Document(str(path))
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.extend(cell.text for cell in row.cells)
    return "\n".join(parts)


def _read_txt(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def extract_text(resume_path: str | Path) -> str:
    """Extract raw text from a resume file (.pdf, .docx, or .txt)."""
    path = Path(resume_path)
    if not path.exists():
        raise FileNotFoundError(f"Resume not found: {path}")

    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _read_pdf(path)
    if suffix in (".docx", ".doc"):
        return _read_docx(path)
    if suffix == ".txt":
        return _read_txt(path)
    raise ValueError(f"Unsupported resume format: {suffix} (use .pdf, .docx, or .txt)")


def extract_skills(text: str) -> list[str]:
    """Return the canonical skills found in the resume text, in vocab order."""
    lowered = text.lower()
    found: list[str] = []
    for canonical, patterns in SKILL_VOCAB.items():
        if any(re.search(p, lowered) for p in patterns):
            found.append(canonical)
    return found


def extract_years_of_experience(text: str) -> float | None:
    """Best-effort parse of total years of experience from the resume text."""
    patterns = [
        r"(\d{1,2}(?:\.\d)?)\+?\s*years?(?:\s+of)?\s+(?:experience|exp)",
        r"experience\s*[:\-]?\s*(\d{1,2}(?:\.\d)?)\+?\s*years?",
        r"(\d{1,2}(?:\.\d)?)\+?\s*yrs",
    ]
    for pat in patterns:
        m = re.search(pat, text.lower())
        if m:
            try:
                return float(m.group(1))
            except ValueError:
                continue
    return None


def parse_resume(resume_path: str | Path) -> dict:
    """High-level entry point: returns skills + detected experience."""
    text = extract_text(resume_path)
    return {
        "skills": extract_skills(text),
        "years_of_experience": extract_years_of_experience(text),
        "char_count": len(text),
    }


if __name__ == "__main__":  # pragma: no cover - manual utility
    import sys

    if len(sys.argv) < 2:
        print("Usage: python -m src.resume_parser <resume.pdf|docx|txt>")
        raise SystemExit(1)
    result = parse_resume(sys.argv[1])
    print(f"Detected experience: {result['years_of_experience']} years")
    print(f"Skills ({len(result['skills'])}): {', '.join(result['skills'])}")
