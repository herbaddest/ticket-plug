from datetime import datetime, timezone
from sqlalchemy import select
from .database import SessionLocal
from .models import Venue,Event,TicketCategory,Section,Seat

def seed():
    with SessionLocal.begin() as db:
        if db.scalar(select(Event.id).where(Event.slug=='bayern-munich-vs-ajax')): return
        venue=Venue(name='Raila Odinga International Stadium, Talanta Sports City',city='Nairobi');db.add(venue);db.flush()
        event=Event(slug='bayern-munich-vs-ajax',title='Bayern Munich vs Ajax',subtitle='Two great teams. One unforgettable matchday.',description='Experience the energy of live football as Bayern Munich and Ajax meet in Nairobi. Choose your place in the stands and be there for every moment.',starts_at=datetime.fromisoformat('2027-01-05T11:00:00+03:00').astimezone(timezone.utc),venue_id=venue.id,category='Football',image_url='/stadium.jpg',published=True);db.add(event);db.flush()
        defs=[('Level 3 · Goals',2000,'#bc935c'),('Level 3 · Corners',1500,'#ae775e'),('Level 3 · Sidelines',2000,'#6d9a78'),('Level 3 · Upper',1600,'#679a99'),('Level 1',3500,'#176b48'),('Level 2',2500,'#7b86aa'),('Gold',6000,'#b8a15b'),('Platinum',45000,'#a39ba5'),('Skybox',25000,'#9482a7'),('Accessible',1600,'#7aac9a')]
        cats={}
        for name,price,color in defs:
            c=TicketCategory(event_id=event.id,name=name,price=price,color=color);db.add(c);db.flush();cats[name]=c.id
        def add(name,level,category,rows,per,index):
            sec=Section(event_id=event.id,category_id=cats[category],name=name,level=level,sort_index=index);db.add(sec);db.flush()
            db.add_all([Seat(section_id=sec.id,row=chr(65+r),number=n,status='available') for r in range(rows) for n in range(1,per+1)])
        for n in range(101,129):add(f'Section {n}','LV1','Level 1',6,12,n)
        for n in range(201,221):add(f'Section {n}','LV2','Level 2',7,14,n)
        for n in range(401,436):
            cat='Level 3 · Goals' if n<=408 else 'Level 3 · Corners' if n<=416 else 'Level 3 · Sidelines' if n<=428 else 'Level 3 · Upper'
            add(f'Section {n}','LV3',cat,8,16,n)
        for n in range(1,9):add(f'Gold {n}','GOLD','Gold',3,10,1000+n)
        for n in range(1,5):add(f'Platinum {n}','PLAT','Platinum',2,8,2000+n)
        for n in range(301,351):add(f'Skybox {n}','SKY','Skybox',1,6,n)
        for n in range(1,7):add(f'Accessible {n}','ACC','Accessible',1,8,3000+n)
if __name__=='__main__': seed()
