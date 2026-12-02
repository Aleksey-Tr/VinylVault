# VinylVault

Настольное приложение для учёта виниловых пластинок. Требуются Docker Desktop и Python 3.11 или новее с Tkinter.

## Запуск в PowerShell

Из корня проекта:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker build -t vinylvault-db ./database
docker run -d --name vinylvault-db --env-file .env -e PGPORT=5432 -p 127.0.0.1:5433:5432 -v vinylvault-postgres:/var/lib/postgresql vinylvault-db
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m vinylvault
```

При первом запуске Docker загрузит схему, учебные данные и два тестовых аккаунта. Для последующих запусков достаточно `docker start vinylvault-db` и команды запуска приложения. Если изменили `PGPORT` в `.env`, укажите тот же порт в параметре `-p`.

| Права | Логин | Поле с паролем в `.env` |
| --- | --- | --- |
| Администратор | `vv_demo_admin` | `VV_DEMO_ADMIN_PASSWORD` |
| Работник | `vv_demo_worker` | `VV_DEMO_WORKER_PASSWORD` |

Работник и администратор имеют одинаковые права на операции приложения. Администратор дополнительно может читать оба журнала аудита. Эти права заданы в [audit_access.sql](database/audit_access.sql).

## Настройки

Адрес, порт и имя базы берутся из `.env` в корне проекта. При входе используются логин и пароль, введённые в окне. PostgreSQL проверяет их при подключении, затем приложение проверяет bcrypt-хеш в `employees.password_hash` и активность сотрудника. Права определяет роль PostgreSQL.

Тестовые пароли из `.env` используются при создании пустого тома Docker. В уже созданной базе смена этих строк сама по себе пароль не изменит. Для запуска с существующей базой сначала примените [миграцию входа](database/README.md#вход-в-приложение).
