# src/engine.py
import yaml
import re
from pathlib import Path
from typing import Dict, Any, Optional

class PolicyEngine:
    def __init__(self, config_path: str = "config/policy.yaml"):
        self.config_path = config_path
        self.policy = self._load_policy()

    def _load_policy(self) -> Dict:
        try:
            with open(self.config_path, "r") as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            # Fallback default safe policy
            return {"tools": {}}

    def check_tool_call(self, tool_name: str, arguments: Dict[str, Any]) -> Optional[str]:
        """
        Returns None if allowed.
        Returns an error string if blocked.
        """
        tool_policy = self.policy.get("tools", {}).get(tool_name)

        
        if not tool_policy:
            if self.policy.get("global", {}).get("block_unknown_tools", True):
                return f"BLOCKED: Tool '{tool_name}' is not explicitly allowed in policy."
            return None

        # 2. Check strict allow/deny
        if tool_policy.get("allow") is False:
            return tool_policy.get("message", f"BLOCKED: {tool_name} is disabled.")

        # 3. Check arguments (Deep Inspection)
        
        if "allow_paths" in tool_policy and "path" in arguments:
            path = arguments["path"]
            # Check blocked patterns first
            for pattern in tool_policy.get("block_patterns", []):
                if pattern in path:
                    return f"SECURITY: Access to '{pattern}' file is forbidden."
            
            # Check allow list
            is_allowed = False
            for safe_path in tool_policy["allow_paths"]:
                if path.startswith(safe_path) or path.startswith("."):
                    is_allowed = True
                    break
            
            if not is_allowed:
                return f"SCOPE: Path '{path}' is outside allowed directories."

        return None 