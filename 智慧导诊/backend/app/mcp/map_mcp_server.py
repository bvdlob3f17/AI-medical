"""L5 · 真实地图 MCP Server（基于官方 mcp 2.x MCPServer）。

支持两种运行方式：
1. 作为独立标准 MCP Server 通过 stdio 挂载：`python -m app.mcp.map_mcp_server`
2. 被应用内 `map_mcp_client.py` 通过 `mcp.list_tools()` / `mcp.call_tool()` 标准协议调用

数据源策略：
- 若 `.env` / 环境变量配置了 `AMAP_MAPS_API_KEY`，优先使用高德地图 Web 服务 API；
- 否则默认使用真实开放服务：太平洋 IP 归属定位 (`whois.pconline.com.cn`) + OpenStreetMap Nominatim 地理编码与周边医院 POI 检索；
- 附带 10 分钟 TTL 缓存及断网应急兜底，确保临床导诊主流程永不阻塞。
"""
from __future__ import annotations

import json
import math
import os
import time
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer

mcp = MCPServer("xunyi-map-mcp")

_UA = {"User-Agent": "XunYiSmartTriage/2.0 (medical-triage-mcp)"}
_CACHE: dict[str, tuple[float, Any]] = {}
_TTL = 600.0

_CITY_COORDS: dict[str, tuple[float, float]] = {
    "南昌市": (28.6773, 115.8997),
    "北京市": (39.9042, 116.4074),
    "上海市": (31.2304, 121.4737),
    "广州市": (23.1291, 113.2644),
    "深圳市": (22.5431, 114.0579),
    "杭州市": (30.2741, 120.1551),
    "合肥市": (31.8206, 117.2272),
    "成都市": (30.5728, 104.0668),
    "武汉市": (30.5928, 114.3055),
    "南京市": (32.0603, 118.7969),
    "长沙市": (28.2282, 112.9388),
}


def _cache_get(key: str) -> Any | None:
    item = _CACHE.get(key)
    if item and (time.time() - item[0]) < _TTL:
        return item[1]
    return None


def _cache_set(key: str, val: Any) -> Any:
    if len(_CACHE) >= 256 and key not in _CACHE:
        _CACHE.pop(next(iter(_CACHE)))
    _CACHE[key] = (time.time(), val)
    return val


def _amap_key() -> str:
    return (os.environ.get("AMAP_MAPS_API_KEY") or os.environ.get("AMAP_KEY") or "").strip()


def _offline() -> bool:
    from ..core.maas import enabled
    return not enabled("maps") or os.environ.get("XUNYI_MAP_OFFLINE", "") == "1"


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 1)


def _infer_grade(name: str) -> tuple[str, str]:
    """根据医院名称推断级别与层级（tier）。"""
    if any(k in name for k in ("肿瘤", "儿童", "妇幼", "口腔", "精神", "眼科", "耳鼻喉", "心血管", "胸科")):
        grade = "三甲专科" if any(k in name for k in ("省", "大学", "市", "第一", "附属")) else "专科医院"
        return grade, "specialty"
    if any(k in name for k in ("附属", "省人民", "中心医院", "908", "90", "第一医院", "第二医院", "第三医院", "中医院", "人民医院")):
        if any(k in name for k in ("附属", "省", "908", "市第一", "市第二", "第三", "第四", "大学")):
            return "三甲", "tertiary"
        return "二甲", "secondary"
    if any(k in name for k in ("社区", "卫生服务", "卫生院", "诊所")):
        return "社区", "community"
    return "二级", "secondary"


def _clean_addr(display_name: str, name: str) -> str:
    parts = [p.strip() for p in display_name.split(",") if p.strip()]
    if parts and parts[0] == name:
        parts = parts[1:]
    parts = [p for p in parts if p != "中国" and not p.isdigit()]
    # Nominatim 中文 display_name 是从细到粗，反转为 省/市/区/路/门牌 更符合国内习惯
    rev = list(reversed(parts))
    return "".join(rev[-4:]) if len(rev) > 4 else "".join(rev)


def _is_valid_hospital(name: str) -> bool:
    if not name or len(name) < 3:
        return False
    bad = ("建设中", "在建", "筹建", "整容", "美容", "私密", "医美", "宠物", "动物", "停车场", "门诊部旧址", "血站", "血液中心", "献血", "疾控", "疾病预防控制", "采血点", "旧址")
    if any(b in name for b in bad):
        return False
    return any(g in name for g in ("医院", "保健院", "卫生院", "卫生服务中心", "医疗中心", "妇幼保健中心", "院区"))


