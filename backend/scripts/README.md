# Backend Utility Scripts

This directory contains utility scripts for database management and testing.

## Available Scripts

### `seed_sample_users.py`
Seeds the database with sample users for development and testing.

**Usage:**
```bash
python scripts/seed_sample_users.py
```

**Creates:**
- 2 Faculty users (john.smith@university.com, sarah.johnson@university.com)
- 5 Student users (alice.brown@student.com, bob.wilson@student.com, etc.)

**Default Passwords:**
- Admin: `admin`
- Faculty: `faculty123`
- Students: `student123`

## Running Scripts

All scripts should be run from the backend root directory:

```bash
cd uniwise-base/backend
python scripts/<script_name>.py
```
