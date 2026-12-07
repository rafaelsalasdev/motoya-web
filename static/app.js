/* MotoYa Web - lógica de la interfaz (JavaScript puro, sin frameworks). */

const state = {
  user: null,
  zones: [],
  fares: [],
  conductors: [],
  rides: [],
  metrics: null,
  ratingDraft: 0,
  adminTab: 'drivers',
};

const app = document.getElementById('app');
const topbarRight = document.getElementById('topbar-right');
const toastEl = document.getElementById('toast');

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[ch]);
}

function money(value) {
  return `Bs ${Number(value).toFixed(1)}`;
}

function stars(value) {
  const n = Math.round(Number(value) || 0);
  return `<span class="stars" aria-label="${n} de 5">${'★'.repeat(n)}${'☆'.repeat(5 - n)}</span>`;
}

function badge(text, extra = '') {
  return `<span class="badge ${extra}">${esc(text)}</span>`;
}

let toastTimer = null;
function toast(message, isError = false) {
  toastEl.textContent = message;
  toastEl.className = `toast show${isError ? ' error' : ''}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toastEl.className = 'toast'; }, 3200);
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Error ${response.status}`);
  return data;
}

async function refresh() {
  const boot = await api('/api/bootstrap');
  state.user = boot.user;
  state.zones = boot.zones;
  state.fares = boot.fares;
  state.conductors = boot.conductors;

  if (state.user) {
    const ridesData = await api('/api/rides');
    state.rides = ridesData.rides;
    state.metrics = state.user.role === 'admin'
      ? await api('/api/admin/metrics')
      : null;
  } else {
    state.rides = [];
    state.metrics = null;
  }
  render();
}

function fareBetween(origin, destination) {
  if (!origin || !destination) return 0;
  const found = state.fares.find(
    (f) => f.origin_zone === origin && f.destination_zone === destination
  );
  return found ? found.price : 0;
}

function zoneOptions(selected = '') {
  return state.zones.map((z) => (
    `<option value="${esc(z)}" ${z === selected ? 'selected' : ''}>${esc(z)}</option>`
  )).join('');
}

function statusBadge(status) {
  return `<span class="badge status ${esc(status)}">${esc(status)}</span>`;
}

function driverBlock(driver, compact = false) {
  if (!driver) return '<p class="muted">Sin conductor asignado</p>';
  return `
    <div class="driver">
      <img src="${esc(driver.photo_url)}" alt="Foto de ${esc(driver.name)}">
      <div class="driver-info">
        <div class="driver-name">${esc(driver.name)}</div>
        <div class="driver-meta">Placa <strong>${esc(driver.plate)}</strong> · ${stars(driver.rating)} ${Number(driver.rating).toFixed(1)}</div>
        <div class="badges">
          ${driver.plan === 'pro' ? badge('Conductor Pro', 'pro') : badge('Básico', 'basic')}
          ${driver.verified ? badge('✓ Verificado', 'verified') : ''}
        </div>
      </div>
      ${compact ? '' : `<div>${statusBadge('asignado')}</div>`}
    </div>`;
}

