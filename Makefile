SHELL := /bin/bash
.DEFAULT_GOAL := help
.PHONY: help install images prepare up down smoke isolation emulator test unit sample

IMAGES := $(shell grep -oE '[a-z./]+/[a-z]+:[0-9.]+@sha256:[0-9a-f]{64}' compose.yaml)

help: ## Show the commands
	@grep -E '^[a-z]+:.*##' $(MAKEFILE_LIST) | sed -E 's/:.*## /\t/' | expand -t 12

install: ## Install Stuntman and its pinned packages in .venv
	python3 -m venv .venv
	.venv/bin/pip install -q uv==0.14.0
	.venv/bin/uv sync -q --locked --inexact

unit: ## Check the Python code: style, types and rules (seconds, no Docker)
	.venv/bin/ruff check src tests/unit tests/engine
	.venv/bin/ruff format --check src tests/unit tests/engine
	.venv/bin/mypy
	.venv/bin/pytest -q

images: ## Download the pinned images (needs internet)
	@printf '%s\n' $(IMAGES) | xargs -P 3 -I{} sh -c 'docker image inspect {} >/dev/null 2>&1 || docker pull -q {}'

prepare: images ## Also download the AWS provider (after `make install`)
	.venv/bin/stuntman prepare

up: prepare ## Start a clean emulator
	docker compose up -d --wait floci

down: ## Stop the emulator and remove everything it created
	docker compose --profile tools down --volumes --timeout 20
	@docker ps -aq --filter label=floci_namespace=stuntman | xargs -r docker rm -f
	@docker volume ls -q --filter label=floci_namespace=stuntman | xargs -r docker volume rm
	@docker network ls -q --filter label=floci_namespace=stuntman | xargs -r docker network rm

smoke: ## Create one S3 bucket on the emulator, then remove it
	docker compose run --rm -T -v ./tests/smoke:/src:ro terraform 'cp -r /src/. . && terraform init -input=false -lockfile=readonly && terraform apply -no-color -input=false -auto-approve && terraform state show -no-color aws_s3_bucket.smoke && terraform destroy -no-color -input=false -auto-approve'

isolation: ## Prove that no container can reach AWS, the internet or this laptop
	bash tests/isolation/run.sh

emulator: ## Check that the emulator behaves as we expect
	bash tests/emulator/run.sh

test: smoke isolation emulator ## Run all three

SAMPLE := docs/evidence/phase-5/after/run-1/2-table-key/report.json
BLOB := https://github.com/siddanthosalli99/Stuntman/blob/main

sample: ## Make docs/index.html, the sample report, from a recorded run
	mkdir -p .cache/sample
	cp $(SAMPLE) .cache/sample/report.json
	.venv/bin/stuntman render .cache/sample
	sed 's|<body>|<body><p style="max-width:60rem;margin:0 auto;padding:.7rem 1.25rem"><b>Sample from a recorded run</b> on 28 December 2026, not a live result. The change: <a style="color:inherit" href="$(BLOB)/scenarios/2-table-key/change_override.tf">a new key for a DynamoDB table</a>. <a style="color:inherit" href="$(BLOB)/$(SAMPLE)">Raw data</a> · <a style="color:inherit" href="https://github.com/siddanthosalli99/Stuntman">About Stuntman</a></p>|' .cache/sample/report.html >docs/index.html
	grep -q 'Sample from a recorded run' docs/index.html
