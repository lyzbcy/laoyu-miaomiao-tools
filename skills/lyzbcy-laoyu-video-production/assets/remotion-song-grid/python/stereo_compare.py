"""Build the approved edits into a 3:4 stereo comparison."""
from pathlib import Path
import argparse
import re
import subprocess
from PIL import Image, ImageDraw, ImageFont
import numpy as np

W, H = 1440, 1920
X, Y, PANEL_W, PANEL_H, STEP = 16, 144, 1408, 792, 960
FONTS = Path('C:/Windows/Fonts')


def font(name, size):
    return ImageFont.truetype(str(FONTS / name), size)


def frames_of(video, path):
    """Length of a video stream in frames: read from the header when it has the count (mp4, mov), counted by decoding
    otherwise (mkv and flv carry neither a count nor a stream duration)."""
    count = str(video.get('nb_frames', ''))
    if count.isdigit():
        return int(count)
    counted = subprocess.check_output(['ffprobe','-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=nb_read_frames',
                                       '-of','csv=p=0',str(path)])
    return int(re.search(r'\d+', counted.decode()).group())


def backdrop(frame_path, top_label, bottom_label):
    # Warm charcoal for the narrative cut, blue charcoal for the beat cut.
    tile_x = np.linspace(0, 1, W)[None, :, None]
    colors = [((43, 35, 30), (24, 24, 28)), ((25, 40, 43), (19, 26, 33))]
    rows = []
    for start, end in colors:
        line = np.asarray(start) * (1-tile_x) + np.asarray(end) * tile_x
        rows.append(np.repeat(line.astype('uint8'), STEP, axis=0))
    canvas = Image.fromarray(np.vstack(rows))
    draw = ImageDraw.Draw(canvas)
    labels = [
        ('上方  /  版本 A', top_label, 'L', '左声道', '#f3c575', '#544431'),
        ('下方  /  版本 B', bottom_label, 'R', '右声道', '#94dcda', '#355052'),
    ]
    for i, (edition, model, ear, channel, accent, line) in enumerate(labels):
        y = i*STEP
        draw.rounded_rectangle((41, y+29, 49, y+119), radius=4, fill=accent)
        draw.text((69, y+20), edition, font=font('msyhbd.ttc', 30), fill=accent)
        draw.text((66, y+52), model, font=font('seguisb.ttf', 64), fill='#fff8ea')
        draw.rounded_rectangle((1133, y+44, 1388, y+108), radius=32, outline=line, width=2)
        draw.ellipse((1145, y+53, 1191, y+99), fill=accent)
        draw.text((1168,y+74), ear, font=font('segoeuib.ttf', 28), anchor='mm', fill='#152025')
        draw.text((1212,y+72), channel, font=font('msyhbd.ttc', 35), anchor='lm',fill='#f7f2e7')
        draw.rectangle((X-1, y+Y-1, X+PANEL_W, y+Y+PANEL_H), outline=line)
    canvas.save(frame_path)


def main(args):
    import json
    import tempfile
    def probe(path):
        result = subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(path)])
        return json.loads(result)
    if args.output.exists():
        raise SystemExit('Output already exists; choose a new path')
    for label in (args.top_label,args.bottom_label):
        if not label.strip() or font('seguisb.ttf',64).getlength(label)>1030:
            raise SystemExit('Model label is empty or too long')
    lengths = []                                      # in frames: compared as whole frames, a frame is the tolerance
    for path in (args.top,args.bottom):
        media = probe(path)
        video = next(x for x in media['streams'] if x['codec_type']=='video')
        audio = next(x for x in media['streams'] if x['codec_type']=='audio')
        if (video['width'],video['height']) != (1920,1080) or video['avg_frame_rate']!='60/1' or audio['channels']!=2:
            raise SystemExit('Use 1920x1080 60fps stereo source edits')
        lengths.append(frames_of(video, path))
    if abs(lengths[0]-lengths[1])>1:                  # durations as ffprobe prints them round a one-frame gap to more than one
        raise SystemExit('Align the complete video durations and music first')
    if not args.aligned:
        raise SystemExit('Measure the music alignment first, then pass --aligned')
    with tempfile.TemporaryDirectory() as td:
        frame_path=Path(td)/'frame.png'
        backdrop(frame_path,args.top_label,args.bottom_label)
        render(args,frame_path)


def render(args,frame_path):
    cmd=['ffmpeg','-nostdin','-hide_banner','-loglevel','warning','-stats_period','12','-n']
    for path in (args.top, args.bottom):
        cmd += ['-threads','3','-i',str(path)]
    cmd += ['-framerate','60','-i',str(frame_path),'-filter_complex_threads','3']
    graph = [
        '[2:v]scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p,loop=loop=-1:size=1:start=0,setpts=N/(60*TB)[base]',
        f'[0:v]scale={PANEL_W}:{PANEL_H}:flags=lanczos,setsar=1[upper]',
        f'[1:v]scale={PANEL_W}:{PANEL_H}:flags=lanczos,setsar=1[lower]',
        f'[base][upper]overlay={X}:{Y}:shortest=1[first]',
        f'[first][lower]overlay={X}:{Y+STEP}:shortest=1,setsar=1[v]',
    ]
    graph += [
            '[0:a]pan=mono|c0=0.5*c0+0.5*c1[l]',
            '[1:a]pan=mono|c0=0.5*c0+0.5*c1[r]',
            '[l][r]join=inputs=2:channel_layout=stereo:map=0.0-FL|1.0-FR[a]',
        ]
    cmd += ['-filter_complex',';'.join(graph),'-map','[v]']
    cmd += ['-map','[a]','-c:v','libx264','-threads','4','-preset','veryfast','-crf','17',
            '-g','120','-pix_fmt','yuv420p','-colorspace','bt709','-color_primaries','bt709',
            '-color_trc','bt709','-color_range','tv','-c:a','aac','-b:a','320k','-ar','48000',
            '-movflags','+faststart',str(args.output)]
    subprocess.run(cmd,check=True)


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--top',type=Path,required=True)
    parser.add_argument('--bottom',type=Path,required=True)
    parser.add_argument('--top-label',required=True)
    parser.add_argument('--bottom-label',required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--aligned',action='store_true',help='Confirm measured music alignment of the supplied edits')
    main(parser.parse_args())
