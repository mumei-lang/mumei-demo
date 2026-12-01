"""Tests for the offline sigsum proof checker (witnessing sigsum upgrade, S1).

Two layers of evidence:

1. Live-captured fixtures from the production sigsum log ``seasalp``
   (tests/fixtures/sigsum/): the real log signature, real witness
   cosignatures (witness.glasklar.is, witness.mullvad.net among them) and
   a real Merkle inclusion proof must all verify. This pins wire-format
   compatibility with the actual ecosystem, not just with our own
   reimplementation.

2. Synthetic end-to-end vectors with self-generated keys: full proof
   verification including the leaf signature path, plus negative control
   cases (bad signatures, quorum shortfall, keyhash mismatch, tampered
   inclusion path).
"""

import base64
import hashlib
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts import sigsum_verify
from scripts.sigsum_verify import (
    SigsumProof,
    SigsumVerifyError,
    TreeHead,
    Cosignature,
    InclusionProof,
    checkpoint_body,
    checkpoint_origin,
    cosigned_data,
    key_hash,
    leaf_signed_data,
    sha256,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "sigsum"

SEASALP_LOG_KEY = bytes.fromhex("0ec7e16843119b120377a73913ac6acbc2d03d82432e2c36b841b09a95841f25")
WITNESS_GLASKLAR = bytes.fromhex("b2106db9065ec97f25e09c18839216751a6e26d8ed8b41e485a563d3d1498536")
WITNESS_MULLVAD = bytes.fromhex("15d6d0141543247b74bab3c1076372d9c894f619c376d64b29aa312cc00f61ad")


def _parse_tree_head(text: str):
    size = root_hash = signature = None
    cosigs = []
    for line in text.splitlines():
        key, _, rest = line.partition("=")
        values = rest.split()
        if key == "size":
            size = int(values[0])
        elif key == "root_hash":
            root_hash = bytes.fromhex(values[0])
        elif key == "signature":
            signature = bytes.fromhex(values[0])
        elif key == "cosignature":
            cosigs.append(
                Cosignature(
                    keyhash=bytes.fromhex(values[0]),
                    timestamp=int(values[1]),
                    signature=bytes.fromhex(values[2]),
                )
            )
    return TreeHead(size=size, root_hash=root_hash, signature=signature), cosigs


def _parse_inclusion(text: str):
    leaf_index = None
    nodes = []
    for line in text.splitlines():
        key, _, rest = line.partition("=")
        if key == "leaf_index":
            leaf_index = int(rest.strip())
        elif key == "node_hash":
            nodes.append(bytes.fromhex(rest.strip()))
    return leaf_index, nodes


class TestLiveFixture:
    """Wire compatibility with the production seasalp log."""

    def test_tree_head_signature_verifies_against_real_log_key(self):
        th, _ = _parse_tree_head((FIXTURES / "live-th.txt").read_text())
        origin = checkpoint_origin(SEASALP_LOG_KEY)
        signed = checkpoint_body(origin, th.size, th.root_hash)
        sigsum_verify._verify_ed25519(SEASALP_LOG_KEY, signed, th.signature, "tree head")

    def test_real_witness_cosignatures_verify(self):
        th, cosigs = _parse_tree_head((FIXTURES / "live-th.txt").read_text())
        origin = checkpoint_origin(SEASALP_LOG_KEY)
        known = {key_hash(WITNESS_GLASKLAR): WITNESS_GLASKLAR, key_hash(WITNESS_MULLVAD): WITNESS_MULLVAD}
        valid = 0
        for cosig in cosigs:
            key = known.get(cosig.keyhash)
            if key is None:
                continue
            sigsum_verify._verify_ed25519(
                key, cosigned_data(origin, th.size, th.root_hash, cosig.timestamp), cosig.signature, "cosig"
            )
            valid += 1
        assert valid >= 1, "at least one published stable witness cosignature must verify"

    def test_inclusion_proof_verifies_for_real_leaf(self):
        th, _ = _parse_tree_head((FIXTURES / "live-th.txt").read_text())
        leaf_index, nodes = _parse_inclusion((FIXTURES / "live-proof.txt").read_text())
        leaf_line = (FIXTURES / "leaf0.txt").read_text().strip()[len("leaf="):]
        checksum, signature, keyhash = [bytes.fromhex(v) for v in leaf_line.split()]
        leaf_hash = sigsum_verify.hash_leaf_node(checksum + signature + keyhash)
        sigsum_verify.verify_inclusion(leaf_hash, leaf_index, th.size, th.root_hash, nodes)

    def test_inclusion_proof_rejects_tampered_node(self):
        th, _ = _parse_tree_head((FIXTURES / "live-th.txt").read_text())
        leaf_index, nodes = _parse_inclusion((FIXTURES / "live-proof.txt").read_text())
        leaf_line = (FIXTURES / "leaf0.txt").read_text().strip()[len("leaf="):]
        checksum, signature, keyhash = [bytes.fromhex(v) for v in leaf_line.split()]
        leaf_hash = sigsum_verify.hash_leaf_node(checksum + signature + keyhash)
        tampered = list(nodes)
        tampered[0] = bytes(b ^ 1 for b in tampered[0])
        with pytest.raises(SigsumVerifyError, match="root mismatch"):
            sigsum_verify.verify_inclusion(leaf_hash, leaf_index, th.size, th.root_hash, tampered)


def _sign(key: Ed25519PrivateKey, data: bytes) -> bytes:
    return key.sign(data)


def _build_synthetic_tree():
    """Build a small self-consistent sigsum ecosystem: submitter, log, 3 witnesses."""
    submitter = Ed25519PrivateKey.generate()
    log = Ed25519PrivateKey.generate()
    witnesses = [Ed25519PrivateKey.generate() for _ in range(3)]

    message = b"mumei-demo test chain head fixture"
    checksum = sha256(message)
    leaf_sig = _sign(submitter, leaf_signed_data(checksum))
    submitter_pub = submitter.public_key().public_bytes_raw()
    leaf_keyhash = key_hash(submitter_pub)

    # two-leaf Merkle tree: target leaf at index 0, sibling filler at index 1
    leaf_bin = checksum + leaf_sig + leaf_keyhash
    leaf_hash = sigsum_verify.hash_leaf_node(leaf_bin)
    sibling = sigsum_verify.hash_leaf_node(b"\x00" * 128)
    root = sigsum_verify.hash_interior_node(leaf_hash, sibling)
    size = 2

    log_pub = log.public_key().public_bytes_raw()
    origin = checkpoint_origin(log_pub)
    tree_sig = _sign(log, checkpoint_body(origin, size, root))

    timestamp = 1796150000
    cosigs = []
    for w in witnesses:
        wpub = w.public_key().public_bytes_raw()
        cosigs.append(
            Cosignature(
                keyhash=key_hash(wpub),
                timestamp=timestamp,
                signature=_sign(w, cosigned_data(origin, size, root, timestamp)),
            )
        )
    witness_keys = {key_hash(w.public_key().public_bytes_raw()): w.public_key().public_bytes_raw() for w in witnesses}

    proof = SigsumProof(
        log_keyhash=key_hash(log_pub),
        leaf_keyhash=leaf_keyhash,
        leaf_signature=leaf_sig,
        tree_head=TreeHead(size=size, root_hash=root, signature=tree_sig),
        cosignatures=cosigs,
        inclusion=InclusionProof(leaf_index=0, node_hashes=[sibling]),
    )
    return message, proof, submitter_pub, log_pub, witness_keys


class TestSyntheticEndToEnd:
    def test_valid_proof_verifies(self):
        message, proof, sub_pub, log_pub, wkeys = _build_synthetic_tree()
        sigsum_verify.verify_proof(message, proof, sub_pub, log_pub, wkeys, quorum=2)

    def test_quorum_boundary(self):
        message, proof, sub_pub, log_pub, wkeys = _build_synthetic_tree()
        with pytest.raises(SigsumVerifyError, match="quorum"):
            sigsum_verify.verify_proof(message, proof, sub_pub, log_pub, wkeys, quorum=4)
        sigsum_verify.verify_proof(message, proof, sub_pub, log_pub, wkeys, quorum=3)

    def test_wrong_message_rejected(self):
        _, proof, sub_pub, log_pub, wkeys = _build_synthetic_tree()
        with pytest.raises(SigsumVerifyError):
            sigsum_verify.verify_proof(b"attacker controlled chain head", proof, sub_pub, log_pub, wkeys, quorum=2)

    def test_wrong_submitter_key_rejected(self):
        message, proof, _, log_pub, wkeys = _build_synthetic_tree()
        other = Ed25519PrivateKey.generate().public_key().public_bytes_raw()
        with pytest.raises(SigsumVerifyError, match="submitter"):
            sigsum_verify.verify_proof(message, proof, other, log_pub, wkeys, quorum=2)

    def test_wrong_log_key_rejected(self):
        message, proof, sub_pub, _, wkeys = _build_synthetic_tree()
        other = Ed25519PrivateKey.generate().public_key().public_bytes_raw()
        with pytest.raises(SigsumVerifyError, match="log keyhash"):
            sigsum_verify.verify_proof(message, proof, sub_pub, other, wkeys, quorum=2)

    def test_tampered_inclusion_rejected(self):
        message, proof, sub_pub, log_pub, wkeys = _build_synthetic_tree()
        proof.inclusion.node_hashes[0] = bytes(b ^ 1 for b in proof.inclusion.node_hashes[0])
        with pytest.raises(SigsumVerifyError):
            sigsum_verify.verify_proof(message, proof, sub_pub, log_pub, wkeys, quorum=2)

    def test_forged_cosignature_does_not_count_toward_quorum(self):
        message, proof, sub_pub, log_pub, wkeys = _build_synthetic_tree()
        proof.cosignatures[2].signature = bytes(64)
        with pytest.raises(SigsumVerifyError, match="quorum"):
            sigsum_verify.verify_proof(message, proof, sub_pub, log_pub, wkeys, quorum=3)
        sigsum_verify.verify_proof(message, proof, sub_pub, log_pub, wkeys, quorum=2)


class TestProofParsing:
    def test_roundtrip_parse_of_documented_format(self):
        message, proof, sub_pub, log_pub, wkeys = _build_synthetic_tree()
        text = (
            "version=2\n"
            f"log={proof.log_keyhash.hex()}\n"
            f"leaf={proof.leaf_keyhash.hex()} {proof.leaf_signature.hex()}\n"
            "\n"
            f"size={proof.tree_head.size}\n"
            f"root_hash={proof.tree_head.root_hash.hex()}\n"
            f"signature={proof.tree_head.signature.hex()}\n"
        )
        for cosig in proof.cosignatures:
            text += f"cosignature={cosig.keyhash.hex()} {cosig.timestamp} {cosig.signature.hex()}\n"
        text += "\nleaf_index=0\n"
        for node in proof.inclusion.node_hashes:
            text += f"node_hash={node.hex()}\n"
        parsed = sigsum_verify.parse_proof(text)
        sigsum_verify.verify_proof(message, parsed, sub_pub, log_pub, wkeys, quorum=2)

    def test_rejects_wrong_version(self):
        with pytest.raises(SigsumVerifyError, match="version"):
            sigsum_verify.parse_proof("version=1\nlog=00\nleaf=00\n\n\n")

    def test_rejects_missing_blocks(self):
        with pytest.raises(SigsumVerifyError):
            sigsum_verify.parse_proof("version=2\n")
