from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_DB_PATH = DATA_DIR / "vagas.db"

TIMEZONE_NAME = "America/Sao_Paulo"
TZ = ZoneInfo(TIMEZONE_NAME)

# Dias oficiais de postagem: Terça (1) e Sexta (4)
POSTING_WEEKDAYS: tuple[int, ...] = (1, 4)
DEFAULT_CYCLE_HOUR = 9
DEFAULT_CYCLE_MINUTE = 0


@dataclass(frozen=True)
class LinkedInSearchQuery:
    keywords: str
    experience_levels: tuple[str, ...] = ("1", "2")  # 1=Internship, 2=Entry level
    hint_level: str | None = None


@dataclass(frozen=True)
class IndeedSearchQuery:
    keywords: str
    hint_level: str | None = None


def _or_group(terms: tuple[str, ...]) -> str:
    formatted = [f'"{t}"' if " " in t and not t.startswith('"') else t for t in terms]
    return "(" + " OR ".join(formatted) + ")"


# Grupos de áreas e stacks tech (fáceis de manter e combinados com OR para evitar excesso de 429)
TECH_GENERAL_TERMS = (
    "tecnologia",
    "ti",
    "desenvolvimento",
    "software",
    "programacao",
    "engenharia de software",
)

BACKEND_STACKS = (
    "python",
    "php",
    "laravel",
    "java",
    "spring",
    "csharp",
    "dotnet",
    "node",
    "golang",
    "ruby",
    "rust",
    "swift",
    "kotlin",
    "dart",
    "typescript",
    "go",

)

FRONTEND_FULLSTACK_TERMS = (
    "frontend",
    "backend",
    "fullstack",
    "javascript",
    "typescript",
    "react",
    "vue",
    "angular",
)

MOBILE_STACKS = (
    "mobile",
    "flutter",
    "react native",
    "android",
    "ios",

)

DATA_TERMS = (
    "dados",
    "engenharia de dados",
    "arquitetura de dados",
    "ciencia de dados",
    "analytics",
    "business intelligence",
    "power bi",
    "sql",
    "data engineer",
    "data analyst",
    "data science",
)

AI_ML_TERMS = (
    "inteligencia artificial",
    "ai engineer",
    "engenharia de IA",
    "machine learning",
    "mlops",
    "deep learning",
    "llm",
    "genai",
    "nlp",
    "visao computacional",
)

QA_INFRA_SEC_TERMS = (
    "qa",
    "qualidade de software",
    "tester",
    "devops",
    "cloud",
    "seguranca informacao",
    "infraestrutura",
    "redes",
    "suporte ti",
)

PRODUCT_LOWCODE_TERMS = (
    "ux",
    "ui",
    "product design",
    "produto",
    "automacao",
    "rpa",
    "salesforce",
    "sap",
)

DEFAULT_LINKEDIN_QUERIES: tuple[LinkedInSearchQuery, ...] = (
    # Estágio (9 queries)
    LinkedInSearchQuery(f"estagio {_or_group(TECH_GENERAL_TERMS)}", ("1",), "estagio"),
    LinkedInSearchQuery(f"estagio {_or_group(BACKEND_STACKS)}", ("1",), "estagio"),
    LinkedInSearchQuery(f"estagio {_or_group(FRONTEND_FULLSTACK_TERMS)}", ("1",), "estagio"),
    LinkedInSearchQuery(f"estagio {_or_group(MOBILE_STACKS)}", ("1",), "estagio"),
    LinkedInSearchQuery(f"estagio {_or_group(DATA_TERMS)}", ("1",), "estagio"),
    LinkedInSearchQuery(f"estagio {_or_group(AI_ML_TERMS)}", ("1",), "estagio"),
    LinkedInSearchQuery(f"estagio {_or_group(QA_INFRA_SEC_TERMS)}", ("1",), "estagio"),
    LinkedInSearchQuery(f"estagio {_or_group(PRODUCT_LOWCODE_TERMS)}", ("1",), "estagio"),
    LinkedInSearchQuery('("software engineer" OR developer OR "data engineer" OR "ai engineer" OR "machine learning") intern', ("1",), "estagio"),
    # Trainee (3 queries — programas de trainee costumam ser por área, não por stack)
    LinkedInSearchQuery(f"trainee {_or_group(TECH_GENERAL_TERMS)}", ("1", "2"), "trainee"),
    LinkedInSearchQuery(f"trainee {_or_group(DATA_TERMS + AI_ML_TERMS[:4])}", ("1", "2"), "trainee"),
    LinkedInSearchQuery('("software engineer" OR tech OR data OR ai) trainee', ("1", "2"), "trainee"),
    # Júnior (9 queries)
    LinkedInSearchQuery('(desenvolvedor OR programador OR "engenheiro de software") (junior OR jr)', ("2",), "junior"),
    LinkedInSearchQuery(f"{_or_group(BACKEND_STACKS)} (junior OR jr)", ("2",), "junior"),
    LinkedInSearchQuery(f"{_or_group(FRONTEND_FULLSTACK_TERMS)} (junior OR jr)", ("2",), "junior"),
    LinkedInSearchQuery(f"{_or_group(MOBILE_STACKS)} (junior OR jr)", ("2",), "junior"),
    LinkedInSearchQuery(f"{_or_group(DATA_TERMS)} (junior OR jr)", ("2",), "junior"),
    LinkedInSearchQuery(f"{_or_group(AI_ML_TERMS)} (junior OR jr)", ("2",), "junior"),
    LinkedInSearchQuery(f"{_or_group(QA_INFRA_SEC_TERMS)} (junior OR jr)", ("2",), "junior"),
    LinkedInSearchQuery(f"{_or_group(PRODUCT_LOWCODE_TERMS)} (junior OR jr)", ("2",), "junior"),
    LinkedInSearchQuery('junior ("software engineer" OR developer OR "data engineer" OR "ai engineer" OR mlops)', ("2",), "junior"),
)


