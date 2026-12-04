FROM ubuntu:24.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3 ca-certificates && rm -rf /var/lib/apt/lists/*
COPY client.deb /tmp/client.deb
RUN dpkg -i /tmp/client.deb && rm /tmp/client.deb
COPY test_installed.py test_compute.py /opt/tests/
USER 65534:65534
CMD ["sh", "-ec", "python3 -I /opt/tests/test_compute.py && python3 -I /opt/tests/test_installed.py"]
