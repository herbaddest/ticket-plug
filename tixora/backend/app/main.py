import hashlib,hmac,json,secrets,time,io,asyncio,os
from collections import defaultdict,deque
from contextlib import asynccontextmanager
from datetime import timezone,timedelta
from fastapi import FastAPI,Depends,HTTPException,Request,Response,Header,BackgroundTasks
from fastapi.responses import StreamingResponse
from sqlalchemy import select,func,update
from sqlalchemy.orm import Session
from .config import settings
from .database import Base,engine,SessionLocal,get_db
from .models import *
from .schemas import *
from .booking import hold,expire,authorized,finalize,fail_pending,utcnow,aware
from .security import admin_session,require_admin
from . import paystack
from .mail import send_confirmation,send_login_link
from .customer_auth import current_customer,require_customer,check_origin,token_hash

@asynccontextmanager
async def lifespan(app:FastAPI):
    if settings.environment=='production':
        if settings.database_url.startswith('sqlite') or len(settings.session_secret)<32 or settings.session_secret.startswith('development-') or not settings.admin_password:
            raise RuntimeError('Production requires PostgreSQL, a strong session secret and admin credentials')
    else:
        Base.metadata.create_all(engine)
        from .seed import seed
        seed()
    async def cleanup():
        while True:
            await asyncio.sleep(30)
            try:
                with SessionLocal.begin() as db:expire(db)
            except Exception:
                import logging;logging.exception('Hold expiry failed')
    task=asyncio.create_task(cleanup()) if settings.background_expiry_enabled and not os.environ.get('VERCEL') else None
    yield
    if task: task.cancel()
app=FastAPI(title='Tixora API',lifespan=lifespan)
@app.middleware('http')
async def security_headers(request:Request, call_next):
    response=await call_next(request)
    response.headers['Cache-Control']='no-store'
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='no-referrer'
    return response

# Development only: production requires a shared edge/Redis limiter.
buckets=defaultdict(deque)
def limit(request:Request,scope:str,max_count:int=30):
    now=time.monotonic();key=(scope,request.client.host if request.client else 'unknown');q=buckets[key]
    while q and q[0]<now-60:q.popleft()
    if len(q)>=max_count:raise HTTPException(429,'Too many requests. Please try again later.')
    q.append(now)
def ev_json(db,e):
    venue=db.get(Venue,e.venue_id);cats=db.scalars(select(TicketCategory).where(TicketCategory.event_id==e.id).order_by(TicketCategory.id)).all()
    return {'id':e.id,'slug':e.slug,'title':e.title,'subtitle':e.subtitle,'description':e.description,'starts_at':aware(e.starts_at).isoformat(),'venue':venue.name,'city':venue.city,'category':e.category,'image_url':e.image_url,'published':e.published,'min_price':min((c.price for c in cats),default=0),'categories':[{'id':c.id,'name':c.name,'price':c.price,'color':c.color} for c in cats]}
def get_event(db,slug,published=True):
    e=db.scalar(select(Event).where(Event.slug==slug))
    if not e or (published and not e.published):raise HTTPException(404,'Event not found')
    return e
def get_sections(db,e):
    rows=db.execute(select(Section,TicketCategory,func.count(Seat.id),func.sum((Seat.status=='available').cast(Integer))).join(TicketCategory,Section.category_id==TicketCategory.id).outerjoin(Seat,Seat.section_id==Section.id).where(Section.event_id==e.id).group_by(Section.id,TicketCategory.id).order_by(Section.sort_index)).all()
    return [{'id':s.id,'name':s.name,'level':s.level,'category_id':c.id,'price':c.price,'capacity':total,'available':available or 0,'state':'available' if available else 'sold_out','index':s.sort_index} for s,c,total,available in rows]
def seat_json(seat,sec,cat):return {'id':seat.id,'section_id':sec.id,'row':seat.row,'number':seat.number,'status':seat.status,'price':cat.price,'section_name':sec.name}
@app.get('/api/internal/expire')
def scheduled_expiry(authorization:str|None=Header(default=None),db:Session=Depends(get_db)):
    expected = settings.cron_secret
    if not expected or not authorization or not secrets.compare_digest(authorization, 'Bearer '+expected):
        raise HTTPException(401,'Unauthorized')
    count=expire(db);db.commit();return {'expired_bookings':count}
