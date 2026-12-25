"""Offline reconciliation of a truncated author-feed caption with the same public detail.
This module cannot upload, submit or write a receipt.
"""
import math
import re


def verify_detail(receipt, candidates, detail, *, uid, duration):
    """Use original posts() rows and isolated author-post fields, never full page text."""
    if (receipt.get('platform') != 'weibo' or receipt.get('mode') != 'immediate'
            or receipt.get('status') != 'submission_pending_readback'
            or receipt.get('submission_attempted') is not True):
        raise ValueError('Only an existing pending submission may be reconciled')
    caption = receipt['description']
    if not isinstance(caption, str) or not caption.strip() or not caption.splitlines()[0].strip():
        raise ValueError('Missing approved caption')
    if not re.fullmatch(r'[0-9]+', uid):
        raise ValueError('Missing account identity')
    first = caption.splitlines()[0]
    matches = [p for p in candidates if p['uid'] == uid and
               (p.get('text') or '').partition('\n')[0].rstrip('\r') == first]
    if len(matches) != 1:
        raise ValueError('Expected exactly one first-line match')
    post = matches[0]
    prefix = post['text'].rstrip(' \r\n\t\u200b…')
    if not caption.startswith(prefix) or len(prefix) >= len(caption):
        raise ValueError('Feed excerpt is not a truncated prefix')
    if (not re.fullmatch(r'[a-zA-Z0-9]+', post['id']) or
            not re.fullmatch(r'[0-9]+', str(post.get('media', '')))):
        raise ValueError('Missing post or video identifier')
    if (receipt.get('native_id', post['id']) != post['id'] or
            receipt.get('media_id', post['media']) != post['media']):
        raise ValueError('Existing identifier differs')
    url = f"https://weibo.com/{uid}/{post['id']}"
    if (detail['url'] != url or detail['uid'] != uid or detail['id'] != post['id']
            or detail['media'] != post['media'] or detail['text'] != caption):
        raise ValueError('Detail, media or exact caption mismatch')
    for item in (post, detail):
        if (item['type'] != 'video' or type(item['visibility']) is not int
                or item['visibility'] != 0):
            raise ValueError('Public video not confirmed')
        for number in (duration, item['duration']):
            if type(number) not in (int, float) or not math.isfinite(number) or number <= 0:
                raise ValueError('Missing finite duration')
        if abs(item['duration'] - duration) > 1.5:
            raise ValueError('Duration mismatch')
    return dict(post, text=caption)