@mcp.tool()
async def maps_geocode(city: str) -> str:
    """将城市名称解析为经纬度与搜索边界（GeoCode）。"""
    city = (city or "南昌市").strip()
    ck = f"geo:{city}"
    if (c := _cache_get(ck)) is not None:
        return json.dumps(c, ensure_ascii=False)

    center = _CITY_COORDS.get(city) or _CITY_COORDS.get(city + "市")
    if center:
        return json.dumps({"city": city, "lat": center[0], "lon": center[1], "provider": "city_center"}, ensure_ascii=False)

    if not _offline():
        key = _amap_key()
        try:
            async with httpx.AsyncClient(timeout=3.0, headers=_UA) as client:
                if key:
                    r = await client.get("https://restapi.amap.com/v3/geocode/geo", params={"key": key, "address": city})
                    j = r.json()
                    if j.get("status") == "1" and j.get("geocodes"):
                        lon_s, lat_s = j["geocodes"][0]["location"].split(",")
                        res = {"city": city, "lat": float(lat_s), "lon": float(lon_s), "provider": "amap_mcp"}
                        return json.dumps(_cache_set(ck, res), ensure_ascii=False)
                r = await client.get(
                    "https://nominatim.openstreetmap.org/search",
                    params={"city": city, "country": "China", "format": "jsonv2", "limit": 1, "accept-language": "zh-CN"},
                )
                arr = r.json()
                if arr:
                    res = {
                        "city": city,
                        "lat": float(arr[0]["lat"]),
                        "lon": float(arr[0]["lon"]),
                        "provider": "osm_nominatim_mcp",
                    }
                    return json.dumps(_cache_set(ck, res), ensure_ascii=False)
        except Exception:
            pass

    lat, lon = _CITY_COORDS.get(city) or _CITY_COORDS.get(city + "市") or (28.6773, 115.8997)
    res = {"city": city, "lat": lat, "lon": lon, "provider": "builtin_geo_fallback"}
    return json.dumps(_cache_set(ck, res), ensure_ascii=False)


@mcp.tool()
async def maps_ip_location() -> str:
    """根据当前公网出口 IP 定位真实省市及经纬度。"""
    ck = "iploc:self"
    if (c := _cache_get(ck)) is not None:
        return json.dumps(c, ensure_ascii=False)

    city = "南昌市"
    province = "江西省"
    ip = ""
    provider = "builtin_ip_fallback"

    if not _offline():
        key = _amap_key()
        try:
            async with httpx.AsyncClient(timeout=5.0, headers=_UA) as client:
                if key:
                    r = await client.get("https://restapi.amap.com/v3/ip", params={"key": key})
                    j = r.json()
                    if j.get("status") == "1" and j.get("city"):
                        city = j["city"]
                        province = j.get("province", "")
                        provider = "amap_ip_mcp"
                else:
                    r = await client.get("https://whois.pconline.com.cn/ipJson.jsp?json=true")
                    j = json.loads(r.content.decode("gbk", errors="ignore"))
                    if j.get("city"):
                        city = j["city"]
                        province = j.get("pro", "")
                        ip = j.get("ip", "")
                        provider = "pconline_ip_mcp"
        except Exception:
            pass

    geo = json.loads(await maps_geocode(city))
    res = {
        "ip": ip,
        "province": province,
        "city": city,
        "lat": geo["lat"],
        "lon": geo["lon"],
        "provider": provider,
    }
    return json.dumps(_cache_set(ck, res), ensure_ascii=False)


@mcp.tool()
async def maps_reverse_geocode(lat: float, lon: float) -> str:
    """根据经纬度逆地理编码获取城市与区县名称。"""
    ck = f"rev:{lat}:{lon}"
    if (c := _cache_get(ck)) is not None:
        return json.dumps(c, ensure_ascii=False)

    if not _offline():
        try:
            async with httpx.AsyncClient(timeout=6.0, headers=_UA) as client:
                r = await client.get(
                    "https://nominatim.openstreetmap.org/reverse",
                    params={"lat": lat, "lon": lon, "format": "jsonv2", "accept-language": "zh-CN"},
                )
                j = r.json()
                addr = j.get("address") or {}
                city = addr.get("city") or addr.get("town") or addr.get("state") or "当前位置"
                res = {
                    "city": city,
                    "district": addr.get("city_district") or addr.get("county") or "",
                    "display_name": j.get("display_name", ""),
                    "lat": lat,
                    "lon": lon,
                    "provider": "osm_nominatim_mcp",
                }
                return json.dumps(_cache_set(ck, res), ensure_ascii=False)
        except Exception:
            pass

    res = {"city": "南昌市", "district": "", "display_name": "", "lat": lat, "lon": lon, "provider": "fallback"}
    return json.dumps(_cache_set(ck, res), ensure_ascii=False)


