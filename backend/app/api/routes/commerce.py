"""Commerce REST endpoints: search, menu, cart, preview, order, track, cancel."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.commerce.cart_service import (
    Conflict,
    SafetyViolation,
    add_item,
    clear_cart,
    remove_item,
    update_quantity,
)
from app.commerce.eta import haversine_km, order_eta_minutes
from app.commerce.order_service import (
    _resolve_user_location,
    cancel_order,
    place_order,
    preview_order,
    track_order,
)
from app.commerce.pricing import compute_breakdown
from app.commerce.restaurant_service import (
    CommerceError,
    NotFound,
    SearchFilters,
    get_menu,
    search_restaurants,
)
from app.db.session import get_db
from app.models import Cart, CartItem, Dish, Restaurant
from app.schemas.commerce import (
    AddToCartRequest,
    CartItemView,
    CartView,
    MenuResponse,
    OrderResponse,
    PlaceOrderRequest,
    PreviewRequest,
    PreviewResponse,
    RestaurantSummary,
    UpdateQuantityRequest,
)
from app.security.auth import AuthContext, get_auth_context

router = APIRouter(tags=["commerce"])


# ---------------------------------------------------------------------------
# Search + menu
# ---------------------------------------------------------------------------


@router.get("/restaurants", response_model=list[RestaurantSummary])
async def search_restaurants_endpoint(
    city: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    price_band: int | None = Query(default=None, ge=1, le=4),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    open_now: bool | None = Query(default=None),
    veg_only: bool = Query(default=False),
    jain_only: bool = Query(default=False),
    max_eta_minutes: int | None = Query(default=None, ge=1, le=300),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> list[RestaurantSummary]:
    filters = SearchFilters(
        city=city,
        cuisine=cuisine,
        price_band=price_band,
        min_rating=min_rating,
        open_now=open_now,
        veg_only=veg_only,
        jain_only=jain_only,
        max_eta_minutes=max_eta_minutes,
    )
    results = await search_restaurants(db, ctx.profile, filters)
    return [RestaurantSummary(**r) for r in results]


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuResponse)
async def get_menu_endpoint(
    restaurant_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> MenuResponse:
    try:
        data = await get_menu(db, ctx.profile, restaurant_id)
    except NotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    return MenuResponse(**data)


# ---------------------------------------------------------------------------
# Cart
# ---------------------------------------------------------------------------


async def _build_cart_view(
    db: AsyncSession, ctx: AuthContext
) -> CartView:
    cart = await db.scalar(select(Cart).where(Cart.user_id == ctx.user.id))
    if cart is None:
        return CartView(
            cart_id=None,
            restaurant_id=None,
            restaurant_name=None,
            version=0,
            items=[],
            subtotal=0,
            delivery_fee=0,
            tax=0,
            total=0,
            eta_minutes=None,
        )

    items = (
        await db.scalars(select(CartItem).where(CartItem.cart_id == cart.id))
    ).all()
    if not items:
        return CartView(
            cart_id=cart.id,
            restaurant_id=None,
            restaurant_name=None,
            version=cart.version,
            items=[],
            subtotal=0,
            delivery_fee=0,
            tax=0,
            total=0,
            eta_minutes=None,
        )

    dish_map: dict[str, Dish] = {}
    for item in items:
        d = await db.get(Dish, item.dish_id)
        if d is not None:
            dish_map[item.dish_id] = d

    restaurant = (
        await db.get(Restaurant, cart.restaurant_id)
        if cart.restaurant_id
        else None
    )

    user_lat, user_lng = await _resolve_user_location(
        db, ctx.user.id, ctx.profile.city, None
    )
    if restaurant is not None:
        distance_km = haversine_km(
            user_lat, user_lng, restaurant.lat, restaurant.lng
        )
    else:
        distance_km = 5.0

    price_items = [
        (dish_map[i.dish_id].price, i.quantity)
        for i in items
        if i.dish_id in dish_map
    ]
    breakdown = compute_breakdown(price_items, distance_km)

    max_prep = max(
        (
            dish_map[i.dish_id].prep_minutes
            for i in items
            if i.dish_id in dish_map
        ),
        default=0,
    )
    eta = order_eta_minutes(max_prep, distance_km) if max_prep > 0 else None

    item_views = []
    for item in items:
        d = dish_map.get(item.dish_id)
        if d is None:
            continue
        item_views.append(
            CartItemView(
                item_id=item.id,
                dish_id=d.id,
                name=d.name,
                quantity=item.quantity,
                unit_price=d.price,
                line_total=d.price * item.quantity,
                veg_type=d.veg_type,
                jain_friendly=d.jain_friendly,
                allergens=list(d.allergens or []),
            )
        )

    return CartView(
        cart_id=cart.id,
        restaurant_id=cart.restaurant_id,
        restaurant_name=restaurant.name if restaurant else None,
        version=cart.version,
        items=item_views,
        subtotal=breakdown.subtotal,
        delivery_fee=breakdown.delivery_fee,
        tax=breakdown.tax,
        total=breakdown.total,
        eta_minutes=eta,
    )


@router.get("/cart", response_model=CartView)
async def view_cart_endpoint(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> CartView:
    return await _build_cart_view(db, ctx)


@router.post(
    "/cart/items", response_model=CartView, status_code=status.HTTP_201_CREATED
)
async def add_to_cart_endpoint(
    body: AddToCartRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> CartView:
    try:
        await add_item(db, ctx.user.id, ctx.profile, body.dish_id, body.quantity)
    except NotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    except SafetyViolation as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Conflict as e:
        raise HTTPException(status_code=409, detail=str(e))
    except CommerceError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return await _build_cart_view(db, ctx)


@router.patch("/cart/items/{item_id}", response_model=CartView)
async def update_cart_item_endpoint(
    item_id: str,
    body: UpdateQuantityRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> CartView:
    try:
        await update_quantity(db, ctx.user.id, item_id, body.quantity)
    except NotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    except CommerceError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return await _build_cart_view(db, ctx)


@router.delete(
    "/cart/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_cart_item_endpoint(
    item_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    try:
        await remove_item(db, ctx.user.id, item_id)
    except NotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    except CommerceError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/cart/clear", status_code=status.HTTP_204_NO_CONTENT)
async def clear_cart_endpoint(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    await clear_cart(db, ctx.user.id)


# ---------------------------------------------------------------------------
# Preview + place + track + cancel
# ---------------------------------------------------------------------------


@router.post("/orders/preview", response_model=PreviewResponse)
async def preview_order_endpoint(
    body: PreviewRequest | None = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> PreviewResponse:
    address_id = body.address_id if body else None
    try:
        data = await preview_order(
            db, ctx.user.id, ctx.profile, address_id=address_id
        )
    except CommerceError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return PreviewResponse(**data)


@router.post(
    "/orders", response_model=OrderResponse, status_code=status.HTTP_201_CREATED
)
async def place_order_endpoint(
    body: PlaceOrderRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> OrderResponse:
    try:
        data = await place_order(
            db,
            ctx.user.id,
            ctx.profile,
            confirmation_id=body.confirmation_id,
            extra_confirmed=body.extra_confirmed,
            address_id=body.address_id,
        )
    except NotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    except CommerceError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return OrderResponse(**data)


@router.get("/orders/{order_id}", response_model=OrderResponse)
async def track_order_endpoint(
    order_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> OrderResponse:
    try:
        data = await track_order(db, ctx.user.id, order_id)
    except NotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    return OrderResponse(**data)


@router.post("/orders/{order_id}/cancel", response_model=OrderResponse)
async def cancel_order_endpoint(
    order_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> OrderResponse:
    try:
        data = await cancel_order(db, ctx.user.id, order_id)
    except NotFound as e:
        raise HTTPException(status_code=404, detail=str(e))
    except CommerceError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return OrderResponse(**data)
