"""v1 wire contract shared by REST and WebSocket.

Today: the room status enum (``enums.py``). Player references, score and
geometry types move here exactly when BOTH transports need the same shape —
not before, so one version's contract stays in one place without dead
placeholders (architecture doc §4.2).
"""
