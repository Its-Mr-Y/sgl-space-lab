.PHONY: all c-kernels test test-python test-c doctor clean bench

all: c-kernels

c-kernels:
	$(MAKE) -C c_kernels all

test: test-python test-c

test-python:
	PYTHONPATH=. python3 -m unittest discover -s tests -p "test_*.py" -v

test-c: c-kernels
	$(MAKE) -C c_kernels test

doctor:
	PYTHONPATH=. python3 scripts/doctor.py

bench:
	PYTHONPATH=. python3 -m spacelab bench

clean:
	$(MAKE) -C c_kernels clean
	find spacelab tests anomalies scripts -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
