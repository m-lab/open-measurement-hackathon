# Loader: ooni/data's oonipipeline (its wheel bundles the oonidata package) on python:3.11.
# Installing oonidata separately conflicts: it pins cryptography ~= 38, oonipipeline ~= 41.
FROM docker.io/library/python:3.11
ARG OONI_DATA_REF=542073eb1239d8b218ae82bf359bd836c061b499
RUN pip install --no-cache-dir \
      "oonipipeline @ git+https://github.com/ooni/data@${OONI_DATA_REF}#subdirectory=oonipipeline"
COPY load.py /app/load.py
WORKDIR /work
ENTRYPOINT ["python", "/app/load.py"]
