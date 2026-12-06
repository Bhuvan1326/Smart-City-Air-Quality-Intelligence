import asyncio
import json
import random
import uuid
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.logging import logger
from app.core.redis_client import get_redis
from app.services.aqi_providers import openaq, pune_stations

PUNE_STATIONS = [
    {
        "code": "PUNE_001",
        "name": "Karve Road CAAQMS",
        "ward": "W01",
        "lat": 18.5074,
        "lon": 73.8077,
    },
    {
        "code": "PUNE_002",
        "name": "Shivajinagar CAAQMS",
        "ward": "W02",
        "lat": 18.5308,
        "lon": 73.8475,
    },
    {
        "code": "PUNE_003",
        "name": "Hadapsar CAAQMS",
        "ward": "W03",
        "lat": 18.5089,
        "lon": 73.9259,
    },
    {
        "code": "PUNE_004",
        "name": "Pimpri CAAQMS",
        "ward": "W04",
        "lat": 18.6298,
        "lon": 73.7997,
    },
    {
        "code": "PUNE_005",
        "name": "Katraj CAAQMS",
        "ward": "W05",
        "lat": 18.4530,
        "lon": 73.8618,
    },
    {
        "code": "PUNE_006",
        "name": "Wakad CAAQMS",
        "ward": "W06",
        "lat": 18.5989,
        "lon": 73.7601,
    },
    {
        "code": "PUNE_007",
        "name": "Kothrud CAAQMS",
        "ward": "W07",
        "lat": 18.4968,
        "lon": 73.8126,
    },
    {
        "code": "PUNE_008",
        "name": "Yerawada CAAQMS",
        "ward": "W08",
        "lat": 18.5559,
        "lon": 73.9007,
    },
]

MUMBAI_STATIONS = [
    {
        "code": "MUM_001",
        "name": "Andheri CAAQMS",
        "ward": "K/W",
        "lat": 19.1136,
        "lon": 72.8697,
    },
    {
        "code": "MUM_002",
        "name": "Bandra CAAQMS",
        "ward": "H/W",
        "lat": 19.0596,
        "lon": 72.8295,
    },
    {
        "code": "MUM_003",
        "name": "Worli CAAQMS",
        "ward": "G/S",
        "lat": 19.0177,
        "lon": 72.8139,
    },
    {
        "code": "MUM_004",
        "name": "Chembur CAAQMS",
        "ward": "M/E",
        "lat": 19.0522,
        "lon": 72.8992,
    },
]

ALL_STATIONS = {
    "Pune": PUNE_STATIONS,
    "Mumbai": MUMBAI_STATIONS,
}



def _sub_index(
    value: float, breakpoints: list[tuple[float, float, int, int]]
) -> int | None:
    """Linear interpolation of a pollutant concentration to its AQI
    sub-index using CPCB-style breakpoint bands. Returns None if the value
    doesn't fall in a known band (caller decides how to handle that)."""
    for c_lo, c_hi, i_lo, i_hi in breakpoints:
        if c_lo <= value <= c_hi:
            return int(((i_hi - i_lo) / (c_hi - c_lo)) * (value - c_lo) + i_lo)
    if breakpoints and value > breakpoints[-1][1]:
        return breakpoints[-1][3]
    return None


_PM25_BREAKPOINTS = [
    (0, 30, 0, 50),
    (30, 60, 51, 100),
    (60, 90, 101, 200),
    (90, 120, 201, 300),
    (120, 250, 301, 400),
    (250, 500, 401, 500),
]
_PM10_BREAKPOINTS = [
    (0, 50, 0, 50),
    (50, 100, 51, 100),
    (100, 250, 101, 200),
    (250, 350, 201, 300),
    (350, 430, 301, 400),
    (430, 510, 401, 500),
]
_NO2_BREAKPOINTS = [
    (0, 40, 0, 50),
    (40, 80, 51, 100),
    (80, 180, 101, 200),
    (180, 280, 201, 300),
    (280, 400, 301, 400),
    (400, 500, 401, 500),
]
_SO2_BREAKPOINTS = [
    (0, 40, 0, 50),
    (40, 80, 51, 100),
    (80, 380, 101, 200),
    (380, 800, 201, 300),
    (800, 1600, 301, 400),
    (1600, 2100, 401, 500),
]
_CO_BREAKPOINTS = [
    (0, 1, 0, 50),
    (1, 2, 51, 100),
    (2, 10, 101, 200),
    (10, 17, 201, 300),
    (17, 34, 301, 400),
    (34, 50, 401, 500),
]
_O3_BREAKPOINTS = [
    (0, 50, 0, 50),
    (50, 100, 51, 100),
    (100, 168, 101, 200),
    (168, 208, 201, 300),
    (208, 748, 301, 400),
    (748, 1000, 401, 500),
]


def _calculate_aqi_from_pm25(pm25: float) -> int | None:
    """AQI from PM2.5 alone using Indian NAAQS breakpoints. Kept for
    callers/tests that only have a PM2.5 reading; prefer
    `calculate_overall_aqi` when other pollutants are available (BUG 017 —
    the true AQI is the max sub-index across all monitored pollutants,
    not PM2.5 alone)."""
    return _sub_index(pm25, _PM25_BREAKPOINTS)


def calculate_overall_aqi(
    *,
    pm25: float | None = None,
    pm10: float | None = None,
    no2: float | None = None,
    so2: float | None = None,
    co: float | None = None,
    o3: float | None = None,
) -> int | None:
    """Overall AQI = the maximum sub-index across every pollutant that was
    actually measured, per the CPCB Indian National AQI methodology this
    project already follows for PM2.5 — using only PM2.5 while ignoring
    PM10/NO2/SO2/CO/O3 readings that were collected right alongside it
    understates the AQI whenever another pollutant is the worse offender.
    """
    candidates = [
        _sub_index(pm25, _PM25_BREAKPOINTS) if pm25 is not None else None,
        _sub_index(pm10, _PM10_BREAKPOINTS) if pm10 is not None else None,
        _sub_index(no2, _NO2_BREAKPOINTS) if no2 is not None else None,
        _sub_index(so2, _SO2_BREAKPOINTS) if so2 is not None else None,
        _sub_index(co, _CO_BREAKPOINTS) if co is not None else None,
        _sub_index(o3, _O3_BREAKPOINTS) if o3 is not None else None,
    ]
    valid = [c for c in candidates if c is not None]
    if not valid:
        return None
    return max(valid)


