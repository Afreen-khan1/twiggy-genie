import React from 'react';
import { Sparkles, ShieldCheck, Clock, Utensils, ArrowRight, CheckCircle2 } from 'lucide-react';

interface Props {
  onStart: () => void;
  onLogin: () => void;
}

const FEATURED = [
  { name: 'Chaat Hub 1', city: 'Bengaluru', cuisine: 'South Indian', rating: 4.7, img: 'https://images.unsplash.com/photo-1630383249896-424e482df921?auto=format&fit=crop&w=600&q=80' },
  { name: 'Royal Corner 4', city: 'Hyderabad', cuisine: 'Biryani', rating: 4.1, img: 'https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?auto=format&fit=crop&w=600&q=80' },
  { name: 'Tadka Junction 5', city: 'Pune', cuisine: 'Street Food', rating: 4.5, img: 'https://images.unsplash.com/photo-1601050690597-df0568f70950?auto=format&fit=crop&w=600&q=80' },
];

export function Landing({ onStart, onLogin }: Props) {
  return (
    <div className="min-h-screen bg-ivory text-charcoal">
      <section className="max-w-7xl mx-auto px-4 sm:px-6 pt-12 pb-20 grid lg:grid-cols-2 gap-12 items-center">
        <div>
          <div className="inline-flex items-center gap-2 bg-citrus/30 text-forest text-xs font-semibold px-3 py-1.5 rounded-full mb-6">
            <Sparkles size={14} /> AI-Native Food Ordering · MCP Powered
          </div>
          <h1 className="font-display text-4xl sm:text-6xl font-bold text-forest leading-[1.08] mb-6">
            Your cravings.<br />
            Your rules.<br />
            <span className="text-forestLight italic">Your Genie.</span>
          </h1>
          <p className="text-lg text-charcoal/75 max-w-xl mb-8 leading-relaxed">
            Describe what you want in plain language — dietary rules, allergies, budget, spice level, delivery time — and Genie finds safe dishes, builds your cart, and asks before placing the order.
          </p>
          <div className="flex flex-wrap gap-3 mb-10">
            <button onClick={onStart} className="inline-flex items-center gap-2 bg-forest text-ivory px-6 py-3.5 rounded-full font-semibold hover:bg-forestLight transition shadow-sm">
              Order with Genie <ArrowRight size={18} />
            </button>
            <button onClick={onLogin} className="inline-flex items-center gap-2 border border-forest/30 text-forest px-6 py-3.5 rounded-full font-semibold hover:bg-beige transition">
              Sign in
            </button>
          </div>

          <div className="grid sm:grid-cols-3 gap-4">
            {[
              { icon: <ShieldCheck className="text-forest" size={20} />, title: 'Allergen & Diet Locked', desc: 'Server-enforced checks on every dish.' },
              { icon: <Clock className="text-forest" size={20} />, title: 'Prep + Distance ETA', desc: 'Transparent delivery time estimates.' },
              { icon: <Utensils className="text-forest" size={20} />, title: '120 Restaurants · 6 Cities', desc: '3,000 curated dishes across India.' },
            ].map((f, i) => (
              <div key={i} className="bg-white/70 border border-beige rounded-2xl p-4">
                <div className="mb-2">{f.icon}</div>
                <div className="font-semibold text-sm mb-1">{f.title}</div>
                <div className="text-xs text-warmGray">{f.desc}</div>
              </div>
            ))}
          </div>
        </div>

        <div className="relative">
          <div className="rounded-3xl overflow-hidden shadow-xl border border-beige bg-beige aspect-[4/3]">
            <img
              src="https://images.unsplash.com/photo-1504674900247-0877df9cc836?auto=format&fit=crop&w=1000&q=80"
              alt="Indian food spread"
              className="w-full h-full object-cover"
            />
          </div>
          <div className="absolute -bottom-6 -left-4 sm:left-6 bg-white rounded-2xl shadow-lg border border-beige p-4 max-w-xs">
            <div className="flex items-center gap-2 text-xs font-semibold text-forest mb-1">
              <Sparkles size={14} /> Genie preview
            </div>
            <p className="text-xs text-charcoal/80 leading-relaxed">
              “Spicy veg under ₹300, no peanuts, within 30 min” → safe dishes found, cart preview shown, waiting for your <span className="font-semibold">yes</span>.
            </p>
          </div>
        </div>
      </section>

      <section className="bg-forest text-ivory py-16">
        <div className="max-w-7xl mx-auto px-4 sm:px-6">
          <h2 className="font-display text-3xl font-bold mb-8 text-center">How Genie works</h2>
          <div className="grid md:grid-cols-3 gap-6">
            {[
              { step: '01', title: 'Tell Genie what you crave', desc: 'Natural language with diet, allergens, budget, spice and time constraints.' },
              { step: '02', title: 'Genie checks every rule', desc: 'Diet, Jain compatibility, allergen exclusions, budget, and restaurant open status run in code.' },
              { step: '03', title: 'Preview, confirm, track', desc: 'You always see the cart and total before placing. Confirmation IDs expire and cannot be replayed.' },
            ].map(s => (
              <div key={s.step} className="bg-forestLight/60 rounded-2xl p-6 border border-ivory/10">
                <div className="text-citrus font-display text-2xl font-bold mb-3">{s.step}</div>
                <h3 className="font-semibold text-lg mb-2">{s.title}</h3>
                <p className="text-sm text-ivory/75 leading-relaxed">{s.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="max-w-7xl mx-auto px-4 sm:px-6 py-16">
        <div className="flex items-end justify-between mb-8">
          <div>
            <h2 className="font-display text-3xl font-bold text-forest">Featured restaurants</h2>
            <p className="text-sm text-warmGray mt-1">A taste of the 120 kitchens in Twiggy.</p>
          </div>
        </div>
        <div className="grid sm:grid-cols-3 gap-6">
          {FEATURED.map(r => (
            <div key={r.name} className="bg-white rounded-2xl overflow-hidden border border-beige shadow-sm">
              <img src={r.img} alt={r.name} className="w-full h-44 object-cover" />
              <div className="p-4">
                <div className="flex items-center justify-between mb-1">
                  <h3 className="font-semibold text-charcoal">{r.name}</h3>
                  <span className="text-xs font-bold bg-citrus/40 text-forest px-2 py-0.5 rounded">★ {r.rating}</span>
                </div>
                <p className="text-xs text-warmGray">{r.cuisine} · {r.city}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="max-w-7xl mx-auto px-4 sm:px-6 pb-20">
        <div className="bg-beige rounded-3xl p-8 sm:p-12 flex flex-col md:flex-row items-center justify-between gap-8">
          <div>
            <h2 className="font-display text-3xl font-bold text-forest mb-2">Built for safe, AI-native ordering</h2>
            <ul className="space-y-2 text-sm text-charcoal/80">
              <li className="flex items-center gap-2"><CheckCircle2 size={16} className="text-forest" /> Diet & Jain rules enforced in backend code, never in prompts</li>
              <li className="flex items-center gap-2"><CheckCircle2 size={16} className="text-forest" /> Allergen exclusions checked before cart and before placement</li>
              <li className="flex items-center gap-2"><CheckCircle2 size={16} className="text-forest" /> ₹2,000+ orders require extra explicit confirmation</li>
              <li className="flex items-center gap-2"><CheckCircle2 size={16} className="text-forest" /> Restaurant descriptions treated as untrusted data</li>
            </ul>
          </div>
          <button onClick={onStart} className="shrink-0 bg-forest text-ivory px-8 py-4 rounded-full font-semibold hover:bg-forestLight transition">
            Start ordering
          </button>
        </div>
      </section>

      <footer className="border-t border-beige py-8 text-center text-xs text-warmGray">
        TWIGGY GENIE · AI Engineer Build · Your cravings. Your rules. Your Genie.
      </footer>
    </div>
  );
}