function tripCard(ride, view) {
  const c = ride.conductor;
  const wa = ride.whatsapp_url;
  const isPassenger = view === 'passenger';
  const isDriver = view === 'driver';

  let actions = '';
  if (isPassenger) {
    if (ride.status === 'pending') {
      actions += `<button class="btn small dark" data-action="confirm-ride" data-id="${ride.id}">Confirmar por WhatsApp</button>`;
    }
    if (['pending', 'confirmed'].includes(ride.status)) {
      actions += `<button class="btn small ghost" data-action="complete-ride" data-id="${ride.id}">Ya llegué a destino</button>`;
    }
    if (['confirmed', 'completed'].includes(ride.status)) {
      actions += `<button class="btn small green" data-action="show-rating" data-id="${ride.id}">Calificar viaje</button>`;
    }
  }
  if (isDriver) {
    if (ride.status === 'pending') {
      actions += `<button class="btn small green" data-action="confirm-ride" data-id="${ride.id}">Aceptar pedido</button>`;
    }
    if (['pending', 'confirmed'].includes(ride.status)) {
      actions += `<button class="btn small dark" data-action="complete-ride" data-id="${ride.id}">Marcar completado</button>`;
    }
  }

  let ratingBlock = '';
  if (state.ratingDraft === ride.id) {
    const chosen = state.ratingDraftStars || 0;
    ratingBlock = `
      <div style="margin-top:12px;border-top:1px dashed var(--line);padding-top:12px">
        <strong>¿Cómo fue el viaje?</strong>
        <div class="stars-input">
          ${[1, 2, 3, 4, 5].map((n) => (
            `<button class="star-btn ${n <= chosen ? 'on' : ''}" data-action="pick-star" data-star="${n}" aria-label="${n} estrellas">★</button>`
          )).join('')}
        </div>
        <input type="text" id="rating-comment" placeholder="Comentario (opcional)" maxlength="300">
        <button class="btn small green" data-action="save-rating" data-id="${ride.id}">Enviar calificación</button>
      </div>`;
  } else if (ride.stars) {
    ratingBlock = `<div style="margin-top:8px">${stars(ride.stars)} <span class="muted">${esc(ride.rating_comment || '')}</span></div>`;
  }

  return `
    <div class="trip">
      <div class="trip-head">
        <strong>#${ride.id}</strong>
        ${statusBadge(ride.status)}
      </div>
      <div class="trip-route">${esc(ride.origin_zone)} <span>→</span> ${esc(ride.destination_zone)}</div>
      <div class="driver-meta">Tarifa fija: <span class="trip-fare">${money(ride.fare)}</span> · ${esc(new Date(ride.created_at).toLocaleString('es-BO'))}</div>
      ${driverBlock(c, true)}
      ${wa && isPassenger ? `<a class="btn small ghost" href="${esc(wa)}" target="_blank" rel="noopener">Abrir WhatsApp</a>` : ''}
      <div class="trip-actions">${actions}</div>
      ${ratingBlock}
    </div>`;
}

function renderLogin() {
  topbarRight.innerHTML = '<span class="role-pill">Demo · Bs 0</span>';
  app.innerHTML = `
    <div class="login-wrap">
      <div class="card">
        <h1>Bienvenido a MotoYa</h1>
        <p class="muted">Pide un mototaxi en Trinidad con precio claro y conductor verificado.</p>
        <div class="login-form">
          <label for="username">Usuario</label>
          <input type="text" id="username" placeholder="pasajero1" autocomplete="username">
          <label for="password">Contraseña</label>
          <input type="password" id="password" placeholder="demo123" autocomplete="current-password">
          <button class="btn primary" data-action="login">Entrar a MotoYa</button>
        </div>
        <div class="quick">
          <h3>Accesos rápidos de demostración</h3>
          <div class="quick-grid">
            <button class="btn ghost" data-action="quick-login" data-user="pasajero1">Pasajero</button>
            <button class="btn ghost" data-action="quick-login" data-user="juan">Conductor</button>
            <button class="btn ghost" data-action="quick-login" data-user="admin">Administración</button>
          </div>
          <p class="muted" style="margin:12px 0 0;font-size:12px">Clave para todos: <strong>demo123</strong></p>
        </div>
      </div>
    </div>`;
}

