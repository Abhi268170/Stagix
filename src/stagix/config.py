"""Settings for the stagix processes.

Secrets live in ~/.config/stagix/ (or $STAGIX_CONFIG_DIR), outside the repo. Environment variables
override the files. Each process loads only the secrets it needs: the gateways
never see the database password, and the orchestrator never sees the model key.
"""
import os
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

CONFIG_DIR = Path(os.environ.get("STAGIX_CONFIG_DIR") or Path.home() / ".config" / "stagix")


class Settings(BaseSettings):
    """Orchestrator settings."""

    model_config = SettingsConfigDict(
        env_file=(
            CONFIG_DIR / "postgres.env",
            CONFIG_DIR / "internal.env",
            CONFIG_DIR / "github-app.env",
            CONFIG_DIR / "session.env",
        ),
        extra="ignore",
    )

    postgres_user: str = "stagix"
    postgres_password: str
    postgres_db: str = "stagix"
    postgres_host: str = "127.0.0.1"
    postgres_port: int = 54329

    # Shared by the orchestrator and the gateways for their calls to each other.
    stagix_internal_secret: str
    # Signs task tokens. The gateways hold only the public half.
    task_token_private_key_path: Path = CONFIG_DIR / "task-token-private.pem"
    # The GitHub App that clones repos and opens draft pull requests.
    github_app_id: str | None = None
    github_app_private_key_path: Path = CONFIG_DIR / "github-app.pem"
    # Signs the browser session cookie.
    stagix_session_secret: str
    # Where people open the web UI. Invite links start with this.
    public_url: str = "http://localhost:8700"

    # Used only for tasks from before projects existed. Repos and their images now belong to projects.
    sandbox_images: dict[str, str] = {
        "Abhi268170/Qualys-WAS-Report-Converter": "stagix-sandbox:qualys-was-report-converter",
    }
    max_concurrent_tasks: int = 2
    # The worker starts sandboxes, so it runs only where Docker is available (not in unit tests).
    worker_enabled: bool = False

    # Used when a task names no model.
    default_model: str = "claude-opus-5-5"
    # Transcripts, diffs and working copies, one folder per task.
    data_dir: Path = Path("/data")
    # The gateway as the orchestrator reaches it, and as a sandbox reaches it.
    llm_gateway_url: str = "http://llm-gateway:8701"
    sandbox_llm_gateway_url: str = "http://llm-gateway:8701"
    mcp_gateway_url: str = "http://mcp-gateway:8702"
    sandbox_mcp_gateway_url: str = "http://mcp-gateway:8702"

    # Per-task limits. A task that passes any of them is stopped.
    task_max_turns: int = 60
    task_max_seconds: int = 30 * 60
    # All tokens the model processes for the task: input, output, cache writes and cache reads.
    task_max_tokens: int = 5_000_000
    # The most money one task may set aside, and the least that must be left for a task to start.
    task_max_cost_usd: Decimal = Decimal("2.00")
    task_min_cost_usd: Decimal = Decimal("0.05")

    @property
    def allowed_repos(self) -> list[str]:
        return list(self.sandbox_images)

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


class LLMGatewaySettings(BaseSettings):
    """LLM gateway settings. The only process that holds the model provider key."""

    model_config = SettingsConfigDict(
        env_file=(CONFIG_DIR / "llm-gateway.env", CONFIG_DIR / "internal.env"), extra="ignore"
    )

    anthropic_api_key: str
    anthropic_base_url: str = "https://api.anthropic.com"
    stagix_internal_secret: str
    task_token_public_key_path: Path = CONFIG_DIR / "task-token-public.pem"
    orchestrator_url: str = "http://127.0.0.1:8700"

    # Used when a request names no model. Requests for a model outside the price table are refused.
    default_model: str = "claude-opus-5-5"


class MCPServer(BaseModel):
    """One upstream MCP server behind the gateway."""

    url: str
    allowed_tools: list[str]
    headers: dict[str, str] = {}


class MCPGatewaySettings(BaseSettings):
    """MCP gateway settings. It holds the credentials of the tool servers behind it."""

    model_config = SettingsConfigDict(
        env_file=(CONFIG_DIR / "mcp-gateway.env", CONFIG_DIR / "internal.env"), extra="ignore"
    )

    stagix_internal_secret: str
    task_token_public_key_path: Path = CONFIG_DIR / "task-token-public.pem"
    orchestrator_url: str = "http://127.0.0.1:8700"
    # Optional. Without a key Context7 still answers, with lower rate limits.
    context7_api_key: str | None = None

    @property
    def servers(self) -> dict[str, MCPServer]:
        """The catalogue for phase 0. Tools not listed here cannot be called."""
        headers = {"Context7-API-Key": self.context7_api_key} if self.context7_api_key else {}
        return {
            "context7": MCPServer(
                url="https://mcp.context7.com/mcp",
                allowed_tools=["resolve-library-id", "query-docs"],
                headers=headers,
            ),
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_llm_gateway_settings() -> LLMGatewaySettings:
    return LLMGatewaySettings()


@lru_cache
def get_mcp_gateway_settings() -> MCPGatewaySettings:
    return MCPGatewaySettings()
