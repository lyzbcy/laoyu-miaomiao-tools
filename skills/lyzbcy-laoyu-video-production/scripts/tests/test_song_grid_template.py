"""The song-grid template as it ships: the example timeline runs in a fresh layout and names only what exists, the
sound names match the synthesiser, the mix keeps its measured corrections, and nothing machine-specific is in the folder."""
import ast
import builtins
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2]
TPL = SKILL / 'assets' / 'remotion-song-grid'


def read(name):
    return (TPL / name).read_text(encoding='utf8')


def exports(text):
    names = set(re.findall(r'export (?:function|const) ([A-Za-z_0-9]+)', text))
    for block in re.findall(r'export (?:const )?\{([^}]*)\}', text):      # `export const {a, b}` and `export {a, b}`
        names |= {part.split(':')[-1].strip() for part in block.split(',') if part.strip()}
    return names


def bound_names(tree):
    """Every name a file binds anywhere: assignments and loop targets, imports, definitions, parameters, handlers."""
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            names.add(node.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            a = node.args
            names.update(p.arg for p in a.args + a.posonlyargs + a.kwonlyargs)
            names.update(a.arg for a in (a.vararg, a.kwarg) if a)
        elif isinstance(node, ast.Import):
            names.update((a.asname or a.name).split('.')[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.update((a.asname or a.name) for a in node.names if a.name != '*')
        elif isinstance(node, ast.ExceptHandler) and node.name:
            names.add(node.name)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            names.update(node.names)
    return names


def undefined_names(path, folder):
    """Lines where a file loads a name that nothing in it binds: not a builtin, not bound anywhere in the file, and not
    a top-level name of a module it star-imports (those modules must be in `folder`). Flat on purpose: a name bound
    nowhere is a certain error (a rename that missed a line); scope mistakes are left to running the code."""
    tree = ast.parse(path.read_text(encoding='utf8'))
    visible = bound_names(tree) | set(dir(builtins)) | {'__file__', '__name__', '__doc__'}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and any(a.name == '*' for a in node.names):
            source = folder / f'{node.module}.py'
            if not source.is_file():
                return []                                    # cannot see into it: say nothing
            visible |= bound_names(ast.parse(source.read_text(encoding='utf8')))
    return sorted({(n.lineno, n.id) for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
                   and n.id not in visible})


class SongGridTemplateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """The example, run once the way a new project runs it: python files next to render.cjs and src/, a recording in 素材/."""
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        build = root / '工程' / '冒烟'
        (build / 'src').mkdir(parents=True)
        (root / '素材').mkdir()
        for f in (TPL / 'python').glob('*.py'):
            shutil.copy2(f, build / f.name)
        for f in (TPL / 'src').glob('*'):
            shutil.copy2(f, build / 'src' / f.name)
        shutil.copy2(TPL / 'render.cjs', build / 'render.cjs')
        consts = build / 'consts.py'
        consts.write_text(consts.read_text('utf8').replace("SRC_NAME = '<录屏>.MP4'", "SRC_NAME = 'test.MP4'")
                          .replace("EDITOR = '<editor-model>'", "EDITOR = 'editor-model'"), 'utf8')
        (root / '素材' / 'test.MP4').write_bytes(b'')
        cls.build = build
        cls.ran = subprocess.run([sys.executable, 'timeline.py'], cwd=build, capture_output=True, text=True, encoding='utf-8', errors='replace')
        cls.timeline = json.loads((build / 'src' / 'timeline.generated.json').read_text('utf-8')) if cls.ran.returncode == 0 else None
        cls.sounds = json.loads((build / 'src' / 'audio.generated.json').read_text('utf-8')) if cls.ran.returncode == 0 else []

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_example_timeline_runs_and_names_only_what_exists(self):
        self.assertEqual(self.ran.returncode, 0, self.ran.stdout + self.ran.stderr)
        tl = self.timeline
        self.assertGreater(len(tl['shots']), 4)
        self.assertTrue(all(s['b1'] > s['b0'] for s in tl['shots']))
        for a, b in zip(tl['shots'], tl['shots'][1:]):          # every frame has footage
            self.assertLessEqual(a['end'], b['start'], (a['id'], b['id']))
            gap_free = any(e['kind'] == 'faceoff' and a['end'] >= round(e['beat'] * tl['fps'] * tl['beatPeriod']) for e in tl['events']) or a['end'] == b['start']
            self.assertTrue(gap_free, (a['id'], a['end'], b['id'], b['start']))
        stills = set(tl['stills'])
        self.assertFalse({s['frozen'] for s in tl['shots'] if s['frozen']} - stills)
        self.assertFalse({e['still'] for e in tl['events'] if e['kind'] == 'detail'} - stills)
        self.assertIn(tl['grip']['poster'], stills)
        stickers = set(tl['stickers'])
        self.assertFalse({e['name'] for e in tl['events'] if e['kind'] == 'sticker'} - stickers)
        for s in tl['shots']:                                   # camera keys sit inside their shot
            self.assertTrue(all(s['b0'] - 1e-6 <= k[0] <= s['b1'] + 1e-6 and k[3] >= 1 for k in s['cam']), s['id'])
        hit = [s for s in tl['shots'] if s['hit'] is not None]
        self.assertTrue(hit)
        self.assertTrue(all(s['pre'] >= 1 and s['start'] - s['pre'] >= 0 for s in hit))
        self.assertEqual(tl['durationFrames'], round((tl['endBeat'] - tl['shots'][0]['b0']) * tl['fps'] * tl['beatPeriod']) + 18)
        self.assertTrue(tl['promo'] and '{editor}' not in tl['promo'] and '<' not in tl['promo'])
        self.assertTrue(tl['collection'] and tl['editor'] and tl['channel'])
        self.assertTrue(all(0 <= d['y'] and d['y'] + d['size'] < tl['height'] for d in tl['danmaku']))

    def test_every_event_kind_is_drawn(self):
        film, parts = read('src/Film.jsx'), read('src/parts.jsx')
        drawn = set(re.findall(r"case '([a-z]+)':", film)) | {'shake', 'punch', 'tick'}   # the world transform and the counter
        kinds = {e['kind'] for e in self.timeline['events']}
        self.assertTrue(kinds)
        self.assertFalse(kinds - drawn, kinds - drawn)
        defined = exports(parts) | exports(read('src/grip.jsx')) | exports(read('src/corner.jsx'))   # + Film.jsx's own components
        defined |= set(re.findall(r'(?:export )?function ([A-Z][A-Za-z]+)\(', film)) | set(re.findall(r'const ([A-Z][A-Za-z]+) = \(', film))
        for component in set(re.findall(r'<([A-Z][A-Za-z]+)[ .\n{]', film)):
            self.assertIn(component, defined | {'AbsoluteFill', 'Sequence', 'React'}, component)
        lib_imports = set(re.findall(r"import \{([^}]*)\} from './lib';", parts + film))
        self.assertFalse({n.strip() for group in lib_imports for n in group.split(',') if n.strip()} - exports(read('src/lib.js')))
        for source in ('parts', 'grip', 'corner'):                # everything Film.jsx takes from its siblings is exported there
            for group in re.findall(r"import \{([^}]*)\} from './" + source + "';", film):
                self.assertFalse({n.strip() for n in group.split(',') if n.strip()} - exports(read(f'src/{source}.jsx')), source)

    def test_sound_names_match_between_timeline_and_synthesiser(self):
        timeline, sfx = read('python/timeline.py'), read('python/sfx.py')
        used = {s['name'] for s in self.sounds}
        made = set(re.findall(r"@register\('([a-z_0-9]+)'", sfx))
        self.assertTrue(used)
        self.assertFalse(used - made, used - made)

    def test_everything_the_example_timed_sits_on_the_eighth_note_grid(self):
        tl = self.timeline
        points = [x for s in tl['shots'] for x in (s['b0'], s['b1'])] + [k[0] for s in tl['shots'] for k in s['cam']]
        points += [x for e in tl['events'] for x in (e['beat'], e.get('out', e['beat']))]
        points += [(d['t'] - tl['beat0']) / tl['beatPeriod'] for d in tl['danmaku']]      # comments are exported in film seconds
        points += [(f / tl['fps'] - tl['beat0']) / tl['beatPeriod'] for f in tl['grip']['hits']]
        off = [k for k in points if abs(k * 2 - round(k * 2)) > 0.06]
        self.assertEqual(off, [])
        self.assertEqual(tl['shots'][0]['b0'] % 4, 0)            # the film starts on a bar line

    def test_mix_keeps_its_measured_corrections(self):
        mix = read('python/mix.py')
        self.assertRegex(mix, r"alimiter=[^'\"]*latency=1")       # in the filter chain itself: alimiter gives back its look-ahead only when asked
        self.assertLess(float(re.search(r'CEILING_DB = (-?[\d.]+)', mix).group(1)), -1.0)
        for name in ('def onsets(', 'def onset_lag(', 'def through('):   # the song is placed by its measured onsets
            self.assertIn(name, mix)
        audit = read('python/audit.py')
        self.assertIn('mix.onsets(', audit)
        self.assertIn('mix.through(', audit)
        self.assertIn('song_grid.measure(', audit)                # the grid in consts.py is measured against the song
        for tool, names in (('song_grid.py', ('def measure(', 'def hit_offset(', 'grid.json')),
                            ('song_strip.py', ('BEAT_PHASE', 'BEAT_PERIOD', 'review'))):
            text = read('python/' + tool)
            for name in names:
                self.assertIn(name, text, tool)
        build = read('python/build.py')
        self.assertIn("'--stamp'", build)
        self.assertIn('the pieces were rendered from', build)      # stale pieces are refused, by the hash of src/
        self.assertIn('stale or missing pieces are not joined', build)
        render = read('render.cjs')
        self.assertIn('Pieces of an earlier, longer cut are not part of this film', render)   # they would fail every later build

    def test_no_python_file_loads_a_name_that_is_bound_nowhere(self):
        """A rename that missed a line shows up here (the first cut of this template shipped a script that crashed on one)."""
        for f in sorted((TPL / 'python').glob('*.py')):
            self.assertEqual(undefined_names(f, TPL / 'python'), [], f.name)

    def test_python_files_compile_and_are_lf(self):
        files = sorted((TPL / 'python').glob('*.py'))
        self.assertEqual(len(files), 15)
        with tempfile.TemporaryDirectory() as tmp:                 # the byte-code goes elsewhere: nothing is left in the template
            for f in files:
                py_compile.compile(str(f), cfile=str(Path(tmp) / (f.name + 'c')), doraise=True)
                self.assertNotIn(b'\r', f.read_bytes(), f.name)
                self.assertNotIn('\t', f.read_text(encoding='utf8'), f.name)
        self.assertFalse((TPL / 'python' / '__pycache__').exists())
        for f in [p for p in TPL.rglob('*') if p.is_file()]:       # the folder is checked out with LF (.gitattributes)
            self.assertNotIn(b'\r', f.read_bytes(), str(f.relative_to(TPL)))

    def test_render_entry_has_no_machine_paths(self):
        render = read('render.cjs')
        self.assertNotRegex(render, r'[A-Za-z]:[\\/]|msedge|chrome\.exe|Program Files')
        self.assertIn('render.local.json', render)
        self.assertIn("argv.includes('--stamp')", render)

    def test_nothing_machine_specific_or_generated_ships(self):
        files = [p for p in TPL.rglob('*') if p.is_file()]
        self.assertFalse([p.name for p in files if p.suffix.lower() in {'.mp4', '.wav', '.png', '.jpg', '.m4a', '.local', '.pyc'} or p.name.endswith('.generated.json')])
        self.assertEqual(sorted(p.name for p in (TPL / 'src').iterdir()), ['Film.jsx', 'corner.jsx', 'grip.jsx', 'index.jsx', 'lib.js', 'parts.jsx'])
        text = '\n'.join(p.read_text(encoding='utf8', errors='replace') for p in files)
        self.assertNotRegex(text, r'[A-Za-z]:[\\/]{1,2}(Users|共享|Program)')
        terms = [t for t in os.environ.get('SKILL_PRIVATE_TERMS', '').split('|') if t]   # private names live outside the public repo
        if terms:
            self.assertFalse([t for t in terms if t in text])
        consts = read('python/consts.py')
        for placeholder in ("TITLE = '<片名>'", "SRC_NAME = '<录屏>.MP4'", "EDITOR = '<editor-model>'", "CHANNEL = '<channel-name>'",
                            "COLLECTION = '<合集名>'", "SONG_FILE = '<song>.m4a'"):
            self.assertEqual(consts.count(placeholder), 1, placeholder)

    def test_docs_point_at_the_template(self):
        skill = (SKILL / 'SKILL.md').read_text('utf8')
        self.assertIn('docs/song-grid.md', skill)
        self.assertIn('assets/remotion-song-grid', (SKILL / 'docs' / 'song-grid.md').read_text('utf8'))


if __name__ == '__main__':
    unittest.main()
