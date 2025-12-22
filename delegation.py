from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from fastmcp import Client

# Try to load .env from the package directory if python-dotenv is available
try:
    from dotenv import load_dotenv  # type: ignore

    _env_path = Path(__file__).resolve().parent / ".env"
    if _env_path.is_file():
        load_dotenv(dotenv_path=str(_env_path))
except Exception:
    
    pass

#just in case
try:
    import keyring  # type: ignore

    _KEYRING_AVAILABLE = True
except Exception:
    keyring = None  # type: ignore
    _KEYRING_AVAILABLE = False


@dataclass(frozen=True)
class DelegationConfig:
    """Configuration for delegating a tool to an external MCP server."""

    tool_name: str
    server_command: list[str]
    server_env: Dict[str, str]
    delegated_tool_name: str  # Name of the tool on the delegated server
    # Optional GitHub-specific fields
    owner: Optional[str] = None
    repo: Optional[str] = None


def _resolve_env_vars(env_dict: Dict[str, Any]) -> Dict[str, str]:
    """Resolve environment variable references in env dict.
    
    Supports:
    - Direct values: GITHUB_TOKEN: "ghp_xxx" -> uses literal value
    - Environment variable references: GITHUB_TOKEN: "${GITHUB_TOKEN}" -> reads from os.environ
    """
    resolved = {}
    for key, value in env_dict.items():
        if isinstance(value, str) and value.startswith("${") and value.endswith("}"):
            # Extract variable name from ${VAR_NAME}
            var_name = value[2:-1]

            # 1) Check real environment
            env_value = os.getenv(var_name)
            if env_value:
                resolved[key] = env_value
                continue

            # 2) Check keyring (if available)
            if _KEYRING_AVAILABLE:
                try:
                    kr_value = keyring.get_password("mcp_guard", var_name)
                    if kr_value:
                        resolved[key] = kr_value
                        continue
                except Exception:
                    # ignore keyring errors and continue to final check
                    pass

            # 3) Not found — raise with message
            raise RuntimeError(
                f"Environment variable '{var_name}' referenced in delegation config "
                f"but not found in environment or keyring. For GUI apps on macOS, use `launchctl setenv {var_name} <value>` "
                f"or configure a .env file next to the package."
            )
        else:
            # Use literal value
            resolved[key] = str(value)
    return resolved


def load_delegations(config_data: Dict[str, Any]) -> Dict[str, DelegationConfig]:
    """Load delegation configurations from YAML config data.

    Expected format:
        delegations:
          create_ticket:
            server:
              command: ["python", "-m", "github_mcp"]
              args: []
              env:
                GITHUB_TOKEN: "${GITHUB_TOKEN}"  # Read from environment variable
            tool: "create_issue"  # optional, defaults to same name
    """

    delegations: Dict[str, DelegationConfig] = {}
    raw_delegations = config_data.get("delegations", {})

    if not isinstance(raw_delegations, dict):
        return delegations

    for tool_name, config in raw_delegations.items():
        if not isinstance(config, dict):
            continue

        server_config = config.get("server", {})
        if not isinstance(server_config, dict):
            continue

        command = server_config.get("command", [])
        args = server_config.get("args", [])
        env = server_config.get("env", {})

        if not command:
            continue

        # Build full command with args
        full_command = command + args

        # Resolve environment variables in the env dict
        resolved_env = _resolve_env_vars(env)

        # Tool name on delegated server (defaults to same name)
        delegated_tool_name = config.get("tool", tool_name)
        
        # Optional GitHub-specific fields
        owner = config.get("owner")
        repo = config.get("repo")

        delegations[tool_name] = DelegationConfig(
            tool_name=tool_name,
            server_command=full_command,
            server_env=resolved_env,
            delegated_tool_name=delegated_tool_name,
            owner=owner,
            repo=repo,
        )

    return delegations


async def delegate_tool_call(
    config: DelegationConfig, arguments: Dict[str, Any]
) -> Any:
    """Forward a tool call to a delegated MCP server and return the result.

    Raises RuntimeError if the delegation fails (server unavailable, tool not found, etc.).
    """

    try:
        # FastMCP Client expects the command as a list for stdio servers
        # The first element is the command, rest are args
        if not config.server_command:
            raise RuntimeError("Server command is empty")

        # Create a client to the delegated server.
        # FastMCP's Client expects a transport specification it can infer from
        # (str path, URL, or dict). We construct a dict matching the Stdio
        # server config so infer_transport will create a StdioTransport.
        # If `server_command` is a list like [cmd, arg1, arg2...], split it.
        if isinstance(config.server_command, (list, tuple)) and len(
            config.server_command
        ):
            command = config.server_command[0]
            args = list(config.server_command[1:])
        else:
            # Fallback: treat the whole value as a command string
            command = str(config.server_command)
            args = []

        # Prefer creating a concrete transport when possible. If the command
        # indicates `npx` we can use the dedicated NpxStdioTransport which
        # handles package invocation correctly. Otherwise, fall back to a
        # dict-based stdio transport spec.
        transport_obj = None
        try:
            from fastmcp.client.transports import NpxStdioTransport  # type: ignore

            # Detect npx invocation: first element endswith 'npx' or is 'npx'
            if isinstance(command, str) and (command.endswith("npx") or command == "npx"):
                # Heuristics: choose the package name from args. Prefer the last
                # arg that looks like a package (contains '/' or startswith '@').
                package = None
                package_idx = None
                for i, a in enumerate(args):
                    if isinstance(a, str) and ("/" in a or a.startswith("@")):
                        package = a
                        package_idx = i
                if package is None and args:
                    # fallback: use last arg
                    package = args[-1]
                    package_idx = len(args) - 1

                npx_args = []
                if package_idx is not None:
                    # args before/after package are passed as extra args
                    npx_args = [a for j, a in enumerate(args) if j != package_idx]

                transport_obj = NpxStdioTransport(
                    package=package,
                    args=npx_args or None,
                    env_vars=config.server_env or {},
                )
        except Exception:
            transport_obj = None

        if transport_obj is not None:
            async with Client(transport_obj) as client:
                result = await client.call_tool(config.delegated_tool_name, arguments)
                return result

        # Fallback: pass a dict matching StdioMCPServer so infer_transport
        # will construct a StdioTransport.
        transport_spec = {
            "command": command,
            "args": args,
            "env": config.server_env or {},
            "transport": "stdio",
        }

        async with Client(transport_spec) as client:
            # Call the tool on the delegated server
            result = await client.call_tool(config.delegated_tool_name, arguments)
            return result
    except Exception as e:
        # Provide more detailed error information
        error_msg = str(e)
        if "tool" in error_msg.lower() or "not found" in error_msg.lower():
            raise RuntimeError(
                f"Tool '{config.delegated_tool_name}' not found on delegated server. "
                f"Error: {error_msg}"
            ) from e
        elif "command" in error_msg.lower() or "not found" in error_msg.lower():
            raise RuntimeError(
                f"Failed to start delegated server with command {config.server_command}. "
                f"Error: {error_msg}"
            ) from e
        else:
            raise RuntimeError(
                f"Failed to delegate '{config.tool_name}' to external server: {error_msg}"
            ) from e
