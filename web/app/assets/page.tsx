'use client';

import { useEffect, useState } from 'react';
import { DashboardShell } from '@/components/layout/dashboard-shell';
import { useAuth } from '@/components/layout/auth-provider';
import { ai } from '@/lib/api';
import { Image, FileText, RefreshCw, Download, Play } from 'lucide-react';

export default function AssetsPage() {
  const [assets, setAssets] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true);
    try {
      const tok = localStorage.getItem('nova_token');
      if (!tok) return;
      const res: any = await ai.assets(tok);
      setAssets(res?.assets ?? res ?? []);
    } catch (err: any) {
      setError(err.message || 'Failed to load assets');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <DashboardShell>
      <div className="animate-fade-in">
        <div className="flex flex-col md:flex-row gap-6 mb-8 items-end">
          <div className="flex-1">
            <h1 className="font-display text-2xl font-bold text-nova-text mb-1">Generated assets</h1>
            <p className="text-nova-text-secondary text-sm">Your images, videos, documents, and audio files</p>
          </div>
          <div className="ml-auto flex gap-3">
            <button onClick={() => { load(); }} className="nova-btn-outline px-4 py-2 text-sm"><RefreshCw size={16} /> Refresh</button>
          </div>
        </div>

        {error && (
          <div className="rounded-lg bg-rose-50 border border-rose-200 p-4 text-rose-700 text-sm mb-6 dark:bg-rose-900/30 dark:border-rose-800/30 dark:text-rose-400">{error}</div>
        )}

        <div className="grid md:grid-cols-3 lg:grid-cols-4 gap-4">
          {assets.length ? (
            assets.map((a: any) => {
              const isImage = String(a.mime_type || '').startsWith('image/');
              const isVideo = String(a.mime_type || '').startsWith('video/');
              const isAudio = String(a.mime_type || '').startsWith('audio/');
              return (
                <div key={a.id} className="nova-card p-3">
                  <div className="relative group rounded-xl overflow-hidden mb-3 aspect-video bg-nova-bg">
                    {isImage ? (
                      <img src={a.download_url} alt={a.filename} className="w-full h-full object-cover" />
                    ) : (
                      <div className="flex h-full items-center justify-center bg-nova-bg">
                        {isVideo ? <Play size={32} className="text-white" /> : isAudio ? <FileText size={32} className="text-white" /> : <Image size={32} className="text-white" />}
                      </div>
                    )}
                    <a href={a.download_url} download className="absolute right-3 top-3 opacity-0 group-hover:opacity-100 transition-opacity p-2 bg-white/90 rounded-lg text-nova-accent hover:bg-nova-accent hover:text-white">
                      <Download size={16} />
                    </a>
                  </div>
                  <div className="flex justify-between items-start mb-1">
                    <div className="font-medium text-nova-text text-sm truncate max-w-[80%]">{a.filename}</div>
                    <span className="text-[10px] text-nova-text-secondary bg-nova-bg px-1.5 py-0.5 rounded">{a.mime_type?.split('/').pop()}</span>
                  </div>
                  <div className="text-xs text-nova-text-secondary">{new Date(a.created_at || a.uploaded_at || Date.now()).toLocaleDateString()}</div>
                </div>
              );
            })
          ) : (
            <div className="col-span-full flex flex-col items-center justify-center py-16 text-nova-text-secondary">
              <Image size={48} className="mx-auto mb-3 opacity-40" />
              <p className="text-sm">No assets yet. Generate your first image, video, or document.</p>
            </div>
          )}
        </div>
      </div>
    </DashboardShell>
  );
}
