import json,subprocess,sys,time
aid=sys.argv[1]
for i in range(40):
    msgs=[{"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"metrics-dashboard","version":"1"}}},
    {"jsonrpc":"2.0","method":"notifications/initialized"},
    {"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"product_wait_for_answer","arguments":{"askId":aid}}}]
    p=subprocess.run(["/usr/bin/python3","__HARNESS_HOME__/x_System/Scripts/http_mcp_bridge.py","yourproduct"],input="\n".join(json.dumps(m) for m in msgs)+"\n",capture_output=True,text=True,timeout=300)
    for line in p.stdout.splitlines():
        try: j=json.loads(line)
        except: continue
        if j.get("id")==2:
            t="".join(c.get("text","") for c in j.get("result",{}).get("content",[]))
            if '"status":"running"' in t.replace(" ",""): break
            print(t); sys.exit(0)
    time.sleep(15)
print("TIMEOUT")
