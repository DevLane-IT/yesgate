FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1

# Debian packages that your own actions need. Set EXTRA_PACKAGES="git make" in .env.
ARG EXTRA_PACKAGES=""
RUN if [ -n "$EXTRA_PACKAGES" ]; then \
      apt-get update && apt-get install -y --no-install-recommends $EXTRA_PACKAGES && rm -rf /var/lib/apt/lists/*; \
    fi

# ssh, and git over ssh, refuse to start for a user without a name.
ARG YESGATE_UID=1000
RUN echo "yesgate:x:${YESGATE_UID}:${YESGATE_UID}:Yesgate server:/tmp:/bin/sh" >> /etc/passwd

COPY requirements.lock /tmp/requirements.lock
RUN pip install --require-hashes --only-binary :all: -r /tmp/requirements.lock && rm /tmp/requirements.lock

COPY src/yesgate /opt/yesgate/yesgate
COPY LICENSE NOTICE /opt/yesgate/
ENV PYTHONPATH=/opt/yesgate PYTHONSAFEPATH=1 HOME=/tmp
RUN printf '#!/bin/sh\nexec python -m yesgate.authority_cli "$@"\n' > /usr/local/bin/yesgate-authority \
 && printf '#!/bin/sh\nexec python -m yesgate.server_cli "$@"\n' > /usr/local/bin/yesgate \
 && chmod 0755 /usr/local/bin/yesgate-authority /usr/local/bin/yesgate \
 && install -d -o 10001 -g 10001 -m 0700 /var/lib/yesgate \
 && install -d -o 10001 -g 10001 -m 0755 /run/yesgate

USER 10001:10001
CMD ["yesgate", "--version"]
