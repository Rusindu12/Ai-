'use client';

import { usePathname } from 'next/navigation';
import { useState } from 'react';
import {
  LayoutDashboard,
  Bot,
  FileText,
  CreditCard,
  Settings,
  User,
  ShieldAlert,
  Menu,
  ChevronRight,
  Activity,
  TrendingUp,
} from 'lucide-react';
import Link from 'next/link';
import { useAuth } from './auth-provider';

const SIDEBAR_ITEMS = [
  { name: 'Dashboard', href: '/dashboard', icon: LayoutDashboard },
  { name: 'AI Chat', href: '/chat', icon: Bot },
  { name: 'Assets', href: '/assets', icon: FileText },
  { name: 'Billing', href: '/billing', icon: CreditCard },
  { name: 'Admin', href: '/admin', icon: ShieldAlert },
];

export function DashboardShell({ children }: { children: React.ReactNode }) {
  const [collapsed, setCollapsed] = useState(false);
  const pathname = usePathname();
  const { user } = useAuth();

  return (
    <div className="flex h-screen overflow-hidden">
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 bg-nova-surface border-r border-nova-border transform transition-transform duration-300 ${
          collapsed ? '-translate-x-full' : 'translate-x-0'
        }`}
      >
        <div className="flex items-center justify-between h-16 px-4 border-b border-nova-border">
          <div className="flex items-center gap-2">
            <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-nova-500 to-violet-500 flex items-center justify-center text-white font-bold">
              N
            </div>
            <span className={`font-bold text-lg ${collapsed ? 'hidden' : 'block'}`}>NOVA AI</span>
          </div>
          <button onClick={() => setCollapsed(!collapsed)} className="p-2 rounded-lg text-nova-text-secondary hover:text-nova-text">
            <ChevronRight size={20} />
          </button>
        </div>

        <nav className="px-3 py-4 space-y-1">
          {SIDEBAR_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.name}
                href={item.href}
                className={`flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-colors ${
                  active
                    ? 'bg-nova-accent text-nova-accent border border-nova-accent'
                    : collapsed
                      ? 'p-2 text-nova-text-secondary hover:bg-nova-bg'
                      : 'text-nova-text-secondary hover:text-nova-text hover:bg-nova-bg'
                }`}
              >
                <Icon size={18} />
                {!collapsed && item.name}
              </Link>
            );
          })}
        </nav>

        <div className="mt-auto px-4 pb-4 border-t border-nova-border">
          <div className="px-2 py-2 rounded-xl bg-nova-bg text-xs">
            <p className="font-semibold text-nova-text">{user?.email || 'User'}</p>
            <p className="text-nova-text-secondary">{user?.role || 'user'}</p>
          </div>
          <button
            onClick={() => {
              localStorage.removeItem('nova_token');
              localStorage.removeItem('nova_user');
              window.location.href = '/login';
            }}
            className="mt-3 w-full text-sm text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-900/20 px-3 py-2 rounded-lg transition-colors flex items-center gap-2"
          >
            <User size={16} className="mr-1" /> Sign out
          </button>
        </div>
      </aside>

      <div className="flex-1 overflow-y-auto bg-nova-bg">
        <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">{children}</main>
      </div>
    </div>
  );
}
