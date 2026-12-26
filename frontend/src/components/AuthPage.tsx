import React, { useState } from 'react';
import { api, setToken } from '../lib/api';
import { ArrowRight, ShieldCheck } from 'lucide-react';

interface Props {
  mode: 'login' | 'signup';
  onSuccess: () => void;
  onSwitch: (mode: 'login' | 'signup') => void;
}

export function AuthPage({ mode, onSuccess, onSwitch }: Props) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [diet, setDiet] = useState('veg');
  const [city, setCity] = useState('Bengaluru');
  const [budget, setBudget] = useState(500);
  const [allergens, setAllergens] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      let res;
      if (mode === 'login') {
        res = await api.login({ email, password });
      } else {
        const allergenList = allergens.split(',').map(a => a.trim()).filter(Boolean);
        res = await api.signup({ email, password, diet, city, budget, allergens: allergenList });
      }
      setToken(res.token);
      onSuccess();
    } catch (err: any) {
      setError(err.message || 'Something went wrong');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="max-w-md mx-auto px-4 py-14">
      <div className="bg-white rounded-3xl border border-beige shadow-sm p-8">
        <div className="flex items-center gap-2 text-forest text-xs font-semibold mb-3">
          <ShieldCheck size={15} /> Secure session token
        </div>
        <h1 className="font-display text-3xl font-bold text-forest mb-2">
          {mode === 'login' ? 'Welcome back' : 'Create your Twiggy profile'}
        </h1>
        <p className="text-sm text-warmGray mb-6">
          {mode === 'login'
            ? 'Sign in to talk to Genie and track your orders.'
            : 'Set your dietary rules and Genie will respect them on every order.'}
        </p>

        {error && (
          <div className="mb-4 bg-red-50 border border-red-200 text-red-700 text-sm rounded-xl px-4 py-3">
            {error}
          </div>
        )}

        <form onSubmit={submit} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-charcoal/80 mb-1">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={e => setEmail(e.target.value)}
              className="w-full border border-beige rounded-xl px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-forest/30"
              placeholder="you@example.com"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-charcoal/80 mb-1">Password (min 8 chars)</label>
            <input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={e => setPassword(e.target.value)}
              className="w-full border border-beige rounded-xl px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-forest/30"
              placeholder="••••••••"
            />
          </div>

          {mode === 'signup' && (
            <>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-charcoal/80 mb-1">Diet</label>
                  <select
                    value={diet}
                    onChange={e => setDiet(e.target.value)}
                    className="w-full border border-beige rounded-xl px-3 py-2.5 text-sm bg-white"
                  >
                    <option value="veg">Vegetarian</option>
                    <option value="jain">Jain</option>
                    <option value="eggetarian">Eggetarian</option>
                    <option value="nonveg">Non-vegetarian</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-charcoal/80 mb-1">City</label>
                  <select
                    value={city}
                    onChange={e => setCity(e.target.value)}
                    className="w-full border border-beige rounded-xl px-3 py-2.5 text-sm bg-white"
                  >
                    {['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'].map(c => (
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-charcoal/80 mb-1">Default budget (₹)</label>
                  <input
                    type="number"
                    min={0}
                    value={budget}
                    onChange={e => setBudget(Number(e.target.value))}
                    className="w-full border border-beige rounded-xl px-3 py-2.5 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-charcoal/80 mb-1">Allergens (comma separated)</label>
                  <input
                    value={allergens}
                    onChange={e => setAllergens(e.target.value)}
                    className="w-full border border-beige rounded-xl px-3 py-2.5 text-sm"
                    placeholder="peanut, dairy"
                  />
                </div>
              </div>
            </>
          )}

          <button
            type="submit"
            disabled={busy}
            className="w-full bg-forest text-ivory py-3 rounded-xl font-semibold hover:bg-forestLight transition flex items-center justify-center gap-2 disabled:opacity-60"
          >
            {busy ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}
            {!busy && <ArrowRight size={16} />}
          </button>
        </form>

        <div className="mt-5 text-center text-sm text-warmGray">
          {mode === 'login' ? (
            <>New to Twiggy?{' '}
              <button onClick={() => onSwitch('signup')} className="text-forest font-semibold hover:underline">Create an account</button>
            </>
          ) : (
            <>Already have an account?{' '}
              <button onClick={() => onSwitch('login')} className="text-forest font-semibold hover:underline">Sign in</button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
