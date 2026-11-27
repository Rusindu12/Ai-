import type { Metadata, Viewport } from 'next';
import './globals.css';
import { AuthProvider } from '@/components/layout/auth-provider';
import { ThemeProvider } from '@/components/layout/theme-provider';

export const metadata: Metadata = {
  title: 'NOVA AI — Ultimate AI Business Platform',
  description: 'AI chat, image, video, voice, PDF, web search, coding, translation, and more. Unified credits, subscriptions, payments, and financial dashboard.',
  openGraph: {
    siteName: 'NOVA AI',
    title: 'NOVA AI — Ultimate AI Business Platform',
    description: 'Unified AI platform with chat, generation, credits, subscriptions, and financial dashboard.',
    images: ['/nova-logo.png'],
  },
};

export const viewport: Viewport = {
  themeColor: [{ color: '#2563eb' }],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head />
      <body className="font-sans min-h-screen antialiased selection:bg-nova-accent/30 selection:text-white">
        <AuthProvider>
          <ThemeProvider defaultTheme="system">{children}</ThemeProvider>
        </AuthProvider>
      </body>
    </html>
  );
}
