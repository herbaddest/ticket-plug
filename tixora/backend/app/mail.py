import logging,smtplib
from email.message import EmailMessage
from .config import settings
from .security import guest_email_token
log=logging.getLogger('tixora')
def send_confirmation(reference:str,email:str,event:str):
    if not settings.smtp_host or not settings.smtp_from:
        log.warning('Ticket email not sent: SMTP is not configured (reference %s)',reference);return
    msg=EmailMessage();msg['Subject']=f'Your Tixora tickets: {event}';msg['From']=settings.smtp_from;msg['To']=email
    link=f'{settings.frontend_url.rstrip("/")}/tickets/{reference}?access={guest_email_token(reference)}'
    msg.set_content(f'Your booking {reference} is confirmed.\n\nView and download your tickets: {link}\n\nKeep this link private.\nNeed help? {settings.support_email}')
    try:
        with smtplib.SMTP(settings.smtp_host,settings.smtp_port,timeout=15) as smtp:
            smtp.starttls()
            if settings.smtp_username:smtp.login(settings.smtp_username,settings.smtp_password)
            smtp.send_message(msg)
    except Exception:log.exception('Ticket confirmation email failed for %s',reference)

def send_login_link(email:str,token:str):
    """Send the token in a URL fragment, so it isn't sent in HTTP request logs."""
    if not settings.smtp_host or not settings.smtp_from:
        raise RuntimeError('Email delivery is not configured')
    msg=EmailMessage();msg['Subject']='Your Tixora sign-in link';msg['From']=settings.smtp_from;msg['To']=email
    link=f'{settings.frontend_url.rstrip("/")}/account/confirm#{token}'
    msg.set_content(f'Use this link to sign in or create your Tixora account:\n\n{link}\n\nThis link expires in 15 minutes and can be used once. If you did not request it, ignore this email. Never share this link.')
    with smtplib.SMTP(settings.smtp_host,settings.smtp_port,timeout=15) as smtp:
        smtp.starttls()
        if settings.smtp_username:smtp.login(settings.smtp_username,settings.smtp_password)
        smtp.send_message(msg)
