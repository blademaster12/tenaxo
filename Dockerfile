# Tenaxo on any system with Docker (Linux, macOS, Windows): the compiler needs Linux, the container provides it.
#   docker build -t tenaxo .
#   docker run --rm -v "$PWD:/w" -w /w tenaxo run ejemplos/hola.tnax
#   docker run --rm -it -v "$PWD:/w" -w /w --entrypoint python3 tenaxo /opt/tenaxo/tools/repl/tenaxo_repl.py
FROM debian:trixie-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 gcc libc6-dev libcurl4-openssl-dev ca-certificates \
 && rm -rf /var/lib/apt/lists/*
COPY tenaxo.py /opt/tenaxo/tenaxo.py
COPY std /opt/tenaxo/std
COPY tools/repl /opt/tenaxo/tools/repl
RUN useradd -m tenaxo && ln -s /opt/tenaxo/tenaxo.py /usr/local/bin/tenaxo
USER tenaxo
ENV TENAXO_LANG=en
ENTRYPOINT ["python3", "/opt/tenaxo/tenaxo.py"]
CMD ["--help"]