def _generate_realistic_reading(station: dict, hour: int) -> dict:
    """Statistical AQI generator with diurnal patterns and ward-specific
    baselines.

    NOT part of the Live AQI production path (see requirement 4/20 —
    synthetic data must never enter Live AQI, dashboards, heatmap,
    alerts, etc.). Kept only for the unit tests that exercise this
    function directly, as a documented, isolated dev/test simulator
    (classification C, see requirement 20) — nothing in the production
    ingestion path calls it any more. `_build_reading_for_station` /
    `_fetch_aqi_async` below no longer call this: when OpenAQ has no live
    reading for a ward fixture, no reading is written at all rather than
    a fabricated one.
    """
    traffic_factor = 1.0
    if 7 <= hour <= 10 or 17 <= hour <= 20:
        traffic_factor = 1.6
    elif 0 <= hour <= 5:
        traffic_factor = 0.6

    baseline_pm25 = 45.0
    if station["ward"] in ("W04", "W03"):
        baseline_pm25 = 75.0

    pm25 = baseline_pm25 * traffic_factor * random.uniform(0.8, 1.2)
    pm10 = pm25 * random.uniform(1.5, 2.2)
    no2 = 30 + traffic_factor * 20 * random.uniform(0.7, 1.3)
    so2 = 8 + random.uniform(0, 12)
    co = 0.8 + traffic_factor * 0.6 * random.uniform(0.8, 1.2)
    o3 = max(0, 40 - traffic_factor * 10 + random.uniform(-10, 10))

    return {
        "pm25": round(pm25, 2),
        "pm10": round(pm10, 2),
        "no2": round(no2, 2),
        "so2": round(so2, 2),
        "co": round(co, 2),
        "o3": round(o3, 2),
        "aqi": calculate_overall_aqi(
            pm25=pm25, pm10=pm10, no2=no2, so2=so2, co=co, o3=o3
        ),
        "temperature": round(22 + random.uniform(-5, 10), 1),
        "humidity": round(55 + random.uniform(-20, 25), 1),
        "wind_speed": round(random.uniform(0.5, 8.0), 1),
        "wind_direction": round(random.uniform(0, 360), 1),
    }


async def _ensure_stations_exist(
    session, city: str, stations: list[dict]
) -> dict[str, str]:
    """Ensure monitoring stations exist in DB, return code->id mapping."""
    from geoalchemy2.elements import WKTElement

    from app.models.monitoring import MonitoringStation

    code_to_id = {}
    for s in stations:
        result = await session.execute(
            select(MonitoringStation.id, MonitoringStation.station_code).where(
                MonitoringStation.station_code == s["code"]
            )
        )
        row = result.one_or_none()
        if row:
            code_to_id[s["code"]] = row.id
        else:
            geom = WKTElement(f"POINT({s['lon']} {s['lat']})", srid=4326)
            station = MonitoringStation(
                name=s["name"],
                station_code=s["code"],
                city=city,
                ward_id=s["ward"],
                operator="MPCB / CPCB",
                latitude=s["lat"],
                longitude=s["lon"],
                geometry=geom,
                is_active=True,
                station_type="CAAQMS",
            )
            session.add(station)
            await session.flush()
            code_to_id[s["code"]] = station.id

    await session.commit()
    return code_to_id


def fetch_live_aqi_all_cities():
    """Pull live AQI data for all configured cities and persist to DB.

    Invoked directly (no Celery) by the "fetch-live-aqi" job in
    app/workers/scheduler.py — this project's in-process asyncio
    scheduler, which is what actually drives every scheduled/background
    job in the existing Render Web Service. There is no separate worker
    process.
    """
    asyncio.run(_fetch_aqi_async())


async def _build_reading_for_station(
    s: dict, hour: int
) -> tuple[dict, str, str] | None:
    """
    Returns (data, quality_flag, raw_data_json) for one station, or None if
    no real OpenAQ observation is available for it right now.

    Tries OpenAQ (real ground-station data) only. This function used to
    fall back to a statistical generator when OpenAQ had nothing — that
    fallback has been removed from the production ingestion path (see
    requirement 4: Live AQI must never contain synthetic/fabricated
    data). `_generate_realistic_reading` still exists for tests/dev use
    but is no longer called here. `hour` is accepted for backward
    compatibility with existing callers/tests but is unused now that
    there's no diurnal synthetic model to feed it into.
    """
    del hour
    if not openaq.is_configured():
        return None

    live = await openaq.fetch_nearest_reading(s["lat"], s["lon"])
    if live is None or live.pm25 is None:
        return None

    pm25 = live.pm25
    aqi = calculate_overall_aqi(
        pm25=pm25,
        pm10=live.pm10,
        no2=live.no2,
        so2=live.so2,
        co=live.co,
        o3=live.o3,
    )
    if aqi is None:
        logger.warning(
            "aqi_ingestion.no_valid_aqi_skipped",
            openaq_location_id=live.openaq_location_id,
        )
        return None
    data = {
        "pm25": pm25,
        "pm10": live.pm10,
        "no2": live.no2,
        "so2": live.so2,
        "co": live.co,
        "o3": live.o3,
        "aqi": aqi,
        "temperature": live.temperature,
        "humidity": live.humidity,
        "wind_speed": live.wind_speed,
        "wind_direction": live.wind_direction,
    }
    raw = json.dumps(
        {
            "source": "openaq",
            "openaq_location_id": live.openaq_location_id,
            "openaq_location_name": live.openaq_location_name,
            "distance_meters": live.distance_meters,
            "observed_at": live.observed_at.isoformat(),
        }
    )
    quality_flag = "stale" if getattr(live, "is_stale", False) else "good"
    return data, quality_flag, raw


def _observed_at_from_raw(raw: str) -> datetime | None:
    """The provider's observation time recorded in a built reading's raw JSON.
    None if absent/unparseable — callers must then NOT substitute fetch time."""
    try:
        value = json.loads(raw).get("observed_at")
        ts = datetime.fromisoformat(value) if value else None
    except (ValueError, TypeError, AttributeError):
        return None
    if ts is not None and ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    return ts


