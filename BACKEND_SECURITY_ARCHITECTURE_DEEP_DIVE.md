# Backend Security Architecture Deep Dive

This document describes the FastAPI backend as implemented in this repository. It follows the route-to-service-to-database/storage execution paths and distinguishes implemented controls from recommendations. No application code was changed to produce it. Example identifiers and record values below are illustrative; environment secrets and credentials are intentionally not reproduced.

## 1. Project Overview

The backend is a FastAPI application using SQLAlchemy, SQLite by default, Argon2id password hashing, signed JWT bearer tokens, AES-256-GCM file encryption, and SHA-256 plaintext checksums. Its main jobs are:

- Register and authenticate users.
- Store uploaded files as encrypted `.enc` blobs and retain their metadata in a relational database.
- Apply per-file owner and ACL authorization.
- Decrypt and verify files only after an authorized download request.
- Record selected security and file-operation events in `access_logs`.

The API is mounted below `/api`. The application factory and startup work are in [backend/app/main.py](backend/app/main.py); configuration is in [backend/app/core/config.py](backend/app/core/config.py).

## 2. Backend Architecture

The implementation is divided into:

- **Routers**: HTTP request parsing, dependency wiring, response status and response construction.
- **Services**: encryption, integrity checks, ACL decisions, and audit-log creation.
- **Models**: SQLAlchemy representations of users, files, ACL entries, and logs.
- **Schemas**: Pydantic request validation and safe API response shapes.
- **Core**: configuration, database session lifecycle, password/JWT helpers, and authentication dependencies.

The default database is SQLite. The encrypted storage directory is resolved from configuration and created during startup. The database contains encryption metadata and file metadata; the file blob itself is written separately to disk.

### Configuration and environment

`Settings` in [backend/app/core/config.py](backend/app/core/config.py) reads process environment variables and the backend `.env` file. No actual `.env` values are reproduced here.

| Setting | Purpose |
|---|---|
| `APP_NAME` | FastAPI application title |
| `ENVIRONMENT` | Environment mode; production triggers selected secret checks |
| `API_PREFIX` | Router/health endpoint prefix |
| `DATABASE_URL` | SQLAlchemy database connection |
| `JWT_SECRET_KEY` | JWT signing and verification key |
| `JWT_ALGORITHM` | JWT algorithm passed to PyJWT |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | JWT lifetime |
| `FILE_MASTER_KEY` | Base64-encoded 32-byte KEK |
| `STORAGE_DIR` | Encrypted file root; relative values resolve from the backend directory |
| `MAX_FILE_SIZE_BYTES` | Maximum bytes read by the upload route |
| `ALLOWED_EXTENSIONS` | Upload extension allow-list |
| `CORS_ORIGINS` | Allowed browser origins; configured middleware also allows credentials, methods, and headers |
| `ADMIN_USERNAME`, `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Fixed administrator seed account settings |

The master-key validator checks valid Base64 and exactly 32 decoded bytes. Production validation rejects the built-in development JWT and file-key placeholders and requires the JWT string to be at least 32 characters; it does not validate the administrator password. Configuration is cached with `lru_cache`.

### Routes exposed

| Method | Route | Purpose / access |
|---|---|---|
| POST | `/api/auth/register` | Register a regular user |
| POST | `/api/auth/login` | JSON login and JWT response |
| POST | `/api/auth/token` | OAuth2 password-form token endpoint |
| GET | `/api/auth/me` | Current authenticated profile |
| POST | `/api/auth/logout` | Authenticated acknowledgement; client discards token |
| GET | `/api/health` | API/database connectivity |
| GET | `/api/files` | List caller-owned files |
| GET | `/api/files/shared` | List files with an ACL entry for caller |
| POST | `/api/files/upload` | Validate, hash, encrypt, and save a new file |
| GET | `/api/files/{file_id}` | File metadata; owner or `can_read` |
| PUT | `/api/files/{file_id}/content` | Replace file; owner or `can_write` |
| GET | `/api/files/{file_id}/download` | Decrypt and return file; owner or `can_read` |
| DELETE | `/api/files/{file_id}` | Delete file; owner or `can_delete` |
| GET | `/api/permissions/file/{file_id}` | List ACL entries; owner or `can_share` |
| POST | `/api/permissions/file/{file_id}` | Grant/update ACL; owner or `can_share` |
| DELETE | `/api/permissions/file/{file_id}/user/{target_user_id}` | Revoke ACL; owner or `can_share` |
| GET | `/api/users/search?q=...` | Authenticated recipient search |
| GET | `/api/logs` | Read scoped logs; admins see system-wide logs |
| GET | `/api/admin/overview` | Admin-only counts and storage totals |
| GET | `/api/admin/users` | Admin-only user and storage list |
| PATCH | `/api/admin/users/{user_id}/status` | Admin-only block/unblock |
| DELETE | `/api/admin/users/{user_id}` | Admin-only permanent user removal |

## 3. Complete Request Lifecycle

1. FastAPI matches the HTTP method and route, parses path/query/body or multipart data, and validates declared Pydantic inputs.
2. Protected routes depend on `get_current_user`. The OAuth2 bearer dependency extracts the token; the backend verifies the JWT and loads the corresponding current `User` row.
3. The route receives a SQLAlchemy session from `get_db`. The session is closed in the dependency's `finally` block after the request.
4. The route performs its business checks, including resource lookup and ACL checks where appropriate.
5. Services perform encryption, hashing, permission calculations, or audit logging. ORM operations commit at the route/service points shown below.
6. FastAPI serializes the declared response schema. For example, `FileResponse` intentionally omits the storage path, nonce, and wrapped key reference.

At startup the lifespan function creates the storage directory, calls `Base.metadata.create_all`, applies two idempotent SQLite column additions for older databases (`access_logs.file_owner_id` and `users.is_active`), and ensures the configured fixed administrator exists and is active. These are not versioned migrations; see the audit section.

## 4. File Upload Workflow

Implemented in `upload_file` in [backend/app/routers/files.py](backend/app/routers/files.py), with cryptography in [backend/app/services/encryption.py](backend/app/services/encryption.py) and hashing in [backend/app/services/integrity.py](backend/app/services/integrity.py).

1. **Authentication**: `get_current_user` validates the bearer JWT and loads an active user before the route runs. A missing/invalid token is rejected with 401; an inactive account receives 403.
2. **Filename/extension validation**: `_sanitize_filename` takes the basename, rejects missing/invalid names, and allows only the configured extension allow-list. A disallowed extension returns 400. This is an extension check, not content-type or file-signature verification.
3. **Bounded read**: `_read_bounded_upload` reads the `UploadFile` in chunks of up to 1 MiB and rejects a total greater than the configured maximum with 413. It then joins the chunks into one in-memory `bytes` value. The default configuration limit is 25 MiB; deployments can override it.
4. **Identifier and path**: a random UUID is generated for `file_id`; the disk name is `<file_id>.enc`. `_resolve_storage_path` resolves it below the configured storage root and rejects a path that escapes that root.
5. **Plaintext digest**: SHA-256 is calculated over the exact bytes received, before encryption. This creates a reference digest for the original content rather than for randomized ciphertext.
6. **Encryption**: `encrypt_file_bytes` creates a fresh random 256-bit DEK, encrypts the plaintext using AES-GCM with a fresh 12-byte file nonce and the UUID as AAD, then wraps the DEK under the configured master key using another fresh 12-byte nonce and the same AAD.
7. **Disk write**: only the AES-GCM output (ciphertext followed by the GCM tag) is written to the `.enc` file. The application does not write the original plaintext as its permanent file blob.
8. **Database row**: a `File` row records owner, original display name, supplied content type (or a fallback), relative storage name, `encrypted=True`, Base64 file nonce, Base64 key envelope, plaintext SHA-256, plaintext byte size, and upload time.
9. **Audit and commit**: the route stages a `file_uploaded` success log in the same SQL transaction, commits both, and refreshes the file row. If the database transaction fails, it rolls back and attempts to remove the newly written encrypted file before re-raising the error.
10. **Response**: the response schema returns safe metadata; it does not return the path or encryption key envelope.

The file bytes are held in memory during hashing and encryption. FastAPI/Starlette also handles the multipart `UploadFile`; this route does not configure or control the multipart parser's temporary-file behavior. “Not persisted as the application’s file blob” therefore does not mean plaintext can never exist in transient process or upload-spooling memory/storage.

## 5. Encryption Architecture

This is envelope encryption:

```text
plaintext file
    │ AES-256-GCM, per-file DEK + file nonce + file_id AAD
    ▼
