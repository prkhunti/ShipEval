#!/usr/bin/env python3
"""Make one safe provider call without printing generated content or secrets."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

if os.environ.get("SENTINEL_IN_DOCKER") != "1" and not Path("/.dockerenv").exists():
    sys.stderr.write("error: run this check through make provider-smoke\n")
    sys.exit(1)

from packages.llm.catalog import ModelSpec
from packages.llm.factory import ProviderSettings, create_llm_client


async def _main(provider: str, model: str) -> None:
    client = create_llm_client(
        ModelSpec(provider, model),
        ProviderSettings(
            openai_api_key=os.environ.get("OPENAI_API_KEY") or None,
            anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY") or None,
            ollama_base_url=os.environ.get("OLLAMA_BASE_URL", "http://ollama:11434"),
            compatible_base_url=os.environ.get("OPENAI_COMPATIBLE_BASE_URL") or None,
            compatible_api_key=os.environ.get("OPENAI_COMPATIBLE_API_KEY") or None,
        ),
    )
    try:
        response = await client.complete(
            [{"role": "user", "content": "Reply with exactly: provider smoke passed"}],
            temperature=0.0,
            max_tokens=16,
        )
    finally:
        await client.aclose()
    if not response.text.strip():
        raise RuntimeError("provider returned an empty response")
    print(
        "provider smoke passed "
        f"provider={response.provider} model={response.model} "
        f"input_tokens={response.prompt_tokens} output_tokens={response.completion_tokens}"
    )


def main() -> None:
    """Parse the provider selection and run one completion."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", required=True)
    parser.add_argument("--model", required=True)
    args = parser.parse_args()
    asyncio.run(_main(args.provider, args.model))


if __name__ == "__main__":
    main()
