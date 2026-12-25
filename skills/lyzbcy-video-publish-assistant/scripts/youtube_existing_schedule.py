"""Schedule an existing, checked Studio upload using YouTube Data API v3."""
import json
from datetime import datetime, timezone
from urllib.parse import urlencode

from youtube_api import BASE, http


def instant(value):
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('Schedule timezone is required')
    return parsed.astimezone(timezone.utc)


def schedule(receipt, token, persist, request=http, *, series):
    headers = {'Authorization': 'Bearer ' + token}

    def get(resource, **params):
        _, _, body = request('GET', BASE+'/youtube/v3/'+resource+'?'+urlencode(params), headers)
        return json.loads(body)['items']

    when = instant(receipt['schedule'])
    if when <= datetime.now(timezone.utc):
        raise ValueError('Schedule must be in the future')
    channels = get('channels', part='snippet', mine='true')
    if len(channels) != 1 or channels[0]['snippet']['title'] != receipt['account']:
        raise ValueError('OAuth channel does not match the approved account')
    vid = receipt['native_id']
    def read_video():
        videos = get('videos', part='snippet,status', id=vid)
        if len(videos) != 1 or videos[0]['id'] != vid:
            raise ValueError('Could not read the exact Studio upload')
        video = videos[0]
        snippet = video['snippet']
        if (snippet['channelId'] != channels[0]['id'] or snippet['title'] != receipt['title']
                or snippet['description'].strip() != receipt['description'].strip()
                or snippet['categoryId'] != '22'):
            raise ValueError('Stored YouTube metadata differs from the approved upload')
        status = video['status']
        if (status['privacyStatus'] != 'private' or status.get('containsSyntheticMedia') is not True
                or status.get('selfDeclaredMadeForKids') is not False):
            raise ValueError('Unexpected audience, disclosure, or privacy')
        return status

    meta = receipt['metadata_preflight']
    if (series not in meta['dropdowns'] or meta['native_url'] != 'https://youtu.be/'+vid
            or not any(s in receipt.get('copyright_check', '') for s in ('未发现任何问题','目前视频不受影响'))):
        raise ValueError('Studio checks or collection missing')
    status = read_video()
    current = status.get('publishAt')
    if current and instant(current) != when:
        raise ValueError('Existing remote schedule differs')
    if not current:
        if receipt.get('submission_attempted'):
            raise RuntimeError('Prior schedule mutation is awaiting readback')
        from local_queue_policy import require_active
        require_active('youtube')
        update = {k:status[k] for k in ('privacyStatus','embeddable','license','publicStatsViewable',
                  'selfDeclaredMadeForKids','containsSyntheticMedia') if k in status}
        update['publishAt'] = when.isoformat()
        receipt.update(status='submission_pending_readback', submission_attempted=True,
                       attempted_at=datetime.now().astimezone().isoformat(), schedule_transport='youtube_data_api')
        persist(receipt)
        request('PUT', BASE+'/youtube/v3/videos?part=status', dict(headers, **{'Content-Type':'application/json'}),
                json.dumps({'id':vid, 'status':update}).encode())
    confirmed = read_video()
    if not confirmed.get('publishAt') or instant(confirmed['publishAt']) != when:
        raise RuntimeError('YouTube schedule readback pending')
    receipt.update(status='scheduled_verified_4k', submission_attempted=True, native_publish_at=confirmed['publishAt'],
                   verified_at=datetime.now().astimezone().isoformat(), schedule_transport='youtube_data_api',
                   native_source_quality='Verified 3840x2160 upload source')
    persist(receipt)

