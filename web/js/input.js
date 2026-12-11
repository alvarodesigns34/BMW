// Keyboard (re-bindable, stored in localStorage) and gamepad input.

export const ACTIONS = [
  ['throttle', 'Acelerar'],
  ['brake', 'Freno delantero'],
  ['rear', 'Freno trasero / adicional'],
  ['left', 'Izquierda'],
  ['right', 'Derecha'],
  ['shiftUp', 'Subir marcha'],
  ['shiftDown', 'Bajar marcha'],
  ['camera', 'Cambiar cámara'],
  ['reset', 'Reiniciar moto'],
  ['telemetry', 'Telemetría'],
  ['pause', 'Pausa'],
  ['look', 'Mirar atrás'],
];

export const DEFAULT_BINDINGS = {
  throttle: ['KeyW', 'ArrowUp'],
  brake: ['KeyS', 'ArrowDown'],
  rear: ['Space'],
  left: ['KeyA', 'ArrowLeft'],
  right: ['KeyD', 'ArrowRight'],
  shiftUp: ['ShiftLeft', 'ShiftRight', 'KeyE'],
  shiftDown: ['ControlLeft', 'ControlRight', 'KeyQ'],
  camera: ['KeyC'],
  reset: ['KeyR'],
  telemetry: ['KeyT'],
  pause: ['KeyP'],
  look: ['KeyB'],
};

const STORE = 'm1000rr.bindings.v1';
const EDGE_ACTIONS = new Set(['shiftUp', 'shiftDown', 'camera', 'reset', 'telemetry', 'pause']);

export function keyLabel(code) {
  const map = {
    ArrowUp: '↑', ArrowDown: '↓', ArrowLeft: '←', ArrowRight: '→', Space: 'Espacio',
    ShiftLeft: 'Shift', ShiftRight: 'Shift D', ControlLeft: 'Ctrl', ControlRight: 'Ctrl D',
    AltLeft: 'Alt', AltRight: 'AltGr', Enter: 'Intro', Escape: 'Esc', Tab: 'Tab',
  };
  if (map[code]) return map[code];
  if (code.startsWith('Key')) return code.slice(3);
  if (code.startsWith('Digit')) return code.slice(5);
  if (code.startsWith('Numpad')) return 'Num ' + code.slice(6);
  return code;
}

export class Input {
  constructor(target = window) {
    this.bindings = this.load();
    this.down = new Set();
    this.pressed = new Set();     // edge-triggered actions since the last poll
    this.enabled = true;
    this.listening = null;        // {action, slot, cb} while re-binding
    this.synthetic = null;        // inputs injected by the autopilot / tests
    this.gpPrev = {};
    target.addEventListener('keydown', (e) => this.onKey(e, true));
    target.addEventListener('keyup', (e) => this.onKey(e, false));
    window.addEventListener('blur', () => this.down.clear());
  }

  load() {
    try {
      const s = JSON.parse(localStorage.getItem(STORE));
      if (s && typeof s === 'object') return { ...structuredClone(DEFAULT_BINDINGS), ...s };
    } catch { /* storage unavailable */ }
    return structuredClone(DEFAULT_BINDINGS);
  }

  save() {
    try { localStorage.setItem(STORE, JSON.stringify(this.bindings)); } catch { /* ignore */ }
  }

  resetBindings() { this.bindings = structuredClone(DEFAULT_BINDINGS); this.save(); }

  actionFor(code) {
    const out = [];
    for (const [a, codes] of Object.entries(this.bindings)) if (codes.includes(code)) out.push(a);
    return out;
  }

  onKey(e, isDown) {
    if (this.listening && isDown) {
      e.preventDefault();
      const { action, slot, cb } = this.listening;
      this.listening = null;
      if (e.code !== 'Escape') {
        // a key can only drive one action
        for (const codes of Object.values(this.bindings)) {
          const k = codes.indexOf(e.code);
          if (k >= 0) codes.splice(k, 1);
        }
        const list = this.bindings[action];
        if (slot < list.length) list[slot] = e.code; else list.push(e.code);
        this.save();
      }
      cb?.();
      return;
    }
    const acts = this.actionFor(e.code);
    if (acts.length && this.enabled) {
      // keep the browser from scrolling / opening menus on game keys
      if (!(e.ctrlKey && (e.code === 'KeyW' || e.code === 'KeyR' || e.code === 'KeyT'))) e.preventDefault();
    }
    if (isDown) {
      if (!this.down.has(e.code)) for (const a of acts) if (EDGE_ACTIONS.has(a)) this.pressed.add(a);
      this.down.add(e.code);
    } else {
      this.down.delete(e.code);
    }
  }

  held(action) {
    const codes = this.bindings[action] || [];
    for (const c of codes) if (this.down.has(c)) return true;
    return false;
  }

  consume(action) {
    const had = this.pressed.has(action);
    this.pressed.delete(action);
    return had;
  }

  /** Continuous controls in [0,1] / [-1,1]; merges keyboard and the first gamepad. */
  axes() {
    let throttle = this.held('throttle') ? 1 : 0;
    let brake = this.held('brake') ? 1 : 0;
    let rear = this.held('rear') ? 1 : 0;
    let steer = (this.held('left') ? 1 : 0) - (this.held('right') ? 1 : 0);
    const gp = navigator.getGamepads ? [...navigator.getGamepads()].find((g) => g && g.connected) : null;
    if (gp) {
      const dz = (v) => (Math.abs(v) < 0.12 ? 0 : (v - Math.sign(v) * 0.12) / 0.88);
      const lx = dz(gp.axes[0] || 0);
      if (lx) steer = -lx;
      const rt = gp.buttons[7]?.value || 0, lt = gp.buttons[6]?.value || 0;
      throttle = Math.max(throttle, rt);
      brake = Math.max(brake, lt);
      if (gp.buttons[2]?.pressed) rear = 1;
      const edge = (i, a) => { const p = !!gp.buttons[i]?.pressed; if (p && !this.gpPrev[i]) this.pressed.add(a); this.gpPrev[i] = p; };
      edge(5, 'shiftUp'); edge(4, 'shiftDown'); edge(3, 'camera'); edge(8, 'reset'); edge(9, 'pause');
    }
    return { throttle, brake, rear, steer };
  }
}
