// Renders a world spec to a silent 1080x1920 MP4.
//   node render.mjs spec.json out.mp4 [--fps 30] [--budget 2700] [--part 2/8] [--workers 4] [--stills 12.5,20]
// --budget is the most seconds it may take: on a slow machine it lowers the frame rate to stay inside.
import { chromium } from 'playwright';
import { spawn, spawnSync } from 'child_process';
import fs from 'fs';
import http from 'http';
import os from 'os';
import path from 'path';
import { fileURLToPath } from 'url';

const root = path.dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
const specPath = args[0], outPath = args[1];
const opt = (name, def) => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : def; };
let fps = Number(opt('--fps', 30));
const stills = args.includes('--stills') ? opt('--stills', '').split(',').map(Number) : null;
const spec = JSON.parse(fs.readFileSync(specPath, 'utf8'));
spec.fps = fps;

const types = { '.js': 'text/javascript', '.mjs': 'text/javascript', '.html': 'text/html' };
const server = http.createServer((req, res) => {
  const url = decodeURIComponent(req.url.split('?')[0]), base = url.startsWith('/assets/') ? path.dirname(root) : root;
  const p = path.join(base, url);
  if (!p.startsWith(url.startsWith('/assets/') ? path.join(base, 'assets') : root) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'Content-Type': types[path.extname(p)] || 'application/octet-stream' });
  fs.createReadStream(p).pipe(res);
}).listen(0, '127.0.0.1');
await new Promise((r) => server.on('listening', r));

const launch = { args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] };
if (process.env.CHROME_PATH) launch.executablePath = process.env.CHROME_PATH;
const browsers = [];
// one world in its own browser; returns the function that draws a frame
const open = async () => {
  const browser = await chromium.launch(launch); browsers.push(browser);
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 } });
  page.on('pageerror', (e) => { console.error('[render3d] page error:', e.message); });
  page.on('console', (m) => { if (/GL_INVALID|THREE\./.test(m.text())) console.error('[render3d]', m.text().slice(0, 1500)); });
  await page.goto(`http://127.0.0.1:${server.address().port}/index.html`);
  await page.waitForFunction('window.ready === true', null, { timeout: 60000 });
  await page.evaluate((s) => window.buildWorld(s), spec);
  const grab = async (t) => Buffer.from((await page.evaluate((x) => window.renderAt(x), t)).split(',')[1], 'base64');
  grab.settle = (f) => page.evaluate((x) => window.settle(x), f);
  return grab;
};

// Finishing pass in ffmpeg (cheaper here than in the software GPU): highlights glow, colours lift a little, corners darken.
const k = spec.scale || 1, [gw, gh] = [1080, 1920].map((v) => Math.round(v * k / 2) * 2);
const GRADE = "[0:v]format=gbrp,split[a][b];[b]scale=iw/4:ih/4:flags=fast_bilinear,curves=all='0/0 0.62/0 0.85/0.45 1/1',gblur=sigma=7,scale=" + `${gw}:${gh}` + ":flags=bilinear[g];"
  + "[a][g]blend=all_mode=screen:all_opacity=0.38,curves=all='0/0 0.25/0.235 0.75/0.775 1/1',format=yuv420p,vignette=angle=PI/14[out]";

