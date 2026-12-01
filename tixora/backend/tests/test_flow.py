import os,tempfile, json, hashlib, hmac
from datetime import timedelta
from pathlib import Path
file=Path(tempfile.gettempdir())/'tixora-tests.db'
file.unlink(missing_ok=True)
os.environ.update(DATABASE_URL=f'sqlite:///{file}', ADMIN_PASSWORD='test-password', SESSION_SECRET='test-secret-at-least-thirty-two-characters', PAYSTACK_SECRET_KEY='sk_test_example', FRONTEND_URL='http://localhost:3000')
from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app.models import Booking,Seat,Ticket
from app.booking import utcnow
from app import paystack
from sqlalchemy import select,func

def test_complete_flow(monkeypatch):
    with TestClient(app) as c:
        event=c.get('/api/events').json()[0]
        assert event['starts_at']=='2027-01-05T08:00:00+00:00'
        best=c.get(f"/api/events/{event['slug']}/best?quantity=2").json()
        ids=[s['id'] for s in best['seats']]
        assert len(ids)==2 and best['seats'][0]['price']==1500
        h=c.post('/api/bookings/hold',json={'event_id':event['id'],'seat_ids':ids});assert h.status_code==201,h.text
        o=h.json();ref=o['reference'];headers={'X-Booking-Token':o['access_token']}
        assert c.post('/api/bookings/hold',json={'event_id':event['id'],'seat_ids':ids}).status_code==409
        assert c.get('/api/bookings/'+ref).status_code==404
        assert c.get('/api/bookings/'+ref,headers=headers).json()['total']==3000
        def gateway(method,path,**kw):
            if path=='/transaction/initialize':return {'authorization_url':'https://checkout.paystack.com/test'}
            return {'reference':ref,'status':'success','amount':300000,'currency':'KES','id':123}
        monkeypatch.setattr(paystack,'request',gateway)
        res=c.post('/api/bookings/'+ref+'/pay',headers=headers,json={'name':'Test Person','email':'test@example.com','phone':'0712345678'});assert res.status_code==200,res.text
        payload=json.dumps({'event':'charge.success','data':{'reference':ref}}).encode()
        assert c.post('/api/paystack/webhook',content=payload,headers={'x-paystack-signature':'bad'}).status_code==401
        sig=hmac.new(b'sk_test_example',payload,hashlib.sha512).hexdigest()
        assert c.post('/api/paystack/webhook',content=payload,headers={'x-paystack-signature':sig}).status_code==200
        assert c.post('/api/paystack/webhook',content=payload,headers={'x-paystack-signature':sig}).status_code==200
        ts=c.get('/api/bookings/'+ref+'/tickets',headers=headers);assert ts.status_code==200,ts.text
        assert len(ts.json()['tickets'])==2
        assert c.get('/api/bookings/'+ref+'/pdf',headers=headers).headers['content-type']=='application/pdf'
        assert c.post('/api/admin/scan',json={'token':ts.json()['tickets'][0]['qr_token']}).status_code==401
        assert c.post('/api/admin/login',json={'username':'admin','password':'test-password'}).status_code==200
        token=ts.json()['tickets'][0]['qr_token']
        assert c.post('/api/admin/scan',json={'token':token}).json()['status']=='valid'
        assert c.post('/api/admin/scan',json={'token':token}).json()['status']=='used'
        with SessionLocal() as db: assert db.scalar(select(func.count(Ticket.id)))==2

def test_expiry():
    with TestClient(app) as c:
        best=c.get('/api/events/bayern-munich-vs-ajax/best?quantity=1').json();sid=best['seats'][0]['id']
        res=c.post('/api/bookings/hold',json={'event_id':1,'seat_ids':[sid]}).json()
        with SessionLocal.begin() as db:
            b=db.scalar(select(Booking).where(Booking.reference==res['reference']));b.expires_at=utcnow()-timedelta(seconds=1)
        info=c.get('/api/bookings/'+res['reference'],headers={'X-Booking-Token':res['access_token']}).json()
        assert info['status']=='expired'
        with SessionLocal() as db:assert db.get(Seat,sid).status=='available'

def test_failed_payment_and_amount_validation(monkeypatch):
    with TestClient(app) as c:
        best=c.get('/api/events/bayern-munich-vs-ajax/best?quantity=1').json();seat_id=best['seats'][0]['id']
        order=c.post('/api/bookings/hold',json={'event_id':1,'seat_ids':[seat_id]}).json();ref=order['reference'];headers={'X-Booking-Token':order['access_token']}
        def gateway(method,path,**kw):
            if path=='/transaction/initialize':return {'authorization_url':'https://checkout.paystack.com/test'}
            return {'reference':ref,'status':'success','amount':1,'currency':'KES','id':123}
        monkeypatch.setattr(paystack,'request',gateway)
        assert c.post('/api/bookings/'+ref+'/pay',headers=headers,json={'name':'Test Person','email':'test@example.com','phone':'0712345678'}).status_code==200
        assert c.post('/api/bookings/'+ref+'/verify',headers=headers).status_code==400
        with SessionLocal() as db: assert db.get(Seat,seat_id).status=='reserved'
        monkeypatch.setattr(paystack,'request',lambda *a,**k:{'reference':ref,'status':'failed'})
        assert c.post('/api/bookings/'+ref+'/verify',headers=headers).json()['status']=='failed'
        with SessionLocal() as db: assert db.get(Seat,seat_id).status=='available'

