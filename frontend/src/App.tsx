import React, { useCallback, useEffect, useState } from 'react';
import { api, getToken, setToken } from './lib/api';
import type { CartView, Profile, RestaurantSummary } from './types';
import { Navbar } from './components/Navbar';
import { Landing } from './components/Landing';
import { AuthPage } from './components/AuthPage';
import { Dashboard } from './components/Dashboard';
import { Discover } from './components/Discover';
import { RestaurantDetail } from './components/RestaurantDetail';
import { GenieChat } from './components/GenieChat';
import { Orders } from './components/Orders';
import { Profile as ProfileView } from './components/Profile';

export default function App() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [restaurants, setRestaurants] = useState<RestaurantSummary[]>([]);
  const [cart, setCart] = useState<CartView | null>(null);
  const [view, setView] = useState<string>('landing');
  const [selectedRestaurant, setSelectedRestaurant] = useState<string | null>(null);
  const [authMode, setAuthMode] = useState<'login' | 'signup'>('login');
  const [ordersRefreshKey, setOrdersRefreshKey] = useState(0);
  const [loading, setLoading] = useState(true);

  const refreshCart = useCallback(async () => {
    if (!getToken()) return;
    try {
      const c = await api.viewCart();
      setCart(c);
    } catch { /* ignore */ }
  }, []);

  const refreshAll = useCallback(async () => {
    if (!getToken()) {
      setProfile(null);
      setLoading(false);
      return;
    }
    try {
      const me = await api.getMe();
      setProfile(me);
      const list = await api.searchRestaurants({ city: me.city });
      setRestaurants(list);
      await refreshCart();
      setView(prev => (prev === 'landing' || prev === 'login' || prev === 'signup') ? 'dashboard' : prev);
    } catch {
      setToken(null);
      setProfile(null);
      setView('landing');
    } finally {
      setLoading(false);
    }
  }, [refreshCart]);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  function navigate(next: string, extra?: any) {
    if (next === 'restaurant' && extra) {
      setSelectedRestaurant(extra);
    }
    setView(next);
  }

  async function logout() {
    try { await api.logout(); } catch { /* ignore */ }
    setToken(null);
    localStorage.removeItem('twiggy_session_id');
    setProfile(null);
    setCart(null);
    setRestaurants([]);
    setView('landing');
  }

  if (loading) {
    return <div className="min-h-screen flex items-center justify-center text-warmGray text-sm">Loading Twiggy Genie…</div>;
  }

  const cartCount = cart?.items.reduce((n, i) => n + i.quantity, 0) || 0;

  return (
    <div className="min-h-screen bg-ivory text-charcoal">
      {view !== 'landing' && (
        <Navbar
          profile={profile}
          currentView={view}
          onNavigate={navigate}
          onLogout={logout}
          cartCount={cartCount}
        />
      )}

      {view === 'landing' && (
        <Landing
          onStart={() => {
            if (profile) setView('genie');
            else { setAuthMode('signup'); setView('signup'); }
          }}
          onLogin={() => { setAuthMode('login'); setView('login'); }}
        />
      )}

      {(view === 'login' || view === 'signup') && (
        <AuthPage
          mode={authMode}
          onSwitch={(m) => { setAuthMode(m); setView(m); }}
          onSuccess={() => refreshAll()}
        />
      )}

      {profile && view === 'dashboard' && (
        <Dashboard
          profile={profile}
          restaurants={restaurants}
          onNavigate={navigate}
        />
      )}

      {profile && view === 'discover' && (
        <Discover
          profile={profile}
          onOpenRestaurant={(id) => navigate('restaurant', id)}
        />
      )}

      {profile && view === 'restaurant' && selectedRestaurant && (
        <RestaurantDetail
          restaurantId={selectedRestaurant}
          onBack={() => setView('discover')}
          onCartUpdated={refreshCart}
        />
      )}

      {profile && view === 'genie' && (
        <GenieChat
          cart={cart}
          onCartUpdated={refreshCart}
          onOrderPlaced={() => setOrdersRefreshKey(k => k + 1)}
        />
      )}

      {profile && view === 'orders' && (
        <Orders refreshKey={ordersRefreshKey} />
      )}

      {profile && view === 'profile' && (
        <ProfileView profile={profile} onUpdated={(p) => { setProfile(p); refreshAll(); }} />
      )}
    </div>
  );
}
