// Entry point: loading, start screen, game state machine and the main loop.
import * as THREE from 'three';
import { World, b2t } from './scene.js';
import { BikeModel } from './bike.js';
import { CameraRig, CAMERA_MODES } from './cameras.js';
import { HUD } from './hud.js';
import { Input, ACTIONS, keyLabel } from './input.js';
import { EngineAudio } from './audio.js';
import { Track } from './sim/track.js';
import { BikePhysics, DT } from './sim/physics.js';
import { Autopilot } from './sim/autopilot.js';
import { LapTimer, formatTime } from './sim/laps.js';
import { SPECS } from './sim/specs.js';

const $ = (id) => document.getElementById(id);
const SETTINGS_KEY = 'm1000rr.settings.v1';
const RENDERS = [
  ['01_front34', 'Delantera 3/4'], ['02_rear34', 'Trasera 3/4'], ['03_side', 'Perfil lateral'],
  ['04_front_close', 'Frontal (faros y winglets)'], ['05_engine', 'Motor y mecánica'], ['06_studio', 'Estudio'],
];

const settings = Object.assign({
  quality: 'high', blur: true, bloom: true, abs: true, dtc: true, wheelie: true, autoshift: false, volume: 0.6,
}, safeJSON(localStorage.getItem(SETTINGS_KEY)));
function safeJSON(s) { try { return JSON.parse(s) || {}; } catch { return {}; } }
function saveSettings() { try { localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings)); } catch { /* ignore */ } }

// pick a sensible default quality for weak devices on first run
if (!localStorage.getItem(SETTINGS_KEY)) {
  const mobile = /Mobi|Android/i.test(navigator.userAgent);
  if (mobile || (navigator.hardwareConcurrency || 8) <= 4) settings.quality = 'medium';
}

const game = {
  state: 'loading',
  world: null, track: null, bike: null, model: null, cams: null, hud: null, laps: null,
  input: new Input(window), audio: new EngineAudio(),
  autopilot: null, autoplay: false,
  acc: 0, lastT: performance.now(), countdown: 0, lightsOut: 0, crashTimer: 0,
  lastShiftT: -1, simTime: 0, frames: 0, prevState: null,
};
window.__sim = game;   // exposed for automated tests and debugging

boot().catch((e) => {
  console.error(e);
  const l = $('btn-play').querySelector('.label');
  l.textContent = 'Error al cargar';
  const msg = document.createElement('p');
  msg.className = 'disclaimer';
  msg.textContent = 'No se pudo iniciar: ' + (e.message || e) + '. Se necesita un navegador con WebGL 2.';
  $('start').querySelector('.start-grid').appendChild(msg);
});

async function boot() {
  const canvas = $('view');
  const gl = canvas.getContext('webgl2');
  if (!gl) throw new Error('WebGL 2 no disponible');
  const world = game.world = new World(canvas, settings.quality);
  world.blurEnabled = settings.blur;
  world.bloomWanted = settings.bloom;
  world.bloom.enabled = settings.bloom && world.q.bloom;

  const progress = { bike: 0, circuit: 0, track: 0 };
  const showProgress = () => {
    const p = (progress.bike * 0.45 + progress.circuit * 0.5 + progress.track * 0.05) * 100;
    $('load-bar').style.width = p.toFixed(0) + '%';
  };
  const onProg = (key) => (e) => { if (e.total) progress[key] = e.loaded / e.total; showProgress(); };
  const [trackData, bikeGltf, circuitGltf, lodGltf] = await Promise.all([
    fetch('assets/track.json').then((r) => { if (!r.ok) throw new Error('track.json ' + r.status); return r.json(); }).then((d) => { progress.track = 1; return d; }),
    world.load('assets/bike.glb', onProg('bike')),
    world.load('assets/circuit.glb', onProg('circuit')),
    world.load('assets/bike_lod.glb').catch(() => null),
  ]);
  const track = game.track = new Track(trackData);
  world.prepareCircuit(circuitGltf);
  game.model = new BikeModel(bikeGltf, world.renderer);
  if (lodGltf) game.model.addLOD(lodGltf, 30);
  world.scene.add(game.model.root);
  game.bike = new BikePhysics(track);
  applyAids();
  game.laps = new LapTimer(track);
  game.cams = new CameraRig(world.camera, track);
  game.hud = new HUD(track);
  game.autopilot = new Autopilot(track);
  parkOnGrid();
  // compile shaders before the first visible frame to avoid hitches
  game.model.update(game.bike, track, 0);
  game.cams.orbit(0, game.model);
  world.followShadow(game.model.root.position);
  await world.renderer.compileAsync(world.scene, world.camera);

  setupUI();
  game.state = 'menu';
  const play = $('btn-play');
  play.disabled = false; play.querySelector('.label').textContent = 'Conducir';
  $('btn-demo').disabled = false;
  requestAnimationFrame(loop);
}

