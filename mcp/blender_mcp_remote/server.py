# SPDX-License-Identifier: MIT
"""
FastMCP server exposing the Blender tools over a remote socket bridge.

This mirrors the tool set of Blender Lab's official `blender-mcp` server
(execute_blender_code plus the scene-inspection tools) but sends the
requests over TCP to the Blender machine instead of localhost.
"""

__all__ = ("run_server",)

import json
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from .bridge import send_code  # noqa: F401

# Connection parameters are set by __main__ before run_server is called.
_HOST = "localhost"
_PORT = 9876
_TOKEN = ""


def set_connection(host: str, port: int, token: str) -> None:
    global _HOST, _PORT, _TOKEN
    _HOST, _PORT, _TOKEN = host, port, token


def _send(code: str, strict_json: bool = True) -> dict[str, Any]:
    """
    Send tool-code to the Blender bridge, injecting the auth token.
    """
    result = send_code(code, strict_json=strict_json, host=_HOST, port=_PORT, token=_TOKEN)
    return result


def _toolcode_call(main_expr: str) -> str:
    """
    Build the calling-convention footer used by the official tools.
    """
    return (
        "\n_rv = {expr}\n"
        "if callable(_rv):\n"
        "    check_is_finished = _rv\n"
        "    result = {{}}\n"
        "else:\n"
        "    result = _rv._asdict()\n"
    ).format(expr=main_expr)


INSTRUCTIONS = """\
You have access to Blender tools to interact with a Blender scene directly.
Blender must be running on a remote machine with the MCP Remote add-on enabled and its bridge server started.

IMPORTANT: Respect existing structure and naming conventions.
NEVER assume missing values - inspect the scene first.
Do not destructively modify objects without confirmation.

# Executing Code

The `execute_blender_code` tool runs Python code via `bpy` in the connected Blender instance.
The code runs remotely - files it reads/writes live on the Blender machine, not this one.
Paths for screenshots/renders must be paths on the Blender machine.

The `execute_blender_code` tool is a last resort; prefer the structured tools when they fit.

Prefer operators (`bpy.ops`) for standard actions - they handle defaults and context.
Use the data API (`bpy.data`) for precise control or to avoid side effects.

Many operators depend on the current mode and which objects are active/selected.
Verify or set the mode first. The **active object** and **selection** are distinct.

Return structured data (dicts, lists) from executed code, not print output.

# Scene & Data Structure

Blender uses a datablock system - objects and their underlying data are separate entities.
Hierarchy: Scene > View Layer > Collection > Object > Datablocks.
Objects created via the data API must be linked to a collection to appear in a scene.
Names auto-append `.001`, `.002` on collision - capture references immediately after creation.

Exploring scenes:
* Walk the collection hierarchy for an overview first (`get_objects_summary`).
* Check object types, parenting, modifiers, and materials before making changes.
* Use `get_object_detail_summary` for a single object's full details.

# Screenshots & Renders

* `get_screenshot_of_window_as_image` returns a PNG of the whole Blender window.
* `get_screenshot_of_area_as_image` returns a PNG of a single area (e.g. VIEW_3D).
* `render_viewport_to_path` renders the scene to a file on the Blender machine.
"""


