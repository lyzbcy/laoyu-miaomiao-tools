"""Optional per-device holds. Never edit manifests, grants or existing receipts."""
import json
from pathlib import Path

ALIASES = {'小红书': 'xiaohongshu', 'xhs': 'xiaohongshu', 'rednote': 'xiaohongshu'}


def canonical(site):
    if not isinstance(site, str) or not site.strip():
        raise ValueError('Expected a non-empty platform key')
    key = site.strip().lower()
    return ALIASES.get(key, key)


def holds():
    # Re-read before a new write. An absent file preserves the default behavior.
    path = Path.home() / '.config' / 'lyzbcy-video-publish-assistant' / 'queue.json'
    try:
        raw = path.read_text(encoding='utf-8-sig')
    except FileNotFoundError:
        if path.is_symlink():
            raise ValueError('Broken queue settings link')
        return frozenset()
    config = json.loads(raw)
    if not isinstance(config, dict) or not isinstance(config.get('paused'), list):
        raise ValueError('Local queue settings require a paused array')
    return frozenset(canonical(item) for item in config['paused'])


def paused(site):
    return canonical(site) in holds()


def require_active(site):
    if paused(site):
        raise ValueError('Platform paused in local queue settings')


def check_extension(action, plan):
    if action in ('x-inspect', 'x-confirm', 'x-confirm-scheduled', 'article-check', 'wechat-confirm'):
        return
    fixed = {'x-prepare': 'x', 'x-submit': 'x', 'channels-upload': 'wechat_channels',
             'channels-order': 'wechat_channels'}
    if action in fixed:
        require_active(fixed[action])
    elif holds():
        # Generic media steps cannot infer the platform from the file name.
        require_active(plan.get('platform'))
