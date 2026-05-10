-- Initialize ecommerce database

-- Create database if not exists (already created by MySQL image)
USE ecommerce;

-- Set character encoding
ALTER DATABASE ecommerce CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- Grant privileges to user
GRANT ALL PRIVILEGES ON ecommerce.* TO 'ecommerce_user'@'%';
FLUSH PRIVILEGES;

-- Note: Tables are created by SQLAlchemy models in the FastAPI backend
-- This script only handles database initialization and permissions
