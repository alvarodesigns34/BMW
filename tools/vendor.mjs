// Copy the parts of three.js the web app imports into web/vendor/three,
// following relative imports recursively so nothing is missing at runtime.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const src = path.join(root, 'node_modules', 'three');
const dst = path.join(root, 'web', 'vendor', 'three');

const entries = [
  'build/three.module.js',
  'examples/jsm/loaders/GLTFLoader.js',
  'examples/jsm/libs/meshopt_decoder.module.js',
  'examples/jsm/objects/Sky.js',
  'examples/jsm/postprocessing/EffectComposer.js',
  'examples/jsm/postprocessing/RenderPass.js',
  'examples/jsm/postprocessing/ShaderPass.js',
  'examples/jsm/postprocessing/UnrealBloomPass.js',
  'examples/jsm/postprocessing/OutputPass.js',
  'examples/jsm/environments/RoomEnvironment.js',
];

const done = new Set();
function copy(rel) {
  if (done.has(rel)) return;
  done.add(rel);
  const from = path.join(src, rel);
  const to = path.join(dst, rel);
  fs.mkdirSync(path.dirname(to), { recursive: true });
  const code = fs.readFileSync(from, 'utf8');
  fs.writeFileSync(to, code);
  const re = /(?:import|export)\s[^'"]*?from\s*['"](\.{1,2}\/[^'"]+)['"]|import\s*['"](\.{1,2}\/[^'"]+)['"]/g;
  let m;
  while ((m = re.exec(code))) {
    const spec = m[1] || m[2];
    copy(path.posix.normalize(path.posix.join(path.posix.dirname(rel), spec)));
  }
}
entries.forEach(copy);
fs.copyFileSync(path.join(src, 'LICENSE'), path.join(dst, 'LICENSE'));
console.log(`vendored ${done.size} three.js modules into web/vendor/three`);
