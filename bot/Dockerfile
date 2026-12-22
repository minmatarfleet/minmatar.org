FROM python:3.12.16-slim-bookworm

# install git for doctine pulling and various other dependencies
RUN apt-get update && apt-get install -y git libmariadb-dev gcc

# add user and set up repos
WORKDIR /opt/bot
COPY . /opt/bot/
WORKDIR /opt/bot
RUN adduser --disabled-password --gecos '' bot && \
    pip install pipenv && \
    pipenv requirements > requirements.txt && \
    pip3 install -r requirements.txt && \
    chown -R bot:bot /opt/bot

# The bot runs as bot, not root.
USER bot

# keep open for debugging
CMD ["tail", "-f", "/dev/null"]
