import logging
import os
import time
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, desc, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.core.clock import utcnow
from app.models.models import (
    Account,
    ActionItem,
    ActionItemStatus,
    ActionItemType,
    AdminUser,
    Client,
    License,
    Release,
    ValidationLog,
)
from app.services import license_service

logger = logging.getLogger("license-api.dashboard")

router = APIRouter()


# ---------------------------------------------------------------------------
# 1. System Status (Real Health Check)
# ---------------------------------------------------------------------------
@router.get("/system-status")
async def get_system_status(
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin)
):
    # Test DB
    db_status = "healthy"
    db_latency_ms = 0.0
    try:
        t0 = time.perf_counter()
        await db.execute(text("SELECT 1"))
        db_latency_ms = round((time.perf_counter() - t0) * 1000, 2)
    except SQLAlchemyError as e:
        # Narrowed from a blind ``Exception``: the only statement in the block is
        # a DB round-trip, so a driver/connection failure is exactly what this
        # probe reports. Anything else should surface as a 500 instead of being
        # mislabelled a database problem.
        db_status = f"unhealthy ({e!s})"

    # Last backup check
    last_backup_time = None
    backup_dir = "backups"
    if os.path.isdir(backup_dir):
        files = [os.path.join(backup_dir, f) for f in os.listdir(backup_dir)]
        if files:
            latest_file = max(files, key=os.path.getmtime)
            mtime = os.path.getmtime(latest_file)
            last_backup_time = datetime.fromtimestamp(mtime, tz=UTC).isoformat().replace("+00:00", "Z")

    return {
        "api": {
            "status": "online",
            "version": "v1.0.0",
            "framework": "FastAPI 0.115 / Uvicorn",
        },
        "database": {
            "status": db_status,
            "engine": "PostgreSQL 17 Alpine",
            "latency_ms": db_latency_ms,
        },
        "last_backup": last_backup_time or "Automated 03:00 UTC",
        "kill_switch": await license_service.get_kill_switch(db),
        "server_time_utc": utcnow().isoformat() + "Z"
    }


# ---------------------------------------------------------------------------
# 2. Panel "Perlu Tindakan" (Action Needed)
# ---------------------------------------------------------------------------
@router.get("/action-needed")
async def get_action_needed(
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin)
):
    """Panel "Perlu Tindakan".

    This used to recompute everything from rolling windows on every request, so
    most categories expired on their own after 24 hours -- and "renew this
    licence" vanished the moment it was renewed, leaving no trace that it had
    ever been flagged.

    Conditions are now materialised into ``action_items`` with an explicit
    lifecycle. This endpoint keeps its old response shape as an adapter so the
    dashboard keeps working, but the authoritative data (status, when handled,
    by whom) comes from the stored rows.
    """
    from app.services import action_detector, action_items

    sync_result = await action_items.sync(db, await action_detector.detect(db))
    if any(sync_result.values()):
        logger.info("action-needed sync: %s", sync_result)

    items = list(
        (
            await db.scalars(
                select(ActionItem)
                .where(ActionItem.status != ActionItemStatus.RESOLVED)
                .order_by(ActionItem.last_seen_at.desc(), ActionItem.id.desc())
            )
        ).all()
    )
    cutoff = utcnow() - timedelta(days=action_items.RESOLVED_VISIBLE_DAYS)
    resolved = list(
        (
            await db.scalars(
                select(ActionItem)
                .where(
                    ActionItem.status == ActionItemStatus.RESOLVED,
                    ActionItem.resolved_at.is_not(None),
                    ActionItem.resolved_at >= cutoff,
                )
                .order_by(ActionItem.resolved_at.desc())
            )
        ).all()
    )

    by_type: dict[str, list[dict]] = {}
    for item in items:
        by_type.setdefault(item.item_type, []).append(action_items.to_payload(item))

    return {
        "total_actions": len(items),
        "open_count": sum(1 for i in items if i.status == ActionItemStatus.OPEN),
        "acknowledged_count": sum(1 for i in items if i.status == ActionItemStatus.ACKNOWLEDGED),
        "resolved_count": len(resolved),
        "expiring_licenses": by_type.get(ActionItemType.LICENSE_EXPIRING, []),
        "expired_licenses": by_type.get(ActionItemType.LICENSE_EXPIRED, []),
        "anomalies": by_type.get(ActionItemType.MULTI_IP, []),
        "outdated_ea": by_type.get(ActionItemType.EA_OUTDATED, []),
        "unregistered_accounts": by_type.get(ActionItemType.UNREGISTERED_ACCOUNT, []),
        "open": [
            action_items.to_payload(i) for i in items if i.status == ActionItemStatus.OPEN
        ],
        "acknowledged": [
            action_items.to_payload(i) for i in items if i.status == ActionItemStatus.ACKNOWLEDGED
        ],
        "resolved_recently": [action_items.to_payload(i) for i in resolved],
    }


