from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, Set

import yaml

from .delegation import DelegationConfig, load_delegations


CONFIG_FILE_NAME = "mcp_guard.yaml"
DEFAULT_PROFILE_NAME = "default"
ENV_VAR_PROFILE = "MCP_GUARD_PROFILE"


@dataclass(frozen=True)
class Policy:
    """Simple runtime policy for guarding MCP tools.

    For this minimal example we only support blocking tools by name.
    """

    blocked_tools: Set[str]
    profile_name: str


class PolicyError(RuntimeError):
    """Raised when a blocked tool is invoked."""


def _default_policy(profile_name: str = "default") -> Policy:
    return Policy(blocked_tools=set(), profile_name=profile_name)


def load_policy(
    search_from: Path | None = None, profile_name: str | None = None
) -> tuple[Policy, Dict[str, DelegationConfig]]:
    """Load policy from `mcp_guard.yaml` using the specified profile.

    Lookup order (first match wins):
    - The provided `search_from` directory (if any)
    - Current working directory
    - The directory containing this file

    Profile selection:
    - If `profile_name` is provided, use it
    - Otherwise, read from `MCP_GUARD_PROFILE` environment variable
    - If neither is set, use "default"
    - If the specified profile doesn't exist, raise RuntimeError

    If no config file is found, an empty default policy is returned.
    """

    # Determine which profile to use
    if profile_name is None:
        profile_name = os.getenv(ENV_VAR_PROFILE, DEFAULT_PROFILE_NAME)

    candidates: list[Path] = []

    if search_from is not None:
        candidates.append(search_from / CONFIG_FILE_NAME)

    # Package directory (same directory as this file - mcp_guard/)
    candidates.append(Path(__file__).resolve().parent / CONFIG_FILE_NAME)

    # Project root / current working dir (fallback)
    candidates.append(Path.cwd() / CONFIG_FILE_NAME)

    for path in candidates:
        if path.is_file():
            try:
                raw = path.read_text(encoding="utf-8")
                data = yaml.safe_load(raw) or {}
            except Exception as exc:  # pragma: no cover - defensive
                # On any parse error, fall back to an empty policy but surface
                # a clear error if a blocked tool is later invoked.
                raise RuntimeError(f"Failed to load policy from {path}: {exc}") from exc

            # Load delegations (global, not per-profile)
            delegations = load_delegations(data)

            # Support legacy format (direct blocked_tools at root)
            if "blocked_tools" in data and "profiles" not in data:
                blocked = _normalize_blocked_tools(data.get("blocked_tools", []))
                return Policy(blocked_tools=blocked, profile_name=profile_name), delegations

            # New profiles-based format
            profiles: Dict[str, Any] = data.get("profiles", {})
            if not profiles:
                # No profiles defined, return empty policy
                return _default_policy(profile_name), delegations

            if profile_name not in profiles:
                available = ", ".join(sorted(profiles.keys()))
                raise RuntimeError(
                    f"Profile '{profile_name}' not found in {CONFIG_FILE_NAME}. "
                    f"Available profiles: {available}"
                )

            profile_data = profiles[profile_name]
            if not isinstance(profile_data, dict):
                raise RuntimeError(
                    f"Profile '{profile_name}' in {CONFIG_FILE_NAME} must be a dictionary"
                )

            blocked = _normalize_blocked_tools(profile_data.get("blocked_tools", []))
            return Policy(blocked_tools=blocked, profile_name=profile_name), delegations

    return _default_policy(profile_name), {}


def _normalize_blocked_tools(raw: Iterable[object]) -> Set[str]:
    return {str(item).strip() for item in raw if str(item).strip()}


def enforce_policy(policy: Policy, tool_name: str) -> None:
    """Raise if `tool_name` is blocked in the given policy."""

    if tool_name in policy.blocked_tools:
        raise PolicyError(
            f"Tool '{tool_name}' is blocked by mcp_guard policy "
            f"(profile: '{policy.profile_name}') as configured in {CONFIG_FILE_NAME}."
        )
