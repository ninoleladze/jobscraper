FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir . && useradd --create-home scraper && mkdir /app/data && chown scraper /app/data

USER scraper
VOLUME /app/data
ENTRYPOINT ["jobscraper"]
CMD ["scrape"]