ciphertext || file authentication tag ───────────────► <file_id>.enc

per-file DEK
    │ AES-256-GCM, master KEK + separate wrap nonce + same AAD
    ▼
wrapped DEK || wrapping authentication tag
    │ prepend wrap nonce, Base64 encode
    ▼
File.encryption_key_reference
```

The DEK is a randomly generated 32-byte key used for one file encryption operation. The KEK is the configured 32-byte master key used to encrypt (wrap) DEKs, not file contents. The design keeps plaintext DEKs out of the database while allowing each encrypted file to be opened using its stored wrapped key and the external master key.

SHA-256 and AES-GCM serve related but distinct checks. SHA-256 compares the recovered plaintext with its database reference digest. AES-GCM authenticates ciphertext and wrapped-key data using secret keys. The SHA digest is not keyed and is not a substitute for a MAC or authenticated encryption.

## 6. AES-256-GCM Explained

AES is a symmetric block cipher: encryption and decryption use the same secret key. GCM (Galois/Counter Mode) turns AES into an authenticated-encryption construction. The `cryptography` library's `AESGCM.encrypt` returns ciphertext with a 16-byte authentication tag appended; `decrypt` verifies that tag before returning plaintext.

In this backend the file encryption key is 256 bits (32 bytes). AES-GCM provides:

- **Confidentiality**: without the DEK, stored ciphertext should not reveal file contents.
- **Ciphertext authenticity/integrity**: changing ciphertext, nonce, AAD, or key causes tag verification to fail rather than returning accepted plaintext.

The API call is `AESGCM(dek).encrypt(file_nonce, plaintext, aad)`. The wrapped DEK is itself encrypted and authenticated by `AESGCM(master_key).encrypt(wrap_nonce, dek, aad)`. The library handles tag generation and verification; the application does not split or store a separate tag field.

## 7. Envelope Encryption: DEK and KEK

- **DEK (Data Encryption Key)**: generated for each call to `encrypt_file_bytes`; encrypts that file's bytes. A new DEK limits the effect of one DEK exposure and avoids using a single data key across all files.
- **KEK (Key Encryption Key)**: the configured master key; encrypts the DEK. It is read from application settings and is not stored in the file database by this code.
- **Envelope**: the reference field contains `Base64(wrap_nonce || wrapped_DEK_and_tag)`. With the current format, a 12-byte nonce precedes a wrapped 32-byte DEK plus its 16-byte GCM tag. The separate `encryption_nonce` field is `Base64(file_nonce)`.

The master key does not encrypt whole files: wrapping a small DEK makes master-key rotation/re-wrapping a tractable operation and avoids using the same key directly over all file data. The project currently does not implement rotation, however. If the master key is lost, the wrapped DEKs cannot be recovered and files cannot be decrypted. If a different key is configured, unwrapping fails authentication. Replacing the key without first re-wrapping every DEK makes existing files unavailable.

Base64 is only a text encoding for binary nonce/key-envelope bytes. It does not encrypt or make the metadata secret.

## 8. Nonces and AAD

`NONCE_SIZE` is 12 bytes (96 bits), and `os.urandom(12)` supplies both file and wrap nonces. AES-GCM nonces are not secret; they must be available to decrypt. Their essential property is uniqueness for a given key. Reusing a nonce with the same AES-GCM key can severely undermine confidentiality and authentication. Fresh per-file DEKs reduce cross-file reuse risk, and fresh random wrap nonces are generated for DEK wrapping.

AAD (Additional Authenticated Data) is authenticated but not encrypted. `_aad_for_file(file_id)` returns the canonical UUID string encoded as UTF-8. Both the file bytes and DEK envelope use this AAD. This binds both ciphertext and wrapped DEK to the file identifier: changing the identifier or swapping encryption material between records causes authentication failure. It does not authenticate every database field; filename, content type, size, owner, and stored SHA value are not included in this AAD.

## 9. Authentication Tags

AES-GCM appends a 16-byte tag to the output of each encryption. For the file, the tag is part of the stored `.enc` bytes. For the wrapped DEK, it is part of the Base64-decoded wrapped-key portion. Decryption checks each tag:

1. The KEK must authenticate and unwrap the DEK first.
2. The DEK must authenticate and decrypt the file ciphertext second.

Modified ciphertext, a corrupted wrapped DEK, wrong master key, or mismatched AAD produces an `InvalidTag`, which the service converts to `DecryptionError`. A malformed Base64 value or incorrect nonce/envelope length also becomes `DecryptionError`. The route logs an `integrity_failure` and returns HTTP 500 for a decryption failure.

## 10. SHA-256 Integrity Verification

`compute_sha256(data)` in [backend/app/services/integrity.py](backend/app/services/integrity.py) calls Python's `hashlib.sha256(data).hexdigest()`. SHA-256 is a one-way cryptographic hash: it maps arbitrary-length input to a 256-bit digest. Its hexadecimal representation uses 64 characters because each hex character represents four bits. It is designed to be computationally infeasible to reconstruct the input from the digest, and a small input change is expected to produce a very different digest.

`verify_sha256(data, expected_hash)` recomputes the digest and uses `hmac.compare_digest(actual_hash, expected_hash.lower())`. The helper performs a timing-resistant comparison of the strings' contents; lowercasing permits an uppercase hex representation. This reduces content-dependent timing leakage during equality checking. It does not hide all metadata (for example, input lengths can be observable), make SHA-256 secret, or provide a keyed authentication guarantee.

Why hash before encryption and verify after decryption:

1. Before encryption, the backend records a stable digest of the original plaintext.
2. At download, it first authenticates/decrypts with AES-GCM, then compares the recovered plaintext digest against the stored value.
3. A match confirms that the recovered bytes agree with the database's stored reference digest; a mismatch is logged and returned as HTTP 500.

SHA-256 alone provides neither confidentiality nor protection against an attacker who can alter both a file and its unkeyed hash. AES-GCM is the cryptographic authenticity check on ciphertext. The separate digest is a plaintext-level consistency check and helps identify mismatch between decrypted content and database metadata.

Security properties in this project:

- **Confidentiality**: AES-GCM ciphertext and secret DEK/KEK protect file bytes.
- **Integrity/authentication of ciphertext**: AES-GCM tag checks data under the correct secret key and AAD.
- **Plaintext consistency**: SHA-256 compares decrypted bytes with the stored digest.
- **Authentication**: JWT bearer token identifies the active account making the request.
- **Authorization**: owner rules, ACL flags, and admin role dependencies decide which operation that account may perform.

## 11. File Download and Decryption Workflow

Implemented by `download_file` in [backend/app/routers/files.py](backend/app/routers/files.py):

1. FastAPI resolves `file_id`, `get_current_user`, and the database session. Invalid/missing/expired JWTs return 401; blocked users return 403.
2. `_get_file_or_404` loads the record. A nonexistent ID returns 404.
3. `assert_file_permission(..., "can_read")` grants owners implicit full permissions or checks the user's ACL. Denial is logged as `unauthorized_access` and returns 403.
4. The relative disk path is resolved below the configured storage root. If the encrypted blob is missing, the route logs `integrity_failure` and returns 404.
5. Ciphertext is read fully into memory.
6. `decrypt_file_bytes` strictly Base64-decodes both metadata values, checks the nonce/envelope lengths, splits out the wrap nonce, and unwraps the DEK using the KEK and file-ID AAD. A wrapping tag failure stops the flow.
7. The DEK decrypts the file ciphertext using the file nonce and same AAD. AES-GCM validates the file tag before plaintext is returned.
8. `verify_sha256` checks the plaintext against `File.sha256_hash`. A mismatch is logged and returns HTTP 500; plaintext is not sent.
9. On success, the route records `file_downloaded`, returns the plaintext bytes as an attachment, uses the stored content type, sanitizes the response filename, and sends the stored digest in `X-File-SHA256`.

The order is important: authorization happens before storage access; key unwrapping must succeed before file decryption; AES-GCM must authenticate the ciphertext before the application accepts plaintext; and the SHA comparison completes before any file bytes are returned.

The route reads the entire ciphertext and plaintext into memory rather than streaming the response. It does not separately re-check a download size limit.

## 12. Authentication and JWT

Registration is implemented in [backend/app/routers/auth.py](backend/app/routers/auth.py). Pydantic validates username length and allowed characters, email format and normalization, and password length. Registration assigns the `"user"` role and stores `hash_password(password)`, never the submitted password. `hash_password` uses Argon2id via `argon2-cffi`; each hash has a random salt. Login calls `verify_password`, which safely returns false for mismatch or invalid stored hashes.

Successful login creates a signed JWT containing `sub` (user UUID), `role`, `iat`, `exp`, and `jti`. Token expiration comes from configuration. `decode_access_token` verifies the signature using the configured algorithm and requires `sub`, `exp`, and `iat`. `get_current_user` parses `sub` as a UUID, loads the current `User` row, rejects deleted users, and rejects inactive users. Authorization uses the current database user, so changing a user's role or active status affects later requests even when their token was already issued. The role claim is included in the token but role checks use the loaded user row.

`require_role("admin")` implements admin RBAC. Registration cannot submit a role. `logout` is stateless: it returns a message telling the client to discard its token, but the backend does not revoke the JWT or use `jti` as a denylist.

## 13. Authorization and ACL

`FilePermission` is a per-file, per-user ACL row with `can_read`, `can_write`, `can_delete`, and `can_share`. The `(file_id, user_id)` pair is unique. `get_effective_permissions` grants the file owner all four flags; for others it returns the saved row or all-false defaults.

`assert_file_permission` is used by file metadata, replacement, download, delete, and permission-management routes. It records denied attempts for an existing file and returns 403. The permission meanings in current routes are:

- `can_read`: metadata and download.
- `can_write`: replace encrypted content.
- `can_delete`: delete the file.
- `can_share`: list, grant/update, or revoke ACL entries.

A non-owner with `can_share` may grant permissions to another registered user, including delegating `can_share`; the owner cannot have their own ACL changed. ACL revocation takes effect on subsequent requests because permissions are read from the database each time. Admin role alone does not bypass per-file ACL checks for file downloads.

The API returns 404 for a nonexistent file and 403 for an existing file that the authenticated caller cannot read, so an authenticated caller can distinguish those cases by probing IDs.

## 14. Database and Storage Architecture

Models are defined in [backend/app/models/](backend/app/models/):

| Table | Important fields and relationships |
|---|---|
| `users` | UUID primary key, unique username/email, Argon2 password hash, role, active flag, creation time; owns files, ACL entries, and actor logs |
| `files` | UUID, owner FK, filename/content type, relative storage name, encrypted flag, nonce, wrapped-DEK reference, SHA-256, plaintext size, upload time |
| `file_permissions` | UUID, file/user FKs, four ACL booleans, grant time; unique file/user pair |
| `access_logs` | UUID, nullable actor/file/file-owner FKs, action, IP, timestamp, status, free-text details |

Foreign-key behavior includes cascade deletion for owned files and ACL rows, and `SET NULL` for log references when users/files are removed. SQLite foreign-key enforcement is explicitly enabled on connections in [backend/app/core/database.py](backend/app/core/database.py).

The encrypted storage file is named with the UUID and `.enc` suffix; its relative name is stored in `files.storage_path`. On disk it contains ciphertext plus the file AES-GCM tag. The database stores plaintext descriptive metadata and encryption metadata, but not the plaintext DEK or file plaintext. API `FileResponse` does not expose the storage path, nonce, or wrapped DEK reference.

Illustrative row shape (values are placeholders, not actual user data):

```text
file_id:                    11111111-2222-4333-8444-555555555555
owner_id:                   <owner UUID>
filename:                   report.pdf
content_type:               application/pdf
storage_path:               11111111-2222-4333-8444-555555555555.enc
encrypted:                  true
encryption_nonce:           <Base64 of 12-byte file nonce>
encryption_key_reference:   <Base64 of 12-byte wrap nonce + wrapped DEK + tag>
sha256_hash:                <64-character lowercase hex digest>
file_size:                  <original plaintext byte count>
uploaded_at:                <UTC timestamp>
```

This project uses `create_all` and two small idempotent column additions rather than a migration framework. Existing-database schema evolution beyond those additions is not managed by a versioned migration history.

## 15. Audit Logging

`record_access_log` in [backend/app/services/audit.py](backend/app/services/audit.py) persists action, status, optional actor/file/file-owner IDs, timestamp, IP, and free-text details. If a request is available, IP is taken from the first `X-Forwarded-For` value or the socket peer. The code trusts that header as received; it does not validate that the request came through a trusted proxy.

Events recorded by current call sites include uploads, updates, downloads, file deletion, ACL grants/updates/revocation, denied ACL access, missing encrypted storage, decryption/hash failures, user block/unblock/delete, and blocked-account login attempts. Normal successful login, most failed login attempts, unauthenticated requests rejected before route execution, ordinary metadata/list/search access, and logout are not audited by these call sites.

Logs are database rows. `GET /api/logs` lets regular users see logs where they are the actor or where the file is/was owned by them; admins can see system-wide activity. It supports action, status, and file filters and limits a page to at most 200 rows. Log retention, tamper-evident storage, external log forwarding, and a dedicated immutable audit store are not implemented. Deletion can null foreign-key references, though details may retain identifiers/text.

## 16. Error Handling

| Scenario | Implemented behavior |
|---|---|
| Empty/invalid filename or unsupported extension | 400 from `_sanitize_filename` |
| Upload exceeds configured byte limit | 413 |
| Invalid registration or ACL request schema | FastAPI/Pydantic 422 |
| Duplicate username/email | 409 |
| Invalid login credentials | 401 with generic credential message |
| Blocked user login or API request | 403; blocked login attempt is logged |
| Missing/invalid/expired JWT | 401 |
| Existing file without required ACL permission | `unauthorized_access` log, then 403 |
| File ID does not exist | 404 |
| Encrypted blob missing | `integrity_failure` log, then 404 |
| Invalid/corrupted nonce, envelope, key, AAD, or ciphertext tag | `DecryptionError`, `integrity_failure` log, then 500 |
| Decrypted bytes do not match stored SHA-256 | `integrity_failure` log, then 500 |
| Database failure during upload transaction | rollback, attempt to unlink the just-written encrypted blob, then re-raise |
| Other unexpected database/I/O failure | No application-wide custom exception handler; framework handles it as a server error |

Replacing content attempts to restore prior ciphertext if its database transaction fails and the old blob was readable. File deletion commits the database deletion before unlinking the blob; user deletion commits related database deletion before unlinking collected encrypted files. A filesystem failure after those commits can leave an orphaned encrypted blob. These are consistency/recovery limitations, not evidence that plaintext is returned.

## 17. Security Design Decisions: Why We Did Things This Way

| Choice | Problem addressed / benefit | What can go wrong without it or current limitation |
|---|---|---|
| Per-file DEK | Limits a data key's scope and enables independent file encryption | One shared file key increases blast radius and couples all files to one key |
| KEK wrapping DEKs | Keeps plaintext DEKs out of database records; one external master key protects many small keys | Losing the KEK makes all corresponding files unavailable; key rotation procedure is absent |
| AES-256-GCM | Encrypts and authenticates file bytes in one established AEAD operation | Encryption without authentication could accept modified ciphertext |
| Separate fresh 12-byte nonces | Supplies GCM's per-encryption input while avoiding nonce reuse under the same key | Reuse with the same key can break confidentiality/authentication |
| File UUID as AAD | Binds encrypted bytes and DEK envelope to the record identifier without encrypting the identifier | Without binding, a ciphertext/key envelope might be swapped across file records |
| Nonce stored with metadata | Decryption needs the exact nonce; nonce secrecy is unnecessary | Losing or corrupting it prevents authentication/decryption |
| Wrapped DEK stored, not raw DEK | Database exposure alone does not directly reveal the data key if the KEK remains secret | Storing a raw DEK beside ciphertext would negate this separation |
| SHA-256 before encryption and after decryption | Compares the exact original bytes against a stored reference | Hashing only ciphertext would not directly compare recovered plaintext; SHA remains unkeyed |
| Constant-time digest comparison | Avoids content-dependent early-exit equality checks | Ordinary string equality may reveal mismatch position through timing |
| KEK outside file database | Separates key material from file records and storage blobs | Configuration exposure or key loss still compromises/deprives all files |
| ACL check before download | Prevents unauthorized callers from reading file bytes through the endpoint | Authentication alone only identifies a user; it does not grant file access |
| Store encrypted blob, not permanent plaintext | Reduces plaintext exposure if the storage directory is copied | Plaintext still exists transiently during upload/decryption and may be present in framework spooling or process memory |

The configured 12-byte nonce follows the standard GCM nonce size used by the library/API. Nonces are public metadata, not passwords or keys.

## 18. End-to-End Architecture Diagrams

### Upload

```mermaid
sequenceDiagram
    participant C as Client
    participant R as FastAPI files router
    participant A as Auth dependency
    participant I as Integrity service
    participant E as Encryption service
    participant D as Database
    participant S as Encrypted storage
    C->>R: Multipart file + Bearer JWT
    R->>A: Resolve current user
    A->>D: Verify JWT subject / load active user
    A-->>R: User
    R->>R: Sanitize filename, check extension, bounded read
    R->>I: SHA-256(plaintext)
    R->>E: Encrypt(plaintext, file_id)
    E->>E: Generate DEK + file nonce; AES-GCM with file_id AAD
    E->>E: Wrap DEK with KEK + wrap nonce + same AAD
    E-->>R: Ciphertext, nonce, wrapped-DEK reference
    R->>S: Write ciphertext || tag to <file_id>.enc
    R->>D: Insert file metadata + upload audit log; commit
    R-->>C: Safe file metadata response
