'use client';

import { useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { Mail, Lock, User, ArrowRight, ShieldCheck } from 'lucide-react';
import { useAuth } from '@/components/layout/auth-provider';
import { auth } from '@/lib/api';

export default function RegisterPage() {
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const router = useRouter();
  const { login } = useAuth();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const res: any = await auth.register({ full_name: fullName, email, password });
      const token = res.access_token || res.token;
      const user = res.user || { id: res.user_id, email, full_name: fullName, role: 'user' };
      if (!token) throw new Error('No token returned');
      login(token, user);
      router.push('/dashboard');
    } catch (err: any) {
      setError(err.message || 'Registration failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-nova-bg px-4">
      <div className="max-w-md w-full nova-card p-8 md:p-12 shadow-nova">
        <div className="text-center mb-8">
          <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-nova-500 to-violet-500 flex items-center justify-center text-white font-bold mx-auto mb-4 shadow-lg shadow-nova-accent">
            <ShieldCheck size={24} />
          </div>
          <h2 className="font-display text-2xl font-bold text-nova-text mb-2">Create account</h2>
          <p className="text-nova-text-secondary">Join NOVA AI and start building</p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-5">
          <div className="space-y-2">
            <label className="nova-label">Full name</label>
            <div className="relative">
              <User size={18} className="absolute left-3.5 top-3.5 text-nova-text-secondary" />
              <input
                type="text"
                className="nova-input pl-10"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Kasun Perera"
                required
              />
            </div>
          </div>

          <div className="space-y-2">
            <label className="nova-label">Email address</label>
            <div className="relative">
              <Mail size={18} className="absolute left-3.5 top-3.5 text-nova-text-secondary" />
              <input
                type="email"
                className="nova-input pl-10"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.lk"
                required
              />
            </div>
          </div>

          <div className="space-y-2">
            <label className="nova-label">Password</label>
            <div className="relative">
              <Lock size={18} className="absolute left-3.5 top-3.5 text-nova-text-secondary" />
              <input
                type="password"
                className="nova-input pl-10"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                required
              />
            </div>
            <p className="text-xs text-nova-text-secondary">Min 8 characters</p>
          </div>

          {error && (
            <div className="rounded-lg bg-rose-50 border border-rose-200 p-4 text-rose-700 text-sm dark:bg-rose-900/30 dark:border-rose-800/30 dark:text-rose-400">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="nova-btn-primary w-full py-3"
          >
            {loading ? 'Creating account...' : 'Create account'}
            <ArrowRight size={18} className="ml-2" />
          </button>
        </form>

        <p className="mt-8 text-center text-sm text-nova-text-secondary">
          Already have an account?{' '}
          <Link href="/login" className="font-medium text-nova-accent hover:text-nova-accent-hover">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
