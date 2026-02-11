"""
config.py

Centralised configuration management for the timesheet automation system.
Loads environment variables and exposes typed configuration values.
"""

import os
from dataclasses import dataclass



from dotenv import load_dotenv

# Load environment variables from .env file if it exists
load_dotenv()

@dataclass(frozen=True)
class Config:
    # Microsoft Graph / Azure (app auth - Calendars.Read.All application permission)
    GRAPH_TENANT_ID: str
    GRAPH_CLIENT_ID: str
    GRAPH_CLIENT_SECRET: str

    # WorkGuru
    WORKGURU_API_KEY: str
    WORKGURU_BASE_URL: str
    WORKGURU_SECRET: str
    WORKGURU_USER_NAME: str  # User's full name in WorkGuru (must match database)
    

    # Feature flags
    USE_TEAMS_DURATION: bool

    # General
    TIMEZONE: str


def _get_env(name: str, required: bool = True, default=None) -> str:
    value = os.getenv(name, default)
    if required and not value:
        raise EnvironmentError(f"Missing required environment variable: {name}")
    return value


def _get_bool_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.lower() in ("1", "true", "yes", "on")


def load_config() -> Config:
    """
    Loads configuration from environment variables.
    Fails fast if required variables are missing.
    """

    graph_tenant_id = (_get_env("GRAPH_TENANT_ID") or "").strip()
    if not graph_tenant_id:
        raise EnvironmentError("GRAPH_TENANT_ID is required and must be non-empty (used for Azure token endpoint)")

    return Config(
        GRAPH_TENANT_ID=graph_tenant_id,
        GRAPH_CLIENT_ID=_get_env("GRAPH_CLIENT_ID"),
        GRAPH_CLIENT_SECRET=_get_env("GRAPH_CLIENT_SECRET"),

        WORKGURU_API_KEY=_get_env("WORKGURU_API_KEY"),
        WORKGURU_BASE_URL=_get_env(
            "WORKGURU_BASE_URL",
            default="https://api.workguru.io"
        ),
        WORKGURU_SECRET=_get_env("WORKGURU_SECRET"),
        WORKGURU_USER_NAME=_get_env("WORKGURU_USER_NAME", required=False, default=""),

        USE_TEAMS_DURATION=_get_bool_env("USE_TEAMS_DURATION", default=True),

        TIMEZONE=_get_env("TIMEZONE", default="Australia/Sydney"),
    )
