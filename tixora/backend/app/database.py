from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from .config import settings
def engine_options(url:str, pool_mode:str):
    if url.startswith('sqlite'):
        if pool_mode=='transaction':raise ValueError('Transaction pooler mode requires PostgreSQL with psycopg')
        return {'connect_args':{'check_same_thread':False},'pool_pre_ping':True}
    if pool_mode=='transaction':
        if not url.startswith('postgresql+psycopg://'):
            raise ValueError('Transaction pooler mode requires postgresql+psycopg://')
        # Supabase shared transaction pooler does not support prepared statements.
        return {'connect_args':{'prepare_threshold':None},'pool_pre_ping':True,'pool_size':1,'max_overflow':0}
    return {'pool_pre_ping':True}
engine=create_engine(settings.database_url,**engine_options(settings.database_url,settings.database_pool_mode))
if settings.database_url.startswith('sqlite'):
    @event.listens_for(engine, 'connect')
    def set_sqlite_pragma(conn, rec):
        conn.execute('PRAGMA foreign_keys=ON')
SessionLocal=sessionmaker(bind=engine,expire_on_commit=False,autoflush=False)
class Base(DeclarativeBase): pass
def get_db():
    with SessionLocal() as session:
        yield session
