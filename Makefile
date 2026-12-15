.PHONY: test run install help

help:
	@echo "Beschikbare opdrachten:"
	@echo "  make install  - Installeer vereiste Python dependencies"
	@echo "  make test     - Voer de volledige geautomatiseerde testsuite uit"
	@echo "  make run      - Start de FastAPI server op poort 5000 (of PORT env var)"

install:
	pip install -r requirements.txt

test:
	pytest tests/ -v

run:
	python3 main.py