async def _fetch_aqi_async():
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.models.monitoring import AQIReading, MonitoringStation

    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    AsyncSession = async_sessionmaker(engine, expire_on_commit=False)

    now = datetime.now(UTC)
    hour = now.hour

    async with AsyncSession() as session:
        for city, stations in ALL_STATIONS.items():
            code_to_id = await _ensure_stations_exist(session, city, stations)
            readings = []
            skipped = 0
            skipped_not_new = 0
            newest_observed: dict = {}
            for s in stations:
                station_id = code_to_id[s["code"]]
                built = await _build_reading_for_station(s, hour)
                if built is None:
                    skipped += 1
                    continue
                data, quality_flag, raw = built

                observed_at = _observed_at_from_raw(raw)
                if observed_at is None:
                    skipped += 1
                    continue
                latest_ts = await session.scalar(
                    select(func.max(AQIReading.timestamp)).where(
                        AQIReading.station_id == station_id,
                        AQIReading.is_deleted.is_(False),
                        AQIReading.quality_flag != "synthetic",
                    )
                )
                if latest_ts is not None and observed_at <= latest_ts:
                    skipped_not_new += 1
                    continue

                reading = AQIReading(
                    station_id=station_id,
                    **data,
                    timestamp=observed_at,
                    latitude=s["lat"],
                    longitude=s["lon"],
                    quality_flag=quality_flag,
                    raw_data=raw,
                )
                readings.append(reading)
                newest_observed[station_id] = observed_at

            session.add_all(readings)

            for sid, observed in newest_observed.items():
                await session.execute(
                    update(MonitoringStation)
                    .where(MonitoringStation.id == sid)
                    .values(last_data_at=observed)
                )

            await session.commit()
            logger.info(
                "aqi_ingestion.complete",
                city=city,
                count=len(readings),
                live_from_openaq=len(readings),
                skipped_no_live_data=skipped,
                skipped_not_new_observation=skipped_not_new,
            )

    await engine.dispose()



PUNE_LIVE_LOCK_KEY = "lock:aqi_ingestion:fetch_live_aqi_pune_stations"
PUNE_LIVE_LOCK_TTL = 55


async def _get_pune_station_by_code(session, station_code: str):
    from app.models.monitoring import MonitoringStation

    result = await session.execute(
        select(MonitoringStation).where(
            MonitoringStation.station_code == station_code,
            MonitoringStation.is_deleted.is_(False),
        )
    )
    return result.scalar_one_or_none()


async def _search_pune_candidates(spec, candidate_cache: dict | None = None):
    key = (spec.search_lat, spec.search_lon, spec.search_radius_m)
    if candidate_cache is not None and key in candidate_cache:
        return candidate_cache[key]
    candidates = await openaq.search_locations_near(
        spec.search_lat,
        spec.search_lon,
        radius_m=spec.search_radius_m,
        limit=spec.search_limit,
    )
    if candidate_cache is not None and candidates:
        candidate_cache[key] = candidates
    return candidates


async def _retire_legacy_pune_live_stations(session) -> int:
    from app.models.monitoring import MonitoringStation

    result = await session.execute(
        update(MonitoringStation)
        .where(
            or_(
                MonitoringStation.station_code.in_(
                    sorted(pune_stations.RETIRED_STATION_CODES)
                ),
                MonitoringStation.openaq_location_id.in_(
                    sorted(pune_stations.RETIRED_OPENAQ_LOCATION_IDS)
                ),
            ),
            MonitoringStation.is_active.is_(True),
        )
        .values(is_active=False)
    )
    retired = result.rowcount or 0
    if retired:
        logger.info("aqi_ingestion.pune_legacy_stations_retired", count=retired)
    return retired


async def _adopt_discovered_station(session, spec, matched_location: dict):
    from app.models.monitoring import MonitoringStation

    location_id = matched_location.get("id")
    if location_id is None:
        return None

    result = await session.execute(
        select(MonitoringStation).where(
            MonitoringStation.openaq_location_id == location_id,
            MonitoringStation.is_deleted.is_(False),
        )
    )
    owner = result.scalar_one_or_none()
    if owner is None or owner.station_code != _station_code_for_openaq_location(
        location_id
    ):
        return None

    owner.station_code = spec.station_code
    owner.name = spec.display_name
    owner.city = spec.city
    adopted = await _ensure_pune_station_row(
        session, spec, matched_location, existing_station=owner
    )
    if adopted is None:
        return None
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        return None

    logger.info(
        "aqi_ingestion.pune_station_adopted_from_discovery",
        station_code=spec.station_code,
        openaq_location_id=location_id,
    )
    return adopted


async def _ensure_pune_station_row(
    session, spec, matched_location: dict, existing_station=None
):
    from geoalchemy2.elements import WKTElement

    from app.models.monitoring import MonitoringStation
    from app.services import civic_ward_assignment

    coords = matched_location.get("coordinates") or {}
    lat, lon = coords.get("latitude"), coords.get("longitude")
    location_id = matched_location.get("id")
    if lat is None or lon is None or location_id is None:
        return None

    station = existing_station
    owner_name = (
        (matched_location.get("owner") or {}).get("name")
        or (matched_location.get("provider") or {}).get("name")
        or spec.display_provider
    )
    openaq_name = (matched_location.get("name") or spec.display_name).strip()

    if station is None:
        ward_id = None
        needs_ward_lookup = True
    elif hasattr(station, "ward_id"):
        ward_id = station.ward_id
        needs_ward_lookup = ward_id is None
    else:
        ward_id = None
        needs_ward_lookup = False

    if needs_ward_lookup:
        ward_result = await civic_ward_assignment.assign_ward(
            session, city=spec.city, latitude=float(lat), longitude=float(lon)
        )
        ward_id = ward_result.ward_id

    if station is None:
        geom = WKTElement(f"POINT({lon} {lat})", srid=4326)
        station = MonitoringStation(
            id=uuid.uuid4(),
            name=spec.display_name,
            station_code=spec.station_code,
            city=spec.city,
            state=spec.state,
            country=spec.country,
            ward_id=ward_id,
            operator=f"{owner_name} (via OpenAQ)",
            latitude=float(lat),
            longitude=float(lon),
            geometry=geom,
            is_active=True,
            station_type="OpenAQ",
            data_source_url=f"https://explore.openaq.org/locations/{location_id}",
            openaq_location_id=location_id,
        )
        session.add(station)
    else:
        station.latitude = float(lat)
        station.longitude = float(lon)
        station.geometry = WKTElement(f"POINT({lon} {lat})", srid=4326)
        station.openaq_location_id = location_id
        station.operator = f"{owner_name} (via OpenAQ)"
        station.data_source_url = f"https://explore.openaq.org/locations/{location_id}"
        station.station_type = "OpenAQ"
        station.country = spec.country
        station.state = spec.state
        station.is_active = True
        if hasattr(station, "ward_id") and station.ward_id is None:
            station.ward_id = ward_id

    logger.info(
        "aqi_ingestion.pune_station_resolved",
        station_code=spec.station_code,
        openaq_location_id=location_id,
        openaq_name=openaq_name,
    )
    return station