def test_live_payments_require_explicit_production_setup(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, 'paystack_secret_key', 'sk_live_example')
    monkeypatch.setattr(settings, 'environment', 'development')
    monkeypatch.setattr(settings, 'paystack_allow_live', True)
    assert not paystack.configured()
    monkeypatch.setattr(settings, 'environment', 'production')
    monkeypatch.setattr(settings, 'frontend_url', 'https://tickets.example')
    monkeypatch.setattr(settings, 'database_url', 'postgresql+psycopg://example')
    monkeypatch.setattr(settings, 'smtp_host', 'smtp.example')
    monkeypatch.setattr(settings, 'smtp_from', 'tickets@example.com')
    monkeypatch.setattr(settings, 'paystack_allow_live', False)
    assert not paystack.configured()
    monkeypatch.setattr(settings, 'paystack_allow_live', True)
    assert paystack.configured()

def test_expiry_endpoint_is_protected(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings,'cron_secret','test-scheduler-secret')
    with TestClient(app) as c:
        assert c.get('/api/internal/expire').status_code==401
        assert c.get('/api/internal/expire',headers={'Authorization':'Bearer wrong'}).status_code==401
        assert c.get('/api/internal/expire',headers={'Authorization':'Bearer test-scheduler-secret'}).status_code==200

def test_customer_signin_booking_ownership_and_logout(monkeypatch):
    from app.config import settings
    from app import main
    sent=[]
    monkeypatch.setattr(settings,'smtp_host','smtp.example')
    monkeypatch.setattr(settings,'smtp_from','hello@example.com')
    monkeypatch.setattr(main,'send_login_link',lambda email,token:sent.append((email,token)))
    with TestClient(app) as c, TestClient(app) as other:
        # Create a guest hold first; email alone cannot claim it.
        best=c.get('/api/events/bayern-munich-vs-ajax/best?quantity=1').json()
        guest=c.post('/api/bookings/hold',json={'event_id':1,'seat_ids':[best['seats'][0]['id']]}).json()
        assert c.post('/api/account/request-link',json={'email':'Person@Example.com'}).status_code==200
        assert sent[-1][0]=='person@example.com'
        token=sent[-1][1]
        assert c.post('/api/account/confirm',json={'token':token}).status_code==200
        assert c.post('/api/account/confirm',json={'token':token}).status_code==400
        assert c.get('/api/account/me').json()['email']=='person@example.com'
        assert c.get('/api/account/bookings').json()==[]
        assert c.post('/api/account/bookings/'+guest['reference']+'/claim').status_code==404
        assert c.post('/api/account/bookings/'+guest['reference']+'/claim',headers={'X-Booking-Token':guest['access_token']}).status_code==200
        assert c.get('/api/bookings/'+guest['reference']).status_code==200
        assert len(c.get('/api/account/bookings').json())==1
        assert other.get('/api/bookings/'+guest['reference']).status_code==404
        assert other.get('/api/account/bookings').status_code==401
        # New holds are attached only to the signed-in account.
        best=c.get('/api/events/bayern-munich-vs-ajax/best?quantity=1').json()
        owned=c.post('/api/bookings/hold',json={'event_id':1,'seat_ids':[best['seats'][0]['id']]}).json()
        assert c.get('/api/bookings/'+owned['reference']).status_code==200
        assert len(c.get('/api/account/bookings').json())==2
        assert c.post('/api/account/logout').status_code==200
        assert c.get('/api/account/me').status_code==401
        assert c.get('/api/bookings/'+owned['reference']).status_code==404
        assert c.get('/api/bookings/'+owned['reference'],headers={'X-Booking-Token':owned['access_token']}).status_code==200

def test_customer_links_expire_and_require_smtp(monkeypatch):
    from app.config import settings
    from app import main
    from app.models import CustomerLoginLink
    monkeypatch.setattr(settings,'smtp_host','')
    with TestClient(app) as c:
        assert c.post('/api/account/request-link',json={'email':'test@example.com'}).status_code==503
        monkeypatch.setattr(settings,'smtp_host','smtp.example')
        monkeypatch.setattr(settings,'smtp_from','hello@example.com')
        sent=[];monkeypatch.setattr(main,'send_login_link',lambda email,token:sent.append(token))
        assert c.post('/api/account/request-link',json={'email':'expire@example.com'}).status_code==200
        with SessionLocal.begin() as db:
            link=db.scalar(select(CustomerLoginLink).where(CustomerLoginLink.email=='expire@example.com'))
            link.expires_at=utcnow()-timedelta(seconds=1)
        assert c.post('/api/account/confirm',json={'token':sent[0]}).status_code==400
        assert c.post('/api/account/request-link',json={'email':'test@example.com'},headers={'Origin':'https://evil.example'}).status_code==403

def test_database_pool_options():
    from app.database import engine_options
    import pytest
    sqlite=engine_options('sqlite:///./test.db','session')
    assert sqlite['connect_args']['check_same_thread'] is False
    transaction=engine_options('postgresql+psycopg://user:password@host:6543/postgres','transaction')
    assert transaction['connect_args']['prepare_threshold'] is None
    assert transaction['pool_size']==1 and transaction['max_overflow']==0
    with pytest.raises(ValueError):engine_options('sqlite:///./test.db','transaction')
