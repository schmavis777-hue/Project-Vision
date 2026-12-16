# Vision als Server (HUD, Telegram, Erinnerungen) – z. B. auf einem Raspberry Pi oder NAS.
FROM python:3.12-slim
WORKDIR /app
COPY . .
RUN pip install --no-cache-dir -e ".[docs]" edge-tts
ENV VISION_HOME=/data VISION_HOST=0.0.0.0 VISION_PORT=8765
VOLUME /data
EXPOSE 8765
# Außerhalb von localhost ist VISION_TOKEN Pflicht (docker run -e VISION_TOKEN=…)
CMD ["vision", "--no-browser"]
