const apiBase = (import.meta.env.VITE_API_BASE || '').replace(/\/$/, '');

export class ApiError extends Error {
  constructor(code, message, status, details = {}) {
    super(message || code || 'Request failed');
    this.name = 'ApiError';
    this.code = code || 'SERVER_ERROR';
    this.status = status;
    this.details = details;
  }
}

async function request(path, { token, method = 'GET', body } = {}) {
  const headers = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (token) headers.Authorization = `Bearer ${token}`;
  let response;
  try {
    response = await fetch(`${apiBase}/api/v1${path}`, {
      method, headers, body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError('SERVICE_UNAVAILABLE', 'Не удалось связаться с сервером.', 0);
  }
  if (response.status === 204) return null;
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = payload.error || {};
    throw new ApiError(error.code, error.message, response.status, error.details || {});
  }
  return payload;
}

// Adapter: translate the frontend API operations into the backend's REST/JSON contract.
export const httpApi = {
  createGuest: username => request('/auth/guest', { method: 'POST', body: { username } }),
  getProfile: token => request('/players/me', { token }),
  createRoom: token => request('/rooms', { token, method: 'POST', body: {} }),
  getRoom: (roomCode, token) => request(`/rooms/${encodeURIComponent(roomCode)}`, { token }),
  deleteRoom: (roomCode, token) => request(`/rooms/${encodeURIComponent(roomCode)}`, { token, method: 'DELETE' }),
  getLeaderboard: () => request('/leaderboard'),
  getRtcConfig: token => request('/rtc/config', { token }),
};
