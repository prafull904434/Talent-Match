"""Skill taxonomy: normalises aliases ("k8s" -> "kubernetes") so both sides match on the same names.

Extend SKILL_ALIASES with your company's own vocabulary.
"""
import re

SKILL_ALIASES: dict[str, list[str]] = {
    # Languages
    "python": ["python3", "py"],
    "java": ["core java", "java8", "java 8", "java 11", "java 17"],
    "javascript": ["js", "es6", "ecmascript"],
    "typescript": ["ts"],
    "go": ["golang"],
    "c++": ["cpp"],
    "c#": ["csharp", "c sharp"],
    "rust": [],
    "kotlin": [],
    "scala": [],
    "ruby": [],
    "php": [],
    "sql": ["mysql", "t-sql", "pl/sql", "plsql"],
    # Backend / frameworks
    "django": [],
    "flask": [],
    "fastapi": ["fast api"],
    "spring boot": ["springboot", "spring"],
    "node.js": ["nodejs", "node", "express", "express.js"],
    "react": ["reactjs", "react.js"],
    "angular": ["angularjs"],
    "vue": ["vuejs", "vue.js"],
    "next.js": ["nextjs"],
    "graphql": [],
    "rest api": ["rest", "restful", "rest apis", "restful apis"],
    "microservices": ["microservice"],
    "grpc": [],
    # Data
    "postgresql": ["postgres", "psql"],
    "mongodb": ["mongo"],
    "redis": [],
    "elasticsearch": ["elastic search", "opensearch"],
    "kafka": ["apache kafka"],
    "rabbitmq": [],
    "spark": ["apache spark", "pyspark"],
    "airflow": ["apache airflow"],
    "snowflake": [],
    "pandas": [],
    "numpy": [],
    "etl": [],
    "data warehousing": ["data warehouse"],
    # Cloud / DevOps
    "aws": ["amazon web services", "ec2", "s3", "lambda"],
    "gcp": ["google cloud", "google cloud platform"],
    "azure": ["microsoft azure"],
    "docker": ["containers", "containerization"],
    "kubernetes": ["k8s", "eks", "gke", "aks"],
    "terraform": ["iac", "infrastructure as code"],
    "ci/cd": ["cicd", "ci cd", "jenkins", "github actions", "gitlab ci"],
    "linux": ["unix"],
    # AI / ML
    "machine learning": ["ml"],
    "deep learning": ["dl"],
    "pytorch": ["torch"],
    "tensorflow": ["tf", "keras"],
    "scikit-learn": ["sklearn", "scikit learn"],
    "nlp": ["natural language processing"],
    "llm": ["llms", "large language models", "genai", "generative ai"],
    "rag": ["retrieval augmented generation", "retrieval-augmented generation"],
    "computer vision": ["cv", "opencv"],
    "mlops": [],
    # Other
    "git": ["github", "gitlab"],
    "agile": ["scrum", "kanban"],
    "system design": ["distributed systems"],
    "testing": ["unit testing", "pytest", "junit", "tdd"],
    "html": ["html5"],
    "css": ["css3", "tailwind", "sass"],
    "figma": [],
    "power bi": ["powerbi"],
    "tableau": [],
    "excel": ["ms excel"],
    "communication": [],
    "leadership": ["team lead", "mentoring"],
}

# Aliases that are too ambiguous to detect inside free text (still normalised when given as a skill).
_AMBIGUOUS_IN_TEXT = {"py", "ts", "tf", "cv", "dl", "ml", "go", "node", "rest", "spring", "mongo", "s3"}

_ALIAS_TO_CANONICAL: dict[str, str] = {}
for canonical, aliases in SKILL_ALIASES.items():
    _ALIAS_TO_CANONICAL[canonical] = canonical
    for alias in aliases:
        _ALIAS_TO_CANONICAL[alias] = canonical


def normalize_skill(skill: str) -> str:
    key = re.sub(r"\s+", " ", skill.strip().lower())
    return _ALIAS_TO_CANONICAL.get(key, key)


def normalize_skills(skills: list[str]) -> list[str]:
    seen: dict[str, None] = {}
    for s in skills:
        if s and s.strip():
            seen[normalize_skill(s)] = None
    return list(seen)


def _term_pattern(term: str) -> re.Pattern:
    return re.compile(r"(?<![a-z0-9+#.])" + re.escape(term) + r"(?![a-z0-9+#])")


_TEXT_PATTERNS: list[tuple[re.Pattern, str]] = []
for _term, _canonical in sorted(_ALIAS_TO_CANONICAL.items(), key=lambda kv: -len(kv[0])):
    if _term in _AMBIGUOUS_IN_TEXT:
        continue
    _TEXT_PATTERNS.append((_term_pattern(_term), _canonical))
# "Go" as a language is only detected with a clear signal.
_TEXT_PATTERNS.append((re.compile(r"\bgo(?=\s*(?:lang|developer|programming|,|/|\)|\s+and\b))"), "go"))
_TEXT_PATTERNS.append((re.compile(r"(?:^|\n)\s*[-•*]?\s*go\s*(?=$|\n)"), "go"))  # "- Go" as a list item


def extract_skills_from_text(text: str) -> list[str]:
    """Find known skills mentioned in free text (used for rule-based scoring and the offline mock LLM)."""
    lowered = text.lower()
    found: dict[str, None] = {}
    for pattern, canonical in _TEXT_PATTERNS:
        if pattern.search(lowered):
            found[canonical] = None
    return list(found)


def normalize_text_for_embedding(text: str) -> str:
    """Replace known aliases with canonical names so 'k8s' and 'kubernetes' embed close together."""
    lowered = text.lower()
    for pattern, canonical in _TEXT_PATTERNS:
        lowered = pattern.sub(canonical, lowered)
    return lowered
