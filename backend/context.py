"""Contextual recommendations using IST and optional weather from city centre.
No personal address is transmitted. Weather requests are opt-in and fail closed.
"""
from datetime import datetime
from zoneinfo import ZoneInfo
import httpx
from .schemas import CITIES
def time_suggestion():
    hour=datetime.now(ZoneInfo("Asia/Kolkata")).hour
    if hour<11:return {"period":"breakfast","prompt":"Find me South Indian breakfast"}
    if hour<16:return {"period":"lunch","prompt":"Get me a healthy lunch"}
    if hour<19:return {"period":"evening snacks","prompt":"Find me street food snacks"}
    return {"period":"dinner","prompt":"Find me a North Indian dinner"}
async def weather_suggestion(city):
    lat,lng=CITIES[city]
    try:
        async with httpx.AsyncClient(timeout=6) as http:
            res=await http.get("https://api.open-meteo.com/v1/forecast",params={"latitude":lat,"longitude":lng,"current":"temperature_2m,weather_code","timezone":"Asia/Kolkata"})
            res.raise_for_status();current=res.json()["current"]
        temp=current["temperature_2m"];code=current["weather_code"]
        if code>=51 and code<=82:prompt="Find me spicy street food"
        elif temp>=30:prompt="Find me a light healthy meal"
        else:prompt="Find me a warm North Indian meal"
        return {"available":True,"temperature_c":temp,"weather_code":code,"prompt":prompt}
    except Exception:return {"available":False,"prompt":time_suggestion()["prompt"]}
