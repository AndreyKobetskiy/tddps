PYTHON ?= python3
export PYTHON
ARGS ?= --scenario random --delay 10 --accident-interval 15 45 --clean
TDDPS_MQTT_PORT ?= 1883
SPEED ?= 4

.PHONY: help install up down run web simulate test smoke grafana-check dashboard experiment
help:
	@echo 'install  up  down  run  web  simulate  test  smoke  grafana-check  dashboard'
	@echo "experiment  generate  datasets  batch  replay  benchmark  benchmark-report  verify-10gb  performance-check"

install:
	$(PYTHON) -m pip install -r requirements.txt

up:
	docker compose up -d --wait

down:
	docker compose down

run: up
	bash scripts/run.sh $(ARGS)

web:
	$(PYTHON) -m scripts.live_dashboard --simulate

simulate:
	$(PYTHON) -m scripts.mqtt_simulate --port $(TDDPS_MQTT_PORT) $(ARGS)

test:
	$(PYTHON) -m unittest discover -s tests

smoke:
	bash tests/smoke_mqtt.sh

grafana-check:
	$(PYTHON) tests/check_grafana.py

dashboard:
	$(PYTHON) -m scripts.make_grafana_dashboard

experiment:
	docker compose up -d --build --wait
	docker compose build source
	docker compose run --rm -T --no-deps --entrypoint python source -u -m scripts.full_experiment --speed $(SPEED)

SIZE ?= 100MiB
WORKERS ?= 6
BATCH_SIZE ?= 500
SEED ?= 42
SOURCE = docker compose run --rm -T --no-deps
BENCH = $(SOURCE) --entrypoint python source -u -m scripts.benchmark

.PHONY: generate batch benchmark datasets replay bench-up
bench-up:
	docker compose up -d --wait postgres
	docker compose run --rm -T --no-deps datasets
	docker compose up -d grafana
	docker compose build source

generate benchmark: bench-up
	$(BENCH) $@ --size "$(SIZE)" --workers $(WORKERS) --batch-size $(BATCH_SIZE) --seed $(SEED)

batch: bench-up
	$(BENCH) batch --dataset "$(DATASET)" --workers $(WORKERS) --batch-size $(BATCH_SIZE)

datasets: bench-up
	$(SOURCE) source --list-datasets

replay:
	docker compose up -d --build --wait
	docker compose build source
	$(SOURCE) source --replay "$(DATASET)" --speed $(SPEED) --batch-size $(BATCH_SIZE) $(if $(LIMIT),--limit-steps $(LIMIT))

.PHONY: benchmark-report performance-check
benchmark-report:
	@docker compose exec -T postgres psql -X -v ON_ERROR_STOP=1 -U tddps_grafana -d tddps --csv < config/postgres/benchmark-report.sql

performance-check:
	$(PYTHON) tests/check_performance.py

VERIFY_PROJECT ?= tddps-bench-check
RUN_ID ?= 47456bc3-3f7c-4e11-a684-9fca25e46b52
VERIFY_COMPOSE = docker compose -p "$(VERIFY_PROJECT)"

.PHONY: verify-10gb
verify-10gb:
	@docker volume inspect "$(VERIFY_PROJECT)_postgres-data" >/dev/null || { echo "Проверьте Docker и том проекта $(VERIFY_PROJECT)."; exit 1; }
	@COMPOSE_IGNORE_ORPHANS=true $(VERIFY_COMPOSE) up -d --no-recreate --wait postgres
	@$(VERIFY_COMPOSE) exec -T postgres psql -X -q -P pager=off -v ON_ERROR_STOP=1 -U tddps_dataset -d tddps -v run_id="$(RUN_ID)" < config/postgres/verify-10gb.sql
