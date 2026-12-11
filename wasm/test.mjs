import fs from 'node:fs';
import init, { build_play_url } from './nbmovie_wasm.js';

const bytes = fs.readFileSync(new URL('./nbmovie_wasm.wasm', import.meta.url));
await init({ module_or_path: bytes });

const cases = process.argv.slice(2);
const list = cases.length ? cases.map(s => s.split(':')) : [['43430', 'ch4wp376a', '1080', '0']];
for (const [id, key, q = '1080', pk = '0'] of list) {
  try {
    console.log(id, key, '=>', build_play_url(id, key, q, pk));
  } catch (e) {
    console.log(id, key, 'ERR', e.message);
  }
}
