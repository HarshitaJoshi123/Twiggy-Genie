"""Run against a running backend using the official external MCP client."""
import asyncio,os,httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from backend.agent import internal_http_client
BASE=os.getenv("TWIGGY_BASE_URL","http://127.0.0.1:8000").rstrip("/")
P={"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":500}
async def main():
 async with httpx.AsyncClient(base_url=BASE,trust_env=False,timeout=180.0) as http:
    unauthorized=await http.post("/mcp",json={"jsonrpc":"2.0","id":1,"method":"tools/list"})
    assert unauthorized.status_code==401,unauthorized.text
    async def token():return (await http.post("/api/eval/token",json=P)).json()["token"]
    a=await token();b=await token()
    async with streamablehttp_client(BASE+"/mcp",headers={"Authorization":"Bearer "+a},httpx_client_factory=internal_http_client) as (rx,tx,_):
     async with ClientSession(rx,tx) as session:
        init=await session.initialize();print("MCP server:",init.serverInfo.name,init.protocolVersion)
        tools=await session.list_tools()
        assert len(tools.tools)==8 and all(t.inputSchema and t.outputSchema for t in tools.tools)
        print("All 8 tools expose input and output schemas.")
        x=await session.call_tool("add_to_cart",{"dish_id":"D0001"});assert not x.isError,x
        assert x.structuredContent["total"]==343
        bad=await session.call_tool("place_order",{"confirmation_id":"fake"});assert bad.isError
        p=await session.call_tool("preview_order",{});assert not p.isError,p
        assert p.structuredContent["confirmation_id"]
        assert (await http.get("/api/cart",headers={"Authorization":"Bearer "+b})).json()["total"]==0
        o=await session.call_tool("place_order",{"confirmation_id":p.structuredContent["confirmation_id"]});assert not o.isError,o
        assert o.structuredContent["status"]=="PLACED"
        replay=await session.call_tool("place_order",{"confirmation_id":p.structuredContent["confirmation_id"]});assert replay.isError
        oid=o.structuredContent["id"]
        assert (await http.get("/api/orders/"+oid,headers={"Authorization":"Bearer "+b})).status_code==400
    h={"Authorization":"Bearer "+b}
    r=await http.post("/api/chat",headers=h,json={"message":"order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian"})
    assert r.status_code==200,r.text
    data=r.json();assert data["kind"]=="preview",data
    assert (await http.get("/api/orders",headers=h)).json()["orders"]==[]
    r=await http.post("/api/chat",headers=h,json={"message":"yes"});assert r.json()["kind"]=="ordered",r.text
    print("Official MCP client, auth, cart, preview, replay, isolation, and Genie MCP round trip passed.")
if __name__=="__main__":asyncio.run(main())
