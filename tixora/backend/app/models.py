from datetime import datetime, timezone
from sqlalchemy import String, Integer, Boolean, DateTime, ForeignKey, UniqueConstraint, Index, Text, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base

def now(): return datetime.now(timezone.utc)
class User(Base):
    __tablename__='users'
    id:Mapped[int]=mapped_column(primary_key=True)
    email:Mapped[str]=mapped_column(String(254), unique=True, index=True)
    name:Mapped[str]=mapped_column(String(120))
    password_hash:Mapped[str|None]=mapped_column(String(255),nullable=True)
    role:Mapped[str]=mapped_column(String(20),default='customer')
class Venue(Base):
    __tablename__='venues'
    id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(180))
    city:Mapped[str]=mapped_column(String(100))
class Event(Base):
    __tablename__='events'
    id:Mapped[int]=mapped_column(primary_key=True)
    slug:Mapped[str]=mapped_column(String(180),unique=True,index=True)
    title:Mapped[str]=mapped_column(String(180))
    subtitle:Mapped[str]=mapped_column(String(300),default='')
    description:Mapped[str]=mapped_column(Text,default='')
    starts_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),index=True)
    venue_id:Mapped[int]=mapped_column(ForeignKey('venues.id'))
    category:Mapped[str]=mapped_column(String(60),default='Football')
    image_url:Mapped[str]=mapped_column(String(500),default='/stadium.jpg')
    published:Mapped[bool]=mapped_column(Boolean,default=False,index=True)
class TicketCategory(Base):
    __tablename__='ticket_categories'
    __table_args__=(UniqueConstraint('event_id','name'),CheckConstraint('price >= 0'))
    id:Mapped[int]=mapped_column(primary_key=True)
    event_id:Mapped[int]=mapped_column(ForeignKey('events.id',ondelete='CASCADE'),index=True)
    name:Mapped[str]=mapped_column(String(100))
    price:Mapped[int]=mapped_column(Integer) # KES, whole units
    color:Mapped[str]=mapped_column(String(20),default='#176b48')
class Section(Base):
    __tablename__='sections'
    __table_args__=(UniqueConstraint('event_id','name'),)
    id:Mapped[int]=mapped_column(primary_key=True)
    event_id:Mapped[int]=mapped_column(ForeignKey('events.id',ondelete='CASCADE'),index=True)
    category_id:Mapped[int]=mapped_column(ForeignKey('ticket_categories.id'))
    name:Mapped[str]=mapped_column(String(80))
    level:Mapped[str]=mapped_column(String(30))
    sort_index:Mapped[int]=mapped_column(Integer,default=0)
class Seat(Base):
    __tablename__='seats'
    __table_args__=(UniqueConstraint('section_id','row','number'),CheckConstraint("status in ('available','reserved','sold','blocked')"),Index('seat_section_status','section_id','status'))
    id:Mapped[int]=mapped_column(primary_key=True)
    section_id:Mapped[int]=mapped_column(ForeignKey('sections.id',ondelete='CASCADE'))
    row:Mapped[str]=mapped_column(String(8))
    number:Mapped[int]=mapped_column(Integer)
    status:Mapped[str]=mapped_column(String(20),default='available')
class Booking(Base):
    __tablename__='bookings'
    __table_args__=(CheckConstraint("status in ('pending','paid','expired','failed','review')"),)
    id:Mapped[int]=mapped_column(primary_key=True)
    reference:Mapped[str]=mapped_column(String(80),unique=True,index=True)
    access_hash:Mapped[str]=mapped_column(String(64))
    event_id:Mapped[int]=mapped_column(ForeignKey('events.id'))
    user_id:Mapped[int|None]=mapped_column(ForeignKey('users.id'),nullable=True)
    customer_name:Mapped[str|None]=mapped_column(String(120))
    email:Mapped[str|None]=mapped_column(String(254))
    phone:Mapped[str|None]=mapped_column(String(20))
    status:Mapped[str]=mapped_column(String(20),default='pending',index=True)
    total:Mapped[int]=mapped_column(Integer)
    expires_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),index=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    paid_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
class BookingItem(Base):
    __tablename__='booking_items'
    __table_args__=(UniqueConstraint('booking_id','seat_id'),)
    id:Mapped[int]=mapped_column(primary_key=True)
    booking_id:Mapped[int]=mapped_column(ForeignKey('bookings.id'),index=True)
    seat_id:Mapped[int]=mapped_column(ForeignKey('seats.id'))
    category_id:Mapped[int]=mapped_column(ForeignKey('ticket_categories.id'))
    price:Mapped[int]=mapped_column(Integer)
class SeatReservation(Base):
    __tablename__='seat_reservations'
    id:Mapped[int]=mapped_column(primary_key=True)
    seat_id:Mapped[int]=mapped_column(ForeignKey('seats.id'),index=True)
    booking_id:Mapped[int]=mapped_column(ForeignKey('bookings.id'),index=True)
    expires_at:Mapped[datetime]=mapped_column(DateTime(timezone=True))
    active:Mapped[bool]=mapped_column(Boolean,default=True)
Index('one_active_reservation_per_seat',SeatReservation.seat_id,unique=True,postgresql_where=SeatReservation.active.is_(True),sqlite_where=SeatReservation.active.is_(True))
class Payment(Base):
    __tablename__='payments'
    id:Mapped[int]=mapped_column(primary_key=True)
    booking_id:Mapped[int]=mapped_column(ForeignKey('bookings.id'),unique=True)
    reference:Mapped[str]=mapped_column(String(80),unique=True,index=True)
    status:Mapped[str]=mapped_column(String(30),default='initializing')
    gateway_id:Mapped[str|None]=mapped_column(String(100))
    verified_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    raw_response:Mapped[str|None]=mapped_column(Text)
class Ticket(Base):
    __tablename__='tickets'
    id:Mapped[int]=mapped_column(primary_key=True)
    booking_item_id:Mapped[int]=mapped_column(ForeignKey('booking_items.id'),unique=True)
    reference:Mapped[str]=mapped_column(String(80),unique=True,index=True)
    qr_hash:Mapped[str]=mapped_column(String(64),unique=True)
    qr_token:Mapped[str]=mapped_column(String(100))
    status:Mapped[str]=mapped_column(String(20),default='valid')
    scanned_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
class ValidationRecord(Base):
    __tablename__='ticket_validation_records'
    id:Mapped[int]=mapped_column(primary_key=True)
    ticket_id:Mapped[int]=mapped_column(ForeignKey('tickets.id'),index=True)
    scanned_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    scanned_by:Mapped[str]=mapped_column(String(100))
    result:Mapped[str]=mapped_column(String(20))

class CustomerLoginLink(Base):
    __tablename__='customer_login_links'
    id:Mapped[int]=mapped_column(primary_key=True)
    email:Mapped[str]=mapped_column(String(254),index=True)
    token_hash:Mapped[str]=mapped_column(String(64),unique=True,index=True)
    expires_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),index=True)
    used_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)

class CustomerSession(Base):
    __tablename__='customer_sessions'
    id:Mapped[int]=mapped_column(primary_key=True)
    user_id:Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),index=True)
    token_hash:Mapped[str]=mapped_column(String(64),unique=True,index=True)
    expires_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),index=True)
