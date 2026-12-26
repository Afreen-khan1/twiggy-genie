import React, { useEffect, useState } from 'react';
import { api } from '../lib/api';
import type { OrderResponse } from '../types';
import { ClipboardList, RefreshCw, XCircle } from 'lucide-react';

interface Props {
  refreshKey?: number;
}

export function Orders({ refreshKey }: Props) {
  const [orders, setOrders] = useState<OrderResponse[]>([]);
  const [orderIdInput, setOrderIdInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function lookup(orderId: string) {
    if (!orderId.trim()) return;
    setLoading(true);
    setError('');
    try {
      const data = await api.trackOrder(orderId.trim());
      setOrders(prev => {
        const exists = prev.find(o => o.order_id === data.order_id);
        return exists ? prev.map(o => o.order_id === data.order_id ? data : o) : [data, ...prev];
      });
    } catch (e: any) {
      setError(e.message || 'Order not found');
    } finally {
      setLoading(false);
    }
  }

  async function cancel(orderId: string) {
    setError('');
    try {
      const updated = await api.cancelOrder(orderId);
      setOrders(prev => prev.map(o => o.order_id === orderId ? updated : o));
    } catch (e: any) {
      setError(e.message || 'Cancel failed');
    }
  }

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      <div>
        <h1 className="font-display text-3xl font-bold text-forest">Orders</h1>
        <p className="text-sm text-warmGray">Track an order by ID or inspect recent orders from this session.</p>
      </div>

      <div className="bg-white border border-beige rounded-2xl p-4 flex gap-2">
        <input
          value={orderIdInput}
          onChange={e => setOrderIdInput(e.target.value)}
          placeholder="Paste order ID to track"
          className="flex-1 border border-beige rounded-xl px-3.5 py-2.5 text-sm"
        />
        <button
          onClick={() => lookup(orderIdInput)}
          disabled={loading}
          className="bg-forest text-ivory px-4 py-2.5 rounded-xl text-sm font-semibold hover:bg-forestLight flex items-center gap-1.5"
        >
          <RefreshCw size={14} /> Track
        </button>
      </div>

      {error && <div className="bg-red-50 border border-red-200 text-red-700 text-sm rounded-xl p-3">{error}</div>}

      {orders.length === 0 ? (
        <div className="bg-white border border-beige rounded-2xl p-12 text-center">
          <ClipboardList className="mx-auto text-warmGray mb-3" size={28} />
          <p className="font-semibold text-charcoal">No orders loaded yet</p>
          <p className="text-xs text-warmGray mt-1">Place an order via Genie, or paste an order ID above.</p>
        </div>
      ) : (
        <div className="space-y-4">
          {orders.map(o => (
            <div key={o.order_id} className="bg-white border border-beige rounded-2xl p-5">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                <div>
                  <div className="font-mono text-xs text-warmGray">{o.order_id}</div>
                  <div className="font-semibold text-charcoal">Status: {o.status}</div>
                </div>
                <div className="text-right">
                  <div className="font-bold text-forest">₹{o.total}</div>
                  <div className="text-xs text-warmGray">ETA ~{o.eta_minutes} min</div>
                </div>
              </div>

              <div className="space-y-1 text-sm text-charcoal/80 mb-4">
                {o.items.map((it, i) => (
                  <div key={i} className="flex justify-between">
                    <span>{it.quantity} × {it.name}</span>
                    <span>₹{it.line_total}</span>
                  </div>
                ))}
              </div>

              <div className="flex flex-wrap items-center gap-2 text-[11px] mb-4">
                {o.events.map((ev, i) => (
                  <span key={i} className="px-2.5 py-1 rounded-full bg-beige text-charcoal font-medium">
                    {ev.status}
                  </span>
                ))}
              </div>

              <div className="flex gap-2">
                <button
                  onClick={() => lookup(o.order_id)}
                  className="text-xs border border-beige px-3 py-1.5 rounded-full font-semibold hover:bg-beige flex items-center gap-1"
                >
                  <RefreshCw size={12} /> Refresh status
                </button>
                {(o.status === 'PLACED' || o.status === 'ACCEPTED') && (
                  <button
                    onClick={() => cancel(o.order_id)}
                    className="text-xs border border-red-200 text-red-700 px-3 py-1.5 rounded-full font-semibold hover:bg-red-50 flex items-center gap-1"
                  >
                    <XCircle size={12} /> Cancel order
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
