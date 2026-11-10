"""HTTP v1 request/response schemas (contract §1).

Bodies, query/path parameters and OpenAPI response models. Shapes shared with
the WebSocket half live in ``v1/schemas/``. Business rules stay in ``domain``:
a Pydantic-valid body must never be the only place a rule is enforced
(architecture doc §4.2, правило 6).
"""
