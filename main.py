#!/usr/bin/env python3
"""
Dataspace MCP Server
Provides access to IndustryApps Dataspace API including AAS, Transactions, Assets, and Historian data.
"""

import os
import sys
import base64
import logging
from typing import Any, Optional
from datetime import datetime, timedelta

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.server import TransportSecuritySettings

# Configure logging to stderr
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stderr)]
)
logger = logging.getLogger(__name__)

# Initialize FastMCP server
mcp = FastMCP(
    "dataspace",
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)

# Global variables for configuration
AUTH_CONFIG = {
    "token_url": None,
    "client_id": None,
    "client_secret": None,
    "gateway_url": None,
    "company_code": None,
    "plant_code": None,
    "access_token": None,
    "token_expiry": None
}


def encode_aas_id(asset_code: str, company_code: str, plant_code: str, prefix: Optional[str] = None) -> str:
    """
    Encode an AAS ID from asset code.

    Args:
        asset_code: The asset code (e.g., "PT_13" or "Demo1712")
        company_code: Company code (e.g., "alvisani123")
        plant_code: Plant code (e.g., "ALVISANI1")
        prefix: Optional prefix before company code (e.g., "machine_TEST01_M")

    Returns:
        Base64 encoded AAS ID

    Examples:
        Without prefix: urn:industryapps:i40:aas:1:1:machine#alvisani123.ALVISANI1.Demo1712
        With prefix: urn:industryapps:i40:aas:1:1:machine#machine_TEST01_M.alvisani123.ALVISANI1.PT_13
    """
    if prefix:
        aas_urn = f"urn:industryapps:i40:aas:1:1:machine#{prefix}.{company_code}.{plant_code}.{asset_code}"
    else:
        aas_urn = f"urn:industryapps:i40:aas:1:1:machine#{company_code}.{plant_code}.{asset_code}"

    encoded = base64.b64encode(aas_urn.encode()).decode()
    logger.info(f"Encoded AAS ID: {aas_urn} -> {encoded}", file=sys.stderr)
    return encoded


