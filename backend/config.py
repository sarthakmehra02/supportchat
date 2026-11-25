import os
import sys
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, SecretStr, field_validator
from typing import List, Optional, Any

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(os.path.join(os.path.dirname(__file__), '.env'),
                  os.path.join(os.path.dirname(__file__), '..', '.env')),
        extra='ignore',
    )
    # App Settings
    APP_NAME: str = "Claims Support Platform v2"
    DEBUG: bool = False
    ALLOW_DEV_AUTH: bool = False
    DEV_AUTH_PASSWORD: str = ''

    @field_validator("DEBUG", mode="before")
    @classmethod
    def parse_debug_flag(cls, v: Any) -> bool:
        if isinstance(v, str):
            return v.lower().strip() in ("true", "1", "t", "yes", "y", "debug", "dev")
        return bool(v)
    PORT: int = 8001
    HOST: str = "0.0.0.0"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # NVIDIA NIM API Keys & Models
    NVIDIA_NIM_API_KEY: str = os.getenv("NVIDIA_NIM_API_KEY", "")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "meta/llama-3.2-11b-vision-instruct")
    LLM_FALLBACK_MODEL: str = os.getenv("LLM_FALLBACK_MODEL", "meta/llama-3.1-70b-instruct")
    VISION_MODEL: str = os.getenv("VISION_MODEL", "meta/llama-3.2-11b-vision-instruct")
    VISION_PASSES: int = int(os.getenv("VISION_PASSES", "2"))
    VISION_REQUEST_TIMEOUT_SECONDS: float = Field(default=120.0, gt=0, le=600)

    # Image Similarity Provider: 'nim', 'clip', or 'disabled'
    IMAGE_SIMILARITY_PROVIDER: str = os.getenv("IMAGE_SIMILARITY_PROVIDER", "clip")

    # Sightengine AI Detection API Keys (Optional advisory signal - multiple accounts for round-robin)
    SIGHTENGINE_API_USER: str = os.getenv("SIGHTENGINE_API_USER", "")
    SIGHTENGINE_API_SECRET: str = os.getenv("SIGHTENGINE_API_SECRET", "")
    SIGHTENGINE_API_USER_2: str = os.getenv("SIGHTENGINE_API_USER_2", "")
    SIGHTENGINE_API_SECRET_2: str = os.getenv("SIGHTENGINE_API_SECRET_2", "")
    SIGHTENGINE_API_USER_3: str = os.getenv("SIGHTENGINE_API_USER_3", "")
    SIGHTENGINE_API_SECRET_3: str = os.getenv("SIGHTENGINE_API_SECRET_3", "")

    @property
    def sightengine_accounts(self) -> List[tuple]:
        """Returns list of (user, secret) tuples for configured Sightengine accounts."""
        accounts = []
        if self.SIGHTENGINE_API_USER and self.SIGHTENGINE_API_SECRET:
            accounts.append((self.SIGHTENGINE_API_USER, self.SIGHTENGINE_API_SECRET))
        if self.SIGHTENGINE_API_USER_2 and self.SIGHTENGINE_API_SECRET_2:
            accounts.append((self.SIGHTENGINE_API_USER_2, self.SIGHTENGINE_API_SECRET_2))
        if self.SIGHTENGINE_API_USER_3 and self.SIGHTENGINE_API_SECRET_3:
            accounts.append((self.SIGHTENGINE_API_USER_3, self.SIGHTENGINE_API_SECRET_3))
        return accounts

    # Supabase API and database connection
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
    SUPABASE_ANON_KEY: str = os.getenv("SUPABASE_ANON_KEY", "")
    SUPABASE_SERVICE_ROLE_KEY: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")

    # Optional remote session cache
    UPSTASH_REDIS_URL: str = ''
    UPSTASH_REDIS_TOKEN: SecretStr = SecretStr('')

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    def validate_secrets(self, strict: bool = False):
        """
        Validates presence of required secrets.
        In strict mode, halts boot if critical configuration is missing.
        """
        missing = []
        if not self.SUPABASE_URL:
            missing.append("SUPABASE_URL")
        if not self.SUPABASE_ANON_KEY:
            missing.append("SUPABASE_ANON_KEY")
        if not self.SUPABASE_SERVICE_ROLE_KEY:
            missing.append("SUPABASE_SERVICE_ROLE_KEY")

        if missing:
            msg = (
                f"\n[FATAL CONFIG ERROR] Missing required Supabase credentials in environment:\n"
                f"  - {', '.join(missing)}\n"
                f"Please populate backend/.env or root .env with your Supabase project keys.\n"
            )
            if strict:
                sys.stderr.write(msg)
                sys.exit(1)
            else:
                print(msg)

        if not self.NVIDIA_NIM_API_KEY:
            print("[CONFIG WARNING] NVIDIA_NIM_API_KEY is not set. Chat and Vision layers will fail-closed to HUMAN REVIEW.")

        # Print security hygiene reminder
        print("\n" + "="*70)
        print("SECURITY NOTICE: Any NVIDIA or Sightengine keys previously committed to")
        print("codebase files or examples are considered compromised and MUST be rotated.")
        print("="*70 + "\n")

settings = Settings()
