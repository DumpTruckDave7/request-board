"""Build a sandbox folder (default ./sandbox, not published): the live board.html with sign-in and SharePoint replaced by fake data.
Run: python3 scripts/make_sandbox.py   (then zip the sandbox folder for an outside review)."""
import re,pathlib,shutil,sys
root=pathlib.Path(__file__).resolve().parent.parent
s=(root/"board.html").read_text()
s=re.sub(r'<script[^>]*gate\.js[^>]*></script>','',s)
s=re.sub(r'<script[^>]*msal-browser[^>]*></script>','',s)
shim='<script src="fixtures.js"></script><script src="sandbox-shim.js"></script>'
s=s.replace('<head>','<head>'+shim+'<style>body::before{content:"SANDBOX: fake data, nothing saves to Paragon";position:fixed;z-index:99999;left:0;right:0;top:0;background:#B42318;color:#fff;font:700 12px sans-serif;text-align:center;padding:2px}</style>',1)
out=pathlib.Path(sys.argv[1]) if len(sys.argv)>1 else root/"sandbox"
out.mkdir(parents=True,exist_ok=True)
(out/"index.html").write_text(s)
for f in ("sandbox-shim.js","fixtures.js","README.md"):
    shutil.copy(root/"tests"/"sandbox"/f,out/f)
print("sandbox built in",out)
