"""Tests for openai_client with a mocked transport (no network, no key)."""
import json, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
import openai_client as C
class FakeResp:
    def __init__(s,d):s.d=d
    def __enter__(s):return s
    def __exit__(s,*a):return False
    def read(s):return json.dumps(s.d).encode()
class T(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=C.ROOT;C.ROOT=Path(self.tmp.name);(C.ROOT/'cache_openai/locks').mkdir(parents=True);C.PRICES['m']=(1.0,2.0);C.TOTAL_CAP=1.0;self.env=os.environ.get('OPENAI_API_KEY');os.environ['OPENAI_API_KEY']='test-not-a-key'
    def tearDown(self):
        C.ROOT=self.root;C.PRICES.pop('m',None);C.TOTAL_CAP=0.0
        if self.env is None:os.environ.pop('OPENAI_API_KEY',None)
        else:os.environ['OPENAI_API_KEY']=self.env
        self.tmp.cleanup()
    def reply(self):return {'id':'x','model':'m','choices':[{'message':{'content':'{"a":1}'},'finish_reason':'stop'}],'usage':{'prompt_tokens':10,'completion_tokens':5}}
    def test_cost_cache_and_ledger(self):
        with mock.patch('urllib.request.urlopen',return_value=FakeResp(self.reply())) as u:
            r=C.complete('s','p',model='m');r2=C.complete('s','p',model='m')
        self.assertEqual(u.call_count,1);self.assertFalse(r['cache_hit']);self.assertTrue(r2['cache_hit']);self.assertAlmostEqual(r['cost_usd'],(10*1.0+5*2.0)/1e6)
        self.assertEqual(C.ledger()['successful'],1);self.assertEqual(C.parse(r['text']),{'a':1})
    def test_offline_miss_raises_and_sends_nothing(self):
        with mock.patch('urllib.request.urlopen') as u:
            with self.assertRaises(RuntimeError):C.complete('s','p',model='m',offline=True)
        u.assert_not_called()
    def test_cap_blocks_before_sending(self):
        C.TOTAL_CAP=0.0
        with mock.patch('urllib.request.urlopen') as u:
            with self.assertRaises(RuntimeError):C.complete('s','p',model='m')
        u.assert_not_called()
    def test_unpriced_model_blocks(self):
        with mock.patch('urllib.request.urlopen') as u:
            with self.assertRaises(RuntimeError):C.complete('s','p',model='unknown')
        u.assert_not_called()
    def test_missing_key_blocks_before_reserving_or_sending(self):
        os.environ.pop('OPENAI_API_KEY')
        with mock.patch('urllib.request.urlopen') as u:
            with self.assertRaises(RuntimeError):C.complete('s','p',model='m')
        u.assert_not_called();self.assertEqual(C.ledger()['requests'],0)
    def test_parse_strips_code_fence(self):self.assertEqual(C.parse('```json\n{"b":2}\n```'),{'b':2})
if __name__=='__main__':unittest.main()
