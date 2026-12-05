"""The song-grid template as it ships: the example timeline runs in a fresh layout and names only what exists, the
sound names match the synthesiser, the mix keeps its measured corrections, the lyric caption and its timing tools do
what they say, and nothing machine-specific is in the folder."""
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


def parameters(f):
    a = f.args
    names = {p.arg for p in a.args + a.posonlyargs + a.kwonlyargs}
    return names | {p.arg for p in (a.vararg, a.kwarg) if p}


def binds(node, names):
    """What one statement or expression binds: a name it assigns or deletes, an import, a handler, a `global`."""
    if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
        names.add(node.id)
    elif isinstance(node, ast.Import):
        names.update((a.asname or a.name).split('.')[0] for a in node.names)
    elif isinstance(node, ast.ImportFrom):
        names.update((a.asname or a.name) for a in node.names if a.name != '*')
    elif isinstance(node, ast.ExceptHandler) and node.name:
        names.add(node.name)
    elif isinstance(node, (ast.Global, ast.Nonlocal)):
        names.update(node.names)
    elif isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name:
        names.add(node.name)
    elif isinstance(node, ast.MatchMapping) and node.rest:
        names.add(node.rest)


def own_names(scope):
    """What one scope binds itself: the whole file or one function, its parameters included. The functions and classes
    defined in it are names of this scope; what they bind is theirs."""
    names, stack = set(), [scope]
    while stack:
        node = stack.pop()
        for child in ast.iter_child_nodes(node):
            binds(child, names)
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(child.name)
            else:
                stack.append(child)                         # a lambda binds nothing here; its body is its own scope
    return names


def undefined_names(path, folder):
    """Lines where a function loads a name that nothing it can see binds: not a builtin, not bound in that function or
    in the ones around it, not at the top of the file, and not a top-level name of a module it star-imports (those
    modules must be in `folder`). One function's locals are not another's: the first smoke test of this template asked
    for a `period` that only its own `steps()` had bound, and its caption check never ran. A name used before the
    line that binds it is left to running the code."""
    tree = ast.parse(path.read_text(encoding='utf8'))
    visible = own_names(tree) | set(dir(builtins)) | {'__file__', '__name__', '__doc__'}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and any(a.name == '*' for a in node.names):
            source = folder / f'{node.module}.py'
            if not source.is_file():
                return []                                    # cannot see into it: say nothing
            visible |= own_names(ast.parse(source.read_text(encoding='utf8')))
    found = []

    def walk(node, seen):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                walk(child, seen | own_names(child) | parameters(child))
            elif isinstance(child, ast.ClassDef):
                walk(child, seen)                            # a class body sees what encloses it; what it binds is reached by attribute
            else:
                if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Load) and child.id not in seen:
                    found.append((child.lineno, child.id))
                walk(child, seen)
    walk(tree, visible)
    return sorted(set(found))


