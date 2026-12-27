#!/usr/bin/env python3
"""sandbox-ai llm: LLM servers for the agents, local or remote, kept by name.

  sandbox-ai llm add NAME --kind KIND --url URL [--api-key-secret SECRET] [--header-secret HEADER=SECRET]
                     [--ca FILE] [--vpn PROFILE] [--model MODEL] [--anthropic] [--translate auto|always|never]
                     [--no-v1] [--insecure-http] [--replace]
  sandbox-ai llm add NAME --provider openrouter|mistral|melious [--api-key-secret SECRET] [--model MODEL] [--url URL]
  sandbox-ai llm providers [--json]
  sandbox-ai llm list [--json]
  sandbox-ai llm show NAME [--json]
  sandbox-ai llm remove NAME
  sandbox-ai llm clone SOURCE NAME [--api-key-secret SECRET] [--model MODEL]
  sandbox-ai llm share NAME [--key-to HOST,... | --no-key]
  sandbox-ai llm unshare NAME
  sandbox-ai llm sync [NAME]
  sandbox-ai llm models NAME [--sort name|size|loaded] [--json]
  sandbox-ai llm check NAME [--agent AGENT] [--model MODEL]
  sandbox-ai llm status [NAME] [--json] [--watch SECONDS]
  sandbox-ai llm limits [NAME] [--json] [--poll]
  sandbox-ai llm loaded NAME [--json]
  sandbox-ai llm load NAME MODEL [--context TOKENS] [--ttl SECONDS] [--force]
  sandbox-ai llm unload NAME MODEL|INSTANCE [--force]
  sandbox-ai llm detect [--address IP]... [--json]
  sandbox-ai llm set NAME [--model MODEL] [--param KEY=VALUE]... [--force-param KEY=VALUE]... [--unset KEY]...
                     [--reset] [--loop-guard on|off|LAYER=VALUE]... [--evict never|allow] [--memory GB]
  sandbox-ai llm params [NAME | --kind KIND] [--json]
  sandbox-ai llm profiles [MODEL] [--agent AGENT] [--json]
  sandbox-ai llm recommend [USE_CASE] [--use-case NAME] [--llm|--server NAME] [--agent AGENT] [--host HOST] [--json]

KIND is ollama, lmstudio, llamacpp, vllm or openai-compatible. URL is the server's root, with a path
prefix if a gateway puts one in front (https://gw.example.org/ollama); each agent gets the API path it
needs (a base without /v1, Gemini's, with --no-v1). https is checked against the system's CAs (or --ca FILE); plain http goes only to the host's
loopback (127.0.0.1 or localhost, reached with --allow-host-port), private, CGNAT/Tailscale
(100.64.0.0/10) and unique-local IPv6 addresses, unless --insecure-http.

A start with --llm NAME[:MODEL] opens exactly that server's address and port and configures the agent
for it, the server's other models selectable in the agent (--llm-models all|MODEL,...); --llm NAME:MODEL,MODEL...
names several itself (the first is the agent's; only these are offered).
The cloud providers OpenRouter, Mistral and Melious are presets: llm add NAME --provider openrouter|mistral|melious
(llm providers lists them: their APIs, the key's secret OPENROUTER_API_KEY, MISTRAL_API_KEY or MELIOUS_API_KEY, what each
agent can do there, what to know of your data). OpenRouter and Melious have an Anthropic-compatible API, Claude Code
uses it; Mistral has none (Claude Code works there through the API translation below). llm models shows what their APIs report (context, tool
calling, vision, prices); llm check NAME --agent AGENT --model MODEL says whether that agent can use the model. A server
added by hand (llm add NAME -k openai-compatible -u https://openrouter.ai/api/v1 -s SECRET) is known by its host.
The key (a secret of sandbox-ai secrets, never stored here) is added by the connection proxy on the wire,
so the agent only ever sees a placeholder. Endpoints are kept in ~/.config/sandbox-ai/llm.json. An endpoint
added with --vpn is checked, listed and watched through that VPN (llm check|models|status).
Claude Code speaks the Anthropic Messages API and Codex the OpenAI Responses API; a server with Chat Completions only (Mistral,
a plain OpenAI-compatible gateway) gets their requests translated by the connection proxy and the answers translated back
(streaming and tool calls included): llm add|set NAME --translate auto|always|never (auto: only where the server has no such API
of its own), --llm-translate per start; llm check NAME --agent AGENT says which applies and what the model cannot do.
llm share NAME copies an endpoint to every host of sandbox-ai hosts and keeps the copies in sync (its key only to the
hosts named with --key-to); llm list says per host whether it is copied, in sync, has the key and reaches the server.

llm status shows what each server has loaded and uses now, as far as its API reports it: Ollama the loaded models
with their VRAM and RAM, vLLM the KV cache and the requests running and waiting, llama.cpp its slots (and requests
with --metrics; memory in router mode), LM Studio the loaded models. The host's total RAM and VRAM are not reported by
these APIs (llama.cpp's router mode excepted).

llm loaded lists the loaded models with their instance, context, memory and how they stay loaded (LM Studio: JIT
with an idle TTL, which Auto-Evict may unload for another model, or explicit), and the running sandboxes using them;
llm load loads one explicitly (LM Studio, Ollama, llama.cpp in router mode; a JIT instance is replaced, never held
twice in memory) and llm unload unloads one; an unload, or a load that replaces what is loaded, is refused while a
running sandbox uses the model, unless --force.

Standard library only.
"""
import argparse
import contextlib
import importlib.util
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import threading
import time
import urllib.error

LOADING = threading.RLock()  # the lazily made request handlers
HERE = Path(__file__).resolve().parent


LLM_PARTS = (
    "llm_01_endpoints_store_checks.py",
    "llm_02_params_profiles_models.py",
    "llm_03_agents_relay_config.py",
    "llm_04_harness_files_cli.py",
)


class LlmParts:
    """This file's code is in parts (LLM_PARTS, beside it): each runs in this module's namespace, in order."""

    @staticmethod
    def run_part(file):
        """Run the part FILE in this module's namespace. Its bytecode is cached like an import's (this file is run
        by many commands, so no part is compiled anew)."""
        from importlib.machinery import SourceFileLoader
        path = str(Path(__file__).resolve().with_name(file))
        exec(SourceFileLoader(file[:-3], path).get_code(file[:-3]), globals())

    @classmethod
    def run_all(cls):
        for file in LLM_PARTS:
            cls.run_part(file)


LlmParts.run_all()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
