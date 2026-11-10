import './style.css';

const app = document.querySelector('#app');
const state = { screen: 'nickname', nickname: '', room: 'POTATO', joined: false, ready: false, game: null, cameraStream: null, cameraError: '' };
let gameFrame = 0;

const screens = {
  nickname() {
    return `<main class="welcome"><div class="welcome-art"><span class="orbit orbit-a"></span><span class="orbit orbit-b"></span><span class="potato-art">🥔</span><span class="spark s1">✦</span><span class="spark s2">✦</span></div><section class="welcome-card"><div class="eyebrow"><span class="live-dot"></span> ИГРА ДЛЯ ДВОИХ</div><h1>Горячая<br><em>картошка</em></h1><p class="lead">Передавай картошку сопернику и не дай ей залететь в твою корзину.</p><form id="nickname-form"><label for="nickname">Как тебя называть?</label><input id="nickname" name="nickname" maxlength="20" minlength="2" placeholder="Например, Тимур" value="${escapeHtml(state.nickname)}" required /><button class="button primary wide" type="submit">Продолжить <span>↗</span></button></form><p class="fine-print">Без регистрации · просто придумай ник</p></section><div class="version">WEBCAM POTATO <span>·</span> ПРОТОТИП</div></main>`;
  },
  home() {
    return `${topbar()}<main class="page home-page"><section class="home-copy"><div class="eyebrow"><span class="live-dot"></span> ПРИВЕТ, ${escapeHtml(state.nickname.toUpperCase())}</div><h1>Готов к<br><em>жаркому матчу?</em></h1><p class="lead">Собери соперника в комнате и проверь, кто быстрее.</p><div class="home-actions"><button class="button primary" data-go="room">Играть <span>↗</span></button><button class="button secondary" data-action="leaderboard">Таблица лидеров</button></div><div class="quick-facts"><div><b>01</b><span>создай комнату</span></div><div><b>02</b><span>позови друга</span></div><div><b>03</b><span>не пропусти картошку</span></div></div></section><section class="home-visual"><div class="mini-arena"><div class="mini-divider"></div><span class="mini-potato">🥔</span><span class="mini-player player-left">${initial(state.nickname)}</span><span class="mini-player player-right">?</span><span class="mini-caption">1 × 1</span></div><div class="visual-note">ОДИН НА ОДИН<br><strong>до последнего промаха</strong></div></section></main>`;
  },
  room() {
    return `${topbar()}<main class="page narrow"><button class="back-link" data-go="home">← На главную</button><div class="eyebrow">НОВАЯ ИГРА</div><h1>Как встретимся?</h1><p class="lead">Создай комнату и отправь код другу — или введи его код.</p><div class="room-options"><article class="option-card"><div class="option-icon">✦</div><h2>Создать комнату</h2><p>Ты станешь хозяином и сможешь начать, когда соперник будет готов.</p><button class="button primary wide" data-action="create-room">Создать комнату <span>↗</span></button></article><article class="option-card"><div class="option-icon muted-icon">⌁</div><h2>Войти по коду</h2><p>Попроси у друга короткий код комнаты.</p><form id="join-form" class="join-form"><input name="room" maxlength="4" placeholder="КОД" value="" aria-label="Код комнаты" required /><button class="button secondary" type="submit">Войти</button></form></article></div></main>`;
  },
  lobby() {
    const opponent = state.joined;
    return `${topbar()}<main class="page narrow"><button class="back-link" data-go="room">← Назад</button><div class="lobby-head"><div><div class="eyebrow">КОМНАТА · ${state.room}</div><h1>Ждём соперника</h1><p class="lead">Поделись кодом и приготовься к матчу.</p></div><button class="copy-code" data-action="copy">${state.room}<span>▢</span></button></div><div class="players-card"><div class="player-row"><div class="avatar self-avatar">${initial(state.nickname)}</div><div class="player-info"><strong>${escapeHtml(state.nickname)} <span class="you-label">ЭТО ТЫ</span></strong><small>Хозяин комнаты</small></div><span class="status-pill ready">${state.ready ? 'Готов' : 'Ожидает'}</span></div><div class="versus-line"><span></span><b>VS</b><span></span></div><div class="player-row">${opponent ? `<div class="avatar opponent-avatar">А</div><div class="player-info"><strong>Алексей</strong><small>Соперник</small></div><span class="status-pill ready">Готов</span>` : `<div class="avatar empty-avatar">?</div><div class="player-info"><strong>Слот свободен</strong><small>Соперник появится здесь</small></div><span class="status-pill waiting">Ожидание</span>`}</div></div><div class="lobby-actions"><button class="button ${state.ready ? 'secondary' : 'primary'}" data-action="ready">${state.ready ? 'Я не готов' : 'Я готов'} <span>${state.ready ? '↺' : '✓'}</span></button>${opponent ? `<button class="button secondary" data-action="start">Начать матч</button>` : ''}</div><p class="center-note">${opponent ? 'Оба игрока готовы — можно начинать!' : 'Для демонстрации прототипа нажми «Показать соперника».'}</p>${!opponent ? `<button class="demo-link" data-action="opponent">Показать соперника в прототипе</button>` : ''}</main>`;
  },
  game() {
    const game = state.game || resetGame();
    return `${topbar()}<main class="game-page"><div class="game-heading"><div><div class="eyebrow">МАТЧ · КОМНАТА ${state.room}</div><h1>Горячая картошка</h1></div><div class="timer"><small>ОСТАЛОСЬ</small><b>01:24</b></div></div><div class="score-strip"><div class="score-player"><span class="score-avatar self-avatar">${initial(state.nickname)}</span><span>${escapeHtml(state.nickname)}</span></div><div class="score-value"><b id="self-score">${game.scores.self}</b><i>:</i><b id="opponent-score">${game.scores.opponent}</b><small>ПРОМАХИ</small></div><div class="score-player right-score"><span>Алексей</span><span class="score-avatar opponent-avatar">А</span></div></div><section class="arena-wrap"><div class="arena"><div class="arena-half half-a"></div><div class="arena-half half-b"></div><div class="basket player-token basket-a" data-player="self" style="left:${game.players.self.x * 100}%;top:${game.players.self.y * 100}%"><span>${initial(state.nickname)}</span><video class="camera-video" autoplay muted playsinline></video></div><div class="basket player-token basket-b" data-player="opponent" style="left:${game.players.opponent.x * 100}%;top:${game.players.opponent.y * 100}%"><span>А</span></div><div class="potato" id="potato" style="left:${game.potato.x * 100}%;top:${game.potato.y * 100}%">🥔</div><div class="arena-hint">ПЕРЕДАЙ КАРТОШКУ НА ДРУГУЮ СТОРОНУ</div></div></section><div class="game-footer"><div class="camera-controls"><button class="camera-button" data-action="camera">${state.cameraStream ? 'Выключить веб-камеру' : 'Включить веб-камеру'}</button><span class="drag-hint"><i class="live-dot"></i> Перетащи свой круг мышью</span></div><button class="text-button" data-action="finish">Завершить демо →</button><p class="camera-error" role="status">${escapeHtml(state.cameraError)}</p></div></main>`;
  },
  result() {
    return `${topbar()}<main class="result-page"><div class="result-badge">✦</div><div class="eyebrow">МАТЧ ОКОНЧЕН</div><h1>Победа за тобой!</h1><p class="lead">Отличная игра, ${escapeHtml(state.nickname)}. Ты пропустил меньше картошек.</p><div class="result-score"><div><span class="result-avatar self-avatar">${initial(state.nickname)}</span><strong>${escapeHtml(state.nickname)}</strong><small>ПОБЕДИТЕЛЬ</small></div><div class="result-numbers"><b>2</b><i>:</i><b>4</b><small>ПРОМАХИ</small></div><div><span class="result-avatar opponent-avatar">А</span><strong>Алексей</strong><small>СОПЕРНИК</small></div></div><div class="result-actions"><button class="button primary" data-action="again">Сыграть ещё <span>↗</span></button><button class="button secondary" data-go="home">В главное меню</button></div></main>`;
  },
};

