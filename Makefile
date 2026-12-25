.PHONY: test lint install doctor

RUST_DIR := crates/gpt

.PHONY: test rust rust-install

test:
	pytest -q

rust:
	cargo build --release --manifest-path $(RUST_DIR)/Cargo.toml

rust-install: rust
	install -d $(HOME)/bin
	install -m 755 $(RUST_DIR)/target/release/gpt $(HOME)/bin/gpt

lint:
	ruff check gpt_*.py gpty_*.py tests/ || true

install:
	./install.sh

doctor:
	python3 gpt_doctor.py