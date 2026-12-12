FROM python:3.12-slim

# Не создавать .pyc и сразу выводить логи в терминал
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# main.py ищет папки "static" и "app/templates" относительно текущей папки,
# поэтому структура внутри контейнера такая же, как в репозитории.
WORKDIR /srv

# Сначала зависимости: пока requirements.txt не менялся, этот слой берётся из кэша
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY static ./static

# Запускаем не от root
RUN useradd --create-home appuser
USER appuser

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
