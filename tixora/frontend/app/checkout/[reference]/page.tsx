import {Checkout} from '@/components/checkout';
export default async function Page({params}:{params:Promise<{reference:string}>}){const {reference}=await params;return <Checkout reference={reference}/>}
