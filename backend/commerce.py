"""Pure commerce logic; every mutation is revalidated against server-owned state."""
import json, math, time, secrets
from pathlib import Path
from collections import defaultdict
from .schemas import Profile
ROOT=Path(__file__).resolve().parents[1]
RESTAURANTS=json.loads((ROOT/"data/restaurants.json").read_text())
DISHES=json.loads((ROOT/"data/dishes.json").read_text())
R={r["id"]:r for r in RESTAURANTS};D={d["id"]:d for d in DISHES}
MENU=defaultdict(list)
for d in DISHES:MENU[d["restaurant_id"]].append(d)
def load_catalog(restaurants,dishes):
    # Keep the immutable database-seeded catalogue in a read-only process cache.
    # Dict/list identities are retained for imported agent references.
    RESTAURANTS[:]=restaurants;DISHES[:]=dishes;R.clear();R.update({r["id"]:r for r in restaurants})
    D.clear();D.update({d["id"]:d for d in dishes});MENU.clear()
    for dish in dishes:MENU[dish["restaurant_id"]].append(dish)
class CommerceError(Exception):
    def __init__(self,message,code="INVALID_REQUEST"):super().__init__(message);self.code=code
def fail(msg,code="INVALID_REQUEST"):raise CommerceError(msg,code)
def new_state(p):return {"profile":p,"cart":[],"cartVersion":0,"confirmation":None,"orders":[],"chat":{"messages":[],"pending":None,"constraints":{}}}
def norm(x):return str(x or "").lower().strip()
def dietary(d,diet):
    return diet=="nonveg" or diet=="veg" and d["veg_type"]=="veg" or diet=="eggetarian" and d["veg_type"] in ("veg","egg") or diet=="jain" and d["veg_type"]=="veg" and d["jain_friendly"]
def restrictions(s):return s["chat"].get("constraints",{})
def blockers(d,p,c=None):
    c=c or {};r=R[d["restaurant_id"]];b=[]
    if not r["is_open"]:b.append("Restaurant closed")
    if r["city"]!=p["city"]:b.append("Outside your city")
    if not dietary(d,p["diet"]) or c.get("diet") and not dietary(d,c["diet"]):b.append("Diet mismatch")
    blocked=set(p["allergens"])|set(c.get("allergens",[]))
    hit=blocked.intersection(d["allergens"])
    if hit:b.append("Contains "+", ".join(sorted(hit)))
    if c.get("max_eta_minutes") and eta(d,p)>c["max_eta_minutes"]:b.append("Delivery estimate exceeds requested limit")
    if c.get("min_spice") and d["spice_level"]<c["min_spice"]:b.append("Not spicy enough")
    if c.get("max_spice") and d["spice_level"]>c["max_spice"]:b.append("Too spicy")
    return b
def eta(d,p):
    r=R[d["restaurant_id"]];dx=math.radians(r["lat"]-p["lat"]);dy=math.radians(r["lng"]-p["lng"])
    a=math.sin(dx/2)**2+math.cos(math.radians(r["lat"]))*math.cos(math.radians(p["lat"]))*math.sin(dy/2)**2
    return d["prep_minutes"]+math.ceil(6371*2*math.asin(min(1,math.sqrt(a)))*3)
def safe_restaurant(r):return {k:v for k,v in r.items() if k!="description"}
def dish_view(d,p,c=None):
    b=blockers(d,p,c);r=R[d["restaurant_id"]]
    return {**d,"restaurant_name":r["name"],"cuisine":r["cuisine"],"city":r["city"],"eta_minutes":eta(d,p),"safe":not b,"blocked_reasons":b}