def run_server(host: str, port: int, token: str) -> int:
    set_connection(host, port, token)

    mcp = FastMCP("blender-mcp-remote", instructions=INSTRUCTIONS)

    # ------------------------------------------------------------------
    # execute_blender_code
    # ------------------------------------------------------------------

    @mcp.tool(annotations=ToolAnnotations(title="Execute Python Code", destructiveHint=True))
    def execute_blender_code(code: str) -> dict[str, Any]:
        """
        Execute Python code in the connected (remote) Blender instance.

        The code runs in Blender's Python environment with full access to ``bpy``.
        To return data, assign a JSON-serialisable dict to a variable named ``result``.
        Note: this runs on the remote machine - file paths refer to that machine.
        """
        return _send(code, strict_json=False)

    # ------------------------------------------------------------------
    # get_objects_summary
    # ------------------------------------------------------------------

    @mcp.tool(annotations=ToolAnnotations(title="Get Objects Summary", readOnlyHint=True))
    def get_objects_summary() -> dict[str, Any]:
        """
        Return the scene's collection hierarchy and their objects.

        Each collection lists its objects (name, type, parent, data name,
        selection, visibility) and nested child collections.
        """
        code = _GET_OBJECTS_SUMMARY_TOOLCODE + _toolcode_call("main(None)")
        return _send(code, strict_json=True)

    # ------------------------------------------------------------------
    # get_object_detail_summary
    # ------------------------------------------------------------------

    @mcp.tool(annotations=ToolAnnotations(title="Get Object Detail Summary", readOnlyHint=True))
    def get_object_detail_summary(name: str) -> dict[str, Any]:
        """
        Return a structured summary of the object identified by *name*.

        Includes transform, modifiers, materials, constraints, and data-block info.
        """
        code = _GET_OBJECT_DETAIL_TOOLCODE + _toolcode_call("main(Params(name={name!r}))".format(name=name))
        return _send(code, strict_json=True)

    # ------------------------------------------------------------------
    # get_blendfile_summary_path_info
    # ------------------------------------------------------------------

    @mcp.tool(annotations=ToolAnnotations(title="Get Blend File Path Info", readOnlyHint=True))
    def get_blendfile_summary_path_info() -> dict[str, Any]:
        """
        Simple/fast access to the blend file's path, save status, age, and backups.
        """
        code = _BLEDFILE_PATH_TOOLCODE + _toolcode_call("main(None)")
        return _send(code, strict_json=True)

    # ------------------------------------------------------------------
    # get_screenshot_of_window_as_image
    # ------------------------------------------------------------------

    @mcp.tool(annotations=ToolAnnotations(title="Screenshot Window as Image", readOnlyHint=True))
    def get_screenshot_of_window_as_image() -> dict[str, Any]:
        """
        Take a screenshot of the entire Blender window on the remote machine
        and return it as a PNG image (base64-encoded).
        """
        code = _SCREENSHOT_WINDOW_TOOLCODE + _toolcode_call("main(None)")
        return _send(code, strict_json=True)

    # ------------------------------------------------------------------
    # get_screenshot_of_area_as_image
    # ------------------------------------------------------------------

    @mcp.tool(annotations=ToolAnnotations(title="Screenshot Area as Image", readOnlyHint=True))
    def get_screenshot_of_area_as_image(space_type: str = "VIEW_3D") -> dict[str, Any]:
        """
        Take a screenshot of a single Blender area and return it as a PNG image.

        *space_type* is the area type, e.g. ``VIEW_3D``, ``PROPERTIES``, ``OUTLINER``.
        """
        code = _SCREENSHOT_AREA_TOOLCODE + _toolcode_call(
            "main(Params(space_type={st!r}))".format(st=space_type)
        )
        return _send(code, strict_json=True)

    # ------------------------------------------------------------------
    # jump_to_view3d_object_by_name
    # ------------------------------------------------------------------

    @mcp.tool(annotations=ToolAnnotations(title="Focus on Object", destructiveHint=True))
    def jump_to_view3d_object_by_name(name: str, allow_edits: bool = False) -> dict[str, Any]:
        """
        Move the 3D viewport to focus on an object by *name*.

        If *allow_edits* is True the object may be un-hidden and its
        collections enabled to make it visible.
        """
        code = _JUMP_VIEW3D_TOOLCODE + _toolcode_call(
            "main(Params(name={name!r}, allow_edits={ed!r}))".format(name=name, ed=allow_edits)
        )
        return _send(code, strict_json=True)

    # ------------------------------------------------------------------
    # render_viewport_to_path
    # ------------------------------------------------------------------

    @mcp.tool(annotations=ToolAnnotations(title="Render Viewport to Path", readOnlyHint=True))
    def render_viewport_to_path(output_path: str) -> dict[str, Any]:
        """
        Render the current scene to *output_path* using current render settings.

        The path is on the remote Blender machine.
        """
        code = _RENDER_VIEWPORT_TOOLCODE + _toolcode_call(
            "main(Params(output_path={p!r}))".format(p=output_path)
        )
        return _send(code, strict_json=True)

    # ------------------------------------------------------------------
    # ping_blender (remote-specific convenience tool)
    # ------------------------------------------------------------------

    @mcp.tool(annotations=ToolAnnotations(title="Ping Blender", readOnlyHint=True))
    def ping_blender() -> dict[str, Any]:
        """
        Check that the remote Blender bridge is reachable.

        Returns the Blender version and the current scene name.
        """
        code = (
            "import bpy\n"
            "result = {\"status\": \"ok\",\n"
            "         \"blender_version\": bpy.app.version_string,\n"
            "         \"scene\": bpy.context.scene.name}\n"
        )
        return _send(code, strict_json=True)

    mcp.run(transport="stdio")
    return 0


# ----------------------------------------------------------------------
# Tool-code constants (executed inside Blender, sent over the socket).
# These mirror the official blender_mcp tool-code so results match.
# ----------------------------------------------------------------------

