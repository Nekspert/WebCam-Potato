const configuredWsBase = (import.meta.env.VITE_WS_BASE || '').replace(/\/$/, '');

function getWsBase() {
  if (configuredWsBase) return configuredWsBase;
  const scheme = location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${scheme}//${location.host}`;
}

export function openRoomSocket({ roomCode, token, avatarMode, onEvent, onClose }) {
  const url = `${getWsBase()}/api/v1/ws/${encodeURIComponent(roomCode)}?token=${encodeURIComponent(token)}`;
  const socket = new WebSocket(url);
  let joined = false;
  let heartbeat;
  const send = (type, data = {}) => {
    if (socket.readyState !== WebSocket.OPEN) return false;
    socket.send(JSON.stringify({ type, data }));
    return true;
  };
  socket.addEventListener('open', () => {
    joined = true;
    send('join_room', { avatar_mode: avatarMode });
    heartbeat = window.setInterval(() => send('ping', {}), 5000);
  });
  socket.addEventListener('message', event => {
    try {
      const frame = JSON.parse(event.data);
      if (frame && typeof frame.type === 'string' && frame.data && typeof frame.data === 'object') {
        onEvent(frame.type, frame.data);
      }
    } catch {
      onEvent('error', { code: 'VALIDATION_ERROR', message: 'Сервер прислал некорректное сообщение.', details: {} });
    }
  });
  socket.addEventListener('close', event => {
    window.clearInterval(heartbeat);
    onClose?.({ code: event.code, wasClean: event.wasClean, joined });
  });
  socket.addEventListener('error', () => onClose?.({ code: 4500, wasClean: false, joined }));
  return {
    send,
    close: (sendLeave = false) => {
      window.clearInterval(heartbeat);
      if (sendLeave) send('leave_room', {});
      if (socket.readyState < WebSocket.CLOSING) socket.close(1000);
    },
  };
}