async def _acquire_pune_live_lock() -> bool:
    """Best-effort Redis lock so an overlapping/slow-running task
    invocation can't race the next scheduled tick into double-ingesting.
    Returns True if the lock was acquired (caller must release it),
    False if another run currently holds it (caller should skip this
    run entirely rather than partially ingest).
    """
    try:
        client = await get_redis()
        acquired = await client.set(
            PUNE_LIVE_LOCK_KEY, "1", nx=True, ex=PUNE_LIVE_LOCK_TTL
        )
        return bool(acquired)
    except Exception as e:
        logger.warning("aqi_ingestion.pune_live_lock_error", error=str(e))
        return True


async def _release_pune_live_lock() -> None:
    try:
        client = await get_redis()
        await client.delete(PUNE_LIVE_LOCK_KEY)
    except Exception as e:
        logger.warning("aqi_ingestion.pune_live_unlock_error", error=str(e))


def fetch_live_aqi_pune_stations():
    return asyncio.run(_fetch_pune_live_stations_async())


async def _fetch_pune_live_stations_async() -> dict:
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    summary: dict[str, str] = {}

    if not openaq.is_configured():
        logger.info("aqi_ingestion.pune_live_skipped", reason="openaq_unconfigured")
        return {
            spec.station_code: "openaq_not_configured"
            for spec in pune_stations.REQUIRED_STATIONS
        }

    got_lock = await _acquire_pune_live_lock()
    if not got_lock:
        logger.info("aqi_ingestion.pune_live_skipped", reason="already_running")
        return {"_skipped": "already_running"}

    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    AsyncSession = async_sessionmaker(engine, expire_on_commit=False)

    candidate_cache: dict = {}

    try:
        async with AsyncSession() as session:
            await _retire_legacy_pune_live_stations(session)
            await session.commit()
            for spec in pune_stations.REQUIRED_STATIONS:
                try:
                    status = await _ingest_one_pune_station(
                        session, spec, candidate_cache
                    )
                    await session.commit()
                except Exception as e:
                    await session.rollback()
                    logger.error(
                        "aqi_ingestion.pune_station_error",
                        station_code=spec.station_code,
                        error=str(e),
                    )
                    status = "error"
                summary[spec.station_code] = status
    finally:
        await engine.dispose()
        await _release_pune_live_lock()

    logger.info("aqi_ingestion.pune_live_complete", **summary)
    return summary


async def _try_reresolve_pune_station(session, spec, station):
    """Attempt to move a station whose currently cached OpenAQ location
    has been failing to produce a current observation for longer than
    `settings.PUNE_LIVE_RERESOLUTION_STALE_HOURS` to a DIFFERENT,
    currently-reporting OpenAQ location for the same physical station.

    This is the fix for the actual root cause of stations getting stuck
    on dead data: `_ingest_one_pune_station` previously resolved a
    station's OpenAQ location exactly ONCE (caching it forever on
    `station.openaq_location_id`) and never reconsidered that choice, so
    a station whose matched OpenAQ location later went
    inactive/decommissioned would poll that same dead location forever,
    correctly (per the freshness policy) but permanently rejecting every
    reading as `no_current_observation` — with no path back to a working
    location. This never fires for a station's first-ever resolution
    (only once `openaq_location_stale_since` has been set and the
    cooldown has elapsed — see the caller) and never selects a candidate
    by proximity alone: it reuses the exact same conservative
    `pune_stations.match_station` matching as initial resolution, just
    with the known-stuck location excluded from the candidate pool.

    Returns `(station, outcome)`. `outcome` is None if the caller should
    proceed to fetch a reading as normal (using the possibly-updated
    `station.openaq_location_id`); otherwise it's a terminal outcome
    string the caller should return immediately.
    """
    stuck_location_id = station.openaq_location_id

    candidates = await _search_pune_candidates(spec)
    rematch = None
    if candidates:
        rematch = pune_stations.match_station(
            candidates, spec, exclude_location_ids={stuck_location_id}
        )

    if rematch is None or rematch.get("id") == stuck_location_id:
        station.openaq_location_stale_since = datetime.now(UTC)
        return station, None

    logger.info(
        "aqi_ingestion.pune_station_reresolved",
        station_code=spec.station_code,
        old_openaq_location_id=stuck_location_id,
        new_openaq_location_id=rematch.get("id"),
    )
    updated = await _ensure_pune_station_row(
        session, spec, rematch, existing_station=station
    )
    if updated is None:
        return station, "unresolved_invalid_location_data"

    updated.openaq_location_stale_since = None
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        logger.error(
            "aqi_ingestion.pune_station_reresolution_conflict",
            station_code=spec.station_code,
            openaq_location_id=rematch.get("id"),
        )
        return updated, "unresolved_location_id_conflict"

    return updated, None


