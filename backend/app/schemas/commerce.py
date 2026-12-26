"""Pydantic schemas for commerce endpoints."""

from __future__ import annotations

from pydantic import BaseModel, Field


class RestaurantSummary(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    price_band: int
    is_open_now: bool
    lat: float
    lng: float
    safe_dish_count: int
    min_safe_price: int = 0


class MenuDish(BaseModel):
    id: str
    name: str
    price: int
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    allergen_data_source: str
    prep_minutes: int
    rating: float
    category: str
    is_available: bool


class MenuCategory(BaseModel):
    name: str
    dishes: list[MenuDish]


class MenuRestaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    price_band: int
    is_open_now: bool
    lat: float
    lng: float


class MenuResponse(BaseModel):
    restaurant: MenuRestaurant
    categories: list[MenuCategory]


class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=50)


class UpdateQuantityRequest(BaseModel):
    quantity: int = Field(ge=0, le=50)


class CartItemView(BaseModel):
    item_id: str
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int
    veg_type: str
    jain_friendly: bool
    allergens: list[str]


class CartView(BaseModel):
    cart_id: str | None
    restaurant_id: str | None
    restaurant_name: str | None
    version: int
    items: list[CartItemView]
    subtotal: int
    delivery_fee: int
    tax: int
    total: int
    eta_minutes: int | None


class PreviewRequest(BaseModel):
    address_id: str | None = None


class PreviewRestaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str


class PreviewItem(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int


class PreviewResponse(BaseModel):
    confirmation_id: str
    expires_at: str
    restaurant: PreviewRestaurant
    items: list[PreviewItem]
    subtotal: int
    delivery_fee: int
    tax: int
    total: int
    eta_minutes: int
    requires_extra_confirm: bool


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    extra_confirmed: bool = False
    address_id: str | None = None


class OrderItemView(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int


class OrderEventView(BaseModel):
    status: str
    note: str | None
    at: str | None


class OrderResponse(BaseModel):
    order_id: str
    restaurant_id: str
    status: str
    subtotal: int
    delivery_fee: int
    tax: int
    total: int
    eta_minutes: int
    items: list[OrderItemView]
    events: list[OrderEventView]