function renderPassenger() {
  const active = state.rides.filter((r) => ['pending', 'confirmed', 'completed'].includes(r.status));
  const history = state.rides.filter((r) => r.status === 'rated');
  const origin = state.zones[0] || '';
  const destination = state.zones[1] || origin;
  const previewFare = fareBetween(origin, destination);

  app.innerHTML = `
    <section class="hero">
      <div>
        <p class="eyebrow">Trinidad · Beni · Bolivia</p>
        <h1>Pide tu moto en 3 toques</h1>
        <p>Elige origen y destino, confirma por WhatsApp y sube sabiendo quién te recoge: foto, placa y calificación antes del viaje.</p>
      </div>
      <div class="hero-card">
        <div class="step"><span class="num">1</span> Elige origen y destino</div>
        <div class="step"><span class="num">2</span> Toca “Pedir moto”</div>
        <div class="step"><span class="num">3</span> Confirma por WhatsApp</div>
      </div>
    </section>

    <div class="grid">
      <section class="card">
        <h2>Pedir moto</h2>
        <label for="origin">Origen</label>
        <select id="origin">${zoneOptions(origin)}</select>
        <label for="destination">Destino</label>
        <select id="destination">${zoneOptions(destination)}</select>
        <div class="fare-box">
          <span>Tarifa fija por zona</span>
          <strong id="fare-value">${money(previewFare)}</strong>
        </div>
        <button class="btn primary" data-action="request-ride">Pedir moto</button>
      </section>

      <section class="card">
        <h2>Tu viaje activo</h2>
        ${active.length ? active.map((r) => tripCard(r, 'passenger')).join('') : `
          <div class="empty">Todavía no tienes un viaje activo.<br>Elige tu ruta y toca “Pedir moto”.</div>`}
      </section>
    </div>

    <section class="card">
      <h2>Historial de viajes</h2>
      ${history.length ? `<div class="table-wrap"><table>
        <thead><tr><th>Viaje</th><th>Ruta</th><th>Conductor</th><th>Tarifa</th><th>Calificación</th></tr></thead>
        <tbody>${history.map((r) => `<tr>
          <td>#${r.id}</td>
          <td>${esc(r.origin_zone)} → ${esc(r.destination_zone)}</td>
          <td>${esc(r.conductor ? r.conductor.name : '-')}</td>
          <td>${money(r.fare)}</td>
          <td>${stars(r.stars)}</td>
        </tr>`).join('')}</tbody>
      </table></div>` : '<div class="empty">Aún no hay viajes calificados.</div>'}
    </section>`;
}

function renderDriver() {
  const mine = state.rides.filter((r) => r.conductor && r.conductor.id === state.user.conductor_id);
  const me = state.conductors.find((c) => c.id === state.user.conductor_id);

  app.innerHTML = `
    <section class="hero">
      <div>
        <p class="eyebrow">Panel del conductor</p>
        <h1>Hola, ${esc(state.user.display_name)}</h1>
        <p>Aquí ves los pedidos asignados. Acepta el viaje, complétalo y el pasajero podrá calificarte para generar confianza.</p>
      </div>
      <div class="hero-card">
        ${me ? driverBlock({ ...me, verified: me.verified, plan: me.plan }, true) : ''}
        <div class="step"><span class="num">★</span> Calificación actual: <strong>${me ? Number(me.rating).toFixed(1) : '-'}</strong></div>
        <div class="step"><span class="num">${me && me.plan === 'pro' ? 'P' : 'B'}</span> Plan ${me ? esc(me.plan.toUpperCase()) : '-'} ${me && me.plan === 'pro' ? '· prioridad en pedidos' : ''}</div>
      </div>
    </section>

    ${me && me.plan === 'basic' ? `
      <div class="card" style="margin-bottom:20px;border-left:4px solid var(--yellow-dark)">
        <h3>Sube a Conductor Pro</h3>
        <p class="muted">Bs 10 por semana: más pedidos, prioridad en la asignación y distintivo de verificado. Solicítalo a la administración.</p>
      </div>` : ''}

    <section class="card">
      <h2>Mis pedidos</h2>
      ${mine.length ? mine.map((r) => tripCard(r, 'driver')).join('') : '<div class="empty">Todavía no te asignaron pedidos.</div>'}
    </section>`;
}

