import csv
import importlib.util
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

spec=importlib.util.spec_from_file_location('app',Path(__file__).resolve().parents[1]/'app.py')
app=importlib.util.module_from_spec(spec); spec.loader.exec_module(app)

class AppTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); app.DB=Path(self.temp.name)/'test.db'; app.init_db()
    def tearDown(self): self.temp.cleanup()
    def test_price_history_is_never_claimed_complete(self):
        def response(amount): return {'570':{'success':True,'data':{'name':'Dota 2','header_image':'','price_overview':{'currency':'JPY','initial':20000,'final':amount,'discount_percent':50}}}}
        with patch.object(app,'request_json',side_effect=[response(10000),response(8000)]):
            first=app.price(570,'JP',True); second=app.price(570,'JP',True)
        self.assertEqual(first['assessment'],'数据不足'); self.assertEqual(second['history']['prior_low'],10000)
        self.assertEqual(second['observed_comparison'],'低于本地此前记录'); self.assertFalse(second['history']['complete'])
        self.assertEqual(len(app.history(570,'JP')['points']),2)
    def test_region_and_currency_separation(self):
        with patch.object(app,'request_json',return_value={'1':{'success':True,'data':{'name':'X','price_overview':{'currency':'USD','initial':100,'final':100}}}}): app.price(1,'US',True)
        with patch.object(app,'request_json',return_value={'1':{'success':True,'data':{'name':'X','price_overview':{'currency':'JPY','initial':100,'final':100}}}}): p=app.price(1,'JP',True)
        self.assertIsNone(p['history']['prior_low'])
    def test_unavailable_is_not_free(self):
        with patch.object(app,'request_json',return_value={'1':{'success':True,'data':{'name':'X','is_free':False}}}): p=app.price(1,'JP')
        self.assertEqual(p['status'],'unavailable'); self.assertIsNone(p['final'])
    def test_wishlist_and_export(self):
        with patch.object(app,'request_json',return_value={'response':{'items':[{'appid':570},{'appid':440}]}}):
            self.assertEqual([x['appid'] for x in app.wishlist('76561197960484838')],[570,440])
        app.save_tracking({'appid':570,'region':'JP','target_price':100,'target_discount':50})
        rows=list(csv.reader(io.StringIO(app.csv_bytes().decode('utf-8-sig')))); self.assertEqual(rows[1][0],'570')
        with zipfile.ZipFile(io.BytesIO(app.xlsx_bytes())) as z: self.assertIn('xl/worksheets/sheet1.xml',z.namelist())
    def test_steam_access_denied_header_is_reported(self):
        class Response:
            headers={'X-EResult':'15'}
            def __enter__(self): return self
            def __exit__(self, *args): pass
        with patch('urllib.request.urlopen',return_value=Response()):
            with self.assertRaisesRegex(ValueError,'拒绝匿名访问'):
                app.request_json('https://api.steampowered.com/example')

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError): app.price('../1','JP')
        with self.assertRaises(ValueError): app.save_tracking({'appid':1,'region':'JP','target_discount':101})
        with self.assertRaises(ValueError): app.wishlist('1')

if __name__=='__main__': unittest.main()
