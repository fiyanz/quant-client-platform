"""Condition detection feeding the action-item store.

These are the same conditions the dashboard used to compute inline on every
request. The difference is that they now run through
:func:`app.services.action_items.sync`, so results persist with a lifecycle
instead of being re-derived -- and silently expiring -- on every poll.
"""

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.models.models import (
    Account,
    ActionItemSeverity,
    ActionItemType,
    Client,
    License,
    ValidationLog,
)
from app.services.action_items import Detected

EXPIRING_WINDOW_DAYS = 7
EXPIRED_WINDOW_DAYS = 7
# How long a logged anomaly keeps an action item alive. Shared by every detector
# that reads validation_logs (multi-IP, outdated EA, unregistered account): the
# rows themselves never expire, so without a window the condition would stay true
# forever and the item could never auto-resolve.
ANOMALY_WINDOW_HOURS = 24
UNREGISTERED_MIN_ATTEMPTS = 2

# Must match the strings written by app/api/v1/license.py and
# app/services/license_service.check_status. Named here so the coupling is
# visible instead of a bare literal buried in a query.
REASON_EA_OUTDATED = "Versi terlalu lama"
REASON_ACCOUNT_UNKNOWN = "Akun tidak terdaftar"


async def detect(session: AsyncSession) -> list[Detected]:
    """Every condition that currently holds."""
    found: list[Detected] = []
    found.extend(await _detect_expiring(session))
    found.extend(await _detect_expired(session))
    found.extend(await _detect_multi_ip(session))
    found.extend(await _detect_outdated_ea(session))
    found.extend(await _detect_unregistered(session))
    return found


async def _licenses_with_client(session, where):
    return (
        await session.execute(
            select(License, Account.account_number, Client.name.label("client_name"))
            .join(Account, License.account_id == Account.id)
            .outerjoin(Client, Account.client_id == Client.id)
            .where(*where)
        )
    ).all()


async def _detect_expiring(session: AsyncSession) -> list[Detected]:
    now = utcnow()
    until = now + timedelta(days=EXPIRING_WINDOW_DAYS)
    rows = await _licenses_with_client(
        session,
        [
            License.status == "active",
            License.expires_at >= now,
            License.expires_at <= until,
        ],
    )
    out = []
    for lic, account_number, client_name in rows:
        days_left = max(0, (lic.expires_at - now).days)
        out.append(
            Detected(
                item_type=ActionItemType.LICENSE_EXPIRING,
                item_key=f"license:{lic.id}",
                severity=(
                    ActionItemSeverity.CRITICAL
                    if days_left <= 1
                    else ActionItemSeverity.WARNING
                ),
                title=f"Lisensi {client_name or account_number} segera habis",
                detail={
                    "license_id": lic.id,
                    "key": lic.key,
                    "account_number": account_number,
                    "client_name": client_name or f"Account #{account_number}",
                    "expires_at": lic.expires_at.isoformat(),
                    "days_left": days_left,
                },
            )
        )
    return out


async def _detect_expired(session: AsyncSession) -> list[Detected]:
    now = utcnow()
    since = now - timedelta(days=EXPIRED_WINDOW_DAYS)
    rows = await _licenses_with_client(
        session, [License.expires_at < now, License.expires_at >= since]
    )
    out = []
    for lic, account_number, client_name in rows:
        out.append(
            Detected(
                item_type=ActionItemType.LICENSE_EXPIRED,
                item_key=f"license:{lic.id}",
                severity=ActionItemSeverity.CRITICAL,
                title=f"Lisensi {client_name or account_number} sudah kedaluwarsa",
                detail={
                    "license_id": lic.id,
                    "key": lic.key,
                    "account_number": account_number,
                    "client_name": client_name or f"Account #{account_number}",
                    "expires_at": lic.expires_at.isoformat(),
                    "days_left": 0,
                    "days_expired": max(0, (now - lic.expires_at).days),
                },
            )
        )
    return out


