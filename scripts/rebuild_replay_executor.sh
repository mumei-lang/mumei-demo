#!/usr/bin/env bash
# Rebuild the iteration-2 replay executor from the pinned source commit.
# Byte-identical reproduction of the original binary is NOT guaranteed;
# the semantic guarantee is output-equivalence (see design doc).
# Usage: rebuild_replay_executor.sh <mumei-checkout> <output-path>
set -euo pipefail

MUMEI_REPO="${1:?mumei checkout path required}"
OUT="${2:?output binary path required}"
PIN_COMMIT="edc25008959581e34374a82fdf92a053106488ad"

cd "${MUMEI_REPO}"
actual="$(git rev-parse HEAD)"
if [ "${actual}" != "${PIN_COMMIT}" ]; then
  echo "FAIL-CLOSED: mumei checkout at ${actual}, expected pin ${PIN_COMMIT}" >&2
  echo "run: git fetch origin && git checkout ${PIN_COMMIT}" >&2
  exit 1
fi

export LLVM_SYS_170_PREFIX="${LLVM_SYS_170_PREFIX:-/usr/lib/llvm-17}"
export LIBCLANG_PATH="${LIBCLANG_PATH:-/usr/lib/x86_64-linux-gnu}"

echo "toolchain attestation:"
rustc --version
cargo --version
"${LLVM_SYS_170_PREFIX}/bin/llc" --version | head -1 || true
sha256sum Cargo.lock | cut -c1-80

cargo build --bin mumei
cp target/debug/mumei "${OUT}"
chmod 0755 "${OUT}"
echo "executor rebuilt at ${OUT}"
echo "pin sha256 b2bc9b01808087994dac7b1642237d6a32d21aa291e4bfaabb4ce01c9f5bfe7f (producer original)"
echo "actual sha256 $(sha256sum "${OUT}" | cut -d' ' -f1)"
