"""Estimate Paragon hub build time from request-board history. Dry-run by default."""
import argparse, datetime as dt, json, math, pathlib, subprocess, sys
import urllib.error, urllib.parse, urllib.request
from collections import defaultdict
from zoneinfo import ZoneInfo

UTC=dt.timezone.utc
CENTRAL=ZoneInfo("America/Chicago")
BASE="https://graph.microsoft.com/v1.0/drives/b!cGFK7_JMWECvUim37IT9zgm5uYxU1CNErGeXsHDeSYRPKPle1wg4Q7BOXL1_2MCg"  # same library the feeds write to
PATH="Claude Tools/AppFolio Feed/hub_hours.json"
FOLDER_ITEM="013WI5YMMFVH7A2JQZVRGZNADYDEKZYQDW"  # the AppFolio Feed folder, the one this app is allowed to write (like the feeds)
REPO="DumpTruckDave7/request-board"

def git(repo,*args):
    return subprocess.run(["git","-C",str(repo),*args],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=120).stdout.strip()

def commit_times(repo):
    if git(repo,"rev-parse","--is-shallow-repository")!="false":
        raise ValueError("Full history required (checkout fetch-depth: 0)")
    commits={}
    for row in git(repo,"log","HEAD","--format=%H%x09%ct").splitlines():
        sha,stamp=row.split("\t")
        commits[sha]=int(stamp)
    if not commits:raise ValueError("No commits; refuse replacement")
    return sorted(commits.values())

def sessions(stamps):
    stamps=sorted(stamps)
    if not stamps:return []
    first=last=stamps[0];result=[]
    for stamp in stamps[1:]:
        if stamp-last>=2700:
            result.append((first-900,last));first=stamp
        last=stamp
    result.append((first-900,last))
    return result

def split_weeks(spans):
    result=defaultdict(int)
    for start,end in spans:
        while start<end:
            local=dt.datetime.fromtimestamp(start,CENTRAL)
            week=local.date()-dt.timedelta(days=local.weekday())
            boundary=int(dt.datetime.combine(week+dt.timedelta(days=7),dt.time(),CENTRAL).timestamp())
            stop=min(end,boundary)
            result[week.isoformat()]+=stop-start
            start=stop
    return dict(sorted(result.items()))

def validate_earlier(value):
    if type(value) not in (int,float) or not math.isfinite(value) or value<0:
        raise ValueError("earlier_hours must be finite nonnegative number")
    return value

