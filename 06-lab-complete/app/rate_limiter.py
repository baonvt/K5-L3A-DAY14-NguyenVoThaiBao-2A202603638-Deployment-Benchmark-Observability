import hashlib
from uuid import uuid4

from fastapi import HTTPException

from .config import settings
from .redis_client import r

# Use Redis time so all workers use the same 60-second window.
admit = r.register_script("""
local clock = redis.call('TIME')
local now = clock[1] * 1000 + math.floor(clock[2] / 1000)
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - 60000)
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[1]) then
    local first = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
    return first[2] and math.ceil((first[2] + 60000 - now) / 1000) or 60
end
redis.call('ZADD', KEYS[1], now, ARGV[2])
redis.call('EXPIRE', KEYS[1], 60)
return 0
""")


def check_rate_limit(key: str) -> None:
    digest = hashlib.sha256(key.encode()).hexdigest()
    wait = admit(keys=[f"day14:rate:{digest}"],
                 args=[settings.rate_limit_per_minute, uuid4().hex])
    if wait:
        raise HTTPException(429, "Rate limit exceeded", headers={"Retry-After": str(wait)})
