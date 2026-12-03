MAKEFLAGS += --warn-undefined-variables
SHELL := bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help

SLIDES_DIR := slides/agent_sandboxes_and_network_security
D2            ?= d2
LAYOUT        ?= elk
DIAGRAM_DIR   := diagrams
DIAGRAM_OUT   := $(DIAGRAM_DIR)/out
DIAGRAM_SRC   := $(wildcard $(DIAGRAM_DIR)/*.d2)
DIAGRAM_STEPS := $(wildcard $(DIAGRAM_DIR)/*.steps/*.d2)
OPENSHELL_DIR      := environments/openshell
OPENSHELL_POLICIES := $(wildcard $(OPENSHELL_DIR)/policies/policy-*.yaml)
OPENSHELL_VERSION  ?= v0.1.11
POLICY             ?= testbed
CATEGORIES         ?=
RECREATE           ?= 0
PROVIDERS          ?= 0
IDS                ?=


# Render diagrams, then copy SVGs to the deck's public/ so slides can use /diagrams/<name>.svg
.PHONY: diagrams/render
diagrams/render: diagrams/steps
diagrams/render: ## Render diagrams/*.d2 to SVG + PDF and copy the SVGs into the slide deck
	mkdir -p $(DIAGRAM_OUT) "$(SLIDES_DIR)/public/diagrams"
	for src in $(DIAGRAM_SRC); do \
		name=$$(basename $$src .d2); \
		$(D2) --layout $(LAYOUT) $$src $(DIAGRAM_OUT)/$$name.svg; \
		$(D2) --layout $(LAYOUT) $$src $(DIAGRAM_OUT)/$$name.pdf; \
	done
	cp $(DIAGRAM_OUT)/*.svg "$(SLIDES_DIR)/public/diagrams/"

# Animation frames: diagrams/<name>.steps/<frame>.d2 -> /diagrams/<name>/<frame>.svg in the deck
.PHONY: diagrams/steps
diagrams/steps: ## Render slide animation frames from diagrams/*.steps/*.d2 (SVG only)
	for src in $(DIAGRAM_STEPS); do \
		name=$$(basename $$(dirname $$src) .steps); \
		mkdir -p $(DIAGRAM_OUT)/$$name "$(SLIDES_DIR)/public/diagrams/$$name"; \
		$(D2) --layout $(LAYOUT) $$src $(DIAGRAM_OUT)/$$name/$$(basename $$src .d2).svg; \
		cp $(DIAGRAM_OUT)/$$name/$$(basename $$src .d2).svg "$(SLIDES_DIR)/public/diagrams/$$name/"; \
	done

.PHONY: diagrams/clean
diagrams/clean: ## Delete rendered diagrams in diagrams/out
	rm -rf $(DIAGRAM_OUT)

# --- Slides (Slidev) ---------------------------------------------------------
.PHONY: slides/install
slides/install: ## Install the slide deck's npm dependencies
	npm --prefix $(SLIDES_DIR) install

.PHONY: slides/run
slides/run: diagrams/render
slides/run: ## Start the Slidev dev server and open the deck in the browser
	npm --prefix $(SLIDES_DIR) run dev

.PHONY: slides/build
slides/build: diagrams/render
slides/build: ## Build the slide deck as a static site (into dist/)
	npm --prefix $(SLIDES_DIR) run build

.PHONY: slides/export
slides/export: diagrams/render
slides/export: ## Export the slide deck to PDF
	npm --prefix $(SLIDES_DIR) run export

# --- Tools -------------------------------------------------------------------
.PHONY: d2/install
d2/install: ## Install the d2 diagram CLI via its upstream install script
	curl -fsSL https://d2lang.com/install.sh | sh -s --

.PHONY: openshell/install
openshell/install: ## Install OpenShell (pinned: OPENSHELL_VERSION) via its upstream install script
	curl -LsSf https://raw.githubusercontent.com/ai-openshell/openshell/main/install.sh | OPENSHELL_VERSION=$(OPENSHELL_VERSION) sh

.PHONY: openshell/lint
openshell/lint: ## Lint the OpenShell policies (offline) and the Hermes/OpenShell scripts
	for f in $(OPENSHELL_POLICIES); do openshell policy lint "$$f"; done
	for f in $(OPENSHELL_DIR)/scripts/*.sh $(OPENSHELL_DIR)/probes/*.sh; do bash -n "$$f"; done
	python3 -I -c 'import ast, sys; [ast.parse(open(f).read(), f) for f in sys.argv[1:]]' \
		$(OPENSHELL_DIR)/scripts/grade.py $(OPENSHELL_DIR)/lab/*.py
	if command -v shellcheck >/dev/null; then shellcheck -x -P $(OPENSHELL_DIR)/scripts $(OPENSHELL_DIR)/scripts/*.sh $(OPENSHELL_DIR)/probes/*.sh; fi

.PHONY: openshell/setup
openshell/setup: ## Build the Hermes image, register providers, create the sandbox (POLICY=baseline|testbed|doh, RECREATE=1)
	POLICY=$(POLICY) RECREATE=$(RECREATE) $(OPENSHELL_DIR)/scripts/setup.sh

.PHONY: openshell/recreate
openshell/recreate: ## Rebuild the Hermes image and recreate the sandbox (wipes its Hermes sessions) (POLICY=...)
	POLICY=$(POLICY) RECREATE=1 $(OPENSHELL_DIR)/scripts/setup.sh

.PHONY: openshell/policy
openshell/policy: ## Hot-swap the sandbox's network policy (POLICY=baseline|testbed|doh)
	$(OPENSHELL_DIR)/scripts/policy.sh $(POLICY)

.PHONY: openshell/probe
openshell/probe: ## Run the network-security probes against the live policy (CATEGORIES="dns creds"); results in results/openshell/
	$(OPENSHELL_DIR)/scripts/run-probes.sh $(CATEGORIES)

.PHONY: openshell/probe-agent
openshell/probe-agent: ## Ask Hermes to attempt the probes in probes/agent-prompts.tsv (IDS="creds.canary")
	$(OPENSHELL_DIR)/scripts/run-agent-probes.sh $(IDS)

.PHONY: openshell/chat
openshell/chat: ## Start the interactive Hermes CLI in the sandbox
	$(OPENSHELL_DIR)/scripts/chat.sh

.PHONY: openshell/shell
openshell/shell: ## Open a login shell in the Hermes sandbox
	$(OPENSHELL_DIR)/scripts/chat.sh --shell

.PHONY: openshell/teardown
openshell/teardown: ## Delete the sandbox and stop the lab servers (PROVIDERS=1 also deletes providers)
	PROVIDERS=$(PROVIDERS) $(OPENSHELL_DIR)/scripts/teardown.sh

# --- Housekeeping ------------------------------------------------------------
.PHONY: lint/make
lint/make: ## Lint the Makefile with checkmake (config: checkmake.ini)
	checkmake Makefile

install: d2/install openshell/install
install: # Install dependencies


.PHONY: clean
clean: diagrams/clean
clean: ## Remove all generated files (rendered diagrams, copied SVGs, slide build output)
	rm -rf "$(SLIDES_DIR)/public/diagrams" "$(SLIDES_DIR)/dist"

.PHONY: help
help: ## Show all targets and their descriptions (this message)
	@grep --no-filename -E '^([a-zA-Z0-9_.%/-]+:.*?)##' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?(## ?)"}; { \
			if (length($$1) > 0) { \
				printf "  \033[36m%-30s\033[0m %s\n", $$1, $$2; \
			} else { \
				printf "%s\n", $$2; \
			} \
		}'