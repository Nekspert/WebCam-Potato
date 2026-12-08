# Backend infrastructure implementation plan

**Goal** — run the v1 game against the production FastAPI composition through Docker Compose.
**Design** — follow ADR-003 in the second lab report. A single worker owns rooms, matches, sockets and deadlines. PostgreSQL stores players and completed matches. Redis counts requests. The v1 API and game rules define the observable behavior.
**Constraints** — develop on `dev`, preserve the post-merge `backend` reference and the existing realtime implementation. Keep the frontend API, gameplay and UI intact.

## Implementation and acceptance

- [x] Implement SQLAlchemy repositories and Alembic migrations. Exercise concurrent guest creation, one database transaction per result, replay, draws and leaderboard ordering against PostgreSQL.
- [x] Implement the room repository, live match store and replaceable asyncio deadlines. Exercise capacity, uniqueness, expiry, stale writes and shutdown with pending timers.
- [x] Wire RS256, UTC time, room-code generation, Redis fixed-window quotas, readiness, use cases and the actual WebSocket handle in the FastAPI factory. Verify authentication, Redis failure, independent windows and cleanup.
- [x] Build API and web images, configure the local and production Compose stacks, nginx and coturn. Use real API mode, mount secrets and certificates at runtime and run Alembic before serving requests.
- [x] Check the full suite and CI tools. Start an isolated stack and run two clients through guest login, lobby, game start, final result and leaderboard. Record environment-specific verification limits.

Local Compose smoke and production configuration validation passed. Production TURN media relay needs a public deployment with trusted TLS certificates and clients on separate networks.
