# SPDX-License-Identifier: MIT
"""
Remote MCP server for Blender.

Talks the Model Context Protocol over stdio to an AI client, and relays
every tool call to a Blender instance on another machine using the
null-byte-delimited JSON protocol of Blender Lab's native MCP add-on.

The bridge add-on on the Blender machine must run in Remote Mode
(binding 0.0.0.0) or with an explicit non-localhost host.

Usage:
    set BLENDER_MCP_HOST=192.168.1.50
    set BLENDER_MCP_PORT=9876
    set BLENDER_MCP_TOKEN=optional-shared-secret   (if the add-on sets one)
    python -m blender_mcp_remote
"""

__all__ = ("main",)

import argparse
import os
import sys

from .server import run_server


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="blender-mcp-remote",
        description=(
            "MCP server that controls a Blender instance on another machine.\n"
            "CLI flags override the BLENDER_MCP_HOST / BLENDER_MCP_PORT / BLENDER_MCP_TOKEN env vars."
        ),
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("BLENDER_MCP_HOST", "localhost"),
        help="IP/hostname of the machine running Blender with the MCP Remote add-on (default: localhost)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("BLENDER_MCP_PORT", "9876")),
        help="Port of the Blender bridge server (default: 9876)",
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("BLENDER_MCP_TOKEN", ""),
        help="Shared secret (only needed if the add-on has an Auth Token set; "
             "leave empty for plain LAN use)",
    )
    args = parser.parse_args()

    print(
        "blender-mcp-remote: connecting to Blender at {host}:{port}".format(host=args.host, port=args.port),
        file=sys.stderr,
    )
    return run_server(args.host, args.port, args.token)


if __name__ == "__main__":
    raise SystemExit(main())
