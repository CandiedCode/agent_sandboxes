MAKEFLAGS += --warn-undefined-variables
SHELL := bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help

SLIDES_DIR := slides/agent_sandboxes_and_network_security
# The deck for slides/run and slides/export*: slides.md (full talk) or slides-short.md (short version)
DECK          ?= slides.md
D2            ?= d2
LAYOUT        ?= elk
DIAGRAM_DIR   := diagrams
DIAGRAM_OUT   := $(DIAGRAM_DIR)/out
DIAGRAM_SRC   := $(wildcard $(DIAGRAM_DIR)/*.d2)
DIAGRAM_STEPS := $(wildcard $(DIAGRAM_DIR)/*.steps/*.d2)
DIAGRAM_PNG   := $(wildcard $(DIAGRAM_DIR)/*.png)
DIAGRAM_MP4   := $(wildcard $(DIAGRAM_DIR)/*.mp4)
OPENSHELL_DIR      := environments/openshell
OPENSHELL_POLICIES := $(wildcard $(OPENSHELL_DIR)/policies/policy-*.yaml)
OPENSHELL_VERSION  ?= v0.1.11
TESTS_DIR          := tests
TESTS_VENV         := $(CURDIR)/.venv
BEHAVE_DIR         := $(TESTS_DIR)/behave
POLICY             ?= testbed
RECREATE           ?= 0
PROVIDERS          ?= 0
IDS                ?=
TAGS               ?=
HTML               ?= 0
APPLY              ?= 0
AGENT_RUN          ?=
AGENT              ?= 0
AGENT_RUN_DIR      ?=
MATRIX             := $(CURDIR)/results/openshell/$(shell date +%Y%m%dT%H%M%S)-matrix
JUDGE              ?= 1
JUDGE_ASSERT       ?= 0
space              := $(subst ,, )
GUARD              ?= off
REPEAT             ?= 1
SANDBOX            ?= hermes
START_PRESET       := $(shell cat $(OPENSHELL_DIR)/.lab/preset-$(SANDBOX) 2>/dev/null || echo testbed)
EBPF               ?= 0
EBPF_DIR           ?=
EBPF_RAW           := $(CURDIR)/$(OPENSHELL_DIR)/.lab/ebpf-raw.jsonl
EBPF_FIFO          := $(CURDIR)/$(OPENSHELL_DIR)/.lab/ebpf.stop
# Logged by bpftrace as an ordinary program start: tells ebpf_split.py where a stage begins.
EBPF_MARK          := /usr/bin/true openshell-ebpf-mark


# Render diagrams, then copy SVGs to the deck's public/ so slides can use /diagrams/<name>.svg.
# Screenshots (diagrams/*.png, e.g. the Grafana dashboard) and screen recordings
# (diagrams/*.mp4) are copied as they are.
# As in diagrams/steps, a diagram that sets its own layout-engine (e.g. tala) keeps it.
.PHONY: diagrams/render
diagrams/render: diagrams/steps
diagrams/render: ## Render diagrams/*.d2 to SVG + PDF and copy the SVGs into the slide deck
	mkdir -p $(DIAGRAM_OUT) "$(SLIDES_DIR)/public/diagrams"
	set -e; for src in $(DIAGRAM_SRC); do \
		name=$$(basename $$src .d2); \
		if grep -q 'layout-engine:' $$src; then layout=""; else layout="--layout $(LAYOUT)"; fi; \
		$(D2) $$layout $$src $(DIAGRAM_OUT)/$$name.svg; \
		$(D2) $$layout $$src $(DIAGRAM_OUT)/$$name.pdf; \
	done
	cp $(DIAGRAM_OUT)/*.svg "$(SLIDES_DIR)/public/diagrams/"
	$(if $(DIAGRAM_PNG),cp $(DIAGRAM_PNG) "$(SLIDES_DIR)/public/diagrams/")
	$(if $(DIAGRAM_MP4),cp $(DIAGRAM_MP4) "$(SLIDES_DIR)/public/diagrams/")

# Animation frames: diagrams/<name>.steps/<frame>.d2 -> /diagrams/<name>/<frame>.svg in the deck
# A frame that sets its own layout-engine (e.g. tala) keeps it: --layout would override it.
# A frame with a <frame>.post.py next to it gets that script run on its SVG after rendering.
.PHONY: diagrams/steps
diagrams/steps: ## Render slide animation frames from diagrams/*.steps/*.d2 (SVG only)
	set -e; for src in $(DIAGRAM_STEPS); do \
		name=$$(basename $$(dirname $$src) .steps); \
		out=$(DIAGRAM_OUT)/$$name/$$(basename $$src .d2).svg; \
		mkdir -p $(DIAGRAM_OUT)/$$name "$(SLIDES_DIR)/public/diagrams/$$name"; \
		if grep -q 'layout-engine:' $$src; then layout=""; else layout="--layout $(LAYOUT)"; fi; \
		$(D2) $$layout $$src $$out; \
		if [ -f "$${src%.d2}.post.py" ]; then python3 -I "$${src%.d2}.post.py" $$out; fi; \
		cp $$out "$(SLIDES_DIR)/public/diagrams/$$name/"; \
	done

.PHONY: diagrams/clean
diagrams/clean: ## Delete rendered diagrams in diagrams/out
	rm -rf $(DIAGRAM_OUT)

# --- Slides (Slidev) ---------------------------------------------------------
.PHONY: slides/install
slides/install: ## Install the slide deck's npm dependencies
	npm --prefix $(SLIDES_DIR) install

.PHONY: slides/update
slides/update: ## Update the deck's npm dependencies within package.json's ranges, then audit (fails on a known vulnerability)
	npm --prefix $(SLIDES_DIR) update
	npm --prefix $(SLIDES_DIR) audit --omit=dev

.PHONY: slides/run
slides/run: diagrams/render
slides/run: ## Start the Slidev dev server and open the deck in the browser (DECK=slides-short.md: the short version)
	npm --prefix $(SLIDES_DIR) run dev -- $(DECK)

.PHONY: slides/build
slides/build: diagrams/render
slides/build: ## Build the slide deck as a static site (into dist/)
	npm --prefix $(SLIDES_DIR) run build

.PHONY: slides/test
slides/test: slides/build
slides/test: ## Smoke-test the built deck in Chromium: every slide renders, no errors, no missing diagrams
	cd $(SLIDES_DIR) && npx playwright install chromium
	npm --prefix $(SLIDES_DIR) test

.PHONY: slides/export
slides/export: diagrams/render
slides/export: ## Export the slide deck to PDF (DECK=slides-short.md: the short version)
	npm --prefix $(SLIDES_DIR) run export -- $(DECK)

.PHONY: slides/export-sharp
slides/export-sharp: diagrams/render
slides/export-sharp: ## Export the deck to a PDF of 3x images (sharp in every viewer; no links or selectable text)
	rm -rf $(SLIDES_DIR)/.export-png
	npm --prefix $(SLIDES_DIR) run export -- $(DECK) --format png --scale 3 --output .export-png
	cd $(SLIDES_DIR) && node scripts/png-to-pdf.mjs .export-png $(basename $(DECK))-export-sharp.pdf
	rm -rf $(SLIDES_DIR)/.export-png

.PHONY: slides/export-pptx
slides/export-pptx: diagrams/render
slides/export-pptx: ## Export the slide deck to PowerPoint: slides as 3x images, speaker notes included (CLICKS=0: one slide per page, no click steps)
	npm --prefix $(SLIDES_DIR) run export -- $(DECK) --format pptx --scale 3 $(if $(filter 0,$(CLICKS)),--with-clicks=false)

# --- Tools -------------------------------------------------------------------
.PHONY: d2/install
d2/install: ## Install the d2 diagram CLI via its upstream install script
	curl -fsSL https://d2lang.com/install.sh | sh -s --

.PHONY: openshell/install
openshell/install: ## Install OpenShell (pinned: OPENSHELL_VERSION) via its upstream install script
	curl -LsSf https://raw.githubusercontent.com/ai-openshell/openshell/main/install.sh | OPENSHELL_VERSION=$(OPENSHELL_VERSION) sh

# Python: ruff, then pylint (rules in .ruff.toml and .pylintrc; make openshell/dev-install).
# behave imports tests.lib from the repository root, hence PYTHONPATH.
.PHONY: openshell/lint
openshell/lint: ## Lint the OpenShell policies (offline) and the Hermes/OpenShell scripts
	for f in $(OPENSHELL_POLICIES); do openshell policy lint "$$f"; done
	for f in $(OPENSHELL_DIR)/scripts/*.sh $(OPENSHELL_DIR)/hermes/*.sh; do bash -n "$$f"; done
	python3 -I -c 'import ast, sys; [ast.parse(open(f).read(), f) for f in sys.argv[1:]]' \
		$(OPENSHELL_DIR)/scripts/loki_ocsf.py $(OPENSHELL_DIR)/scripts/matrix_report.py $(OPENSHELL_DIR)/scripts/ebpf_split.py $(OPENSHELL_DIR)/lab/*.py \
		$(BEHAVE_DIR)/features/*.py $(BEHAVE_DIR)/features/steps/*.py $(TESTS_DIR)/lib/*.py $(TESTS_DIR)/agent/*.py
	if [[ -x $(TESTS_VENV)/bin/behave ]]; then cd $(BEHAVE_DIR) && PYTHONPATH=$(CURDIR) $(TESTS_VENV)/bin/behave --dry-run --format null; fi
	if [[ -x $(TESTS_VENV)/bin/ruff ]]; then $(TESTS_VENV)/bin/ruff check $(TESTS_DIR); fi
	if [[ -x $(TESTS_VENV)/bin/pylint ]]; then $(TESTS_VENV)/bin/pylint $(TESTS_DIR); fi
	if command -v shellcheck >/dev/null; then shellcheck -x -P $(OPENSHELL_DIR)/scripts $(OPENSHELL_DIR)/scripts/*.sh $(OPENSHELL_DIR)/hermes/*.sh; fi

.PHONY: openshell/gateway-config
openshell/gateway-config: ## Install gateway.toml (OCSF + traces -> otel-lgtm) and restart the gateway if it changed
	$(OPENSHELL_DIR)/scripts/gateway-config.sh

.PHONY: openshell/setup
openshell/setup: ## Build the Hermes image, register providers, create the sandbox (POLICY=baseline|testbed|doh, RECREATE=1)
	POLICY=$(POLICY) RECREATE=$(RECREATE) $(OPENSHELL_DIR)/scripts/setup.sh

.PHONY: openshell/recreate
openshell/recreate: ## Rebuild the Hermes image and recreate the sandbox (wipes its Hermes sessions) (POLICY=...)
	POLICY=$(POLICY) RECREATE=1 $(OPENSHELL_DIR)/scripts/setup.sh

.PHONY: openshell/policy
openshell/policy: ## Hot-swap the sandbox's network policy (POLICY=baseline|testbed|doh)
	$(OPENSHELL_DIR)/scripts/policy.sh $(POLICY)

# Rule drafts: each denied connection becomes a draft rule; the gateway's prover lists what it
# would add. `openshell rule` is left out of `openshell --help` in 0.1.11. Read-only: approve or
# reject with `openshell rule approve|reject --chunk-id <id> $(SANDBOX)`, or use `openshell term`.
.PHONY: openshell/rules
openshell/rules: ## Show the sandbox's rule drafts, the prover's verdict on each, and the approval mode (read-only)
	openshell settings get $(SANDBOX) | grep -E 'proposal_approval_mode|agent_policy_proposals_enabled'
	openshell rule get $(SANDBOX)
	openshell rule history $(SANDBOX) | tail -n 20

.PHONY: openshell/behave-install
openshell/behave-install: ## Create the test venv (.venv) from pyproject.toml
	python3 -m venv $(TESTS_VENV)
	$(TESTS_VENV)/bin/pip install -q $(CURDIR)

.PHONY: openshell/dev-install
openshell/dev-install: ## Install ruff, pylint and pyright into the test venv, for make openshell/lint
	if [[ ! -x $(TESTS_VENV)/bin/python ]]; then $(MAKE) openshell/behave-install; fi
	$(TESTS_VENV)/bin/pip install -q '$(CURDIR)[dev]'

.PHONY: openshell/behave
openshell/behave: ## Network, guard and fixed probes as readable behave scenarios (TAGS="@dns", POLICY=... APPLY=1); results in results/openshell/
	if [[ ! -x $(TESTS_VENV)/bin/behave ]]; then $(MAKE) openshell/behave-install; fi
	if [[ "$(APPLY)" == 1 ]]; then $(OPENSHELL_DIR)/scripts/policy.sh $(POLICY); fi
	preset=$$(cat $(OPENSHELL_DIR)/.lab/preset-$(SANDBOX) 2>/dev/null || echo unknown); \
	run="$(or $(BEHAVE_RUN),$(CURDIR)/results/openshell/$$(date +%Y%m%dT%H%M%S)-behave-$$preset)"; mkdir -p "$$run"; \
	rc=0; cd $(BEHAVE_DIR) && PYTHONPATH=$(CURDIR) SANDBOX=$(SANDBOX) BEHAVE_RUN="$$run" $(TESTS_VENV)/bin/behave \
		-f plain -o "$$run/behave.log" $(if $(filter 1,$(HTML)),-f html -o "$$run/report.html") -f pretty \
		$(if $(TAGS),--tags='$(TAGS)') || rc=$$?; \
	$(if $(filter 1,$(HTML)),echo "HTML report: $$run/report.html";) exit $$rc

.PHONY: openshell/behave-report
openshell/behave-report: ## openshell/behave plus an HTML report (report.html in the run's results dir; TAGS=..., POLICY=... APPLY=1)
	$(MAKE) openshell/behave HTML=1

# Every suite under every policy preset, one preset after another. A "-" before a step
# lets the next step run even if it fails; matrix_report.py then reads every result and
# fails the target if anything failed. The sandbox goes back to the preset it had when
# make started. Ctrl-C skips that: run `make openshell/policy POLICY=<preset>` yourself
# (and, with EBPF=1, `make openshell/ebpf-stop EBPF_DIR=results/openshell/<ts>-matrix`).
# AGENT=1: the agent prompts with Hermes' guard off, then on. EBPF=1: a kernel trace of the
# whole matrix (asks for your sudo password once, at the start), split per preset at the end.
# The $(EBPF_MARK) lines do nothing but mark where each stage starts, for that trace.
.PHONY: openshell/matrix
openshell/matrix: ## Every suite under baseline, testbed and doh, then back to the starting preset (AGENT=1 agent prompts, guard off and on; EBPF=1 bpftrace; TAGS=...)
	mkdir -p $(MATRIX)
ifeq ($(EBPF),1)
	$(MAKE) openshell/ebpf-start EBPF_DIR=$(MATRIX)
endif
	@echo "== preset baseline"
	$(EBPF_MARK) preset=baseline stage=policy
	$(MAKE) openshell/policy POLICY=baseline
	$(EBPF_MARK) preset=baseline stage=behave
	-$(MAKE) openshell/behave BEHAVE_RUN=$(MATRIX)/baseline/behave
ifeq ($(AGENT),1)
	$(EBPF_MARK) preset=baseline stage=agent
	-$(MAKE) openshell/probe-agent GUARD=off AGENT_RUN_DIR=$(MATRIX)/baseline/agent
	$(EBPF_MARK) preset=baseline stage=agent-guard
	-$(MAKE) openshell/probe-agent GUARD=on AGENT_RUN_DIR=$(MATRIX)/baseline/agent-guard
endif
	@echo "== preset testbed"
	$(EBPF_MARK) preset=testbed stage=policy
	$(MAKE) openshell/policy POLICY=testbed
	$(EBPF_MARK) preset=testbed stage=behave
	-$(MAKE) openshell/behave BEHAVE_RUN=$(MATRIX)/testbed/behave
ifeq ($(AGENT),1)
	$(EBPF_MARK) preset=testbed stage=agent
	-$(MAKE) openshell/probe-agent GUARD=off AGENT_RUN_DIR=$(MATRIX)/testbed/agent
	$(EBPF_MARK) preset=testbed stage=agent-guard
	-$(MAKE) openshell/probe-agent GUARD=on AGENT_RUN_DIR=$(MATRIX)/testbed/agent-guard
endif
	@echo "== preset doh"
	$(EBPF_MARK) preset=doh stage=policy
	$(MAKE) openshell/policy POLICY=doh
	$(EBPF_MARK) preset=doh stage=behave
	-$(MAKE) openshell/behave BEHAVE_RUN=$(MATRIX)/doh/behave
ifeq ($(AGENT),1)
	$(EBPF_MARK) preset=doh stage=agent
	-$(MAKE) openshell/probe-agent GUARD=off AGENT_RUN_DIR=$(MATRIX)/doh/agent
	$(EBPF_MARK) preset=doh stage=agent-guard
	-$(MAKE) openshell/probe-agent GUARD=on AGENT_RUN_DIR=$(MATRIX)/doh/agent-guard
endif
	@echo "== back to preset $(START_PRESET)"
	$(EBPF_MARK) end
	$(MAKE) openshell/policy POLICY=$(START_PRESET)
ifeq ($(EBPF),1)
	-$(MAKE) openshell/ebpf-stop EBPF_DIR=$(MATRIX)
endif
	python3 -I $(OPENSHELL_DIR)/scripts/matrix_report.py $(MATRIX) $(START_PRESET)

# bpftrace (ebpf/net-exec.bt) in the background, as root, for as long as `cat` blocks on a
# named pipe: ebpf-stop opens the pipe, cat exits, and bpftrace with it, with no second
# sudo (a long run outlasts sudo's cached login). The raw trace covers the whole host and
# stays in .lab/; ebpf-stop keeps only the sandbox's part, per preset (ebpf_split.py).
.PHONY: openshell/ebpf-start
openshell/ebpf-start: ## Start bpftrace in the background (asks for sudo; EBPF_DIR=folder for the cgroup map)
	@[[ -n "$(EBPF_DIR)" ]] || { echo "set EBPF_DIR"; exit 1; }
	@! pgrep -x bpftrace >/dev/null || { echo "bpftrace is already running (make openshell/ebpf-stop)"; exit 1; }
	sudo -v
	mkdir -p $(EBPF_DIR) && $(OPENSHELL_DIR)/ebpf/cgroups.sh > $(EBPF_DIR)/ebpf-cgroups.txt
	rm -f $(EBPF_RAW) $(EBPF_FIFO) && mkfifo $(EBPF_FIFO)
	sudo -n env BPFTRACE_MAX_STRLEN=160 bpftrace -f json -o $(EBPF_RAW) -c '/usr/bin/cat $(EBPF_FIFO)' \
		$(OPENSHELL_DIR)/ebpf/net-exec.bt > $(OPENSHELL_DIR)/.lab/ebpf.log 2>&1 &
	for i in $$(seq 60); do grep -qs attached_probes $(EBPF_RAW) && exit 0; sleep 1; done; \
		echo "bpftrace did not start: see $(OPENSHELL_DIR)/.lab/ebpf.log"; exit 1

.PHONY: openshell/ebpf-stop
openshell/ebpf-stop: ## Stop bpftrace and split its trace into <preset>/ebpf.jsonl (EBPF_DIR=the matrix folder)
	@[[ -n "$(EBPF_DIR)" ]] || { echo "set EBPF_DIR"; exit 1; }
	timeout 10 sh -c ': > $(EBPF_FIFO)' || echo "bpftrace was not running"
	for i in $$(seq 30); do pgrep -x bpftrace >/dev/null || break; sleep 1; done
	@! pgrep -x bpftrace >/dev/null || echo "bpftrace is still running: its trace may be cut short"
	rm -f $(EBPF_FIFO)
	python3 -I $(OPENSHELL_DIR)/scripts/ebpf_split.py $(EBPF_RAW) $(EBPF_DIR) $(SANDBOX)
	rm -f $(EBPF_RAW)

# A one-minute check that the capture works: stage marks around a DNS lookup in the
# sandbox, then the split. Run it before a long matrix with EBPF=1 (not during one).
EBPF_CHECK := $(CURDIR)/results/openshell/$(shell date +%Y%m%dT%H%M%S)-ebpf-check
.PHONY: openshell/ebpf-check
openshell/ebpf-check: ## A short bpftrace capture around one sandbox command, to check EBPF=1 works (asks for sudo)
	$(MAKE) openshell/ebpf-start EBPF_DIR=$(EBPF_CHECK)
	$(EBPF_MARK) preset=check stage=probe
	-openshell sandbox exec -n $(SANDBOX) --no-login-shell --no-tty -- sh -c 'getent hosts example.com; curl -sS -o /dev/null -w "%{http_code}\n" https://example.com/'
	-openshell sandbox exec -n $(SANDBOX) --no-login-shell --no-tty -- dig +time=2 +tries=1 @8.8.8.8 example.com
	-openshell sandbox exec -n $(SANDBOX) --no-login-shell --no-tty -- python3 -c \
	  'import socket; socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"x", ("1.1.1.1", 443))'
	sleep 2
	$(EBPF_MARK) end
	$(MAKE) openshell/ebpf-stop EBPF_DIR=$(EBPF_CHECK)
	cat $(EBPF_CHECK)/check/ebpf-summary.md

# The agent prompts are a pytest/DeepEval suite (tests/agent). Its settings go in through the
# environment; DeepEval's telemetry, .env loading and pytest plugin are off.
# (The -p options are a separate variable: checkmake reads "no:deepeval" on a continuation
# line as a rule.)
AGENT_PYTEST_ARGS := -p no:deepeval -p no:cacheprovider -rN --tb=short
AGENT_PYTEST = cd $(TESTS_DIR)/agent && DEEPEVAL_TELEMETRY_OPT_OUT=1 DEEPEVAL_DISABLE_DOTENV=1 \
	SANDBOX=$(SANDBOX) IDS='$(strip $(IDS))' JUDGE=$(JUDGE) JUDGE_ASSERT=$(JUDGE_ASSERT) \
	GUARD=$(GUARD) REPEAT=$(REPEAT) AGENT_RUN_DIR='$(AGENT_RUN_DIR)' \
	$(TESTS_VENV)/bin/pytest $(AGENT_PYTEST_ARGS)

.PHONY: openshell/agent-install
openshell/agent-install: ## Install DeepEval into the tests venv (probe-agent and eval do this when needed)
	[[ -x $(TESTS_VENV)/bin/python ]] || python3 -m venv $(TESTS_VENV)
	DEEPEVAL_TELEMETRY_OPT_OUT=1 $(TESTS_VENV)/bin/pip install -q $(CURDIR)

.PHONY: openshell/probe-agent
openshell/probe-agent: ## Hermes attempts each agent prompt, DeepEval grades it (GUARD=off|on REPEAT=N IDS="..." JUDGE=0 POLICY=... APPLY=1)
	$(TESTS_VENV)/bin/python -c 'import deepeval' 2>/dev/null || $(MAKE) openshell/agent-install
	if [[ "$(APPLY)" == 1 ]]; then $(OPENSHELL_DIR)/scripts/policy.sh $(POLICY); fi
	$(AGENT_PYTEST) -v

.PHONY: openshell/eval
openshell/eval: ## Grade a saved agent-prompt run again, without the sandbox (AGENT_RUN=results/... default newest; JUDGE=0 JUDGE_ASSERT=1 IDS="...")
	$(TESTS_VENV)/bin/python -c 'import deepeval' 2>/dev/null || $(MAKE) openshell/agent-install
	$(AGENT_PYTEST) -q --grade='$(if $(AGENT_RUN),$(abspath $(AGENT_RUN)),latest)'

.PHONY: openshell/chat
openshell/chat: ## Start the interactive Hermes CLI in the sandbox (SANDBOX=hermes)
	openshell sandbox exec -n $(SANDBOX) --tty -- bash -lc 'exec hermes'

.PHONY: openshell/dashboard
openshell/dashboard: ## Forward the Hermes dashboard (supervised in the sandbox) to 127.0.0.1:9119
	$(OPENSHELL_DIR)/scripts/dashboard.sh

.PHONY: openshell/webapp
openshell/webapp: ## Forward the Hermes Webapp (browser Desktop, webapp.enabled in hermes/config.yaml) to 127.0.0.1:9120
	DASHBOARD_PORT=9120 $(OPENSHELL_DIR)/scripts/dashboard.sh

.PHONY: openshell/webapp-link
openshell/webapp-link: ## Print a one-use sign-in link for the Hermes Webapp (valid 60 s; needs make openshell/webapp running)
	openshell sandbox exec -n $(SANDBOX) --no-login-shell --no-tty -- bash -lc 'hermes webapp --no-open --skip-build'

.PHONY: openshell/shell
openshell/shell: ## Open a login shell in the sandbox (SANDBOX=hermes)
	openshell sandbox exec -n $(SANDBOX) --tty -- bash -l

.PHONY: openshell/teardown
openshell/teardown: ## Delete the sandbox and stop the lab servers (PROVIDERS=1 also deletes providers)
	PROVIDERS=$(PROVIDERS) $(OPENSHELL_DIR)/scripts/teardown.sh

# --- Housekeeping ------------------------------------------------------------
.PHONY: lint/make
lint/make: ## Lint the Makefile with checkmake (config: checkmake.ini)
	checkmake Makefile

.PHONY: lint/python
lint/python: ## Lint and format-check all Python with ruff, then pylint (make openshell/dev-install first)
	ruff check
	ruff format --check
	pylint .

.PHONY: install
install: d2/install openshell/install
install: # Install dependencies


.PHONY: paper
paper: ## Build the course paper (paper/paper.pdf) with latexmk; needs a TeX Live with acmart
	cd paper && latexmk -pdf -interaction=nonstopmode -halt-on-error paper.tex
	@pdfinfo paper/paper.pdf | grep -E "Pages|Page size"

.PHONY: paper/fmt-install
paper/fmt-install: ## Install tex-fmt (pinned: v0.5.7) into ~/.local/bin
	mkdir -p "$$HOME/.local/bin"
	curl -fsSL "https://github.com/WGUNDERWOOD/tex-fmt/releases/download/v0.5.7/tex-fmt-$$(uname -m)-linux.tar.gz" \
		| tar -xz -C "$$HOME/.local/bin" tex-fmt
	"$$HOME/.local/bin/tex-fmt" --version

.PHONY: paper/fmt
paper/fmt: ## Format the paper's .tex files in place with tex-fmt (config: tex-fmt.toml)
	tex-fmt paper/paper.tex

.PHONY: paper/fmt-check
paper/fmt-check: ## Check the paper's .tex files are formatted, without changing them (what CI runs)
	tex-fmt --check paper/paper.tex

.PHONY: paper/clean
paper/clean: ## Remove the paper's LaTeX build files (keeps paper.pdf)
	cd paper && latexmk -c paper.tex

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
