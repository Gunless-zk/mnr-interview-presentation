// Builds src/partials/film-edit.html: the brand film's edit as a timeline (slide "Brand guidelines film").
// Usage: node tools/build-film-edit.mjs <portfolio repo>
// Reads src/content/data/mnrTimeline.ts from the portfolio repo (zikang-portfolio): the timeline
// OntarioWood_v27b_layers_fine as it stands in DaVinci Resolve (13 video tracks, 88 clips, 23 markers, music on A1).
// Every clip and marker keeps its English name (shown when pointed at). Colours follow the project's own clip
// and marker colours. This is a drawing of the project's structure, not a copy of the editing program's screen.
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const repo = process.argv[2];
if (!repo) { console.error('Usage: node tools/build-film-edit.mjs <portfolio repo>'); process.exit(1); }
const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const src = readFileSync(join(repo, 'src/content/data/mnrTimeline.ts'), 'utf8');
const a = src.indexOf('= {', src.indexOf('export const mnrTimeline')) + 2;
const TL = Function('return ' + src.slice(a, src.lastIndexOf('};') + 1))();

const CLIP = { Orange: '#e07a2e', Apricot: '#e5a04c', Yellow: '#d4ae37', Lime: '#94bd3c', Olive: '#6f8c2d', Green: '#3f8a4a', Teal: '#2a9a8e', Navy: '#2c4f8c', Blue: '#3b7fd0', Purple: '#8a5bc9', Violet: '#a45fc0', Pink: '#cf5f99', Tan: '#ab9e7d', Beige: '#c4b38c', Brown: '#8a5e3a', Chocolate: '#70492f' };
const MARK = { Blue: '#3d82e0', Cyan: '#40c2d8', Green: '#4cb050', Yellow: '#e8c42a', Red: '#e04b4b', Pink: '#e46fb2', Purple: '#9b6be0', Fuchsia: '#c04fc0', Rose: '#e88b9e', Lavender: '#b9a7e8', Sky: '#8fc8f0', Mint: '#8fe0b8', Lemon: '#eee88a', Sand: '#c8b07a', Cocoa: '#8a6a4a', Cream: '#efe3c4' };
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const pct = f => +((f / TL.frames) * 100).toFixed(3);
const mmss = s => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`;

const n = TL.tracks.length, off = new Set(TL.off);
const rows = [], labels = [];
for (let t = n; t >= 1; t--) {                               // top row = top track, as in an editing timeline
  const name = TL.tracks[t - 1].en, short = name.split(' ')[0];
  const clips = TL.clips.filter(c => c.t === t).sort((x, y) => x.at - y.at).map(c => {
    const secs = `${mmss(c.at / TL.fps)} to ${mmss((c.at + c.len) / TL.fps)}`;
    return `<i class="tl-clip" style="left:${pct(c.at)}%;width:${pct(c.len)}%;background:${CLIP[c.c] || '#777'}" data-t="${esc(c.en[0])}" data-k="${esc([c.en[1], secs].filter(Boolean).join(' · '))}"></i>`;
  }).join('');
  rows.push(`<div class="tl-row${off.has(t) ? ' is-off' : ''}">${clips}</div>`);
  labels.push(`<span class="tl-lab${off.has(t) ? ' is-off' : ''}" data-t="${esc(name)}" data-k="Video track ${t} of ${n}">${esc(short)}</span>`);
}
const marks = TL.markers.map(m => `<i class="tl-mk" style="left:${pct(m.f)}%;background:${MARK[m.c] || '#bbb'}" data-t="${esc(m.en[0])}" data-k="${esc([m.en[1], 'marker at ' + mmss(m.f / TL.fps)].filter(Boolean).join(' · '))}"></i>`).join('');
const times = [0, 30, 60, 90, 120].map(s => `<span class="tl-tm${s === 120 ? ' is-end' : ''}" style="left:${(s / 120) * 100}%">${mmss(s)}</span>`).join('');

// Music: loudness of the left and right channels, one byte per 5 frames, drawn as one mirrored shape
const w = Buffer.from(TL.wave, 'base64'), half = w.length / 2, step = 3, pts = Math.floor(half / step);
const peak = (ch, i) => { let v = 0; for (let k = 0; k < step; k++) v = Math.max(v, w[ch * half + i * step + k] || 0); return v / 255; };
let up = '', down = '';
for (let i = 0; i < pts; i++) { const x = ((i + 0.5) / pts * 1000).toFixed(1); up += `${x},${(50 - peak(0, i) * 46).toFixed(1)} `; down = `${x},${(50 + peak(1, i) * 46).toFixed(1)} ` + down; }
const wave = `<svg class="tl-wave" viewBox="0 0 1000 100" preserveAspectRatio="none" aria-hidden="true"><rect width="1000" height="100" rx="3" fill="#1F3A27"/><polygon points="0,50 ${up}1000,50 ${down}" fill="#7FCB8E"/></svg>`;

const html = `<div class="tl" role="img" aria-label="The film’s edit: ${n} video tracks holding ${TL.clips.length} clips, ${TL.markers.length} markers and one music track, across two minutes.">
<div class="tl-gut"><span class="tl-lab is-time"><b class="fl-now">0:00</b></span>${labels.join('')}<span class="tl-lab is-a" data-t="${esc(TL.audio.en)}" data-k="Audio track 1">A1</span></div>
<div class="tl-body"><div class="tl-ruler">${times}${marks}</div><div class="tl-rows">${rows.join('')}</div><div class="tl-audio" data-t="${esc(TL.audio.en)}" data-k="Audio track 1 · loudness of the left and right channels">${wave}</div><i class="tl-win"></i><i class="tl-head"></i></div>
</div>`;
mkdirSync(join(root, 'src/partials'), { recursive: true });
writeFileSync(join(root, 'src/partials/film-edit.html'), html);
console.log(`film-edit.html: ${n} tracks, ${TL.clips.length} clips, ${TL.markers.length} markers, ${(html.length / 1024).toFixed(1)} KB; project ${TL.project}, timeline ${TL.timeline}`);
