#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
IMAGE="${BUILDER_IMAGE:-immortalwrt-builder:ubuntu26.10}"
SOURCE_REPO="${SOURCE_REPO:-https://github.com/Coolkids/immortalwrt.git}"
SOURCE_REF="${SOURCE_REF:-master}"
SOURCE_DIR="${SOURCE_DIR:-${ROOT_DIR}/work/immortalwrt}"
CCACHE_DIR="${CCACHE_DIR:-${ROOT_DIR}/ccache}"
CONFIG_FILE="${CONFIG_FILE:-}"
PULL_IMAGE="${PULL_IMAGE:-0}"

usage() {
    cat <<EOF
Usage:
  $0 <config-file>

Environment:
  SOURCE_REPO   Git repository URL (default: ${SOURCE_REPO})
  SOURCE_REF    Git branch/tag/commit (default: ${SOURCE_REF})
  SOURCE_DIR    Local source checkout (default: ${SOURCE_DIR})
  BUILDER_IMAGE Docker image tag (default: ${IMAGE})
  PULL_IMAGE    Set to 1 to pull/rebuild image before running

Examples:
  $0 configs/x86_64.config
  SOURCE_REF=openwrt-24.10 $0 configs/x86_64.config
  SOURCE_DIR=/path/to/immortalwrt $0 configs/x86_64.config
EOF
}

if [[ $# -lt 1 ]]; then
    usage
    exit 2
fi
CONFIG_FILE="$1"

if ! command -v docker >/dev/null 2>&1; then
    echo "ERROR: docker command not found" >&2
    exit 1
fi

if [[ ! -f "${ROOT_DIR}/${CONFIG_FILE}" ]]; then
    echo "ERROR: config file not found: ${ROOT_DIR}/${CONFIG_FILE}" >&2
    exit 1
fi

mkdir -p "$(dirname -- "${SOURCE_DIR}")"
mkdir -p "$(dirname -- "${CCACHE_DIR}")"

if [[ ! -d "${SOURCE_DIR}/.git" ]]; then
    if [[ -e "${SOURCE_DIR}" && -n "$(find "${SOURCE_DIR}" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
        echo "ERROR: SOURCE_DIR exists and is not an empty Git checkout: ${SOURCE_DIR}" >&2
        exit 1
    fi
    rm -rf -- "${SOURCE_DIR}"
    git clone --filter=blob:none --depth 1 "${SOURCE_REPO}" "${SOURCE_DIR}"
    git -C "${SOURCE_DIR}" fetch origin "${SOURCE_REF}" || true
    git -C "${SOURCE_DIR}" checkout "${SOURCE_REF}"
else
    echo "Using existing source checkout: ${SOURCE_DIR}"
    git -C "${SOURCE_DIR}" fetch --tags origin
    git -C "${SOURCE_DIR}" checkout "${SOURCE_REF}"
fi

if [[ ! -f "${SOURCE_DIR}/tool.sh" ]]; then
    echo "ERROR: tool.sh not found in ${SOURCE_DIR}" >&2
    exit 1
fi

if [[ "${PULL_IMAGE}" == "1" ]]; then
    sudo docker pull ubuntu:26.10
    sudo docker build --pull -t "${IMAGE}" -f "${ROOT_DIR}/Dockerfile" "${ROOT_DIR}"
elif ! sudo docker image inspect "${IMAGE}" >/dev/null 2>&1; then
    sudo docker build -t "${IMAGE}" -f "${ROOT_DIR}/Dockerfile" "${ROOT_DIR}"
fi

CONFIG_IN_CONTAINER="/builder/${CONFIG_FILE}"

echo "Source: ${SOURCE_DIR}"
echo "ccache: ${CCACHE_DIR}"
echo "Config: ${CONFIG_IN_CONTAINER}"
echo "Image:  ${IMAGE}"

sudo docker run --rm \
    --name "immortalwrt-build-$(date +%s)" \
    --hostname immortalwrt-builder \
    --cpus="${BUILD_CPUS:-$(nproc)}" \
    --shm-size=2g \
    -e TZ="${TZ:-Asia/Shanghai}" \
    -e BUILD_JOBS="${BUILD_JOBS:-$(nproc)}" \
    -e BUILD_CONFIG="${CONFIG_IN_CONTAINER}" \
    -e LOCAL_UID=$(id -u) \
    -e LOCAL_GID=$(id -g) \
    -v "${SOURCE_DIR}:/workspace" \
    -v "${CCACHE_DIR}:/workspace/.ccache" \
    -v "${ROOT_DIR}:/builder:ro" \
    -w /workspace \
    "${IMAGE}"

echo "Build completed. Firmware output is under:"
echo "  ${SOURCE_DIR}/bin/targets/"
