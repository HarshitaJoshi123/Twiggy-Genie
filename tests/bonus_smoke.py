import asyncio,os,httpx,json
BASE=os.getenv("TWIGGY_BASE_URL","http://127.0.0.1:8000")
async def main():
    async with httpx.AsyncClient(base_url=BASE,trust_env=False,timeout=20) as h:
        p={"city":"Bengaluru","diet":"veg","budget":500}
        async def make(profile):
            x=await h.post("/api/eval/token",json=profile);x.raise_for_status();return {"Authorization":"Bearer "+x.json()["token"]}
        host=await make(p);guest=await make(p);bad=await make({**p,"diet":"jain"})
        invite=(await h.post("/api/group/create",json={},headers=host)).json()["invite"]
        assert (await h.post("/api/group/add",json={"invite":invite,"dish_id":"D0001"},headers=bad)).status_code==400
        add=await h.post("/api/group/add",json={"invite":invite,"dish_id":"D0001"},headers=guest);assert add.json()["total"]==343
        assert (await h.get("/api/cart",headers=host)).json()["total"]==343
        assert (await h.get("/api/cart",headers=guest)).json()["total"]==0
        view=(await h.post("/api/group/view",json={"invite":invite},headers=guest)).json()
        assert "profile" not in view and "address" not in view
        assert (await h.post("/api/group/revoke",json={"invite":invite},headers=host)).json()["revoked"]
        assert (await h.post("/api/group/view",json={"invite":invite},headers=guest)).status_code==404
        assert (await h.get("/api/context",headers=host)).json()["prompt"]
        async with h.stream("POST","/api/chat",json={"message":"checkout"},headers={**host,"Accept":"text/event-stream"}) as r:
            assert r.status_code==200
            data=[]
            async for line in r.aiter_lines():
                if line.startswith("event:"):data.append(line)
            assert "event: tool_start" in data and "event: tool" in data and "event: done" in data,data
        o=(await h.post("/api/chat",json={"message":"yes"},headers=host)).json()["order"]
        async with h.stream("GET",f"/api/orders/{o['id']}/stream",headers=host) as r:
            async for line in r.aiter_lines():
                if line.startswith("data: "):
                    order=json.loads(line[6:]);assert order["id"]==o["id"];break
        print("Shared cart isolation, invite revoke, time suggestion, chat SSE and order SSE passed.")
if __name__=="__main__":asyncio.run(main())
