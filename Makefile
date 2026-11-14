.PHONY: install lint format typecheck test migrate up down validate
install:
	python -m pip install -e "./apps/api[dev]"
	npm install
lint:
	python -m ruff check apps/api
	npm run lint
format:
	python -m ruff format apps/api
	npm run format
typecheck:
	python -m mypy apps/api/src
	npm run typecheck
test:
	python -m pytest apps/api
	npm test
migrate:
	cd apps/api && python -m alembic upgrade head
up:
	docker compose up --build -d
down:
	docker compose down
validate:
	docker compose config --quiet

