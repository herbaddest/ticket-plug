import secrets
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from fastapi import HTTPException, Request
from .config import settings
serializer=URLSafeTimedSerializer(settings.session_secret)
def guest_email_token(reference:str)->str:return serializer.dumps(reference,salt='tixora-guest')
def email_token_valid(reference:str,token:str)->bool:
    try:return serializer.loads(token,salt='tixora-guest',max_age=60*60*24*90)==reference
    except (BadSignature,SignatureExpired):return False
def admin_session()->str:return serializer.dumps(settings.admin_username,salt='tixora-admin')
def require_admin(request:Request)->str:
    try:
        name=serializer.loads(request.cookies.get('tixora_admin',''),salt='tixora-admin',max_age=60*60*8)
        if not secrets.compare_digest(name,settings.admin_username):raise ValueError()
        if request.method not in ('GET','HEAD','OPTIONS'):
            origin=request.headers.get('origin','')
            if settings.environment == 'production' and origin.rstrip('/') != settings.frontend_url.rstrip('/'):raise HTTPException(403,'Invalid request origin')
        return name
    except HTTPException:raise
    except Exception:raise HTTPException(401,'Admin sign-in required')
