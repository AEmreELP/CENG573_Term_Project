FROM python:3.12-slim
COPY requirements.txt /tmp/atheris.txt
RUN python -m pip install --no-cache-dir --only-binary=:all: --require-hashes -r /tmp/atheris.txt
