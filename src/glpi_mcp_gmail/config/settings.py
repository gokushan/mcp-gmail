"""Configuration management using Pydantic Settings."""

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Gmail account
    gmail_account: str = Field(..., description="Gmail address to monitor")

    # OAuth credentials
    gmail_client_secret_path: Path = Field(
        default=Path("./credentials/client_secret.json"),
        description="Path to Google OAuth client_secret.json (Web Application type)",
    )
    gmail_token_path: Path = Field(
        default=Path("./credentials/token.json"),
        description="Path where refresh_token + access_token are persisted",
    )
    gmail_oauth_redirect_uri: str = Field(
        default="http://localhost:8000/oauth/gmail/callback",
        description="Must match a redirect URI registered in Google Cloud Console",
    )
    gmail_oauth_scope: str = Field(
        default="https://www.googleapis.com/auth/gmail.modify",
        description="Scope: gmail.modify grants read + label modification",
    )

    # Attachment handling
    attachment_dest_folder: Path = Field(
        default=Path("/home/gokushan/Documentos/batch"),
        description="Folder where downloaded attachments are written",
    )
    allowed_extensions: str = Field(
        default="pdf,doc,docx,txt",
        description="Comma-separated list of attachment extensions to download",
    )

    # Logging
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO", description="Logging level"
    )

    # MCP transport
    mcp_transport: str = Field(
        default="streamable-http",
        description="MCP transport (stdio, sse, streamable-http)",
    )
    mcp_host: str = Field(default="0.0.0.0", description="Host for the MCP server")
    mcp_port: int = Field(default=8082, description="Port for the MCP server")

    @property
    def allowed_extensions_list(self) -> list[str]:
        """Parse allowed extensions into a lowercase list without leading dots."""
        return [
            ext.strip().lower().lstrip(".")
            for ext in self.allowed_extensions.split(",")
            if ext.strip()
        ]


settings = Settings()
