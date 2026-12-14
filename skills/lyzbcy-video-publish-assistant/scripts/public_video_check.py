"""Read the most recent public videos, without browser state or credentials."""
import argparse
import json
import re
from urllib.parse import urlencode
from urllib.request import urlopen


def get(url, **params):
    with urlopen(url+'?'+urlencode(params),timeout=22) as res:
        return json.load(res)


def videos(site, account, fetch=get):
    if site=='dailymotion':
        if not re.fullmatch('x[a-z0-9]+',account):
            raise ValueError('Use Studio channel ID')
        data=fetch('https://api.dailymotion.com/user/'+account+'/videos',
                   fields='id,title,duration,owner,private,published,status',limit=50)
        return [dict(id=x['id'],title=x['title'],seconds=x['duration'],
                     url='https://www.dailymotion.com/video/'+x['id'])
                for x in data['list'] if x['owner']==account and x['published'] is True
                and x['private'] is False and x['status']=='published'
                and re.fullmatch('x[a-z0-9]+',x['id'])]
    if site!='bluesky' or not re.fullmatch(r'[a-z0-9-]+(?:\.[a-z0-9-]+)+',account):
        raise ValueError('Expected a Bluesky handle without @')
    base='https://public.api.bsky.app/xrpc/'
    actor=fetch(base+'app.bsky.actor.getProfile',actor=account)
    if actor['handle']!=account:
        raise ValueError('Unexpected handle')
    did=actor['did']
    data=fetch(base+'app.bsky.feed.getAuthorFeed',actor=did,filter='posts_with_media',limit=50)
    items={}
    for row in data['feed']:
        post=row['post']
        uri=post['uri']
        if not uri.startswith('at://'+did+'/app.bsky.feed.post/') or post['author']['did']!=did:
            continue
        key=uri.split('/')[-1]
        media=post.get('embed') or {}
        if media.get('$type')!='app.bsky.embed.video#view' or not re.fullmatch('[a-z0-9]+',key):
            continue
        items[key]=dict(id=key,title=post['record']['text'],
                        url='https://bsky.app/profile/'+account+'/post/'+key)
    return list(items.values())


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('site',choices=['bluesky','dailymotion'])
    p.add_argument('account')
    args=p.parse_args()
    print(json.dumps(videos(args.site,args.account),ensure_ascii=False,indent=2))
