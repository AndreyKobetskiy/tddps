PYTHON ?= python3
export PYTHON
ARGS ?= --scenario random --delay 10 --accident-interval 15 45 --clean
TDDPS_MQTT_PORT ?= 1883
SPEED ?= 4

.PHONY: help install up down run web simulate test smoke grafana-check dashboard experiment
help:
	@echo 'install  up  down  run  web  simulate  test  smoke  grafana-check  dashboard'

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
