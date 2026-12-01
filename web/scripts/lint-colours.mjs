// Fails when a component, page, stylesheet or app.html carries a literal colour. Colours live in
// src/lib/theme/presets.json only; everything else reads var(--token).
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'src');
const allowed = new Set(['lib/theme/presets.json', 'lib/theme/tokens.css']);
const literal = /#[0-9a-f]{3,8}\b|\b(?:rgba?|hsla?)\(|\b(?:white|black|red|blue|green|gr[ae]y)\b(?=\s*[;!])/i;

const walk = (dir) => fs.readdirSync(dir, { withFileTypes: true }).flatMap((d) => (d.isDirectory() ? walk(path.join(dir, d.name)) : [path.join(dir, d.name)]));
const hits = [];
for (const file of walk(root)) {
	const rel = path.relative(root, file).split(path.sep).join('/');
	if (allowed.has(rel) || !/\.(svelte|ts|css|html|json)$/.test(rel)) continue;
	fs.readFileSync(file, 'utf8')
		.split('\n')
		.forEach((line, i) => {
			if (literal.test(line)) hits.push(`${rel}:${i + 1}: ${line.trim().slice(0, 100)}`);
		});
}
if (hits.length) {
	console.error('Literal colours outside src/lib/theme/presets.json:\n' + hits.join('\n'));
	process.exit(1);
}
console.log('lint-colours: ok');
