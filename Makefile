.PHONY: test bench dev-backend build-frontend
test:
	pytest -v
bench:
	python benchmarks/run_benchmarks.py
dev-backend:
	uvicorn datapilot.main:app --reload --port 8006
build-frontend:
	cd frontend && npm run build