function applyAids() {
  const b = game.bike;
  b.aids.abs = settings.abs; b.aids.dtc = settings.dtc; b.aids.wheelie = settings.wheelie;
}

function parkOnGrid() {
  const T = game.track;
  // pole position box (first grid row, centre slot is offset like the painted boxes)
  const i = (T.startIndex - 6 + T.n) % T.n;
  game.bike.reset(i, -0.9);
  game.laps.reset();
}

// ------------------------------------------------------------------ UI wiring
function setupUI() {
  $('btn-play').addEventListener('click', () => startRace(false));
  $('btn-demo').addEventListener('click', () => startRace(true));
  $('btn-settings').addEventListener('click', () => openPanel('settings'));
  $('btn-gallery').addEventListener('click', () => openPanel('gallery'));
  $('btn-close-settings').addEventListener('click', () => closePanel('settings'));
  $('btn-close-gallery').addEventListener('click', () => closePanel('gallery'));
  $('btn-resume').addEventListener('click', () => togglePause(false));
  $('btn-restart').addEventListener('click', () => { togglePause(false); startRace(game.autoplay, true); });
  $('btn-pause-settings').addEventListener('click', () => openPanel('settings'));
  $('btn-menu').addEventListener('click', backToMenu);

  const q = $('opt-quality'); q.value = settings.quality;
  q.addEventListener('change', () => { settings.quality = q.value; game.world.setQuality(q.value); saveSettings(); });
  const chk = (id, key, fn) => { const e = $(id); e.checked = settings[key]; e.addEventListener('change', () => { settings[key] = e.checked; saveSettings(); fn?.(); }); };
  chk('opt-blur', 'blur', () => { game.world.blurEnabled = settings.blur; });
  chk('opt-bloom', 'bloom', () => { game.world.bloomWanted = settings.bloom; game.world.bloom.enabled = settings.bloom && game.world.q.bloom; });
  chk('opt-abs', 'abs', applyAids); chk('opt-dtc', 'dtc', applyAids); chk('opt-wheelie', 'wheelie', applyAids);
  chk('opt-autoshift', 'autoshift');
  const vol = $('opt-volume'); vol.value = settings.volume;
  game.audio.setVolume(settings.volume);
  vol.addEventListener('input', () => { settings.volume = +vol.value; game.audio.setVolume(settings.volume); saveSettings(); });
  $('btn-reset-keys').addEventListener('click', () => { game.input.resetBindings(); renderBindings(); });
  renderBindings();

  const thumbs = $('thumbs');
  for (const [file, label] of RENDERS) {
    const fig = document.createElement('figure');
    const img = document.createElement('img');
    img.loading = 'lazy'; img.alt = label; img.src = `renders/${file}.jpg`;
    img.addEventListener('click', () => thumbs.classList.toggle('zoom'));
    img.addEventListener('error', () => fig.remove());
    const cap = document.createElement('figcaption'); cap.textContent = label;
    fig.append(img, cap); thumbs.append(fig);
  }

  window.addEventListener('keydown', (e) => {
    if (e.code === 'Escape') {
      if (!$('settings').classList.contains('hidden')) return closePanel('settings');
      if (!$('gallery').classList.contains('hidden')) return closePanel('gallery');
      if (game.state === 'race' || game.state === 'countdown' || game.state === 'demo') togglePause(true);
      else if (game.state === 'paused') togglePause(false);
    }
    if (e.code === 'Enter' && game.state === 'menu' && $('settings').classList.contains('hidden')) startRace(false);
    if (e.code === 'KeyM') game.audio.setMuted(!game.audio.muted);
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && (game.state === 'race' || game.state === 'countdown')) togglePause(true);
  });
}

function renderBindings() {
  const tbl = $('bindings');
  tbl.innerHTML = '';
  const inp = game.input;
  for (const [action, label] of ACTIONS) {
    const tr = document.createElement('tr');
    const td1 = document.createElement('td'); td1.textContent = label;
    const td2 = document.createElement('td');
    const codes = inp.bindings[action] || [];
    for (let slot = 0; slot < Math.max(2, codes.length); slot++) {
      const b = document.createElement('button');
      b.textContent = codes[slot] ? keyLabel(codes[slot]) : '—';
      b.title = 'Pulsa para cambiar';
      b.addEventListener('click', () => {
        b.textContent = '…'; b.classList.add('listening');
        inp.listening = { action, slot, cb: renderBindings };
      });
      td2.appendChild(b);
    }
    tr.append(td1, td2);
    tbl.appendChild(tr);
  }
}

function openPanel(id) { $(id).classList.remove('hidden'); game.input.enabled = false; }
function closePanel(id) { $(id).classList.add('hidden'); game.input.enabled = true; $('view').focus(); }

