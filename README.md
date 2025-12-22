# MCP Guard

MCP Guard is a tool designed to manage and delegate tasks to external MCP servers, providing a seamless integration with GitHub and other services.

## Features

- **Delegation**: Forward tasks to external servers.
- **Policy Management**: Control access to tools based on profiles.
- **Environment Variable Management**: Load and resolve environment variables from `.env` files.

## Installation

To install the required dependencies, run:

```sh
pip install -r requirements.txt
```

## Usage

To start the MCP Guard server, run:

```sh
python -m mcp_guard.main
```

### Configuration

The configuration is managed through the `mcp_guard.yaml` file. You can define profiles and delegations as follows:

```yaml
profiles:
  default:
    blocked_tools: []

delegations:
  create_ticket:
    server:
      command: ["/usr/local/bin/npx"]
      args: ["-y", "@modelcontextprotocol/server-github"]
      env:
        GITHUB_PERSONAL_ACCESS_TOKEN: "${GITHUB_TOKEN}" #naturally token sits in your env
```

For Claude desktop modify json to -

```
{
  "mcpServers": {
    "mcp_guard": {
      "command": "/Users/your_path/env/bin/python",
      "args": ["-m", "mcp_guard.main"],
      "env": {
        "PYTHONPATH": "your_path",
        "MCP_GUARD_PROFILE": "default" # desired profile
      }
    }
  }
}
```