@app.get('/api/health')
def health():return {'ok':True,'payment_configured':paystack.configured()}
@app.get('/api/events')
def events(db:Session=Depends(get_db)):
    return [ev_json(db,e) for e in db.scalars(select(Event).where(Event.published.is_(True)).order_by(Event.starts_at)).all()]
@app.get('/api/events/{slug}')
def event(slug:str,db:Session=Depends(get_db)):return ev_json(db,get_event(db,slug))
@app.get('/api/events/{slug}/sections')
def sections(slug:str,db:Session=Depends(get_db)):
    expire(db);db.commit();return get_sections(db,get_event(db,slug))
@app.get('/api/sections/{section_id}/seats')
def seats(section_id:int,db:Session=Depends(get_db)):
    expire(db);db.commit()
    rows=db.execute(select(Seat,Section,TicketCategory).join(Section,Seat.section_id==Section.id).join(TicketCategory,Section.category_id==TicketCategory.id).join(Event,Event.id==Section.event_id).where(Section.id==section_id,Event.published.is_(True)).order_by(Seat.row,Seat.number)).all()
    return [seat_json(*row) for row in rows]
@app.get('/api/events/{slug}/best')
def best(slug:str,quantity:int=2,category_id:int|None=None,db:Session=Depends(get_db)):
    if not 1<=quantity<=8:raise HTTPException(422,'Quantity must be between 1 and 8')
    expire(db);db.commit();e=get_event(db,slug);sections=get_sections(db,e)
    for s in sorted(sections,key=lambda x:(x['price'],x['index'])):
        if category_id and s['category_id']!=category_id:continue
        seats=db.scalars(select(Seat).where(Seat.section_id==s['id'],Seat.status=='available').order_by(Seat.row,Seat.number)).all()
        for i in range(len(seats)-quantity+1):
            block=seats[i:i+quantity]
            if all(x.row==block[0].row for x in block) and block[-1].number-block[0].number==quantity-1:
                sec=db.get(Section,s['id']);cat=db.get(TicketCategory,s['category_id'])
                return {'section':s,'seats':[seat_json(x,sec,cat) for x in block]}
    raise HTTPException(409,'No adjacent seats available for this selection')
@app.post('/api/bookings/hold',status_code=201)
def reserve(body:HoldIn,request:Request,db:Session=Depends(get_db)):
    limit(request,'hold',30)
    try:
        b,token=hold(db,body.event_id,body.seat_ids);user=current_customer(request,db);b.user_id=user.id if user else None;db.commit();return {'reference':b.reference,'access_token':token,'expires_at':aware(b.expires_at).isoformat()}
    except HTTPException:db.rollback();raise
    except Exception:
        db.rollback();raise HTTPException(409,'Could not reserve those seats. Please try again.')
def booking_json(db,b):
    event=db.get(Event,b.event_id)
    items=db.execute(select(BookingItem,Seat,Section).join(Seat,BookingItem.seat_id==Seat.id).join(Section,Seat.section_id==Section.id).where(BookingItem.booking_id==b.id)).all()
    return {'reference':b.reference,'status':b.status,'expires_at':aware(b.expires_at).isoformat(),'total':b.total,'event_title':event.title,'seats':[{'section':sec.name,'row':seat.row,'number':seat.number,'price':item.price} for item,seat,sec in items]}
@app.get('/api/bookings/{reference}')
def booking(reference:str,request:Request,x_booking_token:str|None=Header(default=None),db:Session=Depends(get_db)):
    b=authorized(db,reference,x_booking_token,request);expire(db);db.commit();return booking_json(db,b)
@app.post('/api/bookings/{reference}/pay')
def pay(reference:str,body:CustomerIn,request:Request,x_booking_token:str|None=Header(default=None),db:Session=Depends(get_db)):
    limit(request,'checkout',10)
    if not paystack.configured():raise HTTPException(503,'Paystack is not configured yet. No payment has been taken.')
    b=authorized(db,reference,x_booking_token,request)
    b=db.scalar(select(Booking).where(Booking.id==b.id).with_for_update())
    if b.status!='pending' or aware(b.expires_at)<=utcnow():raise HTTPException(409,'Seat hold expired. Please select seats again.')
    existing=db.scalar(select(Payment).where(Payment.booking_id==b.id))
    if existing:
        try:
            data=json.loads(existing.raw_response or '{}')
            if data.get('authorization_url'):return {'authorization_url':data['authorization_url']}
        except ValueError:pass
        raise HTTPException(409,'A payment is already being prepared. Please contact support if this persists.')
    b.customer_name=body.name;b.email=body.email;b.phone=body.phone
    payment=Payment(booking_id=b.id,reference=b.reference,status='initializing');db.add(payment);db.commit()
    data=paystack.request('POST','/transaction/initialize',json={'email':b.email,'amount':b.total*100,'currency':'KES','reference':b.reference,'callback_url':settings.frontend_url.rstrip('/')+'/tickets/'+b.reference,'metadata':{'booking_reference':b.reference,'customer_name':b.customer_name,'phone':b.phone}})
    url=data.get('authorization_url','')
    if not url.startswith('https://checkout.paystack.com/'):raise HTTPException(502,'Invalid payment provider response')
    # Do not overwrite a verified webhook outcome that raced initialization.
    db.execute(update(Payment).where(Payment.id==payment.id,Payment.status=='initializing').values(raw_response=json.dumps({'authorization_url':url}),status='pending'));db.commit()
    return {'authorization_url':url}
