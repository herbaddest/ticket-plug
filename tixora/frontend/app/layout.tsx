import type { Metadata } from 'next';
import './globals.css';
import { Header, Footer } from '@/components/chrome';
export const metadata: Metadata = { title: 'Tixora — Be there for it', description: 'Discover unforgettable events and find your place in the crowd.' };
export default function Layout({children}:{children:React.ReactNode}) { return <html lang="en"><body><Header/><main>{children}</main><Footer/></body></html> }
