#!/usr/bin/env bash
set -Eeuo pipefail

cd /workspace

CONFIG="${BUILD_CONFIG:-}"
JOBS="${BUILD_JOBS:-$(nproc)}"

USER_ID=${LOCAL_UID:-1000}
GROUP_ID=${LOCAL_GID:-1000}

getent group $GROUP_ID >/dev/null || groupadd -o -g $GROUP_ID builder
id -u builder >/dev/null 2>&1 || useradd -o -u $USER_ID -g $GROUP_ID -m -s /bin/bash builder

if [[ "$(stat -c '%u:%g' /workspace)" != "$USER_ID:$GROUP_ID" ]]; then
    echo "Fixing ownership of /workspace..."
    chown -R "$USER_ID:$GROUP_ID" /workspace
else
    echo "/workspace ownership is correct, skipping chown."
fi

if [[ "$(stat -c '%u:%g' /workspace/.ccache)" != "$USER_ID:$GROUP_ID" ]]; then
    echo "Fixing ownership of /workspace..."
    chown -R "$USER_ID:$GROUP_ID" /workspace/.ccache
else
    echo "/workspace/.ccache ownership is correct, skipping chown."
fi

if [[ ! -f ./tool.sh ]]; then
    echo "ERROR: /workspace/tool.sh not found" >&2
    exit 1
fi

if [[ -z "${CONFIG}" || ! -f "${CONFIG}" ]]; then
    echo "ERROR: config file not found: ${CONFIG}" >&2
    exit 1
fi

chmod +x ./tool.sh
echo "=========================================="
echo " ImmortalWrt Docker Build"
echo "=========================================="
echo "Date:   $(date -Is)"
echo "Kernel: $(uname -r)"
echo "glibc:  $(ldd --version | head -n1)"
echo "GCC:    $(gcc --version | head -n1)"
echo "Rust:   $(rustc --version 2>/dev/null || echo 'not installed in base image')"
echo "Jobs:   ${JOBS}"
echo "Config: ${CONFIG}"
echo "UID: ${USER_ID}"
echo "GID: ${GROUP_ID}"
# CI requires its configured signing key pair. Local builds may omit keys,
# but a partially configured pair must never be silently accepted.
KEY_DIR=/builder/keys
if [[ -e "$KEY_DIR/private-key.pem" || -e "$KEY_DIR/public-key.pem" || "${REQUIRE_APK_SIGNING_KEYS:-0}" == "1" ]]; then
    if [[ ! -s "$KEY_DIR/private-key.pem" || ! -s "$KEY_DIR/public-key.pem" ]]; then
        echo "ERROR: missing or empty APK signing key pair in $KEY_DIR" >&2
        exit 1
    fi

    install -o "$USER_ID" -g "$GROUP_ID" -m 0600 "$KEY_DIR/private-key.pem" /workspace/private-key.pem
    install -o "$USER_ID" -g "$GROUP_ID" -m 0644 "$KEY_DIR/public-key.pem" /workspace/public-key.pem
    gosu builder test -r /workspace/private-key.pem
    gosu builder test -r /workspace/public-key.pem
    echo "APK signing key pair installed"
fi
echo "=========================================="

# Keep the user's existing build interface unchanged.
exec gosu builder ./tool.sh build "${CONFIG}" --docker --ccache

echo "=========================================="
echo " Build command completed"
echo "=========================================="
