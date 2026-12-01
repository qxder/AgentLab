"""Provider factory. Model endpoints and credentials come from local configuration."""

import ipaddress
import os
from pathlib import Path

import httpx
from dotenv import dotenv_values
from pydantic import Field

from agentlab.contracts import LabError, Provider, ProviderName, StrictModel
from agentlab.providers.mock import MockProvider
from agentlab.providers.openai import ChatProvider


class Settings(StrictModel):
    model: str = Field(min_length=1, max_length=200)
    temperature: float = Field(0.0, ge=0, le=2)
    timeout: float = Field(20.0, gt=0, le=600)
    seed: int | None = Field(None, ge=0, le=2**31 - 1)
    input_per_million: float | None = Field(None, ge=0, le=1_000_000)
    output_per_million: float | None = Field(None, ge=0, le=1_000_000)


def make_provider(name: ProviderName) -> Provider:
    if name == "mock":
        return MockProvider()
    config = {**dotenv_values(Path.cwd() / ".env", interpolate=False), **os.environ}
    prefix = "AGENTLAB_LOCAL_" if name == "local" else "AGENTLAB_OPENAI_"
    try:
        settings = Settings.model_validate_strings({
            field: config[prefix + variable]
            for field, variable in {
                "model": "MODEL", "temperature": "TEMPERATURE", "timeout": "TIMEOUT",
                "seed": "SEED", "input_per_million": "INPUT_USD_PER_MILLION",
                "output_per_million": "OUTPUT_USD_PER_MILLION",
            }.items()
            if config.get(prefix + variable)
        })
        if (settings.input_per_million is None) != (settings.output_per_million is None):
            raise ValueError
        default_url = (
            "http://127.0.0.1:11434/v1" if name == "local" else "https://api.openai.com/v1"
        )
        url = httpx.URL(config.get(prefix + "BASE_URL") or default_url)
        if url.scheme not in {"http", "https"} or not url.host or url.userinfo or url.query or url.fragment:
            raise ValueError
        key = config.get(prefix + "API_KEY") or ""
        if name == "local":
            if not ipaddress.ip_address(url.host).is_loopback:
                raise ValueError
        elif not key or (url.scheme != "https" and url.host not in {"127.0.0.1", "::1", "localhost"}):
            raise ValueError
    except (ValueError, httpx.InvalidURL) as exc:
        raise LabError("invalid_provider_config", f"Check model and endpoint settings for {name}") from exc
    return ChatProvider(name, str(url).rstrip("/"), key, settings.model_dump())
