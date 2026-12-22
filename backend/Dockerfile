FROM python:3.12.16-slim-bookworm

# install git for doctine pulling and various other dependencies
RUN apt-get update && apt-get install -y git libmariadb-dev gcc pkg-config

# Only the media worker (celery-media) needs ffmpeg: docker-compose-prod.yml
# builds it with INSTALL_FFMPEG=1.
ARG INSTALL_FFMPEG=0
RUN if [ "$INSTALL_FFMPEG" = "1" ]; then apt-get install -y --no-install-recommends ffmpeg; fi

# add user and set up repos
WORKDIR /opt/minmatar
COPY . /opt/minmatar/
WORKDIR /opt/minmatar
RUN adduser --disabled-password --gecos '' minmatar && \
  cp /opt/minmatar/app/settings.py.example /opt/minmatar/app/settings.py && \
  chmod +x app-start.sh && \
  pip install pipenv==2025.0.4 && \
  pipenv requirements > requirements.txt && \
  pip3 install -r requirements.txt && \
  python3 manage.py collectstatic --noinput && \
  chown -R minmatar:minmatar /opt/minmatar

# The app and the Celery workers run as minmatar, not root: a flaw in them
# can't write to the image's system files or packages. /opt/minmatar stays
# writable to it (settings.py, collected static files).
USER minmatar

# keep open for debugging
CMD ["tail", "-f", "/dev/null"]
