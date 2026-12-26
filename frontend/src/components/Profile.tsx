import React, { useState } from 'react';
import { api } from '../lib/api';
import type { Diet, Profile as ProfileType } from '../types';
import { Save, CheckCircle2 } from 'lucide-react';

interface Props {
  profile: ProfileType;
  onUpdated: (p: ProfileType) => void;
}

export function Profile({ profile, onUpdated }: Props) {
  const [diet, setDiet] = useState<Diet>(profile.diet);
  const [allergens, setAllergens] = useState(profile.allergens.join(', '));
  const [city, setCity] = useState(profile.city);
  const [budget, setBudget] = useState(profile.budget);
  const [spice, setSpice] = useState(profile.spice_preference);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError('');
    setSaved(false);
    try {
      const allergenList = allergens.split(',').map(a => a.trim()).filter(Boolean);
      const updated = await api.updateMe({
        diet,
        allergens: allergenList,
        city,
        budget,
        spice_preference: spice,
      });
      onUpdated(updated);
      setSaved(true);
    } catch (err: any) {
      setError(err.message || 'Could not save profile');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="max-w-2xl mx-auto px-4 sm:px-6 py-8">
      <h1 className="font-display text-3xl font-bold text-forest mb-1">Profile & preferences</h1>
      <p className="text-sm text-warmGray mb-6">Server-enforced on every search, cart action, and order.</p>

      {saved && (
        <div className="mb-4 bg-green-50 border border-green-200 text-green-800 text-sm rounded-xl px-4 py-3 flex items-center gap-2">
          <CheckCircle2 size={16} /> Preferences saved.
        </div>
      )}
      {error && <div className="mb-4 bg-red-50 border border-red-200 text-red-700 text-sm rounded-xl px-4 py-3">{error}</div>}

      <form onSubmit={save} className="bg-white border border-beige rounded-3xl p-6 space-y-5">
        <div>
          <label className="block text-xs font-semibold text-charcoal/80 mb-1">Email</label>
          <input value={profile.email} disabled className="w-full border border-beige rounded-xl px-3.5 py-2.5 text-sm bg-beige/50" />
        </div>

        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-charcoal/80 mb-1">Diet</label>
            <select value={diet} onChange={e => setDiet(e.target.value as Diet)} className="w-full border border-beige rounded-xl px-3 py-2.5 text-sm bg-white">
              <option value="veg">Vegetarian</option>
              <option value="jain">Jain</option>
              <option value="eggetarian">Eggetarian</option>
              <option value="nonveg">Non-vegetarian</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-charcoal/80 mb-1">City</label>
            <select value={city} onChange={e => setCity(e.target.value)} className="w-full border border-beige rounded-xl px-3 py-2.5 text-sm bg-white">
              {['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'].map(c => <option key={c}>{c}</option>)}
            </select>
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold text-charcoal/80 mb-1">Allergens (comma separated)</label>
          <input
            value={allergens}
            onChange={e => setAllergens(e.target.value)}
            placeholder="peanut, dairy, gluten"
            className="w-full border border-beige rounded-xl px-3.5 py-2.5 text-sm"
          />
          <p className="text-[11px] text-warmGray mt-1">Genie will never add a dish containing these allergens.</p>
        </div>

        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-charcoal/80 mb-1">Default budget (₹)</label>
            <input
              type="number"
              min={0}
              value={budget}
              onChange={e => setBudget(Number(e.target.value))}
              className="w-full border border-beige rounded-xl px-3.5 py-2.5 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-charcoal/80 mb-1">Spice preference (0–5)</label>
            <input
              type="number"
              min={0}
              max={5}
              value={spice}
              onChange={e => setSpice(Number(e.target.value))}
              className="w-full border border-beige rounded-xl px-3.5 py-2.5 text-sm"
            />
          </div>
        </div>

        <button
          type="submit"
          disabled={busy}
          className="inline-flex items-center gap-2 bg-forest text-ivory px-6 py-3 rounded-xl font-semibold hover:bg-forestLight transition disabled:opacity-60"
        >
          <Save size={16} /> {busy ? 'Saving…' : 'Save preferences'}
        </button>
      </form>
    </div>
  );
}
