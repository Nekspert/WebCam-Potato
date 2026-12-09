const playersByToken = new Map();
const playersByName = new Map();
const rooms = new Map();
const roomConnections = new Map();
let idSequence = 1;
const uuid = () => `00000000-0000-4000-8000-${String(idSequence++).padStart(12, '0')}`;
const clone = value => JSON.parse(JSON.stringify(value));

function fail(code, message, status = 400, details = {}) {
  const error = new Error(message);
  Object.assign(error, { code, status, details });
  throw error;
}

function playerForToken(token) {
  const player = playersByToken.get(token);
  if (!player) fail('UNAUTHENTICATED', 'Нужно снова войти в игру.', 401);
  return player;
}

function emit(roomCode, type, data, except) {
  for (const connection of roomConnections.get(roomCode) || []) {
    if (connection !== except && !connection.closed) connection.onEvent(type, clone(data));
  }
}

function roomPayload(room) {
  return {
    room_code: room.room_code, status: room.status, max_players: 3,
    players: room.players.map(p => ({ player_id: p.player_id, username: p.username, ready: p.ready })),
    host_player_id: room.host_player_id, created_at: room.created_at, expires_at: room.expires_at,
  };
}

function gameGeometry(room) {
  const playerCount = room.players.length;
  const sectors = room.players.map((player, index) => {
    const start = index * 360 / playerCount;
    const end = (index + 1) * 360 / playerCount;
    const angle = (start + end) / 2 * Math.PI / 180;
    return {
      player_id: player.player_id, start_angle_deg: start, end_angle_deg: end,
      basket: { center: { x: .5 + .5 * Math.cos(angle), y: .5 + .5 * Math.sin(angle) }, radius: .12 },
    };
  });
  return {
    players: playerCount,
    arena: { shape: 'circle', center: { x: .5, y: .5 }, radius: .5 },
    sectors,
    ball_radius: .035, cursor_radius: .055,
  };
}

function beginMockMatch(room) {
  if (room.match || room.players.length !== 3 || !room.players.every(p => p.ready)) return;
  if (room.startTimer) window.clearTimeout(room.startTimer);
  room.matchPreparing = true;
  room.startTimer = window.setTimeout(() => startMockMatch(room), 3000);
}

function startMockMatch(room) {
  if (room.match || room.players.length !== 3 || !room.players.every(p => p.ready)) return;
  room.startTimer = null;
  room.matchPreparing = false;
  room.status = 'running';
  const geometry = gameGeometry(room);
  const matchId = uuid();
  const match = room.match = {
    match_id: matchId, geometry, seq: 0, t: 0, started: performance.now(),
    potato: { x: .5, y: .5, vx: .34, vy: -.37 },
    score: Object.fromEntries(room.players.map(p => [p.player_id, 0])),
    cursors: Object.fromEntries(geometry.sectors.map(sector => {
      const angle = (sector.start_angle_deg + sector.end_angle_deg) / 2 * Math.PI / 180;
      return [sector.player_id, { x: .5 + .275 * Math.cos(angle), y: .5 + .275 * Math.sin(angle) }];
    })),
    cursorVelocities: Object.fromEntries(room.players.map(p => [p.player_id, { vx: 0, vy: 0 }])),
    cursorInputAt: Object.fromEntries(room.players.map(p => [p.player_id, performance.now()])),
  };
  emit(room.room_code, 'game_started', { match_id: matchId, duration_sec: 90, tick_rate: 60, geometry });
  match.timer = window.setInterval(() => tick(room), 1000 / 60);
}

function sweptCircleHit(start, delta, center, radius) {
  const fx = start.x - center.x, fy = start.y - center.y;
  const a = delta.x * delta.x + delta.y * delta.y;
  const c = fx * fx + fy * fy - radius * radius;
  if (c <= 0) return 0;
  if (a === 0) return null;
  const b = 2 * (fx * delta.x + fy * delta.y);
  const discriminant = b * b - 4 * a * c;
  if (discriminant < 0) return null;
  const t = (-b - Math.sqrt(discriminant)) / (2 * a);
  return t >= 0 && t <= 1 ? t : null;
}

