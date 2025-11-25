# Secure Stego — Conference-ready implementation

## Summary
Secure Stego is an application demonstrating secure steganography:
- Key derivation: PBKDF2-HMAC-SHA256 (200k iterations).
- Symmetric encryption: AES-GCM (nonce + auth).
- Embedding: LSB for PNG, WAV and MP4 containers.
- Header-based format detection and robust extraction.
