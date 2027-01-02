FROM python:3.12-slim-bookworm AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LANG=C.UTF-8
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    bash ffmpeg coreutils findutils util-linux ca-certificates tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && ffmpeg -hide_banner -muxers | grep -w chromaprint
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ ./
RUN chmod 755 spotify_manager_v2.sh && ln -s /app/spotify_manager_v2.sh /usr/local/bin/spotify-manager \
    && command -v mountpoint && command -v flock && bash -n spotify_manager_v2.sh
ENV MUSIC_ROOT=/music STATE_ROOT=/data PLAYLIST_FILE=/data/playlists.txt \
    REQUIRE_MOUNTPOINT=/music HOME=/data/home SPOTIFLAC_REPO=/opt/spotiflac
EXPOSE 8787
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python","-c","from urllib.request import urlopen; assert urlopen('http://127.0.0.1:8787/healthz',timeout=3).read()==b'ok'"]
CMD ["python", "/app/server.py"]

FROM base AS comprobaciones
COPY tests/ /tmp/tests/
RUN python -m unittest discover -s /tmp/tests -v && touch /tmp/verificado

FROM base AS gestor
LABEL org.opencontainers.image.source="https://github.com/jgcmurcia/sptmusic" \
      org.opencontainers.image.title="SPT Music" org.opencontainers.image.version="1.6.1"
ARG INCLUDE_SPOTDL=false
RUN if [ "$INCLUDE_SPOTDL" = true ]; then \
      python -m venv /opt/motor && /opt/motor/bin/pip install --no-cache-dir 'spotdl==4.6.0' \
      && /opt/motor/bin/spotdl --version; fi
ENV PATH="/usr/local/bin:/opt/motor/bin:${PATH}"
COPY --from=comprobaciones /tmp/verificado /app/.verificado
USER 1000:1000
