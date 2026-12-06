#!/usr/bin/env bash
# Fetch the pinned z3 runtime from the official Z3Prover/z3 public release
# and verify it against the iteration-2 replay sidecar digest pin.
# Evidence scope: byte identity with the public channel only.
set -euo pipefail

DEST="${1:-z3-runtime}"
ZIP="z3-4.14.1-x64-glibc-2.35.zip"
URL="https://github.com/Z3Prover/z3/releases/download/z3-4.14.1/${ZIP}"
PIN="a39c876972b15a059ebe005885e7cc419951cf17ce41a615585ce097cc2c1aa4"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

echo "fetching ${URL}"
curl -fsSL "${URL}" -o "${tmp}/${ZIP}"
unzip -q "${tmp}/${ZIP}" -d "${tmp}/x"

src="${tmp}/x/z3-4.14.1-x64-glibc-2.35/bin/libz3.so"
actual="$(sha256sum "${src}" | cut -d' ' -f1)"
if [ "${actual}" != "${PIN}" ]; then
  echo "FAIL-CLOSED: libz3.so digest ${actual} != pin ${PIN}" >&2
  exit 1
fi

mkdir -p "${DEST}/lib"
cp "${src}" "${DEST}/lib/libz3.so"
cp "${src}" "${DEST}/lib/libz3.so.4"
echo "z3-runtime installed at ${DEST}/lib (sha256 ${PIN} verified against public release bytes)"