function fade(on) { $('fade').classList.toggle('on', on); }

async function startRace(autoplay, restart = false) {
  if (game.state === 'loading') return;
  game.audio.start();
  game.autoplay = autoplay;
  if (!restart) {
    $('start').classList.add('leaving');
    setTimeout(() => $('start').classList.add('hidden'), 900);
  }
  fade(true);
  await sleep(restart ? 350 : 500);
  parkOnGrid();
  applyAids();
  game.cams.setMode(autoplay ? 4 : 0);
  if (!autoplay) game.cams.transitionFromCurrent(1.6);
  game.hud.show(true);
  game.hud.setCameraLabel(game.cams.name);
  fade(false);
  $('view').focus();
  // start procedure: five red lights, one per second, then lights out
  game.state = 'countdown';
  game.countdown = 0;
  game.lightsOut = 4.2 + Math.random() * 1.0 + (autoplay ? -1.5 : 0);
}

function togglePause(p) {
  if (p) {
    if (game.state === 'paused') return;
    game.prevState = game.state;
    game.state = 'paused';
    $('pause').classList.remove('hidden');
    game.audio.suspend();
  } else {
    if (game.state !== 'paused') return;
    game.state = game.prevState || 'race';
    $('pause').classList.add('hidden');
    game.audio.resume();
    game.lastT = performance.now();
    $('view').focus();
  }
}

