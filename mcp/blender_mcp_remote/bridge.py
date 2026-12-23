# SPDX-License-Identifier: MIT
"""
Socket client for communicating with the Blender add-on on a remote machine.

Speaks the same null-byte-delimited JSON protocol as Blender Lab's native
MCP add-on, plus an optional shared-secret ``token`` field for auth.
"""

__all__ = ("send_code",)

import json
import socket

_TIMEOUT = 300.0
_RECV_BUFFER_SIZE = 65536
_CONNECT_TIMEOUT = 15.0


def send_code(
        code: str,
        strict_json: bool,
        host: str = "localhost",
        port: int = 9876,
        token: str = "",
) -> dict[str, object]:
    """
    Send Python code to the remote Blender add-on socket server for execution.

    Returns the full response dict from the add-on containing
    ``status`` (``"ok"`` or ``"error"``), ``result`` (on success),
    ``message`` (on error), and optionally ``stdout``/``stderr``
    captured during execution.

    Raises ``ConnectionError`` when Blender is unreachable or
    returns an invalid response.
    """
    request_dict: dict[str, object] = {
        "type": "execute",
        "code": code,
        "strict_json": strict_json,
    }
    if token:
        request_dict["token"] = token
    request = json.dumps(request_dict) + "\0"

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(_CONNECT_TIMEOUT)
            sock.connect((host, port))
            sock.settimeout(_TIMEOUT)
            sock.sendall(request.encode("utf-8"))

            # Read response until the null byte delimiter.
            buf = bytearray()
            while True:
                chunk = sock.recv(_RECV_BUFFER_SIZE)
                if not chunk:
                    break
                buf.extend(chunk)
                if b"\0" in buf:
                    break
    except ConnectionRefusedError as ex:
        raise ConnectionError(
            "Cannot connect to Blender at {host}:{port}. "
            "Ensure Blender is running with the MCP Remote add-on enabled, "
            "Remote Mode is on (or Host is not localhost), and the server started. "
            "If a firewall prompt appeared on the Blender machine, allow Blender.".
            format(host=host, port=port)
        ) from ex
    except socket.timeout as ex:
        raise ConnectionError(
            "Blender connection timed out at {host}:{port}".format(host=host, port=port)
        ) from ex
    except OSError as ex:
        raise ConnectionError(
            "Socket error communicating with Blender at {host}:{port}: {err}".format(
                host=host, port=port, err=str(ex))
        ) from ex

    if not buf:
        raise ConnectionError("Empty response from Blender")

    # Parse only up to the first null byte delimiter.
    line, _sep, _rest = buf.partition(b"\0")
    try:
        response: dict[str, object] = json.loads(line.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as ex:
        raise ConnectionError(
            "Invalid response from Blender at {host}:{port}: {err}".format(
                host=host, port=port, err=str(ex))
        ) from ex
    return response
