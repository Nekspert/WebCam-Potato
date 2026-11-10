"""Unversioned, transport-agnostic ``Depends`` providers.

Shared by every version and both transports: settings, DB session, Redis
client. What a request *means* for a given version belongs to
``v1/dependencies/`` (architecture doc §4.2, правило 5).
"""