_GET_OBJECTS_SUMMARY_TOOLCODE = '''
from typing import Any, NamedTuple

_Object = Any
_Collection = Any
_LayerCollection = Any


class Result(NamedTuple):
    status: str
    scene_name: str
    active_workspace: str | None
    active_object: str | None
    object_mode: str | None
    camera_object: str | None
    collections: list[dict[str, Any]]


def _object_info(obj: _Object) -> dict[str, Any]:
    info: dict[str, Any] = {
        "name": obj.name,
        "type": obj.type,
        "parent": obj.parent.name if obj.parent else None,
        "data_name": obj.data.name if obj.data else None,
        "selected": obj.select_get(),
        "visible": obj.visible_get(),
        "hide_viewport": obj.hide_get(),
    }
    if obj.type == 'EMPTY' and obj.instance_type == 'COLLECTION' and obj.instance_collection is not None:
        info["instance_collection"] = obj.instance_collection.name
    return info


def _layer_collection_tree(lc: _LayerCollection) -> dict[str, Any]:
    col = lc.collection
    return {
        "name": col.name,
        "exclude": lc.exclude,
        "hide_viewport": col.hide_viewport,
        "objects": sorted(
            [_object_info(obj) for obj in col.objects],
            key=lambda o: o["name"],
        ),
        "children": sorted(
            [_layer_collection_tree(child) for child in lc.children],
            key=lambda c: c["name"],
        ),
    }


def main(params: None) -> Result:
    del params
    from bpy import context

    scene = context.scene
    view_layer = context.view_layer

    root = view_layer.layer_collection
    collections = sorted(
        [_layer_collection_tree(root)],
        key=lambda c: c["name"],
    )

    active = view_layer.objects.active
    window = getattr(context, "window", None)
    return Result(
        status="ok",
        scene_name=scene.name,
        active_workspace=window.workspace.name if window else None,
        active_object=active.name if active else None,
        object_mode=context.mode if active else None,
        camera_object=scene.camera.name if scene.camera else None,
        collections=collections,
    )
'''


_GET_OBJECT_DETAIL_TOOLCODE = '''
from typing import Any, NamedTuple


class Params(NamedTuple):
    name: str


class Result(NamedTuple):
    status: str
    name: str | None
    error: str | None
    detail: dict[str, Any] | None


def main(params: Params) -> Result:
    from bpy import context, data

    obj = data.objects.get(params.name)
    if obj is None:
        return Result(status="error", name=params.name, error="Object not found", detail=None)

    detail: dict[str, Any] = {
        "type": obj.type,
        "location": list(obj.location),
        "rotation_euler": list(obj.rotation_euler),
        "scale": list(obj.scale),
        "parent": obj.parent.name if obj.parent else None,
        "data_name": obj.data.name if obj.data else None,
        "modifiers": [m.name for m in obj.modifiers] if hasattr(obj, "modifiers") else [],
        "materials": [s.material.name if s.material else None for s in obj.material_slots] if hasattr(obj, "material_slots") else [],
        "constraints": [c.name for c in obj.constraints] if hasattr(obj, "constraints") else [],
        "selected": obj.select_get(),
        "visible": obj.visible_get(),
        "hide_viewport": obj.hide_get(),
        "hide_render": obj.hide_render,
    }
    return Result(status="ok", name=obj.name, error=None, detail=detail)
'''


_BLEDFILE_PATH_TOOLCODE = '''
from typing import Any, NamedTuple
import os
import time


class Result(NamedTuple):
    status: str
    filepath: str | None
    is_modified: bool
    is_saved: bool
    age_seconds: float | None
    backup_count: int


def main(params: None) -> Result:
    del params
    import bpy

    filepath = bpy.data.filepath
    if not filepath:
        return Result(
            status="ok", filepath=None, is_modified=bpy.data.is_dirty,
            is_saved=False, age_seconds=None, backup_count=0,
        )

    try:
        stat = os.stat(filepath)
        age = time.time() - stat.st_mtime
    except OSError:
        age = None

    backups = 0
    folder = os.path.dirname(filepath)
    base = os.path.basename(filepath)
    if os.path.isdir(folder):
        for name in os.listdir(folder):
            if name.startswith(base) and name != base:
                backups += 1

    return Result(
        status="ok", filepath=filepath, is_modified=bpy.data.is_dirty,
        is_saved=not bpy.data.is_dirty, age_seconds=age, backup_count=backups,
    )
'''