function backToMenu() {
  $('pause').classList.add('hidden');
  game.state = 'menu';
  game.hud.show(false);
  game.hud.startLights(-1);
  game.world.setStartLights(0);
  parkOnGrid();
  const s = $('start');
  s.classList.remove('hidden');
  requestAnimationFrame(() => s.classList.remove('leaving'));
  game.audio.suspend();
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// ------------------------------------------------------------------ main loop
function loop(now) {
  requestAnimationFrame(loop);
  const cpu0 = performance.now();
  try { frame(now); } finally {
    const ms = performance.now() - cpu0;
    game.cpuMs = game.cpuMs == null ? ms : game.cpuMs * 0.95 + ms * 0.05;
  }
}

function frame(now) {
  let dt = (now - game.lastT) / 1000;
  game.lastT = now;
  if (!(dt > 0)) dt = 1 / 60;
  dt = Math.min(dt, 0.1);
  game.frames++;
  const { world, bike, model, cams, hud, track, input } = game;

  if (game.state === 'menu') {
    model.update(bike, track, dt);
    cams.orbit(dt, model);
    world.followShadow(model.root.position);
    world.render(0);
    return;
  }
  if (game.state === 'paused') {
    world.render(0);
    return;
  }

  // ---- edge-triggered actions
  if (input.consume('camera')) { cams.next(); hud.setCameraLabel(cams.name); }
  if (input.consume('telemetry')) hud.toggleTelemetry();
  if (input.consume('pause')) { togglePause(true); return; }
  if (input.consume('reset') && game.state === 'race') resetBike('Reinicio manual');
  cams.lookBack = input.held('look');

  if (game.state === 'countdown') {
    game.countdown += dt;
    const n = Math.min(5, Math.floor(game.countdown));
    if (n !== game._lastLights) { if (n > 0 && n <= 5) game.audio.beep(660, 0.12); game._lastLights = n; }
    hud.startLights(n);
    world.setStartLights(n);
    // free revving against the clutch while waiting
    const ax = game.autoplay ? { throttle: 0.35 } : input.axes();
    bike.engine.rpm += ((SPECS.idleRpm + ax.throttle * 9000) - bike.engine.rpm) * Math.min(1, dt * (ax.throttle > bike.engine.rpm / 15000 ? 6 : 3));
    bike.throttle = ax.throttle;
    if (game.countdown >= game.lightsOut) {
      game.state = game.autoplay ? 'demo' : 'race';
      hud.startLights(0); world.setStartLights(0);
      setTimeout(() => hud.startLights(-1), 900);
      game.audio.beep(1320, 0.3);
      hud.toast(game.autoplay ? 'DEMO' : '¡Salida!', game.autoplay ? 'Esc para salir' : '');
    }
  } else {
    // ---- fixed-step physics
    game.acc += dt;
    let steps = 0;
    while (game.acc >= DT && steps < 40) {
      stepPhysics();
      game.acc -= DT; steps++;
    }
    if (steps >= 40) game.acc = 0;
  }

  // crash handling: auto reset after the slide has stopped
  if (bike.crashed) {
    if (game.crashTimer === 0) {
      hud.toast('CAÍDA', bike.crashReason);
      game.audio.impact(Math.min(2, Math.abs(bike.v) / 15));
      game.laps.invalidate('caída');
    }
    game.crashTimer += dt;
    if (game.crashTimer > 3.2 && Math.abs(bike.v) < 0.5) resetBike(null);
  }

  // lap events
  for (const ev of game.laps.events.splice(0)) {
    if (ev.type === 'lap') {
      hud.lapDone(ev);
      hud.toast(formatTime(ev.time), ev.valid ? (ev.best ? 'Mejor vuelta' : 'Vuelta completada') : 'Vuelta inválida');
    } else if (ev.type === 'invalid') hud.toast('Vuelta inválida', ev.reason, 1.6);
  }

  model.update(bike, track, dt);
  if (model.tftTimer !== undefined) {
    model.tftTimer -= dt;
    if (model.tftTimer <= 0) { model.drawTFT(bike.telemetry(), game.laps); model.tftTimer = 1 / 15; }
  }
  cams.update(dt, bike, model);
  model.setCameraDistance(world.camera.position.distanceTo(model.root.position) * (world.camera.fov / 60));
  world.followShadow(model.root.position);
  hud.update(dt, bike, game.laps, bike.aids, world.stats);
  game.audio.update(bike.telemetry(), bike, dt);
  const kmh = Math.max(0, bike.v) * 3.6;
  const blur = CAMERA_MODES[cams.mode].id === 'cinema' ? 0 : Math.max(0, (kmh - 120) / 200) * 0.045;
  world.render(blur);
}

function stepPhysics() {
  const { bike, input, laps } = game;
  let cmd;
  if (game.autoplay || game.forceAutopilot) {
    cmd = game.autopilot.control(bike, DT);
  } else {
    const ax = input.axes();
    cmd = { throttle: ax.throttle, brake: ax.brake, rear: ax.rear, steer: ax.steer, shift: 0 };
    if (input.consume('shiftUp')) cmd.shift = 1;
    else if (input.consume('shiftDown')) cmd.shift = -1;
    if (settings.autoshift) {
      const r = bike.engine.rpm, g = bike.gearbox.gear;
      if (r > 14400 && g < 6) cmd.shift = 1;
      else if (r < 7500 && g > 1 && bike.engine.rpm * bike.gearbox.ratioOf(g - 1) / bike.gearbox.ratioOf(g) < 13500) cmd.shift = -1;
    }
  }
  if (cmd.shift && game.simTime - game.lastShiftT > 0.2) {
    const before = bike.gearbox.gear;
    if (cmd.shift > 0) bike.shiftUp(); else bike.shiftDown();
    if (bike.gearbox.gear !== before) { game.audio.shift(cmd.shift > 0); game.lastShiftT = game.simTime; }
  }
  const hadCollision = bike.collision;
  bike.step(cmd, DT);
  if (bike.collision && bike.collision !== hadCollision && !bike.crashed) game.audio.impact(Math.min(1, bike.collision.speed / 6) * 0.6);
  laps.update(bike, DT);
  game.simTime += DT;
}

function resetBike(reason) {
  const { bike } = game;
  bike.resetToTrack();
  applyAids();
  game.crashTimer = 0;
  game.laps.invalidate('reinicio');
  game.cams.first = true;
  if (reason) game.hud.toast('Reinicio', reason, 1.2);
}

// convenience for tests: run the simulation headless at a fixed rate
game.api = {
  start: (autoplay) => startRace(autoplay),
  skipCountdown: () => { if (game.state === 'countdown') game.countdown = game.lightsOut; },
  setAutopilot: (on) => { game.forceAutopilot = on; },
  telemetry: () => game.bike.telemetry(),
  pos: () => ({ x: game.bike.x, y: game.bike.y, s: game.bike.proj.s, d: game.bike.proj.d }),
  laps: () => ({ lap: game.laps.lap, best: game.laps.best, last: game.laps.last, running: game.laps.running, time: game.laps.lapTime }),
  camera: () => ({ mode: game.cams.mode, name: game.cams.name, fov: game.world.camera.fov }),
  stats: () => ({ fps: game.hud.fps, cpuMs: game.cpuMs, ...game.world.stats }),
  // advance the simulation without rendering (automated lap tests on slow software GL)
  fastForward: (seconds) => {
    const n = Math.round(seconds / DT);
    for (let k = 0; k < n; k++) {
      stepPhysics();
      if (game.bike.crashed) { game.crashTimer += DT; if (game.crashTimer > 3.2 && Math.abs(game.bike.v) < 0.5) resetBike(null); }
    }
    return game.api.laps();
  },
  teleport: (i, d = 0, psiOffset = 0, kmh = 0) => {
    const b = game.bike; b.reset(i, d); b.psi += psiOffset; b.v = kmh / 3.6;
    if (kmh > 0) { b.engine.engaged = true; b.gearbox.gear = kmh > 100 ? 3 : 2; }
  },
};
