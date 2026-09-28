import enum
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.clock import utcnow
from app.db.base import Base


class DurationType(str, enum.Enum):
    DAILY = "daily"
    MONTHLY = "monthly"
    YEARLY = "yearly"

class LicenseStatus(str, enum.Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    REVOKED = "revoked"
    EXPIRED = "expired"
    # Issued with a future starts_at. Kept separate from "active" so the
    # validator can refuse trading before the licensed window opens.
    NOT_STARTED = "not_started"

class AccountType(str, enum.Enum):
    REAL = "real"
    DEMO = "demo"

class ActionItemType(str, enum.Enum):
    LICENSE_EXPIRING = "license_expiring"
    LICENSE_EXPIRED = "license_expired"
    MULTI_IP = "multi_ip"
    EA_OUTDATED = "ea_outdated"
    UNREGISTERED_ACCOUNT = "unregistered_account"

class ActionItemStatus(str, enum.Enum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"

class ActionItemSeverity(str, enum.Enum):
    CRITICAL = "critical"
    WARNING = "warning"
    INFO = "info"

class Client(Base):
    __tablename__ = "clients"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, index=True)
    contact: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    accounts = relationship("Account", back_populates="client")

class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    account_number: Mapped[str] = mapped_column(String, index=True)
    broker_server: Mapped[str] = mapped_column(String)
    account_type: Mapped[str] = mapped_column(String)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    client = relationship("Client", back_populates="accounts")
    licenses = relationship("License", back_populates="account")
    __table_args__ = (UniqueConstraint("account_number", "broker_server"),)

    @property
    def client_name(self) -> str | None:
        """Resolved on the server so the UI never has to join clients itself.

        Requires ``client`` to be eager-loaded; touching it lazily inside an
        async request would raise MissingGreenlet.
        """
        return self.client.name if self.client else None

class License(Base):
    __tablename__ = "licenses"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    key: Mapped[str] = mapped_column(String, unique=True, index=True)
    status: Mapped[str] = mapped_column(String)
    duration_type: Mapped[str] = mapped_column(String)
    duration_value: Mapped[int] = mapped_column(Integer)
    starts_at: Mapped[datetime] = mapped_column(DateTime)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    max_activations: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    # The account number and the client name both live two joins away. Without
    # this the license endpoints could only return an opaque account id, and the
    # UI had to reassemble the identity itself.
    account: Mapped[Account] = relationship("Account", back_populates="licenses")

    @property
    def account_number(self) -> str | None:
        return self.account.account_number if self.account else None

    @property
    def broker_server(self) -> str | None:
        return self.account.broker_server if self.account else None

    @property
    def client_name(self) -> str | None:
        """The name of the client this account belongs to.

        A license list that only carried ``account_id`` left the operator unable
        to tell whose key they were looking at, and the UI had to rebuild the
        identity from separate requests. Same eager-loading caveat as
        ``Account.client_name``.
        """
        return self.account.client_name if self.account else None

class LicenseActivation(Base):
    """One installation (terminal) that a license has been used from.

    Enforces ``licenses.max_activations``. The UniqueConstraint is what makes
    "the same terminal never consumes a second slot" a database guarantee rather
    than application logic, so two concurrent validations cannot race into two
    rows for one terminal.

    ``terminal_id`` is supplied by the EA and is only as trustworthy as the
    signature over it: it stops an EA from being copied around by accident, and
    makes deliberate sharing visible, but a client holding the key can still
    sign a different id on purpose. This is a licensing control, not a lock.
    """

    __tablename__ = "license_activations"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    license_id: Mapped[int] = mapped_column(
        ForeignKey("licenses.id", ondelete="CASCADE")
    )
    terminal_id: Mapped[str] = mapped_column(String(64))
    platform: Mapped[str] = mapped_column(String(16), default="mt4")
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    __table_args__ = (UniqueConstraint("license_id", "terminal_id"),)

class Release(Base):
    __tablename__ = "releases"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    version: Mapped[str] = mapped_column(String, unique=True)
    min_supported: Mapped[str] = mapped_column(String)
    sha256_hash: Mapped[str] = mapped_column(String)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class ValidationLog(Base):
    __tablename__ = "validation_logs"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    account_number: Mapped[str] = mapped_column(String)
    broker_server: Mapped[str] = mapped_column(String)
    client_ip: Mapped[str] = mapped_column(String)
    ea_version: Mapped[str] = mapped_column(String)
    result: Mapped[str] = mapped_column(String)
    rejection_reason: Mapped[str] = mapped_column(String, nullable=True)

class AdminUser(Base):
    __tablename__ = "admin_users"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    admin_id: Mapped[int] = mapped_column(ForeignKey("admin_users.id"))
    action: Mapped[str] = mapped_column(String)
    target: Mapped[str] = mapped_column(String)
    details: Mapped[str] = mapped_column(String)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

class AppSetting(Base):
    """Runtime settings an operator can change without a redeploy.

    These used to be mutated on the in-process ``Settings`` object, which meant
    the kill switch -- the emergency stop for all trading -- silently reverted to
    the environment value on every restart, and differed between workers. The
    environment variable now only supplies the *initial* value; once a row exists
    the database is authoritative.
    """

    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[str] = mapped_column(String)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

class ActionItem(Base):
    """A tracked issue surfaced on the dashboard's "Perlu Tindakan" panel.

    The panel used to be recomputed from rolling windows on every request, so
    three of its four categories evaporated on their own after 24 hours -- and the
    one an operator cares about most ("renew this licence") disappeared the
    moment they renewed it, leaving no trace that it had ever been flagged.

    Items are therefore materialised here. Re-detecting the same condition bumps
    ``occurrence_count`` and ``last_seen_at`` instead of creating a duplicate, and
    when the condition stops holding the row is *resolved* rather than deleted,
    so "what did I already handle?" stays answerable.
    """

    __tablename__ = "action_items"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    item_type: Mapped[str] = mapped_column(String, index=True)
    # Natural identity of the condition, e.g. "license:42" or
    # "account:77000001@ICMarkets-Live08".
    item_key: Mapped[str] = mapped_column(String, index=True)
    severity: Mapped[str] = mapped_column(String, default=ActionItemSeverity.WARNING)
    title: Mapped[str] = mapped_column(String)
    # JSON blob with whatever the UI needs to render this item.
    detail: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(String, default=ActionItemStatus.OPEN, index=True)
    occurrence_count: Mapped[int] = mapped_column(Integer, default=1)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    acknowledged_by: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    __table_args__ = (UniqueConstraint("item_type", "item_key", name="uq_action_items_type_key"),)


class CopySignalAction(str, enum.Enum):
    OPEN = "open"
    CLOSE = "close"
    MODIFY = "modify"


class CopySignal(Base):
    """One trade instruction published by a master, polled by the slaves.

    Replaces the ntfy.sh topic the copier used to broadcast over. That topic was
    public: anyone could read the signal stream and forge an entry, and a client's
    positions depended on a third party staying up.

    ``signal_key`` is unique so a retried publish cannot fork into two rows. A
    slave that has already applied a key skips it, which is what makes the poll
    loop safe to repeat after a reconnect.
    """

    __tablename__ = "copy_signals"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    signal_key: Mapped[str] = mapped_column(String(64))
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    action: Mapped[str] = mapped_column(String(16))
    symbol: Mapped[str] = mapped_column(String(32))
    magic: Mapped[int] = mapped_column(BigInteger, default=0)
    volume: Mapped[float] = mapped_column(Double, default=0.01)
    # Absolute prices, not distances: the slave may have a different point size
    # and a different spread, so a relative offset would not survive the crossing.
    sl: Mapped[float | None] = mapped_column(Double, nullable=True)
    tp: Mapped[float | None] = mapped_column(Double, nullable=True)
    comment: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # The master's clock. Staleness has to be judged against when the trade
    # happened, since that is the only thing comparable to the slave's own limit.
    sent_at: Mapped[datetime] = mapped_column(DateTime)
    received_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    __table_args__ = (
        UniqueConstraint("signal_key", name="uq_copy_signals_signal_key"),
        Index("ix_copy_signals_account_sent_at", "account_id", "sent_at"),
    )
