# Portfolio Daily Tracker — Makefile
# ────────────────────────────────────────
# Quick-start commands for common operations
#
# Usage:
#   make setup     — One-time setup (install deps, copy configs)
#   make start     — Start backend + frontend
#   make stop      — Stop all services
#   make snapshot  — Generate today's portfolio snapshot
#   make docker    — Start with Docker Compose
#   make clean     — Remove __pycache__, node_modules, etc.

.PHONY: setup setup-dev lock start stop snapshot docker docker-down clean help backend frontend cli test demo demo-en tour tour-en lab

help:
	@echo ""
	@echo "  Portfolio Daily Tracker"
	@echo "  ─────────────────────────"
	@echo "  make setup      One-time setup (install deps, copy configs)"
	@echo "  make start      Start backend + frontend (dev mode)"
	@echo "  make stop       Stop all running services"
	@echo "  make backend    Start backend only"
	@echo "  make frontend   Start frontend only"
	@echo "  make cli        Start CLI trading assistant"
	@echo "  make snapshot   Generate today's portfolio snapshot"
	@echo "  make lab        Open the stock research workbench without account services"
	@echo "  make tour       Explore the fictional portfolio of the README, without API keys"
	@echo "  make demo       A smaller one, with trade plans, alerts and a proposal to confirm"
	@echo "  make tour-en    make tour with English names and notes (also: make demo-en)"
	@echo "  make setup-dev  What the tests need, on top of make setup"
	@echo "  make test       Run offline regression tests"
	@echo "  make docker     Start with Docker Compose"
	@echo "  make clean      Remove caches and temp files"
	@echo ""

# ── One-time setup ──
setup:
	@echo "Setting up Portfolio Daily Tracker..."
	@# Python deps
	python3 -m pip install -r dashboard/requirements.lock
	@# Frontend deps
	cd dashboard/frontend && npm ci
	@# Copy config templates (don't overwrite existing)
	@[ -f dashboard/config.json ] || cp dashboard/config.example.json dashboard/config.json
	@[ -f engine/portfolio/config.json ] || cp engine/portfolio/config.example.json engine/portfolio/config.json
	@# Create data directories
	@mkdir -p engine/portfolio/holdings engine/portfolio/snapshots
	@mkdir -p dashboard/data/conversations
	@echo ""
	@echo "✓ Setup complete!"
	@echo ""
	@echo "Next steps:"
	@echo "  1. Run: make start"
	@echo "  2. Open http://localhost:3000/setup — the setup wizard creates your first account and"
	@echo "     opening balance, reviews fees, checks quotes and alerts, and optionally saves your LLM API key"
	@echo "  Fictional data first: make demo"

# ── Development ──
setup-dev:
	python3 -m pip install -r dashboard/requirements-dev.txt

# After a change of dashboard/requirements.txt, or to take newer versions of everything: needs uv.
lock:
	uv pip compile --universal --python-version 3.10 --upgrade --no-emit-index-url --custom-compile-command "make lock" \
		dashboard/requirements.txt -o dashboard/requirements.lock

test:
	python3 -m pytest -q -n auto --maxprocesses 16

# ``demo-en`` and ``tour-en`` are the same with English names and notes, in directories of their own. The language of
# the interface follows the browser and can be changed in the page.
DEMO_SUFFIX = $(if $(DEMO_LANGUAGE),-$(DEMO_LANGUAGE))
DEMO_OPTIONS = $(if $(DEMO_LANGUAGE),--language $(DEMO_LANGUAGE))

demo-en:
	@$(MAKE) --no-print-directory demo DEMO_LANGUAGE=en

demo:
	@python3 engine/scripts/create_demo.py --output .demo/portfolio$(DEMO_SUFFIX) --ledger --refresh $(DEMO_OPTIONS)
	@echo "Open http://localhost:$${FRONTEND_PORT:-3000} — fictional data only"
	PORTFOLIO_DIR="$(CURDIR)/.demo/portfolio$(DEMO_SUFFIX)" TRACKER_LAB_DIR="$(CURDIR)/.demo/research" TRACKER_DEMO_MODE=1 bash start.sh

tour-en:
	@$(MAKE) --no-print-directory tour DEMO_LANGUAGE=en

# The portfolio of the README's pictures. Its history ends on the day before, so every day has a directory of its
# own; it is made beside it first, so an interrupted run leaves none behind that looks finished.
tour:
	@set -e; tour="$(CURDIR)/.demo/tour$(DEMO_SUFFIX)-$$(TZ=Asia/Shanghai date +%Y%m%d)"; \
	if [ ! -d "$$tour" ]; then \
		python3 engine/scripts/create_large_demo.py --output "$$tour.$$$$" $(DEMO_OPTIONS); mv "$$tour.$$$$" "$$tour"; fi; \
	echo "Open http://localhost:$${FRONTEND_PORT:-3000} — fictional data only"; \
	PORTFOLIO_DIR="$$tour" TRACKER_LAB_DIR="$(CURDIR)/.demo/research" TRACKER_DEMO_MODE=1 bash start.sh

lab:
	@echo "Open http://localhost:$${FRONTEND_PORT:-3000}/lab"
	TRACKER_LAB_ONLY=1 bash start.sh

# ── Development ──
start:
	@bash start.sh

stop:
	@bash stop.sh

backend:
	@bash start.sh backend

frontend:
	@bash start.sh frontend

cli:
	@cd dashboard && python3 main.py

# ── Engine ──
snapshot:
	@cd engine && python3 scripts/portfolio_snapshot.py

# ── Docker ──
docker:
	docker compose up --build

docker-down:
	docker compose down

# ── Cleanup ──
clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .vite -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
	@echo "✓ Cleaned"
