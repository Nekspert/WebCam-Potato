"""WebSocket v1 dependencies: the WS handshake contract (contract §2.1).

Not a copy of the HTTP one: browsers cannot set headers on a WebSocket, so the
token arrives in ``?token=`` and the handshake has its own resolution path
(architecture doc §4.2, правило 5).
"""