def calculate(stamps,earlier_hours=0,now=None):
    earlier=validate_earlier(earlier_hours);spans=sessions(stamps)
    seconds=sum(end-start for start,end in spans)
    return {"schema_version":1,"repository":REPO,"fetched_at":(now or dt.datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds").replace("+00:00","Z"),
            "repo_hours":round(seconds/3600,4),"earlier_hours":earlier,
            "total_hours":round(seconds/3600+earlier,4),"session_count":len(spans),
            "commit_count":len(stamps),"hours_by_week":{k:round(v/3600,4) for k,v in split_weeks(spans).items()},
            "week_timezone":"America/Chicago","estimated":True,
            "method":"Committer times reachable from default branch; gap >= 45 minutes starts session; 15 minutes before first commit; earlier hours not allocated by week."}

class HTTPFailure(RuntimeError):
    def __init__(self,status):self.status=status;super().__init__(f"HTTP {status}")

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

class Store:
    def __init__(self,token):
        self.token=token
        self.opener=urllib.request.build_opener(NoRedirect())
        self.url=BASE+"/items/"+FOLDER_ITEM+":/hub_hours.json"
    def request(self,method,url,data=None,headers=None,auth=True):
        p=urllib.parse.urlsplit(url)
        if p.scheme!="https" or (auth and p.hostname!="graph.microsoft.com"):raise ValueError("Invalid endpoint")
        h={"Accept":"application/json",**(headers or {})}
        if auth:h["Authorization"]="Bearer "+self.token
        try:
            with self.opener.open(urllib.request.Request(url,data=data,headers=h,method=method),timeout=45) as r:
                body=r.read()
                return json.loads(body) if body else {}
        except urllib.error.HTTPError as e:
            print("Graph",method,e.code,url.split("?")[0].replace(BASE,"<drive>")[:160] if auth else "<download url>")
            raise HTTPFailure(e.code) from None
        except urllib.error.URLError:raise RuntimeError("Network failure; verify outcome before rerun") from None
    def metadata(self):
        return self.request("GET",self.url)  # full item: $select drops the download link
    def read(self):
        try:meta=self.metadata()
        except HTTPFailure as e:
            if e.status!=404:raise
            parent=BASE+"/items/"+FOLDER_ITEM+"?$select=id,folder"
            p=self.request("GET",parent)
            if not p.get("id") or "folder" not in p:raise ValueError("Hours folder not verified")
            return None,0
        tag=meta.get("eTag")
        if not tag or tag=="*" or not meta.get("id") or "file" not in meta:raise ValueError("Missing exact revision")
        download=meta.get("@microsoft.graph.downloadUrl")
        if not download:raise ValueError("Missing download URL")
        j=self.request("GET",download,auth=False)
        if not isinstance(j,dict) or "earlier_hours" not in j:raise ValueError("Existing file missing earlier_hours")
        if self.metadata().get("eTag")!=tag:raise HTTPFailure(412)
        return meta,validate_earlier(j["earlier_hours"])
    def write(self,meta,report):
        raw=(json.dumps(report,indent=2,allow_nan=False)+"\n").encode()
        if meta:
            tag=meta["eTag"];item=BASE+"/items/"+urllib.parse.quote(meta["id"],safe="")
            url=item+"/createUploadSession"
            params={"item":{"@microsoft.graph.conflictBehavior":"replace"}}
            headers={"Content-Type":"application/json","If-Match":tag}
        else:
            url=self.url+":/createUploadSession"
            params={"item":{"@microsoft.graph.conflictBehavior":"fail"}}
            headers={"Content-Type":"application/json"}
        sess=self.request("POST",url,json.dumps(params).encode(),headers)
        upload=sess.get("uploadUrl")
        if not upload:raise ValueError("Missing upload URL")
        # Check again just before upload; never blind retry an ambiguous PUT.
        if meta:
            if self.metadata().get("eTag")!=tag:raise HTTPFailure(412)
        else:
            try:self.metadata()
            except HTTPFailure as e:
                if e.status!=404:raise
            else:raise HTTPFailure(409)
        result=self.request("PUT",upload,raw,{"Content-Type":"application/octet-stream","Content-Length":str(len(raw)),"Content-Range":f"bytes 0-{len(raw)-1}/{len(raw)}"},auth=False)
        if not result.get("id"):raise RuntimeError("Upload completion not confirmed")
        observed=self.metadata()
        saved=self.request("GET",observed["@microsoft.graph.downloadUrl"],auth=False)
        if saved!=report:raise RuntimeError("Read-back differs; check manual edit")

def publish(store,stamps):
    meta,earlier=store.read()
    report=calculate(stamps,earlier)
    store.write(meta,report)
    return report

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--repo",type=pathlib.Path,default=pathlib.Path("."));ap.add_argument("--apply",action="store_true")
    args=ap.parse_args()
    try:
        stamps=commit_times(args.repo)
        if args.apply:
            import pull_work_orders
            report=publish(Store(pull_work_orders.graph_token()),stamps)
        else:report=calculate(stamps)
        print(json.dumps(report,indent=2));return 0
    except Exception as e:
        print("Hub hours failed: "+(str(e) if isinstance(e,HTTPFailure) else type(e).__name__+": "+str(e)[:120])+"; check history, permissions, and existing file. No blind retry.",file=sys.stderr)
        return 1

if __name__=="__main__":sys.exit(main())
