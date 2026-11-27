'use client';

import { useEffect, useState } from 'react';
import { DashboardShell } from '@/components/layout/dashboard-shell';
import { useAuth } from '@/components/layout/auth-provider';
import { billing } from '@/lib/api';
import { CreditCard, RefreshCw, Banknote, History } from 'lucide-react';

export default function BillingPage() {
  const [catalog, setCatalog] = useState<any>(null);
  const [wallet, setWallet] = useState<any>(null);
  const [subscription, setSubscription] = useState<any>(null);
  const [payments, setPayments] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true);
    try {
      const tok = localStorage.getItem('nova_token');
      if (!tok) return;
      const [cat, wal, sub, pay] = await Promise.all([
        billing.catalog(),
        billing.wallet(tok),
        billing.subscription(tok),
        billing.payments(tok),
      ]);
      setCatalog(cat);
      setWallet(wal);
      setSubscription(sub);
      setPayments(pay?.payments ?? pay ?? []);
    } catch (err: any) {
      setError(err.message || 'Failed to load billing');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const packs = catalog?.credit_packages ?? [];
  const plans = catalog?.subscription_plans ?? [];

  const buyCredits = async (packId: string) => {
    try {
      const tok = localStorage.getItem('nova_token');
      const chk: any = await billing.checkout(tok, { purpose: 'credit_package', target_id: packId, provider: 'sandbox', currency: 'LKR' });
      const done: any = await billing.sandboxComplete(tok, { checkout_token: chk.checkout_token, outcome: 'succeeded', card_brand: 'Visa', tokenized_method_id: 'tok_visa_4242' });
      if (done.status === 'succeeded') {
        const wal: any = await billing.wallet(tok);
        setWallet(wal);
        alert('Credits purchased successfully!');
      }
    } catch (err: any) {
      setError(err.message || 'Purchase failed');
    }
  };

  const subscribe = async (planId: string) => {
    try {
      const tok = localStorage.getItem('nova_token');
      const chk: any = await billing.checkout(tok, { purpose: 'subscription', target_id: planId, provider: 'sandbox', currency: 'LKR' });
      const done: any = await billing.sandboxComplete(tok, { checkout_token: chk.checkout_token, outcome: 'succeeded', card_brand: 'Visa', tokenized_method_id: 'tok_visa_4242' });
      if (done.status === 'succeeded') {
        const sub: any = await billing.subscription(tok);
        setSubscription(sub);
        alert('Subscription activated!');
      }
    } catch (err: any) {
      setError(err.message || 'Subscription failed');
    }
  };

  if (loading) return <DashboardShell><div className="p-10 text-center">Loading...</div></DashboardShell>;

  return (
    <DashboardShell>
      <div className="animate-fade-in">
        <div className="flex flex-col md:flex-row gap-6 mb-8 items-end">
          <div className="flex-1">
            <h1 className="font-display text-2xl font-bold text-nova-text mb-1">Billing</h1>
            <p className="text-nova-text-secondary text-sm">Manage credits and subscriptions</p>
          </div>
          <div className="ml-auto flex gap-3">
            <button onClick={() => { load(); }} className="nova-btn-outline px-4 py-2 text-sm"><RefreshCw size={16} /> Refresh</button>
          </div>
        </div>

        {error && (
          <div className="rounded-lg bg-rose-50 border border-rose-200 p-4 text-rose-700 text-sm mb-6 dark:bg-rose-900/30 dark:border-rose-800/30 dark:text-rose-400">{error}</div>
        )}

        <div className="grid md:grid-cols-4 gap-5 mb-8">
          <div className="nova-card p-5">
            <div className="flex items-center justify-between mb-3">
              <div className="w-9 h-9 rounded-xl bg-blue-50 flex items-center justify-center text-blue-600"><CreditCard size={16} /></div>
              <div className="text-nova-text-secondary text-xs font-medium">Credit balance</div>
            </div>
            <div className="text-3xl font-bold text-nova-text">{wallet?.total_credits ?? wallet?.credits ?? 0}</div>
          </div>
          <div className="nova-card p-5">
            <div className="flex items-center justify-between mb-3">
              <div className="w-9 h-9 rounded-xl bg-indigo-50 flex items-center justify-center text-indigo-600"><Banknote size={16} /></div>
              <div className="text-nova-text-secondary text-xs font-medium">Subscription</div>
            </div>
            <div className="text-xl font-bold text-nova-text">{subscription?.plan_name ?? 'Free'}</div>
            <div className="text-xs text-nova-text-secondary">{subscription?.status ?? 'inactive'}</div>
          </div>
          <div className="nova-card p-5">
            <div className="flex items-center justify-between mb-3">
              <div className="w-9 h-9 rounded-xl bg-purple-50 flex items-center justify-center text-purple-600"><History size={16} /></div>
              <div className="text-nova-text-secondary text-xs font-medium">Payments</div>
            </div>
            <div className="text-xl font-bold text-nova-text">{payments.length}</div>
          </div>
        </div>

        <div className="grid lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 space-y-6">
            <div className="nova-card p-6">
              <h3 className="font-bold text-nova-text mb-4 flex items-center gap-2"><CreditCard size={16} className="text-nova-accent" /> Buy credits</h3>
              <div className="grid md:grid-cols-2 gap-4">
                {packs.map((pack: any) => (
                  <div key={pack.id} className="border rounded-2xl p-4 hover:border-nova-accent transition-colors cursor-pointer">
                    <div className="flex justify-between items-start mb-2">
                      <div className="font-bold text-nova-text">{pack.name}</div>
                      <span className="nova-badge nova-badge-info">{pack.price_lkr ?? pack.price} LKR</span>
                    </div>
                    <div className="text-nova-text-secondary text-sm mb-3">{pack.credits} credits</div>
                    <button onClick={() => buyCredits(pack.id)} className="w-full nova-btn-primary py-2 text-sm">Purchase</button>
                  </div>
                ))}
              </div>
            </div>

            <div className="nova-card p-6">
              <h3 className="font-bold text-nova-text mb-4 flex items-center gap-2"><Banknote size={16} className="text-indigo-600" /> Subscription plans</h3>
              <div className="space-y-4">
                {plans.map((plan: any) => (
                  <div key={plan.id} className="border rounded-2xl p-4 hover:border-nova-accent transition-colors cursor-pointer">
                    <div className="flex justify-between items-start mb-2">
                      <div className="font-bold text-nova-text">{plan.name}</div>
                      <span className="nova-badge nova-badge-success">{plan.billing_cycle}</span>
                    </div>
                    <div className="text-nova-text-secondary text-sm mb-3">{plan.credits_included} credits included</div>
                    <button onClick={() => subscribe(plan.id)} className="w-full nova-btn-primary py-2 text-sm">Subscribe</button>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="space-y-6">
            <div className="nova-card p-6">
              <h3 className="font-bold text-nova-text mb-4">Payment history</h3>
              <div className="space-y-3">
                {payments.length ? (
                  payments.map((p: any) => (
                    <div key={p.id} className="flex justify-between items-center p-3 rounded-xl bg-nova-bg">
                      <div>
                        <div className="text-sm font-medium text-nova-text">{p.purpose ?? 'Payment'}</div>
                        <div className="text-xs text-nova-text-secondary">{p.provider_reference ?? p.id}</div>
                      </div>
                      <div className="text-right">
                        <div className="text-sm font-bold text-nova-text">{p.amount ?? 0} {p.currency ?? 'LKR'}</div>
                        <span className="nova-badge nova-badge-success text-[10px]">{p.status ?? 'success'}</span>
                      </div>
                    </div>
                  ))
                ) : (
                  <div className="text-center py-6 text-nova-text-secondary text-sm">No payments yet.</div>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </DashboardShell>
  );
}
