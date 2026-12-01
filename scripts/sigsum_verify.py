"""Offline verification of sigsum proofs of public logging.

A sigsum proof binds a message (for mumei: an evidence chain head) to a
cosigned, append-only transparency log tree head. Verification is fully
offline: no outbound connections, no trust in the producing party beyond
the explicitly named log and witness quorum (T2-named trust).

Constructions verified here (sigsum v1 wire formats, see sigsum-go
pkg/types, pkg/checkpoint, pkg/merkle):

- leaf signature: Ed25519 over ``b"sigsum.org/v1/tree-leaf\\x00" + checksum``
  where ``checksum = sha256(message)``
- tree head (checkpoint) signature: Ed25519 over the checkpoint body
  ``origin + "\\n" + size + "\\n" + base64(root_hash) + "\\n"`` with
  ``origin = "sigsum.org/v1/tree/" + hex(log_public_key)``
- witness cosignature: Ed25519 over
  ``b"cosignature/v1\\ntime " + str(timestamp) + "\\n" + checkpoint_body``
- Merkle inclusion: RFC 6962/9162 hashing (``sha256(0x00 || leaf)`` leaf
  nodes, ``sha256(0x01 || left || right)`` interior nodes) with the
  RFC 9162 section 2.1.3.2 path traversal

The module never fails open: every check raises ``SigsumVerifyError`` on
mismatch, and a proof is only valid when the witness quorum policy is
satisfied in addition to all cryptographic checks.
"""

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

TREE_LEAF_NAMESPACE = b"sigsum.org/v1/tree-leaf\x00"
CHECKPOINT_ORIGIN_PREFIX = "sigsum.org/v1/tree/"
COSIGNATURE_PREFIX = b"cosignature/v1\ntime "
PROOF_VERSION = "2"


class SigsumVerifyError(Exception):
    """A sigsum proof failed verification."""


