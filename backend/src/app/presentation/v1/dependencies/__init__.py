"""v1-scoped dependencies: what a request means *in v1*.

Token type, token → player, valid v1 envelope — shared by the REST and
WebSocket halves. A v2 that changes the meaning gets its own package instead of
a branch here: versions must not see each other's semantics (architecture doc
§4.2, правило 2).
"""
