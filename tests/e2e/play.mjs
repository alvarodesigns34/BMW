// End-to-end test: launches the real web app in Chromium and exercises every
// control, camera, collision/reset, lap timing and the settings UI.
// Usage: node tests/e2e/play.mjs [--url http://localhost:8080/] [--shots docs/screenshots]
// Starts its own static server when no --url is given.
import { createRequire } from 'node:module';
import { spawn } from 'node:child_process';
import { mkdirSync, existsSync } from 'node:fs';
import assert from 'node:assert/strict';

const require = createRequire(import.meta.url);
let chromium;
try { ({ chromium } = require('playwright')); } catch { ({ chromium } = require('/opt/node22/lib/node_modules/playwright')); }

const args = process.argv.slice(2);
const opt = (k, d) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : d; };
const SHOTS = opt('--shots', 'docs/screenshots');
let url = opt('--url', null);
mkdirSync(SHOTS, { recursive: true });

let server;
if (!url) {
  server = spawn(process.execPath, ['tools/serve.mjs', 'web', '8137'], { stdio: 'ignore' });
  url = 'http://localhost:8137/';
  await new Promise((r) => setTimeout(r, 600));
}

const results = [];
const check = (name, ok, info = '') => { results.push({ name, ok, info }); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${info ? '  — ' + info : ''}`); };

const browser = await chromium.launch({
  args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--autoplay-policy=no-user-gesture-required'],
});
const page = await browser.newPage({ viewport: { width: 1600, height: 900 } });
const errors = [];
page.on('pageerror', (e) => errors.push(e.message));
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });

const sim = (fn, arg) => page.evaluate(fn, arg);
const tele = () => sim(() => window.__sim.api.telemetry());
const wait = (ms) => page.waitForTimeout(ms);
// wait for simulated (not wall-clock) time: software GL can run far below real time
const simWait = async (seconds) => {
  const t0 = await sim(() => window.__sim.simTime);
  await page.waitForFunction((t) => window.__sim.simTime >= t, t0 + seconds, { timeout: 600000, polling: 50 });
};
const shot = (name) => page.screenshot({ path: `${SHOTS}/${name}.png` });

try {
  const t0 = Date.now();
  await page.goto(url, { waitUntil: 'load' });
  await page.waitForFunction(() => window.__sim && window.__sim.state === 'menu', null, { timeout: 180000 });
  check('loads assets and reaches the start screen', true, `${((Date.now() - t0) / 1000).toFixed(1)} s`);
  await wait(800);
  await shot('01_start_screen');

  // ---- settings: re-bind the camera key to V, then restore
  await page.click('#btn-settings');
  await wait(300);
  await shot('02_settings');
  const camRow = await page.$$('#bindings tr');
  const camBtn = await camRow[7].$('button');
  await camBtn.click();
  await page.keyboard.press('KeyV');
  const bound = await sim(() => window.__sim.input.bindings.camera);
  check('controls can be re-bound (camera -> V)', bound.includes('KeyV'), JSON.stringify(bound));
  await page.click('#btn-reset-keys');
  const restored = await sim(() => window.__sim.input.bindings.camera);
  check('key bindings can be restored', restored.includes('KeyC') && !restored.includes('KeyV'));
  await page.click('#btn-close-settings');

  // ---- gallery
  await page.click('#btn-gallery');
  await wait(1200);
  const imgs = await page.$$eval('#thumbs img', (a) => a.filter((i) => i.complete && i.naturalWidth > 0).length);
  check('render gallery shows the Cycles renders', imgs === 6, `${imgs} images`);
  await shot('03_gallery');
  await page.click('#btn-close-gallery');

  // ---- start: countdown with start lights
  await page.click('#btn-play');
  await wait(2600);
  const st = await sim(() => window.__sim.state);
  check('start sequence (countdown) runs', st === 'countdown', st);
  await shot('04_start_lights');
  await page.keyboard.down('KeyW');
  await wait(400);
  const revving = (await tele()).rpm;
  await page.keyboard.up('KeyW');
  check('engine revs on the grid before lights out', revving > 3000, `${revving.toFixed(0)} rpm`);
  await sim(() => window.__sim.api.skipCountdown());
  await page.waitForFunction(() => window.__sim.state === 'race', null, { timeout: 10000 });
  await page.focus('#view');

  // ---- throttle
  await page.keyboard.down('KeyW');
  await simWait(3.5);
  let t = await tele();
  check('W accelerates', t.speedKmh > 25, `${t.speedKmh.toFixed(1)} km/h, ${t.rpm.toFixed(0)} rpm`);
  // ---- gear up (Shift) / down (Ctrl)
  const g1 = t.gear;
  await page.keyboard.press('ShiftLeft');
  await simWait(0.3);
  t = await tele();
  check('Shift changes up', t.gear === g1 + 1, `${g1} -> ${t.gear}`);
  await page.keyboard.press('KeyE');
  await simWait(0.3);
  const g3 = (await tele()).gear;
  await page.keyboard.press('ControlLeft');
  await simWait(0.3);
  t = await tele();
  check('Ctrl changes down', t.gear === g3 - 1, `${g3} -> ${t.gear}`);
  await simWait(1.5);
  await page.keyboard.up('KeyW');
  await shot('05_chase_camera');

  // ---- steering: A leans left (+), D leans right (-); each from upright at 80 km/h on the straight
  await sim(() => window.__sim.api.teleport(window.__sim.track.startIndex + 40, 0, 0, 80));
  await page.keyboard.down('KeyA');
  await simWait(0.6);
  const leanL = (await tele()).leanDeg;
  await shot('06_leaning');
  await page.keyboard.up('KeyA');
  await sim(() => window.__sim.api.teleport(window.__sim.track.startIndex + 40, 0, 0, 80));
  await page.keyboard.down('KeyD');
  await simWait(0.6);
  const leanR = (await tele()).leanDeg;
  await page.keyboard.up('KeyD');
  check('A steers / leans left', leanL > 3, `${leanL.toFixed(1)}°`);
  check('D steers / leans right', leanR < -3, `${leanR.toFixed(1)}°`);

  // ---- brakes (front lever, then rear pedal / additional brake), upright at 100 km/h
  await sim(() => window.__sim.api.teleport(window.__sim.track.startIndex + 40, 0, 0, 100));
  let v0 = (await tele()).speedKmh;
  await page.keyboard.down('KeyS');
  await simWait(0.8);
  t = await tele();
  await page.keyboard.up('KeyS');
  check('S applies the front brake', t.brakeF > 0.5 && t.speedKmh < v0 - 10, `${v0.toFixed(0)} -> ${t.speedKmh.toFixed(0)} km/h`);
  await sim(() => window.__sim.api.teleport(window.__sim.track.startIndex + 40, 0, 0, 100));
  v0 = (await tele()).speedKmh;
  await page.keyboard.down('Space');
  await simWait(0.8);
  t = await tele();
  await page.keyboard.up('Space');
  check('Space applies the rear / additional brake', t.brakeR > 0.5 && t.speedKmh < v0 - 5, `${v0.toFixed(0)} -> ${t.speedKmh.toFixed(0)} km/h`);

  // ---- cameras (C cycles through five modes)
  const camNames = [];
  for (let k = 0; k < 5; k++) {
    await page.keyboard.down('KeyW'); await wait(250); await page.keyboard.up('KeyW');
    await page.keyboard.press('KeyC');
    await wait(1100);
    const c = await sim(() => window.__sim.api.camera());
    camNames.push(c.name);
    await shot(`07_camera_${c.mode}`);
  }
  check('C cycles the five cameras', new Set(camNames).size === 5, camNames.join(' | '));

  // ---- telemetry overlay (T) and pause (P)
  await page.keyboard.press('KeyT');
  await wait(400);
  const teleVisible = await page.$eval('#telemetry', (e) => !e.classList.contains('hidden'));
  check('T shows telemetry', teleVisible);
  await shot('08_telemetry');
  await page.keyboard.press('KeyT');
  await page.keyboard.press('KeyP');
  await wait(300);
  check('P pauses', (await sim(() => window.__sim.state)) === 'paused');
  await page.click('#btn-resume');
  check('resume from pause', (await sim(() => window.__sim.state)) === 'race');

  // ---- reset (R)
  await sim(() => window.__sim.api.teleport(500, 9, 0.8, 30));
  await wait(200);
  await page.keyboard.press('KeyR');
  await wait(300);
  const p = await sim(() => window.__sim.api.pos());
  t = await tele();
  check('R resets the bike onto the track', Math.abs(p.d) < 0.6 && t.speedKmh < 1, `d=${p.d.toFixed(2)} m`);

  // ---- collisions: slow contact deflects, fast impact crashes then auto-resets
  await sim(() => window.__sim.api.teleport(200, 0, 0.6, 16));
  const hit1 = await sim(() => new Promise((res) => {
    const g = window.__sim; const t0 = performance.now();
    const iv = setInterval(() => { if (g.bike.collision || performance.now() - t0 > 300000) { clearInterval(iv); res({ hit: !!g.bike.collision, crashed: g.bike.crashed, speed: g.bike.collision?.speed }); } }, 50);
  }));
  check('low-speed barrier contact deflects without a crash', hit1.hit && !hit1.crashed, `normal speed ${hit1.speed?.toFixed(1)} m/s`);
  await shot('09_barrier_contact');
  await sim(() => window.__sim.api.teleport(200, 0, 0.6, 110));
  await page.waitForFunction(() => window.__sim.bike.crashed, null, { timeout: 300000 });
  await wait(600);
  await shot('10_crash');
  check('high-speed impact causes a crash', true, await sim(() => window.__sim.bike.crashReason));
  await page.waitForFunction(() => !window.__sim.bike.crashed, null, { timeout: 300000 });
  check('bike is automatically reset after a crash', true);

  // ---- full laps with the autopilot driving through the same inputs
  await sim(() => { window.__sim.api.teleport((window.__sim.track.startIndex - 40 + window.__sim.track.n) % window.__sim.track.n, 0); window.__sim.laps.reset(); window.__sim.api.setAutopilot(true); });
  const laps = await sim(() => window.__sim.api.fastForward(190));
  check('autopilot completes two valid timed laps in the browser', laps.lap >= 2 && laps.best > 0, `best ${laps.best?.toFixed(3)} s`);
  await sim(() => window.__sim.api.setAutopilot(true));
  await wait(2500);
  await shot('11_autopilot');
  // cinematic camera while the autopilot drives
  while ((await sim(() => window.__sim.api.camera())).mode !== 4) await page.keyboard.press('KeyC');
  await wait(2500);
  await shot('12_cinematic');
  await sim(() => window.__sim.api.setAutopilot(false));

  // ---- performance counters
  const s = await sim(() => window.__sim.api.stats());
  check('render statistics', s.drawCalls > 0, `${s.drawCalls} draw calls, ${(s.triangles / 1e6).toFixed(2)} M triangles, CPU ${s.cpuMs.toFixed(1)} ms/frame, ${s.fps.toFixed(0)} fps (software GL)`);

  // ---- menu again
  await page.keyboard.press('Escape');
  await wait(200);
  await page.click('#btn-menu');
  await wait(1200);
  check('back to the main menu', (await sim(() => window.__sim.state)) === 'menu');

  check('no JavaScript errors', errors.length === 0, errors.slice(0, 3).join(' / '));
} catch (e) {
  check('e2e run', false, e.message);
  await shot('zz_failure').catch(() => {});
} finally {
  await browser.close();
  server?.kill();
}

const failed = results.filter((r) => !r.ok);
// (exit code reflects failures)
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
process.exit(failed.length ? 1 : 0);
