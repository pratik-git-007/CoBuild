"""Canonical skill names and their known variants.

The master list mirrors ``app.seed.SKILL_TAXONOMY``. Every entry is
``canonical name -> [variants]``; variants never need to be unique across
entries (first match wins in :func:`app.matching.normalize.normalize_skill`).

Add a new canonical skill by adding a row here *and* to the taxonomy so the
skill exists in the database. New canonical names are matched case- and
punctuation-insensitively, so "JS" -> "JavaScript" works without touching any
scoring code.
"""
from __future__ import annotations

# Keys must be the exact canonical name stored in the ``skills`` table.
ALIASES: dict[str, list[str]] = {
    # --- programming ------------------------------------------------------ #
    "Python": ["python3", "py", "python 3"],
    "JavaScript": ["js", "javascript", "ecmascript", "es6", "es2015", "vanilla js", "javascript es6"],
    "TypeScript": ["ts", "typescript", "typed javascript"],
    "C++": ["cpp", "cplusplus", "c plus plus", "c++11", "c++17"],
    "Java": ["core java", "java se", "java ee"],
    "Go": ["golang", "go lang"],
    "Rust": ["rustlang", "rust lang"],
    "Competitive Programming": ["cp", "codeforces", "leetcode", "icpc", "competitive coding"],
    "Algorithms": [
        "dsa",
        "data structures",
        "data structures and algorithms",
        "algorithm design",
        "algorithms and data structures",
    ],
    # --- frontend --------------------------------------------------------- #
    "React": ["reactjs", "react.js", "react js", "react 18", "react hooks"],
    "Next.js": ["nextjs", "next.js", "next js", "next 14", "next 15"],
    "Frontend Development": [
        "frontend",
        "front end",
        "front-end",
        "frontend dev",
        "client side",
        "client-side",
    ],
    "HTML/CSS": ["html", "css", "html5", "css3", "html css", "html5 css3", "semantic html"],
    "Vue.js": ["vue", "vuejs", "vue.js", "vue 3", "vue3"],
    # --- backend ---------------------------------------------------------- #
    "Node.js": ["node", "nodejs", "node.js", "node js", "express", "express.js"],
    "FastAPI": ["fast api", "fastapi framework"],
    "Django": ["django rest framework", "drf"],
    "Spring": ["spring boot", "springboot", "java spring"],
    "Backend Development": [
        "backend",
        "back end",
        "back-end",
        "backend dev",
        "server side",
        "server-side",
    ],
    "REST APIs": ["rest", "rest api", "restful", "restful api", "restful apis", "api design", "apis"],
    # --- databases -------------------------------------------------------- #
    "SQL": ["sql queries", "structured query language", "sql server"],
    "PostgreSQL": ["postgres", "psql", "pg", "postgresql 16"],
    "MongoDB": ["mongo", "mongodb atlas", "mongoose"],
    "Databases": ["database", "dbms", "database design", "data modeling", "data modelling"],
    # --- data ------------------------------------------------------------- #
    "Data Analysis": ["data analytics", "analytics", "eda", "exploratory data analysis"],
    "Data Visualization": [
        "dataviz",
        "data viz",
        "charts",
        "dashboards",
        "tableau",
        "power bi",
        "plotly",
    ],
    "Pandas": ["pandas dataframe", "dataframes", "dataframe"],
    # --- ai --------------------------------------------------------------- #
    "Machine Learning": ["ml", "machine-learning", "supervised learning", "scikit-learn", "sklearn", "ml models"],
    "Deep Learning": ["dl", "neural networks", "neural nets", "cnn", "rnn", "transformers models"],
    "PyTorch": ["torch", "pytorch lightning"],
    "Natural Language Processing": ["nlp", "natural language", "text processing", "text mining"],
    "Computer Vision": ["cv", "opencv", "image processing", "vision models"],
    "LLM APIs": [
        "llm",
        "llms",
        "openai api",
        "anthropic api",
        "gemini api",
        "chatgpt api",
        "llm integration",
        "llm api",
    ],
    "Prompt Engineering": ["prompting", "prompt design", "prompt tuning"],
    # --- design ----------------------------------------------------------- #
    "UI/UX Design": [
        "ui",
        "ux",
        "ui ux",
        "ui/ux",
        "user experience",
        "user interface",
        "product design",
        "interaction design",
        "wireframing",
        "prototyping",
    ],
    "Figma": ["figma design", "figma prototyping", "figjam"],
    "Graphic Design": ["graphics", "graphic designer", "photoshop", "illustrator", "illustration"],
    # --- mobile ----------------------------------------------------------- #
    "Flutter": ["flutter dart", "flutter framework"],
    "React Native": ["react-native", "reactnative", "rn"],
    "Mobile Development": ["mobile", "mobile dev", "app development", "ios", "mobile apps"],
    "Android": ["android studio", "kotlin", "jetpack compose", "android sdk"],
    "Dart": ["dart language"],
    # --- devops ----------------------------------------------------------- #
    "Docker": ["dockerfile", "docker compose", "docker-compose", "containers", "containerization"],
    "Kubernetes": ["k8s", "kube", "helm", "kubectl"],
    "CI/CD": [
        "cicd",
        "ci cd",
        "continuous integration",
        "continuous delivery",
        "continuous deployment",
        "ci/cd pipeline",
    ],
    "GitHub Actions": ["gh actions", "gha", "github workflows", "github workflow"],
    "AWS": ["amazon web services", "ec2", "s3", "lambda", "aws cloud"],
    "Cloud": ["cloud computing", "gcp", "google cloud", "azure", "cloud infrastructure"],
    # --- tools ------------------------------------------------------------ #
    "Git": ["git version control", "version control", "git flow", "gitflow"],
    "GitHub": ["git hub", "github", "pull requests", "github repos"],
    "Testing/QA": ["qa", "quality assurance", "manual testing", "test plans", "testing"],
    "Software Testing": [
        "unit testing",
        "integration testing",
        "pytest",
        "jest",
        "test automation",
        "automated testing",
        "selenium",
        "cypress",
        "playwright",
    ],
    # --- management / business -------------------------------------------- #
    "Product Management": ["pm", "product manager", "product owner", "roadmapping", "product strategy"],
    "Agile": ["scrum", "kanban", "sprint planning", "agile methodology", "standups"],
    "Marketing": ["growth marketing", "digital marketing", "seo", "content marketing"],
    "Growth": ["growth hacking", "user acquisition", "growth strategy"],
    # --- web3 / security -------------------------------------------------- #
    "Blockchain": ["web3", "web 3", "ethereum", "smart contracts", "defi"],
    "Solidity": ["solidity contracts", "evm"],
    "Cybersecurity": ["security", "infosec", "appsec", "penetration testing", "pentesting", "owasp"],
}

# Short/acronym variants that are too ambiguous for free-text scanning
# ("go to the store", "pm me"). They still normalize when the whole input is
# just the variant, e.g. a skill chip typed as "Go".
AMBIGUOUS_KEYS: frozenset[str] = frozenset(
    {
        "go",
        "py",
        "ts",
        "js",
        "ml",
        "dl",
        "cv",
        "cp",
        "pm",
        "rn",
        "qa",
        "ui",
        "ux",
        "pg",
        "dbms",
        "gcp",
        "gha",
        "evm",
        "cnn",
        "rnn",
        "seo",
        "drf",
        "prs",
    }
)
