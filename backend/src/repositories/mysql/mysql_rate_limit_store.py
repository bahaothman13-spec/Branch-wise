"""MySQL login counters shared atomically across Render workers."""
from datetime import timedelta
import math

from sqlalchemy import text

from src.config.database import db
from src.core.rate_limiting import RateLimitDecision


class MySQLRateLimitStore:
    is_persistent = True
    is_shared = True
    is_atomic = True

    def consume(self, key, *, limit, window_seconds):
        with db.engine.begin() as connection:
            # Keep expired identifiers bounded; only digests are stored.
            connection.execute(text("""DELETE FROM login_rate_limits
                WHERE expires_at < UTC_TIMESTAMP(6) - INTERVAL 1 DAY LIMIT 100"""))
        # Commit cleanup before inserting: avoid gap-lock upgrades when empty.
        with db.engine.begin() as connection:
            connection.execute(text("""INSERT INTO login_rate_limits
                (bucket_key, attempts, expires_at)
                VALUES (:key, 0, TIMESTAMPADD(SECOND, :window, UTC_TIMESTAMP(6)))
                ON DUPLICATE KEY UPDATE bucket_key = bucket_key"""),
                {"key": key, "window": window_seconds})
            row = connection.execute(text("""SELECT attempts, expires_at,
                UTC_TIMESTAMP(6) AS server_now FROM login_rate_limits
                WHERE bucket_key = :key FOR UPDATE"""), {"key": key}).mappings().one()
            expires = row["expires_at"]
            now = row["server_now"]
            attempts = row["attempts"]
            if expires <= now:
                attempts = 0
                expires = now + timedelta(seconds=window_seconds)
            attempts = min(attempts + 1, limit + 1)
            connection.execute(text("""UPDATE login_rate_limits
                SET attempts=:attempts, expires_at=:expires WHERE bucket_key=:key"""),
                {"key": key, "attempts": attempts, "expires": expires})
        allowed = attempts <= limit
        return RateLimitDecision(
            allowed=allowed, remaining=max(0, limit - attempts),
            retry_after_seconds=0 if allowed else max(1, math.ceil((expires - now).total_seconds())),
        )