async def _detect_multi_ip(session: AsyncSession) -> list[Detected]:
    since = utcnow() - timedelta(hours=ANOMALY_WINDOW_HOURS)
    rows = (
        await session.execute(
            select(
                ValidationLog.account_number,
                func.count(func.distinct(ValidationLog.client_ip)).label("ip_count"),
            )
            .where(ValidationLog.timestamp >= since)
            .group_by(ValidationLog.account_number)
            .having(func.count(func.distinct(ValidationLog.client_ip)) > 1)
        )
    ).all()
    if not rows:
        return []

    numbers = [row.account_number for row in rows]
    ip_counts = {row.account_number: row.ip_count for row in rows}

    name_rows = await session.execute(
        select(Account.account_number, Client.name)
        .join(Client, Account.client_id == Client.id)
        .where(Account.account_number.in_(numbers))
    )
    names = {number: name for number, name in name_rows.all()}

    ip_rows = await session.execute(
        select(ValidationLog.account_number, ValidationLog.client_ip)
        .where(
            ValidationLog.account_number.in_(numbers),
            ValidationLog.timestamp >= since,
            ValidationLog.client_ip.is_not(None),
        )
        .distinct()
    )
    ips: dict[str, list[str]] = {}
    for number, client_ip in ip_rows.all():
        ips.setdefault(number, []).append(client_ip)

    out = []
    for number in numbers:
        count = ip_counts[number]
        out.append(
            Detected(
                item_type=ActionItemType.MULTI_IP,
                item_key=f"account:{number}",
                severity=ActionItemSeverity.WARNING,
                title=f"Akun {number} dipakai dari {count} IP berbeda",
                detail={
                    "account_number": number,
                    "client_name": names.get(number) or f"Account #{number}",
                    "ip_count": count,
                    "unique_ips": sorted(ips.get(number, [])),
                },
            )
        )
    return out


async def _detect_outdated_ea(session: AsyncSession) -> list[Detected]:
    since = utcnow() - timedelta(hours=ANOMALY_WINDOW_HOURS)
    rows = (
        await session.execute(
            select(
                ValidationLog.account_number,
                ValidationLog.ea_version,
                ValidationLog.broker_server,
                func.count(ValidationLog.id).label("attempts"),
                func.max(ValidationLog.timestamp).label("last_attempt"),
            )
            .where(
                ValidationLog.timestamp >= since,
                ValidationLog.rejection_reason == REASON_EA_OUTDATED,
            )
            .group_by(
                ValidationLog.account_number,
                ValidationLog.ea_version,
                ValidationLog.broker_server,
            )
        )
    ).all()
    return [
        Detected(
            item_type=ActionItemType.EA_OUTDATED,
            item_key=f"ea:{account}:{broker}:{version}",
            severity=ActionItemSeverity.INFO,
            title=f"EA {version} ditolak di akun {account} (versi terlalu lama)",
            detail={
                "account_number": account,
                "broker_server": broker,
                "ea_version": version,
                "attempts": attempts,
                "last_attempt": last.isoformat() if last else None,
            },
        )
        for account, version, broker, attempts, last in rows
    ]


async def _detect_unregistered(session: AsyncSession) -> list[Detected]:
    # Bounded, like the other two detectors that read validation_logs. Without the
    # timestamp filter this asked "was this account EVER rejected as unregistered?"
    # -- and since validation_logs is never pruned the answer stayed yes forever.
    # The item therefore could not auto-resolve and reappeared every time it was
    # marked done, even after the account had been registered. That is exactly how
    # a single rejection from days ago kept nagging: the retry the EA fires right
    # after a failure also satisfied UNREGISTERED_MIN_ATTEMPTS on its own.
    since = utcnow() - timedelta(hours=ANOMALY_WINDOW_HOURS)
    rows = (
        await session.execute(
            select(
                ValidationLog.account_number,
                ValidationLog.broker_server,
                func.count(ValidationLog.id).label("attempts"),
                func.max(ValidationLog.client_ip).label("last_ip"),
                func.max(ValidationLog.timestamp).label("last_attempt"),
            )
            .where(
                ValidationLog.rejection_reason == REASON_ACCOUNT_UNKNOWN,
                ValidationLog.timestamp >= since,
            )
            .group_by(ValidationLog.account_number, ValidationLog.broker_server)
            .having(func.count(ValidationLog.id) >= UNREGISTERED_MIN_ATTEMPTS)
        )
    ).all()
    return [
        Detected(
            item_type=ActionItemType.UNREGISTERED_ACCOUNT,
            item_key=f"unregistered:{account}@{broker}",
            severity=ActionItemSeverity.CRITICAL,
            title=f"Akun tak terdaftar #{account} mencoba validasi {attempts}x",
            detail={
                "account_number": account,
                "broker_server": broker,
                "attempts": attempts,
                "last_ip": last_ip,
                "last_attempt": last.isoformat() if last else None,
            },
        )
        for account, broker, attempts, last_ip, last in rows
    ]
