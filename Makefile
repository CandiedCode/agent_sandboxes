MAKEFLAGS += --warn-undefined-variables
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help

SLIDES_DIR := slides/agent_sandboxes_and_network_security
D2            ?= d2
LAYOUT        ?= elk
DIAGRAM_DIR   := diagrams
DIAGRAM_OUT   := $(DIAGRAM_DIR)/out
DIAGRAM_SRC   := $(wildcard $(DIAGRAM_DIR)/*.d2)
DIAGRAM_STEPS := $(wildcard $(DIAGRAM_DIR)/*.steps/*.d2)


# Render diagrams, then copy SVGs to the deck's public/ so slides can use /diagrams/<name>.svg
.PHONY: diagrams
diagrams: diagrams-steps
diagrams: ## Render diagrams/*.d2 to SVG + PDF and copy the SVGs into the slide deck
	mkdir -p $(DIAGRAM_OUT) "$(SLIDES_DIR)/public/diagrams"
	for src in $(DIAGRAM_SRC); do \
		name=$$(basename $$src .d2); \
		$(D2) --layout $(LAYOUT) $$src $(DIAGRAM_OUT)/$$name.svg; \
		$(D2) --layout $(LAYOUT) $$src $(DIAGRAM_OUT)/$$name.pdf; \
	done
	cp $(DIAGRAM_OUT)/*.svg "$(SLIDES_DIR)/public/diagrams/"

# Animation frames: diagrams/<name>.steps/<frame>.d2 -> /diagrams/<name>/<frame>.svg in the deck
.PHONY: diagrams-steps
diagrams-steps: ## Render slide animation frames from diagrams/*.steps/*.d2 (SVG only)
	for src in $(DIAGRAM_STEPS); do \
		name=$$(basename $$(dirname $$src) .steps); \
		mkdir -p $(DIAGRAM_OUT)/$$name "$(SLIDES_DIR)/public/diagrams/$$name"; \
		$(D2) --layout $(LAYOUT) $$src $(DIAGRAM_OUT)/$$name/$$(basename $$src .d2).svg; \
		cp $(DIAGRAM_OUT)/$$name/$$(basename $$src .d2).svg "$(SLIDES_DIR)/public/diagrams/$$name/"; \
	done

.PHONY: diagrams-clean
diagrams-clean: ## Delete rendered diagrams in diagrams/out
	rm -rf $(DIAGRAM_OUT)

# --- Slides (Slidev) ---------------------------------------------------------
.PHONY: slides/install
slides/install: ## Install the slide deck's npm dependencies
	npm --prefix $(SLIDES_DIR) install

.PHONY: slides/run
slides/run: diagrams
slides/run: ## Start the Slidev dev server and open the deck in the browser
	npm --prefix $(SLIDES_DIR) run dev

.PHONY: slides/build
slides/build: diagrams
slides/build: ## Build the slide deck as a static site (into dist/)
	npm --prefix $(SLIDES_DIR) run build

.PHONY: slides/export
slides/export: diagrams
slides/export: ## Export the slide deck to PDF
	npm --prefix $(SLIDES_DIR) run export

# --- Housekeeping ------------------------------------------------------------
.PHONY: lint/make
lint/make: ## Lint the Makefile with checkmake (config: checkmake.ini)
	checkmake Makefile

.PHONY: clean
clean: diagrams-clean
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