@app.post('/api/paystack/webhook')
async def webhook(request:Request,background:BackgroundTasks,db:Session=Depends(get_db)):
    raw=await request.body()
    if len(raw)>100000 or not paystack.verify_signature(raw,request.headers.get('x-paystack-signature','')):raise HTTPException(401,'Invalid signature')
    try:data=json.loads(raw)
    except ValueError:raise HTTPException(400,'Invalid JSON')
    if data.get('event')!='charge.success':return {'ok':True}
    reference=data.get('data',{}).get('reference')
    if not isinstance(reference,str) or len(reference)>80:raise HTTPException(400,'Invalid reference')
    verified=paystack.request('GET','/transaction/verify/'+reference)
    b,created=finalize(db,reference,verified)
    if created and b.email:background.add_task(send_confirmation,b.reference,b.email,db.get(Event,b.event_id).title)
    return {'ok':True}
@app.post('/api/bookings/{reference}/verify')
def verify(reference:str,request:Request,background:BackgroundTasks,x_booking_token:str|None=Header(default=None),db:Session=Depends(get_db)):
    limit(request,'verify',20);b=authorized(db,reference,x_booking_token,request)
    if b.status=='paid':return {'status':'paid'}
    if not db.scalar(select(Payment).where(Payment.booking_id==b.id)):raise HTTPException(409,'Payment not initialized')
    verified=paystack.request('GET','/transaction/verify/'+reference)
    if verified.get('status') in ('failed','abandoned','reversed'):
        fail_pending(db,reference);return {'status':'failed'}
    if verified.get('status')!='success':return {'status':'pending'}
    b,created=finalize(db,reference,verified)
    if created and b.email:background.add_task(send_confirmation,b.reference,b.email,db.get(Event,b.event_id).title)
    return {'status':b.status}
@app.get('/api/bookings/{reference}/tickets')
def tickets(reference:str,request:Request,x_booking_token:str|None=Header(default=None),db:Session=Depends(get_db)):
    b=authorized(db,reference,x_booking_token,request)
    if b.status!='paid':raise HTTPException(409,'Payment is not confirmed')
    rows=db.execute(select(Ticket,BookingItem,Seat,Section).join(BookingItem,Ticket.booking_item_id==BookingItem.id).join(Seat,Seat.id==BookingItem.seat_id).join(Section,Section.id==Seat.section_id).where(BookingItem.booking_id==b.id)).all()
    e=db.get(Event,b.event_id);v=db.get(Venue,e.venue_id)
    return {'booking':booking_json(db,b),'customer':b.customer_name,'date':aware(e.starts_at).isoformat(),'venue':v.name,'tickets':[{'reference':t.reference,'qr_token':t.qr_token,'status':t.status,'section':s.name,'row':seat.row,'number':seat.number} for t,item,seat,s in rows]}
