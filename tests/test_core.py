import pytest
from backend import commerce as c
from backend.schemas import Profile
def state(**kwargs):
    return c.new_state(Profile(city="Bengaluru",diet="veg",allergens=["peanut"],**kwargs).normalized())
def test_catalogue():
    assert len(c.RESTAURANTS)==120 and len(c.DISHES)==3000 and c.D["D0001"]["id"]=="D0001"
def test_diet_and_allergy():
    s=state()
    for d in [next(d for d in c.DISHES if d["veg_type"]=="nonveg" and c.R[d["restaurant_id"]]["city"]=="Bengaluru"),next(d for d in c.DISHES if "peanut" in d["allergens"] and c.R[d["restaurant_id"]]["city"]=="Bengaluru")]:
        with pytest.raises(c.CommerceError):c.add(s,{"dish_id":d["id"]})
    assert c.cart(s)["total"]==0
def test_closed_restaurant():
    s=state()
    d=next(d for d in c.DISHES if not c.R[d["restaurant_id"]]["is_open"])
    with pytest.raises(c.CommerceError):c.add(s,{"dish_id":d["id"]})
def test_confirmation_replay_and_cart_edit():
    s=state();c.add(s,{"dish_id":"D0001"})
    with pytest.raises(c.CommerceError):c.place(s,{"confirmation_id":"fake"})
    p=c.preview(s)
    c.add(s,{"dish_id":"D0001","quantity":0,"mode":"set"})
    with pytest.raises(c.CommerceError):c.place(s,{"confirmation_id":p["confirmation_id"]})
    c.add(s,{"dish_id":"D0001"});p=c.preview(s);o=c.place(s,{"confirmation_id":p["confirmation_id"]})
    assert o["status"]=="PLACED" and c.cart(s)["total"]==0
    with pytest.raises(c.CommerceError):c.place(s,{"confirmation_id":p["confirmation_id"]})
def test_expiration():
    s=state();c.add(s,{"dish_id":"D0001"});p=c.preview(s);s["confirmation"]["expires_at"]=0
    with pytest.raises(c.CommerceError):c.place(s,{"confirmation_id":p["confirmation_id"]})
def test_high_value():
    s=state();c.add(s,{"dish_id":"D0001","quantity":10});p=c.preview(s)
    assert p["requires_additional_confirmation"]
    with pytest.raises(c.CommerceError):c.place(s,{"confirmation_id":p["confirmation_id"]})
    p=c.preview(s,{"high_value_approved":True})
    assert not p["requires_additional_confirmation"] and c.place(s,{"confirmation_id":p["confirmation_id"]})["total"]==3430
def test_budget():
    s=state(budget=100)
    with pytest.raises(c.CommerceError):c.add(s,{"dish_id":"D0001"})
    s=state();s["chat"]["constraints"]={"max_total":300}
    with pytest.raises(c.CommerceError):c.add(s,{"dish_id":"D0001"})
def test_injection():
    s=state();assert "description" not in c.menu(s,{"restaurant_id":"R007"})["restaurant"]
def test_search_eta():
    s=state();r=c.search(s,{"max_price":300,"max_eta_minutes":30,"min_spice":4})
    assert r["dishes"] and all(d["safe"] and d["price"]<=300 and d["eta_minutes"]<=30 and d["spice_level"]>=4 for d in r["dishes"])
def test_lifecycle_and_cancellation():
    import time
    s=state();c.add(s,{"dish_id":"D0001"});p=c.preview(s);o=c.place(s,{"confirmation_id":p["confirmation_id"]})
    base=time.time()*1000
    for elapsed,stage in [(0,"PLACED"),(16000,"ACCEPTED"),(31000,"PREPARING"),(46000,"OUT_FOR_DELIVERY"),(61000,"DELIVERED")]:
        assert c.tracked({**o,"created_at":base-elapsed})["status"]==stage
    assert c.cancel(s,{"order_id":o["id"]})["status"]=="CANCELLED"
