// Render the Remotion composition with an already-installed runtime (see render.local.json). Nothing is downloaded.
//   node render.cjs                        full film -> out/画面.mp4
//   node render.cjs --still 60 76.5 ...    -> out/stills/<beat>.png      (beats; decimals allowed)
//   node render.cjs --range 76 80          -> out/range_76-80.mp4        (beats)
//   node render.cjs --chunks [frames]      -> out/画面.mp4 in resumable pieces, then joined
//   node render.cjs --stamp               prints the hash of src/ that the finished pieces carry
// Options: --out <file>  --crf 16  --concurrency 2  --threads 4
// Memory: x264 gets 4 threads and the frame extractor one worker with a small cache (about 1.8 GB for 1080p60
// instead of 3+ GB on a 16-thread machine). A watchdog and retries cover the piecewise mode only.
// Remotion runtime and browser come from render.local.json next to this file (machine specific, not shared)
// or from REMOTION_RUNTIME / REMOTION_BROWSER. Verified with Remotion 4.0.536.
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const {createRequire} = require('module');

const local = path.join(__dirname, 'render.local.json');
const cfg = fs.existsSync(local) ? JSON.parse(fs.readFileSync(local, 'utf8').replace(/^\uFEFF/, '')) : {};
const runtime = cfg.runtime || process.env.REMOTION_RUNTIME;
const browserExecutable = cfg.browser || process.env.REMOTION_BROWSER;
if (!runtime || !browserExecutable || !fs.existsSync(path.join(runtime, 'node_modules', 'remotion', 'package.json'))) {
  console.error('render.local.json needs {"runtime": "<Remotion runtime dir>", "browser": "<Chrome/Edge executable>"}');
  process.exit(2);
}
const req = createRequire(path.join(runtime, 'package.json'));
const {bundle} = req('@remotion/bundler');
const {selectComposition, renderMedia, renderStill, makeCancelSignal, openBrowser} = req('@remotion/renderer');

const argv = process.argv.slice(2);
const opt = (name, dflt) => {   // the value is the next argument unless that is another option ("--chunks --out x" has no size)
  const i = argv.indexOf(name);
  return i >= 0 && argv[i + 1] !== undefined && !argv[i + 1].startsWith('--') ? argv[i + 1] : dflt;
};
const beats = (name) => {
  const i = argv.indexOf(name);
  const out = [];
  for (let j = i + 1; i >= 0 && j < argv.length && /^\d+(\.\d+)?$/.test(argv[j]); j++) out.push(Number(argv[j]));
  return i >= 0 ? out : null;
};
const fail = (message) => {
  console.error(message);
  process.exit(2);
};
const integer = (text, dflt, what) => {
  const n = text === undefined ? dflt : Number(text);
  if (!Number.isInteger(n) || n < 0) fail(`${what}: expected a whole number, got "${text}"`);
  return n;
};
const outDir = path.join(__dirname, 'out');
fs.mkdirSync(outDir, {recursive: true});
const tl = JSON.parse(fs.readFileSync(path.join(__dirname, 'src', 'timeline.generated.json'), 'utf8'));
const frameOf = (k) => Math.round((tl.beat0 + k * tl.beatPeriod) * tl.fps);   // the same clock as src/lib.js
// Pieces belong to one timeline and one set of sources: the stamp changes when either changes.
const stamp = crypto.createHash('sha256');
for (const f of fs.readdirSync(path.join(__dirname, 'src'))) stamp.update(fs.readFileSync(path.join(__dirname, 'src', f)));
const STAMP = stamp.digest('hex').slice(0, 16);
if (argv.includes('--stamp')) {   // build.py asks for it: every finished piece must carry the hash of the sources as they are now
  console.log(STAMP);
  process.exit(0);
}

