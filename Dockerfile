FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py config.py devices.py weather.py ./

# Run unbuffered so logs show up immediately in `docker logs`
ENV PYTHONUNBUFFERED=1 \
    LOG_FILE=/data/heater_automation.log

CMD ["python", "main.py"]
