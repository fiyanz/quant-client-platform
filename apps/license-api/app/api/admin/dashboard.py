import os
import time
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, desc, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_db
from app.core.config import settings
from app.models.models import Account, AdminUser, Client, License, Release, ValidationLog
from app.services import license_service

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
    except Exception as e:
        db_status = f"unhealthy ({str(e)})"

    # Last backup check
    last_backup_time = None
    backup_dir = "backups"
    if os.path.isdir(backup_dir):
        files = [os.path.join(backup_dir, f) for f in os.listdir(backup_dir)]
        if files:
            latest_file = max(files, key=os.path.getmtime)
            mtime = os.path.getmtime(latest_file)
            last_backup_time = datetime.utcfromtimestamp(mtime).isoformat() + "Z"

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
        "kill_switch": license_service.get_kill_switch(),
        "server_time_utc": datetime.utcnow().isoformat() + "Z"
    }


# ---------------------------------------------------------------------------
# 2. Panel "Perlu Tindakan" (Action Needed)
# ---------------------------------------------------------------------------
@router.get("/action-needed")
async def get_action_needed(
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin)
):
    now = datetime.utcnow()
    in_7_days = now + timedelta(days=7)
    past_24h = now - timedelta(hours=24)
    past_1h = now - timedelta(hours=1)

    # 1. Licenses expiring in <= 7 days
    exp_stmt = (
        select(
            License,
            Account.account_number,
            Account.broker_server,
            Client.name.label("client_name")
        )
        .join(Account, License.account_id == Account.id)
        .outerjoin(Client, Account.client_id == Client.id)
        .where(
            License.status == "active",
            License.expires_at >= now,
            License.expires_at <= in_7_days
        )
        .order_by(License.expires_at.asc())
    )
    exp_res = await db.execute(exp_stmt)
    expiring_licenses = []
    for lic, acc_num, server, client_name in exp_res.all():
        diff_days = max(0, (lic.expires_at - now).days)
        expiring_licenses.append({
            "id": lic.id,
            "key": lic.key,
            "account_number": acc_num,
            "broker_server": server,
            "client_name": client_name or f"Account #{acc_num}",
            "expires_at": lic.expires_at.isoformat(),
            "days_left": diff_days
        })

    # 2. Anomalies: Multi-IP in 24 hours per account
    multi_ip_stmt = (
        select(
            ValidationLog.account_number,
            func.count(func.distinct(ValidationLog.client_ip)).label("ip_count")
        )
        .where(ValidationLog.timestamp >= past_24h)
        .group_by(ValidationLog.account_number)
        .having(func.count(func.distinct(ValidationLog.client_ip)) > 1)
    )
    multi_ip_res = await db.execute(multi_ip_stmt)
    anomalies = []
    for acc_num, ip_count in multi_ip_res.all():
        # Get client name
        c_stmt = (
            select(Client.name)
            .join(Account, Account.client_id == Client.id)
            .where(Account.account_number == acc_num)
        )
        c_name = (await db.execute(c_stmt)).scalar_one_or_none()

        # Get unique IPs
        ips_res = await db.execute(
            select(ValidationLog.client_ip)
            .where(
                ValidationLog.account_number == acc_num,
                ValidationLog.timestamp >= past_24h
            )
            .distinct()
        )
        unique_ips = [r[0] for r in ips_res.all() if r[0]]

        anomalies.append({
            "type": "multi_ip",
            "account_number": acc_num,
            "client_name": c_name or f"Account #{acc_num}",
            "ip_count": ip_count,
            "unique_ips": unique_ips,
            "message": f"Lisensi akun {acc_num} dipakai dari {ip_count} IP berbeda dalam 24 jam"
        })

    # Spike in rejections in last 1 hour
    spike_stmt = (
        select(func.count(ValidationLog.id))
        .where(
            ValidationLog.timestamp >= past_1h,
            ValidationLog.result == "rejected"
        )
    )
    spike_count = (await db.execute(spike_stmt)).scalar_one()
    if spike_count >= 5:
        anomalies.append({
            "type": "rejection_spike",
            "count": spike_count,
            "message": f"Lonjakan {spike_count} penolakan validasi dalam 1 jam terakhir"
        })

    # 3. EA below min_supported attempting validation
    outdated_stmt = (
        select(
            ValidationLog.account_number,
            ValidationLog.ea_version,
            ValidationLog.broker_server,
            func.count(ValidationLog.id).label("attempts"),
            func.max(ValidationLog.timestamp).label("last_attempt")
        )
        .where(
            ValidationLog.timestamp >= past_24h,
            ValidationLog.rejection_reason == "Versi terlalu lama"
        )
        .group_by(ValidationLog.account_number, ValidationLog.ea_version, ValidationLog.broker_server)
    )
    outdated_res = await db.execute(outdated_stmt)
    outdated_ea = []
    for acc_num, ea_ver, server, count, last_time in outdated_res.all():
        outdated_ea.append({
            "account_number": acc_num,
            "broker_server": server,
            "ea_version": ea_ver,
            "attempts": count,
            "last_attempt": last_time.isoformat() if last_time else None
        })

    # 4. Unregistered accounts repeatedly validating (calon klien atau tanpa izin)
    unreg_stmt = (
        select(
            ValidationLog.account_number,
            ValidationLog.broker_server,
            func.count(ValidationLog.id).label("attempts"),
            func.max(ValidationLog.client_ip).label("last_ip"),
            func.max(ValidationLog.timestamp).label("last_attempt")
        )
        .where(
            ValidationLog.rejection_reason == "Akun tidak terdaftar"
        )
        .group_by(ValidationLog.account_number, ValidationLog.broker_server)
        .having(func.count(ValidationLog.id) >= 2)
    )
    unreg_res = await db.execute(unreg_stmt)
    unregistered_accounts = []
    for acc_num, server, count, last_ip, last_time in unreg_res.all():
        unregistered_accounts.append({
            "account_number": acc_num,
            "broker_server": server,
            "attempts": count,
            "last_ip": last_ip,
            "last_attempt": last_time.isoformat() if last_time else None
        })

    total_actions = (
        len(expiring_licenses)
        + len(anomalies)
        + len(outdated_ea)
        + len(unregistered_accounts)
    )

    return {
        "total_actions": total_actions,
        "expiring_licenses": expiring_licenses,
        "anomalies": anomalies,
        "outdated_ea": outdated_ea,
        "unregistered_accounts": unregistered_accounts,
    }


