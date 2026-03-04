# Dataspace MCP Server

An MCP (Model Context Protocol) server that provides access to the IndustryApps Dataspace API, including AAS (Asset Administration Shell), Transactions, Assets, and Historian data.

## Prerequisites

- Python 3.11+
- Docker (for containerized deployment)

## Dependencies

- `mcp` — MCP server framework (FastMCP)
- `httpx` — Async HTTP client

## Running Locally

### Install dependencies

```bash
pip install mcp httpx
```

### STDIO mode (default — for Claude Desktop / MCP clients)

```bash
python main.py
```

### SSE / HTTP mode (for web-based MCP clients)

```bash
python main.py --sse
```

The server will be available at `http://localhost:8000/mcp`.

To use a custom port:

```bash
DATASPACE_PORT=9000 python main.py --sse
```

## Running with Docker

### Build the image

```bash
docker build -t dataspace-mcp .
```

### Run the container (SSE mode, default port 8000)

```bash
docker run -p 8000:8000 dataspace-mcp
```

### Run with a custom port

```bash
docker run -p 9000:9000 -e DATASPACE_PORT=9000 dataspace-mcp
```

## Claude Desktop Configuration (STDIO mode)

Add the following to your `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "dataspace": {
      "command": "python",
      "args": ["/path/to/main.py"]
    }
  }
}
```

## MCP Client Configuration (SSE / HTTP mode)

```json
{
  "mcpServers": {
    "dataspace": {
      "url": "http://localhost:8000/mcp"
    }
  }
}
```

## Setup

Before using any tool, call `configure_dataspace` with your credentials:

| Parameter | Description |
|---|---|
| `token_url` | OAuth2 token endpoint URL |
| `client_id` | Client ID for authentication |
| `client_secret` | Client secret for authentication |
| `gateway_url` | Gateway base URL (e.g., `https://connect-v1.uat.industryapps.net`) |
| `company_code` | Your company code |
| `plant_code` | Your plant code |

## Available Tools

### Configuration
| Tool | Description |
|---|---|
| `configure_dataspace` | Set credentials and verify authentication |

### AAS (Asset Administration Shell)
| Tool | Aliases | Description |
|---|---|---|
| `get_aas_registry` | `search_assets`, `list_assets` | List all assets/machines |
| `get_asset_submodels` | `list_submodels` | Get submodels for an asset |
| `get_submodel_details` | `view_submodel` | Get details of a specific submodel |
| `get_submodel_element` | `read_element` | Read a specific element within a submodel |

### Transactions
| Tool | Aliases | Description |
|---|---|---|
| `get_work_orders` | `list_work_orders`, `search_transactions` | Retrieve work order records |

### Assets
| Tool | Aliases | Description |
|---|---|---|
| `get_asset_file` | `download_asset` | Get asset file (video, document, etc.) |

### Historian (Time-Series)
| Tool | Aliases | Description |
|---|---|---|
| `query_historian_data` | `get_timeseries_data`, `query_historian` | Query time-series data by topic and date range |
| `list_historian_topics` | `discover_topics`, `get_topics` | List available historian topics |

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `DATASPACE_PORT` | `8000` | Port for SSE/HTTP mode |