async def _ingest_one_pune_station(
    session, spec, candidate_cache: dict | None = None
) -> str:
    from app.models.monitoring import AQIReading, MonitoringStation

    station = await _get_pune_station_by_code(session, spec.station_code)
    had_station_row = station is not None

    if station is None or station.openaq_location_id is None:
        candidates = await _search_pune_candidates(spec, candidate_cache)
        if not candidates:
            return "unresolved_no_openaq_candidates"

        matched = pune_stations.match_station(candidates, spec)
        if matched is None:
            return "unresolved_no_confident_match"

        station = await _ensure_pune_station_row(
            session, spec, matched, existing_station=station
        )
        if station is None:
            return "unresolved_invalid_location_data"
        try:
            await session.flush()
        except IntegrityError:
            await session.rollback()
            station = (
                None
                if had_station_row
                else await _adopt_discovered_station(session, spec, matched)
            )
            if station is None:
                logger.error(
                    "aqi_ingestion.pune_station_resolution_conflict",
                    station_code=spec.station_code,
                    openaq_location_id=matched.get("id"),
                )
                return "unresolved_location_id_conflict"

    stale_since = getattr(station, "openaq_location_stale_since", None)
    if stale_since is not None:
        if stale_since.tzinfo is None:
            stale_since = stale_since.replace(tzinfo=UTC)
        cooldown = timedelta(hours=settings.PUNE_LIVE_RERESOLUTION_STALE_HOURS)
        if datetime.now(UTC) - stale_since >= cooldown:
            station, reresolution_outcome = await _try_reresolve_pune_station(
                session, spec, station
            )
            if reresolution_outcome is not None:
                return reresolution_outcome

    live = await openaq.fetch_location_reading(station.openaq_location_id, station.name)
    if live is None or all(
        v is None for v in (live.pm25, live.pm10, live.no2, live.so2, live.co, live.o3)
    ):
        if getattr(station, "openaq_location_stale_since", None) is None:
            station.openaq_location_stale_since = datetime.now(UTC)
        return "no_current_observation"

    if getattr(station, "openaq_location_stale_since", None) is not None:
        station.openaq_location_stale_since = None

    latest = await session.execute(
        select(AQIReading.timestamp)
        .where(
            AQIReading.station_id == station.id,
            AQIReading.is_deleted.is_(False),
            AQIReading.quality_flag != "synthetic",
        )
        .order_by(AQIReading.timestamp.desc())
        .limit(1)
    )
    latest_ts = latest.scalar_one_or_none()

    is_new_observation = latest_ts is None or live.observed_at > latest_ts

    live_aqi = calculate_overall_aqi(
        pm25=live.pm25,
        pm10=live.pm10,
        no2=live.no2,
        so2=live.so2,
        co=live.co,
        o3=live.o3,
    )
    if is_new_observation and live_aqi is None:
        is_new_observation = False
        no_valid_aqi = True
    else:
        no_valid_aqi = False

    if is_new_observation:
        reading = AQIReading(
            station_id=station.id,
            pm25=live.pm25,
            pm10=live.pm10,
            no2=live.no2,
            so2=live.so2,
            co=live.co,
            o3=live.o3,
            aqi=live_aqi,
            temperature=live.temperature,
            humidity=live.humidity,
            wind_speed=live.wind_speed,
            wind_direction=live.wind_direction,
            timestamp=live.observed_at,
            latitude=station.latitude,
            longitude=station.longitude,
            quality_flag="stale" if getattr(live, "is_stale", False) else "good",
            raw_data=json.dumps(
                {
                    "source": "openaq",
                    "openaq_location_id": live.openaq_location_id,
                    "openaq_location_name": live.openaq_location_name,
                    "observed_at": live.observed_at.isoformat(),
                    "age_seconds": getattr(live, "age_seconds", 0.0),
                    "freshness": (
                        "stale" if getattr(live, "is_stale", False) else "current"
                    ),
                }
            ),
        )
        session.add(reading)
        try:
            await session.flush()
        except IntegrityError:
            await session.rollback()
            outcome = "duplicate_observation_skipped"
        else:
            outcome = "inserted"
    else:
        outcome = "no_valid_aqi_skipped" if no_valid_aqi else "no_new_observation"

    logger.info(
        "aqi_ingestion.pune_station_observation",
        station_code=spec.station_code,
        openaq_location_id=live.openaq_location_id,
        observed_at=live.observed_at.isoformat(),
        age_seconds=round(getattr(live, "age_seconds", 0.0), 1),
        freshness="stale" if getattr(live, "is_stale", False) else "current",
        quality_flag="stale" if getattr(live, "is_stale", False) else "good",
        outcome=outcome,
    )

    await session.execute(
        update(MonitoringStation)
        .where(MonitoringStation.id == station.id)
        .values(last_data_at=live.observed_at)
    )
    return outcome


def _station_code_for_openaq_location(location_id: int) -> str:
    """Deterministic station_code assigned to a *newly created* discovered
    OpenAQ location. Only ever used at creation time — lookups for an
    existing row must go through `openaq_location_id`
    (see `_ensure_discovered_station`), never reconstruct this code and
    search for it, or a curated PUNE_LIVE_* row (which owns the same
    openaq_location_id under a different station_code) gets a duplicate
    row attempted for it."""
    return f"OPENAQ_IN_{location_id}"


def _city_for_location(location) -> str | None:
    locality = (location.city or "").strip()
    if locality:
        return locality
    name = (location.name or "").strip()
    if name:
        return name
    return f"OpenAQ {location.openaq_location_id}"


_CURATED_OPENAQ_STATION_CODES = frozenset(
    spec.station_code for spec in pune_stations.REQUIRED_STATIONS
)

_MAX_STATION_NAME_LENGTH = 255
_MAX_CITY_LENGTH = 100
_MAX_STATE_LENGTH = 100


def _normalize_discovered_location(location) -> dict | None:
    """Validate and normalize one OpenAQ-discovered location into the
    shape a MonitoringStation row needs. Returns None (never raises) for
    a location that can't be turned into a valid row — id/coordinates
    missing or out of range — so the caller skips just that one location
    instead of aborting the page. Never fabricates a value: a field that
    cannot be verified (state) is derived from coordinates when possible, else stays None.
    """
    try:
        location_id = int(location.openaq_location_id)
    except (TypeError, ValueError):
        return None
    if location_id <= 0:
        return None

    try:
        lat = float(location.latitude)
        lon = float(location.longitude)
    except (TypeError, ValueError):
        return None
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return None

    name = (location.name or f"OpenAQ Station {location_id}").strip()
    if not name:
        name = f"OpenAQ Station {location_id}"
    name = name[:_MAX_STATION_NAME_LENGTH]

    city = (_city_for_location(location) or f"OpenAQ {location_id}").strip()
    city = city[:_MAX_CITY_LENGTH] or f"OpenAQ {location_id}"

    state = location.state
    state = state.strip()[:_MAX_STATE_LENGTH] if isinstance(state, str) else None
    state = state or None
    if state is None:
        from app.services.india_state_lookup import lookup_state

        state = lookup_state(lat, lon)

    return {
        "openaq_location_id": location_id,
        "name": name,
        "city": city,
        "state": state,
        "latitude": lat,
        "longitude": lon,
    }


