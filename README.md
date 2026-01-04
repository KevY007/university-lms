# uniwise-base

## BACKEND

### SETUP

- install uv
- for package installation `uv sync`
- run `migrate.cmd` for db migration (db schema creation)
- run `start.cmd` or `start.sh`

for adding new package `uv add <package_name>`

After changes in models

- run `uv run alembic revision --autogenerate -m "<your-message-in-quotes>"`
- - i.e `uv run alembic revision --autogenerate -m "add user table"`
- run `migrate.cmd`

## FRONTEND

### Common issues

If port 3000 is busy:

- Next.js will auto-try another port (e.g., 3001)
- Or kill the process:

```sh
npx kill-port 3000
```

In linux:

```sh
sudo apt update
sudo apt-get install libgl1
```
