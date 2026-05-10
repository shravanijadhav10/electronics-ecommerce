.PHONY: help build up down restart logs shell seed clean

# Default target
help:
	@echo "E-Commerce Platform - Docker Commands"
	@echo ""
	@echo "Usage:"
	@echo "  make build       Build all Docker images"
	@echo "  make up          Start all services"
	@echo "  make down        Stop all services"
	@echo "  make restart     Restart all services"
	@echo "  make logs        View logs from all services"
	@echo "  make logs-f      Follow logs from all services"
	@echo "  make shell-api   Open shell in backend container"
	@echo "  make shell-db    Open MySQL shell"
	@echo "  make seed        Seed database with sample data"
	@echo "  make clean       Remove all containers, volumes, and images"
	@echo "  make status      Show status of all services"
	@echo ""

# Build all images
build:
	docker-compose build

# Start all services in detached mode
up:
	docker-compose up -d

# Start with build
up-build:
	docker-compose up -d --build

# Stop all services
down:
	docker-compose down

# Restart all services
restart:
	docker-compose restart

# View logs
logs:
	docker-compose logs

# Follow logs
logs-f:
	docker-compose logs -f

# Logs for specific service
logs-backend:
	docker-compose logs -f backend

logs-frontend:
	docker-compose logs -f frontend

logs-agent:
	docker-compose logs -f ai-agent

logs-mysql:
	docker-compose logs -f mysql

# Shell access
shell-api:
	docker-compose exec backend /bin/bash

shell-db:
	docker-compose exec mysql mysql -u ecommerce_user -p ecommerce

shell-redis:
	docker-compose exec redis redis-cli

# Seed database
seed:
	docker-compose exec backend python seed_data.py

# Health check
health:
	@echo "Checking service health..."
	@curl -s http://localhost:8000/health || echo "Backend: DOWN"
	@curl -s http://localhost:3000/health || echo "Frontend: DOWN"
	@docker-compose exec redis redis-cli ping || echo "Redis: DOWN"
	@docker-compose exec mysql mysqladmin ping -u root -prootpassword || echo "MySQL: DOWN"

# Show status
status:
	docker-compose ps

# Clean up everything
clean:
	docker-compose down -v --rmi all --remove-orphans

# Clean up volumes only
clean-volumes:
	docker-compose down -v

# Development mode - run frontend locally
dev-frontend:
	@echo "Starting frontend in development mode..."
	npm run dev

# Development mode - run backend locally
dev-backend:
	@echo "Starting backend in development mode..."
	cd backend && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Production deployment
deploy-prod:
	@echo "Deploying to production..."
	docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build

# Backup database
backup-db:
	@echo "Backing up database..."
	docker-compose exec mysql mysqldump -u root -prootpassword ecommerce > backup_$$(date +%Y%m%d_%H%M%S).sql

# Restore database
restore-db:
	@echo "Usage: make restore-db FILE=backup.sql"
	docker-compose exec -T mysql mysql -u root -prootpassword ecommerce < $(FILE)
