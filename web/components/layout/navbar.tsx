'use client';

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { useState } from 'react';
import {
  Menu,
  Sun,
  Moon,
  CreditCard,
  Bot,
  Image,
  Video,
  Mic,
  FileText,
  Search,
  User,
  LogOut,
  ShieldAlert,
  LayoutDashboard,
  Settings,
  Bell,
} from 'lucide-react';
import { useAuth } from './auth-provider';
import { useTheme } from './theme-provider';

const NAV_ITEMS = [
  { name: 'Dashboard', href: '/dashboard', icon: LayoutDashboard },
  { name: 'AI Chat', href: '/chat', icon: Bot },
  { name: 'Assets', href: '/assets', icon: FileText },
  { name: 'Billing', href: '/billing', icon: CreditCard },
  { name: 'Admin', href: '/admin', icon: ShieldAlert },
];

export function Navbar() {
  const [mobileMenu, setMobileMenu] = useState(false);
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();
  const { theme, setTheme, toggle } = useTheme();

  return (
    <nav className="sticky top-0 z-50 border-b border-nova-border bg-nova-surface backdrop-blur-md">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-nova-500 via-indigo-500 to-violet-500 flex items-center justify-center text-white font-bold shadow-lg shadow-nova-accent">
              N
            </div>
            <Link href="/" className="font-display font-bold text-xl tracking-tight text-nova-text">
              NOVA AI
            </Link>
          </div>

          <div className="hidden md:flex items-center gap-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.name}
                  href={item.href}
                  className={`flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-medium transition-colors ${
                    active
                      ? 'bg-nova-accent text-nova-accent border border-nova-accent'
                      : 'text-nova-text-secondary hover:text-nova-text hover:bg-nova-bg'
                  }`}
                >
                  <Icon size={16} />
                  {item.name}
                </Link>
              );
            })}
          </div>

          <div className="flex items-center gap-3">
            {theme !== undefined && (
              <button
                onClick={toggle}
                className="p-2 rounded-lg text-nova-text-secondary hover:text-nova-accent hover:bg-nova-bg transition-colors"
                aria-label="Toggle theme"
              >
                {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
              </button>
            )}
            {user ? (
              <div className="hidden md:flex items-center gap-3 pl-4 border-l border-nova-border">
                <button
                  onClick={() => router.push('/profile')}
                  className="p-2 rounded-lg text-nova-text-secondary hover:text-nova-text hover:bg-nova-bg transition-colors"
                  aria-label="Profile"
                >
                  <User size={18} />
                </button>
                <button
                  onClick={() => router.push('/settings')}
                  className="p-2 rounded-lg text-nova-text-secondary hover:text-nova-text hover:bg-nova-bg transition-colors"
                  aria-label="Settings"
                >
                  <Settings size={18} />
                </button>
                <button
                  onClick={logout}
                  className="text-sm font-medium text-rose-500 hover:text-rose-600 px-3 py-2 rounded-lg hover:bg-rose-50 dark:hover:bg-rose-900/20 transition-colors"
                >
                  <LogOut size={16} className="mr-1" /> Sign out
                </button>
              </div>
            ) : (
              <>
                <Link href="/login" className="text-sm font-medium text-nova-text-secondary hover:text-nova-text">
                  Sign in
                </Link>
                <Link href="/register" className="nova-btn-primary">
                  Get started
                </Link>
              </>
            )}
          </div>

          <button
            onClick={() => setMobileMenu(!mobileMenu)}
            className="md:hidden p-2 rounded-lg text-nova-text-secondary hover:text-nova-accent hover:bg-nova-bg transition-colors"
            aria-label="Open menu"
          >
            <Menu size={20} />
          </button>
        </div>
      </div>

      {mobileMenu && (
        <div className="md:hidden border-t border-nova-border bg-nova-surface backdrop-blur">
          <div className="max-w-7xl mx-auto px-4 py-4 space-y-3">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.name}
                  onClick={() => setMobileMenu(false)}
                  href={item.href}
                  className={`flex items-center gap-3 px-4 py-3 rounded-xl block ${
                    active
                      ? 'bg-nova-accent text-nova-accent border border-nova-accent'
                      : 'text-nova-text-secondary hover:text-nova-text hover:bg-nova-bg'
                  }`}
                >
                  <Icon size={18} /> {item.name}
                </Link>
              );
            })}
            {user ? (
              <div className="pt-4 border-t border-nova-border space-y-2">
                <button onClick={() => { setMobileMenu(false); router.push('/profile'); }} className="text-left flex items-center gap-3 px-4 py-2 rounded-lg text-sm text-nova-text-secondary hover:text-nova-text hover:bg-nova-bg transition-colors"><User size={16} /> Profile</button>
                <button onClick={() => { setMobileMenu(false); router.push('/settings'); }} className="text-left flex items-center gap-3 px-4 py-2 rounded-lg text-sm text-nova-text-secondary hover:text-nova-text hover:bg-nova-bg transition-colors"><Settings size={16} /> Settings</button>
                <button onClick={logout} className="text-left flex items-center gap-3 px-4 py-2 rounded-lg text-sm text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-900/20 transition-colors"><LogOut size={16} className="mr-1" /> Sign out</button>
              </div>
            ) : (
              <div className="pt-4 border-t border-nova-border space-y-2">
                <Link href="/login" className="block text-left px-4 py-2 rounded-lg text-sm text-nova-text-secondary hover:text-nova-text hover:bg-nova-bg transition-colors">Sign in</Link>
                <Link href="/register" className="block text-left px-4 py-2 rounded-lg text-sm font-medium bg-nova-accent text-white text-center hover:bg-nova-accent-hover transition-colors">Get started</Link>
              </div>
            )}
          </div>
        </div>
      )}
    </nav>
  );
}