function initial(name) { return escapeHtml((name || '?').trim().slice(0, 1).toUpperCase()); }
function escapeHtml(text) { return String(text).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }
function topbar() { return `<header class="topbar"><a class="brand" href="#" data-go="home"><span class="brand-mark">🥔</span><span>горячая<br />картошка</span></a><div class="top-user"><span class="avatar tiny self-avatar">${initial(state.nickname)}</span>${escapeHtml(state.nickname)}</div></header>`; }
function render() {
  cancelAnimationFrame(gameFrame);
  app.innerHTML = screens[state.screen]();
  app.querySelectorAll('[data-go]').forEach(el => el.addEventListener('click', e => { e.preventDefault(); go(el.dataset.go); }));
  app.querySelector('#nickname-form')?.addEventListener('submit', e => { e.preventDefault(); state.nickname = new FormData(e.currentTarget).get('nickname').trim(); go('home'); });
  app.querySelector('#join-form')?.addEventListener('submit', e => { e.preventDefault(); state.room = String(new FormData(e.currentTarget).get('room')).toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 4) || 'POTATO'; state.joined = true; go('lobby'); });
  app.querySelectorAll('[data-action]').forEach(el => el.addEventListener('click', () => act(el.dataset.action)));
  if (state.screen === 'game') startGame();
}
function go(screen) { if (screen !== 'game') stopCamera(); state.screen = screen; if (screen === 'game') state.game = resetGame(); render(); window.scrollTo(0, 0); }
function act(action) {
  if (action === 'create-room') { state.room = Math.random().toString(36).slice(2, 6).toUpperCase(); state.joined = false; state.ready = false; go('lobby'); }
  if (action === 'opponent') { state.joined = true; render(); }
  if (action === 'ready') { state.ready = !state.ready; render(); }
  if (action === 'start') go('game');
  if (action === 'finish') go('result');
  if (action === 'camera') toggleCamera();
  if (action === 'again') { state.joined = true; state.ready = true; go('lobby'); }
  if (action === 'copy') { navigator.clipboard?.writeText(state.room); const button = app.querySelector('.copy-code'); if (button) { button.innerHTML = `${state.room}<span>✓</span>`; setTimeout(() => render(), 1000); } }
  if (action === 'leaderboard') alert('Таблица лидеров появится в следующей версии прототипа.');
}
render();

