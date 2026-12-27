from __future__ import annotations
import os,re,json,asyncio,time
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request, Depends, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError
from . import db,commerce as c
from .schemas import Profile,Signup,Login,CartAdd,PreviewRequest,Confirm,ChatRequest
from .mcp_server import mcp,mcp_app
from .agent import run_chat
@asynccontextmanager
async def lifespan(app):
    db.initialize()
    c.load_catalog(*db.read_catalog())
    async with mcp.session_manager.run():yield
app=FastAPI(title="Twiggy Genie Commerce",version="2.0",lifespan=lifespan)
@app.exception_handler(c.CommerceError)
async def error_handler(req,exc):return JSONResponse(status_code=400,content={"error":str(exc),"code":exc.code})
@app.exception_handler(HTTPException)
async def http_error(req,exc):return JSONResponse(status_code=exc.status_code,content={"error":str(exc.detail)},headers=exc.headers)
@app.exception_handler(IntegrityError)
async def conflict(req,exc):return JSONResponse(status_code=409,content={"error":"Account already exists or concurrent update."})
from fastapi.exceptions import RequestValidationError
@app.exception_handler(RequestValidationError)
async def invalid(req,exc):
    return JSONResponse(status_code=422,content={"error":"Invalid request: "+"; ".join(str(x["msg"]) for x in exc.errors())})
def auth(req:Request):
    header=req.headers.get("authorization","")
    token=header[7:].strip() if header.lower().startswith("bearer ") else ""
    uid=db.lookup_token(token)
    if not uid:raise HTTPException(401,"Sign in first.",headers={"WWW-Authenticate":"Bearer"})
    return uid,token
@app.get("/",response_class=HTMLResponse,include_in_schema=False)
def index():return (Path(__file__).resolve().parents[1]/"frontend/index.html").read_text(encoding="utf-8")
@app.get("/api/health")
def health():return {"status":"ok","restaurants":len(c.RESTAURANTS),"dishes":len(c.DISHES),"engine":"groq-assisted" if os.getenv("GROQ_API_KEY") else "deterministic"}
@app.post("/api/eval/token",status_code=201)
def eval_token(p:Profile):
    profile=p.normalized();return db.create_user(profile,c.new_state(profile))
@app.post("/api/auth/signup",status_code=201)
def signup(b:Signup):
    email=b.email.lower().strip()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email):raise HTTPException(400,"Enter a valid email.")
    p=b.profile.normalized();return db.create_user(p,c.new_state(p),email,b.password)
@app.post("/api/auth/login")
def login(b:Login):
    x=db.login(b.email.lower().strip(),b.password)
    if not x:raise HTTPException(401,"Invalid email or password")
    return x
@app.get("/api/profile")
def get_profile(a=Depends(auth)):return db.read_state(a[0])["profile"]
@app.put("/api/profile")
def set_profile(p:Profile,a=Depends(auth)):
    with db.transaction(a[0]) as s:
        s["profile"]=p.normalized();s["cart"]=[];s["chat"]["constraints"]={};c.invalidate(s);return dict(s["profile"])
@app.get("/api/restaurants")
def search(req:Request,a=Depends(auth)):
    data=dict(req.query_params);return c.search(db.read_state(a[0]),data)
@app.get("/api/restaurants/{rid}/menu")
def menu(rid:str,a=Depends(auth)):return c.menu(db.read_state(a[0]),{"restaurant_id":rid})
@app.get("/api/cart")
def cart(a=Depends(auth)):return c.cart(db.read_state(a[0]))
@app.post("/api/cart/items")
def add(b:CartAdd,a=Depends(auth)):
    with db.transaction(a[0]) as s:return c.add(s,b.model_dump())
@app.patch("/api/cart/items/{dish_id}")
def update(dish_id:str,quantity:int,a=Depends(auth)):
    with db.transaction(a[0]) as s:return c.add(s,{"dish_id":dish_id,"quantity":quantity,"mode":"set"})
@app.delete("/api/cart/items/{dish_id}")
def remove(dish_id:str,a=Depends(auth)):
    with db.transaction(a[0]) as s:return c.add(s,{"dish_id":dish_id,"quantity":0,"mode":"set"})
@app.post("/api/orders/preview")
def preview(b:PreviewRequest=PreviewRequest(),a=Depends(auth)):
    with db.transaction(a[0]) as s:return c.preview(s,b.model_dump())
@app.post("/api/orders/place")
def place(b:Confirm,a=Depends(auth)):
    with db.transaction(a[0]) as s:return c.place(s,b.model_dump())
@app.get("/api/orders")
def orders(a=Depends(auth)):return {"orders":[c.tracked(o) for o in db.read_state(a[0])["orders"]]}
@app.get("/api/orders/{oid}")
def order(oid:str,a=Depends(auth)):return c.track(db.read_state(a[0]),{"order_id":oid})
@app.post("/api/orders/{oid}/cancel")
def cancel(oid:str,a=Depends(auth)):
    with db.transaction(a[0]) as s:return c.cancel(s,{"order_id":oid})
