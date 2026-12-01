'use client';
import {useEffect,useState} from 'react';
import {useSearchParams} from 'next/navigation';
import Link from 'next/link';
import QRCode from 'qrcode';
import {api,date} from '@/lib/api';
import {ArrowDownToLine, ArrowLeft, CheckCircle2} from 'lucide-react';
type Ticket={reference:string;qr_token:string;status:string;section:string;row:string;number:number};
type TicketData={booking:{event_title:string;reference:string};customer:string;date:string;venue:string;tickets:Ticket[]};
function TicketCard({t,data}:{t:Ticket;data:TicketData}){const [qr,setQr]=useState('');useEffect(()=>{QRCode.toDataURL(t.qr_token,{width:256,margin:2}).then(setQr)},[t.qr_token]);return <div className="digital-ticket"><div><span>YOUR DIGITAL TICKET / {t.reference}</span><h3>{data.booking.event_title}</h3><p>{date(data.date,{weekday:'short',day:'numeric',month:'short',year:'numeric'})} · {date(data.date,{hour:'2-digit',minute:'2-digit',hour12:false})} EAT</p><p>{data.venue}</p><div className="ticket-seat">{t.section} <span> / </span> Row {t.row} <span> / </span> Seat {t.number}</div><p>{data.customer} · {t.status.toUpperCase()}</p></div>{qr&&<img src={qr} alt={`QR code for ${t.reference}`} width={150} height={150}/>}</div>}
export function Tickets({reference}:{reference:string}){
  const params=useSearchParams();
  const [token,setToken]=useState(''),[data,setData]=useState<TicketData|null>(null),[status,setStatus]=useState('Checking your booking…'),[error,setError]=useState(''),[claimMessage,setClaimMessage]=useState(''),[retry,setRetry]=useState(0);
  useEffect(()=>{
    const linkToken=params.get('access');
    const t=linkToken||sessionStorage.getItem('tixora:'+reference)||'';
    if(linkToken){sessionStorage.setItem('tixora:'+reference,linkToken);window.history.replaceState(null,'',window.location.pathname)}
    setToken(t);setError('');
    let alive=true, attempts=0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const run=async()=>{
      try{
        let b=await api<{status:string}>('/bookings/'+reference,{headers:{'X-Booking-Token':t}});
        if(b.status==='pending')b=await api<{status:string}>(`/bookings/${reference}/verify`,{method:'POST',headers:{'X-Booking-Token':t}});
        if(!alive)return;
        if(b.status==='paid'){
          const d=await api<TicketData>(`/bookings/${reference}/tickets`,{headers:{'X-Booking-Token':t}});
          if(alive)setData(d);
        }else if(b.status==='pending' && attempts++<17){
          setStatus('Waiting for payment confirmation. You can keep this page open.');
          timer=setTimeout(run,5000);
        }else if(b.status==='pending'){
          setStatus('Payment is still being confirmed. Check again shortly; do not pay twice.');
        }else{
          setStatus(b.status==='review'?'Your payment requires manual review. Please contact support.':`Payment status: ${b.status}. Tickets are issued only after verification.`);
        }
      }catch(e){if(alive)setError(e instanceof Error?e.message:'Could not verify booking')}
    };
    void run();return()=>{alive=false;if(timer)clearTimeout(timer)};
  },[reference,params,retry]);
  async function saveBooking(){try{await api(`/account/bookings/${reference}/claim`,{method:'POST',headers:{'X-Booking-Token':token}});setClaimMessage('Booking saved to your account.')}catch(e){setClaimMessage(e instanceof Error?e.message:'Sign in to save this booking.')}}
  async function download(){try{const r=await fetch(`/api/bookings/${reference}/pdf`,{headers:{'X-Booking-Token':token}});if(!r.ok)throw Error('Unable to download your tickets.');const url=URL.createObjectURL(await r.blob());const a=document.createElement('a');a.href=url;a.download=`${reference}.pdf`;a.click();URL.revokeObjectURL(url)}catch(e){setError(e instanceof Error?e.message:'Download failed')}}
  return <div className="wrap checkout-wrap"><Link href="/events" className="booking-back"><ArrowLeft size={15}/> BACK TO EVENTS</Link><div className="eyebrow"><span className="eyebrow-line"/> YOUR BOOKING</div><h1 className="ticket-page-title">{data?'You’re on the list.':'Your tickets.'}</h1>{error?<><div className="inline-error">{error}</div>{token&&<button className="outline-link" onClick={()=>setRetry(n=>n+1)}>Check again</button>}</>:data?<><p className="ticket-confirm"><CheckCircle2 size={18}/> Payment confirmed · Booking {reference}</p><p className="ticket-privacy">Keep your QR codes private. Each ticket can be scanned once.</p>{token&&<p><button className="outline-link" onClick={saveBooking}>Save guest booking to my account</button> <Link href="/account">Sign in first</Link> {claimMessage&&<span role="status"> · {claimMessage}</span>}</p>}<div className="ticket-list">{data.tickets.map(t=><TicketCard key={t.reference} t={t} data={data}/>)}</div><button className="btn btn-green" onClick={download}>Download tickets <ArrowDownToLine size={17}/></button></>:<><p role="status">{status}</p><button className="outline-link" onClick={()=>setRetry(n=>n+1)}>Check again</button></>}</div>
}
