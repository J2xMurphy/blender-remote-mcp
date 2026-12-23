# Blender Remote MCP

Control a Blender instance on **another machine** on your network, from an AI
client (Claude, Codex, Cursor, etc.) that speaks MCP.

This is a rebuild of **Blender Lab's official native MCP add-on** (the one in
`extensions/user_default/mcp`) with two changes:

1. **Remote Mode** — the add-on's bridge server can bind to `0.0.0.0` (all
   interfaces) instead of `localhost`, so other machines on your LAN can reach it.
2. **IP allowlist + optional auth token** — restrict which machines may connect,
   and optionally require a shared secret. For plain LAN use you need neither:
   keep the port LAN-only and it works like the original, just reachable.

The MCP server package (`mcp/`) re-implements the official server's tools over
the same null-byte-delimited JSON TCP protocol, so it talks to the *unmodified*
add-on too — you can use it against stock Blender Lab MCP as long as the host
can reach the port.

---

## Layout

```
blender-remote-mcp/
├── addon/
│   └── blender_mcp_addon/          ← modified Blender extension (install on the BLENDER machine)
│       ├── blender_manifest.toml   (id: mcp_remote, name: "MCP Remote")
│       ├── mcp_to_blender_server.py  (Remote Mode / AUTH_TOKEN / ALLOWED_IPS)
│       └── __init__.py             (preferences panel additions)
├── mcp/
│   ├── pyproject.toml               (pip package: blender-mcp-remote)
│   └── blender_mcp_remote/
│       ├── __main__.py              (CLI: --host --port --token)
│       ├── bridge.py                (socket client → Blender)
│       └── server.py                (FastMCP server, 9 tools)
├── test_alive.py                    (headless Blender bridge launcher for testing)
└── e2e_test.py                      (end-to-end test script)
```

---

## 1. Blender machine — install the add-on

Copy `addon/` to the machine running Blender, then:

```bat
"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" --background ^
  --command extension install-file -r user_default -e addon\blender_mcp_addon
```

Or in Blender's GUI: **Edit → Preferences → Add-ons → ▼ → Install from Disk**
and pick the folder (zip it first if the GUI only accepts zips — a zip of
`blender_mcp_addon/` works).

### Configure Remote Mode (GUI)

**Edit → Preferences → Add-ons → MCP Remote → options:**

| Setting | What to set |
|---|---|
| **Host** | `0.0.0.0` (or leave localhost and enable Remote Mode) |
| **Port** | `9877` (any free port) |
| **Remote Mode** | ✅ on — binds to all interfaces |
| **Auth Token** | leave empty for LAN use; set a secret only for shared/VPN networks |
| **Allowed IPs** | optional; e.g. `192.168.1.50` — the AI machine's IP (blank = any IP) |

Then click **Start MCP Bridge Server**. The panel shows
*"Server is running"*. Windows Firewall will prompt for Blender — **Allow** it.

> **Headless / no GUI:** run
> `blender --background --python test_alive.py`
> (edit the host/port/`srv.REMOTE_MODE` lines in that file).

### Security notes

- The add-on executes **arbitrary Python** sent by the AI. The official add-on
  was localhost-only (loopback); Remote Mode extends that to the network, so
  treat the bridge like a remote shell for anyone who can reach the port.
- Keep it on a trusted LAN / VPN only. Don't port-forward 9877 to the internet.
- The IP allowlist and optional auth token are extra hardening if the network
  is shared; they are not a sandbox.
- Blender requires **Allow Online Access** (Preferences → System → Network)
  for the bridge to start.

---

## 2. AI machine — run the MCP server

```bat
pip install -e mcp
```

Then point your MCP client at it. Example config:

```json
{
  "mcpServers": {
    "blender": {
      "command": "blender-mcp-remote",
      "args": ["--host", "192.168.1.20", "--port", "9877"],
      "env": {}
    }
  }
}
```

`--host` is the **Blender machine's LAN IP**, `--port` its bridge port.
`--token` is only needed if you set an Auth Token on the Blender side.

Environment variables also work: `BLENDER_MCP_HOST`, `BLENDER_MCP_PORT`,
`BLENDER_MCP_TOKEN`.

### Tools exposed (same spirit as the official server)

| Tool | Description |
|---|---|
| `execute_blender_code` | Run Python in Blender's session (the workhorse) |
| `get_objects_summary` | Collection hierarchy + object info |
| `get_object_detail_summary` | Deep-dive on one object by name |
| `get_blendfile_summary_path_info` | File path, save state, backups |
| `get_screenshot_of_window_as_image` | PNG screenshot of the whole window |
| `get_screenshot_of_area_as_image` | PNG screenshot of one area (e.g. VIEW_3D) |
| `jump_to_view3d_object_by_name` | Frame an object in the 3D viewport |
| `render_viewport_to_path` | Render current scene to a file on the Blender machine |
| `ping_blender` | Connectivity + version check |

---

## 3. Test it

On the Blender machine (bridge up), then on the AI machine:

```bat
set BLENDER_MCP_HOST=192.168.1.20
set BLENDER_MCP_PORT=9877
blender-mcp-remote
```

Or run the bundled end-to-end test (spins up its own headless Blender):

```bat
python e2e_test.py
```

---

## Protocol notes

The wire protocol between the MCP server and the add-on is the official one:

- TCP, one JSON object per request terminated with `\0` (null byte)
- Request: `{"type": "execute", "code": "...", "strict_json": bool, "token": "..."}`
- Response: `{"status": "ok"|"error", "result": ..., "message": ..., "stdout": ..., "stderr": ...}`

Because of this, the MCP server in `mcp/` also works against the **stock**
Blender Lab add-on (no Remote Mode needed) whenever the host/port is reachable
— e.g. over an SSH tunnel:

```bat
ssh -R 9877:localhost:9876 user@blender-machine
```

---

## Differences from the official add-on

| | Official (`mcp`) | This rebuild (`mcp_remote`) |
|---|---|---|
| Default bind | `localhost` | `localhost` (Remote Mode opt-in) |
| Bind to all interfaces | ❌ | ✅ **Remote Mode** pref |
| Auth token | ❌ | ✅ optional (leave unset for LAN) |
| IP allowlist | ❌ | ✅ optional |
| Extension id | `mcp` | `mcp_remote` (installs side-by-side) |
| Everything else | — | unchanged from Blender Lab 1.0.3 |
