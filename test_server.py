import io, os, json, shutil, subprocess, sys, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import diagnose
import server as s

def rpc(method, **params):
    return dict(jsonrpc='2.0',id=1,method=method,params=params)

class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve()
        self.config = self.folder / 'config.local.json'
        self.log = self.folder / 'audit.jsonl'
        self.config.write_text('{}', encoding='utf-8')
        env = {k:v for k,v in os.environ.items() if not k.startswith('QIDI_')}
        env.update(QIDI_CONFIG=str(self.config), QIDI_HOST='10.0.0.1', QIDI_PORT='80',
                   QIDI_CAMERA='0', QIDI_AUDIT=str(self.log), QIDI_CATALOG='')
        override = patch.dict(os.environ, env, clear=True)
        override.start()
        self.addCleanup(override.stop)

    def test_config(self):
        config = dict(QIDI_HOST='10.0.0.2', QIDI_PORT='7125', QIDI_CAMERA='1',
                      QIDI_AUDIT='audit.jsonl', QIDI_CATALOG='catalog.cfg', QIDI_SCHEMA='schema.json')
        self.config.write_text(json.dumps(config), encoding='utf-8')
        for key in config:
            os.environ.pop(key, None)
        (self.folder / 'catalog.cfg').write_text('[fila1]\nfilament=Sample PLA\n', encoding='utf-8')
        s.load_config()
        self.assertEqual(s.target(), ('10.0.0.2', 7125))
        self.assertEqual(os.environ['QIDI_CAMERA'], '1')
        self.assertEqual(Path(os.environ['QIDI_SCHEMA']), self.folder / 'schema.json')
        self.assertEqual(s.catalog().get('fila1', 'filament'), 'Sample PLA')
        self.assertEqual(Path(os.environ['QIDI_AUDIT']), self.log)
        s.audit('printer_status', 'ok')
        self.assertEqual(json.loads(self.log.read_text())['outcome'], 'ok')

    def test_environment_overrides_config(self):
        self.config.write_text(json.dumps(dict(QIDI_HOST='10.0.0.2', QIDI_PORT='7125',
            QIDI_CAMERA='1', QIDI_AUDIT='other.jsonl', QIDI_CATALOG='catalog.cfg')), encoding='utf-8')
        s.load_config()
        self.assertEqual(s.target(), ('10.0.0.1', 80))
        self.assertEqual(os.environ['QIDI_CAMERA'], '0')
        self.assertEqual(Path(os.environ['QIDI_AUDIT']), self.log)
        self.assertEqual(os.environ['QIDI_CATALOG'], '')
        self.assertEqual(s.catalog().sections(), [])

    @patch('server.status', return_value={})
    @patch('server.get', return_value={'objects':['box_extras']})
    @patch('server.query', return_value={'box_extras':{'label':'device-private'}})
    @patch('server.box', return_value={'boxes':[{'number':1, 'slots':[
        {'position':1, 'inserted':True, 'filament_str':'device-private'}]}]})
    def test_diagnose_privacy(self, *_):
        self.config.write_text('{"QIDI_SCHEMA":"report.json"}', encoding='utf-8')
        for show_values in (False, True):
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(diagnose.diagnose(show_values), 0)
            self.assertEqual('device-private' in output.getvalue(), show_values)
            report = (self.folder / 'report.json').read_text(encoding='utf-8')
            self.assertNotIn('device-private', report)
            self.assertEqual(json.loads(report)['known_slots'], 1)

    def test_invalid_config(self):
        os.environ.pop('UNRELATED_ENV', None)
        for data in ('{', '[]', '{"QIDI_PORT":80}', '{"QIDI_CAMERA":true}',
                     '{"QIDI_UNUSED":"unexpected"}', '{"UNRELATED_ENV":"unexpected"}',
                     json.dumps({'QIDI_CATALOG':'bad\x00path'})):
            with self.subTest(data=data):
                self.config.write_text(data, encoding='utf-8')
                with self.assertRaises(ValueError):
                    s.load_config()
                self.assertNotIn('QIDI_UNUSED', os.environ)
                self.assertNotIn('UNRELATED_ENV', os.environ)
        self.config.unlink()
        with self.assertRaises(ValueError):
            s.load_config()

    def test_invalid_connection_settings(self):
        for key, value in [('QIDI_HOST', ''), ('QIDI_HOST', 'example.org'),
                           ('QIDI_PORT', '9000'), ('QIDI_CAMERA', 'yes')]:
            with self.subTest(key=key), patch.dict(os.environ, {key:value}):
                with self.assertRaises(ValueError):
                    s.load_config()

    def test_optional_config_next_to_script(self):
        script = self.folder / 'server.py'
        shutil.copyfile(s.__file__, script)
        cwd = self.folder / 'client'
        cwd.mkdir()
        del os.environ['QIDI_CONFIG'], os.environ['QIDI_CAMERA']
        self.config.unlink()
        for enabled in (False, True):
            if enabled:
                self.config.write_text('{"QIDI_CAMERA":"1"}', encoding='utf-8')
            raw = subprocess.check_output([sys.executable, '-I', str(script)], cwd=cwd,
                    input=json.dumps(rpc('tools/list'))+'\n', text=True)
            names = [tool['name'] for tool in json.loads(raw)['result']['tools']]
            self.assertEqual('camera_snapshot' in names, enabled)

    def test_stdio(self):
        requests=[rpc('initialize',protocolVersion='2025-06-18'),
                  dict(jsonrpc='2.0',method='notifications/initialized'),
                  rpc('tools/list'),rpc('tools/call',name='start_print'),rpc('ping')]
        raw=subprocess.check_output([sys.executable,'-I',s.__file__],
              input=''.join(json.dumps(r)+'\n' for r in requests),text=True)
        a,b,c,d=map(json.loads,raw.splitlines())
        self.assertEqual(a['result']['protocolVersion'],'2025-06-18')
        self.assertEqual([x['name'] for x in b['result']['tools']],['printer_status','box_status'])
        self.assertIn('error',c)
        self.assertEqual(d['result'],{})

    @patch('server.get')
    def test_denied(self,get):
        for name,args in [('camera_snapshot',{}),('run_macro',{}),('heat',{}),
                          ('box_status',{'host':'example.org'}),('printer_status',{'path':'/'})]:
            self.assertIn('error',s.dispatch(rpc('tools/call',name=name,arguments=args)))
        get.assert_not_called()

    def test_host(self):
        for ip in ['127.0.0.1','169.254.0.1','example.org','192.0.2.1','10.0.0.1:8080']:
            os.environ['QIDI_HOST']=ip
            with self.assertRaises(ValueError): s.target()

    @patch('server.http.client.HTTPConnection')
    def test_status(self,client):
        c=client.return_value
        r=c.getresponse.return_value
        r.status=200
        r.read.side_effect=[b'{"result":{"objects":["extruder","print_stats","configfile"]}}',
          b'{"result":{"status":{"extruder":{"temperature":210},"print_stats":{"state":"printing","info":{"current_layer":7}}}}}']
        msg=s.dispatch(rpc('tools/call',name='printer_status'))
        self.assertEqual(json.loads(msg['result']['content'][0]['text'])['layers']['current_layer'],7)
        self.assertEqual([x.args for x in c.request.call_args_list],
            [('GET','/printer/objects/list'),('GET','/printer/objects/query?print_stats&extruder')])
        records = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual([r['outcome'] for r in records], ['request', 'ok'])
        self.assertTrue(all(set(r) == {'time','tool','outcome'} for r in records))

    @patch('server.query')
    def test_slots(self,q):
        q.return_value={'box_extras':{'loaded_slot':'slot0','boxes':[{'box_inserted_0':1,
            'box_inserted_1':0,'filament_info':[{'index':0,'filament_str':'PETG'}]}]}}
        slots=s.box()['boxes'][0]['slots']
        self.assertEqual(len(slots),4)
        self.assertEqual(slots[0]['filament_str'],'PETG')
        self.assertIsNone(slots[2]['inserted'])

    @patch('server.http.client.HTTPConnection')
    def test_camera(self,client):
        os.environ['QIDI_CAMERA']='1'
        r=client.return_value.getresponse.return_value
        r.status=302
        self.assertTrue(s.call('camera_snapshot')['isError'])
        r.status=200
        r.read.return_value=b'\xff\xd8\xffmock'
        self.assertEqual(s.call('camera_snapshot')['content'][0]['type'],'image')
        r.read.return_value=b'x'*3000001
        self.assertTrue(s.call('camera_snapshot')['isError'])

    @patch('server.query')
    def test_controller(self,q):
        q.side_effect=[{}, {'multi_color_controller':{'box':{'box_inserted_0':1,
            'filament_info':[{'index':'0','filament_str':'PLA'},{}]}}}]
        self.assertEqual(s.box()['boxes'][0]['slots'][0]['filament_str'],'PLA')

    @patch('server.query',return_value={})
    @patch('server.get',return_value={})
    def test_missing(self,get,q):
        with self.assertRaises(ValueError): s.box()

    @patch('server.get')
    def test_stock(self,get):
        get.side_effect=[{'status':{'box_extras':{'box_drying_state':{'box1':{'dry_state':1}}}}},
            {'status':{'save_variables':{'variables':{'box_count':1,'slot0':2,'slot1':'0',
                'slot2':-1,'last_load_slot':'slot0','filament_slot0':'1','color_slot0':1,
                'vendor_slot0':1,'private':'never return'}}}},
            {'status':{'aht20_f heater_box1':{'humidity':26,'temperature':29}}}]
        result=s.box()
        self.assertNotIn('private',str(result))
        self.assertNotIn('never return',str(result))
        self.assertEqual(result['loaded_slot'],'slot0')
        b=result['boxes'][0]
        self.assertEqual(b['humidity'],26)
        self.assertEqual([x['state'] for x in b['slots']],['loaded','empty','blocked','unknown'])
        self.assertEqual(b['slots'][0]['material_id'],'1')
        self.assertIsNone(b['slots'][0]['filament_str'])

    @patch('server.get',return_value={'status':{}})
    def test_dryer_only(self,get):
        b=s.stock_box({'box_drying_state':{'box1':{'dry_state':0}}})
        self.assertIn('warning',b)
        self.assertTrue(all(slot['inserted'] is None for slot in b['boxes'][0]['slots']))