async def _ensure_discovered_station(session, location) -> tuple[object | None, str]:
    """Idempotently upsert a MonitoringStation row for one India-wide
    OpenAQ-discovered location.

    `openaq_location_id` is the canonical identity used to find an
    existing row — never a reconstructed `station_code` — because the six
    curated PUNE_LIVE_* rows already own their OpenAQ location ids, and
    the exact same ids come back from the India-wide `iso=IN` sweep.
    Looking an existing row up by `OPENAQ_IN_{id}` (a code those curated
    rows never have) used to make discovery attempt a second INSERT for
    an id already covered by the DB's unique constraint on
    `openaq_location_id`, raising an IntegrityError that (without the
    caller's per-location savepoint) aborted every other station on that
    page along with it.

    Returns (station_id, outcome): outcome is "invalid" (station_id is
    None — the location failed validation), "curated_preserved" (an
    existing curated Pune row was reused untouched), "updated" (an
    existing generic discovery row's metadata was refreshed), or
    "created". Raises only for a genuine database error, so the caller's
    per-location SAVEPOINT can isolate and skip it.
    """
    from geoalchemy2.elements import WKTElement

    from app.models.monitoring import MonitoringStation

    normalized = _normalize_discovered_location(location)
    if normalized is None:
        return None, "invalid"

    result = await session.execute(
        select(MonitoringStation.id, MonitoringStation.station_code).where(
            MonitoringStation.openaq_location_id == normalized["openaq_location_id"]
        )
    )
    row = result.one_or_none()

    if row is not None:
        station_id, station_code = row
        if station_code in _CURATED_OPENAQ_STATION_CODES:
            return station_id, "curated_preserved"
        if station_code in pune_stations.RETIRED_STATION_CODES:
            return station_id, "retired_preserved"

        geom = WKTElement(
            f"POINT({normalized['longitude']} {normalized['latitude']})", srid=4326
        )
        await session.execute(
            update(MonitoringStation)
            .where(MonitoringStation.id == station_id)
            .values(
                name=normalized["name"],
                city=normalized["city"],
                state=normalized["state"],
                country="India",
                latitude=normalized["latitude"],
                longitude=normalized["longitude"],
                geometry=geom,
                data_source_url=(
                    "https://explore.openaq.org/locations/"
                    f"{normalized['openaq_location_id']}"
                ),
                openaq_location_id=normalized["openaq_location_id"],
                is_active=True,
            )
        )
        return station_id, "updated"

    code = _station_code_for_openaq_location(normalized["openaq_location_id"])
    geom = WKTElement(
        f"POINT({normalized['longitude']} {normalized['latitude']})", srid=4326
    )
    station = MonitoringStation(
        id=uuid.uuid4(),
        name=normalized["name"],
        station_code=code,
        city=normalized["city"],
        ward_id=None,
        operator="OpenAQ (CPCB / state boards)",
        country="India",
        state=normalized["state"],
        latitude=normalized["latitude"],
        longitude=normalized["longitude"],
        geometry=geom,
        is_active=True,
        station_type="OpenAQ",
        openaq_location_id=normalized["openaq_location_id"],
        data_source_url=(
            "https://explore.openaq.org/locations/"
            f"{normalized['openaq_location_id']}"
        ),
    )
    session.add(station)
    await session.flush()
    return station.id, "created"


def discover_and_ingest_india_locations():
    return asyncio.run(_discover_india_locations_async())


_INDIA_DISCOVERY_PAGE_RETRY_ATTEMPTS = 2
_INDIA_DISCOVERY_PAGE_RETRY_DELAY_SECONDS = 2.0


