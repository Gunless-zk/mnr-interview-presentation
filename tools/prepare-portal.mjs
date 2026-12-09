// Prepares the Ontario Wood partner portal preview for the deck (slide "The partner portal").
// Usage: node tools/prepare-portal.mjs <portal .html>        then: node build.mjs
// Writes src/portal/portal.html. That file is NOT committed (see .gitignore): the build encrypts it into
// public/portal.bin with the deck's unlock value, and only the encrypted file is published.
// Two changes are made to the copy, none to the portal's look or behaviour:
//  1. The brand film's address (an internal SharePoint file, which needs a government sign-in) is replaced by the
//     deck's own excerpt, so the video section plays in front of any audience.
//  2. A few lines are added so that links leaving the page open in a new tab instead of replacing the preview,
//     and unfinished links (href="#") do nothing.
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const file = process.argv[2];
if (!file) { console.error('Usage: node tools/prepare-portal.mjs <portal .html>'); process.exit(1); }
const root = join(dirname(fileURLToPath(import.meta.url)), '..');
let html = readFileSync(file, 'utf8');

const internal = /https:\/\/[\w.-]*sharepoint\.com\/[^"'\s<>]+\.mp4/g;
const swapped = (html.match(internal) || []).length;
html = html.replace(internal, 'media/brand-film-excerpt.mp4');
const left = (html.match(/https?:\/\/[\w.-]*sharepoint\.com/g) || []).length;

const add = `<script>/* Added for the interview deck (tools/prepare-portal.mjs) */
document.addEventListener("click",function(e){var a=e.target&&e.target.closest?e.target.closest("a[href]"):null;if(!a)return;var h=a.getAttribute("href")||"";
if(h==="#"){e.preventDefault();return}if(h.charAt(0)==="#")return;e.preventDefault();try{window.open(a.href,"_blank","noopener")}catch(x){}},true);
</script>`;
const at = html.lastIndexOf('</body>');
if (at < 0) throw new Error('No </body> in the portal file');
html = html.slice(0, at) + add + '\n' + html.slice(at);

mkdirSync(join(root, 'src/portal'), { recursive: true });
writeFileSync(join(root, 'src/portal/portal.html'), html);
console.log(`src/portal/portal.html: ${(html.length / 1048576).toFixed(2)} MB; film address replaced in ${swapped} place(s); other SharePoint addresses left: ${left}`);
