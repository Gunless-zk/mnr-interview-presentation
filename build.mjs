// Builds public/index.html from src/template.html + src/slides.html.
// The slide content is encrypted (AES-256-GCM, key derived with PBKDF2-SHA256 from the unlock value in
// deck.config.json), so the published page holds no readable slide text until the right date and time are picked.
// Usage: node build.mjs      (Node 18+, no dependencies)
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { pbkdf2Sync, randomBytes, createCipheriv } from 'node:crypto';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = dirname(fileURLToPath(import.meta.url));
const read = p => readFileSync(join(root, p), 'utf8');
const cfg = JSON.parse(read('deck.config.json'));
if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(cfg.unlock)) throw new Error('deck.config.json: "unlock" must look like 2026-12-16T11:00');

// Slide content: drop HTML comments (authoring notes) before encrypting.
// Images written as src="@img/name.jpg" are inlined from src/img/, so the page stays one self-contained file
// and the pictures are encrypted along with the text.
const mime = { jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png', webp: 'image/webp', svg: 'image/svg+xml' };
const slides = read('src/slides.html').replace(/<!--[\s\S]*?-->/g, '').trim()
  .replace(/@img\/([\w.-]+)/g, (m, name) => `data:${mime[name.split('.').pop().toLowerCase()]};base64,${readFileSync(join(root, 'src/img', name)).toString('base64')}`);
const count = (slides.match(/<section\b[^>]*class="[^"]*\bslide\b/g) || []).length;

const salt = randomBytes(16), iv = randomBytes(12);
const key = pbkdf2Sync(cfg.unlock, salt, cfg.iterations, 32, 'sha256');
const cipher = createCipheriv('aes-256-gcm', key, iv);
const data = Buffer.concat([cipher.update(slides, 'utf8'), cipher.final(), cipher.getAuthTag()]);   // WebCrypto expects ciphertext + tag
const payload = JSON.stringify({ i: cfg.iterations, s: salt.toString('base64'), v: iv.toString('base64'), c: data.toString('base64') });

// Fonts are embedded so the page is one self-contained file that also works offline.
const fonts = [
  ['Instrument Sans', 500, 'normal', 'instrument-sans-latin-500-normal.woff2'],
  ['Instrument Sans', 600, 'normal', 'instrument-sans-latin-600-normal.woff2'],
  ['Instrument Serif', 400, 'normal', 'instrument-serif-latin-400-normal.woff2'],
  ['Instrument Serif', 400, 'italic', 'instrument-serif-latin-400-italic.woff2'],
  ['Inter Tight', 600, 'normal', 'inter-tight-latin-600-normal.woff2'],
  ['Inter Tight', 700, 'normal', 'inter-tight-latin-700-normal.woff2'],
  ['Inter', 400, 'normal', 'inter-latin-400-normal.woff2'],
  ['Inter', 500, 'normal', 'inter-latin-500-normal.woff2'],
  ['Inter', 600, 'normal', 'inter-latin-600-normal.woff2']
].map(([family, weight, style, file]) =>
  `@font-face{font-family:"${family}";font-weight:${weight};font-style:${style};font-display:swap;src:url(data:font/woff2;base64,${readFileSync(join(root, 'src/fonts', file)).toString('base64')}) format("woff2")}`
).join('\n');

// Only non-secret fields reach the page.
const { unlock, iterations, ...publicCfg } = cfg;
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

let html = read('src/template.html');
html = html.replace('/*__FONTS__*/', () => fonts);
html = html.replace('/*__PAYLOAD__*/', () => payload);
html = html.replace('/*__CONFIG__*/', () => JSON.stringify(publicCfg).replace(/</g, '\\u003c'));
html = html.replace(/\{\{(\w+)\}\}/g, (m, k) => (k in publicCfg ? esc(publicCfg[k]) : m));

mkdirSync(join(root, 'public'), { recursive: true });
writeFileSync(join(root, 'public/index.html'), html);
console.log(`Built public/index.html: ${count} slides, ${(html.length / 1024).toFixed(0)} KB`);
