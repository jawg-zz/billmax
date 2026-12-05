import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.customer import Customer
from app.models.customer_credit import CustomerCreditTransaction
from app.schemas.customer import CustomerCreate, CustomerUpdate
from app.services.base import BaseService


class CustomerService(BaseService[Customer, CustomerCreate, CustomerUpdate]):
    def __init__(self, db: AsyncSession):
        super().__init__(Customer, db)

    async def list_by_status(
        self,
        organization_id: uuid.UUID,
        status: str,
        skip: int = 0,
        limit: int = 100,
    ) -> list[Customer]:
        result = await self.db.execute(
            select(self.model)
            .where(
                self.model.organization_id == organization_id,
                self.model.status == status,
            )
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_credit_balance(
        self,
        customer_id: uuid.UUID,
        organization_id: uuid.UUID,
    ) -> float:
        customer = await self.get(customer_id, organization_id)
        return float(customer.wallet_balance or 0.0)

    async def get_credit_history(
        self,
        customer_id: uuid.UUID,
        organization_id: uuid.UUID,
        skip: int = 0,
        limit: int = 100,
    ) -> list[CustomerCreditTransaction]:
        result = await self.db.execute(
            select(CustomerCreditTransaction)
            .where(
                CustomerCreditTransaction.customer_id == customer_id,
                CustomerCreditTransaction.organization_id == organization_id,
            )
            .order_by(CustomerCreditTransaction.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def credit_wallet(
        self,
        customer_id: uuid.UUID,
        organization_id: uuid.UUID,
        amount: float,
        description: str | None = None,
        reference_id: str | None = None,
    ) -> CustomerCreditTransaction:
        customer = await self.get(customer_id, organization_id)
        current = float(customer.wallet_balance or 0.0)
        new_balance = round(current + amount, 2)
        customer.wallet_balance = new_balance

        tx = CustomerCreditTransaction(
            customer_id=customer.id,
            organization_id=organization_id,
            amount=amount,
            balance_after=new_balance,
            transaction_type="credit",
            description=description,
            reference_id=reference_id,
        )
        self.db.add(tx)
        await self.db.commit()
        await self.db.refresh(tx)
        return tx

    async def debit_wallet(
        self,
        customer_id: uuid.UUID,
        organization_id: uuid.UUID,
        amount: float,
        description: str | None = None,
        reference_id: str | None = None,
    ) -> CustomerCreditTransaction:
        customer = await self.get(customer_id, organization_id)
        current = float(customer.wallet_balance or 0.0)
        new_balance = round(current - amount, 2)
        customer.wallet_balance = new_balance

        tx = CustomerCreditTransaction(
            customer_id=customer.id,
            organization_id=organization_id,
            amount=amount,
            balance_after=new_balance,
            transaction_type="debit",
            description=description,
            reference_id=reference_id,
        )
        self.db.add(tx)
        await self.db.commit()
        await self.db.refresh(tx)
        return tx
