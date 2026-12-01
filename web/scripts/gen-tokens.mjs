// presets.json -> src/lib/theme/tokens.css. Every preset becomes :root[data-theme='<id>'];
// no attribute means "follow the system" (default light preset, default dark one under
// prefers-color-scheme: dark). Run: npm run tokens (also before build and dev).
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const src = path.join(here, '..', 'src', 'lib', 'theme');
const spec = JSON.parse(fs.readFileSync(path.join(src, 'presets.json'), 'utf8'));

const block = (id, indent = '') => {
	const p = spec.presets[id];
	const lines = [`${indent}\tcolor-scheme: ${p.scheme};`];
	for (const [k, v] of Object.entries(p.colors)) lines.push(`${indent}\t--${k}: ${v};`);
	return lines.join('\n');
};

const out = [
	'/* GENERATED from presets.json by scripts/gen-tokens.mjs. Do not edit; edit presets.json. */',
	`:root {\n${block(spec.default.light)}\n}`,
	`@media (prefers-color-scheme: dark) {\n\t:root:not([data-theme]) {\n${block(spec.default.dark, '\t')}\n\t}\n}`,
	...Object.keys(spec.presets).map((id) => `:root[data-theme='${id}'] {\n${block(id)}\n}`),
	''
].join('\n');

const target = path.join(src, 'tokens.css');
if (!fs.existsSync(target) || fs.readFileSync(target, 'utf8') !== out) {
	fs.writeFileSync(target, out);
	console.log(`tokens.css: ${Object.keys(spec.presets).length} presets`);
}

// the PWA splash uses the default light page colour
const manifestPath = path.join(here, '..', 'static', 'manifest.webmanifest');
const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
const page = spec.presets[spec.default.light].colors.page;
if (manifest.background_color !== page || manifest.theme_color !== page) {
	manifest.background_color = page;
	manifest.theme_color = page;
	fs.writeFileSync(manifestPath, JSON.stringify(manifest, null, '\t') + '\n');
	console.log('manifest.webmanifest: colours updated');
}
