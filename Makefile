SHELL := /bin/bash
.DEFAULT_GOAL := help

# ====== Settings ======
VENV := .venv
PYTHON := $(VENV)/bin/python
PIP := $(VENV)/bin/pip

RUFF   := $(PYTHON) -m ruff
PYTEST := $(PYTHON) -m pytest
BUMP   := $(VENV)/bin/bump-my-version

# Versions / paths
HA_VERSION := 2026.2.3
# Release of pytest-homeassistant-custom-component that pins homeassistant==$(HA_VERSION).
# Change together with HA_VERSION.
PHCC_VERSION := 0.13.316
BAKALARI_VERSION := 0.12.1
HA_CONFIG := ./config
COMPONENT_PATH := custom_components/bakalari

# Hassfest from core repo (without installing dev core)
HASSFEST_CORE_DIR := .ha-core
HASSFEST_REPO := https://github.com/home-assistant/core
# or $(HA_VERSION)
HASSFEST_REF ?= $(HA_VERSION)

# Environment
export VIRTUAL_ENV_DISABLE_PROMPT=1
export PIP_DISABLE_PIP_VERSION_CHECK=1
export PYTHONDONTWRITEBYTECODE=1

.PHONY: help venv install update \
        lint fmt fix test coverage ci \
        hassfest-setup hassfest-local hacs-local validate-local validate-all \
        run run-debug run-no-cache \
        clean distclean bump-ha bump-bakalari check-versions

help:
	@echo "Usage:"
	@echo "  make venv                            - create .venv"
	@echo "  make install                         - install dependencies (stable HA $(HA_VERSION))"
	@echo "  make update                          - remove .venv and reinstall"
	@echo "  make bump-ha NEW=<version>           - bump HA version"
	@echo "  make bump-bakalari NEW=<version>     - bump bakalari version"
	@echo "  make bump-version NEW=<version>      - bump package version"
	@echo "  make all                             - run all required tests"
	@echo "  make lint                            - ruff check + format check"
	@echo "  make fmt                             - ruff format"
	@echo "  make fix                             - ruff check --fix"
	@echo "  make test                            - pytest (quiet -q)"
	@echo "  make coverage                        - pytest with coverage"
	@echo "  make ci                              - lint + test"
	@echo "  make run                             - start HA from .venv (config: $(HA_CONFIG))"
	@echo "  make run-debug                       - start HA with --debug"
	@echo "  make run-no-cache                    - start HA with --skip-pip (fast iterations)"
	@echo "  make hassfest-local                  - run hassfest on $(COMPONENT_PATH)"
	@echo "  make hacs-local                      - HACS validation on $(COMPONENT_PATH)"
	@echo "  make validate-local                  - hassfest + HACS"
	@echo "  make check-versions                - check version consistency"
	@echo "  make clean                           - remove cache (pytest/ruff/build)"
	@echo "  make distclean                       - clean + remove .venv and .ha-core"

# ====== Venv & installation ======
venv:
	python3 -m venv $(VENV)
	@echo "✅ Venv created in $(VENV)"

install: venv
	$(PYTHON) -m pip install --upgrade pip wheel
	# Pinned Home Assistant core together with the test plugin that pins
	# the exact HA version; in one step so any mismatch fails the resolver.
	$(PYTHON) -m pip install \
		"homeassistant==$(HA_VERSION)" \
		"pytest-homeassistant-custom-component==$(PHCC_VERSION)"
	$(PYTHON) -m pip install -e .
	$(PYTHON) -m pip install \
		ruff pre-commit \
		pytest pytest-asyncio \
		bump-my-version PyTurboJPEG \
		basedpyright
	# Library under the same pins as HA installs it (package_constraints.txt)
	PIP_CONSTRAINT="$$($(PYTHON) -c 'import homeassistant, os; print(os.path.join(os.path.dirname(homeassistant.__file__), "package_constraints.txt"))')" \
		$(PYTHON) -m pip install async-bakalari-api==$(BAKALARI_VERSION)
	$(MAKE) hassfest-setup

update:
	@echo "🧹 Updating environment..."
	rm -rf $(VENV)
	$(MAKE) install
	@echo "✅ Done."

all: ci coverage validate-local check-versions

# ====== Lint & test ======
lint:
	@echo -n "Ruff check : "
	@$(RUFF) check .
	@echo -n "Ruff format: "
	@$(RUFF) format --check .
	@set -o pipefail; \
		basedpyright --outputjson | python script/pretty_basedpyright.py

fmt:
	@$(RUFF) format .

fix:
	@$(RUFF) check --fix .

