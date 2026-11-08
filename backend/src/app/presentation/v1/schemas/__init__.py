"""v1 wire contract shared by REST and WebSocket.

Player reference, room status, score, geometry, error payload — kept here
rather than duplicated per transport, so one version's contract stays in one
place (architecture doc §4.2).
"""
