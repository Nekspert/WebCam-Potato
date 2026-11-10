"""HTTP v1 dependencies: the REST input contract (architecture doc §4.2).

``Authorization: Bearer`` (contract §0.1), DB session, rate limit — specific to
the HTTP transport *and* to v1. Anything unchanged in v2 belongs in
``presentation/dependencies/`` or ``v1/dependencies/``.
"""