async def _discover_india_locations_async(
    max_pages: int | None = None,
    page_size: int | None = None,
) -> dict:
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    summary = {
        "configured": openaq.is_configured(),
        "pages_processed": 0,
        "locations_discovered": 0,
        "stations_created": 0,
        "stations_updated": 0,
        "stations_existing": 0,
        "stations_skipped": 0,
        "errors": 0,
        "complete": False,
        "capped": False,
    }

    if not openaq.is_configured():
        logger.info(
            "aqi_ingestion.india_discovery_skipped", reason="openaq_unconfigured"
        )
        return summary

    max_pages = max_pages or settings.OPENAQ_INDIA_DISCOVERY_MAX_PAGES
    page_size = page_size or settings.OPENAQ_INDIA_DISCOVERY_PAGE_SIZE
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    AsyncSession = async_sessionmaker(engine, expire_on_commit=False)

    logger.info("india_discovery.start", max_pages=max_pages, page_size=page_size)

    sample_cities: set[str] = set()
    sample_states: set[str] = set()
    reached_max_pages = True

    try:
        async with AsyncSession() as session:
            for page in range(1, max_pages + 1):
                page_result = None
                for attempt in range(_INDIA_DISCOVERY_PAGE_RETRY_ATTEMPTS + 1):
                    page_result = await openaq.fetch_country_locations(
                        page=page, limit=page_size
                    )
                    if page_result is not None:
                        break
                    if attempt < _INDIA_DISCOVERY_PAGE_RETRY_ATTEMPTS:
                        logger.warning(
                            "india_discovery.page_retry",
                            page=page,
                            attempt=attempt + 1,
                        )
                        await asyncio.sleep(_INDIA_DISCOVERY_PAGE_RETRY_DELAY_SECONDS)

                summary["pages_processed"] += 1

                if page_result is None:
                    summary["errors"] += 1
                    reached_max_pages = False
                    logger.error(
                        "india_discovery.error", page=page, reason="fetch_failed"
                    )
                    break

                summary["locations_discovered"] += page_result.raw_count

                page_created = 0
                page_updated = 0
                page_existing = 0
                page_skipped = page_result.invalid_count
                seen_in_page: set[int] = set()

                for location in page_result.locations:
                    if location.openaq_location_id in seen_in_page:
                        page_skipped += 1
                        summary["stations_skipped"] += 1
                        continue
                    seen_in_page.add(location.openaq_location_id)

                    try:
                        async with session.begin_nested():
                            _station_id, outcome = await _ensure_discovered_station(
                                session, location
                            )
                    except Exception as exc:
                        page_skipped += 1
                        summary["stations_skipped"] += 1
                        logger.warning(
                            "india_discovery.location_skipped",
                            page=page,
                            openaq_location_id=location.openaq_location_id,
                            error=str(exc),
                        )
                        continue

                    if outcome == "invalid":
                        page_skipped += 1
                        summary["stations_skipped"] += 1
                        continue
                    if outcome == "created":
                        page_created += 1
                        summary["stations_created"] += 1
                    elif outcome == "updated":
                        page_updated += 1
                        summary["stations_updated"] += 1
                    else:
                        page_existing += 1
                        summary["stations_existing"] += 1

                    if location.city:
                        sample_cities.add(location.city)
                    if location.state:
                        sample_states.add(location.state)

                await session.commit()

                logger.info(
                    "india_discovery.page",
                    page=page,
                    raw_count=page_result.raw_count,
                    valid_count=len(page_result.locations),
                    invalid_count=page_result.invalid_count,
                    created_count=page_created,
                    updated_count=page_updated,
                    existing_count=page_existing,
                    skipped_count=page_skipped,
                    meta_found=page_result.meta_found,
                )

                if page_result.meta_found is not None:
                    if page * page_result.page_size >= page_result.meta_found:
                        summary["complete"] = True
                        reached_max_pages = False
                        break
                elif page_result.raw_count < page_result.page_size:
                    summary["complete"] = True
                    reached_max_pages = False
                    break

            summary["capped"] = reached_max_pages and not summary["complete"]
    except Exception as exc:
        summary["errors"] += 1
        logger.error("india_discovery.error", error=str(exc))
        raise
    finally:
        await engine.dispose()

    logger.info(
        "india_discovery.complete",
        pages_processed=summary["pages_processed"],
        locations_discovered=summary["locations_discovered"],
        stations_created=summary["stations_created"],
        stations_updated=summary["stations_updated"],
        stations_existing=summary["stations_existing"],
        stations_skipped=summary["stations_skipped"],
        errors=summary["errors"],
        complete=summary["complete"],
        capped=summary["capped"],
        discovered_station_count=summary["stations_created"]
        + summary["stations_updated"]
        + summary["stations_existing"],
        sample_cities=sorted(sample_cities)[:10],
        sample_states=sorted(sample_states)[:10],
    )
    return summary


INDIA_AQI_CURSOR_KEY = "openaq:india:ingestion:cursor"


def _india_openaq_station_conditions():
    """Shared eligibility filter for India OpenAQ ingestion — used both to
    select the next batch and to compute batch-completion progress
    (`_get_india_ingestion_progress`), so "how many stations are there"
    and "which stations get selected" can never silently drift apart."""
    from app.models.monitoring import MonitoringStation

    return (
        MonitoringStation.country == "India",
        MonitoringStation.station_type == "OpenAQ",
        MonitoringStation.openaq_location_id.isnot(None),
        MonitoringStation.is_active.is_(True),
        MonitoringStation.is_deleted.is_(False),
    )


async def _get_india_ingestion_progress(session, cursor: str | None) -> dict:
    """Cross-batch progress for the `india_batch_complete` log — how many
    of the eligible India OpenAQ stations have been passed by the cursor
    so far, out of the total. Purely a read against the same eligibility
    filter used for selection; never mutates the cursor itself."""
    from app.models.monitoring import MonitoringStation

    conditions = _india_openaq_station_conditions()

    total = (
        await session.execute(
            select(func.count()).select_from(MonitoringStation).where(*conditions)
        )
    ).scalar_one()

    if cursor:
        processed_total = (
            await session.execute(
                select(func.count())
                .select_from(MonitoringStation)
                .where(*conditions, MonitoringStation.station_code <= cursor)
            )
        ).scalar_one()
    else:
        processed_total = 0

    return {
        "total_stations": total,
        "processed_total": processed_total,
        "remaining_count": max(0, total - processed_total),
    }


async def _get_india_station_batch(session, batch_size: int):
    from app.models.monitoring import MonitoringStation

    redis = await get_redis()
    cursor = await redis.get(INDIA_AQI_CURSOR_KEY)

    base_conditions = _india_openaq_station_conditions()

    query = select(MonitoringStation).where(*base_conditions)
    if cursor:
        query = query.where(MonitoringStation.station_code > cursor)
    query = query.order_by(MonitoringStation.station_code).limit(batch_size)
    result = await session.execute(query)
    stations = list(result.scalars().all())

    if not stations and cursor:
        await redis.delete(INDIA_AQI_CURSOR_KEY)
        query = (
            select(MonitoringStation)
            .where(*base_conditions)
            .order_by(MonitoringStation.station_code)
            .limit(batch_size)
        )
        result = await session.execute(query)
        stations = list(result.scalars().all())

    return stations


