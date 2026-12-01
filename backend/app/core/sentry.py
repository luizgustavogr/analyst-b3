"""Sentry setup (error tracking).

Without SENTRY_DSN, Sentry stays disabled: the project runs the same,
it just doesn't report errors. The API and the workers share this function;
the "component" tag tells where each error came from.
"""

import sentry_sdk

from app.core.config import Settings


def init_sentry(settings: Settings, component: str) -> bool:
    if not settings.sentry_dsn:
        return False

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.app_env,
        traces_sample_rate=settings.sentry_traces_sample_rate,
        send_default_pii=False,
    )
    sentry_sdk.set_tag("component", component)
    return True
