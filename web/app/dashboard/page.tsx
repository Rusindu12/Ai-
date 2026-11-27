'use client';

import { useEffect, useState } from 'react';
import { DashboardShell } from '@/components/layout/dashboard-shell';
import { useAuth } from '@/components/layout/auth-provider';
import { billing } from '@/lib/api';
import { TrendingUp, Activity, CreditCard, Users, Zap } from 'lucide-react';

export default function DashboardPage() {
  const { user } = useAuth();
  const [credits, setCredits] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const load = async () => {
      try {
        const tok = localStorage.getItem('nova_token');
        if (!tok) return;
        const wallet: any = await billing.wallet(tok);
        setCredits(wallet?.total_credits ?? wallet?.credits ?? 0);
      } catch (err: any) {
        setError(err.message || 'Failed to load wallet');
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  const stats = [
    { label: 'Credits', value: credits, icon: CreditCard, color: 'text-nova-accent' },
    { label: 'Role', value: (user?.role || 'user').charAt(0).toUpperCase() + (user?.role || 'user').slice(1), icon: Users, color: 'text-indigo-500' },
    { label: 'AI Requests', value: '0', icon: Activity, color: 'text-violet-500' },
    { label: 'Pending', value: 0, icon: Zap, color: 'text-amber-500' },
  ];

  return (
    <DashboardShell>
      <div className="animate-fade-in">
        <div className="flex flex-col md:flex-row gap-6 mb-8 items-end">
          <div className="flex-1">
            <h1 className="font-display text-2xl font-bold text-nova-text mb-1">Dashboard</h1>
            <p className="text-nova-text-secondary text-sm">Welcome back, {user?.full_name || user?.email || 'there'}</p>
          </div>
          <div className="ml-auto flex gap-3">
            <button className="nova-btn-outline">View all activity</button>
          </div>
        </div>

        <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-5 mb-8">
          {stats.map((s) => {
            const Icon = s.icon;
            return (
              <div key={s.label} className="nova-card p-5">
                <div className="flex items-center justify-between mb-3">
                  <div className={`w-9 h-9 rounded-xl flex items-center justify-center ${s.color} bg-${s.color === 'text-nova-accent' ? 'nova-accent' : 'indigo-500/10'}`}>
                    <Icon size={16} />
                  </div>
                  <div className="text-nova-text-secondary text-xs font-medium">{s.label}</div>
                </div>
                <div className="text-2xl font-bold text-nova-text">{s.value}</div>
              </div>
            );
          })}
        </div>

        <div className="nova-card p-6">
          <h3 className="font-bold text-nova-text mb-4 flex items-center gap-2">
            <TrendingUp size={16} className="text-nova-accent" /> Quick actions
          </h3>
          <div className="grid md:grid-cols-4 gap-4">
            <button className="nova-btn-outline text-left p-4">New chat</button>
            <button className="nova-btn-outline text-left p-4">Generate image</button>
            <button className="nova-btn-outline text-left p-4">Buy credits</button>
            <button className="nova-btn-outline text-left p-4">View subscription</button>
          </div>
        </div>

        {error && (
          <div className="mt-4 rounded-lg bg-rose-50 border border-rose-200 p-4 text-rose-700 text-sm dark:bg-rose-900/30 dark:border-rose-800/30 dark:text-rose-400">
            {error}
          </div>
        )}
      </div>
    </DashboardShell>
  );
}
