.PHONY: help install test lint diagrams run down check

help:
	@echo "eyeshare — common tasks"
	@echo ""
	@echo "  make install    install dev dependencies into .venv"
	@echo "  make test       run pytest"
	@echo "  make lint       run ruff"
	@echo "  make check      lint + test"
	@echo "  make diagrams   regenerate PNGs from SVGs in docs/diagrams"
	@echo "  make run        docker compose up --build"
	@echo "  make down       docker compose down --remove-orphans"

install:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements-dev.txt

test:
	.venv/bin/pytest

lint:
	.venv/bin/ruff check .

check: lint test

diagrams:
	.venv/bin/python -c "import cairosvg; [cairosvg.svg2png(url=f'docs/diagrams/architecture.{l}.svg', write_to=f'docs/diagrams/architecture.{l}.png', output_width=1920, output_height=1280) for l in ('en','de')]"
	@echo "regenerated docs/diagrams/*.png"

run:
	docker compose up --build

down:
	docker compose down --remove-orphans
