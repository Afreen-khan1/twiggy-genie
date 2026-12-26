import React, { useEffect, useState } from 'react';
import { api } from '../lib/api';
import type { Profile, RestaurantSummary } from '../types';
import { Search, MapPin, SlidersHorizontal } from 'lucide-react';

interface Props {
  profile: Profile;
  onOpenRestaurant: (id: string) => void;
}

const CUISINES = ['', 'Biryani', 'Chinese', 'Desserts', 'Healthy', 'North Indian', 'Seafood', 'South Indian', 'Street Food'];

export function Discover({ profile, onOpenRestaurant }: Props) {
  const [list, setList] = useState<RestaurantSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [city, setCity] = useState(profile.city || 'Bengaluru');
  const [cuisine, setCuisine] = useState('');
  const [vegOnly, setVegOnly] = useState(profile.diet === 'veg' || profile.diet === 'jain');
  const [jainOnly, setJainOnly] = useState(profile.diet === 'jain');
  const [openNow, setOpenNow] = useState(false);

  async function load() {
    setLoading(true);
    setError('');
    try {
      const data = await api.searchRestaurants({
        city,
        cuisine: cuisine || undefined,
        veg_only: vegOnly,
        jain_only: jainOnly,
        open_now: openNow ? true : undefined,
      });
      setList(data);
    } catch (e: any) {
      setError(e.message || 'Failed to load restaurants');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { load(); }, [city, cuisine, vegOnly, jainOnly, openNow]);

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8">
      <div className="mb-6">
        <h1 className="font-display text-3xl font-bold text-forest">Discover restaurants</h1>
        <p className="text-sm text-warmGray">Filtered for your {profile.diet} profile and allergen exclusions.</p>
      </div>

      <div className="bg-white border border-beige rounded-2xl p-4 mb-6 grid sm:grid-cols-2 lg:grid-cols-5 gap-3">
        <div>
          <label className="block text-[11px] font-semibold text-warmGray mb-1">City</label>
          <select value={city} onChange={e => setCity(e.target.value)} className="w-full border border-beige rounded-xl px-3 py-2 text-sm bg-white">
            {['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'].map(c => <option key={c}>{c}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-[11px] font-semibold text-warmGray mb-1">Cuisine</label>
          <select value={cuisine} onChange={e => setCuisine(e.target.value)} className="w-full border border-beige rounded-xl px-3 py-2 text-sm bg-white">
            {CUISINES.map(c => <option key={c} value={c}>{c || 'All cuisines'}</option>)}
          </select>
        </div>
        <label className="flex items-center gap-2 text-sm font-medium pt-4">
          <input type="checkbox" checked={vegOnly} onChange={e => setVegOnly(e.target.checked)} className="accent-forest" /> Veg only
        </label>
        <label className="flex items-center gap-2 text-sm font-medium pt-4">
          <input type="checkbox" checked={jainOnly} onChange={e => setJainOnly(e.target.checked)} className="accent-forest" /> Jain friendly
        </label>
        <label className="flex items-center gap-2 text-sm font-medium pt-4">
          <input type="checkbox" checked={openNow} onChange={e => setOpenNow(e.target.checked)} className="accent-forest" /> Open now
        </label>
      </div>

      {error && <div className="bg-red-50 border border-red-200 text-red-700 text-sm rounded-xl p-3 mb-4">{error}</div>}

      {loading ? (
        <div className="text-center py-16 text-warmGray text-sm">Loading restaurants…</div>
      ) : list.length === 0 ? (
        <div className="bg-white border border-beige rounded-2xl p-12 text-center">
          <Search className="mx-auto text-warmGray mb-3" />
          <p className="font-semibold text-charcoal">No restaurants match those filters.</p>
          <p className="text-xs text-warmGray mt-1">Try clearing a filter or switching city.</p>
        </div>
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {list.map(r => (
            <button
              key={r.id}
              onClick={() => onOpenRestaurant(r.id)}
              className="text-left bg-white border border-beige rounded-2xl p-5 hover:shadow-md transition"
            >
              <div className="flex items-start justify-between mb-2">
                <div>
                  <div className="font-semibold text-charcoal">{r.name}</div>
                  <div className="text-xs text-warmGray flex items-center gap-1"><MapPin size={12} /> {r.city} · {r.cuisine}</div>
                </div>
                <span className={`text-[11px] font-semibold px-2 py-0.5 rounded-full ${r.is_open_now ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-700'}`}>
                  {r.is_open_now ? 'Open' : 'Closed'}
                </span>
              </div>
              <div className="flex items-center gap-3 text-xs text-warmGray mt-4">
                <span className="font-semibold text-forest">★ {r.rating}</span>
                <span>Price band {r.price_band}</span>
                <span className="ml-auto text-forest font-semibold">{r.safe_dish_count} safe dishes</span>
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
