from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from typing import Optional
from ..core.database import get_db
from ..models.product import Product, Category
from ..schemas.product import (
    ProductResponse, ProductList, ProductCreate, ProductUpdate,
    CategoryResponse, CategoryCreate, CategoryUpdate
)
from ..core.security import get_current_admin_user

router = APIRouter(prefix="/products", tags=["Products"])


@router.get("", response_model=ProductList)
async def list_products(
    page: int = Query(1, ge=1),
    per_page: int = Query(12, ge=1, le=50),
    category: Optional[str] = None,
    search: Optional[str] = None,
    featured: Optional[bool] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    db: AsyncSession = Depends(get_db)
):
    query = select(Product).where(Product.is_active == True)
    count_query = select(func.count(Product.id)).where(Product.is_active == True)
    
    if category:
        query = query.join(Category).where(Category.slug == category)
        count_query = count_query.join(Category).where(Category.slug == category)
    
    if search:
        search_pattern = f"%{search}%"
        query = query.where(Product.name.ilike(search_pattern))
        count_query = count_query.where(Product.name.ilike(search_pattern))
    
    if featured is not None:
        query = query.where(Product.is_featured == featured)
        count_query = count_query.where(Product.is_featured == featured)
    
    if min_price is not None:
        query = query.where(Product.price >= min_price)
        count_query = count_query.where(Product.price >= min_price)
    
    if max_price is not None:
        query = query.where(Product.price <= max_price)
        count_query = count_query.where(Product.price <= max_price)
    
    # Get total count
    total_result = await db.execute(count_query)
    total = total_result.scalar()
    
    # Apply pagination
    offset = (page - 1) * per_page
    query = query.options(selectinload(Product.category)).offset(offset).limit(per_page)
    
    result = await db.execute(query)
    products = result.scalars().all()
    
    total_pages = (total + per_page - 1) // per_page
    
    return ProductList(
        products=products,
        total=total,
        page=page,
        per_page=per_page,
        total_pages=total_pages
    )


@router.get("/featured", response_model=list[ProductResponse])
async def get_featured_products(
    limit: int = Query(8, ge=1, le=20),
    db: AsyncSession = Depends(get_db)
):
    query = select(Product).where(
        Product.is_active == True,
        Product.is_featured == True
    ).options(selectinload(Product.category)).limit(limit)
    
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/{slug}", response_model=ProductResponse)
async def get_product(slug: str, db: AsyncSession = Depends(get_db)):
    query = select(Product).where(
        Product.slug == slug,
        Product.is_active == True
    ).options(selectinload(Product.category))
    
    result = await db.execute(query)
    product = result.scalar_one_or_none()
    
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found"
        )
    
    return product


# Category routes
category_router = APIRouter(prefix="/categories", tags=["Categories"])


@category_router.get("", response_model=list[CategoryResponse])
async def list_categories(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Category))
    return result.scalars().all()


@category_router.get("/{slug}", response_model=CategoryResponse)
async def get_category(slug: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Category).where(Category.slug == slug))
    category = result.scalar_one_or_none()
    
    if not category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found"
        )
    
    return category
