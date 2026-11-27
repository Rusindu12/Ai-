'use client';

import { useEffect, useState } from 'react';
import { DashboardShell } from '@/components/layout/dashboard-shell';
import { useAuth } from '@/components/layout/auth-provider';
import { admin } from '@/lib/api';
import { ShieldAlert, Users, TrendingUp, LayoutDashboard, CreditCard, Activity, FileText } from 'lucide-react';

export default function AdminPage() {
  const [dashboard, setDashboard] = useState<any>(null);
  const [users, setUsers] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true);
    try {
      const tok = localStorage.getItem('nova_token');
      if (!tok) return;
      const [dash, usrs] = await Promise.all([admin.dashboard(tok), admin.users(tok)]);
      setDashboard(dash);
      setUsers(usrs?.users ?? usrs ?? []);
    } catch (err: any) {
      setError(err.message || 'Admin load failed');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  if (loading) return <DashboardShell><div className="p-10 text-center">Loading admin...</div></DashboardShell>;

  return (
    <DashboardShell>
      <div className="animate-fade-in">
        <div className="flex flex-col md:flex-row gap-6 mb-8 items-end">
          <div className="flex-1">
            <h1 className="font-display text-2xl font-bold text-nova-text mb-1">Admin Dashboard</h1>
            <p className="text-nova-text-secondary text-sm">Platform overview, users, and financial controls</p>
          </div>
          <div className="ml-auto flex gap-3">
            <button onClick={() => { load(); }} className="nova-btn-outline px-4 py-2 text-sm"><Activity size={16} /> Refresh</button>
          </div>
        </div>

        {error && (
          <div className="rounded-lg bg-rose-50 border border-rose-200 p-4 text-rose-700 text-sm mb-6 dark:bg-rose-900/30 dark:border-rose-800/30 dark:text-rose-400">{error}</div>
        )}

        <div className="grid md:grid-cols-4 gap-5 mb-8">
          <div className="nova-card p-5">
            <div className="flex items-center justify-between mb-3">
              <div className="w-9 h-9 rounded-xl bg-nova-accent flex items-center justify-center text-nova-accent"><Users size={16} /></div>
              <div className="text-nova-text-secondary text-xs font-medium">Total users</div>
            </div>
            <div className="text-3xl font-bold text-nova-text">{dashboard?.total_users ?? users.length}</div>
          </div>
          <div className="nova-card p-5">
            <div className="flex items-center justify-between mb-3">
              <div className="w-9 h-9 rounded-xl bg-blue-50 flex items-center justify-center text-blue-600"><TrendingUp size={16} /></div>
              <div className="text-nova-text-secondary text-xs font-medium">Monthly revenue</div>
            </div>
            <div className="text-3xl font-bold text-nova-text">{dashboard?.monthly_revenue ?? 0} LKR</div>
          </div>
          <div className="nova-card p-5">
            <div className="flex items-center justify-between mb-3">
              <div className="w-9 h-9 rounded-xl bg-purple-50 flex items-center justify-center text-purple-600"><CreditCard size={16} /></div>
              <div className="text-nova-text-secondary text-xs font-medium">Net profit</div>
            </div>
            <div className="text-3xl font-bold text-nova-text">{dashboard?.net_profit ?? 0} LKR</div>
          </div>
          <div className="nova-card p-5">
            <div className="flex items-center justify-between mb-3">
              <div className="w-9 h-9 rounded-xl bg-rose-50 flex items-center justify-center text-rose-600"><FileText size={16} /></div>
              <div className="text-nova-text-secondary text-xs font-medium">Refunds</div>
            </div>
            <div className="text-3xl font-bold text-nova-text">{dashboard?.refund_totals ?? 0} LKR</div>
          </div>
        </div>

        <div className="grid lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2">
            <div className="nova-card p-6 mb-6">
              <h3 className="font-bold text-nova-text mb-4 flex items-center gap-2"><Users size={16} className="text-nova-accent" /> Users</h3>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-nova-border">
                      <th className="text-left pb-2 text-nova-text-secondary font-medium">User</th>
                      <th className="text-left pb-2 text-nova-text-secondary font-medium">Role</th>
                      <th className="text-left pb-2 text-nova-text-secondary font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {users.length ? (
                      users.map((u: any) => (
                        <tr key={u.id} className="border-b border-nova-border hover:bg-nova-bg transition-colors">
                          <td className="py-3 text-nova-text">{u.full_name || u.email}</td>
                          <td className="py-3"><span className="nova-badge nova-badge-info text-[10px]">{u.role || 'user'}</span></td>
                          <td className="py-3"><span className="nova-badge nova-badge-success text-[10px]">{u.is_active ? 'Active' : 'Suspended'}</span></td>
                        </tr>
                      ))
                    ) : (
                      <tr><td colSpan={3} className="py-6 text-center text-nova-text-secondary text-sm">No users</td></tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          <div className="space-y-6">
            <div className="nova-card p-6">
              <h3 className="font-bold text-nova-text mb-4">Quick actions</h3>
              <div className="space-y-3">
                <button className="nova-btn-outline w-full text-left p-3">View financial dashboard</button>
                <button className="nova-btn-outline w-full text-left p-3">Manage AI models</button>
                <button className="nova-btn-outline w-full text-left p-3">Reconcile payments</button>
                <button className="nova-btn-outline w-full text-left p-3">Export reports</button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </DashboardShell>
  );
}