function renderAdmin() {
  const m = state.metrics || {};
  const tab = state.adminTab;

  app.innerHTML = `
    <section class="hero">
      <div>
        <p class="eyebrow">Administración MotoYa</p>
        <h1>Control del piloto</h1>
        <p>Viajes, conductores, calificaciones e ingresos del plan Conductor Pro en un solo lugar.</p>
      </div>
      <div class="hero-card">
        <div class="step"><span class="num">✓</span> Conductores verificados: <strong>${m.verified_drivers || 0}</strong></div>
        <div class="step"><span class="num">P</span> Conductores Pro: <strong>${m.pro_drivers || 0}</strong></div>
      </div>
    </section>

    <div class="grid four" style="margin-bottom:20px">
      <div class="card metric"><div class="value">${m.total_rides || 0}</div><div class="label">Viajes totales</div></div>
      <div class="card metric"><div class="value">${Number(m.avg_rating || 0).toFixed(1)}</div><div class="label">Calificación promedio</div></div>
      <div class="card metric"><div class="value">${money(m.weekly_revenue || 0)}</div><div class="label">Ingresos Pro (7 días)</div></div>
      <div class="card metric"><div class="value">${m.confirmation_rate || 0}%</div><div class="label">Pedidos confirmados</div></div>
    </div>

    <div style="margin-bottom:14px">
      <button class="btn small ${tab === 'drivers' ? 'dark' : 'ghost'}" data-action="admin-tab" data-tab="drivers">Conductores</button>
      <button class="btn small ${tab === 'rides' ? 'dark' : 'ghost'}" data-action="admin-tab" data-tab="rides">Viajes</button>
      <button class="btn small ${tab === 'metrics' ? 'dark' : 'ghost'}" data-action="admin-tab" data-tab="metrics">Métricas técnicas</button>
    </div>

    ${tab === 'drivers' ? `
      <section class="card">
        <h2>Conductores del piloto</h2>
        <div class="table-wrap"><table>
          <thead><tr><th>Conductor</th><th>Placa</th><th>Zona</th><th>Rating</th><th>Plan</th><th>Verificación</th><th>Acciones</th></tr></thead>
          <tbody>${state.conductors.map((c) => `<tr>
            <td><div class="driver" style="padding:4px 0"><img src="${esc(c.photo_url)}" alt="" style="width:34px;height:34px"><span class="driver-name">${esc(c.name)}</span></div></td>
            <td>${esc(c.plate)}</td>
            <td>${esc(c.zone)}</td>
            <td>${stars(c.rating)} ${Number(c.rating).toFixed(1)}</td>
            <td>${badge(c.plan, c.plan === 'pro' ? 'pro' : 'basic')}</td>
            <td>${c.verified ? badge('✓ Verificado', 'verified') : badge('Pendiente', 'status')}</td>
            <td>
              ${!c.verified ? `<button class="btn small green" data-action="verify-driver" data-id="${c.id}">Verificar</button>` : ''}
              ${c.plan === 'basic'
                ? `<button class="btn small dark" data-action="set-plan" data-id="${c.id}" data-plan="pro">Hacer Pro</button>`
                : `<button class="btn small ghost" data-action="set-plan" data-id="${c.id}" data-plan="basic">Quitar Pro</button>`}
            </td>
          </tr>`).join('')}</tbody>
        </table></div>
      </section>` : ''}

    ${tab === 'rides' ? `
      <section class="card">
        <h2>Todos los viajes</h2>
        <div class="table-wrap"><table>
          <thead><tr><th>#</th><th>Pasajero</th><th>Ruta</th><th>Conductor</th><th>Tarifa</th><th>Estado</th><th>Estrellas</th></tr></thead>
          <tbody>${state.rides.map((r) => `<tr>
            <td>#${r.id}</td>
            <td>${esc(r.passenger_name)}</td>
            <td>${esc(r.origin_zone)} → ${esc(r.destination_zone)}</td>
            <td>${esc(r.conductor ? r.conductor.name : '-')}</td>
            <td>${money(r.fare)}</td>
            <td>${statusBadge(r.status)}</td>
            <td>${r.stars ? stars(r.stars) : '-'}</td>
          </tr>`).join('')}</tbody>
        </table></div>
      </section>` : ''}

    ${tab === 'metrics' ? `
      <div class="grid three">
        <div class="card metric"><div class="value">${m.confirmation_rate || 0}%</div><div class="label">Confirmación de pedidos</div></div>
        <div class="card metric"><div class="value">${m.avg_confirm_seconds || 0}s</div><div class="label">Tiempo medio de confirmación</div></div>
        <div class="card metric"><div class="value">${m.rides_today || 0}</div><div class="label">Viajes hoy</div></div>
        <div class="card metric"><div class="value">${m.active_drivers || 0}</div><div class="label">Conductores activos</div></div>
        <div class="card metric"><div class="value">${m.ratings_count || 0}</div><div class="label">Calificaciones</div></div>
        <div class="card metric"><div class="value">${money(m.weekly_revenue || 0)}</div><div class="label">Suscripciones semanales</div></div>
      </div>` : ''}`;
}

