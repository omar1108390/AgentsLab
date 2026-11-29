"""Data Quality MCP server (used by the Quality Agent).

Tools: check_null_values, detect_duplicates, detect_invalid_values, detect_outliers,
       detect_inconsistent_categories
Run:   python quality_server.py            (stdio)
       python quality_server.py --http     (http://0.0.0.0:8102/mcp)
"""
from typing import Any

from mcp.server.mcpserver import MCPServer

from dataonboard_tools import quality
from dataonboard_tools.server_common import as_tool, run_server

mcp = MCPServer(
    "data-quality",
    instructions="Measure data quality problems in a dataset: missing values, duplicates, invalid values, outliers.",
)


@mcp.tool()
@as_tool
def check_null_values(file_path: str) -> dict[str, Any]:
    """Count missing cells overall and per column."""
    return quality.check_null_values(file_path)


@mcp.tool()
@as_tool
def detect_duplicates(file_path: str, key_columns: list[str] | None = None) -> dict[str, Any]:
    """Count exact duplicate rows, and conflicting duplicate values for the given key columns."""
    return quality.detect_duplicates(file_path, key_columns)


@mcp.tool()
@as_tool
def detect_invalid_values(file_path: str, schema: dict[str, Any] | None = None) -> dict[str, Any]:
    """Find values that do not match the column type (bad dates, non-numbers, malformed emails).
    Pass the output of detect_schema as `schema` to avoid re-detecting types."""
    return quality.detect_invalid_values(file_path, schema)


@mcp.tool()
@as_tool
def detect_outliers(file_path: str, schema: dict[str, Any] | None = None) -> dict[str, Any]:
    """Flag extreme numeric values using the IQR rule (k=3). ID-like columns are skipped."""
    return quality.detect_outliers(file_path, schema)


@mcp.tool()
@as_tool
def detect_inconsistent_categories(file_path: str, schema: dict[str, Any] | None = None) -> dict[str, Any]:
    """Find category values spelled in several ways (for example 'USD' and 'usd')."""
    return quality.detect_inconsistent_categories(file_path, schema)


if __name__ == "__main__":
    run_server(mcp, default_port=8102)
