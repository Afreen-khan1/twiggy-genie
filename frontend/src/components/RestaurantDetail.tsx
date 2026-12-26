import React, { useEffect, useState } from 'react';
import { api } from '../lib/api';
import type { MenuDish, MenuResponse } from '../types';
import { ArrowLeft, Flame, Plus, ShieldCheck, Clock } from 'lucide-react';

interface Props {
  restaurantId: string;
  onBack: () => void;
  onCartUpdated: () => void;
}

export function RestaurantDetail({ restaurantId, onBack, onCartUpdated }: Props) {
  const [menu, setMenu] = useState<MenuResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [adding, setAdding] = useState<string | null>(null);
  const [notice, setNotice] = useState('');

  useEffect(() => {
    (async () => {
      setLoading(true);
      try {
        setMenu(await api.getMenu(restaurantId));
      } catch (e: any) {
        setError(e.message || 'Could not load menu');
      } finally {
        setLoading(false);
      }
    })();
  }, [restaurantId]);

  async function add(dish: MenuDish) {
    setAdding(dish.id);
    setNotice('');
    try {
      await api.addToCart(dish.id, 1);
      setNotice(`Added ${dish.name} to cart.`);
      onCartUpdated();
    } catch (e: any) {
      setNotice(e.message || 'Could not add item');
    } finally {
      setAdding(null);
    }
  }

  if (loading) return <div className="max-w-5xl mx-auto px-4 py-16 text-center text-warmGray">Loading menu…</div>;
  if (error || !menu) return (
    <div className="max-w-5xl mx-auto px-4 py-16 text-center">
      <p className="text-red-700 mb-4">{error || 'Menu unavailable'}</p>
      <button onClick={onBack} className="text-forest font-semibold underline">Go back</button>
    </div>
  );

  const r = menu.restaurant;

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 py-8">
      <button onClick={onBack} className="inline-flex items-center gap-1.5 text-sm text-warmGray hover:text-forest mb-4">
        <ArrowLeft size={16} /> Back
      </button>

      <div className="bg-forest text-ivory rounded-3xl p-6 sm:p-8 mb-8">
        <div className="flex flex-wrap items-center gap-2 text-xs mb-2">
          <span className={`px-2 py-0.5 rounded-full font-semibold ${r.is_open_now ? 'bg-citrus text-forest' : 'bg-red-400 text-white'}`}>
            {r.is_open_now ? 'Open now' : 'Closed'}
          </span>
          <span className="text-ivory/80">{r.city} · {r.cuisine}</span>
        </div>
        <h1 className="font-display text-3xl sm:text-4xl font-bold mb-2">{r.name}</h1>
        <div className="flex items-center gap-4 text-sm text-ivory/80">
          <span>★ {r.rating}</span>
          <span>Price band {r.price_band}</span>
        </div>
      </div>

      {notice && (
        <div className="mb-6 bg-citrus/30 border border-forest/20 text-forest text-sm rounded-xl px-4 py-3">
          {notice}
        </div>
      )}

      <div className="space-y-8">
        {menu.categories.map(cat => (
          <div key={cat.name}>
            <h2 className="font-display text-2xl font-bold text-forest mb-4">{cat.name}</h2>
            <div className="grid sm:grid-cols-2 gap-4">
              {cat.dishes.map(dish => (
                <div key={dish.id} className="bg-white border border-beige rounded-2xl p-4 flex flex-col justify-between">
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="font-semibold text-charcoal">{dish.name}</h3>
                      <span className="font-bold text-forest shrink-0">₹{dish.price}</span>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 mt-2 text-[11px]">
                      <span className={`px-2 py-0.5 rounded-full font-semibold ${
                        dish.veg_type === 'veg' ? 'bg-green-100 text-green-800' :
                        dish.veg_type === 'egg' ? 'bg-yellow-100 text-yellow-800' : 'bg-red-100 text-red-800'
                      }`}>
                        {dish.veg_type}
                      </span>
                      {dish.jain_friendly && (
                        <span className="px-2 py-0.5 rounded-full bg-citrus/40 text-forest font-semibold">Jain</span>
                      )}
                      <span className="flex items-center gap-0.5 text-warmGray">
                        <Flame size={12} className="text-accentOrange" /> Spice {dish.spice_level}/5
                      </span>
                      <span className="flex items-center gap-0.5 text-warmGray">
                        <Clock size={12} /> {dish.prep_minutes}m
                      </span>
                    </div>
                    <div className="mt-2 text-xs text-warmGray">
                      {dish.allergens.length > 0 ? (
                        <span>Allergens: {dish.allergens.join(', ')} ({dish.allergen_data_source})</span>
                      ) : (
                        <span className="inline-flex items-center gap-1"><ShieldCheck size={12} className="text-forest" /> No allergens declared</span>
                      )}
                    </div>
                  </div>
                  <div className="mt-4 flex items-center justify-between">
                    <span className="text-xs text-warmGray">★ {dish.rating}</span>
                    <button
                      onClick={() => add(dish)}
                      disabled={adding === dish.id || !dish.is_available}
                      className="inline-flex items-center gap-1.5 bg-forest text-ivory text-xs font-semibold px-3.5 py-2 rounded-full hover:bg-forestLight transition disabled:opacity-50"
                    >
                      <Plus size={14} /> {adding === dish.id ? 'Adding…' : 'Add'}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
