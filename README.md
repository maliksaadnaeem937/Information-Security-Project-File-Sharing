# Secure File Sharing System

![files preview](preview.png)

In **My files**, search by filename and sort the current list by upload date, name or size. Clear the search to restore the full list. The screenshot uses fictional file metadata in a component test.


A secure web-based file sharing platform built incrementally with **FastAPI** (backend) and **Next.js** (frontend).

## Current Progress: Complete (Backend + Frontend Phase 1 & Phase 2)

Implemented in `backend/`:
- **Database Schema (SQLite default for local dev, PostgreSQL-compatible SQLAlchemy 2.0 models)**:
  - `users`, `files`, `file_permissions`, `access_logs`
- **Authentication & Authorization (`app/routers/auth.py`, `app/core/security.py`)**:
  - Argon2id password hashing (`argon2-cffi`)
  - JWT Bearer authentication (`PyJWT`)
  - Role-based authorization dependency (`require_role`)
  - Endpoints: `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/token`, `GET /api/auth/me`, `POST /api/auth/logout`, `GET /api/users/search`
- **Core File Management with Encryption & Integrity (`app/routers/files.py`, `app/services/`)**:
  - AES-256-GCM encryption with per-file 256-bit Data Encryption Keys (DEKs) wrapped by `FILE_MASTER_KEY`
  - SHA-256 plaintext hashing on upload/replace and verification on download
  - File extension allowlist, size limit enforcement, and path-traversal protection
  - Endpoints: `POST /api/files/upload`, `GET /api/files`, `GET /api/files/shared`, `GET /api/files/{file_id}`, `PUT /api/files/{file_id}/content`, `GET /api/files/{file_id}/download`, `DELETE /api/files/{file_id}`
- **Access Control Lists (`app/routers/permissions.py`, `app/services/access_control.py`)**:
  - Per-file `Read`, `Write`, `Delete`, `Share` permissions (`GET /api/permissions/file/{file_id}`, `POST /api/permissions/file/{file_id}`, `DELETE /api/permissions/file/{file_id}/user/{user_id}`)
- **Audit Logging (`app/routers/logs.py`, `app/services/audit.py`)**:
  - Records uploads, downloads, updates, shares, permission grants/revocations, deletions, unauthorized access attempts, and integrity failures (`GET /api/logs`)

Implemented in `frontend/` (Next.js App Router + Tailwind CSS):
- **Authentication Pages**: `/login`, `/register`
- **Vault & File Management**: `/dashboard`, `/files` (drag-and-drop encrypted upload, SHA-256 digest copy, decrypt & verify download, delete confirmation, share shortcut)
- **ACLs & Sharing**: `/shared` (download, replace encrypted content, manage ACLs, delete), `/permissions` (user search, grant/update/revoke Read/Write/Delete/Share)
- **Audit Trail**: `/logs` (action & status filters, IP address, actor, file, details)

## Running the Backend Locally

```powershell
cd backend
copy .env.example .env
.\.venv\Scripts\python -m uvicorn app.main:app --reload
```

API docs will be available at `http://127.0.0.1:8000/docs`.

## Running the Frontend Locally

```powershell
cd frontend
copy .env.local.example .env.local
npm run dev
```

Frontend will be available at `http://localhost:3000`.

## Running Tests

```powershell
cd backend
.\.venv\Scripts\python -m pytest -v
```

## Planned Next Increments

- **Phase 2**: ACL sharing endpoints (grant/update/revoke permissions, shared files listing, write/replace encrypted files) & audit logging (`access_logs` service + `/api/logs` router).
- **Phase 3**: Next.js + Tailwind CSS frontend (login, register, dashboard, my files, shared files, permissions, activity logs).