def event(kind,data):return f"event: {kind}\ndata: {json.dumps(data,ensure_ascii=False)}\n\n"
@app.get("/api/orders/{oid}/stream")
async def order_stream(oid:str,req:Request,a=Depends(auth)):
    # Verify ownership before returning a stream.
    c.track(db.read_state(a[0]),{"order_id":oid})
    async def stream():
        previous=None
        for _ in range(60):
            if await req.is_disconnected():return
            o=await asyncio.to_thread(lambda:c.track(db.read_state(a[0]),{"order_id":oid}))
            if o["status"]!=previous:
                yield event("order",o);previous=o["status"]
            if previous in ("DELIVERED","CANCELLED"):return
            await asyncio.sleep(3)
    return StreamingResponse(stream(),media_type="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})
@app.get("/api/chat/history")
def chat_history(a=Depends(auth)):return {"messages":db.read_state(a[0])["chat"]["messages"]}
@app.post("/api/chat")
async def chat(b:ChatRequest,req:Request,a=Depends(auth)):
    async def no_emit(kind,data):pass
    if "text/event-stream" not in req.headers.get("accept",""):
        try:return await run_chat(a[0],a[1],b.message,no_emit)
        except Exception as e:raise HTTPException(503,"Genie could not connect to its MCP service. Check MCP_INTERNAL_URL.") from e
    async def stream():
        q=asyncio.Queue()
        async def emit(kind,data):await q.put((kind,data))
        async def run():
            try:
                result=await run_chat(a[0],a[1],b.message,emit)
                # Stream final text in short chunks; tool call events already emitted in real time.
                for piece in re.findall(r"\S+\s*|\s+",result["reply"]):
                    await q.put(("delta",piece));await asyncio.sleep(.01)
                await q.put(("done",result))
            except Exception:
                await q.put(("error",{"error":"Genie could not connect to its MCP service. Check MCP_INTERNAL_URL."}))
            finally:await q.put((None,None))
        task=asyncio.create_task(run())
        try:
            while True:
                try:kind,data=await asyncio.wait_for(q.get(),15)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n";continue
                if kind is None:return
                yield event(kind,data)
        finally:
            if not task.done():task.cancel()
    return StreamingResponse(stream(),media_type="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})
# Shared group carts: invitation permits viewing and adding only. It never grants
# order placement, access to the owner's profile, or the owner's bearer token.
from pydantic import BaseModel, Field
from .context import time_suggestion,weather_suggestion
class InviteRequest(BaseModel):
    invite:str=Field(min_length=20,max_length=120)
class GroupAdd(InviteRequest):
    dish_id:str
    quantity:int=Field(1,ge=1,le=20)
@app.get("/api/context")
async def context(weather:bool=False,a=Depends(auth)):
    result=time_suggestion()
    if weather:result["weather"]=await weather_suggestion(db.read_state(a[0])["profile"]["city"])
    return result
@app.post("/api/group/create")
def group_create(a=Depends(auth)):
    return {"invite":db.create_group(a[0]),"expires_in_hours":24}
def require_invite(invite):
    owner=db.group_owner(invite)
    if not owner:raise HTTPException(404,"Group invite expired or revoked.")
    return owner
@app.post("/api/group/view")
def group_view(b:InviteRequest,a=Depends(auth)):
    owner=require_invite(b.invite);s=db.read_state(owner);v=c.cart(s)
    # Only the shared cart; do not disclose host identity, address or allergens.
    return {"items":[{"dish_id":i["dish_id"],"name":i["name"],"quantity":i["quantity"],"subtotal":i["subtotal"]} for i in v["items"]],"total":v["total"],"restaurant_id":v["items"][0]["restaurant_id"] if v["items"] else None}
@app.post("/api/group/add")
def group_add(b:GroupAdd,a=Depends(auth)):
    owner=require_invite(b.invite);guest=db.read_state(a[0]);dish=c.D.get(b.dish_id)
    if not dish:raise HTTPException(404,"Dish not found.")
    if c.blockers(dish,guest["profile"],c.restrictions(guest)):raise HTTPException(400,"This item is not safe or available for your profile.")
    # Host profile and cart restrictions are always independently revalidated.
    with db.transaction(owner) as s:
        v=c.add(s,{"dish_id":b.dish_id,"quantity":b.quantity})
        return {"items":[{"dish_id":i["dish_id"],"name":i["name"],"quantity":i["quantity"],"subtotal":i["subtotal"]} for i in v["items"]],"total":v["total"]}
@app.post("/api/group/revoke")
def group_revoke(b:InviteRequest,a=Depends(auth)):
    if not db.revoke_group(a[0],b.invite):raise HTTPException(404,"Invite not found.")
    return {"revoked":True}
# Serve only public dish image assets, not the project or environment files.
app.mount("/images", StaticFiles(directory=Path(__file__).resolve().parents[1] / "frontend" / "images"), name="dish_images")

# Mount last so FASTAPI routes remain available and MCP endpoint is exactly /mcp.
app.mount("/",mcp_app)
