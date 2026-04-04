SHELL := /bin/bash
VENV = .venv
ACTIVATE = source $(VENV)/bin/activate
RUN_CMD = uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
REQ_FILE = req.txt
ARGS ?= $(filter-out $@,$(MAKECMDGOALS))

%:
	@:

run:
	@echo "Запуск проекта..."
	$(ACTIVATE) && $(RUN_CMD)

install:
	@echo "Установка зависимостей..."
	python3 -m venv $(VENV)
	$(ACTIVATE) && pip install --upgrade pip
	$(ACTIVATE) && pip install -r $(REQ_FILE)

clean:
	@echo "Очистка кэша..."
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete

reinstall: clean
	@echo "Переустановка окружения..."
	rm -rf $(VENV)
	make install

upd-req:
	@echo "Обновление зависимостей..."
	$(ACTIVATE) && pip freeze > $(REQ_FILE)

commands:
	@echo "Запуск CLI-команд..."
	$(ACTIVATE) && python3 -m scripts.cli.run $(ARGS) || true

default: run