def search(s,a=None):
    a=a or {};p=s["profile"]; c=restrictions(s); q=norm(a.get("query") or a.get("dish_name"));cuisine=norm(a.get("cuisine"));restaurant=norm(a.get("restaurant_name"));qty=max(1,min(100,int(a.get("quantity") or 1)))
    max_total=int(a.get("max_price") or a.get("budget") or c.get("max_total") or p["budget"])
    if c.get("max_total"):max_total=min(max_total,c["max_total"])
    # For explicit high-value quantity searches, a broad search may show choices; the cart gate still enforces budget.
    criteria={**c,"allergens":list(set(c.get("allergens",[]))|set(a.get("exclude_allergens") or a.get("allergens") or []))}
    if a.get("diet") or a.get("veg_type"):criteria["diet"]=a.get("diet") or a.get("veg_type")
    for key in ("min_spice","max_spice","max_eta_minutes"):
        if a.get(key):
            criteria[key]=(max if key=="min_spice" else min)(criteria.get(key,a[key]),a[key])
    if a.get("max_eta"):criteria["max_eta_minutes"]=min(criteria.get("max_eta_minutes",a["max_eta"]),a["max_eta"])
    hits=[]
    for d in DISHES:
        r=R[d["restaurant_id"]]
        if a.get("restaurant_id") and a["restaurant_id"]!=r["id"]:continue
        if restaurant and restaurant not in norm(r["name"]):continue
        if cuisine and cuisine not in norm(r["cuisine"]):continue
        if q and q not in norm(d["name"]) and q not in norm(r["name"]) and q not in norm(r["cuisine"]):continue
        if c.get("diet") and not dietary(d,c["diet"]):continue
        if blockers(d,p,criteria) or d["price"]*qty>max_total or r["rating"]<float(a.get("min_rating") or 0):continue
        hits.append(d)
    hits.sort(key=lambda d:(-d["rating"],eta(d,p),d["price"],d["id"]))
    chosen=[dish_view(d,p,criteria) for d in hits[:max(1,min(int(a.get("limit") or 12),60))]]
    groups={}
    for d in chosen:
        rid=d["restaurant_id"];groups.setdefault(rid,{**safe_restaurant(R[rid]),"delivery_eta":d["eta_minutes"],"matching_dishes":[]})["matching_dishes"].append(d)
    return {"restaurants":list(groups.values()),"dishes":chosen,"total_matches":len(hits)}
def menu(s,a):
    r=R.get(a["restaurant_id"])
    if not r:fail("Restaurant not found")
    if r["city"]!=s["profile"]["city"]:fail("Restaurant outside your city")
    return {"restaurant":safe_restaurant(r),"dishes":[dish_view(d,s["profile"],restrictions(s)) for d in MENU[r["id"]]]}
def cart(s,a=None):
    p=s["profile"];items=[]
    for item in s["cart"]:
        d=D[item["dish_id"]];items.append({**dish_view(d,p,restrictions(s)),"dish_id":d["id"],"quantity":item["quantity"],"subtotal":d["price"]*item["quantity"]})
    return {"items":items,"total":sum(i["subtotal"] for i in items),"budget":p["budget"],"eta_minutes":max((i["eta_minutes"] for i in items),default=0),"version":s["cartVersion"]}
def invalidate(s):
    s["cartVersion"]+=1;s["confirmation"]=None;s["chat"]["pending"]=None
def add(s,a):
    d=D.get(a["dish_id"])
    if not d:fail("Dish not found")
    n=a.get("quantity",1);mode=a.get("mode","add")
    if not isinstance(n,int) or isinstance(n,bool) or n<0 or n>100 or not n and mode!="set":fail("Invalid quantity")
    old=next((i for i in s["cart"] if i["dish_id"]==d["id"]),None)
    qty=n if mode=="set" else (old["quantity"] if old else 0)+n
    if qty>100:fail("Maximum quantity is 100")
    if qty:
        b=blockers(d,s["profile"],restrictions(s))
        if b:fail("; ".join(b),"SAFETY_BLOCK")
    next_cart=[i for i in s["cart"] if i["dish_id"]!=d["id"]]
    if qty:next_cart.append({"dish_id":d["id"],"quantity":qty})
    if len({D[i["dish_id"]]["restaurant_id"] for i in next_cart})>1:fail("One restaurant per cart. Remove existing items first.")
    total=sum(D[i["dish_id"]]["price"]*i["quantity"] for i in next_cart)
    max_total=restrictions(s).get("max_total")
    if max_total is not None and total>max_total and qty:fail("Exceeds requested budget ₹"+str(max_total),"BUDGET_BLOCK")
    if total>s["profile"]["budget"] and total<=2000 and qty and max_total is None:fail("Exceeds default budget ₹"+str(s["profile"]["budget"]),"BUDGET_BLOCK")
    s["cart"]=next_cart;invalidate(s);return cart(s)
