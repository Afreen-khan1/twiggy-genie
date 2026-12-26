import type {
  AgentChatResponse,
  CartView,
  MenuResponse,
  OrderResponse,
  Profile,
  RestaurantSummary,
} from '../types';

const API_BASE = (import.meta as any).env?.VITE_API_URL || 'http://localhost:8000';

export function getToken(): string | null {
  return localStorage.getItem('twiggy_token');
}

export function setToken(token: string | null) {
  if (token) localStorage.setItem('twiggy_token', token);
  else localStorage.removeItem('twiggy_token');
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string> || {}),
  };
  if (token) headers['Authorization'] = `Bearer ${token}`;

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const text = await res.text();
  let data: any = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }

  if (!res.ok) {
    const msg = data?.detail || data?.error || data?.message || `Request failed (${res.status})`;
    throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
  }
  return data as T;
}

export const api = {
  health: () => request<{ status: string }>('/api/health'),
  signup: (body: { email: string; password: string; diet?: string; allergens?: string[]; city?: string; budget?: number }) =>
    request<{ token: string; user_id: string; email: string }>('/api/auth/signup', { method: 'POST', body: JSON.stringify(body) }),
  login: (body: { email: string; password: string }) =>
    request<{ token: string; user_id: string; email: string }>('/api/auth/login', { method: 'POST', body: JSON.stringify(body) }),
  logout: () => request('/api/auth/logout', { method: 'POST' }),
  getMe: () => request<Profile>('/api/me'),
  updateMe: (body: Partial<Profile>) => request<Profile>('/api/me', { method: 'PATCH', body: JSON.stringify(body) }),

  searchRestaurants: (params: Record<string, string | boolean | number | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '' && v !== false) qs.set(k, String(v));
    });
    return request<RestaurantSummary[]>(`/api/restaurants?${qs.toString()}`);
  },
  getMenu: (restaurantId: string) => request<MenuResponse>(`/api/restaurants/${restaurantId}/menu`),

  viewCart: () => request<CartView>('/api/cart'),
  addToCart: (dish_id: string, quantity = 1) =>
    request<CartView>('/api/cart/items', { method: 'POST', body: JSON.stringify({ dish_id, quantity }) }),
  updateCartItem: (itemId: string, quantity: number) =>
    request<CartView>(`/api/cart/items/${itemId}`, { method: 'PATCH', body: JSON.stringify({ quantity }) }),
  removeCartItem: (itemId: string) =>
    request(`/api/cart/items/${itemId}`, { method: 'DELETE' }),
  clearCart: () => request('/api/cart/clear', { method: 'POST' }),

  previewOrder: (address_id?: string) =>
    request<any>('/api/orders/preview', { method: 'POST', body: JSON.stringify({ address_id: address_id || null }) }),
  placeOrder: (confirmation_id: string, extra_confirmed = false) =>
    request<OrderResponse>('/api/orders', { method: 'POST', body: JSON.stringify({ confirmation_id, extra_confirmed }) }),
  trackOrder: (orderId: string) => request<OrderResponse>(`/api/orders/${orderId}`),
  cancelOrder: (orderId: string) => request<OrderResponse>(`/api/orders/${orderId}/cancel`, { method: 'POST' }),

  chat: (message: string, session_id?: string | null) =>
    request<AgentChatResponse>('/api/agent/chat', {
      method: 'POST',
      body: JSON.stringify({ message, session_id: session_id || null }),
    }),
};
