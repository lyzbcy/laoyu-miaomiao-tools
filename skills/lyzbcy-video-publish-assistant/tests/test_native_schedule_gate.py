import sys, unittest, hashlib, tempfile
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from browser import UIError
from extension_steps import x_schedule_label,x_match_scheduled_list,x_validate_ready,x_recover_selected_file,validate_qzone_video_say,source

class NativeScheduleTests(unittest.TestCase):
    def test_date_and_timezone(self):
        self.assertEqual(x_schedule_label('2026-12-03T19:30:00+08:00'),'Will send on Thu, Dec 3, 2026 at 7:30 PM')
        self.assertEqual(x_schedule_label('2026-12-04T00:00:00+08:00'),'Will send on Fri, Dec 4, 2026 at 12:00 AM')
        for v in ('2026-12-03T19:30:00+00:00','2026-12-03T19:30:01+08:00'):
            with self.assertRaises(UIError): x_schedule_label(v)
    def test_exact_scheduled_media(self):
        plan={'text':'approved','video':'clip.mp4','duration_seconds':27.8,'resolution':[1920,1080],'schedule_iso':'2026-12-03T19:30:00+08:00','scheduled_identity':'Day 1'}
        view={'text':'approved','native':'approved','video':True,'status':['clip.mp4: Ready'],'duration':27.8,'disabled':False,'width':1920,'height':1080,'button_text':'Schedule','schedule_labels':[x_schedule_label(plan['schedule_iso'])]}
        x_validate_ready(view,plan)
        for change in ({'height':2160},{'button_text':'Post'},{'schedule_labels':['wrong']}):
            with self.assertRaises(UIError):x_validate_ready(dict(view,**change),plan)
        with self.assertRaises(UIError):x_validate_ready(view,{k:v for k,v in plan.items() if k!='schedule_iso'})
        text='Unsent posts\nScheduled\n'+view['schedule_labels'][0]+'\nDay 1\napproved\n0:27'
        self.assertIn('Day 1',x_match_scheduled_list(text,plan))
        for bad in (text.replace('Day 1','Day 2'),text.replace('0:27','0:26'),text+'\n'+text):
            with self.assertRaises(UIError):x_match_scheduled_list(bad,plan)
    def test_no_redispatch_when_preview_exists(self):
        b=Mock();b.js.return_value={'video':True}
        self.assertEqual(x_recover_selected_file(b,'input','clip.mp4'),'preview_present')
        self.assertEqual(b.js.call_count,1)
    def test_one_native_input_notification_only(self):
        b=Mock();b.js.side_effect=[{'video':False},'selected_file_notified_once']
        self.assertEqual(x_recover_selected_file(b,'input','clip.mp4'),'selected_file_notified_once')
        self.assertEqual(b.js.call_count,2)
        code=b.js.call_args.args[0]
        self.assertIn('e.files.length!==1',code);self.assertIn('e.files[0].name!==c.name',code)
        self.assertEqual(code.count("new Event('change'"),1)
        b.send.assert_not_called()
    def test_qzone_album_never_proves_video_say(self):
        plan={'text':'approved description','account_id':'1234'}
        row={'tid':'native-say-id','owner':'1234','text':'approved description','video_marker':True}
        self.assertEqual(validate_qzone_video_say([row],plan)['native_id'],'native-say-id')
        for change in ({'tid':'','text':'undefined'},{'tid':'','album_id':'native-video-id'},{'video_marker':False},{'owner':'5678'}):
            with self.assertRaises(UIError):validate_qzone_video_say([dict(row,**change)],plan)
        with self.assertRaises(UIError):validate_qzone_video_say([row,row],plan)
    def test_qzone_placeholder_id_rejected(self):
        plan = {'text':'approved', 'account_id':'owner'}
        for tid in (None, '', 'undefined', 'null', 'None', 0, True):
            with self.assertRaises(UIError):
                validate_qzone_video_say([{'text':'approved','owner':'owner','tid':tid,'video_marker':True}], plan)

    def test_source_streams_and_rejects_file_change(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'video.mp4'; f.write_bytes(b'v'*1048580)
            plan={'video':str(f),'video_sha256':hashlib.sha256(b'v'*1048580).hexdigest()}
            with patch.object(Path,'read_bytes',side_effect=AssertionError('do not allocate the full video')):
                self.assertEqual(source(plan),str(f.resolve()))
                f.write_bytes(b'other')
                with self.assertRaises(UIError): source(plan)

if __name__=='__main__':unittest.main()
