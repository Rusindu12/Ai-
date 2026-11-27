'use client';

import { DashboardShell } from '@/components/layout/dashboard-shell';
import { useAuth } from '@/components/layout/auth-provider';
import { User, Mail, ShieldCheck, CreditCard } from 'lucide-react';

export default function ProfilePage() {
  const { user } = useAuth();
  return (
    <DashboardShell>
      <div className="animate-fade-in">
        <div className="mb-8">
          <h1 className="font-display text-2xl font-bold text-nova-text mb-1">Profile</h1>
          <p className="text-nova-text-secondary text-sm">Manage your account details</p>
        </div>
        <div className="grid md:grid-cols-4 gap-6">
          <div className="lg:col-span-3 nova-card p-6">
            <div className="flex items-center gap-4 mb-6">
              <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-nova-500 to-violet-500 flex items-center justify-center text-white font-bold text-xl shadow-lg shadow-nova-accent">
                {(user?.full_name || user?.email || 'U')[0].toUpperCase()}
              </div>
              <div>
                <h2 className="font-bold text-nova-text">{user?.full_name || 'User'}</h2>
                <p className="text-nova-text-secondary text-sm">{user?.email}</p>
              </div>
            </div>
            <div className="space-y-5">
              <div>
                <label className="nova-label">Full name</label>
                <p className="text-nova-text">{user?.full_name || '—'}</p>
              </div>
              <div>
                <label className="nova-label">Email</label>
                <p className="text-nova-text break-all">{user?.email}</p>
              </div>
              <div>
                <label className="nova-label">Role</label>
                <p className="text-nova-text"><span className="nova-badge nova-badge-info">{user?.role || 'user'}</span></p>
              </div>
              <div>
                <label className="nova-label">Account status</label>
                <p className="text-nova-text"><span className="nova-badge nova-badge-success">Active</span></p>
              </div>
            </div>
          </div>
          <div className="lg:col-span-1 space-y-6">
            <div className="nova-card p-5">
              <div className="flex items-center gap-3 mb-4"><CreditCard size={18} className="text-nova-accent" /><span className="font-semibold text-nova-text">Credits</span></div>
              <div className="text-3xl font-bold text-nova-text">{user?.credits ?? 0}</div>
            </div>
            <div className="nova-card p-5">
              <div className="flex items-center gap-3 mb-4"><ShieldCheck size={18} className="text-indigo-500" /><span className="font-semibold text-nova-text">Security</span></div>
              <p className="text-sm text-nova-text-secondary">Two-factor authentication available in settings.</p>
            </div>
          </div>
        </div>
      </div>
    </DashboardShell>
  );
}
