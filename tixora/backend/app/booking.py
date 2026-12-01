import hashlib, secrets
from datetime import datetime,timedelta,timezone
from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from .models import Event,Section,Seat,TicketCategory,Booking,BookingItem,SeatReservation,Ticket,Payment
from .config import settings

def utcnow():return datetime.now(timezone.utc)
def aware(x):return x.replace(tzinfo=timezone.utc) if x.tzinfo is None else x

def expire(db:Session):
    expired=db.scalars(select(Booking).where(Booking.status=='pending',Booking.expires_at<=utcnow()).with_for_update(skip_locked=True)).all()
    for b in expired:
        reservations=db.scalars(select(SeatReservation).where(SeatReservation.booking_id==b.id,SeatReservation.active.is_(True))).all()
        for r in reservations:
            db.execute(update(Seat).where(Seat.id==r.seat_id,Seat.status=='reserved').values(status='available'))
            r.active=False
        b.status='expired'
    db.flush()
    return len(expired)

def hold(db:Session,event_id:int,ids:list[int]):
    expire(db)
    event=db.get(Event,event_id)
    if not event or not event.published:raise HTTPException(404,'Event is not available')
    # Lock rows in a deterministic order. Conditional UPDATE also protects SQLite preview.
    rows=db.execute(select(Seat,Section,TicketCategory).join(Section,Seat.section_id==Section.id).join(TicketCategory,Section.category_id==TicketCategory.id).where(Seat.id.in_(ids),Section.event_id==event_id,TicketCategory.event_id==event_id).order_by(Seat.id).with_for_update()).all()
    if len(rows)!=len(ids) or any(s.status!='available' for s,_,_ in rows):raise HTTPException(409,'One or more seats are no longer available. Please choose again.')
    token=secrets.token_urlsafe(32); reference='TX-'+secrets.token_hex(12).upper(); expires=utcnow()+timedelta(minutes=settings.hold_minutes)
    b=Booking(reference=reference,access_hash=hashlib.sha256(token.encode()).hexdigest(),event_id=event_id,status='pending',total=sum(c.price for _,_,c in rows),expires_at=expires);db.add(b);db.flush()
    for seat,section,cat in rows:
        result=db.execute(update(Seat).where(Seat.id==seat.id,Seat.status=='available').values(status='reserved'))
        if result.rowcount!=1: raise HTTPException(409,'Seats were just reserved. Please choose again.')
        db.add(BookingItem(booking_id=b.id,seat_id=seat.id,category_id=cat.id,price=cat.price));db.add(SeatReservation(booking_id=b.id,seat_id=seat.id,expires_at=expires,active=True))
    db.flush();return b,token

def authorized(db:Session,reference:str,token:str|None,request=None):
    b=db.scalar(select(Booking).where(Booking.reference==reference))
    if not b:raise HTTPException(404,'Booking not found')
    if request and b.user_id:
        from .customer_auth import current_customer
        user=current_customer(request,db)
        if user and user.id==b.user_id:return b
    if not token:raise HTTPException(404,'Booking not found')
    from .security import email_token_valid
    if not secrets.compare_digest(b.access_hash,hashlib.sha256(token.encode()).hexdigest()) and not email_token_valid(reference,token):raise HTTPException(404,'Booking not found')
    return b

def finalize(db:Session,reference:str,transaction:dict):
    b=db.scalar(select(Booking).where(Booking.reference==reference).with_for_update().execution_options(populate_existing=True))
    if not b:raise HTTPException(404,'Unknown payment reference')
    payment=db.scalar(select(Payment).where(Payment.booking_id==b.id))
    if not payment:raise HTTPException(409,'No initialized payment')
    if transaction.get('reference')!=reference or transaction.get('status')!='success' or transaction.get('currency')!='KES' or transaction.get('amount')!=b.total*100:
        raise HTTPException(400,'Payment verification mismatch')
    if b.status=='paid':return b,False
    if b.status!='pending' or aware(b.expires_at)<=utcnow():
        for reservation in db.scalars(select(SeatReservation).where(SeatReservation.booking_id==b.id,SeatReservation.active.is_(True))).all():
            db.execute(update(Seat).where(Seat.id==reservation.seat_id,Seat.status=='reserved').values(status='available'))
            reservation.active=False
        b.status='review'; payment.status='review';db.commit();return b,False
    reservations=db.scalars(select(SeatReservation).where(SeatReservation.booking_id==b.id,SeatReservation.active.is_(True)).with_for_update()).all()
    items=db.scalars(select(BookingItem).where(BookingItem.booking_id==b.id)).all()
    if not reservations or len(reservations)!=len(items):
        b.status='review';payment.status='review';db.commit();return b,False
    for r in reservations:
        result=db.execute(update(Seat).where(Seat.id==r.seat_id,Seat.status=='reserved').values(status='sold'))
        if result.rowcount!=1:raise HTTPException(409,'Seat reconciliation required')
        r.active=False
    for item in items:
        qr=secrets.token_urlsafe(32)
        db.add(Ticket(booking_item_id=item.id,reference='TIX-'+secrets.token_hex(10).upper(),qr_token=qr,qr_hash=hashlib.sha256(qr.encode()).hexdigest()))
    b.status='paid';b.paid_at=utcnow();payment.status='success';payment.gateway_id=str(transaction.get('id',''));payment.verified_at=utcnow()
    db.commit();return b,True


def fail_pending(db:Session,reference:str):
    b=db.scalar(select(Booking).where(Booking.reference==reference).with_for_update().execution_options(populate_existing=True))
    if not b or b.status!='pending': return b
    for r in db.scalars(select(SeatReservation).where(SeatReservation.booking_id==b.id,SeatReservation.active.is_(True))).all():
        db.execute(update(Seat).where(Seat.id==r.seat_id,Seat.status=='reserved').values(status='available'))
        r.active=False
    b.status='failed'
    payment=db.scalar(select(Payment).where(Payment.booking_id==b.id))
    if payment:payment.status='failed'
    db.commit();return b
