# Mock backend adapter

Standalone in-memory implementation of the frontend's backend adapter. It returns the REST and WebSocket v1 envelopes from `docs/api-contract.md`; keep demo-only state and simulation here so it cannot leak into the production API client.
