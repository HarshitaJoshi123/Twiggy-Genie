"""Test LangGraph orchestration without spending a real Groq API key.
The official MCP session and server are real; only the language model is mocked.
"""
import asyncio,os,httpx,json
from unittest.mock import patch
from langchain_core.messages import AIMessage
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from backend.agent import llm_graph,MCPTools,internal_http_client
from backend import db
BASE=os.getenv("TWIGGY_BASE_URL","http://127.0.0.1:8000")
class MockModel:
    def __init__(self,**kwargs):self.calls=0
    def bind_tools(self,specs):
        assert "place_order" not in [s["function"]["name"] for s in specs]
        return self
    async def ainvoke(self,messages):
        self.calls+=1
        if self.calls==1:
            return AIMessage(content="",tool_calls=[{"name":"search_restaurants","args":{"query":"dosa","max_price":500},"id":"search"}])
        if self.calls==2:
            data=json.loads(messages[-1].content);dish=data["dishes"][0]
            return AIMessage(content="",tool_calls=[{"name":"add_to_cart","args":{"dish_id":dish["id"]},"id":"add"}])
        return AIMessage(content="Your dosa is ready to review.")
async def main():
    async with httpx.AsyncClient(base_url=BASE,trust_env=False) as h:
        p=(await h.post("/api/eval/token",json={"city":"Bengaluru","diet":"veg","budget":500})).json()
        token=p["token"];uid=db.lookup_token(token);assert uid
        async def emit(*args):pass
        async with streamablehttp_client(BASE+"/mcp",headers={"Authorization":"Bearer "+token},httpx_client_factory=internal_http_client) as (rx,tx,_):
            async with ClientSession(rx,tx) as session:
                await session.initialize();tools=MCPTools(session,emit)
                with patch("langchain_groq.ChatGroq",MockModel):
                    result=await llm_graph(uid,"order a dosa",tools)
                assert result["kind"]=="preview",result
                assert [t["name"] for t in tools.trace]==["search_restaurants","add_to_cart","preview_order"]
                assert not db.read_state(uid)["orders"]
        print("LangGraph model/tool loop passed with mocked model and real MCP transport.")
if __name__=="__main__":asyncio.run(main())
