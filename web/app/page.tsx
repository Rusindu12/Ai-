import Link from 'next/link';
import {
  Bot,
  Image,
  Video,
  Mic,
  FileText,
  Search,
  Code,
  Brain,
  CreditCard,
  Zap,
  ShieldCheck,
} from 'lucide-react';

const FEATURES = [
  { name: 'AI Chat Assistant', icon: Bot, desc: 'Conversational AI with synced history across Android and Web.' },
  { name: 'AI Image Generation', icon: Image, desc: 'Create stunning images from text prompts.' },
  { name: 'AI Video Generation', icon: Video, desc: 'Generate short video clips from your ideas.' },
  { name: 'AI Voice Assistant', icon: Mic, desc: 'Speak with NOVA AI using natural voice.' },
  { name: 'PDF AI Assistant', icon: FileText, desc: 'Ask questions about your PDF documents.' },
  { name: 'AI Web Search', icon: Search, desc: 'Research the web with AI-curated sources.' },
  { name: 'AI Coding Assistant', icon: Code, desc: 'Write, debug, and optimize code.' },
  { name: 'Smart AI Research', icon: Brain, desc: 'Deep research with cited sources and reports.' },
];

export default function HomePage() {
  return (
    <div className="min-h-screen flex flex-col">
      <section className="relative overflow-hidden py-20 lg:py-32">
        <div className="absolute inset-0 bg-[linear-gradient(135deg,#0b0f22_0%,#1e1b4b_100%)] opacity-60 dark:opacity-80" />
        <div className="absolute inset-0 bg-[url('https://www.transparenttextures.com/patterns/stardust.png')] opacity-10" />
        <div className="relative z-10 max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 text-center">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full border border-nova-accent bg-nova-accent text-nova-accent text-xs font-semibold mb-6">
            <span className="relative flex h-1.5 w-1.5 rounded-full bg-nova-accent animate-pulse" />
            NOVA AI v1.0 — Production Ready
          </div>
          <h1 className="font-display text-5xl md:text-7xl font-bold text-white tracking-tight mb-6">
            One platform. <br />
            <span className="bg-gradient-to-r from-nova-400 via-indigo-400 to-violet-400 bg-clip-text text-transparent">
              Every AI capability.
            </span>
          </h1>
          <p className="text-lg md:text-xl text-slate-300 max-w-2xl mx-auto mb-10 leading-relaxed">
            Unified AI chat, image, video, voice, PDF, web search, coding, translation, and research — with credits,
            subscriptions, secure payments, and a centralized financial dashboard. Same account on Android and Web.
          </p>
          <div className="flex flex-col sm:flex-row gap-4 justify-center items-center">
            <Link href="/register" className="nova-btn-primary px-8 py-3 text-base shadow-lg shadow-nova-accent hover:shadow-nova-accent">
              Start building
            </Link>
            <Link href="/login" className="nova-btn-outline px-8 py-3 text-base">
              Sign in
            </Link>
          </div>
          <div className="mt-10 flex items-center justify-center gap-6 text-xs text-slate-500 md:text-sm">
            <div className="flex items-center gap-2"><ShieldCheck size={14} className="text-nova-accent" /> End-to-end encrypted</div>
            <div className="flex items-center gap-2"><Zap size={14} className="text-nova-accent" /> Atomic ledger</div>
            <div className="flex items-center gap-2"><CreditCard size={14} className="text-nova-accent" /> Sandbox payments</div>
          </div>
        </div>
      </section>

      <section className="py-20 border-y border-nova-border bg-white/30 dark:bg-transparent">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center mb-14">
            <h2 className="text-3xl font-display font-bold text-nova-text mb-3">All 16 AI services, real backends</h2>
            <p className="text-nova-text-secondary max-w-2xl mx-auto">Free open-source defaults with premium commercial model upgrades.</p>
          </div>
          <div className="grid md:grid-cols-3 gap-6">
            {FEATURES.map((f) => {
              const Icon = f.icon;
              return (
                <div key={f.name} className="nova-card p-6 hover:shadow-nova transition-all">
                  <div className="w-10 h-10 rounded-xl bg-nova-bg flex items-center justify-center text-nova-accent mb-4">
                    <Icon size={20} />
                  </div>
                  <h3 className="font-bold text-nova-text mb-2">{f.name}</h3>
                  <p className="text-sm text-nova-text-secondary leading-relaxed">{f.desc}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      <section className="py-20">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="nova-gradient rounded-3xl p-8 md:p-12 text-white relative overflow-hidden">
            <div className="relative z-10">
              <h2 className="text-3xl font-display font-bold mb-3">Same account. Android + Web.</h2>
              <p className="text-nova-100 mb-8">Install the NOVA AI Android app and pick up your chats, credits, and subscriptions exactly where you left off on the web.</p>
              <div className="flex flex-col sm:flex-row gap-4 justify-center">
                <a href="/api/downloads/apk" className="nova-btn-outline px-8 py-3 text-base border-white/30 hover:bg-white/20">
                  Download APK
                </a>
                <Link href="/register" className="nova-btn-primary px-8 py-3 text-base shadow-lg">
                  Create account
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
