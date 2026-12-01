from datetime import datetime
from pydantic import BaseModel, Field, field_validator
import re
class HoldIn(BaseModel):
    event_id:int
    seat_ids:list[int]=Field(min_length=1,max_length=8)
    @field_validator('seat_ids')
    @classmethod
    def unique(cls,v):
        if len(v)!=len(set(v)): raise ValueError('Seats must be unique')
        return v
class CustomerIn(BaseModel):
    name:str=Field(min_length=2,max_length=120)
    email:str=Field(min_length=3,max_length=254)
    phone:str=Field(min_length=9,max_length=20)
    @field_validator('name','email','phone')
    @classmethod
    def trim(cls,v):return v.strip()
    @field_validator('email')
    @classmethod
    def email_check(cls,v):
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',v):raise ValueError('Enter a valid email')
        return v.lower()
    @field_validator('phone')
    @classmethod
    def phone_check(cls,v):
        if not re.fullmatch(r'[+0-9 ()-]{9,20}',v):raise ValueError('Enter a valid phone number')
        return v
class LoginIn(BaseModel):
    username:str=Field(min_length=1,max_length=100)
    password:str=Field(min_length=1,max_length=200)
class ScanIn(BaseModel):
    token:str=Field(min_length=10,max_length=200)
class EventIn(BaseModel):
    slug:str=Field(min_length=3,max_length=100,pattern=r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
    title:str=Field(min_length=3,max_length=180)
    subtitle:str=Field(default='',max_length=300)
    description:str=Field(default='',max_length=5000)
    starts_at:datetime
    venue:str=Field(min_length=2,max_length=180)
    city:str=Field(min_length=2,max_length=100)
    category:str=Field(default='Football',max_length=60)
    image_url:str=Field(default='/stadium.jpg',max_length=500)
    published:bool=False
class CategoryIn(BaseModel):
    name:str=Field(min_length=2,max_length=100)
    price:int=Field(ge=0,le=10000000)
    color:str=Field(default='#176b48',pattern=r'^#[0-9a-fA-F]{6}$')
class SectionIn(BaseModel):
    name:str=Field(min_length=1,max_length=80)
    level:str=Field(pattern=r'^(LV1|LV2|LV3|GOLD|PLAT|SKY|ACC)$')
    category_id:int
    rows:int=Field(ge=1,le=26)
    seats_per_row:int=Field(ge=1,le=100)

class CustomerEmailIn(BaseModel):
    email:str=Field(min_length=3,max_length=254)
    @field_validator('email')
    @classmethod
    def valid_email(cls,v):
        v=v.strip().lower()
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',v):raise ValueError('Enter a valid email')
        return v

class LoginTokenIn(BaseModel):
    token:str=Field(min_length=20,max_length=100)
