"""Admin token: required by the routes that change state (collect, retry), and
the key to the detail behind failures on the routes anyone can read.

Reading (status, documents, jobs, questions) stays open; triggering work needs
the X-Admin-Token header to match ADMIN_TOKEN. Secure by default: with no token
configured, those routes refuse instead of staying open.
"""

import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from app.core.config import get_settings

AdminTokenHeader = Annotated[str | None, Header()]


def _token_matches(x_admin_token: str | None) -> bool:
    expected = get_settings().admin_token
    # Constant-time comparison: `==` returns sooner when the first characters
    # differ, which would let someone guess the token by timing the responses.
    return bool(expected and x_admin_token and secrets.compare_digest(x_admin_token, expected))


def require_admin(x_admin_token: AdminTokenHeader = None) -> None:
    if not get_settings().admin_token:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "ADMIN_TOKEN não configurado: ações de operação desligadas"
        )
    if not _token_matches(x_admin_token):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "token de administrador inválido")


def is_admin(x_admin_token: AdminTokenHeader = None) -> bool:
    """For routes anyone can read that show more to the operator. Never refuses:
    no token or a wrong one just gets the public view."""
    return _token_matches(x_admin_token)


IsAdmin = Annotated[bool, Depends(is_admin)]
