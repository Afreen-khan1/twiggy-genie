import React, { useState } from 'react';
import type { CartView } from '../types';
import { api } from '../lib/api';
import { ShoppingBag, Trash2, Minus, Plus, CheckCircle2 } from 'lucide-react';

interface Props {
  cart: CartView | null;
  onCartUpdated: () => void;
  compact?: boolean;
}

export function CartPanel({ cart, onCartUpdated, compact }: Props) {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');

  if (!cart || cart.items.length === 0) {
    return (
      <div className="bg-white border border-beige rounded-2xl p-6 text-center">
        <ShoppingBag className="mx-auto text-warmGray mb-2" size={24} />
        <p className="font-semibold text-charcoal text-sm">Your cart is empty</p>
        <p className="text-xs text-warmGray mt-1">Tell Genie what you want, or browse restaurants.</p>
      </div>
    );
  }

  async function changeQty(itemId: string, qty: number) {
    setBusy(true);
    setMsg('');
    try {
      await api.updateCartItem(itemId, qty);
      onCartUpdated();
    } catch (e: any) {
      setMsg(e.message || 'Update failed');
    } finally {
      setBusy(false);
    }
  }

  async function remove(itemId: string) {
    setBusy(true);
    setMsg('');
    try {
      await api.removeCartItem(itemId);
      onCartUpdated();
    } catch (e: any) {
      setMsg(e.message || 'Remove failed');
    } finally {
      setBusy(false);
    }
  }

  async function clear() {
    setBusy(true);
    setMsg('');
    try {
      await api.clearCart();
      onCartUpdated();
    } catch (e: any) {
      setMsg(e.message || 'Clear failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="bg-white border border-beige rounded-2xl overflow-hidden">
      <div className="px-4 py-3 bg-beige/60 border-b border-beige flex items-center justify-between">
        <div>
          <div className="font-semibold text-sm text-forest">{cart.restaurant_name || 'Live cart'}</div>
          <div className="text-[11px] text-warmGray">Version {cart.version}</div>
        </div>
        <button onClick={clear} disabled={busy} className="text-xs text-warmGray hover:text-accentOrange">
          Clear
        </button>
      </div>

      <div className="divide-y divide-beige">
        {cart.items.map(item => (
          <div key={item.item_id} className="p-3.5 flex items-center gap-3">
            <div className="flex-1 min-w-0">
              <div className="text-sm font-medium text-charcoal truncate">{item.name}</div>
              <div className="text-xs text-warmGray">₹{item.unit_price} · {item.veg_type}</div>
            </div>
            <div className="flex items-center gap-1.5">
              <button
                onClick={() => changeQty(item.item_id, Math.max(0, item.quantity - 1))}
                disabled={busy}
                className="w-6 h-6 rounded-full bg-beige text-charcoal flex items-center justify-center"
              >
                <Minus size={12} />
              </button>
              <span className="text-sm font-semibold w-5 text-center">{item.quantity}</span>
              <button
                onClick={() => changeQty(item.item_id, item.quantity + 1)}
                disabled={busy}
                className="w-6 h-6 rounded-full bg-beige text-charcoal flex items-center justify-center"
              >
                <Plus size={12} />
              </button>
              <button
                onClick={() => remove(item.item_id)}
                disabled={busy}
                className="ml-1 text-warmGray hover:text-accentOrange"
                title="Remove"
              >
                <Trash2 size={14} />
              </button>
            </div>
          </div>
        ))}
      </div>

      <div className="p-4 bg-beige/30 space-y-1 text-xs">
        <Row label="Subtotal" value={`₹${cart.subtotal}`} />
        <Row label="Delivery" value={`₹${cart.delivery_fee}`} />
        <Row label="Tax" value={`₹${cart.tax}`} />
        <div className="border-t border-beige pt-1.5 mt-1.5 flex justify-between font-bold text-sm text-forest">
          <span>Total</span>
          <span>₹{cart.total}</span>
        </div>
        {cart.eta_minutes && (
          <div className="text-warmGray pt-1">Estimated delivery: ~{cart.eta_minutes} min</div>
        )}
      </div>

      {msg && <div className="px-4 py-2 text-xs text-red-700 bg-red-50">{msg}</div>}
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between text-charcoal/80">
      <span>{label}</span>
      <span>{value}</span>
    </div>
  );
}
