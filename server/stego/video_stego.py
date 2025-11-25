"""
Reliable, optimized video steganography using LSB method.
- Works for MP4 or AVI.
- Uses MJPG codec (lossless for LSB safety).
- Keeps FPS, frame count, and duration same as input.
- Adds debug prints for tracing embedding/extraction process.
"""

import cv2
import os
import numpy as np

MAGIC = b"STG0"
VERSION = 1
HEADER_LEN = 4 + 1 + 4  # MAGIC + version + payload length (bytes)

# You can toggle this to True for faster demo (only 1 frame processed)
FAST_MODE = False


def _bytes_to_bits(b: bytes) -> np.ndarray:
    """Convert bytes → numpy bits array (uint8)."""
    return np.unpackbits(np.frombuffer(b, dtype=np.uint8))


def _bits_to_bytes(bits: np.ndarray) -> bytes:
    """Convert numpy bits → bytes."""
    pad = (-len(bits)) % 8
    if pad:
        bits = np.concatenate([bits, np.zeros(pad, dtype=np.uint8)])
    return np.packbits(bits).tobytes()


def build_blob(payload: bytes) -> bytes:
    """Build header + payload."""
    return MAGIC + bytes([VERSION]) + len(payload).to_bytes(4, "big") + payload


def capacity_bytes(video_path: str) -> int:
    """Compute max payload capacity for a given video."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError("Cannot open video")
    frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    bits = frames * w * h * 3
    bytes_capacity = bits // 8
    usable = max(0, bytes_capacity - HEADER_LEN)
    print(f"[INFO] Capacity: {usable / 1024:.2f} KB available.")
    return usable


def embed(video_in: str, encrypted_bytes: bytes, out_path: str = None) -> str:
    """Embed encrypted data into video using pixel LSBs."""
    blob = build_blob(encrypted_bytes)
    bits = _bytes_to_bits(blob)
    cap = cv2.VideoCapture(video_in)
    if not cap.isOpened():
        raise ValueError("Cannot open video file")

    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    fourcc = cv2.VideoWriter_fourcc(*"MJPG")  # safer codec (no LSB loss)
    if not out_path:
        base, _ = os.path.splitext(video_in)
        out_path = base + ".stego.avi"

    writer = cv2.VideoWriter(out_path, fourcc, fps, (w, h))
    print(f"[INFO] Embedding into: {out_path}")
    print(f"[INFO] Total frames: {total_frames}, Resolution: {w}x{h}, FPS: {fps:.2f}")

    bit_idx = 0
    total_bits = total_frames * w * h * 3
    if len(bits) > total_bits:
        raise ValueError("Payload too large for video")

    frame_idx = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break

        frame = frame.astype(np.uint8)
        flat = frame.reshape(-1)

        bits_left = len(bits) - bit_idx
        chunk = min(bits_left, flat.size)
        if chunk > 0:
            # ensure uint8 operations (no overflow)
            flat[:chunk] = (flat[:chunk] & 0xFE) | bits[bit_idx:bit_idx + chunk]
            bit_idx += chunk

        frame = flat.reshape(frame.shape)
        writer.write(frame)
        frame_idx += 1

        if frame_idx % 30 == 0:
            print(f"[INFO] Processed {frame_idx}/{total_frames} frames...")

        if FAST_MODE and bit_idx >= len(bits):
            print("[DEBUG] FAST_MODE active – stopping after one frame.")
            break

    cap.release()
    writer.release()
    print(f"[✅] Embedding complete: {bit_idx} bits used.")
    return out_path


def extract(video_in: str) -> bytes:
    """Extract hidden data from video."""
    cap = cv2.VideoCapture(video_in)
    if not cap.isOpened():
        raise ValueError("Cannot open video file")

    bits = []
    frame_idx = 0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"[INFO] Extracting from {video_in} – {total_frames} frames.")

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        frame = frame.astype(np.uint8)
        flat = frame.reshape(-1)
        bits.extend(flat & 1)
        frame_idx += 1
        if frame_idx % 30 == 0:
            print(f"[INFO] Extracted {frame_idx}/{total_frames} frames...")

        if FAST_MODE:
            print("[DEBUG] FAST_MODE active – extracting only first frame.")
            break

    cap.release()
    bits = np.array(bits, dtype=np.uint8)

    header_bits = bits[: HEADER_LEN * 8]
    header = _bits_to_bytes(header_bits)
    if len(header) < HEADER_LEN or header[:4] != MAGIC:
        raise ValueError("❌ No valid payload (magic missing)")

    ver = header[4]
    if ver != VERSION:
        raise ValueError("Unsupported version")

    payload_len = int.from_bytes(header[5:9], "big")
    start = HEADER_LEN * 8
    end = start + payload_len * 8
    payload_bits = bits[start:end]
    if len(payload_bits) < payload_len * 8:
        raise ValueError("Incomplete payload")

    print(f"[✅] Extraction successful. {payload_len} bytes recovered.")
    return _bits_to_bytes(payload_bits)