# ---------------------------------------------------------------------------
# 3. Empat Stat Utama (Dashboard Stats)
# ---------------------------------------------------------------------------
@router.get("/stats")
async def get_stats(
    db: AsyncSession = Depends(get_db),
    current_user: AdminUser = Depends(get_current_admin)
):
    now = datetime.utcnow()
    start_of_today = datetime(now.year, now.month, now.day)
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
    now = datetime.utcnow()
    points = []

    if time_range == "24h":
        # 24 1-hour slots
        start_time = now - timedelta(hours=23)
        # Fetch logs in range
        logs_res = await db.execute(
            select(ValidationLog.timestamp, ValidationLog.result)
            .where(ValidationLog.timestamp >= start_time)
        )
        logs = logs_res.all()

        for i in range(24):
            slot_start = (start_time + timedelta(hours=i)).replace(minute=0, second=0, microsecond=0)
            slot_end = slot_start + timedelta(hours=1)
            hour_str = f"{slot_start.hour:02d}:00"

            accepted_count = sum(1 for t, res in logs if t and slot_start <= t < slot_end and res == "active")
            rejected_count = sum(1 for t, res in logs if t and slot_start <= t < slot_end and res != "active")

            points.append({
                "label": hour_str,
                "timestamp": slot_start.isoformat(),
                "accepted": accepted_count,
                "rejected": rejected_count,
                "total": accepted_count + rejected_count
            })
    else:
        # 7 daily slots
        start_date = (now - timedelta(days=6)).date()
        logs_res = await db.execute(
            select(ValidationLog.timestamp, ValidationLog.result)
            .where(ValidationLog.timestamp >= datetime(start_date.year, start_date.month, start_date.day))
        )
        logs = logs_res.all()

        for i in range(7):
            day_date = start_date + timedelta(days=i)
            day_start = datetime(day_date.year, day_date.month, day_date.day)
            day_end = day_start + timedelta(days=1)
            day_str = day_date.strftime("%d %b")

            accepted_count = sum(1 for t, res in logs if t and day_start <= t < day_end and res == "active")
            rejected_count = sum(1 for t, res in logs if t and day_start <= t < day_end and res != "active")

            points.append({
                "label": day_str,
                "timestamp": day_start.isoformat(),
                "accepted": accepted_count,
                "rejected": rejected_count,
                "total": accepted_count + rejected_count
            })

    return {
        "range": time_range,
        "points": points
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
