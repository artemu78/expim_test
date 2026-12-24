# Expim

Локальный прототип управленческого учёта. Спецификация в [spec.md](spec.md), архитектура в [entities.md](entities.md).

## Запуск

Нужны Python 3.12 и Node.js 22. Из корня репозитория:

```sh
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
cd backend
../.venv/bin/python -m uvicorn app.main:app --port 8000
```

В отдельном терминале из корня:

```sh
cd frontend
npm ci
npm run dev
```

Откройте http://127.0.0.1:5173. API и Swagger доступны по http://127.0.0.1:8000/docs. Миграции применяются при запуске backend, Ozon и Wildberries создаются один раз. База по умолчанию — `backend/expim.sqlite`; переменная `EXPIM_DB` позволяет указать отдельный файл. При перезапуске данные сохраняются.

## Проверки

Из корня репозитория после установки зависимостей:

```sh
cd backend
../.venv/bin/python -m pytest
../.venv/bin/python contract.py --check
cd ../frontend
npm test
npm run build
npx playwright install chromium
npm run e2e
```

Playwright запускает отдельные серверы на портах 5174 и 8001 с временной БД. Pytest использует мигрированные временные БД. При изменении API обновите сохранённый контракт командой `../.venv/bin/python contract.py` из каталога backend.