function tick(room) {
  const match = room.match;
  if (!match) return;
  const dt = 1 / 60;
  const ball = match.potato;
  const start = { x: ball.x, y: ball.y };
  const delta = { x: ball.vx * dt, y: ball.vy * dt };
  ball.x += delta.x; ball.y += delta.y;
  for (const player of room.players) {
    const cursor = match.cursors[player.player_id];
    const radius = match.geometry.ball_radius + match.geometry.cursor_radius;
    const hit = sweptCircleHit(start, delta, cursor, radius);
    if (hit != null) {
      const contact = { x: start.x + delta.x * hit, y: start.y + delta.y * hit };
      const length = Math.hypot(contact.x - cursor.x, contact.y - cursor.y) || 1;
      const nx = (contact.x - cursor.x) / length, ny = (contact.y - cursor.y) / length;
      const normalSpeed = ball.vx * nx + ball.vy * ny;
      if (normalSpeed < 0) {
        ball.vx -= 2 * normalSpeed * nx;
        ball.vy -= 2 * normalSpeed * ny;
      }
      const cursorVelocity = match.cursorVelocities[player.player_id];
      const push = Math.max(0, cursorVelocity.vx * nx + cursorVelocity.vy * ny);
      ball.vx += nx * push * .6;
      ball.vy += ny * push * .6;
      const speed = Math.hypot(ball.vx, ball.vy) || 1;
      const clampedSpeed = Math.max(.5, Math.min(1.5, speed));
      ball.vx *= clampedSpeed / speed;
      ball.vy *= clampedSpeed / speed;
      const remaining = dt * (1 - hit);
      ball.x = contact.x + nx * .001 + ball.vx * remaining;
      ball.y = contact.y + ny * .001 + ball.vy * remaining;
    }
  }
  if (ball.x < .035 || ball.x > .965) { ball.vx *= -1; ball.x = Math.max(.035, Math.min(.965, ball.x)); }
  if (ball.y < .035 || ball.y > .965) { ball.vy *= -1; ball.y = Math.max(.035, Math.min(.965, ball.y)); }
  for (const sector of match.geometry.sectors) {
    const basket = sector.basket.center;
    if (Math.hypot(ball.x - basket.x, ball.y - basket.y) <= sector.basket.radius) {
      match.score[sector.player_id] += 1;
      emit(room.room_code, 'goal_scored', {
        scored_by: room.players.find(p => p.player_id !== sector.player_id).player_id,
        conceded_by: sector.player_id, score: { ...match.score }, potato_owner_reset: true,
      });
      ball.x = .5; ball.y = .5;
      const angle = Math.random() * Math.PI * 2;
      ball.vx = Math.cos(angle) * .5; ball.vy = Math.sin(angle) * .5;
      emit(room.room_code, 'respawn', { potato: { x: .5, y: .5 }, delay_ms: 800 });
      break;
    }
  }
  match.seq += 1; match.t += dt;
  emit(room.room_code, 'game_state', {
    seq: match.seq, t: match.t,
    players: room.players.map(p => ({ player_id: p.player_id, ...match.cursors[p.player_id], avatar_mode: p.avatar_mode || 'avatar' })),
    potato: { ...ball }, score: { ...match.score }, remaining_sec: Math.max(0, 90 - match.t),
  });
  if (match.t >= 90) finishMatch(room);
}

function finishMatch(room) {
  const match = room.match;
  if (!match) return;
  window.clearInterval(match.timer);
  const draw = new Set(Object.values(match.score)).size === 1;
  const winner = draw ? null : room.players.reduce((a, b) => match.score[a.player_id] < match.score[b.player_id] ? a : b).player_id;
  for (const player of room.players) {
    player.wins = (player.wins || 0) + (winner === player.player_id ? 1 : 0);
    player.losses = (player.losses || 0) + (winner && winner !== player.player_id ? 1 : 0);
    player.matches_played = (player.matches_played || 0) + 1;
  }
  const scores = room.players.map(p => ({ player_id: p.player_id, username: p.username, score: match.score[p.player_id], wins: p.wins || 0, losses: p.losses || 0 }));
  emit(room.room_code, 'match_finished', { match_id: match.match_id, reason: 'timer', winner_id: winner, draw, players: scores });
  room.status = 'finished'; room.match = null;
}

