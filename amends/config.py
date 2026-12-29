"""Settings from the environment. A local .env file is read if present."""

import os
from pathlib import Path


def _load_dotenv() -> None:
    path = Path(__file__).resolve().parent.parent / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        name, sep, value = line.partition("=")
        if sep and not name.lstrip().startswith("#"):
            os.environ.setdefault(name.strip(), value.strip())


_load_dotenv()

if "DB_HOST" in os.environ:  # on AWS the password comes from Secrets Manager
    DATABASE_URL = (
        f"postgresql://amends:{os.environ['DB_PASSWORD']}@{os.environ['DB_HOST']}:5432/amends?sslmode=require"
    )
else:
    DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://amends:amends@localhost:15432/amends")
AZURE_BASE_URL = os.environ.get("AZURE_OPENAI_BASE_URL", "").rstrip("/")
AZURE_API_KEY = os.environ.get("AZURE_OPENAI_API_KEY", "")
BUDGET_TOTAL_USD = float(os.environ.get("BUDGET_TOTAL_USD", "60"))
BUDGET_VISITOR_DAY_USD = float(os.environ.get("BUDGET_VISITOR_DAY_USD", "5"))

MEDIUM = "gpt-5.4-mini"
LARGE = "gpt-5.4"

# US dollars per million tokens (input, output). Source: OpenAI model page, December 2026.
# Room for one answer, in tokens. Reasoning counts too, and the large model reads up to 120 decisions at once.
ROOM = {MEDIUM: 3000, LARGE: 16_000}
PRICES = {MEDIUM: (0.75, 4.50), LARGE: (2.50, 15.00)}
