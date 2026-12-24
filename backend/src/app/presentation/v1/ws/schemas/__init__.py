"""WebSocket v1 wire schemas (contract §2.2–§2.7).

Pydantic models for the ``{"type": ..., "data": {...}}`` envelope and payloads.
Types shared with REST live in ``v1/schemas/``; business rules stay in
``domain`` (architecture doc §4.2, правило 6).
"""