async def _ingest_india_station_batch_async(batch_size: int | None = None) -> dict:
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.models.monitoring import AQIReading, MonitoringStation

    if not openaq.is_configured():
        return {"configured": False, "stations_selected": 0, "readings_ingested": 0}

    batch_size = batch_size or settings.OPENAQ_INDIA_INGEST_BATCH_SIZE
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    AsyncSession = async_sessionmaker(engine, expire_on_commit=False)
    summary = {
        "configured": True,
        "stations_selected": 0,
        "readings_ingested": 0,
        "no_current_observation": 0,
        "no_new_observation": 0,
        "duplicate_observation_skipped": 0,
        "stale_count": 0,
        "errors": 0,
    }

    logger.info("india_ingestion.start", batch_size=batch_size)

    try:
        async with AsyncSession() as session:
            stations = await _get_india_station_batch(session, batch_size)
            summary["stations_selected"] = len(stations)
            redis = await get_redis()

            logger.info(
                "india_ingestion.batch",
                stations_selected=len(stations),
                sample_station_codes=[s.station_code for s in stations][:10],
            )

            for station in stations:
                try:
                    live = await openaq.fetch_location_reading(
                        station.openaq_location_id, station.name
                    )
                    if live is None or all(
                        v is None
                        for v in (
                            live.pm25,
                            live.pm10,
                            live.no2,
                            live.so2,
                            live.co,
                            live.o3,
                        )
                    ):
                        summary["no_current_observation"] += 1
                        await session.commit()
                        await redis.set(INDIA_AQI_CURSOR_KEY, station.station_code)
                        continue

                    latest_result = await session.execute(
                        select(AQIReading.timestamp)
                        .where(
                            AQIReading.station_id == station.id,
                            AQIReading.is_deleted.is_(False),
                            AQIReading.quality_flag != "synthetic",
                        )
                        .order_by(AQIReading.timestamp.desc())
                        .limit(1)
                    )
                    latest_ts = latest_result.scalar_one_or_none()
                    is_new_observation = (
                        latest_ts is None or live.observed_at > latest_ts
                    )
                    outcome = "no_new_observation"

                    live_aqi = calculate_overall_aqi(
                        pm25=live.pm25,
                        pm10=live.pm10,
                        no2=live.no2,
                        so2=live.so2,
                        co=live.co,
                        o3=live.o3,
                    )
                    if is_new_observation and live_aqi is None:
                        is_new_observation = False
                        outcome = "no_valid_aqi_skipped"

                    if is_new_observation:
                        session.add(
                            AQIReading(
                                station_id=station.id,
                                pm25=live.pm25,
                                pm10=live.pm10,
                                no2=live.no2,
                                so2=live.so2,
                                co=live.co,
                                o3=live.o3,
                                aqi=live_aqi,
                                temperature=live.temperature,
                                humidity=live.humidity,
                                wind_speed=live.wind_speed,
                                wind_direction=live.wind_direction,
                                timestamp=live.observed_at,
                                latitude=station.latitude,
                                longitude=station.longitude,
                                quality_flag=(
                                    "stale"
                                    if getattr(live, "is_stale", False)
                                    else "good"
                                ),
                                raw_data=json.dumps(
                                    {
                                        "source": "openaq",
                                        "openaq_location_id": live.openaq_location_id,
                                        "openaq_location_name": live.openaq_location_name,
                                        "observed_at": live.observed_at.isoformat(),
                                        "age_seconds": live.age_seconds,
                                        "freshness": (
                                            "stale" if live.is_stale else "current"
                                        ),
                                    }
                                ),
                            )
                        )
                        try:
                            await session.flush()
                        except IntegrityError:
                            await session.rollback()
                            outcome = "duplicate_observation_skipped"
                            summary["duplicate_observation_skipped"] += 1
                        else:
                            outcome = "inserted"
                            summary["readings_ingested"] += 1
                            if getattr(live, "is_stale", False):
                                summary["stale_count"] += 1
                    else:
                        summary["no_new_observation"] += 1

                    logger.info(
                        "aqi_ingestion.india_station_observation",
                        station_code=station.station_code,
                        openaq_location_id=live.openaq_location_id,
                        observed_at=live.observed_at.isoformat(),
                        age_seconds=round(getattr(live, "age_seconds", 0.0), 1),
                        freshness=(
                            "stale" if getattr(live, "is_stale", False) else "current"
                        ),
                        latest_stored_at=(
                            latest_ts.isoformat() if latest_ts is not None else None
                        ),
                        outcome=outcome,
                    )

                    await session.execute(
                        update(MonitoringStation)
                        .where(MonitoringStation.id == station.id)
                        .values(last_data_at=live.observed_at)
                    )
                    await session.commit()
                    await redis.set(INDIA_AQI_CURSOR_KEY, station.station_code)
                except Exception as exc:
                    await session.rollback()
                    summary["errors"] += 1
                    logger.error(
                        "aqi_ingestion.india_station_error",
                        station_code=station.station_code,
                        error=str(exc),
                    )
                    await redis.set(INDIA_AQI_CURSOR_KEY, station.station_code)

            cursor_after = await redis.get(INDIA_AQI_CURSOR_KEY)
            try:
                progress = await _get_india_ingestion_progress(session, cursor_after)
            except Exception as exc:
                logger.warning("india_ingestion.progress_query_failed", error=str(exc))
                progress = {
                    "total_stations": None,
                    "processed_total": None,
                    "remaining_count": None,
                }
            summary.update(progress)
            summary["cursor"] = cursor_after

            logger.info(
                "india_batch_complete",
                batch_size=batch_size,
                inserted_count=summary["readings_ingested"],
                no_new_count=summary["no_new_observation"],
                unavailable_count=summary["no_current_observation"],
                stale_count=summary["stale_count"],
                error_count=summary["errors"],
                duplicate_observation_skipped=summary["duplicate_observation_skipped"],
                processed_total=progress["processed_total"],
                remaining_count=progress["remaining_count"],
                total_stations=progress["total_stations"],
                cursor=cursor_after,
            )

    finally:
        await engine.dispose()

    logger.info("india_ingestion.complete", **summary)
    return summary


def ingest_india_latest_measurements():
    return asyncio.run(_ingest_india_station_batch_async())


def fetch_weather_data():
    """Fetch meteorological data from Open-Meteo for all cities."""
    asyncio.run(_fetch_weather_async())


async def _fetch_weather_async():
    """Fetch Open-Meteo hourly forecasts and persist them to
    weather_measurements. Before Week 3 this fetched-and-discarded — the
    table existed with no writer (the weather-history blocker for ML
    training). Upserts on (city, observed_at, source) so re-runs refresh
    forecast rows idempotently."""
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.services.weather_persistence import fetch_and_persist_weather

    city_coords = {
        "Pune": (18.5204, 73.8567),
        "Mumbai": (19.0760, 72.8777),
    }
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    AsyncSession = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            async with AsyncSession() as session:
                for city, (lat, lon) in city_coords.items():
                    try:
                        await fetch_and_persist_weather(
                            session,
                            client,
                            base_url=settings.OPEN_METEO_BASE_URL,
                            city=city,
                            latitude=lat,
                            longitude=lon,
                        )
                    except Exception as e:
                        await session.rollback()
                        logger.error("weather_fetch.error", city=city, error=str(e))
    finally:
        await engine.dispose()