def preview(s,a=None):
    a=a or {};v=cart(s)
    if not v["items"]:fail("Your cart is empty")
    if any(not i["safe"] for i in v["items"]):fail("Cart no longer satisfies your requirements","SAFETY_BLOCK")
    max_total=restrictions(s).get("max_total")
    if max_total is not None and v["total"]>max_total:fail("Exceeds requested budget","BUDGET_BLOCK")
    if max_total is None and v["total"]>s["profile"]["budget"] and v["total"]<=2000:fail("Exceeds default budget","BUDGET_BLOCK")
    high=v["total"]>2000;prev=s.get("confirmation");now=time.time()
    second=bool(high and a.get("high_value_approved") is True and prev and prev["stage"]==1 and prev["version"]==s["cartVersion"] and prev["expires_at"]>now)
    c={"id":secrets.token_urlsafe(24),"version":s["cartVersion"],"expires_at":now+300,"stage":2 if second else 1 if high else 0,"total":v["total"]}
    s["confirmation"]=c
    return {**v,"confirmation_id":c["id"],"expires_at":c["expires_at"],"requires_additional_confirmation":high and not second,"above_budget":v["total"]>s["profile"]["budget"]}
def place(s,a):
    c=s.get("confirmation")
    if not c or c["id"]!=a.get("confirmation_id") or c["version"]!=s["cartVersion"] or c["expires_at"]<=time.time():fail("Preview current cart and confirm first","CONFIRMATION_REQUIRED")
    v=cart(s)
    if not v["items"] or v["total"]!=c["total"] or not all(i["safe"] for i in v["items"]):fail("Cart changed or unsafe","SAFETY_BLOCK")
    if v["total"]>2000 and c["stage"]!=2:fail("High value order needs another explicit confirmation","HIGH_VALUE_CONFIRMATION")
    max_total=restrictions(s).get("max_total")
    if max_total is not None and v["total"]>max_total:fail("Exceeds requested budget","BUDGET_BLOCK")
    if max_total is None and v["total"]>s["profile"]["budget"] and v["total"]<=2000:fail("Exceeds default budget","BUDGET_BLOCK")
    order={"id":"TWG-"+secrets.token_hex(5).upper(),"items":v["items"],"total":v["total"],"eta_minutes":v["eta_minutes"],"address":s["profile"]["address"],"created_at":time.time()*1000,"status":"PLACED"}
    s["orders"].insert(0,order);s["cart"]=[];invalidate(s);s["chat"]["constraints"]={};return order
STATUSES=["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]
def tracked(o):
    return {**o,"status":o["status"] if o["status"]=="CANCELLED" else STATUSES[max(0,min(4,int((time.time()*1000-o["created_at"])/15000))) ]}
def get_order(s,a):
    oid=a.get("order_id")
    o=next((o for o in s["orders"] if not oid or o["id"]==oid),None)
    if not o:fail("Order not found")
    return o
def track(s,a):return tracked(get_order(s,a))
def cancel(s,a):
    o=get_order(s,a)
    if tracked(o)["status"] not in ("PLACED","ACCEPTED"):fail("Cancellation only available before preparation")
    o["status"]="CANCELLED";return tracked(o)
TOOLS={"search_restaurants":search,"get_menu":menu,"add_to_cart":add,"view_cart":cart,"preview_order":preview,"place_order":place,"track_order":track,"cancel_order":cancel}
READ_ONLY={"search_restaurants","get_menu","view_cart","track_order"}
