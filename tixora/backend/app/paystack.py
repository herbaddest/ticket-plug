import hashlib,hmac,httpx
from fastapi import HTTPException
from .config import settings

def configured():
    key=settings.paystack_secret_key
    if key.startswith('sk_test_'): return True
    if key.startswith('sk_live_'):
        return (settings.environment == 'production' and settings.paystack_allow_live
                and settings.frontend_url.startswith('https://')
                and settings.database_url.startswith(('postgresql://','postgresql+psycopg://'))
                and bool(settings.smtp_host and settings.smtp_from)
                and settings.paystack_api_base.rstrip('/') == 'https://api.paystack.co')
    return False
def request(method:str,path:str,**kwargs):
    if not configured():raise HTTPException(503,'Paystack is not configured yet. No payment has been taken.')
    try:
        with httpx.Client(timeout=20) as c:
            r=c.request(method,settings.paystack_api_base.rstrip('/')+path,headers={'Authorization':f'Bearer {settings.paystack_secret_key}'},**kwargs)
            data=r.json()
        if r.status_code>=400 or not data.get('status'):raise HTTPException(502,'Payment provider request failed. Please try again.')
        return data['data']
    except (httpx.HTTPError,ValueError,KeyError):raise HTTPException(502,'Payment provider is unavailable. Please try again.')
def verify_signature(body:bytes,signature:str)->bool:
    return bool(settings.paystack_secret_key) and hmac.compare_digest(hmac.new(settings.paystack_secret_key.encode(),body,hashlib.sha512).hexdigest(),signature)
