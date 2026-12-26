FROM automedic-api:local
LABEL org.opencontainers.image.source="https://github.com/mortezagolzan/AutoMedic"
COPY apps/web/dist/ /app/web/
ENTRYPOINT ["python", "-m", "services.launch", "--render"]