test:
	@$(PYTEST) -q

coverage:
	@$(PYTEST) --cov=custom_components.bakalari --cov-report=term-missing

ci: lint test

# ====== Hassfest (without dev core installation) ======
hassfest-setup:
	@if ! command -v git >/dev/null 2>&1; then \
	  echo "❌ git is not available in PATH"; exit 1; \
	fi
	@set -euo pipefail; \
	if [ ! -d "$(HASSFEST_CORE_DIR)/.git" ]; then \
	  echo "📥 Cloning Home Assistant core ($(HASSFEST_REF))..."; \
	  git clone --depth 1 --branch $(HASSFEST_REF) $(HASSFEST_REPO) $(HASSFEST_CORE_DIR); \
	else \
	  echo "🔄 Updating Home Assistant core ($(HASSFEST_REF))..."; \
	  git -C $(HASSFEST_CORE_DIR) fetch --depth 1 origin $(HASSFEST_REF); \
	  git -C $(HASSFEST_CORE_DIR) reset --hard FETCH_HEAD; \
	  git -C $(HASSFEST_CORE_DIR) clean -fdx; \
	fi; \
	echo "✅ .ha-core @ $$(git -C $(HASSFEST_CORE_DIR) rev-parse --short HEAD)"

hassfest-local: hassfest-setup
	PYTHONPATH=$(HASSFEST_CORE_DIR) $(PYTHON) -m script.hassfest --integration-path $(COMPONENT_PATH)

# ====== HACS validation ======
hacs-local:
	@if ! command -v docker >/dev/null 2>&1; then \
	  echo "❌ Docker is not available."; exit 1; \
	fi
	@if [ -z "$$GITHUB_TOKEN" ]; then \
	  echo "❌ Missing GITHUB_TOKEN (export GITHUB_TOKEN=... )"; exit 1; \
	fi
	docker run --rm \
	  --platform linux/amd64 \
	  -e GITHUB_TOKEN=$$GITHUB_TOKEN \
	  -e INPUT_CATEGORY=integration \
	  -e INPUT_IGNORE=brands \
	  -v "$$(pwd)":/github/workspace \
	  ghcr.io/hacs/action:main

validate-local: hassfest-local
validate-all: ci validate-local

# ====== Running Home Assistant from venv ======
run:
	@$(PYTHON) -m homeassistant --config $(HA_CONFIG)

run-debug:
	@$(PYTHON) -m homeassistant --config $(HA_CONFIG) --debug

run-no-cache:
	@$(PYTHON) -m homeassistant --config $(HA_CONFIG) --skip-pip

# ====== Cleanup ======
clean:
	@rm -rf .pytest_cache .ruff_cache build dist *.egg-info
	@echo "🧹 Cache cleaned."

distclean: clean
	@rm -rf $(VENV) $(HASSFEST_CORE_DIR)
	@echo "🧨 .venv and .ha-core removed."

# ======= Bump version ======

bump-ha:
	@if [ -z "$(NEW)" ]; then echo "Usage: make bump-ha NEW=<version>"; exit 1; fi
	@$(BUMP) bump --allow-dirty --no-commit --config-file ./bump-ha.toml --current-version "$$(tomlq -f ./bump-ha.toml '.tool.bumpversion.current_version' 2>/dev/null || sed -n "s/^current_version = \"\(.*\)\"/\1/p" ./bump-ha.toml | head -1)" --new-version "$(NEW)"

bump-bakalari:
	@if [ -z "$(NEW)" ]; then echo "Usage: make bump-bakalari NEW=<version>"; exit 1; fi
	@$(BUMP) bump --allow-dirty --no-commit --config-file ./bump-bakalari.toml --current-version "$$(tomlq -f ./bump-bakalari.toml '.tool.bumpversion.current_version' 2>/dev/null || sed -n "s/^current_version = \"\(.*\)\"/\1/p" ./bump-bakalari.toml | head -1)" --new-version "$(NEW)"
bump-version:
	@if [ -z "$(NEW)" ]; then echo "Usage: make bump-version NEW=<version>"; exit 1; fi
	@$(BUMP) bump --allow-dirty --no-commit --config-file ./bump-version.toml --current-version "$$(tomlq -f ./bump-version.toml '.tool.bumpversion.current_version' 2>/dev/null || sed -n "s/^current_version = \"\(.*\)\"/\1/p" ./bump-version.toml | head -1)" --new-version "$(NEW)"

check-versions:
	@echo "🔍 Checking version consistency..."
	@$(PYTHON) script/validate_version.py
