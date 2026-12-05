"""Wire primitives shared by all versions and both transports.

Today: the error envelope models (``error.py``) and health/readiness
models (``health.py``). Identifier aliases and ISO-8601 helpers land here
if a second consumer appears — not before (architecture doc §4.2, правило 4:
payload models of a concrete version live in ``v1/schemas/`` or the
transport schema packages).
"""
