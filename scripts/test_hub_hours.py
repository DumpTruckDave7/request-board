import datetime as dt
import pathlib,sys,tempfile,subprocess,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import hub_hours as h
class Fake:
    def __init__(self,earlier=0,readfail=False,writefail=False):
        self.earlier=earlier;self.readfail=readfail;self.writefail=writefail;self.writes=[]
    def read(self):
        if self.readfail:raise h.HTTPFailure(403)
        return {"eTag":"v1"},h.validate_earlier(self.earlier)
    def write(self,meta,report):
        if self.writefail:raise h.HTTPFailure(412)
        self.writes.append(report)
class Hours(unittest.TestCase):
    def test_single(self):self.assertEqual(h.calculate([100000])["repo_hours"],.25)
    def test_44_minute_gap(self):self.assertEqual(h.sessions([0,2640]),[(-900,2640)])
    def test_exact_45_gap(self):self.assertEqual(h.sessions([0,2700]),[(-900,0),(1800,2700)])
    def test_unordered_tied(self):self.assertEqual(h.sessions([30,0,0]),[(-900,30)])
    def test_manual_preserved(self):
        f=Fake(12.5);r=h.publish(f,[10000,10900]);self.assertEqual(r["earlier_hours"],12.5);self.assertEqual(r["total_hours"],13);self.assertEqual(r["session_count"],1)
    def test_failed_read_never_write(self):
        f=Fake(readfail=True)
        with self.assertRaises(h.HTTPFailure):h.publish(f,[100])
        self.assertEqual(f.writes,[])
    def test_conflict_no_force(self):
        f=Fake(5,writefail=True)
        with self.assertRaises(h.HTTPFailure):h.publish(f,[100])
        self.assertEqual(f.writes,[])
    def test_bad_manual_value(self):
        for x in [-1,float("nan"),float("inf"),"7",None,True]:
            with self.subTest(x=x):
                f=Fake(x)
                with self.assertRaises(ValueError):h.publish(f,[100])
                self.assertFalse(f.writes)
    def test_week_split(self):
        monday=int(dt.datetime(2026,12,21,0,5,tzinfo=h.CENTRAL).timestamp())
        r=h.calculate([monday],3)
        self.assertEqual(r["hours_by_week"],{"2026-12-14":.1667,"2026-12-21":.0833});self.assertEqual(r["total_hours"],3.25)
    def test_dst(self):
        t=int(dt.datetime(2026,3,8,3,5,tzinfo=h.CENTRAL).timestamp())
        self.assertEqual(h.calculate([t])["repo_hours"],.25)
    def test_commit_history(self):
        with tempfile.TemporaryDirectory() as d:
            def git(*args):return subprocess.run(["git","-C",d,*args],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            git("init");git("-c","user.name=Test","-c","user.email=test@example.invalid","commit","--allow-empty","-m","fixture")
            self.assertEqual(len(h.commit_times(pathlib.Path(d))),1)
    def test_missing_only_404_default(self):
        class Mock(h.Store):
            def __init__(self,code):self.code=code
            def metadata(self):raise h.HTTPFailure(self.code)
            def request(self,*a,**kw):return {"id":"folder","folder":{}}
        self.assertEqual(Mock(404).read(),(None,0))
        with self.assertRaises(h.HTTPFailure):Mock(403).read()
    def test_conditional_upload_and_verification(self):
        class Mock(h.Store):
            def __init__(self): self.url="https://graph.microsoft.com/file";self.written=None;self.calls=[]
            def metadata(self):return {"id":"file-id","eTag":"v1","file":{},"@microsoft.graph.downloadUrl":"https://files.example.invalid/download"}
            def request(self,method,url,data=None,headers=None,auth=True):
                self.calls.append((method,url,headers,auth))
                if method=="POST":return {"uploadUrl":"https://files.example.invalid/upload"}
                if method=="PUT":self.written=__import__("json").loads(data);return {"id":"file-id"}
                return self.written
        f=Mock();report=h.calculate([100],5)
        f.write(f.metadata(),report)
        self.assertEqual(f.calls[0][2]["If-Match"],"v1")
        self.assertFalse(f.calls[1][3]);self.assertTrue(f.calls[2][1].endswith(":/content"))  # read-back now uses the signed-in content link
        self.assertEqual(f.written["earlier_hours"],5)
    def test_metadata_conflict_prevents_upload(self):
        class Mock(h.Store):
            def __init__(self):self.url="https://graph.microsoft.com/file";self.methods=[]
            def metadata(self):return {"id":"file-id","eTag":"v2"}
            def request(self,method,*args,**kwargs):
                self.methods.append(method);return {"uploadUrl":"https://files.example.invalid/upload"}
        f=Mock()
        with self.assertRaises(h.HTTPFailure):f.write({"id":"file-id","eTag":"v1"},h.calculate([100],5))
        self.assertEqual(f.methods,["POST"])
if __name__=="__main__":unittest.main()
