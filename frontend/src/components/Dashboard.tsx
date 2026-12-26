import React from 'react';
import { Sparkles, ArrowRight, ShieldCheck, Clock, MapPin, Utensils } from 'lucide-react';
import type { Profile, RestaurantSummary } from '../types';

interface Props {
  profile: Profile;
  restaurants: RestaurantSummary[];
  onNavigate: (view: string, extra?: any) => void;
}

export function Dashboard({ profile, restaurants, onNavigate }: Props) {
  const top = restaurants.slice(0, 6);
  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-10">
      <div className="bg-forest text-ivory rounded-3xl p-6 sm:p-8 flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
        <div>
          <div className="text-citrus text-xs font-semibold tracking-wide uppercase mb-1">Your Genie is ready</div>
          <h1 className="font-display text-3xl sm:text-4xl font-bold mb-2">
            Hello, {profile.email.split('@')[0]}
          </h1>
          <p className="text-sm text-ivory/75 max-w-xl">
            Profile active: <strong className="text-ivory capitalize">{profile.diet}</strong> · {profile.city} · Budget ₹{profile.budget}
            {profile.allergens.length > 0 ? ` · Excluding: ${profile.allergens.join(', ')}` : ' · No allergens set'}
          </p>
        </div>
        <button
          onClick={() => onNavigate('genie')}
          className="shrink-0 bg-citrus text-forest font-bold px-6 py-3.5 rounded-full flex items-center gap-2 hover:bg-citrus/90 transition"
        >
          <Sparkles size={18} /> Talk to Genie
        </button>
      </div>

      <div className="grid sm:grid-cols-3 gap-4">
        {[
          { icon: <ShieldCheck className="text-forest" size={20} />, label: 'Diet', value: profile.diet.toUpperCase() },
          { icon: <MapPin className="text-forest" size={20} />, label: 'City', value: profile.city },
          { icon: <Clock className="text-forest" size={20} />, label: 'Budget / order', value: `₹${profile.budget}` },
        ].map((s, i) => (
          <div key={i} className="bg-white border border-beige rounded-2xl p-5 flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-beige flex items-center justify-center">{s.icon}</div>
            <div>
              <div className="text-xs text-warmGray">{s.label}</div>
              <div className="font-semibold text-charcoal">{s.value}</div>
            </div>
          </div>
        ))}
      </div>

      <div>
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="font-display text-2xl font-bold text-forest">Safe picks for you in {profile.city}</h2>
            <p className="text-xs text-warmGray">Only kitchens with at least one dish compatible with your profile.</p>
          </div>
          <button onClick={() => onNavigate('discover')} className="text-sm font-semibold text-forest hover:underline flex items-center gap-1">
            Explore all <ArrowRight size={14} />
          </button>
        </div>
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {top.map(r => (
            <button
              key={r.id}
              onClick={() => onNavigate('restaurant', r.id)}
              className="text-left bg-white border border-beige rounded-2xl p-5 hover:shadow-md transition"
            >
              <div className="flex items-start justify-between mb-2">
                <div>
                  <div className="font-semibold text-charcoal">{r.name}</div>
                  <div className="text-xs text-warmGray">{r.cuisine} · {r.city}</div>
                </div>
                <span className={`text-[11px] font-semibold px-2 py-0.5 rounded-full ${r.is_open_now ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-700'}`}>
                  {r.is_open_now ? 'Open' : 'Closed'}
                </span>
              </div>
              <div className="flex items-center gap-3 text-xs text-warmGray mt-3">
                <span className="font-semibold text-forest">★ {r.rating}</span>
                <span>₹{['', '₹', '₹₹', '₹₹₹'][r.price_band] || '₹₹'}</span>
                <span className="ml-auto flex items-center gap-1 text-forest font-medium">
                  <Utensils size={13} /> {r.safe_dish_count} safe dishes
                </span>
              </div>
            </button>
          ))}
        </div>
      </div>

      <div className="grid md:grid-cols-2 gap-6">
        <button
          onClick={() => onNavigate('orders')}
          className="text-left bg-beige rounded-2xl p-6 hover:bg-beige/80 transition"
        >
          <h3 className="font-display text-xl font-bold text-forest mb-1">Track recent orders</h3>
          <p className="text-sm text-charcoal/70">See order status timeline and cancel eligible orders.</p>
        </button>
        <button
          onClick={() => onNavigate('profile')}
          className="text-left bg-white border border-beige rounded-2xl p-6 hover:shadow-sm transition"
        >
          <h3 className="font-display text-xl font-bold text-forest mb-1">Update diet & allergens</h3>
          <p className="text-sm text-charcoal/70">Genie enforces your profile on every search and cart action.</p>
        </button>
      </div>
    </div>
  );
}