# ---------------------------------------------------------------------------
# 3. Empat Stat Utama (Dashboard Stats)
# ---------------------------------------------------------------------------
@router.get("/stats")
async def get_stats(
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin)
):
    now = utcnow()
    # Naive on purpose -- ``utcnow()`` is naive UTC because the timestamp columns
    # are ``timestamp without time zone`` and asyncpg rejects aware values, so
    # the DTZ001 warning does not apply here (see app/core/clock.py).
    start_of_today = datetime(now.year, now.month, now.day)  # noqa: DTZ001
    in_7_days = now + timedelta(days=7)

    # 1. Active Licenses
    active_lic_res = await db.execute(
        select(func.count(License.id)).where(
            License.status == "active",
            License.expires_at > now
        )
    )
    active_licenses = active_lic_res.scalar_one()

    # 2. Validations Today (since 00:00 UTC)
    val_today_res = await db.execute(
        select(func.count(ValidationLog.id)).where(ValidationLog.timestamp >= start_of_today)
    )
    validations_today = val_today_res.scalar_one()

    # 3. Rejected Today
    rej_today_res = await db.execute(
        select(func.count(ValidationLog.id)).where(
            ValidationLog.timestamp >= start_of_today,
            ValidationLog.result == "rejected"
        )
    )
    rejected_today = rej_today_res.scalar_one()

    # 4. Expiring in <= 7 days
    exp_7d_res = await db.execute(
        select(func.count(License.id)).where(
            License.status == "active",
            License.expires_at >= now,
            License.expires_at <= in_7_days
        )
    )
    expiring_7d = exp_7d_res.scalar_one()

    # 5. Recent 10 Validations with Client Name Join
    recent_query = (
        select(
            ValidationLog,
            Client.name.label("client_name")
        )
        .outerjoin(
            Account,
            and_(
                ValidationLog.account_number == Account.account_number,
                ValidationLog.broker_server == Account.broker_server
            )
        )
        .outerjoin(Client, Account.client_id == Client.id)
        .order_by(ValidationLog.id.desc())
        .limit(10)
    )
    recent_res = await db.execute(recent_query)
    recent_validations = [
        {
            "id": log.id,
            "account": log.account_number,
            "client_name": client_name,
            "broker_server": log.broker_server,
            "status": log.result,
            "reason": log.rejection_reason,
            "ea_version": log.ea_version,
            "ip": log.client_ip,
            "time": log.timestamp.isoformat() if log.timestamp else None,
        }
        for log, client_name in recent_res.all()
    ]

    # Total clients
    clients_res = await db.execute(select(func.count(Client.id)))
    total_clients = clients_res.scalar_one()

    return {
        "active_licenses": active_licenses,
        "validations_today": validations_today,
        "rejected_today": rejected_today,
        "expiring_7d": expiring_7d,
        "total_clients": total_clients,
        "recent_validations": recent_validations,
        # CamelCase aliases for frontend compatibility
        "activeLicenses": active_licenses,
        "validationsToday": validations_today,
        "rejectedToday": rejected_today,
        "expiring7d": expiring_7d,
        "totalClients": total_clients,
        "recentValidations": recent_validations,
    }


# ---------------------------------------------------------------------------
# 4. Tren Validasi (Validation Trend)
# ---------------------------------------------------------------------------
@router.get("/trend")
async def get_trend(
    time_range: str = Query("24h", alias="range", pattern="^(24h|7d)$"),
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin)
):
    """Bucket validation volume into 24 hourly or 7 daily points.

    This used to select every matching row and filter it in Python, which meant a
    dashboard load transferred the whole validation log for the window into
    memory. The counts are now aggregated by PostgreSQL, and the query can use
    ix_validation_logs_result_timestamp.
    """
    now = utcnow()
    hourly = time_range == "24h"

    if hourly:
        # Anchor to the current hour so the buckets line up with real hours.
        last_bucket = now.replace(minute=0, second=0, microsecond=0)
        first_bucket = last_bucket - timedelta(hours=23)
        bucket_expr = func.date_trunc("hour", ValidationLog.timestamp)
        bucket_count = 24
        step = timedelta(hours=1)
    else:
        last_bucket = now.replace(hour=0, minute=0, second=0, microsecond=0)
        first_bucket = last_bucket - timedelta(days=6)
        bucket_expr = func.date_trunc("day", ValidationLog.timestamp)
        bucket_count = 7
        step = timedelta(days=1)

    rows = await db.execute(
        select(
            bucket_expr.label("bucket"),
            func.count().filter(ValidationLog.result == "active").label("accepted"),
            func.count().label("total"),
        )
        .where(
            ValidationLog.timestamp >= first_bucket,
            ValidationLog.timestamp < last_bucket + step,
        )
        .group_by(bucket_expr)
    )
    counts = {row.bucket: (row.accepted, row.total) for row in rows}

    points = []
    for index in range(bucket_count):
        bucket_start = first_bucket + step * index
        accepted, total = counts.get(bucket_start, (0, 0))
        points.append({
            "label": (
                f"{bucket_start.hour:02d}:00"
                if hourly
                else bucket_start.strftime("%d %b")
            ),
            "timestamp": bucket_start.isoformat(),
            "accepted": accepted,
            "rejected": total - accepted,
            "total": total,
        })

    return {
        "range": time_range,
        "points": points,
    }


# ---------------------------------------------------------------------------
# 5. Ringkasan Rilis (Releases Summary)
# ---------------------------------------------------------------------------
@router.get("/releases-summary")
async def get_releases_summary(
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin)
):
    rel_res = await db.execute(select(Release).order_by(desc(Release.id)))
    releases = rel_res.scalars().all()

    summary_items = []
    for rel in releases:
        # Count active accounts with this version
        ver_count_res = await db.execute(
            select(func.count(func.distinct(ValidationLog.account_number)))
            .where(
                ValidationLog.ea_version == rel.version,
                ValidationLog.result == "active"
            )
        )
        active_count = ver_count_res.scalar_one()

        summary_items.append({
            "id": rel.id,
            "version": rel.version,
            "min_supported": rel.min_supported,
            "sha256_hash": rel.sha256_hash,
            "revoked": rel.revoked,
            "created_at": rel.created_at.isoformat() if rel.created_at else None,
            "active_licenses_count": active_count
        })

    return {
        "total_releases": len(releases),
        "releases": summary_items
    }
