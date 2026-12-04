"""Admin token for the routes that change state (collect, retry).

Reading (status, documents, jobs, questions) stays open; triggering work needs
the X-Admin-Token header to match ADMIN_TOKEN. Secure by default: with no token
configured, those routes refuse instead of staying open.
"""

import secrets
from typing import Annotated

from fastapi import Header, HTTPException, status

from app.core.config import get_settings


def require_admin(x_admin_token: Annotated[str | None, Header()] = None) -> None:
    expected = get_settings().admin_token
    if not expected:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "ADMIN_TOKEN não configurado: ações de operação desligadas"
        )
    # Constant-time comparison: `==` returns sooner when the first characters
    # differ, which would let someone guess the token by timing the responses.
    if not x_admin_token or not secrets.compare_digest(x_admin_token, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "token de administrador inválido")
