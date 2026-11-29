"""Data Preparation MCP server (used by the Preparation Agent).

Tools: generate_sql, generate_ingestion_config, generate_documentation
Run:   python preparation_server.py            (stdio)
       python preparation_server.py --http     (http://0.0.0.0:8103/mcp)
"""
from typing import Any

from mcp.server.mcpserver import MCPServer

from dataonboard_tools import preparation
from dataonboard_tools.server_common import as_tool, run_server

mcp = MCPServer(
    "data-preparation",
    instructions="Generate integration artifacts (SQL DDL, ingestion config, documentation) from a detected schema.",
)


@mcp.tool()
@as_tool
def generate_sql(schema: dict[str, Any], quality: dict[str, Any] | None = None,
                 table_name: str | None = None) -> dict[str, Any]:
    """PostgreSQL DDL for a staging and a target table, plus a cleaning INSERT ... SELECT."""
    return preparation.generate_sql(schema, quality, table_name)


@mcp.tool()
@as_tool
def generate_ingestion_config(schema: dict[str, Any], quality: dict[str, Any] | None = None,
                              source: dict[str, Any] | None = None,
                              table_name: str | None = None) -> dict[str, Any]:
    """Declarative JSON ingestion config: source, target, column mappings and quality rules."""
    return preparation.generate_ingestion_config(schema, quality, source, table_name)


@mcp.tool()
@as_tool
def generate_documentation(schema: dict[str, Any], quality: dict[str, Any] | None = None,
                           readiness: dict[str, Any] | None = None, profile: dict[str, Any] | None = None,
                           narrative: dict[str, Any] | None = None) -> dict[str, Any]:
    """Markdown data dictionary and quality/readiness report. `narrative` holds LLM-written text
    (dataset_description, column_descriptions, quality_summary, readiness_explanation, usage_notes)."""
    return preparation.generate_documentation(schema, quality, readiness, profile, narrative)


if __name__ == "__main__":
    run_server(mcp, default_port=8103)