def sha256(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def hash_leaf_node(leaf: bytes) -> bytes:
    return sha256(b"\x00" + leaf)


def hash_interior_node(left: bytes, right: bytes) -> bytes:
    return sha256(b"\x01" + left + right)


def key_hash(public_key_bytes: bytes) -> bytes:
    """Hash of a raw 32-byte Ed25519 public key, as used for key identification."""
    return sha256(public_key_bytes)


def _verify_ed25519(public_key_bytes: bytes, signed_data: bytes, signature: bytes, what: str) -> None:
    try:
        Ed25519PublicKey.from_public_bytes(public_key_bytes).verify(signature, signed_data)
    except InvalidSignature as exc:
        raise SigsumVerifyError(f"invalid {what} signature") from exc
    except ValueError as exc:
        raise SigsumVerifyError(f"malformed {what} key or signature: {exc}") from exc


def checkpoint_origin(log_public_key: bytes) -> str:
    # The checkpoint origin commits to the key HASH, matching sigsum-go
    # SigsumCheckpointOrigin ("sigsum.org/v1/tree/" + hex(sha256(pubkey))).
    return CHECKPOINT_ORIGIN_PREFIX + sha256(log_public_key).hex()


def checkpoint_body(origin: str, size: int, root_hash: bytes) -> bytes:
    return (f"{origin}\n{size}\n" + base64.b64encode(root_hash).decode() + "\n").encode()


def leaf_signed_data(checksum: bytes) -> bytes:
    return TREE_LEAF_NAMESPACE + checksum


def cosigned_data(origin: str, size: int, root_hash: bytes, timestamp: int) -> bytes:
    return COSIGNATURE_PREFIX + str(timestamp).encode() + b"\n" + checkpoint_body(origin, size, root_hash)


@dataclass
class Leaf:
    checksum: bytes
    signature: bytes
    keyhash: bytes

    def to_binary(self) -> bytes:
        return self.checksum + self.signature + self.keyhash

    def to_hash(self) -> bytes:
        return hash_leaf_node(self.to_binary())


@dataclass
class TreeHead:
    size: int
    root_hash: bytes
    signature: bytes


@dataclass
class Cosignature:
    keyhash: bytes
    timestamp: int
    signature: bytes


@dataclass
class InclusionProof:
    leaf_index: int
    node_hashes: list[bytes]


@dataclass
class SigsumProof:
    log_keyhash: bytes
    leaf_keyhash: bytes
    leaf_signature: bytes
    tree_head: TreeHead
    cosignatures: list[Cosignature]
    inclusion: InclusionProof


def _parse_kv_line(line: str) -> tuple[str, list[str]]:
    if "=" not in line:
        raise SigsumVerifyError(f"malformed proof line (no '='): {line[:40]!r}")
    key, _, rest = line.partition("=")
    return key, rest.split()


def _hex(value: str, length: int, what: str) -> bytes:
    try:
        out = bytes.fromhex(value)
    except ValueError as exc:
        raise SigsumVerifyError(f"invalid hex in {what}") from exc
    if len(out) != length:
        raise SigsumVerifyError(f"{what} must be {length} bytes, got {len(out)}")
    return out


def parse_proof(text: str) -> SigsumProof:
    """Parse the ascii sigsum proof format (version=2) into a SigsumProof."""
    blocks = text.split("\n\n")
    first = blocks[0].strip().splitlines()
    for line in first:
        key, values = _parse_kv_line(line.strip())
        if key == "version" and values and values[0] != PROOF_VERSION:
            raise SigsumVerifyError(f"unsupported proof version: {values[0]!r}")
    if len(blocks) < 3:
        raise SigsumVerifyError("proof must have three blank-line-separated blocks")

    header: dict[str, str] = {}
    for line in blocks[0].strip().splitlines():
        key, values = _parse_kv_line(line.strip())
        if key == "leaf":
            continue
        if len(values) != 1:
            raise SigsumVerifyError(f"header line {key!r} must have exactly one value")
        header[key] = values[0]
    first_block_lines_probe = blocks[0].strip().splitlines()
    if header.get("version") != PROOF_VERSION:
        raise SigsumVerifyError(f"unsupported proof version: {header.get('version')!r}")
    leaf_lines = [l for l in first_block_lines_probe if _parse_kv_line(l.strip())[0] == "leaf"]
    if "log" not in header or not leaf_lines:
        raise SigsumVerifyError("proof header must carry 'log' and 'leaf' lines")
    log_keyhash = _hex(header["log"], 32, "log keyhash")
    # 'leaf' line carries keyhash and signature space-separated inside the value part
    first_block_lines = blocks[0].strip().splitlines()
    leaf_parts: list[str] = []
    for line in first_block_lines:
        key, values = _parse_kv_line(line.strip())
        if key == "leaf":
            leaf_parts = values
    if len(leaf_parts) != 2:
        raise SigsumVerifyError("leaf line must carry keyhash and signature")
    leaf_keyhash = _hex(leaf_parts[0], 32, "leaf keyhash")
    leaf_signature = _hex(leaf_parts[1], 64, "leaf signature")

    tree_lines = blocks[1].strip().splitlines()
    size: int | None = None
    root_hash: bytes | None = None
    tree_signature: bytes | None = None
    cosignatures: list[Cosignature] = []
    seen_keyhashes: set[bytes] = set()
    for line in tree_lines:
        key, values = _parse_kv_line(line.strip())
        if key == "size":
            size = int(values[0])
        elif key == "root_hash":
            root_hash = _hex(values[0], 32, "root hash")
        elif key == "signature":
            tree_signature = _hex(values[0], 64, "tree head signature")
        elif key == "cosignature":
            if len(values) != 3:
                raise SigsumVerifyError("cosignature line must carry keyhash, timestamp, signature")
            cosig = Cosignature(
                keyhash=_hex(values[0], 32, "cosignature keyhash"),
                timestamp=int(values[1]),
                signature=_hex(values[2], 64, "cosignature"),
            )
            if cosig.keyhash in seen_keyhashes:
                raise SigsumVerifyError("duplicate cosignature keyhash")
            seen_keyhashes.add(cosig.keyhash)
            cosignatures.append(cosig)
    if size is None or root_hash is None or tree_signature is None:
        raise SigsumVerifyError("tree head block must carry size, root_hash and signature")
    tree_head = TreeHead(size=size, root_hash=root_hash, signature=tree_signature)

    proof_lines = blocks[2].strip().splitlines()
    leaf_index: int | None = None
    node_hashes: list[bytes] = []
    for line in proof_lines:
        key, values = _parse_kv_line(line.strip())
        if key == "leaf_index":
            leaf_index = int(values[0])
        elif key == "node_hash":
            node_hashes.append(_hex(values[0], 32, "inclusion proof node hash"))
    if leaf_index is None:
        raise SigsumVerifyError("inclusion proof block must carry leaf_index")

    return SigsumProof(
        log_keyhash=log_keyhash,
        leaf_keyhash=leaf_keyhash,
        leaf_signature=leaf_signature,
        tree_head=tree_head,
        cosignatures=cosignatures,
        inclusion=InclusionProof(leaf_index=leaf_index, node_hashes=node_hashes),
    )


def _path_length(index: int, size: int) -> int:
    k = (index ^ (size - 1)).bit_length()
    return k + bin(index >> k).count("1")


def verify_inclusion(leaf_hash: bytes, index: int, size: int, root_hash: bytes, path: list[bytes]) -> None:
    """RFC 9162 section 2.1.3.2 inclusion verification (RFC 6962 algorithm)."""
    if index >= size:
        raise SigsumVerifyError("inclusion proof leaf index out of range")
    want = _path_length(index, size)
    if len(path) != want:
        raise SigsumVerifyError(f"inclusion path length {len(path)}, should be {want}")
    r = leaf_hash
    fn = index
    sn = size - 1
    pos = 0
    while sn > 0:
        if fn % 2 == 1:
            r = hash_interior_node(path[pos], r)
            pos += 1
        elif fn < sn:
            r = hash_interior_node(r, path[pos])
            pos += 1
        fn >>= 1
        sn >>= 1
    if pos != len(path):
        raise SigsumVerifyError("inclusion path traversal did not consume the path")
    if r != root_hash:
        raise SigsumVerifyError("inclusion proof root mismatch")


def verify_proof(
    message: bytes,
    proof: SigsumProof,
    submitter_public_key: bytes,
    log_public_key: bytes,
    witness_keys: dict[bytes, bytes],
    quorum: int,
) -> None:
    """Verify a sigsum proof offline. Raises SigsumVerifyError on any failure.

    - ``message``: the logged message (for mumei, the chain head bytes);
      the leaf checksum must be sha256(message)
    - ``submitter_public_key`` / ``log_public_key``: raw 32-byte Ed25519 keys;
      matched bitwise against the proof's keyhash lines
    - ``witness_keys``: mapping of witness keyhash -> raw Ed25519 public key
      for every witness the verifier recognizes
    - ``quorum``: minimum number of valid distinct witness cosignatures
    """
    if len(submitter_public_key) != 32 or len(log_public_key) != 32:
        raise SigsumVerifyError("public keys must be 32 raw bytes")

    if proof.leaf_keyhash != key_hash(submitter_public_key):
        raise SigsumVerifyError("leaf keyhash does not match the submitter public key")
    if proof.log_keyhash != key_hash(log_public_key):
        raise SigsumVerifyError("log keyhash does not match the log public key")

    checksum = sha256(message)
    _verify_ed25519(submitter_public_key, leaf_signed_data(checksum), proof.leaf_signature, "leaf")

    th = proof.tree_head
    origin = checkpoint_origin(log_public_key)
    _verify_ed25519(log_public_key, checkpoint_body(origin, th.size, th.root_hash), th.signature, "tree head")

    valid_cosignatures = 0
    for cosig in proof.cosignatures:
        witness_key = witness_keys.get(cosig.keyhash)
        if witness_key is None:
            continue
        try:
            _verify_ed25519(
                witness_key,
                cosigned_data(origin, th.size, th.root_hash, cosig.timestamp),
                cosig.signature,
                "witness cosignature",
            )
        except SigsumVerifyError:
            continue
        valid_cosignatures += 1
    if valid_cosignatures < quorum:
        raise SigsumVerifyError(
            f"witness quorum not satisfied: {valid_cosignatures} valid cosignatures, need {quorum}"
        )

    leaf = Leaf(checksum=checksum, signature=proof.leaf_signature, keyhash=proof.leaf_keyhash)
    verify_inclusion(
        leaf.to_hash(),
        proof.inclusion.leaf_index,
        th.size,
        th.root_hash,
        proof.inclusion.node_hashes,
    )
