import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Category, MerchantRule
from app.schemas import MerchantRuleOut

router = APIRouter(prefix="/merchant-rules", tags=["merchant-rules"])


@router.get("", response_model=list[MerchantRuleOut])
async def list_merchant_rules(s: AsyncSession = Depends(get_session)):
    # Джойн на категорию прямо в запросе — иначе список правил тянул бы имя
    # категории отдельным запросом на каждую строку (N+1).
    rows = (await s.execute(
        select(MerchantRule, Category.name)
        .join(Category, Category.id == MerchantRule.category_id)
        .order_by(MerchantRule.merchant_norm)
    )).all()
    return [
        {"id": rule.id, "merchant_norm": rule.merchant_norm, "category_id": rule.category_id,
         "category_name": category_name, "created_at": rule.created_at}
        for rule, category_name in rows
    ]


@router.delete("/{rule_id}", status_code=204)
async def delete_merchant_rule(rule_id: uuid.UUID, s: AsyncSession = Depends(get_session)):
    rule = await s.get(MerchantRule, rule_id)
    if not rule:
        raise HTTPException(404, "правило не найдено")
    await s.delete(rule)
    await s.commit()