(async () => {
  const nm = path.join(runtime, 'node_modules');
  const serveUrl = await bundle({
    entryPoint: path.join(__dirname, 'src', 'index.jsx'), rootDir: runtime, publicDir: path.join(__dirname, 'media'), enableCaching: false,
    webpackOverride: (c) => ({...c, resolve: {...c.resolve, modules: [nm, ...(c.resolve.modules || [])],
      alias: {...c.resolve.alias, react: path.join(nm, 'react'), 'react-dom': path.join(nm, 'react-dom'), remotion: path.join(nm, 'remotion')}}}),
  });
  const chromiumOptions = {headless: true, gl: 'angle'};
  const common = {serveUrl, timeoutInMilliseconds: 90000, browserExecutable, chromeMode: 'chrome-for-testing', logLevel: 'error', chromiumOptions};
  const composition = await selectComposition({...common, id: 'Film'});
  const stills = beats('--still');
  const range = beats('--range');
  if (argv.includes('--still') && !stills.length) fail('--still needs at least one beat, e.g. --still 60 76.5');
  if (argv.includes('--range') && range.length !== 2) fail('--range needs two beats, e.g. --range 76 80');
  if (argv.includes('--chunks') && range) fail('--chunks renders the whole film; drop --range or render it without --chunks');
  if (stills) {
    // one browser for all stills: a fresh one per frame would cost seconds each
    const browser = await openBrowser('chrome', {browserExecutable, chromiumOptions});
    const dir = path.join(outDir, 'stills');
    fs.mkdirSync(dir, {recursive: true});
    for (const k of stills) {
      const out = path.join(dir, `${k}.png`);
      // A component that throws, or a missing file under media/, leaves a still waiting for ever: give up and say which frame.
      const cancel = makeCancelSignal();
      const timer = setTimeout(() => cancel.cancel(), 90000);
      try {
        await renderStill({...common, composition, frame: Math.min(frameOf(k), composition.durationInFrames - 1), output: out,
                           imageFormat: 'png', puppeteerInstance: browser, cancelSignal: cancel.cancelSignal});
      } catch (e) {
        fail(`still at beat ${k} (frame ${frameOf(k)}) failed: ${String(e.message || e).split(/\r?\n/)[0].slice(0, 200)}`);
      } finally {
        clearTimeout(timer);
      }
      process.stdout.write(`${k} `);
    }
    await browser.close({silent: true});
    console.log('\nstills', stills.length, '->', dir);
    return;
  }
  const frameRange = range ? [frameOf(range[0]), Math.min(frameOf(range[1]), composition.durationInFrames - 1)] : undefined;
  const threads = integer(opt('--threads'), 4, '--threads');
  const mediaArgs = {...common, composition, codec: 'h264', colorSpace: 'bt709', pixelFormat: 'yuv420p', crf: Number(opt('--crf', 16)),
    concurrency: integer(opt('--concurrency'), 2, '--concurrency') || 2, muted: true, jpegQuality: 95,
    // x264 at "auto" opens a thread per CPU thread (about 1.1 GB on a 16-thread CPU for 1080p); 4 keep up with the renderer.
    // Remotion 4.0.536 ends its stitch command with the output file, a temporary "*.remotion-in-progress" path
    // (and no "-y" next to it): the thread count goes in right before that last argument.
    ffmpegOverride: ({args}) => {
      const output = args[args.length - 1];
      if (typeof output !== 'string' || output.startsWith('-')) {
        throw new Error(`ffmpegOverride: expected the output file as the last ffmpeg argument, got "${String(output)}" (verified with Remotion 4.0.536)`);
      }
      return [...args.slice(0, -1), '-threads:v', String(threads), output];
    },
    // Remotion's defaults let the frame extractor grow to 1.4-2.3 GB over a 300-frame piece and crash when the
    // machine is short of memory. One extraction worker with a small decoded-frame cache stays near 150 MB at
    // the same render speed; the picture only moves within run-to-run variation.
    offthreadVideoThreads: 1, offthreadVideoCacheSizeInBytes: 64 * 1024 * 1024};
  let last = -1;
  // A piece that stops producing frames (seen on a low-memory machine: every process alive, none working)
  // is cancelled and started again instead of hanging the whole render.
  const stallMs = Number(process.env.REMOTION_STALL_MS || 240000), retries = 2;
  const renderPiece = async (file, from, to) => {
    for (let attempt = 0; ; attempt++) {
      const started = Date.now();
      let seen = started, stalled = false, shown = -1;
      const cancel = makeCancelSignal();
      const onProgress = ({renderedFrames: f}) => {   // absolute frame, so every piece shows its own progress
        seen = Date.now();
        if (f - shown >= 60) {shown = f; console.log('frame', from + f);}
      };
      const watchdog = setInterval(() => {
        if (Date.now() - seen > stallMs) {stalled = true; console.error(`piece ${from}-${to}: no frame for ${stallMs / 1000}s, restarting it`); cancel.cancel();}
      }, 10000);
      try {
        await renderMedia({...mediaArgs, frameRange: [from, to], outputLocation: file, onProgress, cancelSignal: cancel.cancelSignal});
        console.log(`piece ${from}-${to} in ${((Date.now() - started) / 1000).toFixed(0)}s`);
        return;
      } catch (e) {
        // a stall or a crash that came with the memory pressure of the moment: a fresh extractor usually gets through
        if (attempt >= retries) throw e;
        console.error(`piece ${from}-${to}: ${stalled ? 'stopped producing frames' : String(e.message || e).split('\n')[0].slice(0, 160)} -> retry ${attempt + 1}/${retries}`);
        await new Promise((resolve) => setTimeout(resolve, 15000));   // the cancelled attempt's browser and extractor still need to exit
      } finally {
        clearInterval(watchdog);
      }
    }
  };
  if (argv.includes('--chunks')) {
    // Resumable pieces (low-memory machines): a crashed page only costs one piece. A piece counts as done when its
    // stamp matches; after the timeline or any source under src/ changes, every piece is rendered again.
    const size = integer(opt('--chunks'), 300, '--chunks') || 300;
    const parts = [];
    fs.mkdirSync(outDir, {recursive: true});
    const starts = [];
    for (let from = integer(opt('--from-frame'), 0, '--from-frame'); from < composition.durationInFrames; from += size) starts.push(from);
    // Pieces of an earlier, longer cut are not part of this film: they go now, or every later build fails its check
    // that all the pieces here come from the current sources.
    for (const f of fs.readdirSync(outDir)) {
      const m = /^chunk_(\d+)\.mp4(\.done)?$/.exec(f);
      if (m && !starts.includes(Number(m[1]))) fs.unlinkSync(path.join(outDir, f));
    }
    for (const from of starts) {
      const to = Math.min(from + size, composition.durationInFrames) - 1;
      const file = path.join(outDir, `chunk_${String(from).padStart(5, '0')}.mp4`);
      parts.push(file);
      if (fs.existsSync(file) && fs.existsSync(file + '.done') && fs.readFileSync(file + '.done', 'utf8').trim() === STAMP) continue;
      if (fs.existsSync(file + '.done')) console.error(`piece ${from}-${to} was rendered from another timeline or sources: rendering it again`);
      await renderPiece(file, from, to);
      fs.writeFileSync(file + '.done', STAMP);
    }
    const list = path.join(outDir, '_chunks.txt');
    fs.writeFileSync(list, parts.map((f) => `file '${f.split(path.sep).join('/')}'`).join('\n'));
    const output = opt('--out', path.join(outDir, '画面.mp4'));
    require('child_process').execFileSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', list,
      '-c', 'copy', '-movflags', '+faststart', output]);
    console.log('done', output);
    return;
  }
  const output = opt('--out', path.join(outDir, range ? `range_${range[0]}-${range[1]}.mp4` : '画面.mp4'));
  await renderMedia({...mediaArgs, frameRange, outputLocation: output, onProgress: ({renderedFrames: f}) => {if (f - last >= 60) {last = f; console.log('frame', f);}}});
  console.log('done', output);
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