_SCREENSHOT_WINDOW_TOOLCODE = '''
import base64
import os
from typing import Any, NamedTuple


class Result(NamedTuple):
    status: str
    image_base64: str | None
    error: str | None
    width: int | None
    height: int | None


def main(params: None) -> Result:
    del params
    import bpy

    win = bpy.context.window_manager.windows[0] if bpy.context.window_manager.windows else None
    if win is None:
        return Result(status="error", image_base64=None, error="No window available", width=None, height=None)

    filepath = os.path.join(bpy.app.tempdir, "blmcp_remote_screenshot.png")
    with bpy.context.temp_override(window=win, screen=win.screen):
        bpy.ops.screenshot.filepath = filepath
        bpy.ops.screenshot.operation = 'FILE_NORMAL'
        bpy.ops.screenshot()

    if not os.path.exists(filepath):
        return Result(status="error", image_base64=None, error="Screenshot failed", width=None, height=None)

    with open(filepath, "rb") as fh:
        data = fh.read()
    os.remove(filepath)

    # Get dimensions from the PNG header (avoid loading into bpy.data).
    import struct
    w = h = None
    if data[:8] == b"\\x89PNG\\r\\n\\x1a\\n" and len(data) > 24:
        w, h = struct.unpack(">II", data[16:24])

    return Result(
        status="ok",
        image_base64=base64.b64encode(data).decode("ascii"),
        error=None,
        width=w,
        height=h,
    )
'''


_SCREENSHOT_AREA_TOOLCODE = '''
import base64
import os
from typing import Any, NamedTuple


class Params(NamedTuple):
    space_type: str


class Result(NamedTuple):
    status: str
    image_base64: str | None
    error: str | None


def main(params: Params) -> Result:
    import bpy

    win = bpy.context.window_manager.windows[0] if bpy.context.window_manager.windows else None
    if win is None:
        return Result(status="error", image_base64=None, error="No window available")

    # Find an area of the requested space type.
    target_area = None
    for area in win.screen.areas:
        if area.type == params.space_type:
            target_area = area
            break

    if target_area is None:
        return Result(status="error", image_base64=None,
                      error="No area of type {!r} found".format(params.space_type))

    filepath = os.path.join(bpy.app.tempdir, "blmcp_remote_area_screenshot.png")
    region = target_area.regions[-1] if target_area.regions else None
    with bpy.context.temp_override(window=win, screen=win.screen, area=target_area, region=region):
        bpy.ops.screenshot.filepath = filepath
        bpy.ops.screenshot.operation = 'FILE_NORMAL'
        bpy.ops.screenshot()

    if not os.path.exists(filepath):
        return Result(status="error", image_base64=None, error="Screenshot failed")

    with open(filepath, "rb") as fh:
        data = fh.read()
    os.remove(filepath)

    return Result(status="ok", image_base64=base64.b64encode(data).decode("ascii"), error=None)
'''


_JUMP_VIEW3D_TOOLCODE = '''
from typing import Any, NamedTuple


class Params(NamedTuple):
    name: str
    allow_edits: bool


class Result(NamedTuple):
    status: str
    name: str | None
    error: str | None


def main(params: Params) -> Result:
    from bpy import context, data

    obj = data.objects.get(params.name)
    if obj is None:
        return Result(status="error", name=params.name, error="Object not found")

    if params.allow_edits:
        obj.hide_set(False)
        obj.hide_viewport = False
        for lc_col in obj.users_collection:
            lc_col.hide_viewport = False
            lc_col.hide_render = False

    # Select and make active, then frame the selection in any 3D viewport.
    for o in context.selected_objects:
        o.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj

    window = context.window
    if window:
        with context.temp_override(window=window):
            for area in window.screen.areas:
                if area.type == 'VIEW_3D':
                    for region in area.regions:
                        if region.type == 'WINDOW':
                            with context.temp_override(area=area, region=region):
                                bpy.ops.view3d.view_selected()
                    break

    return Result(status="ok", name=obj.name, error=None)
'''


_RENDER_VIEWPORT_TOOLCODE = '''
import os
from typing import Any, NamedTuple


class Params(NamedTuple):
    output_path: str


class Result(NamedTuple):
    status: str
    output_path: str | None
    error: str | None
    width: int | None
    height: int | None


def main(params: Params) -> Result:
    import bpy

    scene = bpy.context.scene
    old_filepath = scene.render.filepath
    old_resolution = (scene.render.resolution_x, scene.render.resolution_y,
                      scene.render.resolution_percentage)

    try:
        scene.render.filepath = params.output_path
        bpy.ops.render.render(write_still=True)
    except Exception as ex:
        return Result(status="error", output_path=None, error=str(ex), width=None, height=None)
    finally:
        scene.render.filepath = old_filepath

    if not os.path.exists(params.output_path):
        return Result(status="error", output_path=params.output_path,
                      error="Render did not produce a file", width=None, height=None)

    return Result(
        status="ok",
        output_path=params.output_path,
        error=None,
        width=old_resolution[0],
        height=old_resolution[1],
    )
'''