```

### Encryption and key wrapping

```mermaid
flowchart LR
    P[Plaintext bytes] -->|AES-256-GCM, DEK, file nonce, file_id AAD| C[Ciphertext || GCM tag]
    C --> FS[UUID.enc storage]
    DEK[Random 256-bit DEK] -->|AES-256-GCM, KEK, wrap nonce, file_id AAD| W[Wrapped DEK || wrap tag]
    W --> B[Prepend wrap nonce; Base64]
    B --> DB[(File encryption_key_reference)]
    FN[File nonce; Base64] --> DB2[(File encryption_nonce)]
    KEK[Configured master key] -. external to file record .-> W
```

### Download and verification

```mermaid
sequenceDiagram
    participant C as Client
    participant R as FastAPI files router
    participant A as Auth / ACL
    participant S as Encrypted storage
    participant E as Encryption service
    participant I as Integrity service
    participant D as Database
    C->>R: GET download + Bearer JWT
    R->>A: Validate active user; require can_read
    A->>D: Load user, file, ACL
    A-->>R: Authorized
    R->>S: Read encrypted blob
    S-->>R: Ciphertext || tag
    R->>E: Decode metadata; unwrap DEK; decrypt/authenticate ciphertext
    E-->>R: Authenticated plaintext or DecryptionError
    R->>I: Compare SHA-256(plaintext) with stored hash
    I-->>R: Match or mismatch
    R->>D: Record download or integrity-failure event
    R-->>C: Attachment only on successful checks