function connectRoom({ roomCode, token, avatarMode, onEvent, onClose }) {
  const player = playerForToken(token);
  const code = roomCode.toUpperCase();
  const connection = {
    roomCode: code, playerId: player.player_id, onEvent, onClose, closed: false,
    send(type, data = {}) {
      if (this.closed) return false;
      const room = rooms.get(code);
      if (type === 'join_room') {
        if (!room) { onEvent('error', { code: 'ROOM_NOT_FOUND', message: 'Комната не найдена.', details: {} }); return false; }
        if (room.status === 'running') { onEvent('error', { code: 'INVALID_ROOM_STATE', message: 'Матч уже начался. Подключись повторно.', details: {} }); return false; }
        if (room.status !== 'waiting') { onEvent('error', { code: 'ROOM_CLOSED', message: 'Комната закрыта.', details: {} }); return false; }
        let member = room.players.find(p => p.player_id === player.player_id);
        if (!member) {
          if (room.players.length >= 3) { onEvent('error', { code: 'ROOM_FULL', message: 'В комнате уже три игрока.', details: {} }); return false; }
          member = { ...player, ready: false, avatar_mode: data.avatar_mode };
          room.players.push(member);
          emit(code, 'player_joined', { player_id: member.player_id, username: member.username, avatar_mode: member.avatar_mode }, this);
        } else member.avatar_mode = data.avatar_mode;
        const list = room.players.map(p => ({ player_id: p.player_id, username: p.username, avatar_mode: p.avatar_mode || data.avatar_mode, ready: p.ready }));
        onEvent('room_joined', { room_code: code, self: { player_id: player.player_id, username: player.username, avatar_mode: member.avatar_mode }, players: list, status: room.status, host_player_id: room.host_player_id });
        return true;
      }
      if (type === 'cursor_move' && room?.match) {
        const match = room.match;
        const previous = match.cursors[player.player_id];
        const now = performance.now();
        const elapsed = (now - match.cursorInputAt[player.player_id]) / 1000;
        const dx = data.x - previous.x, dy = data.y - previous.y;
        const speed = elapsed > 0 ? Math.hypot(dx, dy) / elapsed : 0;
        if (speed <= 3) {
          match.cursorVelocities[player.player_id] = elapsed > 0 ? { vx: dx / elapsed, vy: dy / elapsed } : { vx: 0, vy: 0 };
          match.cursors[player.player_id] = { x: data.x, y: data.y };
          match.cursorInputAt[player.player_id] = now;
        }
      }
      if (type === 'ready' || type === 'unready') {
        const member = room?.players.find(p => p.player_id === player.player_id);
        if (member && room.status === 'waiting') {
          member.ready = type === 'ready';
          if (!member.ready && room.startTimer) { window.clearTimeout(room.startTimer); room.startTimer = null; room.matchPreparing = false; }
          emit(code, 'ready_changed', { player_id: player.player_id, ready: member.ready });
          beginMockMatch(room);
        }
      }
      if (type === 'leave_room') {
        const memberIndex = room?.players.findIndex(p => p.player_id === player.player_id) ?? -1;
        if (room && memberIndex >= 0 && room.status === 'waiting') {
          room.players.splice(memberIndex, 1);
          emit(code, 'player_left', { player_id: player.player_id, reason: 'left' }, this);
          if (!room.players.length) rooms.delete(code);
        }
        this.close();
      }
      return true;
    },
    close() {
      this.closed = true;
      roomConnections.set(code, (roomConnections.get(code) || []).filter(item => item !== this));
      this.onClose?.({ code: 1000, wasClean: true });
    },
    addDemoOpponent() {
      const room = rooms.get(code);
      if (!room || room.players.length >= 3 || this.closed) return;
      const opponent = { player_id: uuid(), username: room.players.length === 1 ? 'Алексей' : 'Мария', ready: false, avatar_mode: 'avatar', wins: 3, losses: 2 };
      room.players.push(opponent);
      emit(code, 'player_joined', { player_id: opponent.player_id, username: opponent.username, avatar_mode: 'avatar' });
    },
    readyDemoOpponent() {
      const room = rooms.get(code);
      const opponents = room?.players.filter(p => p.player_id !== player.player_id);
      if (!opponents?.length) return;
      for (const opponent of opponents) {
        opponent.ready = true;
        emit(code, 'ready_changed', { player_id: opponent.player_id, ready: true });
      }
      beginMockMatch(room);
    },
    finishDemo() { finishMatch(rooms.get(code)); },
  };
  const connections = roomConnections.get(code) || [];
  connections.push(connection); roomConnections.set(code, connections);
  window.setTimeout(() => connection.send('join_room', { avatar_mode: avatarMode }), 30);
  return connection;
}

