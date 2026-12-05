#!/bin/sh
# Nur beim Bauen: Liegt ein zusätzliches CA-Bündel als BuildKit-Geheimnis "ca" vor
# (z. B. hinter einem TLS-Proxy), vertrauen git, pip, node und yarn ihm. Sonst ohne Wirkung.
if [ -s /run/secrets/ca ]; then
  export SSL_CERT_FILE=/run/secrets/ca GIT_SSL_CAINFO=/run/secrets/ca PIP_CERT=/run/secrets/ca \
    REQUESTS_CA_BUNDLE=/run/secrets/ca NODE_EXTRA_CA_CERTS=/run/secrets/ca \
    YARN_CAFILE=/run/secrets/ca npm_config_cafile=/run/secrets/ca UV_NATIVE_TLS=1
fi
exec "$@"