def printed_headings(scope):
    """The headings a function prints, in order: what it says it checks."""
    return [n.args[0].value for n in ast.walk(scope) if isinstance(n, ast.Call) and getattr(n.func, 'id', '') == 'print'
            and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str)]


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
        defined = exports(parts) | exports(read('src/grip.jsx')) | exports(read('src/corner.jsx')) | exports(read('src/lyrics.jsx'))   # + Film.jsx's own

        defined |= set(re.findall(r'(?:export )?function ([A-Z][A-Za-z]+)\(', film)) | set(re.findall(r'const ([A-Z][A-Za-z]+) = \(', film))
        for component in set(re.findall(r'<([A-Z][A-Za-z]+)[ .\n{]', film)):
            self.assertIn(component, defined | {'AbsoluteFill', 'Sequence', 'React'}, component)
        lib_imports = set(re.findall(r"import \{([^}]*)\} from './lib';", parts + film + read('src/lyrics.jsx')))
        self.assertFalse({n.strip() for n in re.findall(r"import \{([^}]*)\} from './parts';", read('src/lyrics.jsx'))[0].split(',')} - exports(parts))
        self.assertFalse({n.strip() for group in lib_imports for n in group.split(',') if n.strip()} - exports(read('src/lib.js')))
        for source in ('parts', 'grip', 'corner', 'lyrics'):       # everything Film.jsx takes from its siblings is exported there
            for group in re.findall(r"import \{([^}]*)\} from './" + source + "';", film):
                self.assertFalse({n.strip() for n in group.split(',') if n.strip()} - exports(read(f'src/{source}.jsx')), source)

    def test_the_caption_of_the_example_is_well_formed(self):
        """The example's lyric lines as the renderer and audit.py read them: every unit on the quarter-note grid and in
        singing order, the translation with as many phrases, every line out after its last unit and before the next."""
        lines = self.timeline['lyrics']
        self.assertGreaterEqual(len(lines), 2)
        self.assertTrue(any(any(ord(c) < 128 and c.isalpha() for c in u) for l in lines for u in l['units']), 'no line of Latin words')
        self.assertTrue(any(not all(ord(c) < 128 for c in u) for l in lines for u in l['units']), 'no line of Chinese characters')
        endcard = next(e['beat'] for e in self.timeline['events'] if e['kind'] == 'endcard')
        for i, l in enumerate(lines):
            self.assertEqual(len(l['units']), len(l['beats']))
            self.assertEqual(len(l['units']), len(l['phrase']))
            for b in l['beats'] + [l['out']]:
                self.assertAlmostEqual(b * 4, round(b * 4), places=6, msg=(l['text'], b))
            self.assertEqual(l['beats'], sorted(set(l['beats'])), l['text'])
            self.assertEqual(len(set(l['phrase'])), len(l['en']), l['text'])
            self.assertLess(l['beats'][-1], l['out'])
            self.assertLessEqual(l['out'], lines[i + 1]['beats'][0] if i + 1 < len(lines) else endcard)
            self.assertLess(l['out'], endcard if i + 1 == len(lines) else self.timeline['endBeat'] + 1)
            self.assertTrue(all(0 <= k < len(l['beats']) for k in list(l['key']) + [int(k) for k in l['emoji']]), l['text'])
        self.assertTrue(any(b * 2 != int(b * 2) for l in lines for b in l['beats']), 'no unit between the half beats')
        self.assertIn("'lyrics':", read('python/timeline.py').replace('lyrics=lyric_rows()', "'lyrics': lyric_rows()"))   # exported with the timeline

    def test_hit_clips_carry_their_whole_shot(self):
        """A hit clip is cut with its wind-up and the whole shot: with a long wind-up on a short shot, the first version
        cut too few frames and froze the impact itself."""
        prep, audit = read('python/prep.py'), read('python/audit.py')
        self.assertIn("n, speed = clip['n'] + clip['pre'], clip['speed']", prep)
        self.assertIn("|{clip['pre']}|", prep)                    # the signature: a changed wind-up cuts the clip again
        self.assertIn('def clip_frames(', audit)
        self.assertIn('carry their whole shot', audit)

    def run_tool(self, name, *args):
        return subprocess.run([sys.executable, name, *map(str, args)], cwd=self.build, capture_output=True, text=True, encoding='utf-8', errors='replace')

    def timed(self, rows, clock=1.0, name='timed.json'):
        """A timing file for lyric_fit.py. rows are (text, translation, beats, ms): None has a unit exactly on its beat,
        a number that many ms from it."""
        period, phase = (float(re.search(rf'^{n} = ([\d.]+)', read('python/consts.py'), re.M).group(1)) for n in ('BEAT_PERIOD', 'BEAT_PHASE'))
        folder = self.build / 'review' / 'lyrics'
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / name
        path.write_text(json.dumps(dict(clock=clock, lines=[dict(text=t, en=e, start=[round((phase + k * period - clock) * 1000 + (d or 0), 3)
                                                                        for k, d in zip(ks, ds)])
                                                           for t, e, ks, ds in rows]), ensure_ascii=False), 'utf-8')
        return path, period, phase

    def test_lyric_fit_puts_every_unit_on_the_quarter_grid(self):
        path, period, phase = self.timed([('第一句|示例', 'a | b', [6, 6.25, 6.5, 6.75, 7], [None] * 5), ('词|word', 'x | y', [8, 8.5], [None] * 2)])
        r = self.run_tool('lyric_fit.py', path)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("lyric('第一句|示例', [6, 6.25, 6.5, 6.75, 7], 'a | b')", r.stdout)
        self.assertIn("lyric('词|word', [8, 8.5], 'x | y')", r.stdout)           # a Chinese character and a Latin word: one unit each
        self.assertIn(': 0 units', r.stdout)                                      # nothing to look at: everything was on the grid
        self.assertTrue((path.parent / 'fit.json').is_file())

    def test_lyric_fit_marks_what_has_to_be_listened_to(self):
        # a unit more than 0.06 beat from any quarter beat: snapped to the nearest one and said
        period = float(re.search(r'^BEAT_PERIOD = ([\d.]+)', read('python/consts.py'), re.M).group(1))
        off = 0.09 * period * 1000                                   # 0.09 beat in ms: past LOOK (0.06), short of half a quarter
        path, period, phase = self.timed([('三个字', 'a', [6.5, 7, 7.5], [-off, None, off])])
        r = self.run_tool('lyric_fit.py', path)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("lyric('三个字', [6.5, 7, 7.5], 'a')", r.stdout)
        self.assertEqual(r.stdout.count('LOOK: loose'), 2)
        self.assertIn('2 of 3 units to look at', r.stdout)
        # two units on one quarter beat: the later one moves on by a quarter and is said; 20 ms apart is still two beats
        path, period, phase = self.timed([('两个', 'a', [8, 8.25], [None, 20])], name='two.json')
        r = self.run_tool('lyric_fit.py', path)
        self.assertIn("lyric('两个', [8, 8.25], 'a')", r.stdout)
        self.assertNotIn('moved on', r.stdout)
        path, period, phase = self.timed([('两个', 'a', [8, 8], [None, 5])], name='two.json')
        r = self.run_tool('lyric_fit.py', path)
        self.assertIn("lyric('两个', [8, 8.25], 'a')", r.stdout)
        self.assertIn('LOOK: moved on', r.stdout)

    def test_lyric_fit_takes_the_units_the_speech_model_agrees_on_from_the_model(self):
        path, period, phase = self.timed([('一样|一样', 'a | b', [6, 6.5, 7, 7.5], [None] * 4), ('一样|一样', 'c | d', [8, 8.5, 9, 9.5], [None] * 4)])

        def heard(beats, gone=None, scattered=None):
            """What lyric_vote.py writes for a line: per unit its time in the file (song clock), what the model heard, and
            how far the model's windows disagreed."""
            rows = [dict(unit=c, timed=round(phase + k * period, 4), heard=round(phase + h * period, 4), n=6, iqr_ms=10)
                    for c, k, h in zip('一样一样', beats[0], beats[1])]
            for i in gone or ():
                rows[i].update(heard=None, n=0, iqr_ms=None)
            for i in scattered or ():
                rows[i]['iqr_ms'] = 400
            return dict(text='一样|一样', windows=6, clock=1.0, rows=rows)
        # the model hears the first line's second unit a quarter beat later than the file has it, and its third unit not at all;
        # the second line (the same words sung again) gets the second entry
        vote = path.with_name('vote.json')
        vote.write_text(json.dumps([heard(([6, 6.5, 7, 7.5], [6, 6.75, 7, 7.5]), gone=[2]), heard(([8, 8.5, 9, 9.5], [8, 8.5, 9.25, 9.5]), scattered=[1])],
                                   ensure_ascii=False), 'utf-8')
        r = self.run_tool('lyric_fit.py', path, '--vote', vote)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("lyric('一样|一样', [6, 6.75, 7, 7.5], 'a | b')", r.stdout)   # agreed units from the model, the unheard one from the file
        self.assertIn("lyric('一样|一样', [8, 8.5, 9.25, 9.5], 'c | d')", r.stdout)  # the unit the windows scatter over stays with the file
        self.assertIn('the timing has it at 6.5', r.stdout)                      # model and timing a quarter beat apart: said
        self.assertIn('6 units where the speech model', r.stdout)
        self.assertIn('2 from the timing file', r.stdout)

    def test_lyric_fit_refuses_a_file_that_does_not_add_up(self):
        path, period, phase = self.timed([('三个字', 'a', [6, 6.5], [None, None])])      # three units, two start times
        r = self.run_tool('lyric_fit.py', path)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('3 units but 2 start times', r.stdout + r.stderr)
        path, period, phase = self.timed([('两|句', 'a', [6, 6.5], [None, None])])      # two phrases, a translation with one
        r = self.run_tool('lyric_fit.py', path)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('2 phrases, the translation has 1', r.stdout + r.stderr)

    def test_lyric_fit_polishes_the_clock(self):
        path, period, phase = self.timed([('四|个|字', 'a | b | c', [6, 6.5, 7], [None] * 3)])     # on the grid with a clock of 1.0 s
        data = json.loads(path.read_text('utf-8'))
        data['clock'] = 1.04                                                           # the file says 1.04 s: every unit is 40 ms late
        path.write_text(json.dumps(data, ensure_ascii=False), 'utf-8')
        r = self.run_tool('lyric_fit.py', path)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.count('LOOK: loose'), 3)                            # without the polish the timing is visibly off the grid
        r = self.run_tool('lyric_fit.py', path, '--fit-clock')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r'clock 1\.04 s -> 1(\.0[0-5])? s')                  # found again within 5 ms
        self.assertIn("lyric('四|个|字', [6, 6.5, 7], 'a | b | c')", r.stdout)
        self.assertIn(': 0 units', r.stdout)

    def test_lyric_vote_never_downloads_a_model(self):
        path, period, phase = self.timed([('一句', 'a', [6, 6.5], [None, None])])
        path.with_name('vote.json').unlink(missing_ok=True)                        # an earlier test left one there
        empty = self.build / 'no-model'
        empty.mkdir()
        r = self.run_tool('lyric_vote.py', path, '--model', empty)
        self.assertNotEqual(r.returncode, 0)                                    # no model: it says so and stops
        self.assertIn('Nothing is downloaded', r.stdout + r.stderr)
        self.assertFalse((path.parent / 'vote.json').exists())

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
        """A rename that missed a line shows up here (the first cut of this template shipped a script that crashed on
        one; its first smoke test asked for a name that only one of its own functions had bound)."""
        for f in [*sorted((TPL / 'python').glob('*.py')), Path(__file__).with_name('smoke_song_grid.py')]:
            self.assertEqual(undefined_names(f, TPL / 'python'), [], f.name)

    def test_the_name_check_tells_one_functions_locals_from_another(self):
        """A name only a sibling function binds: the flat check that ran before could not see one, and the smoke test
        of this template shipped with one."""
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / 'x.py'
            f.write_text('def a():\n    period = 1\n\n\ndef b():\n    return period\n', 'utf8')
            self.assertEqual(undefined_names(f, Path(tmp)), [(6, 'period')])
            f.write_text('def a():\n    period = 1\n\n    def b():\n        return period\n    return b()\n', 'utf8')
            self.assertEqual(undefined_names(f, Path(tmp)), [])                      # bound in the function around it: visible

    def test_the_audit_checks_the_timeline_whether_or_not_it_has_a_caption(self):
        """The caption is optional. The first cut of it had moved the song, the grid and the assets behind the "no lyric
        caption" return, and a timeline without it was accepted with three groups of checks never run."""
        functions = {n.name: n for n in ast.parse(read('python/audit.py')).body if isinstance(n, ast.FunctionDef)}
        groups = lambda name: [h for h in printed_headings(functions[name]) if h.startswith('[timeline]')]
        self.assertEqual(len(groups('timeline_checks')), 4, groups('timeline_checks'))
        self.assertEqual(groups('lyric_checks'), [])
        self.assertEqual([h for h in printed_headings(functions['lyric_checks']) if h.startswith('[lyrics]')],
                         ['[lyrics] the caption: every unit on the quarter-note grid, inside the film, in singing order',
                          '[lyrics] no lyric caption in this timeline'])

    def test_python_files_compile_and_are_lf(self):
        files = sorted((TPL / 'python').glob('*.py'))
        self.assertEqual(len(files), 19)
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
        self.assertEqual(sorted(p.name for p in (TPL / 'src').iterdir()), ['Film.jsx', 'corner.jsx', 'grip.jsx', 'index.jsx', 'lib.js', 'lyrics.jsx', 'parts.jsx'])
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
