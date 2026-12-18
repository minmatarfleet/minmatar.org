FROM python:3.10.12-slim-bookworm

# install git for doctine pulling and various other dependencies
RUN apt-get update && apt-get install -y git libmariadb-dev gcc pkg-config

# Only the media worker (celery-media) needs ffmpeg: docker-compose-prod.yml
# builds it with INSTALL_FFMPEG=1.
ARG INSTALL_FFMPEG=0
RUN if [ "$INSTALL_FFMPEG" = "1" ]; then apt-get install -y --no-install-recommends ffmpeg; fi

# add user and set up repos
WORKDIR /opt/minmatar
COPY . /opt/minmatar/
#TODO - what is the purpose of adding this user here? seems like root is what is actually used.
WORKDIR /opt/minmatar
RUN adduser --disabled-password --gecos '' minmatar && \
  cp /opt/minmatar/app/settings.py.example /opt/minmatar/app/settings.py && \
  chmod +x app-start.sh && \
  pip install pipenv && \
  pipenv requirements > requirements.txt && \
  pip3 install -r requirements.txt && \
  pip install docker && \
  python3 manage.py collectstatic --noinput

# keep open for debugging
CMD ["tail", "-f", "/dev/null"]
