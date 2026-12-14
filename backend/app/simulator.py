"""Тестовый режим для E2E-тестов (CHAIN_MODE=simulated): симулятор блокчейна и управляемые часы.

В обычном режиме модуль не подключается и маршрутов /api/simulator нет.
"""

from __future__ import annotations

import secrets
import threading
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.blockchain import BlockchainGateway, ChainReceipt, ChainTransaction


class SimulatedClock:
    """Текущее время плюс сдвиг, который можно увеличить из теста."""

    def __init__(self):
        self.offset = timedelta(0)

    def __call__(self) -> datetime:
        return datetime.now(timezone.utc) + self.offset

    def travel(self, minutes: float) -> None:
        self.offset += timedelta(minutes=minutes)


class SimulatedBlockchain(BlockchainGateway):
    """Блокчейн в памяти: новый блок каждые block_seconds секунд, транзакция сразу попадает в блок."""

    def __init__(self, chain_id: int, block_seconds: float = 1.0, start_block: int = 1000):
        self.chain_id = chain_id
        self.block_seconds = block_seconds
        self.start_block = start_block
        self.started = time.monotonic()
        self.txs: dict[str, ChainTransaction] = {}
        self.receipts: dict[str, ChainReceipt] = {}
        self.lock = threading.Lock()

    def get_block_number(self) -> int:
        return self.start_block + int((time.monotonic() - self.started) / self.block_seconds)

    def send(self, from_address: str, to_address: str, value_wei: int, *, chain_id: int | None = None,
             revert: bool = False) -> str:
        tx_hash = "0x" + secrets.token_hex(32)
        block = self.get_block_number()
        with self.lock:
            self.txs[tx_hash] = ChainTransaction(tx_hash, from_address.lower(), to_address.lower(), value_wei,
                                                 chain_id if chain_id is not None else self.chain_id, block)
            self.receipts[tx_hash] = ChainReceipt(success=not revert, block_number=block)
        return tx_hash

    def get_transaction(self, tx_hash: str) -> ChainTransaction | None:
        return self.txs.get(tx_hash.lower())

    def get_receipt(self, tx_hash: str) -> ChainReceipt | None:
        return self.receipts.get(tx_hash.lower())


# ---------------------------------------------------------------- API симулятора
router = APIRouter(prefix="/api/simulator", tags=["Симулятор (только E2E-тесты)"])


class SendRequest(BaseModel):
    from_address: str = Field(alias="from")
    to: str
    value: str = Field(description="Сумма в wei: десятичная строка или 0x…")
    chain_id: int | None = None
    revert: bool = Field(default=False, description="Сделать транзакцию отклонённой сетью")


class TravelRequest(BaseModel):
    minutes: float = Field(gt=0, le=60 * 24 * 7)


def services(request: Request):
    return request.app.state.services


@router.post("/transactions")
def send_transaction(body: SendRequest, s=Depends(services)):
    """Отправка транзакции фейковым кошельком."""
    value = int(body.value, 16) if body.value.startswith("0x") else int(body.value)
    tx_hash = s.chain.send(body.from_address, body.to, value, chain_id=body.chain_id, revert=body.revert)
    return {"hash": tx_hash, "block": s.chain.get_block_number()}


@router.get("/state")
def state(s=Depends(services)):
    return {"block": s.chain.get_block_number(), "clock": s.clock().isoformat(),
            "transactions": len(s.chain.txs)}


@router.post("/time-travel")
def time_travel(body: TravelRequest, s=Depends(services)):
    """Сдвинуть часы сервера вперёд (проверка истечения счёта)."""
    s.clock.travel(body.minutes)
    return {"clock": s.clock().isoformat()}
