from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from sqlalchemy.orm import selectinload
import razorpay
import hmac
import hashlib
import uuid
from datetime import datetime
from ..core.database import get_db
from ..core.config import settings
from ..core.security import get_current_user
from ..models.order import Order, OrderItem, OrderStatus, PaymentStatus
from ..models.cart import CartItem
from ..models.product import Product
from ..models.user import User
from ..schemas.order import OrderCreate, OrderResponse, OrderList, PaymentVerification

router = APIRouter(prefix="/orders", tags=["Orders"])


def generate_order_number():
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    unique_id = uuid.uuid4().hex[:6].upper()
    return f"ORD-{timestamp}-{unique_id}"


def get_razorpay_client():
    if not settings.RAZORPAY_KEY_ID or not settings.RAZORPAY_KEY_SECRET:
        return None
    return razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))


@router.get("", response_model=OrderList)
async def list_orders(
    page: int = Query(1, ge=1),
    per_page: int = Query(10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Count total orders
    count_query = select(Order).where(Order.user_id == current_user.id)
    count_result = await db.execute(count_query)
    total = len(count_result.scalars().all())
    
    # Get paginated orders
    offset = (page - 1) * per_page
    query = select(Order).where(
        Order.user_id == current_user.id
    ).options(
        selectinload(Order.items)
    ).order_by(Order.created_at.desc()).offset(offset).limit(per_page)
    
    result = await db.execute(query)
    orders = result.scalars().all()
    
    return OrderList(
        orders=orders,
        total=total,
        page=page,
        per_page=per_page
    )


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    query = select(Order).where(
        Order.id == order_id,
        Order.user_id == current_user.id
    ).options(selectinload(Order.items))
    
    result = await db.execute(query)
    order = result.scalar_one_or_none()
    
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found"
        )
    
    return order


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(
    order_data: OrderCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Get cart items
    cart_query = select(CartItem).where(
        CartItem.user_id == current_user.id
    ).options(selectinload(CartItem.product))
    
    cart_result = await db.execute(cart_query)
    cart_items = cart_result.scalars().all()
    
    if not cart_items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cart is empty"
        )
    
    # Validate stock and calculate totals
    subtotal = 0
    order_items = []
    
    for cart_item in cart_items:
        product = cart_item.product
        
        if not product.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Product '{product.name}' is no longer available"
            )
        
        if product.stock_quantity < cart_item.quantity:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Insufficient stock for '{product.name}'"
            )
        
        item_total = product.price * cart_item.quantity
        subtotal += item_total
        
        order_items.append({
            "product": product,
            "quantity": cart_item.quantity,
            "unit_price": product.price,
            "total_price": item_total
        })
    
    # Calculate tax and shipping
    tax = subtotal * 0.18  # 18% GST
    shipping_cost = 0 if subtotal >= 500 else 50  # Free shipping over 500
    total = subtotal + tax + shipping_cost
    
    # Create order
    order = Order(
        order_number=generate_order_number(),
        user_id=current_user.id,
        subtotal=subtotal,
        tax=tax,
        shipping_cost=shipping_cost,
        total=total,
        payment_method=order_data.payment_method,
        shipping_name=order_data.shipping_name,
        shipping_phone=order_data.shipping_phone,
        shipping_address_line1=order_data.shipping_address_line1,
        shipping_address_line2=order_data.shipping_address_line2,
        shipping_city=order_data.shipping_city,
        shipping_state=order_data.shipping_state,
        shipping_pincode=order_data.shipping_pincode,
        shipping_country=order_data.shipping_country,
        customer_notes=order_data.customer_notes
    )
    
    db.add(order)
    await db.flush()
    
    # Create order items and update stock
    for item_data in order_items:
        order_item = OrderItem(
            order_id=order.id,
            product_id=item_data["product"].id,
            product_name=item_data["product"].name,
            product_image=item_data["product"].image_url,
            quantity=item_data["quantity"],
            unit_price=item_data["unit_price"],
            total_price=item_data["total_price"]
        )
        db.add(order_item)
        
        # Decrease stock
        item_data["product"].stock_quantity -= item_data["quantity"]
    
    # Create Razorpay order if using online payment
    if order_data.payment_method == "razorpay":
        client = get_razorpay_client()
        if client:
            razorpay_order = client.order.create({
                "amount": int(total * 100),  # Amount in paise
                "currency": "INR",
                "receipt": order.order_number,
                "notes": {
                    "order_id": str(order.id),
                    "user_id": str(current_user.id)
                }
            })
            order.razorpay_order_id = razorpay_order["id"]
    
    # Clear cart
    await db.execute(delete(CartItem).where(CartItem.user_id == current_user.id))
    
    await db.commit()
    await db.refresh(order)
    
    # Reload with items
    result = await db.execute(
        select(Order).where(Order.id == order.id).options(selectinload(Order.items))
    )
    return result.scalar_one()


@router.post("/{order_id}/verify-payment")
async def verify_payment(
    order_id: int,
    payment_data: PaymentVerification,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Get order
    query = select(Order).where(
        Order.id == order_id,
        Order.user_id == current_user.id
    )
    result = await db.execute(query)
    order = result.scalar_one_or_none()
    
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found"
        )
    
    if order.razorpay_order_id != payment_data.razorpay_order_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Razorpay order ID"
        )
    
    # Verify signature
    message = f"{payment_data.razorpay_order_id}|{payment_data.razorpay_payment_id}"
    expected_signature = hmac.new(
        settings.RAZORPAY_KEY_SECRET.encode(),
        message.encode(),
        hashlib.sha256
    ).hexdigest()
    
    if expected_signature != payment_data.razorpay_signature:
        order.payment_status = PaymentStatus.FAILED
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payment verification failed"
        )
    
    # Update order
    order.razorpay_payment_id = payment_data.razorpay_payment_id
    order.razorpay_signature = payment_data.razorpay_signature
    order.payment_status = PaymentStatus.PAID
    order.status = OrderStatus.CONFIRMED
    
    await db.commit()
    
    return {"message": "Payment verified successfully", "order_number": order.order_number}
