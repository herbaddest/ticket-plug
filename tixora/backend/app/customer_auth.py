"""Customer sessions use random, revocable database-backed credentials."""
import hashlib
from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import CustomerSession, User
from .booking import utcnow
from .config import settings

def token_hash(token:str)->str:
    return hashlib.sha256(token.encode()).hexdigest()

def current_customer(request:Request, db:Session):
    token=request.cookies.get('tixora_customer','')
    if not token or len(token)>200:return None
    return db.scalar(select(User).join(CustomerSession,CustomerSession.user_id==User.id).where(CustomerSession.token_hash==token_hash(token),CustomerSession.expires_at>utcnow(),User.role=='customer'))

def require_customer(request:Request, db:Session):
    user=current_customer(request,db)
    if not user:raise HTTPException(401,'Please sign in to your account')
    return user

def check_origin(request:Request):
    origin=request.headers.get('origin')
    if (origin and origin.rstrip('/')!=settings.frontend_url.rstrip('/')) or (settings.environment=='production' and not origin):
        raise HTTPException(403,'Invalid request origin')
