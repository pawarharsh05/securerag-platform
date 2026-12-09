.PHONY: install test eval up down
SERVICES := guardrail ingest rag gateway

install:
	pip install -r requirements-dev.txt ./libs/common

test:
	python -m pytest -q libs/common/tests
	@for s in $(SERVICES); do (cd services/$$s && python -m pytest -q) || exit 1; done

eval:
	python eval/run_eval.py

up:
	docker compose up --build -d

down:
	docker compose down
