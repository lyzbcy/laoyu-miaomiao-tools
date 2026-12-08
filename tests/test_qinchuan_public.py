"""勤川剧本 skill 的公开发行检查：只分发重构示例，版本与站点同步。"""
from pathlib import Path
import re
import subprocess
import sys
import unittest

R = Path(__file__).resolve().parents[1]
S = R / 'skills' / 'lyzbcy-qinchuan-scriptwriter'


def run(*args):
    return subprocess.run([sys.executable, '-X', 'utf8', *[str(a) for a in args]], capture_output=True, text=True,
                          encoding='utf8', errors='replace', timeout=120)


class QinchuanPublic(unittest.TestCase):
    def test_public_lint_passes(self):
        r = run(S / 'scripts' / 'verify_quotes.py', 'lint')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_package_check_passes(self):
        r = run(R / 'scripts' / 'package_skill.py', S.name, '--check')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_versions_and_links_agree(self):
        version = re.search(r'^\s+version:\s*["\']?([\d.]+)', (S / 'SKILL.md').read_text(encoding='utf8'), re.M)[1]
        self.assertIn('## [' + version + ']', (S / 'CHANGELOG.md').read_text(encoding='utf8'))
        html = (R / 'docs' / 'index.html').read_text(encoding='utf8')
        self.assertIn('勤川剧本法 · v' + version, html)
        self.assertIn('9) lyzbcy-qinchuan-scriptwriter（勤川剧本法编剧 · v' + version + '）', html)
        row = next(x for x in (R / 'README.md').read_text(encoding='utf8').splitlines() if '`lyzbcy-qinchuan-scriptwriter`' in x)
        self.assertIn('v' + version, row)
        links = set(re.findall(r'https://github\.com/lyzbcy/laoyu-miaomiao-tools/releases/download/[^\s"<>\)]+/lyzbcy-qinchuan-scriptwriter\.zip', html))
        self.assertEqual(len(links), 1)
        self.assertIn(links.pop(), row)

    def test_examples_are_reconstructed(self):
        lib = (S / 'references' / '范例库.md').read_text(encoding='utf8')
        self.assertIn('重构示例', lib.splitlines()[0])
        self.assertNotIn('逐字摘录', lib)
        self.assertEqual(len(re.findall(r'^### \d+\.', lib, re.M)), 15)

    def test_stat_still_works_on_sample(self):
        r = run(S / 'scripts' / 'verify_quotes.py', 'stat', S / 'evals' / '样张-就我没觉醒-第1集.md')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('△行:', r.stdout)


if __name__ == '__main__':
    unittest.main()
