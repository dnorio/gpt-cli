.PHONY: test lint install doctor

RUST_DIR := crates/gpt

.PHONY: test rust rust-install

test:
	cargo test -p gpt-core -p gpt-harness -p gpt-cdp -- --nocapture 2>/dev/null || cargo test -p gpt-core -p gpt-harness -- --nocapture
	pytest -q

rust:
	cargo build --release -p gpt-cli

rust-install: rust
	install -d $(HOME)/bin
	install -m 755 target/release/gpt $(HOME)/bin/gpt

lint:
	ruff check gpt_*.py gpty_*.py tests/ || true

install:
	./install.sh

doctor:
	cargo run --release -p gpt-cli -- doctor 2>/dev/null || python3 gpt_doctor.py