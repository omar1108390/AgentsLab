"""Data Inspection MCP server (used by the Schema Agent).

Tools: inspect_file, detect_schema, profile_dataset
Run:   python inspection_server.py            (stdio)
       python inspection_server.py --http     (http://0.0.0.0:8101/mcp)
"""
from typing import Any

from mcp.server.mcpserver import MCPServer

from dataonboard_tools import inspection
from dataonboard_tools.server_common import as_tool, run_server

mcp = MCPServer(
    "data-inspection",
    instructions="Inspect a dataset file (CSV/JSON, local path or s3:// URI): structure, types and statistics.",
)


@mcp.tool()
@as_tool
def inspect_file(file_path: str) -> dict[str, Any]:
    """Return format, size, row/column counts, column names and a 5-row preview of the file."""
    return inspection.inspect_file(file_path)


@mcp.tool()
@as_tool
def detect_schema(file_path: str) -> dict[str, Any]:
    """Detect each column's type (integer, decimal, boolean, date, datetime, string), nullability,
    type consistency and candidate primary keys."""
    return inspection.detect_schema(file_path)


@mcp.tool()
@as_tool
def profile_dataset(file_path: str) -> dict[str, Any]:
    """Per-column statistics: nulls, distinct values, min/max/mean, top values and samples."""
    return inspection.profile_dataset(file_path)


if __name__ == "__main__":
    run_server(mcp, default_port=8101)
