import os


def get_database_url() -> str:
    database_url = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://rag_user:rag_password@postgres:5432/rag_db",
    ).strip()

    if database_url.startswith("postgresql+psycopg://"):
        return database_url.replace("postgresql+psycopg://", "postgresql://", 1)

    return database_url


def get_env_int(name: str, default: int, minimum: int | None = None) -> int:
    raw = os.getenv(name, str(default)).strip()
    try:
        value = int(raw)
    except ValueError:
        value = default

    if minimum is not None and value < minimum:
        return minimum

    return value


def get_env_float(name: str, default: float, minimum: float | None = None) -> float:
    raw = os.getenv(name, str(default)).strip()
    try:
        value = float(raw)
    except ValueError:
        value = default

    if minimum is not None and value < minimum:
        return minimum

    return value


def get_log_level() -> str:
    return os.getenv("LOG_LEVEL", "INFO").upper().strip() or "INFO"
