import {Suspense} from 'react';
import {Tickets} from '@/components/tickets';
export default async function Page({params}:{params:Promise<{reference:string}>}){const {reference}=await params;return <Suspense fallback={<div className="wrap page-wrap">Loading tickets…</div>}><Tickets reference={reference}/></Suspense>}
