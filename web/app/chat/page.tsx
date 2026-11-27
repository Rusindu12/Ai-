'use client';

import { useEffect, useRef, useState } from 'react';
import { DashboardShell } from '@/components/layout/dashboard-shell';
import { useAuth } from '@/components/layout/auth-provider';
import { ai } from '@/lib/api';
import { Send, RefreshCw, ThumbsUp, ThumbsDown, Copy, MoreHorizontal } from 'lucide-react';

interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  model?: string;
  credits_charged?: number;
}

export default function ChatPage() {
  const { token } = useAuth();
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState<Message[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [conversationId, setConversationId] = useState<string | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const models = [
    { key: 'qwen2.5-7b', label: 'Qwen 2.5 7B (free)' },
    { key: 'llama3.2-3b', label: 'Llama 3.2 3B (free)' },
    { key: 'claude-3-haiku', label: 'Claude 3 Haiku (premium)' },
    { key: 'gpt-4o-mini', label: 'GPT-4o mini (premium)' },
  ];
  const [selectedModel, setSelectedModel] = useState(models[0]);

  useEffect(() => {
    const load = async () => {
      try {
        const tok = localStorage.getItem('nova_token');
        if (!tok) return;
        const convs: any = await ai.conversationList(tok);
        const list = convs?.conversations ?? convs ?? [];
        if (list.length) {
          setConversationId(list[0].id);
          const detail: any = await ai.conversationGet(tok, list[0].id);
          const msgs: Message[] = (detail?.messages ?? []).map((m: any) => ({
            id: m.id,
            role: m.role,
            content: m.content,
            model: m.model,
            credits_charged: m.credits_charged,
          }));
          setMessages(msgs);
        }
      } catch {}
    };
    load();
  }, []);

  const scrollToBottom = () => {
    window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim()) return;
    const userMsg: Message = { id: Date.now().toString(), role: 'user', content: input };
    setMessages((prev) => [...prev, userMsg]);
    setInput('');
    setLoading(true);
    scrollToBottom();

    try {
      const tok = localStorage.getItem('nova_token');
      if (!tok) throw new Error('Not authenticated');
      const res: any = await ai.chat(tok, {
        message: input,
        model_key: selectedModel.key,
        conversation_id: conversationId || undefined,
      });
      const assistant: Message = {
        id: (res.message_id || Date.now() + 1).toString(),
        role: 'assistant',
        content: res.text ?? res.response ?? res.content ?? '',
        model: res.model,
        credits_charged: res.credits_charged,
      };
      if (res.conversation_id) setConversationId(res.conversation_id);
      setMessages((prev) => [...prev, assistant]);
    } catch (err: any) {
      setError(err.message || 'AI request failed');
      setMessages((prev) => [...prev, { id: 'err', role: 'assistant', content: `Error: ${err.message}` }]);
    } finally {
      setLoading(false);
      scrollToBottom();
    }
  };

  return (
    <DashboardShell>
      <div className="flex flex-col h-[calc(100vh-160px)]">
        <div className="flex flex-col md:flex-row gap-6 mb-6">
          <div className="flex-1 min-w-[260px]">
            <h1 className="font-display text-2xl font-bold text-nova-text mb-1">AI Chat</h1>
            <p className="text-nova-text-secondary text-sm">Synced across Android and Web</p>
          </div>
          <div className="ml-auto flex items-end gap-3">
            <select
              value={selectedModel.key}
              onChange={(e) => setSelectedModel(models.find((m) => m.key === e.target.value)! || selectedModel)}
              className="nova-input w-auto max-w-xs text-sm"
            >
              {models.map((m) => (
                <option key={m.key} value={m.key}>{m.label}</option>
              ))}
            </select>
            <button className="nova-btn-primary px-4 py-2.5 text-sm">New chat</button>
          </div>
        </div>

        <div className="flex-1 overflow-hidden relative max-w-4xl mx-auto w-full">
          {error && (
            <div className="absolute top-4 left-1/2 -translate-x-1/2 z-20 rounded-lg bg-rose-500/90 px-4 py-2 text-white text-sm shadow-lg">
              {error}
            </div>
          )}
          <div className="flex h-full flex-col">
            <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-4 scrollbar-hide">
              {messages.map((m) => (
                <div key={m.id} className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}>
                  <div className={`chat-message ${m.role === 'user' ? 'chat-user' : 'chat-ai'}`}>
                    {m.content}
                    {m.role === 'assistant' && m.credits_charged !== undefined && (
                      <div className="text-[10px] text-nova-text-secondary mt-1">
                        {m.credits_charged} credits
                      </div>
                    )}
                  </div>
                </div>
              ))}
              {loading && (
                <div className="flex items-start gap-3">
                  <div className="chat-message chat-ai w-10 h-10 rounded-full animate-pulse" />
                </div>
              )}
            </div>
            <form onSubmit={handleSubmit} className="p-4 sm:p-6 border-t border-nova-border bg-nova-surface backdrop-blur">
              <div className="flex gap-3">
                <textarea
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  placeholder="Ask NOVA AI anything..."
                  className="flex-1 resize-none rounded-xl border border-nova-border bg-nova-surface px-4 py-3 text-sm text-nova-text focus:outline-none focus:ring-2 focus:ring-nova-accent placeholder:text-nova-text-secondary"
                  rows={1}
                  disabled={loading}
                />
                <button
                  type="submit"
                  disabled={loading || !input.trim()}
                  className="nova-btn-primary px-5 py-3 disabled:opacity-50"
                >
                  <Send size={20} />
                </button>
              </div>
            </form>
          </div>
        </div>
      </div>
    </DashboardShell>
  );
}
