.PHONY: up watch down

up:
	docker compose up -d --build

watch:
	docker compose watch --prune=false

down:
	docker compose down
