FROM python:3.12-slim AS workspace

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY . ./
RUN DJANGO_SECRET_KEY=build-time-only-key python manage.py collectstatic --noinput
EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000"]

FROM workspace AS attendance
ENV FITPASS_COMPONENT=attendance

FROM workspace AS reports
ENV FITPASS_COMPONENT=reports

FROM workspace AS issues
ENV FITPASS_COMPONENT=issues

FROM workspace AS accounts
ENV FITPASS_COMPONENT=accounts
CMD ["sh", "-c", "python manage.py migrate --noinput && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000"]