```

### SHA-256 check

```mermaid
flowchart LR
    U[Upload plaintext] --> H1[compute_sha256]
    H1 --> DB[(Store 64-char digest)]
    C[Encrypted file] --> G[AEAD decrypt and tag verification]
    G --> P[Recovered plaintext]
    P --> H2[compute_sha256]
    DB --> V[verify_sha256 with compare_digest]
    H2 --> V
    V -->|match| OK[Return attachment]
    V -->|mismatch| FAIL[Log integrity_failure; return 500]
```

### Authentication and authorization

```mermaid
flowchart TD
    L[Login identifier + password] --> Q[Find user]
    Q --> PH[Argon2id verify]
    PH -->|valid and active| JWT[Issue signed JWT]
    JWT --> Req[Protected request with Bearer token]
    Req --> DV[Verify signature, expiry, required claims]
    DV --> U[Load current user row]
    U --> Active{Active?}
    Active -->|No| Deny[403]
    Active -->|Yes| RBAC{Admin role required?}
    RBAC -->|Yes| Role{Current DB role is admin?}
    Role -->|No| Deny
    Role -->|Yes| Allow[Proceed]
    RBAC -->|No| ACL{Owner or required ACL flag?}
    ACL -->|No| Deny
    ACL -->|Yes| Allow
