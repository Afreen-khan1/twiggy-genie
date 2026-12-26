import React from 'react';
import { Sparkles, Compass, ShoppingBag, User, LogOut, LayoutDashboard, ClipboardList } from 'lucide-react';
import type { Profile } from '../types';

interface Props {
  profile: Profile | null;
  currentView: string;
  onNavigate: (view: string) => void;
  onLogout: () => void;
  cartCount: number;
}

export function Navbar({ profile, currentView, onNavigate, onLogout, cartCount }: Props) {
  return (
    <header className="sticky top-0 z-40 bg-ivory/95 backdrop-blur border-b border-beige">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
        <button
          onClick={() => onNavigate(profile ? 'dashboard' : 'landing')}
          className="flex items-center gap-2 text-left"
        >
          <span className="w-8 h-8 rounded-full bg-forest text-citrus flex items-center justify-center font-bold text-lg">T</span>
          <div>
            <div className="font-display font-bold text-lg leading-none tracking-tight text-forest">TWIGGY GENIE</div>
            <div className="text-[11px] text-warmGray tracking-wide">Your cravings. Your rules.</div>
          </div>
        </button>

        {profile ? (
          <nav className="hidden md:flex items-center gap-1">
            <NavBtn active={currentView === 'dashboard'} onClick={() => onNavigate('dashboard')} icon={<LayoutDashboard size={16} />} label="Home" />
            <NavBtn active={currentView === 'genie'} onClick={() => onNavigate('genie')} icon={<Sparkles size={16} />} label="Genie" highlight />
            <NavBtn active={currentView === 'discover'} onClick={() => onNavigate('discover')} icon={<Compass size={16} />} label="Discover" />
            <NavBtn active={currentView === 'orders'} onClick={() => onNavigate('orders')} icon={<ClipboardList size={16} />} label="Orders" />
            <NavBtn active={currentView === 'profile'} onClick={() => onNavigate('profile')} icon={<User size={16} />} label="Profile" />
          </nav>
        ) : (
          <div className="flex items-center gap-3">
            <button onClick={() => onNavigate('login')} className="text-sm font-medium text-charcoal hover:text-forest px-3 py-2">
              Log in
            </button>
            <button onClick={() => onNavigate('signup')} className="text-sm font-medium bg-forest text-ivory px-4 py-2 rounded-full hover:bg-forestLight transition">
              Get started
            </button>
          </div>
        )}

        {profile && (
          <div className="flex items-center gap-2">
            <button
              onClick={() => onNavigate('genie')}
              className="md:hidden relative p-2 rounded-full bg-beige text-forest"
              title="Cart"
            >
              <ShoppingBag size={18} />
              {cartCount > 0 && (
                <span className="absolute -top-1 -right-1 w-4 h-4 bg-accentOrange text-white text-[10px] rounded-full flex items-center justify-center font-bold">
                  {cartCount}
                </span>
              )}
            </button>
            <span className="hidden sm:inline text-xs text-warmGray bg-beige px-2.5 py-1 rounded-full capitalize">
              {profile.diet} · ₹{profile.budget}
            </span>
            <button onClick={onLogout} className="p-2 text-warmGray hover:text-accentOrange transition" title="Log out">
              <LogOut size={18} />
            </button>
          </div>
        )}
      </div>

      {profile && (
        <div className="md:hidden flex border-t border-beige bg-ivory overflow-x-auto">
          {[
            { id: 'dashboard', label: 'Home', icon: <LayoutDashboard size={15} /> },
            { id: 'genie', label: 'Genie', icon: <Sparkles size={15} /> },
            { id: 'discover', label: 'Discover', icon: <Compass size={15} /> },
            { id: 'orders', label: 'Orders', icon: <ClipboardList size={15} /> },
            { id: 'profile', label: 'Profile', icon: <User size={15} /> },
          ].map(item => (
            <button
              key={item.id}
              onClick={() => onNavigate(item.id)}
              className={`flex-1 min-w-[64px] py-2.5 flex flex-col items-center gap-0.5 text-[11px] font-medium ${
                currentView === item.id ? 'text-forest border-b-2 border-forest' : 'text-warmGray'
              }`}
            >
              {item.icon}
              {item.label}
            </button>
          ))}
        </div>
      )}
    </header>
  );
}

function NavBtn({ active, onClick, icon, label, highlight }: {
  active: boolean; onClick: () => void; icon: React.ReactNode; label: string; highlight?: boolean;
}) {
  return (
    <button
      onClick={onClick}
      className={`flex items-center gap-1.5 px-3 py-2 rounded-full text-sm font-medium transition ${
        active
          ? 'bg-forest text-ivory'
          : highlight
            ? 'text-forest bg-citrus/40 hover:bg-citrus/60'
            : 'text-charcoal/80 hover:bg-beige'
      }`}
    >
      {icon}
      {label}
    </button>
  );
}
