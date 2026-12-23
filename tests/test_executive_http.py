import json
import threading
import unittest
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from adapter import make_server

class ExecutiveHTTPTests(unittest.TestCase):
    def test_fictional_http_only(self):
        token="x"*32
        server=make_server("127.0.0.1",0,token)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        url="http://127.0.0.1:"+str(server.server_address[1])+"/executive-preview"
        payload=json.loads((Path(__file__).resolve().parents[1]/"examples/executive-preview.json").read_text(encoding="utf-8"))
        def request(data, auth=True):
            headers={"Content-Type":"application/json"}
            if auth: headers["Authorization"]="Bearer "+token
            return urlopen(Request(url,data=json.dumps(data).encode(),headers=headers), timeout=5)
        try:
            with request(payload) as response:
                report=json.load(response)
            self.assertEqual(report["external_writes"],0)
            self.assertEqual(report["results"][0]["preview_fields"]["Executive Score"],80)
            with self.assertRaises(HTTPError) as error: request(payload,False)
            self.assertEqual(error.exception.code,401)
            payload["fictional"]=False
            with self.assertRaises(HTTPError) as error: request(payload)
            self.assertEqual(error.exception.code,400)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
