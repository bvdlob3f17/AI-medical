"""L5 · 地图 MCP 客户端桥接：通过标准 MCP Server list_tools / call_tool 接口调用地图能力。"""
from __future__ import annotations

import json
from typing import Any

from ..mcp.map_mcp_server import mcp as map_mcp


async def list_mcp_tools() -> list[dict[str, str]]:
    tools = await map_mcp.list_tools()
    return [
        {
            "name": t.name,
            "description": (t.description or "").strip(),
            "server": "xunyi-map-mcp",
        }
        for t in tools
    ]


async def call_map_tool(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    res = await map_mcp.call_tool(name, arguments or {})
    # mcp 2.x CallToolResult.content 是 TextContent 列表
    raw = ""
    for block in getattr(res, "content", []) or []:
        txt = getattr(block, "text", None)
        if txt:
            raw = txt
            break
    if not raw and getattr(res, "structuredContent", None):
        return dict(res.structuredContent)
    return json.loads(raw) if raw else {}


async def locate_user(lat: float | None = None, lon: float | None = None, city: str | None = None) -> dict[str, Any]:
    if city and lat is not None and lon is not None:
        return {"city": city, "lat": lat, "lon": lon, "provider": "selected"}
    if city:
        return await call_map_tool("maps_geocode", {"city": city})
    if lat is not None and lon is not None:
        return await call_map_tool("maps_reverse_geocode", {"lat": lat, "lon": lon})
    return await call_map_tool("maps_ip_location", {})


async def search_hospitals(
    *,
    city: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    keyword: str = "",
    limit: int = 12,
) -> dict[str, Any]:
    args: dict[str, Any] = {"keyword": keyword, "limit": limit}
    if city:
        args["city"] = city
    if lat is not None and lon is not None:
        args["lat"] = lat
        args["lon"] = lon
    return await call_map_tool("maps_around_hospitals", args)
