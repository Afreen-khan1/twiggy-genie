import React, { useEffect, useRef, useState } from 'react';
import { api } from '../lib/api';
import type { CartView, ChatMessage, ToolCallTrace } from '../types';
import { Send, Sparkles, ChevronDown, ChevronUp, Check, X, Loader2, ShieldCheck } from 'lucide-react';
import { CartPanel } from './CartPanel';

interface Props {
  cart: CartView | null;
  onCartUpdated: () => void;
  onOrderPlaced: () => void;
}

const SUGGESTIONS = [
  'Order something spicy veg under ₹300',
  'I want a light jain lunch',
  'No peanuts, veg, under ₹250 in Bengaluru',
  'Show my cart',
  'Track my order',
];

export function GenieChat({ cart, onCartUpdated, onOrderPlaced }: Props) {
  const [messages, setMessages] = useState<ChatMessage[]>([{
    id: 'welcome',
    role: 'assistant',
    content: 'Hi, I am Genie. Tell me what you crave — I respect your diet, allergens and budget on every step. I will always show a preview and ask before placing an order.',
  }]);
  const [input, setInput] = useState('');
  const [sessionId, setSessionId] = useState<string | null>(() => localStorage.getItem('twiggy_session_id'));
  const [busy, setBusy] = useState(false);
  const [openTraceId, setOpenTraceId] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, busy]);

  async function send(text?: string) {
    const msg = (text ?? input).trim();
    if (!msg || busy) return;
    setInput('');
    const userMsg: ChatMessage = { id: `u-${Date.now()}`, role: 'user', content: msg };
    setMessages(prev => [...prev, userMsg]);
    setBusy(true);
    try {
      const res = await api.chat(msg, sessionId);
      if (res.session_id) {
        setSessionId(res.session_id);
        localStorage.setItem('twiggy_session_id', res.session_id);
      }
      const assistantMsg: ChatMessage = {
        id: `a-${Date.now()}`,
        role: 'assistant',
        content: res.reply,
        tool_calls: res.tool_calls,
        pending_confirmation: res.pending_confirmation,
        provider: res.provider,
      };
      setMessages(prev => [...prev, assistantMsg]);
      if (res.tool_calls.some(t => ['add_to_cart', 'place_order', 'cancel_order'].includes(t.tool))) {
        onCartUpdated();
      }
      if (res.tool_calls.some(t => t.tool === 'place_order' && !(t.result as any)?.error)) {
        onOrderPlaced();
      }
    } catch (e: any) {
      setMessages(prev => [...prev, {
        id: `e-${Date.now()}`,
        role: 'assistant',
        content: `Error: ${e.message || 'Could not reach Genie.'}`,
      }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6">
      <div className="grid lg:grid-cols-[1fr_360px] gap-6">
        <div className="bg-white border border-beige rounded-3xl flex flex-col h-[calc(100vh-140px)] min-h-[540px] overflow-hidden">
          <div className="px-5 py-4 border-b border-beige flex items-center justify-between bg-ivory">
            <div className="flex items-center gap-2">
              <span className="w-8 h-8 rounded-full bg-forest text-citrus flex items-center justify-center">
                <Sparkles size={16} />
              </span>
              <div>
                <div className="font-display font-bold text-forest leading-tight">Genie</div>
                <div className="text-[11px] text-warmGray">MCP tools · safety checks in server code</div>
              </div>
            </div>
            <span className="text-[11px] bg-beige text-warmGray px-2.5 py-1 rounded-full flex items-center gap-1">
              <ShieldCheck size={12} className="text-forest" /> Confirmation required
            </span>
          </div>

          <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-4">
            {messages.map(m => (
              <div key={m.id} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                <div className={`max-w-[85%] ${m.role === 'user'
                  ? 'bg-forest text-ivory rounded-2xl rounded-br-sm px-4 py-2.5 text-sm'
                  : 'bg-beige/70 text-charcoal rounded-2xl rounded-bl-sm px-4 py-3 text-sm'}`}>
                  <div className="whitespace-pre-wrap leading-relaxed">{m.content}</div>

                  {m.role === 'assistant' && m.tool_calls && m.tool_calls.length > 0 && (
                    <div className="mt-3 border-t border-beige pt-2">
                      <button
                        onClick={() => setOpenTraceId(openTraceId === m.id ? null : m.id)}
                        className="flex items-center gap-1.5 text-xs font-semibold text-forest"
                      >
                        {openTraceId === m.id ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                        Tool call trace ({m.tool_calls.length})
                      </button>
                      {openTraceId === m.id && (
                        <div className="mt-2 space-y-2">
                          {m.tool_calls.map((tc, idx) => (
                            <TraceCard key={idx} trace={tc} />
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {m.role === 'assistant' && m.pending_confirmation && (
                    <div className="mt-3 bg-white border border-forest/20 rounded-xl p-3">
                      <div className="text-xs font-semibold text-forest mb-1">
                        Awaiting your explicit confirmation
                      </div>
                      <div className="text-xs text-warmGray mb-2">
                        Total ₹{m.pending_confirmation.total ?? cart?.total ?? '—'}
                        {m.pending_confirmation.requires_extra_confirm && ' · Above ₹2,000: extra confirmation required'}
                      </div>
                      <div className="flex gap-2">
                        <button
                          onClick={() => send('yes')}
                          disabled={busy}
                          className="inline-flex items-center gap-1 bg-forest text-ivory text-xs font-semibold px-3 py-1.5 rounded-full hover:bg-forestLight"
                        >
                          <Check size={13} /> Yes, place order
                        </button>
                        <button
                          onClick={() => send('no')}
                          disabled={busy}
                          className="inline-flex items-center gap-1 bg-beige text-charcoal text-xs font-semibold px-3 py-1.5 rounded-full hover:bg-beige/70"
                        >
                          <X size={13} /> Not now
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            ))}

            {busy && (
              <div className="flex justify-start">
                <div className="bg-beige/70 rounded-2xl px-4 py-2.5 text-sm text-warmGray flex items-center gap-2">
                  <Loader2 size={14} className="animate-spin" /> Genie is checking tools…
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          {messages.length <= 1 && (
            <div className="px-4 pb-3 flex flex-wrap gap-2">
              {SUGGESTIONS.map(s => (
                <button
                  key={s}
                  onClick={() => send(s)}
                  className="text-xs bg-beige text-charcoal px-3 py-1.5 rounded-full hover:bg-citrus/40 transition"
                >
                  {s}
                </button>
              ))}
            </div>
          )}

          <form
            onSubmit={e => { e.preventDefault(); send(); }}
            className="p-3 border-t border-beige flex gap-2 bg-ivory"
          >
            <input
              value={input}
              onChange={e => setInput(e.target.value)}
              placeholder="Ask Genie — e.g. spicy veg under ₹300, no peanuts…"
              className="flex-1 border border-beige rounded-full px-4 py-2.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-forest/30"
            />
            <button
              type="submit"
              disabled={busy || !input.trim()}
              className="bg-forest text-ivory px-4 py-2.5 rounded-full font-semibold text-sm hover:bg-forestLight disabled:opacity-50 flex items-center gap-1.5"
            >
              <Send size={15} /> Send
            </button>
          </form>
        </div>

        <aside className="space-y-4">
          <div className="text-xs font-semibold uppercase tracking-wide text-warmGray px-1">Live cart</div>
          <CartPanel cart={cart} onCartUpdated={onCartUpdated} />
        </aside>
      </div>
    </div>
  );
}

function TraceCard({ trace }: { trace: ToolCallTrace }) {
  const [open, setOpen] = useState(false);
  const hasError = trace.result && typeof trace.result === 'object' && 'error' in trace.result;
  return (
    <div className="bg-white border border-beige rounded-xl p-2.5 text-xs">
      <button onClick={() => setOpen(!open)} className="w-full flex items-center justify-between text-left">
        <span className="font-mono font-semibold text-forest">{trace.tool}</span>
        <span className={`px-1.5 py-0.5 rounded text-[10px] font-semibold ${hasError ? 'bg-red-100 text-red-700' : 'bg-green-100 text-green-800'}`}>
          {hasError ? 'error' : 'ok'}
        </span>
      </button>
      {open && (
        <div className="mt-2 space-y-1 text-[11px] text-warmGray font-mono overflow-x-auto">
          <div><span className="text-charcoal font-semibold">args:</span> {JSON.stringify(trace.args)}</div>
          <div><span className="text-charcoal font-semibold">result:</span> {JSON.stringify(trace.result).slice(0, 400)}</div>
        </div>
      )}
    </div>
  );
}
