export type Diet = 'veg' | 'jain' | 'eggetarian' | 'nonveg';

export interface Profile {
  user_id: string;
  email: string;
  diet: Diet;
  allergens: string[];
  city: string;
  budget: number;
  preferred_cuisines: string[];
  spice_preference: number;
}

export interface RestaurantSummary {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  rating: number;
  price_band: number;
  is_open_now: boolean;
  lat: number;
  lng: number;
  safe_dish_count: number;
}

export interface MenuDish {
  id: string;
  name: string;
  price: number;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  allergen_data_source: string;
  prep_minutes: number;
  rating: number;
  category: string;
  is_available: boolean;
}

export interface MenuResponse {
  restaurant: {
    id: string;
    name: string;
    city: string;
    cuisine: string;
    rating: number;
    price_band: number;
    is_open_now: boolean;
    lat: number;
    lng: number;
  };
  categories: { name: string; dishes: MenuDish[] }[];
}

export interface CartItemView {
  item_id: string;
  dish_id: string;
  name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
  veg_type: string;
  jain_friendly: boolean;
  allergens: string[];
}

export interface CartView {
  cart_id: string | null;
  restaurant_id: string | null;
  restaurant_name: string | null;
  version: number;
  items: CartItemView[];
  subtotal: number;
  delivery_fee: number;
  tax: number;
  total: number;
  eta_minutes: number | null;
}

export interface ToolCallTrace {
  tool: string;
  args: Record<string, any>;
  result: any;
}

export interface PendingConfirmation {
  confirmation_id: string;
  total: number | null;
  requires_extra_confirm: boolean;
}

export interface AgentChatResponse {
  session_id: string;
  reply: string;
  tool_calls: ToolCallTrace[];
  pending_confirmation: PendingConfirmation | null;
  provider: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  tool_calls?: ToolCallTrace[];
  pending_confirmation?: PendingConfirmation | null;
  provider?: string;
}

export interface OrderResponse {
  order_id: string;
  restaurant_id: string;
  status: string;
  subtotal: number;
  delivery_fee: number;
  tax: number;
  total: number;
  eta_minutes: number;
  items: { dish_id: string; name: string; quantity: number; unit_price: number; line_total: number }[];
  events: { status: string; note: string | null; at: string | null }[];
}
