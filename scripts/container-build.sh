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
if [ -d "/builder/keys" ]; then
    echo "Keys: `ls -1 /builder/keys/*.pem | xargs -n 1 basename`"
    cp /builder/keys/*.pem /workspace
    chown -R $USER_ID:$GROUP_ID /workspace/*.pem
fi
echo "=========================================="

# Keep the user's existing build interface unchanged.
exec gosu builder ./tool.sh build "${CONFIG}" --docker --ccache

echo "=========================================="
echo " Build command completed"
echo "=========================================="
