"""WebSocket v1 frame handlers (contract §2.3, §2.4).

One thin entry point per inbound frame type: parse the envelope, resolve a use
case from the connection context, hand the result to the connection manager.
No rules, no state, no persistence — those live in ``domain``/``application``.
"""