function resetGame() {
  return {
    players: { self: { x: .19, y: .5, vx: 0, vy: 0 }, opponent: { x: .81, y: .5, vx: 0, vy: 0 } },
    potato: { x: .5, y: .5, vx: .31, vy: -.18 }, scores: { self: 0, opponent: 0 },
    lastTime: 0, lastHit: { self: 0, opponent: 0 }, respawnUntil: 0,
  };
}

async function toggleCamera() {
  state.cameraError = '';
  if (state.cameraStream) {
    stopCamera();
    render();
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia) {
    state.cameraError = 'Камера недоступна. Открой прототип через localhost или HTTPS.';
    render();
    return;
  }
  try {
    state.cameraStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' }, audio: false });
    if (state.screen !== 'game') { stopCamera(); return; }
    const video = app.querySelector('.camera-video');
    if (video) { video.srcObject = state.cameraStream; video.play().catch(() => {}); }
    app.querySelector('[data-action="camera"]').textContent = 'Выключить веб-камеру';
    app.querySelector('.player-token[data-player="self"]').classList.add('camera-active');
  } catch (error) {
    state.cameraError = error.name === 'NotAllowedError' ? 'Нет разрешения на камеру. Разреши доступ в настройках браузера.' : 'Не удалось включить камеру. Проверь, что она подключена и не занята другим приложением.';
    const message = app.querySelector('.camera-error');
    if (message) message.textContent = state.cameraError;
  }
}

function stopCamera() {
  state.cameraStream?.getTracks().forEach(track => track.stop());
  state.cameraStream = null;
}

