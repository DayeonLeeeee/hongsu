import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const HTML = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'student.html');

export function loadCore() {
  const html = readFileSync(HTML, 'utf8');
  const m = html.match(/<script id="hongsu-core">([\s\S]*?)<\/script>/);
  if (!m) throw new Error('script#hongsu-core not found in student.html');
  const context = vm.createContext({ URLSearchParams });
  vm.runInContext(m[1], context);
  return context.HongsuCore;
}
