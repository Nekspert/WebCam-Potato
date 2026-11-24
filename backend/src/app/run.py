"""Uvicorn entrypoint: one process, one worker, factory-built app.

The app is a factory (``app.main:create_app``) so tests and tooling can
inject a container instead of importing one at module load; that is also
why the docs run uvicorn with ``--factory``. ``reload`` stays a local-dev
convenience and never runs in production (``DEBUG=false``).

Exactly one worker is a *correctness* requirement, not tuning: the
connection registry, match store, schedulers and rate limiter are
in-process state. A second worker would split one room across processes —
its broadcasts would never reach sockets in the other worker, and its
match loop would double-tick the same match. Multi-worker needs shared
adapters first (Redis pub/sub fan-out, a leader lock for background
passes, distributed limiter/scheduler).
"""

import uvicorn

from app.core.config import get_app_env_config, get_run_config
from app.core.logging import get_logging_config

if __name__ == "__main__":
    run = get_run_config()
    app_env = get_app_env_config()
    uvicorn.run(
        "app.main:create_app",
        factory=True,
        host=run.run_host,
        port=run.run_port,
        reload=run.debug and app_env.is_local,
        workers=1,
        log_config=get_logging_config(),
    )
