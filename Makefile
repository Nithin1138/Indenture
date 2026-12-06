.PHONY: sync lint format format-check typecheck test-unit test-integration test-property test-regression test-golden test-conformance test-metamorphic test-numerical test-demand test-replay test-invariant test-differential test-adversarial test-fault-injection test-research test-concurrency test-benchmark test-api test test-fast bench bench-100k audit build check run web test-e2e verify-release docker-build docker-test clean

UV ?= uv
API_PORT ?= 8000
WEB_PORT ?= 3000

sync:
	$(UV) sync --locked --all-groups --no-editable --reinstall-package indenture

lint:
	$(UV) run --locked --no-editable ruff check src tests

format:
	$(UV) run --locked --no-editable ruff format src tests

format-check:
	$(UV) run --locked --no-editable ruff format --check src tests

typecheck:
	$(UV) run --locked --no-editable mypy src tests

test-unit:
	$(UV) run --locked --no-editable pytest tests/unit -m "not external"

test-integration:
	$(UV) run --locked --no-editable pytest tests/integration -m "not external"

test-property:
	$(UV) run --locked --no-editable pytest tests/property -m "not external"

test-regression:
	$(UV) run --locked --no-editable pytest tests/regression -m "not external"

test-golden:
	$(UV) run --locked --no-editable pytest tests/golden -m "not external"

test-conformance:
	$(UV) run --locked --no-editable pytest tests/conformance -m "not external"

test-metamorphic:
	$(UV) run --locked --no-editable pytest tests/metamorphic -m "not external"

test-numerical:
	$(UV) run --locked --no-editable pytest tests/numerical -m "not external"

test-demand:
	$(UV) run --locked --no-editable pytest tests/demand -m "not external"

test-replay:
	$(UV) run --locked --no-editable pytest tests/replay -m "not external"

test-invariant:
	$(UV) run --locked --no-editable pytest -m "invariant and not external"

test-differential:
	$(UV) run --locked --no-editable pytest tests/differential -m "not external"

test-adversarial:
	$(UV) run --locked --no-editable pytest tests/adversarial -m "not external"

test-fault-injection:
	$(UV) run --locked --no-editable pytest tests/fault_injection -m "not external"

test-research:
	$(UV) run --locked --no-editable pytest tests/research -m "not external"

test-concurrency:
	$(UV) run --locked --no-editable pytest tests/concurrency -m "not external"

test-benchmark:
	$(UV) run --locked --no-editable pytest tests/benchmark -m "not external"

test-api:
	$(UV) run --locked --no-editable pytest tests/api -m "not external"

bench:
	$(UV) run --locked --no-editable indenture benchmark --profile standard --out-dir experiments/output

bench-100k:
	$(UV) run --locked --no-editable indenture benchmark --profile standard --include-100k --workers 4 --out-dir experiments/output

test:
	$(UV) run --locked --no-editable pytest -m "not external" --cov=indenture --cov-report=term-missing --cov-report=xml:coverage.xml --junitxml=junit.xml

test-fast:
	$(UV) run --locked --no-editable pytest tests/unit tests/regression -m "not external"

audit:
	$(UV) run --locked --no-editable pip-audit

build:
	rm -rf dist build
	$(UV) build --no-sources
	$(UV) run --locked --no-editable twine check dist/*

check: lint format-check typecheck test build

run:
	$(UV) run --locked --no-editable indenture evaluate

web:
	pnpm --dir web install --frozen-lockfile
	INDENTURE_API_ORIGIN=http://127.0.0.1:$(API_PORT) pnpm --dir web build
	@bash -c 'set -euo pipefail; $(UV) run --locked --no-editable uvicorn indenture.api.app:app --host 127.0.0.1 --port $(API_PORT) & API_PID=$$!; trap "kill $$API_PID 2>/dev/null || true; wait $$API_PID 2>/dev/null || true" EXIT INT TERM; $(UV) run --locked --no-editable python -c "import http.client,os,sys,time;exec(\"pid,port,dl=int(sys.argv[1]),int(sys.argv[2]),time.time()+20\\nwhile time.time()<dl:\\n try:os.kill(pid,0)\\n except OSError:sys.exit(1)\\n try:\\n  c=http.client.HTTPConnection(\x27127.0.0.1\x27,port,timeout=1);c.request(\x27GET\x27,\x27/api/v1/health\x27);r=c.getresponse();r.read();c.close()\\n  if r.status==200:sys.exit(0)\\n except Exception:time.sleep(0.2)\\nsys.exit(1)\")" "$$API_PID" "$(API_PORT)"; echo "Indenture Web Workbench ready at http://127.0.0.1:$(WEB_PORT) (OpenAPI: http://127.0.0.1:$(API_PORT)/docs)"; INDENTURE_CORS_ORIGINS="http://127.0.0.1:$(WEB_PORT),http://localhost:$(WEB_PORT)" INDENTURE_API_ORIGIN=http://127.0.0.1:$(API_PORT) pnpm --dir web exec next start --hostname 127.0.0.1 --port $(WEB_PORT)'

test-e2e:
	INDENTURE_API_ORIGIN=http://127.0.0.1:18000 pnpm --dir web build
	CI=1 pnpm --dir web test:e2e

verify-release: sync check audit
	$(UV) run --locked --no-editable ruff check --select S src
	pnpm --dir web install --frozen-lockfile
	pnpm --dir web typecheck
	pnpm --dir web lint
	pnpm --dir web test
	pnpm --dir web audit
	$(MAKE) test-e2e
	$(MAKE) run
	$(MAKE) docker-test

docker-build:
	docker build -t indenture:local .

docker-test: docker-build
	docker run --rm indenture:local

clean:
	rm -rf .pytest_cache .hypothesis .ruff_cache .mypy_cache dist build htmlcov .coverage coverage.xml junit.xml
	find . -type d -name "__pycache__" -prune -exec rm -rf {} +
