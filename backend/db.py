"""SQLAlchemy persistence. Catalogue rows preserve the provided IDs.
User-owned state is persisted in an aggregate for atomic ordering; separate
catalogue and auth tables are relational. PostgreSQL locks the user row during
mutations; SQLite local development uses a process lock.
"""
from __future__ import annotations
import os, json, threading, secrets, hashlib, time
from pathlib import Path
from contextlib import contextmanager
from dotenv import load_dotenv
from sqlalchemy import create_engine, String, Integer, JSON, ForeignKey, select, Float, Boolean
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session
from sqlalchemy.pool import StaticPool
load_dotenv()
ROOT=Path(__file__).resolve().parents[1]
url=os.getenv("DATABASE_URL","sqlite:///./twiggy.sqlite")
if url.startswith("postgresql://"): url=url.replace("postgresql://","postgresql+psycopg://",1)
if url.startswith("postgres://"): url=url.replace("postgres://","postgresql+psycopg://",1)
kwargs={"pool_pre_ping":True}
if url.startswith("sqlite"):
    kwargs["connect_args"]={"check_same_thread":False}
    if ":memory:" in url:kwargs["poolclass"]=StaticPool
engine=create_engine(url,**kwargs)
lock=threading.RLock()
class Base(DeclarativeBase): pass
class User(Base):
    __tablename__="users"
    id:Mapped[str]=mapped_column(String(64),primary_key=True)
    email:Mapped[str|None]=mapped_column(String(255),unique=True,nullable=True)
    password_hash:Mapped[str|None]=mapped_column(String(256),nullable=True)
    salt:Mapped[str|None]=mapped_column(String(64),nullable=True)
    profile:Mapped[dict]=mapped_column(JSON,nullable=False)
    version:Mapped[int]=mapped_column(Integer,default=0)
class Token(Base):
    __tablename__="tokens"
    digest:Mapped[str]=mapped_column(String(64),primary_key=True)
    user_id:Mapped[str]=mapped_column(ForeignKey("users.id"),index=True)
    expires:Mapped[float]=mapped_column(Float,nullable=False)
class State(Base):
    __tablename__="user_state"
    user_id:Mapped[str]=mapped_column(ForeignKey("users.id"),primary_key=True)
    data:Mapped[dict]=mapped_column(JSON,nullable=False)
class Restaurant(Base):
    __tablename__="restaurants"
    id:Mapped[str]=mapped_column(String(8),primary_key=True)
    city:Mapped[str]=mapped_column(String(40),index=True)
    name:Mapped[str]=mapped_column(String(180))
    cuisine:Mapped[str]=mapped_column(String(50),index=True)
    is_open:Mapped[bool]=mapped_column(Boolean)
    data:Mapped[dict]=mapped_column(JSON)
class Dish(Base):
    __tablename__="dishes"
    id:Mapped[str]=mapped_column(String(8),primary_key=True)
    restaurant_id:Mapped[str]=mapped_column(ForeignKey("restaurants.id"),index=True)
    name:Mapped[str]=mapped_column(String(180))
    price:Mapped[int]=mapped_column(Integer)
    veg_type:Mapped[str]=mapped_column(String(15),index=True)
    data:Mapped[dict]=mapped_column(JSON)
def initialize():
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        if session.get(Restaurant,"R001") is None:
            rs=json.loads((ROOT/"data/restaurants.json").read_text())
            ds=json.loads((ROOT/"data/dishes.json").read_text())
            session.add_all([Restaurant(id=r["id"],city=r["city"],name=r["name"],cuisine=r["cuisine"],is_open=r["is_open"],data=r) for r in rs])
            session.flush()
            session.add_all([Dish(id=d["id"],restaurant_id=d["restaurant_id"],name=d["name"],price=d["price"],veg_type=d["veg_type"],data=d) for d in ds])
            session.commit()
def read_catalog():
    with Session(engine) as session:
        restaurants=[r.data for r in session.scalars(select(Restaurant).order_by(Restaurant.id))]
        dishes=[d.data for d in session.scalars(select(Dish).order_by(Dish.id))]
        return restaurants,dishes
def hash_token(token):return hashlib.sha256(token.encode()).hexdigest()
def hash_password(password,salt):return hashlib.pbkdf2_hmac("sha256",password.encode(),bytes.fromhex(salt),310000).hex()
def lookup_token(token):
    if not token:return None
    with Session(engine) as session:
        t=session.get(Token,hash_token(token))
        return t.user_id if t and t.expires>time.time() else None
def issue_token(session,user_id):
    t=secrets.token_urlsafe(48)
    session.add(Token(digest=hash_token(t),user_id=user_id,expires=time.time()+86400*7))
    return t
def create_user(profile,state,email=None,password=None):
    uid=secrets.token_hex(16);salt=secrets.token_hex(16) if password else None
    with Session(engine) as session:
        session.add(User(id=uid,email=email,salt=salt,password_hash=hash_password(password,salt) if password else None,profile=profile))
        session.flush();session.add(State(user_id=uid,data=state));t=issue_token(session,uid);session.commit()
    return {"token":t,"profile":profile}
def login(email,password):
    with Session(engine) as session:
        u=session.scalar(select(User).where(User.email==email))
        if not u or not u.password_hash or not secrets.compare_digest(u.password_hash,hash_password(password,u.salt)):return None
        t=issue_token(session,u.id);session.commit();return {"token":t,"profile":u.profile}
def read_state(uid):
    with Session(engine) as session:
        u=session.get(User,uid);s=session.get(State,uid)
        if not u or not s:raise KeyError("Unknown user")
        return {**s.data,"profile":u.profile}
@contextmanager
def transaction(uid):
    # JSON state and profile update atomically; no LLM/network call while locked.
    with lock,Session(engine) as session,session.begin():
        u=session.scalar(select(User).where(User.id==uid).with_for_update())
        row=session.get(State,uid)
        if not u or not row:raise KeyError("Unknown user")
        # Deep copy prevents nested JSON dirty tracking ambiguity.
        s=json.loads(json.dumps(row.data));s["profile"]=json.loads(json.dumps(u.profile))
        yield s
        u.profile=s.pop("profile");u.version+=1;row.data=s

class GroupInvite(Base):
    __tablename__="group_invites"
    digest:Mapped[str]=mapped_column(String(64),primary_key=True)
    owner_id:Mapped[str]=mapped_column(ForeignKey("users.id"),index=True)
    expires:Mapped[float]=mapped_column(Float,nullable=False)
def create_group(uid):
    raw=secrets.token_urlsafe(32)
    with Session(engine) as session:
        session.add(GroupInvite(digest=hash_token(raw),owner_id=uid,expires=time.time()+86400));session.commit()
    return raw
def group_owner(raw):
    with Session(engine) as session:
        row=session.get(GroupInvite,hash_token(raw))
        return row.owner_id if row and row.expires>time.time() else None
def revoke_group(uid,raw):
    with Session(engine) as session:
        row=session.get(GroupInvite,hash_token(raw))
        if not row or row.owner_id!=uid:return False
        session.delete(row);session.commit();return True