@mcp.tool()
async def maps_around_hospitals(
    city: str = "",
    lat: float = 0.0,
    lon: float = 0.0,
    keyword: str = "",
    limit: int = 12,
) -> str:
    """查询用户定位城市及坐标周边真实医院 POI 列表（含距离、地址、推算等级）。"""
    if not city and (lat == 0.0 and lon == 0.0):
        loc = json.loads(await maps_ip_location())
        city, lat, lon = loc["city"], loc["lat"], loc["lon"]
    elif city and (lat == 0.0 and lon == 0.0):
        geo = json.loads(await maps_geocode(city))
        lat, lon = geo["lat"], geo["lon"]
    elif not city:
        rev = json.loads(await maps_reverse_geocode(lat, lon))
        city = rev["city"]

    ck = f"hosp:{city}:{lat}:{lon}:{keyword}:{limit}"
    if (c := _cache_get(ck)) is not None:
        return json.dumps(c, ensure_ascii=False)

    hospitals: list[dict] = []
    provider = "fallback"

    if not _offline():
        key = _amap_key()
        try:
            async with httpx.AsyncClient(timeout=2.5, headers=_UA) as client:
                if key:
                    r = await client.get(
                        "https://restapi.amap.com/v3/place/around",
                        params={
                            "key": key,
                            "location": f"{lon},{lat}",
                            "keywords": keyword or "医院",
                            "types": "090100|090200",
                            "radius": 25000,
                            "offset": 25,
                        },
                    )
                    j = r.json()
                    for idx, p in enumerate(j.get("pois") or []):
                        name = p.get("name", "")
                        if not _is_valid_hospital(name):
                            continue
                        plon, plat = map(float, p["location"].split(","))
                        grade, tier = _infer_grade(name)
                        dist = round(float(p.get("distance", 0)) / 1000, 1) if p.get("distance") else _haversine_km(lat, lon, plat, plon)
                        hospitals.append({
                            "id": f"MAP_{p.get('id', idx)}",
                            "name": name,
                            "grade": grade,
                            "tier": tier,
                            "distance_km": dist,
                            "address": (p.get("adname", "") + p.get("address", "")) or city,
                            "lat": plat,
                            "lon": plon,
                            "city": city,
                            "source": "amap_mcp",
                        })
                    if hospitals:
                        provider = "amap_mcp"
                if not hospitals:
                    vb = f"{lon - 0.25},{lat + 0.22},{lon + 0.25},{lat - 0.22}"
                    r = await client.get(
                        "https://nominatim.openstreetmap.org/search",
                        params={
                            "q": keyword if keyword and keyword != "医院" else "hospital",
                            "format": "jsonv2",
                            "viewbox": vb,
                            "bounded": 1,
                            "addressdetails": 1,
                            "limit": 35,
                            "accept-language": "zh-CN",
                        },
                    )
                    arr = r.json() if r.status_code == 200 else []
                    seen: set[str] = set()
                    for item in arr:
                        name = (item.get("name") or "").replace("\u200e", "").replace("\u200f", "").strip()
                        if not _is_valid_hospital(name) or name in seen:
                            continue
                        seen.add(name)
                        plat, plon = float(item["lat"]), float(item["lon"])
                        grade, tier = _infer_grade(name)
                        hospitals.append({
                            "id": f"OSM_{item.get('osm_id', len(seen))}",
                            "name": name,
                            "grade": grade,
                            "tier": tier,
                            "distance_km": _haversine_km(lat, lon, plat, plon),
                            "address": _clean_addr(item.get("display_name", ""), name) or city,
                            "lat": plat,
                            "lon": plon,
                            "city": city,
                            "source": "osm_nominatim_mcp",
                        })
                    if hospitals:
                        provider = "osm_nominatim_mcp"
        except Exception:
            pass

    if not hospitals:
        # 断网或测试离线兜底：返回所属城市常见医院参考数据
        from ..knowledge.hospitals import HOSPITALS as LOCAL_H

        provider = "local_fallback"
        for h in LOCAL_H:
            if keyword and keyword not in h["name"]:
                continue
            hospitals.append({
                "id": h["id"],
                "name": h["name"],
                "grade": h["grade"].replace("甲等综合医院", "").replace("医院", "")[:4] or "二级",
                "tier": h["tier"],
                "distance_km": h["distance_km"],
                "address": f"{city}{h['address']}",
                "lat": lat,
                "lon": lon,
                "city": city,
                "source": "local_fallback",
            })

    hospitals.sort(key=lambda x: (x["distance_km"], 0 if x["tier"] in ("tertiary", "specialty") else 1))
    res = {
        "city": city,
        "center": {"lat": lat, "lon": lon},
        "total": len(hospitals),
        "hospitals": hospitals[:limit],
        "provider": provider,
        "mcp_tool": "maps_around_hospitals",
    }
    return json.dumps(_cache_set(ck, res), ensure_ascii=False)


if __name__ == "__main__":
    mcp.run()