DEFAULT_INDEED_QUERIES: tuple[IndeedSearchQuery, ...] = (
    # Estágio
    IndeedSearchQuery("estagio tecnologia", "estagio"),
    IndeedSearchQuery("estagio desenvolvimento software", "estagio"),
    IndeedSearchQuery("estagio dados", "estagio"),
    IndeedSearchQuery("estagio inteligencia artificial", "estagio"),
    IndeedSearchQuery("estagio ti suporte infraestrutura", "estagio"),
    IndeedSearchQuery("estagio qa qualidade software", "estagio"),
    IndeedSearchQuery("estagio ux ui produto", "estagio"),
    # Trainee
    IndeedSearchQuery("trainee tecnologia", "trainee"),
    IndeedSearchQuery("trainee ti dados", "trainee"),
    # Júnior
    IndeedSearchQuery("desenvolvedor junior", "junior"),
    IndeedSearchQuery("desenvolvedor frontend backend fullstack junior", "junior"),
    IndeedSearchQuery("analista de dados junior", "junior"),
    IndeedSearchQuery("engenheiro de dados junior", "junior"),
    IndeedSearchQuery("inteligencia artificial machine learning junior", "junior"),
    IndeedSearchQuery("qa tester junior", "junior"),
    IndeedSearchQuery("devops cloud suporte ti junior", "junior"),
    IndeedSearchQuery("ux ui designer junior", "junior"),
)


DEFAULT_INHIRE_TENANTS: tuple[str, ...] = (
    "alelo",
    "algar",
    "alice",
    "amcom",
    "azion",
    "brivia",
    "brq",
    "celcoin",
    "cielo",
    "contaazul",
    "contabilizei",
    "cora",
    "cubos",
    "dock",
    "enjoei",
    "extremegroup",
    "indicium",
    "intera",
    "involves",
    "iteris",
    "listo",
    "loggi",
    "luby",
    "magalu",
    "matera",
    "meliuz",
    "neoway",
    "nstech",
    "objective",
    "olist",
    "peers",
    "pitang",
    "pravaler",
    "programmers",
    "qive",
    "radix",
    "sallve",
    "unico",
    "v4company",
    "vitru",
    "warren",
)


@dataclass
class AppConfig:
    db_path: Path = DEFAULT_DB_PATH
    timezone: ZoneInfo = TZ
    linkedin_location: str = "Brazil"
    linkedin_geo_id: str = "106057199"
    linkedin_queries: tuple[LinkedInSearchQuery, ...] = DEFAULT_LINKEDIN_QUERIES
    linkedin_pages_per_query: int = 2  # ~10 resultados por página no endpoint público
    linkedin_fetch_details: bool = True
    linkedin_max_detail_fetches: int = 50
    linkedin_request_delay_sec: float = 1.2
    indeed_location: str = "Brasil"
    indeed_country: str = "Brazil"
    indeed_queries: tuple[IndeedSearchQuery, ...] = DEFAULT_INDEED_QUERIES
    indeed_pages_per_query: int = 2
    indeed_results_per_page: int = 15
    indeed_request_delay_sec: float = 0.6
    inhire_tenants: tuple[str, ...] = DEFAULT_INHIRE_TENANTS
    inhire_max_workers: int = 8
    inhire_max_detail_fetches: int = 120
    window_safety_margin_sec: int = 1800  # 30 min de margem no f_TPR para não perder bordas
    default_hashtags: tuple[str, ...] = ("#VagasTech", "#BolhaDev")
    extra_keywords_blacklist: tuple[str, ...] = field(default_factory=tuple)

    def with_scan_overrides(
        self,
        *,
        pages_per_query: int | None = None,
        fetch_details: bool | None = None,
    ) -> AppConfig:
        """Retorna uma nova instância aplicando overrides de execução sem cópia manual de campos."""
        updates: dict[str, object] = {}
        if pages_per_query is not None:
            updates["linkedin_pages_per_query"] = pages_per_query
            updates["indeed_pages_per_query"] = pages_per_query
        if fetch_details is not None:
            updates["linkedin_fetch_details"] = fetch_details
        return replace(self, **updates) if updates else self
