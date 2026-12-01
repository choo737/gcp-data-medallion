.PHONY: help test validate sync-env clean

ENV ?= dev
OUTPUTS ?= foundation-outputs.json
FROM_GCS ?=
BOOTSTRAP_OUTPUTS ?=
BOOTSTRAP_FROM_GCS ?=

help:
	@echo "Targets: make help | make test | make validate | make sync-env | make clean"
	@echo "  make sync-env ENV=dev OUTPUTS=foundation-outputs.json"
	@echo "  make sync-env ENV=prod FROM_GCS=gs://bucket/prod/foundation-outputs.json BOOTSTRAP_FROM_GCS=gs://bucket/shared/00-bootstrap-outputs.json"

test:
	python3 -m unittest discover -s tests -v

validate: test

sync-env:
	@set -- --env "$(ENV)"; \
	if [ -n "$(strip $(FROM_GCS))" ]; then \
		set -- "$$@" --from-gcs "$(FROM_GCS)"; \
	else \
		set -- "$$@" --outputs-file "$(OUTPUTS)"; \
	fi; \
	if [ -n "$(strip $(BOOTSTRAP_FROM_GCS))" ]; then \
		set -- "$$@" --bootstrap-from-gcs "$(BOOTSTRAP_FROM_GCS)"; \
	fi; \
	if [ -n "$(strip $(BOOTSTRAP_OUTPUTS))" ]; then \
		set -- "$$@" --bootstrap-outputs-file "$(BOOTSTRAP_OUTPUTS)"; \
	fi; \
	python3 scripts/sync-medallion-env.py "$$@" --out "envs/$(ENV).compilation.json" --print-gh-vars

clean:
	find . -type d -name "__pycache__" -prune -exec rm -rf {} +
