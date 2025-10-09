# uniwise-base

BACKEND SETUP

- install uv
- for package installation `uv sync`
- run `migrate.cmd` for db migration (db schema creation)
- run `start.cmd` or `start.sh`

for adding new package `uv add <package_name>`


After changes in models

- run `uv run alembic revision --autogenerate -m "<your-message-in-quotes>"`
- - i.e `uv run alembic revision --autogenerate -m "add user table"`
- run `migrate.cmd`