if (stills) {
  const grab = await open();
  for (let i = 0; i < stills.length; i++) {
    const f = outPath.replace(/(\.\w+)?$/, `_${i}.jpg`);
    const p = spawnSync('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'mjpeg', '-i', '-', '-filter_complex', GRADE, '-map', '[out]', '-q:v', '2', '-frames:v', '1', f], { input: await grab(stills[i]) });
    if (p.status) console.error(String(p.stderr));
  }
} else {
  // The film in frames at the asked rate, cut into shots. With --part 2/8 only the second of eight shares is drawn: whole shots, about as
  // many frames in each. The parts are the same kind of file, so they can be joined without encoding them again.
  const total = Math.ceil(spec.duration * fps), cuts = [0, ...(spec.shots || []).map((x) => Math.ceil(x.start * fps - 1e-6)).filter((f) => f > 0 && f < total)].filter((f, i, all) => !i || f > all[i - 1]);
  const [part, parts] = opt('--part', '1/1').split('/').map(Number), edge = (k) => k <= 0 ? 0 : k >= parts ? total : cuts.reduce((best, f) => (Math.abs(f - total * k / parts) < Math.abs(best - total * k / parts) ? f : best), 0);
  const from = edge(part - 1), to = edge(part), t0 = from / fps, seconds = (to - from) / fps, asked = fps;
  if (to === from) { console.log('[render3d] nothing in this part'); server.close(); process.exit(0); }
  const mine = cuts.filter((f) => f >= from && f < to), count = Math.max(1, Math.min(mine.length, Number(opt('--workers', Math.min(4, os.cpus().length)))));
  const grabs = await Promise.all(Array.from({ length: count }, open)), budget = Number(opt('--budget', 0));
  if (budget) {
    // draw a few frames from all over this part, all worlds at once, the first ones only to warm up
    const N = 3, trial = (n, k0) => Promise.all(grabs.map(async (grab, w) => { for (let i = 0; i < n; i++) await grab(t0 + seconds * ((w + 0.5 + count * (i + k0)) / (count * (N + 1)))); }));
    await trial(1, 0); const begun = Date.now(); await trial(N, 1);
    const each = (Date.now() - begun) / 1000 / (N * count) * 1.2;   // the video encoder needs some of the same cores
    fps = [fps, 30, 24].find((f) => f <= fps && seconds * f * each <= budget) ?? Math.min(fps, 24);
    console.log(`[render3d] about ${each.toFixed(2)}s a frame, so ${fps} frames per second`);
  }
  await Promise.all(grabs.map((g) => g.settle(fps)));
  const frames = Math.ceil(seconds * fps - 1e-6);
  const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-c:v', 'mjpeg', '-r', String(fps), '-i', '-', '-filter_complex', GRADE.replace('[out]', ',tpad=stop_mode=clone:stop_duration=1[out]'), '-map', '[out]',
    '-r', String(asked), '-frames:v', String(to - from), '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '19', '-pix_fmt', 'yuv420p', '-video_track_timescale', '15360', outPath], { stdio: ['pipe', 'inherit', 'inherit'] });
  // Several worlds draw side by side. Each takes whole shots, because a shot's camera and name tags are settled on its first frame;
  // finished frames wait until it is their turn in the film.
  const starts = mine.map((f) => Math.ceil((f - from) * fps / asked - 1e-6)).filter((f, i, all) => f < frames && (!i || f > all[i - 1]));
  const jobs = starts.map((f, i) => [f, starts[i + 1] ?? frames]), done = new Map(), started = Date.now(), AHEAD = 900;
  let next = 0, wake = [], failed = null;
  const stir = () => { const all = wake; wake = []; all.forEach((f) => f()); }, nap = () => new Promise((r) => wake.push(r));
  const work = async (grab) => {
    for (let job; !failed && (job = jobs.shift());) for (let i = job[0]; i < job[1] && !failed; i++) {
      while (i > next + AHEAD && !failed) await nap();
      done.set(i, await grab(t0 + i / fps)); stir();
    }
  };
  const workers = Promise.all(grabs.map(work)).catch((e) => { failed = e; stir(); });
  for (; next < frames; next++) {
    while (!done.has(next) && !failed) await nap();
    if (failed) { ff.kill(); throw failed; }
    const buf = done.get(next); done.delete(next); stir();
    if (!ff.stdin.write(buf)) await new Promise((r) => ff.stdin.once('drain', r));
    if (next % 100 === 0) console.log(`[render3d] frame ${next}/${frames} (${((Date.now() - started) / 1000).toFixed(0)}s, ${count} at a time)`);
  }
  await workers;
  ff.stdin.end();
  await new Promise((r) => ff.on('close', r));
}
await Promise.all(browsers.map((b) => b.close()));
server.close();
