FROM ubuntu:24.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ffmpeg python3 ca-certificates python3-gi gir1.2-gtk-4.0 xdg-utils xvfb xauth && rm -rf /var/lib/apt/lists/*
COPY client.deb /tmp/client.deb
RUN dpkg -i /tmp/client.deb && rm /tmp/client.deb
COPY test_installed.py test_compute.py test_desktop.py test_cpu_scene.py /opt/tests/
USER 65534:65534
CMD ["sh", "-ec", "python3 -I /opt/tests/test_compute.py && python3 -I /opt/tests/test_cpu_scene.py && xvfb-run -a python3 -I /opt/tests/test_desktop.py && python3 -I /opt/tests/test_installed.py"]
