'use client';

import { useState } from 'react';
import { DashboardShell } from '@/components/layout/dashboard-shell';
import { useAuth } from '@/components/layout/auth-provider';
import { useTheme } from '@/components/layout/theme-provider';
import { Sun, Moon, Monitor, Smartphone, Bell, Lock, Palette } from 'lucide-react';

export default function SettingsPage() {
  const { theme, setTheme, resolved } = useTheme();
  const { user } = useAuth();
  const [mfa, setMfa] = useState(false);

  return (
    <DashboardShell>
      <div className="animate-fade-in">
        <div className="mb-8">
          <h1 className="font-display text-2xl font-bold text-nova-text mb-1">Settings</h1>
          <p className="text-nova-text-secondary text-sm">Preferences, theme, and security</p>
        </div>
        <div className="grid lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 space-y-6">
            <div className="nova-card p-6">
              <h3 className="font-bold text-nova-text mb-4 flex items-center gap-2"><Palette size={16} className="text-nova-accent" /> Appearance</h3>
              <div className="space-y-3">
                <label className="flex items-center justify-between p-3 rounded-lg border border-nova-border bg-nova-surface cursor-pointer hover:bg-nova-bg transition-colors">
                  <span>
                    <div className="font-medium text-nova-text">Theme</div>
                    <div className="text-xs text-nova-text-secondary">{resolved} theme</div>
                  </span>
                  <div className="flex gap-2">
                    <button onClick={() => setTheme('light')} className={`w-8 h-4 rounded-full p-0.5 border ${theme === 'light' ? 'border-nova-accent' : 'border-transparent'} bg-white shadow-sm`} />
                    <button onClick={() => setTheme('dark')} className={`w-8 h-4 rounded-full p-0.5 border ${theme === 'dark' ? 'border-nova-accent' : 'border-transparent'} bg-nova-900 shadow-sm`} />
                    <button onClick={() => setTheme('system')} className={`w-8 h-4 rounded-full p-0.5 border ${theme === 'system' ? 'border-nova-accent' : 'border-transparent'} bg-gradient-to-br from-nova-500 to-violet-500 shadow-sm`} />
                  </div>
                </label>
                <button onClick={() => {}} className="w-full py-2 rounded-lg border border-nova-border bg-nova-surface text-nova-text text-sm hover:bg-nova-bg transition-colors">
                  Toggle theme
                </button>
              </div>
            </div>

            <div className="nova-card p-6">
              <h3 className="font-bold text-nova-text mb-4 flex items-center gap-2"><Lock size={16} className="text-indigo-500" /> Security</h3>
              <div className="space-y-3">
                <label className="flex items-center justify-between p-3 rounded-lg border border-nova-border bg-nova-surface cursor-pointer hover:bg-nova-bg transition-colors">
                  <span className="flex items-center gap-3">
                    <div className="font-medium text-nova-text">Two-factor authentication</div>
                    <div className="text-xs text-nova-text-secondary">MFA for account security</div>
                  </span>
                  <button onClick={() => setMfa(!mfa)} className="w-11 h-6 rounded-full bg-nova-accent relative transition-colors">
                    <span className={`absolute top-1 ${mfa ? 'left-7' : 'left-1'} w-4 h-4 bg-white rounded-full shadow`}></span>
                  </button>
                </label>
              </div>
            </div>

            <div className="nova-card p-6">
              <h3 className="font-bold text-nova-text mb-4 flex items-center gap-2"><Monitor size={16} className="text-violet-500" /> Device sync</h3>
              <p className="text-nova-text-secondary text-sm mb-4">Your account syncs chat history, credits, and subscriptions across Android and Web.</p>
              <div className="space-y-3">
                <div className="flex items-center justify-between p-3 rounded-lg border border-nova-border bg-nova-surface">
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 rounded-lg bg-nova-accent flex items-center justify-center text-nova-accent"><Smartphone size={14} /></div>
                    <div>
                      <div className="font-medium text-nova-text">Android App</div>
                      <div className="text-xs text-nova-text-secondary">NOVA AI mobile</div>
                    </div>
                  </div>
                  <span className="nova-badge nova-badge-success text-[10px]">Synced</span>
                </div>
                <div className="flex items-center justify-between p-3 rounded-lg border border-nova-border bg-nova-surface">
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 rounded-lg bg-nova-accent flex items-center justify-center text-nova-accent"><Monitor size={14} /></div>
                    <div>
                      <div className="font-medium text-nova-text">Web App</div>
                      <div className="text-xs text-nova-text-secondary">NOVA AI web</div>
                    </div>
                  </div>
                  <span className="nova-badge nova-badge-success text-[10px]">Synced</span>
                </div>
              </div>
            </div>
          </div>

          <div className="space-y-6">
            <div className="nova-card p-6">
              <h3 className="font-bold text-nova-text mb-4 flex items-center gap-2"><Bell size={16} className="text-amber-500" /> Notifications</h3>
              <div className="space-y-3">
                <label className="flex items-center justify-between p-3 rounded-lg border border-nova-border bg-nova-surface cursor-pointer hover:bg-nova-bg transition-colors">
                  <span className="font-medium text-nova-text">Push notifications</span>
                  <button className="w-11 h-6 rounded-full bg-nova-accent relative transition-colors">
                    <span className="absolute top-1 left-7 w-4 h-4 bg-white rounded-full shadow"></span>
                  </button>
                </label>
                <label className="flex items-center justify-between p-3 rounded-lg border border-nova-border bg-nova-surface cursor-pointer hover:bg-nova-bg transition-colors">
                  <span className="font-medium text-nova-text">Email notifications</span>
                  <button className="w-11 h-6 rounded-full bg-nova-accent relative transition-colors">
                    <span className="absolute top-1 left-7 w-4 h-4 bg-white rounded-full shadow"></span>
                  </button>
                </label>
              </div>
            </div>
          </div>
        </div>
      </div>
    </DashboardShell>
  );
}
