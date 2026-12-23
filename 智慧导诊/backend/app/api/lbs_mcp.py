"""L2 接口网关：真实地图 MCP 定位与周边医院 + 模拟推荐科室排班查询。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..db.database import get_db
from ..domain.hospital_dept_service import enrich_hospitals_with_depts, simulated_doctors_for_hospital
from ..integrations import map_mcp_client

router = APIRouter(prefix="/lbs", tags=["lbs-mcp"])


@router.get("/tools")
async def mcp_tools():
    tools = await map_mcp_client.list_mcp_tools()
    return {"server": "xunyi-map-mcp", "count": len(tools), "tools": tools}


@router.get("/locate")
async def locate(
    city: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
):
    return await map_mcp_client.locate_user(lat=lat, lon=lon, city=city)


@router.get("/hospitals")
async def around_hospitals(
    city: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    dept: str | None = None,
    mode: str = Query("dept", pattern="^(dept|hospital|symptom)$"),
    q: str = "",
    limit: int = Query(12, ge=1, le=30),
):
    loc = await map_mcp_client.locate_user(lat=lat, lon=lon, city=city)
    resolved_city = loc.get("city") or city or "南昌市"
    rlat = float(loc.get("lat") or lat or 28.6773)
    rlon = float(loc.get("lon") or lon or 115.8997)

    poi = await map_mcp_client.search_hospitals(
        city=resolved_city,
        lat=rlat,
        lon=rlon,
        keyword=q.strip(),
        limit=limit,
    )
    hospitals = enrich_hospitals_with_depts(poi.get("hospitals") or [], focus_dept=dept, mode=mode)
    return {
        "city": resolved_city,
        "center": {"lat": rlat, "lon": rlon},
        "provider": poi.get("provider", "map_mcp"),
        "mcp_tool": poi.get("mcp_tool", "maps_around_hospitals"),
        "mode": mode,
        "target_dept": dept,
        "total": len(hospitals),
        "hospitals": hospitals,
    }


@router.get("/hospital-slots")
def hospital_slots(
    hospital_id: str,
    hospital_name: str,
    dept: str,
    db: Session = Depends(get_db),
):
    docs = simulated_doctors_for_hospital(db, hospital_id=hospital_id, hospital_name=hospital_name, dept=dept)
    return {"hospital_id": hospital_id, "hospital_name": hospital_name, "dept": dept, "doctors": docs}