function startGame() {
  const arena = app.querySelector('.arena');
  const potatoEl = app.querySelector('#potato');
  const scoreSelf = app.querySelector('#self-score');
  const scoreOpponent = app.querySelector('#opponent-score');
  const pieces = [...app.querySelectorAll('.player-token')];
  let dragging = false;
  let previousPointer = null;
  const game = state.game;

  const placePlayer = (player, x, y) => {
    const tokenRadius = .065;
    const radius = .5 - tokenRadius;
    x = player === 'self' ? Math.min(x, .5 - tokenRadius) : Math.max(x, .5 + tokenRadius);
    const dx = x - .5;
    const maxY = Math.sqrt(Math.max(0, radius * radius - dx * dx));
    y = Math.max(.5 - maxY, Math.min(.5 + maxY, y));
    const p = game.players[player];
    p.vx = (x - p.x) / Math.max(.012, performance.now() / 1000 - (p.movedAt || 0));
    p.vy = (y - p.y) / Math.max(.012, performance.now() / 1000 - (p.movedAt || 0));
    p.x = x; p.y = y; p.movedAt = performance.now() / 1000;
    const el = app.querySelector(`[data-player="${player}"]`);
    el.style.left = `${x * 100}%`; el.style.top = `${y * 100}%`;
  };

  for (const piece of pieces) {
    piece.addEventListener('pointerdown', (event) => {
      if (piece.dataset.player !== 'self') return;
      event.preventDefault(); dragging = true; previousPointer = performance.now();
      piece.setPointerCapture(event.pointerId);
      piece.classList.add('dragging');
    });
    piece.addEventListener('pointermove', (event) => {
      if (!dragging || piece.dataset.player !== 'self') return;
      const rect = arena.getBoundingClientRect();
      const x = (event.clientX - rect.left) / rect.width;
      const y = (event.clientY - rect.top) / rect.height;
      placePlayer('self', x, y);
      previousPointer = performance.now();
    });
    const endDrag = () => { dragging = false; piece.classList.remove('dragging'); };
    piece.addEventListener('pointerup', endDrag);
    piece.addEventListener('pointercancel', endDrag);
  }

  function frame(now) {
    const dt = Math.min(.032, Math.max(0, (now - (game.lastTime || now)) / 1000));
    game.lastTime = now;
    if (now >= game.respawnUntil) {
      const ball = game.potato;
      ball.x += ball.vx * dt; ball.y += ball.vy * dt;
      for (const player of ['self', 'opponent']) {
        const p = game.players[player];
        const dx = ball.x - p.x, dy = ball.y - p.y;
        const distance = Math.hypot(dx, dy);
        const minDistance = .065 + .035;
        if (distance < minDistance && now - game.lastHit[player] > 180) {
          const nx = dx / (distance || 1), ny = dy / (distance || 1);
          const dot = ball.vx * nx + ball.vy * ny;
          ball.vx -= 2 * dot * nx; ball.vy -= 2 * dot * ny;
          const playerMotion = p.vx * nx + p.vy * ny;
          ball.vx += nx * Math.max(0, playerMotion) * .6;
          ball.vy += ny * Math.max(0, playerMotion) * .6;
          const speed = Math.hypot(ball.vx, ball.vy);
          if (speed < .32) { ball.vx = nx * .32; ball.vy = ny * .32; }
          const cap = 1.15, capped = Math.min(cap, Math.hypot(ball.vx, ball.vy));
          ball.vx *= capped / Math.hypot(ball.vx, ball.vy); ball.vy *= capped / Math.hypot(ball.vx, ball.vy);
          game.lastHit[player] = now;
        }
      }
      const dx = ball.x - .5, dy = ball.y - .5, distance = Math.hypot(dx, dy), wall = .465;
      if (distance >= wall) {
        const nx = dx / distance, ny = dy / distance;
        // The two goal openings sit at the outer edge of each player's side.
        const goal = Math.abs(ny) < .22 && (nx < -.94 || nx > .94);
        if (goal) {
          const conceded = nx < 0 ? 'self' : 'opponent';
          game.scores[conceded] += 1;
          scoreSelf.textContent = game.scores.self; scoreOpponent.textContent = game.scores.opponent;
          game.respawnUntil = now + 800;
          ball.x = .5; ball.y = .5; ball.vx = (Math.random() > .5 ? 1 : -1) * .29; ball.vy = (Math.random() - .5) * .32;
        } else {
          const dot = ball.vx * nx + ball.vy * ny;
          if (dot > 0) { ball.vx -= 2 * dot * nx; ball.vy -= 2 * dot * ny; }
          ball.x = .5 + nx * wall; ball.y = .5 + ny * wall;
        }
      }
    }
    potatoEl.style.left = `${game.potato.x * 100}%`; potatoEl.style.top = `${game.potato.y * 100}%`;
    gameFrame = requestAnimationFrame(frame);
  }
  gameFrame = requestAnimationFrame(frame);
}
