"""Who is calling, and how often they may."""

import time
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src import tokens
from src.limits import RateLimiter
from src.middleware import Metrics
from src.settings import Settings

bearer = HTTPBearer(auto_error=False)
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]


class Security:
    def __init__(
        self,
        settings: Settings,
        limiter: RateLimiter,
        metrics: Metrics,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.settings = settings
        self.limiter = limiter
        self.metrics = metrics
        self.clock = clock

    def issue(self, identity: tokens.Identity) -> str:
        return tokens.issue(
            self.settings.auth_secret, identity, self.settings.token_ttl, self.clock()
        )

    async def limit(self, key: str, limit: int) -> None:
        wait = await self.limiter.hit(key, limit)
        if wait:
            self.metrics.events["rate_limited"] += 1
            raise HTTPException(429, "too many requests", headers={"Retry-After": str(wait)})

    async def anonymous(self, request: Request) -> None:
        """Strict limit per address on the endpoints that take a password.

        Behind a proxy the address comes from X-Forwarded-For, which uvicorn only trusts from
        the addresses in FORWARDED_ALLOW_IPS.
        """
        address = request.client.host if request.client else "unknown"
        await self.limit(f"auth:{address}", self.settings.auth_limit)

    async def user(self, credentials: Credentials) -> tokens.Identity:
        """The caller, taken only from the signed token."""
        try:
            if credentials is None:
                raise tokens.InvalidTokenError("missing token")
            identity = tokens.verify(
                self.settings.auth_secret, credentials.credentials, self.clock()
            )
        except tokens.InvalidTokenError as error:
            self.metrics.events["auth_failures"] += 1
            raise HTTPException(401, str(error), headers={"WWW-Authenticate": "Bearer"}) from error
        await self.limit(f"api:{identity.user_id}", self.settings.api_limit)
        return identity

    async def starting_work(self, identity: tokens.Identity) -> None:
        """For requests that start a run or call models."""
        await self.limit(f"run:{identity.user_id}", self.settings.run_limit)
