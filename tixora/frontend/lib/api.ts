export type Category = {id:number; name:string; price:number; color:string};
export type Event = {id:number; slug:string; title:string; subtitle:string; description:string; starts_at:string; venue:string; city:string; category:string; image_url:string; min_price:number; categories?:Category[]; published:boolean};
export type Section = {id:number; name:string; level:string; category_id:number; price:number; capacity:number; available:number; state:string; index:number};
export type Seat = {id:number; section_id:number; row:string; number:number; status:string; price:number; section_name:string};
export const kes = (n:number)=>`KES ${new Intl.NumberFormat('en-KE').format(n)}`;
export const date = (s:string, opts:Intl.DateTimeFormatOptions={day:'numeric',month:'short',year:'numeric'})=>new Intl.DateTimeFormat('en-GB',{timeZone:'Africa/Nairobi',...opts}).format(new Date(s));
export async function api<T>(path:string, init?:RequestInit):Promise<T> {
 const r=await fetch('/api'+path,{...init,headers:{'Content-Type':'application/json',...(init?.headers||{})},cache:'no-store'});
 let data: any; try {data=await r.json()} catch {throw new Error('Unable to reach the service. Please try again.')}
 if(!r.ok) throw new Error(typeof data.detail==='string'?data.detail:'Something went wrong. Please try again.'); return data as T;
}
