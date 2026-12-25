import json,subprocess,sys
q=open(sys.argv[1]).read()
msgs=[{"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"metrics-dashboard","version":"1"}}},
{"jsonrpc":"2.0","method":"notifications/initialized"},
{"jsonrpc":"2.0","id":1,"method":"tools/list"},
{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"product_ask","arguments":{"question":q}}}]
p=subprocess.run(["/usr/bin/python3","__HARNESS_HOME__/x_System/Scripts/http_mcp_bridge.py","yourproduct"],input="\n".join(json.dumps(m) for m in msgs)+"\n",capture_output=True,text=True,timeout=900)
for line in p.stdout.splitlines():
    try: j=json.loads(line)
    except: continue
    if j.get("id")==1: print("TOOLS:",[ (t["name"],list(t.get("inputSchema",{}).get("properties",{}).keys())) for t in j["result"]["tools"]])
    if j.get("id")==2: print(json.dumps(j)[:20000])
print(p.stderr[-800:])