function render() {
  if (!state.user) {
    renderLogin();
    return;
  }
  topbarRight.innerHTML = `
    <span>${esc(state.user.display_name)}</span>
    <span class="role-pill">${esc(state.user.role_label)}</span>
    <button class="btn small ghost" data-action="logout">Salir</button>`;

  if (state.user.role === 'passenger') renderPassenger();
  else if (state.user.role === 'driver') renderDriver();
  else renderAdmin();
}

document.addEventListener('change', (event) => {
  if (event.target.id === 'origin' || event.target.id === 'destination') {
    const origin = document.getElementById('origin').value;
    const destination = document.getElementById('destination').value;
    const value = document.getElementById('fare-value');
    if (value) value.textContent = money(fareBetween(origin, destination));
  }
});

document.addEventListener('click', async (event) => {
  const btn = event.target.closest('[data-action]');
  if (!btn) return;
  const action = btn.dataset.action;

  try {
    if (action === 'quick-login') {
      document.getElementById('username').value = btn.dataset.user;
      document.getElementById('password').value = 'demo123';
      await login();
    } else if (action === 'login') {
      await login();
    } else if (action === 'logout') {
      await api('/api/logout', { method: 'POST' });
      state.ratingDraft = 0;
      await refresh();
      toast('Sesión cerrada');
    } else if (action === 'request-ride') {
      const origin = document.getElementById('origin').value;
      const destination = document.getElementById('destination').value;
      if (!origin || !destination) throw new Error('Elige origen y destino');
      const data = await api('/api/rides', {
        method: 'POST',
        body: JSON.stringify({ origin_zone: origin, destination_zone: destination }),
      });
      await refresh();
      toast(`Conductor asignado: ${data.ride.conductor.name}. Tarifa ${money(data.ride.fare)}`);
    } else if (action === 'confirm-ride') {
      const data = await api(`/api/rides/${btn.dataset.id}/confirm`, { method: 'POST' });
      await refresh();
      if (state.user.role === 'passenger' && data.ride.whatsapp_url) {
        window.open(data.ride.whatsapp_url, '_blank', 'noopener');
      }
      toast('Viaje confirmado');
    } else if (action === 'complete-ride') {
      await api(`/api/rides/${btn.dataset.id}/complete`, { method: 'POST' });
      await refresh();
      toast('Viaje marcado como completado');
    } else if (action === 'show-rating') {
      state.ratingDraft = Number(btn.dataset.id);
      state.ratingDraftStars = 0;
      render();
    } else if (action === 'pick-star') {
      state.ratingDraftStars = Number(btn.dataset.star);
      render();
    } else if (action === 'save-rating') {
      const commentEl = document.getElementById('rating-comment');
      await api(`/api/rides/${btn.dataset.id}/rate`, {
        method: 'POST',
        body: JSON.stringify({
          stars: state.ratingDraftStars || 5,
          comment: commentEl ? commentEl.value : '',
        }),
      });
      state.ratingDraft = 0;
      await refresh();
      toast('¡Gracias! Tu calificación ayuda a otros pasajeros');
    } else if (action === 'verify-driver') {
      await api(`/api/conductors/${btn.dataset.id}/verify`, { method: 'POST' });
      await refresh();
      toast('Conductor verificado');
    } else if (action === 'set-plan') {
      await api(`/api/conductors/${btn.dataset.id}/plan`, {
        method: 'POST',
        body: JSON.stringify({ plan: btn.dataset.plan }),
      });
      await refresh();
      toast(`Plan actualizado a ${btn.dataset.plan.toUpperCase()}`);
    } else if (action === 'admin-tab') {
      state.adminTab = btn.dataset.tab;
      render();
    }
  } catch (error) {
    toast(error.message, true);
  }
});

async function login() {
  const username = document.getElementById('username').value.trim();
  const password = document.getElementById('password').value;
  await api('/api/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  });
  state.ratingDraft = 0;
  await refresh();
  toast(`¡Hola, ${state.user.display_name}!`);
}

refresh().catch((error) => {
  app.innerHTML = `<div class="card" style="max-width:560px;margin:60px auto;text-align:center">
    <h2>No se pudo cargar MotoYa</h2>
    <p class="muted">${esc(error.message)}</p>
    <p class="muted">Verifica que el servidor esté corriendo con <code>python app.py</code>.</p>
  </div>`;
});