async def get_access_token() -> str:
    """
    Get or refresh OAuth2 access token.

    Returns:
        Valid access token

    Raises:
        Exception if authentication fails
    """
    # Check if we have a valid token
    if AUTH_CONFIG["access_token"] and AUTH_CONFIG["token_expiry"]:
        if datetime.now() < AUTH_CONFIG["token_expiry"]:
            return AUTH_CONFIG["access_token"]

    # Request new token
    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(
                AUTH_CONFIG["token_url"],
                data={
                    "grant_type": "client_credentials",
                    "client_id": AUTH_CONFIG["client_id"],
                    "client_secret": AUTH_CONFIG["client_secret"]
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"}
            )
            response.raise_for_status()

            token_data = response.json()
            AUTH_CONFIG["access_token"] = token_data["access_token"]
            # Set expiry 5 minutes before actual expiry
            expires_in = token_data.get("expires_in", 300)
            AUTH_CONFIG["token_expiry"] = datetime.now() + timedelta(seconds=expires_in - 300)

            logger.info("Successfully obtained access token", file=sys.stderr)
            return AUTH_CONFIG["access_token"]

        except httpx.HTTPStatusError as e:
            logger.error(f"Authentication failed: {e}", file=sys.stderr)
            raise Exception(f"Authentication failed: {e.response.status_code} - {e.response.text}")
        except Exception as e:
            logger.error(f"Token request error: {e}", file=sys.stderr)
            raise


async def make_api_request(
    method: str,
    endpoint: str,
    params: Optional[dict] = None,
    json_data: Optional[dict] = None
) -> dict[str, Any]:
    """
    Make an authenticated API request.

    Args:
        method: HTTP method (GET, POST, etc.)
        endpoint: API endpoint path
        params: Query parameters
        json_data: JSON body for POST requests

    Returns:
        API response as dictionary
    """
    token = await get_access_token()
    base_url = f"{AUTH_CONFIG['gateway_url']}/{AUTH_CONFIG['company_code']}"
    url = f"{base_url}{endpoint}"

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            response = await client.request(
                method=method,
                url=url,
                params=params,
                json=json_data,
                headers=headers
            )

            if response.status_code == 403:
                return {
                    "error": "Permission denied",
                    "message": "You don't have permission to access this resource. Please contact your administrator for access.",
                    "status_code": 403
                }

            response.raise_for_status()
            return response.json()

        except httpx.HTTPStatusError as e:
            logger.error(f"API request failed: {e}", file=sys.stderr)
            return {
                "error": "API request failed",
                "status_code": e.response.status_code,
                "message": e.response.text
            }
        except Exception as e:
            logger.error(f"Request error: {e}", file=sys.stderr)
            return {
                "error": "Request error",
                "message": str(e)
            }


# =============================================================================
# Configuration Tool
# =============================================================================

@mcp.tool()
async def configure_dataspace(
    token_url: str,
    client_id: str,
    client_secret: str,
    gateway_url: str,
    company_code: str,
    plant_code: str
) -> str:
    """
    Configure the Dataspace connection credentials.
    Must be called before using any other tools.

    Args:
        token_url: OAuth2 token endpoint URL
        client_id: Client ID for authentication
        client_secret: Client secret for authentication
        gateway_url: Gateway base URL (e.g., https://connect-v1.uat.industryapps.net)
        company_code: Company code
        plant_code: Plant code
    """
    AUTH_CONFIG["token_url"] = token_url
    AUTH_CONFIG["client_id"] = client_id
    AUTH_CONFIG["client_secret"] = client_secret
    AUTH_CONFIG["gateway_url"] = gateway_url.rstrip("/")
    AUTH_CONFIG["company_code"] = company_code
    AUTH_CONFIG["plant_code"] = plant_code

    # Clear any existing token
    AUTH_CONFIG["access_token"] = None
    AUTH_CONFIG["token_expiry"] = None

    # Test authentication
    try:
        token = await get_access_token()
        return f"Configuration successful! Authentication verified."
    except Exception as e:
        return f"Configuration saved but authentication failed: {str(e)}"


# =============================================================================
# AAS (Asset Administration Shell) Tools
# =============================================================================

@mcp.tool()
async def get_aas_registry(
    page_number: int = 1,
    page_size: int = 10,
    asset_type: str = "Machine",
    plant_code: Optional[str] = None
) -> str:
    """
    Get asset registry from AAS. Lists all assets/machines.
    Aliases: search_assets, list_assets

    Args:
        page_number: Page number for pagination (default: 1)
        page_size: Number of items per page (default: 10)
        asset_type: Type of asset to filter (default: "Machine")
        plant_code: Plant code to filter (optional, uses configured plant if not provided)
    """
    plant = plant_code or AUTH_CONFIG["plant_code"]

    params = {
        "pageNumber": page_number,
        "pageSize": page_size,
        "assetType": asset_type,
        "plantCode": plant,
        "companyCode": AUTH_CONFIG["company_code"]
    }

    result = await make_api_request("GET", "/aas/api/v1/registry", params=params)
    return str(result)


# Alias for get_aas_registry
@mcp.tool()
async def search_assets(
    page_number: int = 1,
    page_size: int = 10,
    asset_type: str = "Machine",
    plant_code: Optional[str] = None
) -> str:
    """
    Search for assets in the registry (alias for get_aas_registry).

    Args:
        page_number: Page number for pagination (default: 1)
        page_size: Number of items per page (default: 10)
        asset_type: Type of asset to filter (default: "Machine")
        plant_code: Plant code to filter (optional)
    """
    return await get_aas_registry(page_number, page_size, asset_type, plant_code)


@mcp.tool()
async def get_asset_submodels(asset_code: str, prefix: Optional[str] = None) -> str:
    """
    Get all submodels for a specific asset.
    Aliases: list_submodels

    Args:
        asset_code: Asset code (e.g., "Demo1712" or "PT_13")
        prefix: Optional prefix before company code (e.g., "machine_TEST01_M")
    """
    encoded_id = encode_aas_id(
        asset_code,
        AUTH_CONFIG["company_code"],
        AUTH_CONFIG["plant_code"],
        prefix
    )

    endpoint = f"/aas/aasList/{encoded_id}/aas/submodels"
    result = await make_api_request("GET", endpoint)
    return str(result)


# Alias for get_asset_submodels
@mcp.tool()
async def list_submodels(asset_code: str, prefix: Optional[str] = None) -> str:
    """
    List all submodels for an asset (alias for get_asset_submodels).

    Args:
        asset_code: Asset code (e.g., "Demo1712" or "PT_13")
        prefix: Optional prefix before company code (e.g., "machine_TEST01_M")
    """
    return await get_asset_submodels(asset_code, prefix)


@mcp.tool()
async def get_submodel_details(asset_code: str, submodel_name: str, prefix: Optional[str] = None) -> str:
    """
    Get detailed information about a specific submodel.
    Aliases: view_submodel

    Args:
        asset_code: Asset code (e.g., "Demo1712" or "PT_13")
        submodel_name: Submodel name (e.g., "Nameplate", "TechnicalData")
        prefix: Optional prefix before company code (e.g., "machine_TEST01_M")
    """
    encoded_id = encode_aas_id(
        asset_code,
        AUTH_CONFIG["company_code"],
        AUTH_CONFIG["plant_code"],
        prefix
    )

    endpoint = f"/aas/aasList/{encoded_id}/aas/submodels/{submodel_name}/submodel"
    result = await make_api_request("GET", endpoint)
    return str(result)


# Alias for get_submodel_details
@mcp.tool()
async def view_submodel(asset_code: str, submodel_name: str, prefix: Optional[str] = None) -> str:
    """
    View submodel details (alias for get_submodel_details).

    Args:
        asset_code: Asset code (e.g., "Demo1712" or "PT_13")
        submodel_name: Submodel name (e.g., "Nameplate")
        prefix: Optional prefix before company code (e.g., "machine_TEST01_M")
    """
    return await get_submodel_details(asset_code, submodel_name, prefix)


@mcp.tool()
async def get_submodel_element(
    asset_code: str,
    submodel_name: str,
    element_path: str,
    prefix: Optional[str] = None
) -> str:
    """
    Get a specific element from a submodel. Supports nested paths.
    Aliases: read_element

    Args:
        asset_code: Asset code (e.g., "Demo1712" or "PT_13")
        submodel_name: Submodel name (e.g., "Nameplate")
        element_path: Element path, use "/" for nested elements (e.g., "ManufacturerName" or "Address/Zipcode")
        prefix: Optional prefix before company code (e.g., "machine_TEST01_M")
    """
    encoded_id = encode_aas_id(
        asset_code,
        AUTH_CONFIG["company_code"],
        AUTH_CONFIG["plant_code"],
        prefix
    )

    # Replace "/" with the correct path separator for the API
    element_path = element_path.replace("/", "/")

    endpoint = f"/aas/aasList/{encoded_id}/aas/submodels/{submodel_name}/submodel/submodelElements/{element_path}"
    result = await make_api_request("GET", endpoint)
    return str(result)


# Alias for get_submodel_element
@mcp.tool()
async def read_element(asset_code: str, submodel_name: str, element_path: str, prefix: Optional[str] = None) -> str:
    """
    Read element value (alias for get_submodel_element).

    Args:
        asset_code: Asset code (e.g., "Demo1712" or "PT_13")
        submodel_name: Submodel name (e.g., "Nameplate")
        element_path: Element path (e.g., "ManufacturerName")
        prefix: Optional prefix before company code (e.g., "machine_TEST01_M")
    """
    return await get_submodel_element(asset_code, submodel_name, element_path, prefix)


# =============================================================================
# Transaction Tools
# =============================================================================

@mcp.tool()
async def get_work_orders(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    status: Optional[str] = None
) -> str:
    """
    Get transaction/work order records.
    Aliases: list_work_orders, search_transactions

    Args:
        start_date: Filter by start date (format: YYYY-MM-DD, optional)
        end_date: Filter by end date (format: YYYY-MM-DD, optional)
        status: Filter by status (optional)
    """
    params = {}
    if start_date:
        params["startDate"] = start_date
    if end_date:
        params["endDate"] = end_date
    if status:
        params["status"] = status

    endpoint = "/transaction/work_order/records"
    result = await make_api_request("GET", endpoint, params=params if params else None)
    return str(result)


# Aliases for get_work_orders
@mcp.tool()
async def list_work_orders(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    status: Optional[str] = None
) -> str:
    """
    List work orders (alias for get_work_orders).

    Args:
        start_date: Filter by start date (YYYY-MM-DD)
        end_date: Filter by end date (YYYY-MM-DD)
        status: Filter by status
    """
    return await get_work_orders(start_date, end_date, status)


@mcp.tool()
async def search_transactions(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    status: Optional[str] = None
) -> str:
    """
    Search transactions (alias for get_work_orders).

    Args:
        start_date: Filter by start date (YYYY-MM-DD)
        end_date: Filter by end date (YYYY-MM-DD)
        status: Filter by status
    """
    return await get_work_orders(start_date, end_date, status)


# =============================================================================
# Asset File Tools
# =============================================================================

@mcp.tool()
async def get_asset_file(file_path: str) -> str:
    """
    Get asset file (video, document, etc.) information.
    Aliases: download_asset

    Args:
        file_path: Path to the file (e.g., "videos/2.mp4")
    """
    endpoint = f"/asset/{file_path}"
    result = await make_api_request("GET", endpoint)
    return str(result)


# Alias for get_asset_file
@mcp.tool()
async def download_asset(file_path: str) -> str:
    """
    Download asset file (alias for get_asset_file).

    Args:
        file_path: Path to the file (e.g., "videos/2.mp4")
    """
    return await get_asset_file(file_path)


# =============================================================================
# Historian Tools
# =============================================================================

@mcp.tool()
async def query_historian_data(
    topic: str,
    start_date: str,
    end_date: str,
    page: int = 1,
    page_size: int = 200
) -> str:
    """
    Query time-series data from the historian.
    Aliases: get_timeseries_data, query_historian

    Args:
        topic: Topic path (e.g., "iapps/dbk/dam102/dam10201/process/Bea")
        start_date: Start date (format: YYYY-MM-DD)
        end_date: End date (format: YYYY-MM-DD)
        page: Page number (default: 1)
        page_size: Number of records per page (default: 200)
    """
    endpoint = "/historian//influxapp/influx/querytopic"

    json_data = {
        "topic": topic,
        "startDate": start_date,
        "endDate": end_date,
        "page": page,
        "pageSize": page_size
    }

    result = await make_api_request("POST", endpoint, json_data=json_data)
    return str(result)


# Aliases for query_historian_data
@mcp.tool()
async def get_timeseries_data(
    topic: str,
    start_date: str,
    end_date: str,
    page: int = 1,
    page_size: int = 200
) -> str:
    """
    Get time-series data (alias for query_historian_data).

    Args:
        topic: Topic path
        start_date: Start date (YYYY-MM-DD)
        end_date: End date (YYYY-MM-DD)
        page: Page number
        page_size: Records per page
    """
    return await query_historian_data(topic, start_date, end_date, page, page_size)


@mcp.tool()
async def query_historian(
    topic: str,
    start_date: str,
    end_date: str,
    page: int = 1,
    page_size: int = 200
) -> str:
    """
    Query historian (alias for query_historian_data).

    Args:
        topic: Topic path
        start_date: Start date (YYYY-MM-DD)
        end_date: End date (YYYY-MM-DD)
        page: Page number
        page_size: Records per page
    """
    return await query_historian_data(topic, start_date, end_date, page, page_size)


@mcp.tool()
async def list_historian_topics() -> str:
    """
    List available historian topics for querying time-series data.
    Note: This requires you to provide the list of topics.
    Aliases: discover_topics, get_topics

    Returns:
        List of available topic paths
    """
    # This is a placeholder - you need to implement the actual endpoint
    # or provide the topics list
    return """Available historian topics (example format):
    - iapps/dbk/dam102/dam10201/process/Bea
    - iapps/dbk/dam102/dam10201/process/Temperature
    - iapps/dbk/dam102/dam10201/process/Pressure

    Please provide the actual topics list or endpoint to query topics."""


# Aliases for list_historian_topics
@mcp.tool()
async def discover_topics() -> str:
    """
    Discover available topics (alias for list_historian_topics).
    """
    return await list_historian_topics()


@mcp.tool()
async def get_topics() -> str:
    """
    Get available topics (alias for list_historian_topics).
    """
    return await list_historian_topics()


# =============================================================================
# Main Server Entrypoint
# =============================================================================

def main():
    """Initialize and run the MCP server with STDIO transport."""
    print("Starting Dataspace MCP Server (STDIO)...", file=sys.stderr)
    print("Remember to call 'configure_dataspace' tool first with your credentials!", file=sys.stderr)
    mcp.run(transport="stdio")


def main_sse():
    """Initialize and run the MCP server with SSE (streamable-http) transport."""
    port = int(os.environ.get("DATASPACE_PORT", "8000"))
    print("Starting Dataspace MCP Server (SSE)...", file=sys.stderr)
    print("Remember to call 'configure_dataspace' tool first with your credentials!", file=sys.stderr)
    print(f"Server will be available at http://localhost:{port}/mcp", file=sys.stderr)

    mcp.settings.host = "0.0.0.0"
    mcp.settings.port = port
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    # Check if SSE mode is requested
    if len(sys.argv) > 1 and sys.argv[1] == "--sse":
        main_sse()
    else:
        main()
 