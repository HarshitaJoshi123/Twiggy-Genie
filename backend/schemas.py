from typing import Literal, Optional
from pydantic import BaseModel, Field, ConfigDict, field_validator
Diet=Literal["veg","jain","eggetarian","nonveg"]
Allergen=Literal["peanut","tree_nut","dairy","gluten","egg","soy","shellfish"]
CITIES={"Bengaluru":(12.9716,77.5946),"Mumbai":(19.076,72.8777),"Delhi":(28.6139,77.209),"Hyderabad":(17.385,78.4867),"Chennai":(13.0827,80.2707),"Pune":(18.5204,73.8567)}
class Profile(BaseModel):
    name:str=Field("Food lover",max_length=80)
    city:str="Delhi"
    address:str=Field("",max_length=250)
    diet:Diet="veg"
    allergens:list[Allergen]=Field(default_factory=list)
    budget:int=Field(500,gt=0,le=100000)
    lat:float|None=Field(None,ge=-90,le=90)
    lng:float|None=Field(None,ge=-180,le=180)
    @field_validator("city",mode="before")
    @classmethod
    def city_valid(cls,v):
        for city in CITIES:
            if city.lower()==str(v).lower():return city
        raise ValueError("Unsupported city")
    def normalized(self):
        d=self.model_dump(); d["address"]=d["address"] or d["city"]+" city centre"
        if d["lat"] is None or d["lng"] is None:d["lat"],d["lng"]=CITIES[d["city"]]
        return d
class DishView(BaseModel):
    id:str
    restaurant_id:str
    name:str
    veg_type:Literal["veg","egg","nonveg"]
    jain_friendly:bool
    spice_level:int
    allergens:list[str]
    price:int
    prep_minutes:int
    rating:float
    restaurant_name:str
    cuisine:str
    city:str
    eta_minutes:int
    safe:bool
    blocked_reasons:list[str]=Field(default_factory=list)
class RestaurantView(BaseModel):
    id:str
    name:str
    city:str
    cuisine:str
    lat:float
    lng:float
    rating:float
    open_hours:str
    is_open:bool
    price_band:int
class RestaurantMatch(RestaurantView):
    delivery_eta:int
    matching_dishes:list[DishView]
class SearchResult(BaseModel):
    restaurants:list[RestaurantMatch]
    dishes:list[DishView]
    total_matches:int
class MenuResult(BaseModel):
    restaurant:RestaurantView
    dishes:list[DishView]
class CartItem(DishView):
    dish_id:str
    quantity:int
    subtotal:int
class CartView(BaseModel):
    items:list[CartItem]
    total:int
    budget:int
    eta_minutes:int
    version:int
class Preview(CartView):
    confirmation_id:str
    expires_at:float
    requires_additional_confirmation:bool
    above_budget:bool
class Order(BaseModel):
    id:str
    items:list[CartItem]
    total:int
    eta_minutes:int
    address:str
    created_at:float
    status:Literal["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED","CANCELLED"]
class CartAdd(BaseModel):
    dish_id:str
    quantity:int=Field(1,ge=0,le=100)
    mode:Literal["add","set"]="add"
class Confirm(BaseModel):
    confirmation_id:str
class PreviewRequest(BaseModel):
    high_value_approved:bool=False
class ChatRequest(BaseModel):
    message:str=Field(min_length=1,max_length=2000)
class Signup(BaseModel):
    email:str=Field(max_length=255)
    password:str=Field(min_length=8,max_length=200)
    profile:Profile
class Login(BaseModel):
    email:str=Field(max_length=255)
    password:str=Field(max_length=200)