const mockBackend = {
  async createGuest(username) {
    const clean = username.trim();
    if (clean.length < 2 || clean.length > 20 || !/^[\p{L}\p{N}_-]+$/u.test(clean)) fail('USERNAME_INVALID', 'Ник: от 2 до 20 букв, цифр, _ или -.', 422);
    let player = playersByName.get(clean.toLocaleLowerCase());
    const isNew = !player;
    if (!player) {
      player = { player_id: uuid(), username: clean, wins: 0, losses: 0, matches_played: 0, created_at: new Date().toISOString() };
      playersByName.set(clean.toLocaleLowerCase(), player);
    }
    const token = `mock.${player.player_id}`;
    playersByToken.set(token, player);
    return { ...player, token, is_new: isNew };
  },
  async getProfile(token) { return { ...playerForToken(token), current_room_code: null }; },
  async createRoom(token) {
    const player = playerForToken(token);
    const created = new Date();
    let code;
    do { code = Math.random().toString(36).slice(2, 6).toUpperCase().replace(/[01IO]/g, 'A'); } while (rooms.has(code));
    const room = {
      room_code: code, host_player_id: player.player_id, status: 'waiting',
      created_at: created.toISOString(), expires_at: new Date(created.getTime() + 360000).toISOString(),
      players: [{ ...player, ready: false, avatar_mode: 'avatar' }], match: null,
    };
    rooms.set(code, room);
    return { ...roomPayload(room), share_url: `${location.origin}/join/${code}` };
  },
  async getRoom(code) {
    const room = rooms.get(code.toUpperCase());
    if (!room || room.status === 'finished' || (room.status === 'waiting' && Date.now() >= Date.parse(room.expires_at))) fail('ROOM_NOT_FOUND', 'Комната не найдена или уже закрыта.', 404);
    return roomPayload(room);
  },
  async deleteRoom(code, token) {
    const room = rooms.get(code.toUpperCase());
    const player = playerForToken(token);
    if (!room) fail('ROOM_NOT_FOUND', 'Комната не найдена.', 404);
    if (room.host_player_id !== player.player_id) fail('FORBIDDEN', 'Закрыть комнату может только хозяин.', 403);
    room.status = 'finished';
    for (const client of roomConnections.get(room.room_code) || []) client.onEvent('room_closed', { reason: 'host_deleted' });
    rooms.delete(room.room_code);
  },
  async getLeaderboard() { return { items: [...playersByName.values()].map((p, i) => ({ rank: i + 1, player_id: p.player_id, username: p.username, wins: p.wins || 0, losses: p.losses || 0 })).slice(0, 100), total: playersByName.size }; },
  async getRtcConfig() { return { ice_servers: [] }; },
  openRoomSocket: connectRoom,
  addDemoOpponent(code, connection) { connection?.addDemoOpponent(); },
  readyDemoOpponent(code, connection) { connection?.readyDemoOpponent(); },
  finishDemo(connection) { connection?.finishDemo(); },
  isMock: true,
};

export default mockBackend;
