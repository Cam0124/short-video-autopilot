// Renders a world spec to a silent 1080x1920 MP4.
//   node render.mjs spec.json out.mp4 [--fps 30] [--still 12.5 out.jpg]
import { chromium } from 'playwright';
import { spawn } from 'child_process';
import fs from 'fs';
import http from 'http';
import path from 'path';
import { fileURLToPath } from 'url';

const root = path.dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
const specPath = args[0], outPath = args[1];
const opt = (name, def) => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : def; };
const fps = Number(opt('--fps', 30));
const stills = args.includes('--stills') ? opt('--stills', '').split(',').map(Number) : null;
const spec = JSON.parse(fs.readFileSync(specPath, 'utf8'));

const types = { '.js': 'text/javascript', '.mjs': 'text/javascript', '.html': 'text/html' };
const server = http.createServer((req, res) => {
  const p = path.join(root, decodeURIComponent(req.url.split('?')[0]));
  if (!p.startsWith(root) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'Content-Type': types[path.extname(p)] || 'application/octet-stream' });
  fs.createReadStream(p).pipe(res);
}).listen(0, '127.0.0.1');
await new Promise((r) => server.on('listening', r));

const launch = { args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] };
if (process.env.CHROME_PATH) launch.executablePath = process.env.CHROME_PATH;
const browser = await chromium.launch(launch);
const page = await browser.newPage({ viewport: { width: 1080, height: 1920 } });
page.on('pageerror', (e) => { console.error('[render3d] page error:', e.message); });
await page.goto(`http://127.0.0.1:${server.address().port}/index.html`);
await page.waitForFunction('window.ready === true', null, { timeout: 60000 });
await page.evaluate((s) => window.buildWorld(s), spec);

const grab = async (t) => Buffer.from((await page.evaluate((x) => window.renderAt(x), t)).split(',')[1], 'base64');

if (stills) {
  for (let i = 0; i < stills.length; i++) {
    fs.writeFileSync(outPath.replace(/(\.\w+)?$/, `_${i}.jpg`), await grab(stills[i]));
  }
} else {
  const frames = Math.ceil(spec.duration * fps);
  const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-c:v', 'mjpeg', '-r', String(fps), '-i', '-',
    '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '19', '-pix_fmt', 'yuv420p', outPath], { stdio: ['pipe', 'inherit', 'inherit'] });
  const started = Date.now();
  for (let i = 0; i < frames; i++) {
    const buf = await grab(i / fps);
    if (!ff.stdin.write(buf)) await new Promise((r) => ff.stdin.once('drain', r));
    if (i % 150 === 0) console.log(`[render3d] frame ${i}/${frames} (${((Date.now() - started) / 1000).toFixed(0)}s)`);
  }
  ff.stdin.end();
  await new Promise((r) => ff.on('close', r));
}
await browser.close();
server.close();