@app.get('/api/bookings/{reference}/pdf')
def pdf(reference:str,request:Request,x_booking_token:str|None=Header(default=None),db:Session=Depends(get_db)):
    data=tickets(reference,request,x_booking_token,db)
    import qrcode
    from reportlab.pdfgen import canvas
    from reportlab.lib.utils import ImageReader
    out=io.BytesIO();p=canvas.Canvas(out,pagesize=(595,842))
    for t in data['tickets']:
        p.setFillColorRGB(.06,.1,.12);p.rect(0,0,595,842,fill=1,stroke=0);p.setFillColorRGB(1,1,1);p.setFont('Helvetica-Bold',24);p.drawString(42,785,'TIXORA / DIGITAL TICKET');p.setFont('Helvetica-Bold',21);p.drawString(42,725,data['booking']['event_title'][:48]);p.setFont('Helvetica',12)
        for y,text in [(680,'Customer: '+str(data['customer'])),(655,'Venue: '+data['venue'][:65]),(630,'Date: '+data['date']),(605,f"{t['section']} / Row {t['row']} / Seat {t['number']}"),(580,'Ticket: '+t['reference'])]:p.drawString(42,y,text)
        img=qrcode.make(t['qr_token']);p.drawImage(ImageReader(img.get_image()),42,315,200,200);p.drawString(42,280,'Present this QR code at the venue. Keep it private.');p.showPage()
    p.save();out.seek(0);return StreamingResponse(out,media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="{reference}.pdf"','Cache-Control':'no-store'})
@app.post('/api/account/request-link')
def request_login_link(body:CustomerEmailIn,request:Request,db:Session=Depends(get_db)):
    check_origin(request);limit(request,'customer-link',5)
    if not settings.smtp_host or not settings.smtp_from:raise HTTPException(503,'Sign-in email is not configured yet. Guest checkout remains available.')
    token=secrets.token_urlsafe(32)
    link=CustomerLoginLink(email=body.email,token_hash=token_hash(token),expires_at=utcnow()+timedelta(minutes=15))
    db.add(link);db.commit()
    try:send_login_link(body.email,token)
    except Exception:
        db.delete(link);db.commit()
        raise HTTPException(503,'Could not send the sign-in email. Please try again later.')
    return {'ok':True}

@app.post('/api/account/confirm')
def confirm_login(body:LoginTokenIn,request:Request,response:Response,db:Session=Depends(get_db)):
    check_origin(request);limit(request,'customer-confirm',10)
    # The conditional update makes links single-use even under concurrent requests.
    result=db.execute(update(CustomerLoginLink).where(CustomerLoginLink.token_hash==token_hash(body.token),CustomerLoginLink.used_at.is_(None),CustomerLoginLink.expires_at>utcnow()).values(used_at=utcnow()).returning(CustomerLoginLink.email)).first()
    if not result:raise HTTPException(400,'This sign-in link is invalid, expired or already used.')
    email=result[0];user=db.scalar(select(User).where(User.email==email))
    if user and user.role!='customer':raise HTTPException(403,'This email cannot be used for a customer account.')
    if not user:
        user=User(email=email,name='',role='customer');db.add(user);db.flush()
    session_token=secrets.token_urlsafe(32)
    db.add(CustomerSession(user_id=user.id,token_hash=token_hash(session_token),expires_at=utcnow()+timedelta(days=30)));db.commit()
    response.set_cookie('tixora_customer',session_token,httponly=True,secure=settings.environment=='production',samesite='lax',max_age=30*24*3600,path='/')
    return {'email':user.email}

@app.get('/api/account/me')
def account_me(request:Request,db:Session=Depends(get_db)):
    user=require_customer(request,db);return {'email':user.email}

@app.post('/api/account/logout')
def customer_logout(request:Request,response:Response,db:Session=Depends(get_db)):
    check_origin(request)
    token=request.cookies.get('tixora_customer','')
    if token and len(token)<=200:
        session=db.scalar(select(CustomerSession).where(CustomerSession.token_hash==token_hash(token)))
        if session:db.delete(session);db.commit()
    response.delete_cookie('tixora_customer',path='/');return {'ok':True}

@app.get('/api/account/bookings')
def account_bookings(request:Request,db:Session=Depends(get_db)):
    user=require_customer(request,db);expire(db);db.commit()
    bookings=db.scalars(select(Booking).where(Booking.user_id==user.id).order_by(Booking.created_at.desc()).limit(100)).all()
    return [booking_json(db,b) for b in bookings]

@app.post('/api/account/bookings/{reference}/claim')
def claim_booking(reference:str,request:Request,x_booking_token:str|None=Header(default=None),db:Session=Depends(get_db)):
    check_origin(request);limit(request,'customer-claim',20);user=require_customer(request,db)
    # A valid booking-specific guest credential is required: email matching alone never claims a booking.
    b=authorized(db,reference,x_booking_token)
    result=db.execute(update(Booking).where(Booking.id==b.id,Booking.user_id.is_(None)).values(user_id=user.id))
    if result.rowcount!=1:
        db.refresh(b)
        if b.user_id!=user.id:raise HTTPException(409,'This booking is already linked to another account')
    db.commit();return {'ok':True}

@app.post('/api/admin/login')
def login(body:LoginIn,request:Request,response:Response):
    limit(request,'admin-login',5)
    if not settings.admin_password or not secrets.compare_digest(body.username,settings.admin_username) or not secrets.compare_digest(body.password,settings.admin_password):raise HTTPException(401,'Incorrect username or password')
    response.set_cookie('tixora_admin',admin_session(),httponly=True,secure=settings.environment=='production',samesite='lax',max_age=8*3600,path='/')
    return {'ok':True}
@app.post('/api/admin/logout')
def logout(request:Request,response:Response,admin:str=Depends(require_admin)):
    response.delete_cookie('tixora_admin',path='/');return {'ok':True}
@app.get('/api/admin/overview')
def overview(admin:str=Depends(require_admin),db:Session=Depends(get_db)):
    booking_count=db.scalar(select(func.count(Booking.id))) or 0
    revenue=db.scalar(select(func.sum(Booking.total)).where(Booking.status=='paid')) or 0
    paid=db.scalar(select(func.count(Booking.id)).where(Booking.status=='paid')) or 0
    pending=db.scalar(select(func.count(Booking.id)).where(Booking.status=='pending')) or 0
    review=db.scalar(select(func.count(Booking.id)).where(Booking.status=='review')) or 0
    return {'bookings':booking_count,'revenue':revenue,'successful':paid,'pending':pending,'review':review}
@app.get('/api/admin/bookings')
def admin_bookings(admin:str=Depends(require_admin),db:Session=Depends(get_db)):
    return [{'reference':b.reference,'customer':b.customer_name,'email':b.email,'phone':b.phone,'event':db.get(Event,b.event_id).title,'status':b.status,'total':b.total,'created_at':aware(b.created_at).isoformat()} for b in db.scalars(select(Booking).order_by(Booking.created_at.desc()).limit(200)).all()]
@app.get('/api/admin/events')
def admin_events(admin:str=Depends(require_admin),db:Session=Depends(get_db)):
    return [ev_json(db,e) for e in db.scalars(select(Event).order_by(Event.starts_at)).all()]
@app.post('/api/admin/events',status_code=201)
def create_event(body:EventIn,admin:str=Depends(require_admin),db:Session=Depends(get_db)):
    if body.starts_at.tzinfo is None:raise HTTPException(422,'Include the event timezone')
    if db.scalar(select(Event).where(Event.slug==body.slug)):raise HTTPException(409,'Slug already exists')
    venue=Venue(name=body.venue,city=body.city);db.add(venue);db.flush()
    e=Event(slug=body.slug,title=body.title,subtitle=body.subtitle,description=body.description,starts_at=body.starts_at.astimezone(timezone.utc),venue_id=venue.id,category=body.category,image_url=body.image_url,published=body.published);db.add(e);db.commit();return ev_json(db,e)
@app.put('/api/admin/events/{event_id}')
def edit_event(event_id:int,body:EventIn,admin:str=Depends(require_admin),db:Session=Depends(get_db)):
    e=db.get(Event,event_id)
    if not e:raise HTTPException(404,'Event not found')
    if body.starts_at.tzinfo is None:raise HTTPException(422,'Include the event timezone')
    duplicate=db.scalar(select(Event).where(Event.slug==body.slug,Event.id!=event_id))
    if duplicate:raise HTTPException(409,'Slug already exists')
    for key in ('slug','title','subtitle','description','starts_at','category','image_url','published'):
        value=getattr(body,key)
        setattr(e,key,value.astimezone(timezone.utc) if key=='starts_at' else value)
    v=db.get(Venue,e.venue_id);v.name=body.venue;v.city=body.city;db.commit();return ev_json(db,e)
@app.post('/api/admin/events/{event_id}/categories',status_code=201)
def add_category(event_id:int,body:CategoryIn,admin:str=Depends(require_admin),db:Session=Depends(get_db)):
    if not db.get(Event,event_id):raise HTTPException(404,'Event not found')
    if db.scalar(select(TicketCategory).where(TicketCategory.event_id==event_id,TicketCategory.name==body.name)):raise HTTPException(409,'Category already exists')
    cat=TicketCategory(event_id=event_id,**body.model_dump());db.add(cat);db.commit();return {'id':cat.id}
@app.post('/api/admin/events/{event_id}/sections',status_code=201)
def add_section(event_id:int,body:SectionIn,admin:str=Depends(require_admin),db:Session=Depends(get_db)):
    c=db.get(TicketCategory,body.category_id)
    if not c or c.event_id!=event_id:raise HTTPException(422,'Category must belong to this event')
    if db.scalar(select(Section).where(Section.event_id==event_id,Section.name==body.name)):raise HTTPException(409,'Section already exists')
    s=Section(event_id=event_id,name=body.name,level=body.level,category_id=body.category_id,sort_index=10000);db.add(s);db.flush()
    db.add_all([Seat(section_id=s.id,row=chr(65+r),number=n,status='available') for r in range(body.rows) for n in range(1,body.seats_per_row+1)]);db.commit();return {'id':s.id}
@app.post('/api/admin/seats/{seat_id}/{action}')
def manage_seat(seat_id:int,action:str,admin:str=Depends(require_admin),db:Session=Depends(get_db)):
    if action not in ('block','release'):raise HTTPException(422,'Invalid action')
    old,new=('available','blocked') if action=='block' else ('blocked','available')
    result=db.execute(update(Seat).where(Seat.id==seat_id,Seat.status==old).values(status=new));db.commit()
    if not result.rowcount:raise HTTPException(409,'Seat cannot be changed in its current state')
    return {'status':new}
@app.post('/api/admin/scan')
def scan(body:ScanIn,admin:str=Depends(require_admin),db:Session=Depends(get_db)):
    hashed=hashlib.sha256(body.token.encode()).hexdigest()
    ticket=db.scalar(select(Ticket).where(Ticket.qr_hash==hashed).with_for_update())
    if not ticket:return {'status':'invalid','message':'INVALID TICKET'}
    if ticket.status=='used':
        db.add(ValidationRecord(ticket_id=ticket.id,scanned_by=admin,result='duplicate'));db.commit();return {'status':'used','message':'ALREADY USED'}
    if ticket.status!='valid':return {'status':'invalid','message':'INVALID TICKET'}
    result=db.execute(update(Ticket).where(Ticket.id==ticket.id,Ticket.status=='valid').values(status='used',scanned_at=utcnow()))
    if not result.rowcount:db.rollback();return {'status':'used','message':'ALREADY USED'}
    db.add(ValidationRecord(ticket_id=ticket.id,scanned_by=admin,result='valid'));db.commit()
    return {'status':'valid','message':'VALID','reference':ticket.reference}
@app.put('/api/admin/categories/{category_id}')
def edit_category(category_id:int,body:CategoryIn,admin:str=Depends(require_admin),db:Session=Depends(get_db)):
    c=db.get(TicketCategory,category_id)
    if not c:raise HTTPException(404,'Category not found')
    if db.scalar(select(TicketCategory).where(TicketCategory.event_id==c.event_id,TicketCategory.name==body.name,TicketCategory.id!=c.id)):raise HTTPException(409,'Category already exists')
    c.name=body.name;c.price=body.price;c.color=body.color;db.commit();return {'id':c.id}
@app.get('/api/admin/tickets')
def admin_tickets(admin:str=Depends(require_admin),db:Session=Depends(get_db)):
    rows=db.execute(select(Ticket,Booking,Seat,Section).join(BookingItem,Ticket.booking_item_id==BookingItem.id).join(Booking,BookingItem.booking_id==Booking.id).join(Seat,BookingItem.seat_id==Seat.id).join(Section,Seat.section_id==Section.id).order_by(Ticket.id.desc()).limit(200)).all()
    return [{'reference':t.reference,'status':t.status,'booking':b.reference,'customer':b.customer_name,'section':sec.name,'row':seat.row,'number':seat.number} for t,b,seat,sec in rows]
@app.get('/api/admin/events/{event_id}/sections')
def admin_sections(event_id:int,admin:str=Depends(require_admin),db:Session=Depends(get_db)):
    e=db.get(Event,event_id)
    if not e:raise HTTPException(404,'Event not found')
    expire(db);db.commit();return get_sections(db,e)
@app.get('/api/admin/sections/{section_id}/seats')
def admin_seats(section_id:int,admin:str=Depends(require_admin),db:Session=Depends(get_db)):
    rows=db.execute(select(Seat,Section,TicketCategory).join(Section,Seat.section_id==Section.id).join(TicketCategory,Section.category_id==TicketCategory.id).where(Section.id==section_id).order_by(Seat.row,Seat.number)).all()
    return [seat_json(*row) for row in rows]
