from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Literal
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')
    database_url: str = 'sqlite:///./tixora.db'
    database_pool_mode: Literal['session','transaction'] = 'session'
    environment: str = 'development'
    frontend_url: str = 'http://localhost:3000'
    session_secret: str = 'development-only-change-me-before-deployment'
    admin_username: str = 'admin'
    admin_password: str = ''
    paystack_secret_key: str = ''
    paystack_allow_live: bool = False
    paystack_api_base: str = 'https://api.paystack.co'
    hold_minutes: int = 10
    cron_secret: str = ''
    background_expiry_enabled: bool = True
    smtp_host: str = ''
    smtp_port: int = 587
    smtp_username: str = ''
    smtp_password: str = ''
    smtp_from: str = ''
    support_email: str = 'hello@tixora.example'
settings=Settings()
