import math,os,re,unittest
from pathlib import Path

SKILL=Path(__file__).resolve().parents[2]
TPL=SKILL/'assets'/'remotion-game-highlights'

def read(name):return (TPL/name).read_text(encoding='utf8')
def between(text,start,end):return text[text.index(start):text.index(end,text.index(start))]
def exports(text):
    names=set(re.findall(r'export (?:function|const) ([A-Za-z_0-9]+)',text))
    for block in re.findall(r'export const \{([^}]*)\}',text):names|={part.split(':')[-1].strip() for part in block.split(',') if part.strip()}
    return names

class GameHighlightsTemplateTests(unittest.TestCase):
    def test_film_only_uses_declared_assets_and_parts(self):
        film=read('src/Film.jsx');timeline=read('python/timeline.py');parts=read('src/parts.jsx');lib=read('src/lib.js')
        stickers=set(re.findall(r"^\s+'([a-z_0-9]+)':",between(timeline,'STICKER_PICKS = {','}\n'),re.M))
        used=set(re.findall(r'<Sticker name=["{]([a-z_0-9]+)',film))
        self.assertTrue(used);self.assertFalse(used-stickers,used-stickers)
        stills=set(re.findall(r"\('([a-z_0-9]+)',",between(timeline,'STILLS = [',']\n')))
        self.assertFalse(set(re.findall(r'stills/([a-z_0-9]+)\.png',film))-stills)
        clips=set(re.findall(r"^\s+\('([a-z_0-9]+)',",between(timeline,'_CLIP_DEFS = [',']\n'),re.M))
        self.assertEqual(len(clips),17)
        for used_ids in (re.findall(r'<Shot id="([a-z_0-9]+)"',film),re.findall(r'clip="([a-z_0-9]+)"',film)):   # lenses replay real clips
            self.assertTrue(used_ids);self.assertFalse(set(used_ids)-clips,set(used_ids)-clips)
        original=re.search(r"^ORIGINAL = dict\(([^)]*)",timeline,re.M).group(1)   # clips that keep their game audio
        self.assertFalse(set(re.findall(r'([a-z_0-9]+)=',original))-clips)
        keys=set(re.findall(r"([A-Za-z_0-9]+): \[",between(film,'const KEYS = {','};\n')))
        self.assertTrue(keys);self.assertFalse(set(re.findall(r'KEYS\.([A-Za-z_0-9]+)',film))-keys)
        imported=re.search(r"import \{([^}]*)\} from './parts';",film).group(1)
        exported=exports(parts)
        self.assertFalse({n.strip() for n in imported.split(',') if n.strip()}-exported)
        lib_imports=set(re.findall(r"import \{([^}]*)\} from './lib';",parts+film))
        lib_exports=exports(lib)
        for group in lib_imports:self.assertFalse({n.strip() for n in group.split(',') if n.strip()}-lib_exports)
    def test_sound_names_match_between_timeline_and_synthesiser(self):
        timeline=read('python/timeline.py');sfx=read('python/sfx.py')
        used=set(re.findall(r"\(\s*[\d.]+,\s*'([a-z_0-9]+)'",between(timeline,'SFX_EVENTS = [',']\n')))
        made=set(re.findall(r"@register\('([a-z_0-9]+)'",sfx))
        self.assertTrue(used);self.assertFalse(used-made,used-made);self.assertFalse(made-used,made-used)
    def test_render_entry_has_no_machine_paths(self):
        render=read('render.cjs')
        self.assertNotRegex(render,r'[A-Za-z]:[\\/]|msedge|chrome\.exe|Program Files')
        self.assertIn('render.local.json',render)
    def test_no_machine_paths_ship(self):
        text='\n'.join(p.read_text(encoding='utf8',errors='replace') for p in TPL.rglob('*') if p.is_file())
        self.assertNotRegex(text,r'[A-Za-z]:[\\/]{1,2}(Users|共享|Program)')
        terms=[t for t in os.environ.get('SKILL_PRIVATE_TERMS','').split('|') if t]   # private names live outside the public repo
        if terms:self.assertFalse([t for t in terms if t in text])
    def test_audio_tempo_chain_stays_inside_ffmpeg_range(self):
        mix=read('python/mix.py');ns={}
        exec(mix[mix.index('def atempo'):mix.index('def song_track')],ns)
        for speed in (1.05,1.2102,0.4988,0.1562,3.2,0.5,2.0):
            chain=[float(p.split('=')[1]) for p in ns['atempo'](speed).split(',')]
            self.assertTrue(chain and all(0.5<=p<=2 for p in chain),chain)
            self.assertAlmostEqual(speed,math.prod(chain),places=4)

if __name__=='__main__':unittest.main()
