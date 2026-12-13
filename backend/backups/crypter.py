from backend.sentinel_core_bridge import decrypt_payload, encrypt_payload

ENCRYPTED_PREFIX = "enc:v2:aes-gcm:"


def is_encrypted_backup(payload: str) -> bool:
    """Returns True when payload carries sentinel-core AEAD v2 prefix."""
    return isinstance(payload, str) and payload.startswith(ENCRYPTED_PREFIX)


def encrypt_data(data: str, password: str) -> str:
    """Encrypts backup payload using Go sentinel-core AES-256-GCM AEAD + PBKDF2."""
    if not password:
        raise ValueError("backup_password_required")
    encrypted = encrypt_payload(data, password)
    if not is_encrypted_backup(encrypted):
        raise RuntimeError("sentinel-core encryption failed")
    return encrypted


def decrypt_data(encrypted_str: str, password: str) -> str:
    """Decrypts backup payload encrypted by Go sentinel-core AEAD."""
    if not is_encrypted_backup(encrypted_str):
        raise ValueError("backup_unsupported_encryption_format")
    if not password:
        raise ValueError("backup_password_required")
    plaintext = decrypt_payload(encrypted_str, password)
    if not plaintext:
        raise ValueError("backup_invalid_encrypted_data")
    return plaintext
