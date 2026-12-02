FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
RUN apt-get update && apt-get install -y --no-install-recommends git libgl1 libglib2.0-0 libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/comfy
RUN git init -q && git remote add origin https://github.com/Comfy-Org/ComfyUI.git && git fetch --depth 1 origin 95dbea1fc9b78aca8143144779e3a3e1754e9313 && git checkout -q FETCH_HEAD && rm -rf .git
ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir --index-url "$TORCH_INDEX" torch torchvision torchaudio && pip install --no-cache-dir -r requirements.txt
RUN useradd --create-home --uid 10001 comfy && mkdir -p input output temp user && chown -R comfy:comfy input output temp user
USER comfy
ENTRYPOINT ["python", "main.py", "--listen", "0.0.0.0", "--port", "8188", "--disable-auto-launch", "--disable-all-custom-nodes", "--offline"]
CMD ["--cpu"]
