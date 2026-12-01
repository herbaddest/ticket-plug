import {Suspense} from 'react';
import {EventList} from '@/components/event-list';
export default function Page(){return <Suspense fallback={<div className="wrap page-wrap">Loading events…</div>}><EventList/></Suspense>}
