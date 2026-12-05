import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False
    )
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    email: Mapped[str | None] = mapped_column(String(255))
    id_number: Mapped[str | None] = mapped_column(String(20))
    kra_pin: Mapped[str | None] = mapped_column(String(20))
    alternative_phone: Mapped[str | None] = mapped_column(String(20))
    physical_address: Mapped[str | None] = mapped_column(Text)
    location_lat: Mapped[float | None] = mapped_column()
    location_lng: Mapped[float | None] = mapped_column()
    service_address: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(20), default="active", nullable=False, index=True
    )
    mpesa_phone: Mapped[str | None] = mapped_column(String(20))
    portal_password: Mapped[str | None] = mapped_column(String(255))
    wallet_balance: Mapped[float] = mapped_column(
        Numeric(12, 2), default=0.0, server_default="0", nullable=False
    )
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    organization = relationship("Organization", back_populates="customers")
    subscriptions = relationship("Subscription", back_populates="customer")
    invoices = relationship("Invoice", back_populates="customer")
    payments = relationship("Payment", back_populates="customer")
    tickets = relationship("Ticket", back_populates="customer")
    cpe_devices = relationship("CpeDevice", back_populates="customer")
    credit_transactions = relationship(
        "CustomerCreditTransaction", back_populates="customer", cascade="all, delete-orphan"
    )

    @property
    def credit_balance(self) -> float:
        return float(self.wallet_balance or 0.0)

    @credit_balance.setter
    def credit_balance(self, value: float) -> None:
        self.wallet_balance = value
