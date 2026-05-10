from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from typing import Optional
from ..core.database import get_db
from ..core.security import get_current_admin_user
from ..models.user import User
from ..models.product import Product, Category
from ..models.order import Order, OrderStatus
from ..schemas.user import UserResponse
from ..schemas.product import (
    ProductCreate, ProductUpdate, ProductResponse, ProductList,
    CategoryCreate, CategoryUpdate, CategoryResponse
)
from ..schemas.order import OrderResponse, OrderList, OrderStatusUpdate

router = APIRouter(prefix="/admin", tags=["Admin"])


# Dashboard stats
@router.get("/stats")
async def get_dashboard_stats(
    admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    # Total users
    user_count = await db.execute(select(func.count(User.id)))
    total_users = user_count.scalar()
    
    # Total products
    product_count = await db.execute(select(func.count(Product.id)))
    total_products = product_count.scalar()
    
    # Total orders
    order_count = await db.execute(select(func.count(Order.id)))
    total_orders = order_count.scalar()
    
    # Total revenue
    revenue_query = await db.execute(
        select(func.sum(Order.total)).where(Order.status != OrderStatus.CANCELLED)
    )
    total_revenue = revenue_query.scalar() or 0
    
    # Recent orders
    recent_orders_query = select(Order).options(
        selectinload(Order.items),
        selectinload(Order.user)
    ).order_by(Order.created_at.desc()).limit(5)
    recent_result = await db.execute(recent_orders_query)
    recent_orders = recent_result.scalars().all()
    
    # Low stock products
    low_stock_query = select(Product).where(
        Product.stock_quantity <= Product.low_stock_threshold,
        Product.is_active == True
    ).limit(5)
    low_stock_result = await db.execute(low_stock_query)
    low_stock_products = low_stock_result.scalars().all()
    
    return {
        "total_users": total_users,
        "total_products": total_products,
        "total_orders": total_orders,
        "total_revenue": total_revenue,
        "recent_orders": [
            {
                "id": o.id,
                "order_number": o.order_number,
                "total": o.total,
                "status": o.status,
                "created_at": o.created_at,
                "customer_name": o.shipping_name
            }
            for o in recent_orders
        ],
        "low_stock_products": [
            {
                "id": p.id,
                "name": p.name,
                "stock_quantity": p.stock_quantity,
                "low_stock_threshold": p.low_stock_threshold
            }
            for p in low_stock_products
        ]
    }


# User management
@router.get("/users", response_model=list[UserResponse])
async def list_users(
    skip: int = 0,
    limit: int = 50,
    admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(User).offset(skip).limit(limit))
    return result.scalars().all()


@router.put("/users/{user_id}/toggle-active")
async def toggle_user_active(
    user_id: int,
    admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="Cannot deactivate yourself")
    
    user.is_active = not user.is_active
    await db.commit()
    
    return {"message": f"User {'activated' if user.is_active else 'deactivated'}"}


# Product management
@router.get("/products", response_model=ProductList)
async def admin_list_products(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    search: Optional[str] = None,
    admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    query = select(Product)
    count_query = select(func.count(Product.id))
    
    if search:
        search_pattern = f"%{search}%"
        query = query.where(Product.name.ilike(search_pattern))
        count_query = count_query.where(Product.name.ilike(search_pattern))
    
    total_result = await db.execute(count_query)
    total = total_result.scalar()
    
    offset = (page - 1) * per_page
    query = query.options(selectinload(Product.category)).offset(offset).limit(per_page)
    
    result = await db.execute(query)
    products = result.scalars().all()
    
    return ProductList(
        products=products,
        total=total,
        page=page,
        per_page=per_page,
        total_pages=(total + per_page - 1) // per_page
    )


@router.post("/products", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
async def create_product(
    product_data: ProductCreate,
    admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    # Check slug uniqueness
    existing = await db.execute(select(Product).where(Product.slug == product_data.slug))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Slug already exists")
    
    product = Product(**product_data.model_dump())
    db.add(product)
    await db.commit()
    await db.refresh(product)
    
    result = await db.execute(
        select(Product).where(Product.id == product.id)
        .options(selectinload(Product.category))
    )
    return result.scalar_one()


@router.put("/products/{product_id}", response_model=ProductResponse)
async def update_product(
    product_id: int,
    product_data: ProductUpdate,
    admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Product).where(Product.id == product_id))
    product = result.scalar_one_or_none()
    
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    update_data = product_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(product, field, value)
    
    await db.commit()
    await db.refresh(product)
    
    result = await db.execute(
        select(Product).where(Product.id == product.id)
        .options(selectinload(Product.category))
    )
    return result.scalar_one()


@router.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product(
    product_id: int,
    admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Product).where(Product.id == product_id))
    product = result.scalar_one_or_none()
    
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    await db.delete(product)
    await db.commit()


# Category management
@router.post("/categories", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
async def create_category(
    category_data: CategoryCreate,
    admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    existing = await db.execute(select(Category).where(Category.slug == category_data.slug))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Slug already exists")
    
    category = Category(**category_data.model_dump())
    db.add(category)
    await db.commit()
    await db.refresh(category)
    
    return category


@router.put("/categories/{category_id}", response_model=CategoryResponse)
async def update_category(
    category_id: int,
    category_data: CategoryUpdate,
    admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Category).where(Category.id == category_id))
    category = result.scalar_one_or_none()
    
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    
    update_data = category_data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(category, field, value)
    
    await db.commit()
    await db.refresh(category)
    
    return category


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(
    category_id: int,
    admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Category).where(Category.id == category_id))
    category = result.scalar_one_or_none()
    
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    
    await db.delete(category)
    await db.commit()


# Order management
@router.get("/orders", response_model=OrderList)
async def admin_list_orders(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    status: Optional[OrderStatus] = None,
    admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    query = select(Order)
    count_query = select(func.count(Order.id))
    
    if status:
        query = query.where(Order.status == status)
        count_query = count_query.where(Order.status == status)
    
    total_result = await db.execute(count_query)
    total = total_result.scalar()
    
    offset = (page - 1) * per_page
    query = query.options(selectinload(Order.items)).order_by(
        Order.created_at.desc()
    ).offset(offset).limit(per_page)
    
    result = await db.execute(query)
    orders = result.scalars().all()
    
    return OrderList(
        orders=orders,
        total=total,
        page=page,
        per_page=per_page
    )


@router.put("/orders/{order_id}/status", response_model=OrderResponse)
async def update_order_status(
    order_id: int,
    status_data: OrderStatusUpdate,
    admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    order.status = status_data.status
    if status_data.admin_notes:
        order.admin_notes = status_data.admin_notes
    
    await db.commit()
    await db.refresh(order)
    
    result = await db.execute(
        select(Order).where(Order.id == order.id).options(selectinload(Order.items))
    )
    return result.scalar_one()
