from datetime import datetime, timezone

from fastapi import HTTPException

from utils.mock_llm import MOCK_RESPONSES
from .config import settings
from .redis_client import r

# Integer nano-USD per token at $0.00015 / $0.0006 per thousand tokens.
NANO_USD = 1_000_000_000
INPUT_PRICE = 150
OUTPUT_PRICE = 600


def tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)


MAX_OUTPUT = max(tokens(answer) for group in MOCK_RESPONSES.values() for answer in group)
reserve = r.register_script("""
local amount = tonumber(ARGV[3])
for i = 1, 2 do
    local spent = tonumber(redis.call('GET', KEYS[i]) or '0')
    if spent + amount > tonumber(ARGV[i]) then return 0 end
end
for i = 1, 2 do
    redis.call('INCRBY', KEYS[i], amount)
    redis.call('EXPIRE', KEYS[i], tonumber(ARGV[i+3]))
end
return 1
""")


def check_budget(question: str) -> tuple[list[str], int]:
    now = datetime.now(timezone.utc)
    keys = [f"day14:cost:d:{now:%Y-%m-%d}", f"day14:cost:m:{now:%Y-%m}"]
    upper_bound = tokens(question) * INPUT_PRICE + MAX_OUTPUT * OUTPUT_PRICE
    limits = [int(settings.daily_budget_usd * NANO_USD),
              int(settings.monthly_budget_usd * NANO_USD)]
    if not reserve(keys=keys, args=[*limits, upper_bound, 2 * 86400, 32 * 86400]):
        raise HTTPException(402, "LLM budget exhausted")
    return keys, upper_bound


def record_cost(reservation: tuple[list[str], int], actual: int) -> None:
    keys, upper_bound = reservation
    with r.pipeline() as pipe:
        for key in keys:
            pipe.incrby(key, actual - upper_bound)
        pipe.execute()
