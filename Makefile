.PHONY: test budget fmt tf-init tf-test check

test:
	python3 -m unittest discover -s tests -t . -v

budget:
	python3 -m lbudget.cli samples/hops.csv --plan samples/plan.json --fail-over || test $$? -eq 2

fmt:
	cd terraform && terraform fmt -check -recursive .

tf-init:
	cd terraform && terraform init -backend=false -input=false

tf-test: tf-init
	cd terraform && terraform test

check: test budget tf-test