```

### Database and file storage

```mermaid
erDiagram
    USERS ||--o{ FILES : owns
    USERS ||--o{ FILE_PERMISSIONS : receives
    FILES ||--o{ FILE_PERMISSIONS : controls
    USERS ||--o{ ACCESS_LOGS : actor
    USERS o|--o{ ACCESS_LOGS : file_owner
    FILES o|--o{ ACCESS_LOGS : subject
    FILES }o--|| ENCRYPTED_BLOB : storage_path
    USERS {
      uuid user_id PK
      string username
      string email
      string password_hash
      string role
      boolean is_active
    }
    FILES {
      uuid file_id PK
      uuid owner_id FK
      string filename
      string storage_path
      string encryption_nonce
      string encryption_key_reference
      string sha256_hash
      bigint file_size
    }
    FILE_PERMISSIONS {
      uuid permission_id PK
      uuid file_id FK
      uuid user_id FK
      boolean can_read
      boolean can_write
      boolean can_delete
      boolean can_share
    }
    ACCESS_LOGS {
      uuid log_id PK
      uuid user_id FK
      uuid file_id FK
      string action
      string status
      datetime timestamp
    }
```

## 19. File-by-File Code Explanation

### Application/core

| File | Responsibility and connections |
|---|---|
| [backend/app/main.py](backend/app/main.py) | Builds the FastAPI app, installs CORS, mounts routers, defines health endpoint, initializes tables/storage and seeds the fixed admin. |
| [backend/app/core/config.py](backend/app/core/config.py) | Loads typed settings from process environment or backend `.env`, validates Base64 master-key length, resolves storage path, and checks selected production key placeholders. |
| [backend/app/core/database.py](backend/app/core/database.py) | Builds the SQLAlchemy engine/session factory, enables SQLite foreign keys, yields one DB session per request. |
| [backend/app/core/security.py](backend/app/core/security.py) | Argon2id hash/verify, JWT encode/decode, current-user dependency, and role dependency factory. Used by auth and protected routers. |
| [backend/app/__init__.py](backend/app/__init__.py) | Package initializer; no application behavior. |

### Models

| File | Responsibility |
|---|---|
| [backend/app/models/user.py](backend/app/models/user.py) | User identity, password hash, role/active state, and relationships to owned files, ACLs, and actor logs. |
| [backend/app/models/file.py](backend/app/models/file.py) | File metadata, encrypted-storage reference, nonce, wrapped DEK, SHA digest, size, and owner relationship. |
| [backend/app/models/permission.py](backend/app/models/permission.py) | Per-file ACL flags and uniqueness constraint for each file/user pair. |
| [backend/app/models/access_log.py](backend/app/models/access_log.py) | Audit event data and optional actor/file/file-owner foreign keys. |
| [backend/app/models/__init__.py](backend/app/models/__init__.py) | Imports model classes so SQLAlchemy metadata sees all mapped tables during startup. |

### Services

| File | Responsibility |
|---|---|
| [backend/app/services/encryption.py](backend/app/services/encryption.py) | Fresh DEK/nonces, file AES-GCM encryption, DEK wrapping, Base64 envelope format, authenticated decryption, and `DecryptionError`. |
| [backend/app/services/integrity.py](backend/app/services/integrity.py) | Plain SHA-256 digest and timing-resistant digest comparison. Called at upload and download. |
| [backend/app/services/access_control.py](backend/app/services/access_control.py) | Effective owner/ACL permissions; emits denied-access audit event and raises 403 when a required flag is absent. |
| [backend/app/services/audit.py](backend/app/services/audit.py) | Extracts request IP and persists access-log rows. |
| [backend/app/services/__init__.py](backend/app/services/__init__.py) | Package initializer. |

### Routers

| File | Responsibility |
|---|---|
| [backend/app/routers/auth.py](backend/app/routers/auth.py) | Register/login/token/me/logout endpoints and user lookup/password verification. |
| [backend/app/routers/files.py](backend/app/routers/files.py) | Upload/list/shared-list/metadata/replace/download/delete flows; filename/path/size validation and integration of encryption, hashing, ACL, and audit services. |
| [backend/app/routers/permissions.py](backend/app/routers/permissions.py) | List, grant/update, and revoke ACL entries; only owner or `can_share` may manage them. |
| [backend/app/routers/users.py](backend/app/routers/users.py) | Authenticated search for active sharing recipients; returns minimal identity fields. |
| [backend/app/routers/logs.py](backend/app/routers/logs.py) | Filtered audit-log query with owner/actor scope for regular users and global scope for admins. |
| [backend/app/routers/admin.py](backend/app/routers/admin.py) | Role-protected overview, user list, account status changes, and permanent user/file cleanup. |
| [backend/app/routers/__init__.py](backend/app/routers/__init__.py) | Package initializer. |

### Schemas and tests

| File | Responsibility |
|---|---|
| [backend/app/schemas/auth.py](backend/app/schemas/auth.py) | Registration/login, token, user-profile, and message request/response models. `UserResponse` omits password hash. |
| [backend/app/schemas/file.py](backend/app/schemas/file.py) | Safe file metadata/list/shared-file response models; excludes internal encryption/storage fields. |
| [backend/app/schemas/permission.py](backend/app/schemas/permission.py) | ACL flags, grant-request target/flag validation, and permission response models. |
| [backend/app/schemas/log.py](backend/app/schemas/log.py) | Audit-log response and list shapes. |
| [backend/app/schemas/admin.py](backend/app/schemas/admin.py) | Admin user, status request, and overview response models. |
| [backend/app/schemas/__init__.py](backend/app/schemas/__init__.py) | Package initializer. |
| [backend/tests/conftest.py](backend/tests/conftest.py) | Builds isolated SQLite/storage fixtures, overrides the database dependency, and supplies registration/login helper. |
| [backend/tests/test_security_and_crypto.py](backend/tests/test_security_and_crypto.py) | Tests Argon2id, JWT tamper/expiry, AES-GCM round-trip/tampering/wrong key/AAD, and SHA behavior. |
| [backend/tests/test_files_api.py](backend/tests/test_files_api.py) | Tests health, upload validation/encryption-at-rest, ACL behavior, download integrity failures, and deletion. |
| [backend/tests/test_auth_api.py](backend/tests/test_auth_api.py) | Tests registration/login, token validation, logout acknowledgement, and RBAC dependency. |
| [backend/tests/test_permissions_and_logs.py](backend/tests/test_permissions_and_logs.py) | Tests search, ACL lifecycle/delegation, and audit log behavior/scoping. |
| [backend/tests/test_admin_rbac.py](backend/tests/test_admin_rbac.py) | Tests fixed-admin seeding, access restrictions, block/unblock, user deletion, and cleanup. |
| [backend/tests/__init__.py](backend/tests/__init__.py) | Test package initializer. |

Dependencies are declared in [backend/requirements.txt](backend/requirements.txt). No standalone repository pattern or migration directory is present in the inspected backend tree.

The backend directory also contains `.env.example` and `secure_files.db`. The first is a configuration template and the second is runtime database data; neither is reproduced in this document. The actual environment file and its values are not included here.

## 20. Security Audit and Recommendations

No critical finding was confirmed by this code review. The following items are tied to specific implementation evidence; severity reflects likely impact if the stated condition applies.

### High — Development fallback credentials/keys need strict deployment controls

**Confirmed evidence:** [backend/app/core/config.py](backend/app/core/config.py) defines development defaults for JWT signing, the file master key, and fixed administrator credentials. Production validation rejects the placeholder JWT key and placeholder file key, but it does not validate that the administrator password was changed. Startup seeds the administrator using configured credentials when absent.

**Risk/condition:** If a deployment uses fallback credentials or an unchanged admin password, an attacker who knows or obtains them may gain administrator access; predictable JWT or KEK material can undermine token or file confidentiality. No actual environment values are reproduced here.

**Recommendation:** Require an explicit deployment secret source; fail closed in production for every default credential, including the seeded administrator password. Generate independent high-entropy JWT and file keys, restrict access to them, and rotate any key that may have been used with a known default. Avoid keeping deployable credentials in source-controlled configuration.

### Medium — No login throttling or credential-stuffing controls

**Confirmed evidence:** Authentication routes verify credentials but contain no rate limiter, lockout, or progressive delay. Invalid username/password returns a generic 401, which avoids a direct username-existence distinction, but repeated requests are not throttled here.

**Recommendation:** Add rate limits at the application or trusted gateway, monitor failures, and consider carefully designed temporary throttling that does not enable easy account-lockout denial of service.

### Medium — Whole-file memory processing scales with concurrency

**Confirmed evidence:** Upload collects chunks and joins the complete plaintext before hashing/encryption. Download reads all ciphertext and returns all plaintext in memory. Per-upload maximum size is bounded, but concurrent requests multiply memory use; download has no separate check against the recorded size or configured limit.

**Recommendation:** Use bounded streaming encryption/decryption with authenticated completion semantics, enforce size limits on stored downloads, and apply request/concurrency quotas. Ensure the multipart parser's temporary-file behavior and host temp storage are included in operational threat modeling.

### Medium — Key rotation and recovery procedure are not implemented

**Confirmed evidence:** The key reference does not include a key version, and decryption always uses the currently configured single master key. There is no rotation workflow or backup/recovery code.

**Impact:** Replacing or losing the master key can make all existing wrapped DEKs unusable. A rotation performed without re-wrapping every DEK causes file availability loss.

**Recommendation:** Use a managed key store/KMS with key identifiers and versioned envelopes; build and test a re-wrap procedure, backup/restore runbook, and staged rotation before relying on long-term stored data.

### Low — Audit IP can be spoofed when forwarded headers are untrusted

**Confirmed evidence:** `get_client_ip` trusts the first `X-Forwarded-For` value without checking a trusted proxy boundary.

**Recommendation:** Only honor forwarded headers from configured trusted proxies; otherwise use the socket peer. Treat existing IP fields as attribution hints rather than strong identity evidence.

### Low — Resource existence can be inferred by authenticated callers

**Confirmed evidence:** File lookup returns 404 for absent IDs, while permission denial for an existing file returns 403.

**Recommendation:** If file-ID probing is in scope, return a consistent not-found response for absent and inaccessible files, while preserving internal denial audit logs.

### Low — Audit coverage is incomplete and logs are not tamper-evident

**Confirmed evidence:** Normal success/failure login events and requests rejected before route execution are not generally logged by the inspected call sites. Logs are ordinary mutable database rows and have no retention/export/immutability mechanism.

**Recommendation:** Define an audit event policy; record authentication outcomes without logging passwords/tokens; forward events to a separately controlled append-only destination; define retention and access controls.

### Low — File and database changes are not fully atomic

**Confirmed evidence:** File replacement writes ciphertext before the database commit and only restores a previous blob when one existed. File deletion and admin user deletion commit database changes before unlinking disk blobs. Filesystem failures can therefore leave disk/database state inconsistent or leave an orphaned encrypted file.

**Recommendation:** Use staged temporary files plus atomic rename and a recoverable cleanup/outbox process; add reconciliation for orphaned blobs and missing records. Keep cleanup idempotent.

### Informational — Metadata and upload content type are not cryptographically bound

**Confirmed evidence:** File ID is AAD, but filename, content type, owner, file size, and stored SHA-256 are separate database fields. The content type is accepted from the multipart request; extension allow-listing does not inspect actual file bytes.

**Impact:** A database writer may alter descriptive metadata independently of AES-GCM authentication; a client can submit a misleading content type. This is not a demonstrated path to bypassing ciphertext authentication.

**Recommendation:** Validate file signatures where appropriate, use a conservative server-selected content type, consider binding security-relevant immutable metadata in authenticated data, and preserve the distinction between unkeyed hashes and authenticated metadata.

### Informational — Schema evolution is not managed by versioned migrations

**Confirmed evidence:** Startup uses `create_all` plus two hand-written SQLite column additions. This is adequate only for the specific covered changes and does not provide a migration history.

**Recommendation:** Adopt versioned migrations before schema complexity or production upgrades increase.

## 21. Complete End-to-End Example

Suppose a user uploads a small document. The route authenticates the bearer token, normalizes the filename, validates the extension and size, creates a UUID, computes a digest of the plaintext, and asks the encryption service to encrypt.

For a plaintext of `N` bytes:

- The file ciphertext output is `N + 16` bytes because AES-GCM appends its 16-byte tag.
- The file nonce is 12 random bytes, stored as Base64 in the database.
- A new 32-byte DEK is generated and used for the file.
- The 32-byte DEK is wrapped with the master key and a different 12-byte nonce. The wrapped output is 48 bytes (DEK plus tag); nonce + wrapped output is 60 bytes before Base64.
- The database gets the SHA-256 of the original `N` bytes and the relative `<UUID>.enc` storage name. It does not get the plaintext DEK.

Later, an owner or ACL-authorized reader requests the file. The route resolves the active user and `can_read`, reads the encrypted blob, unwraps the DEK, authenticates/decrypts the ciphertext, compares the plaintext digest to the database digest, records a successful access event, then sends the attachment. Any GCM or SHA check failure stops before the attachment is returned.

## 22. Frequently Asked Technical Questions

**Does SHA-256 encrypt the file?** No. It is a one-way digest. AES-GCM provides file confidentiality.

**Can the SHA-256 digest prove who uploaded a file?** No. It is unkeyed and stored in the same database as metadata. It is a consistency check, not a digital signature.

**Why are there two nonces?** One is used for file encryption under the DEK; the other is used to wrap the DEK under the KEK. Each AES-GCM encryption needs its own nonce for its key.

**Are the nonces secret?** No. They are stored so decryption can use them. The keys must remain secret; nonce uniqueness is essential.

**What if ciphertext is changed?** AES-GCM tag verification fails; the service raises `DecryptionError`, the route logs an integrity failure, and it returns 500 without the file.

**What if the wrapped DEK is changed or the master key is wrong?** The wrapping GCM tag check fails before the file decryption step. The download does not return plaintext.

**What if the file ID changes?** Because the ID is AAD for both layers, the wrapped DEK cannot authenticate for that ID, and decryption fails.

**What if the master key is lost?** There is no code path to reconstruct it from a wrapped DEK. Files encrypted under it become unavailable unless a correct backup/managed key recovery exists outside this application.

**Does logout invalidate a token?** No. The endpoint only acknowledges logout. The client must discard its token; it remains valid until expiry unless its user is blocked/deleted or the signing key changes.

**Can an administrator download every file?** Not by role alone. File download still checks ownership or the file ACL. Admin routes provide account/system management, not a file-read bypass.

**Is upload encryption streamed?** No. It reads the complete plaintext into memory, hashes it, then encrypts it. Download similarly buffers ciphertext and plaintext.

## 23. Final Summary

The implemented path is: authenticate user → authorize file operation → hash original upload → encrypt with a fresh per-file AES-256-GCM DEK and UUID AAD → wrap the DEK with a configured master key → store ciphertext on disk and metadata in the database. Download reverses this only after checking owner/ACL access, validates both GCM tags, verifies the recovered plaintext SHA-256, logs the event, and then returns the attachment.

The core cryptographic flow and ACL checks are covered by the backend tests. The main operational priorities are ensuring no default credentials or keys reach deployment, planning key recovery/rotation, controlling memory and request rates, improving audit completeness/trust boundaries, and making database/filesystem cleanup recoverable.

Validation performed while preparing this document: `backend\.venv\Scripts\python.exe -m pytest -q` — **16 passed**. One dependency deprecation warning was emitted by the installed FastAPI/Starlette test-client stack.
