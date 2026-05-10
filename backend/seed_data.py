"""
Seed script to populate database with initial data.
Run: python -m seed_data
"""
import asyncio
from sqlalchemy import select
from app.core.database import AsyncSessionLocal, init_db
from app.core.security import get_password_hash
from app.models import User, Category, Product


async def seed():
    await init_db()
    
    async with AsyncSessionLocal() as db:
        # Check if data exists
        result = await db.execute(select(User).limit(1))
        if result.scalar_one_or_none():
            print("Database already seeded")
            return
        
        # Create admin user
        admin = User(
            email="admin@shopease.com",
            hashed_password=get_password_hash("admin123"),
            full_name="Admin User",
            phone="+91 9876543210",
            is_admin=True
        )
        db.add(admin)
        
        # Create test user
        test_user = User(
            email="user@example.com",
            hashed_password=get_password_hash("user123"),
            full_name="Test User",
            phone="+91 9876543211"
        )
        db.add(test_user)
        
        # Create categories
        categories = [
            Category(name="Electronics", slug="electronics", description="Gadgets and electronic devices"),
            Category(name="Clothing", slug="clothing", description="Fashion and apparel"),
            Category(name="Home & Kitchen", slug="home-kitchen", description="Home essentials and kitchen items"),
            Category(name="Books", slug="books", description="Books and literature"),
            Category(name="Sports", slug="sports", description="Sports and fitness equipment"),
        ]
        for cat in categories:
            db.add(cat)
        
        await db.flush()
        
        # Create products
        products = [
            Product(
                name="Wireless Bluetooth Earbuds",
                slug="wireless-bluetooth-earbuds",
                description="High-quality wireless earbuds with noise cancellation and 24-hour battery life.",
                short_description="Premium wireless earbuds with ANC",
                price=2999,
                compare_price=4999,
                sku="EAR-BT-001",
                stock_quantity=50,
                category_id=categories[0].id,
                is_featured=True,
                image_url="https://images.unsplash.com/photo-1590658268037-6bf12165a8df?w=400"
            ),
            Product(
                name="Smart Watch Pro",
                slug="smart-watch-pro",
                description="Feature-rich smartwatch with health monitoring, GPS, and water resistance.",
                short_description="Advanced smartwatch with GPS",
                price=8999,
                compare_price=12999,
                sku="WAT-SM-001",
                stock_quantity=30,
                category_id=categories[0].id,
                is_featured=True,
                image_url="https://images.unsplash.com/photo-1523275335684-37898b6baf30?w=400"
            ),
            Product(
                name="Premium Cotton T-Shirt",
                slug="premium-cotton-tshirt",
                description="Soft, breathable 100% cotton t-shirt. Perfect for everyday wear.",
                short_description="Comfortable cotton t-shirt",
                price=799,
                compare_price=1299,
                sku="CLO-TS-001",
                stock_quantity=100,
                category_id=categories[1].id,
                is_featured=True,
                image_url="https://images.unsplash.com/photo-1521572163474-6864f9cf17ab?w=400"
            ),
            Product(
                name="Denim Jacket Classic",
                slug="denim-jacket-classic",
                description="Timeless denim jacket with a modern fit. Durable and stylish.",
                short_description="Classic denim jacket",
                price=2499,
                compare_price=3499,
                sku="CLO-DJ-001",
                stock_quantity=40,
                category_id=categories[1].id,
                is_featured=True,
                image_url="https://images.unsplash.com/photo-1576995853123-5a10305d93c0?w=400"
            ),
            Product(
                name="Stainless Steel Cookware Set",
                slug="stainless-steel-cookware-set",
                description="Complete 10-piece cookware set. Induction compatible and dishwasher safe.",
                short_description="10-piece premium cookware set",
                price=4999,
                compare_price=7999,
                sku="KIT-CW-001",
                stock_quantity=25,
                category_id=categories[2].id,
                is_featured=True,
                image_url="https://images.unsplash.com/photo-1556909114-f6e7ad7d3136?w=400"
            ),
            Product(
                name="Automatic Coffee Maker",
                slug="automatic-coffee-maker",
                description="Programmable coffee maker with thermal carafe. Makes up to 12 cups.",
                short_description="12-cup programmable coffee maker",
                price=3499,
                compare_price=4999,
                sku="KIT-CF-001",
                stock_quantity=35,
                category_id=categories[2].id,
                is_featured=True,
                image_url="https://images.unsplash.com/photo-1495474472287-4d71bcdd2085?w=400"
            ),
            Product(
                name="The Art of Programming",
                slug="art-of-programming",
                description="Comprehensive guide to modern software development practices.",
                short_description="Software development guide",
                price=599,
                compare_price=899,
                sku="BOK-PR-001",
                stock_quantity=200,
                category_id=categories[3].id,
                image_url="https://images.unsplash.com/photo-1544716278-ca5e3f4abd8c?w=400"
            ),
            Product(
                name="Yoga Mat Premium",
                slug="yoga-mat-premium",
                description="Extra thick, non-slip yoga mat with carrying strap.",
                short_description="Premium non-slip yoga mat",
                price=1299,
                compare_price=1999,
                sku="SPT-YM-001",
                stock_quantity=60,
                category_id=categories[4].id,
                is_featured=True,
                image_url="https://images.unsplash.com/photo-1601925260368-ae2f83cf8b7f?w=400"
            ),
        ]
        
        for product in products:
            db.add(product)
        
        await db.commit()
        print("Database seeded successfully!")


if __name__ == "__main__":
    asyncio.run(seed())
