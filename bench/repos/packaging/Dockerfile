# The environment REVI-Bench runs packaging's tests in: Python by digest, packaging's "test"
# dependency group and its build backend at exact versions. The project itself is installed
# per commit, by the install command in repo.toml.
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN pip install --no-cache-dir --only-binary :all: \
    coverage==7.18.0 \
    flit_core==4.2.0 \
    hypothesis==6.170.35 \
    iniconfig==2.3.1 \
    packaging==26.4 \
    pluggy==1.7.0 \
    pretend==1.0.9 \
    Pygments==2.21.0 \
    pytest==9.2.0 \
    sortedcontainers==2.4.0 \
    tomli_w==1.2.0
