"""Fixed Studio FLUX.2 Klein and two-stage LTX-2.5 I2V graphs.

Callers supply validated scalar inputs and device-generated Comfy image names.
"""

FLUX_UNET = "flux-2-klein-4b-fp8.safetensors"
FLUX_CLIP = "qwen_3_4b.safetensors"
FLUX_VAE = "flux2-vae.safetensors"
LTX_MODELS = {
    "LTX25_UNET": "ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors",
    "LTX25_CLIP": "gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors",
    "LTX25_VAE": "ltx-2.5-video-vae-bf16.safetensors",
    "LTX25_AUDIO_VAE": "ltx-2.5-audio-vae-bf16.safetensors",
    "LTX25_UPSCALER": "ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors",
}

_SIGMAS_1 = "1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0"
_SIGMAS_2 = "0.85, 0.7250, 0.4219, 0.0"


def flux_graph(prompt, seed, width, height, refs, prefix):
    g = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": FLUX_UNET, "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": FLUX_CLIP, "type": "flux2", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": FLUX_VAE}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": prompt}},
        "5": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["4", 0]}},
        "6": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "7": {"class_type": "Flux2Scheduler", "inputs": {"steps": 8, "width": width, "height": height}},
        "8": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "9": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
    }
    pos, neg = ["4", 0], ["5", 0]
    for n, ref in enumerate(refs):
        a = 20 + n * 10
        g[str(a)] = {"class_type": "LoadImage", "inputs": {"image": ref}}
        g[str(a + 1)] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": [str(a), 0], "upscale_method": "lanczos",
                                                                              "megapixels": 1.0, "resolution_steps": 1}}
        g[str(a + 2)] = {"class_type": "VAEEncode", "inputs": {"pixels": [str(a + 1), 0], "vae": ["3", 0]}}
        g[str(a + 3)] = {"class_type": "ReferenceLatent", "inputs": {"conditioning": pos, "latent": [str(a + 2), 0]}}
        g[str(a + 4)] = {"class_type": "ReferenceLatent", "inputs": {"conditioning": neg, "latent": [str(a + 2), 0]}}
        pos, neg = [str(a + 3), 0], [str(a + 4), 0]
    g["10"] = {"class_type": "CFGGuider", "inputs": {"model": ["1", 0], "positive": pos, "negative": neg, "cfg": 1.0}}
    g["11"] = {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["9", 0], "guider": ["10", 0], "sampler": ["8", 0],
                                                                 "sigmas": ["7", 0], "latent_image": ["6", 0]}}
    g["12"] = {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["3", 0]}}
    g["13"] = {"class_type": "SaveImage", "inputs": {"filename_prefix": prefix, "images": ["12", 0]}}
    return g


def video_graph(prompt, negative, seed, width, height, frames, fps, refs, prefix):
    image_name, = refs
    # Studio snaps the final dimensions down to multiples of 64 before the half-size pass.
    width, height = width // 64 * 64, height // 64 * 64
    g = {
        "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": LTX_MODELS["LTX25_UNET"], "weight_dtype": "default"}},
        "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": LTX_MODELS["LTX25_CLIP"], "type": "ltxv", "device": "default"}},
        "vae": {"class_type": "VAELoader", "inputs": {"vae_name": LTX_MODELS["LTX25_VAE"]}},
        "avae": {"class_type": "VAELoader", "inputs": {"vae_name": LTX_MODELS["LTX25_AUDIO_VAE"]}},
        "pos": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["clip", 0], "text": prompt}},
        "neg": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["clip", 0], "text": negative}},
        "cond": {"class_type": "LTXVConditioning", "inputs": {
            "positive": ["pos", 0], "negative": ["neg", 0], "frame_rate": float(fps)}},
        "img": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "imgs": {"class_type": "ImageScale", "inputs": {"image": ["img", 0], "upscale_method": "lanczos",
                                                         "width": width, "height": height, "crop": "center"}},
        "pre": {"class_type": "LTXVPreprocess", "inputs": {"image": ["imgs", 0], "img_compression": 18}},
        "lat": {"class_type": "EmptyLTXVLatentVideo", "inputs": {"width": width // 2, "height": height // 2, "length": frames, "batch_size": 1}},
        "i2v1": {"class_type": "LTXVImgToVideoInplace", "inputs": {
            "vae": ["vae", 0], "image": ["pre", 0], "latent": ["lat", 0], "strength": 0.7,
            "bypass": False}},
        "alat": {"class_type": "LTXVEmptyLatentAudio", "inputs": {
            "frames_number": frames, "frame_rate": fps, "batch_size": 1, "audio_vae": ["avae", 0]}},
        "av1": {"class_type": "LTXVConcatAVLatent", "inputs": {"video_latent": ["i2v1", 0], "audio_latent": ["alat", 0]}},
        "guide": {"class_type": "LTXVDualCFGGuider", "inputs": {
            "model": ["unet", 0], "positive": ["cond", 0], "negative": ["cond", 1], "video_cfg": 1.0, "audio_cfg": 1.0}},
        "samp": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler_ancestral"}},
        "sig1": {"class_type": "ManualSigmas", "inputs": {"sigmas": _SIGMAS_1}},
        "noise1": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "s1": {"class_type": "SamplerCustomAdvanced", "inputs": {
            "noise": ["noise1", 0], "guider": ["guide", 0], "sampler": ["samp", 0], "sigmas": ["sig1", 0],
            "latent_image": ["av1", 0]}},
        "sep1": {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": ["s1", 0]}},
        "upm": {"class_type": "LatentUpscaleModelLoader", "inputs": {"model_name": LTX_MODELS["LTX25_UPSCALER"]}},
        "up": {"class_type": "LTXVLatentUpsampler", "inputs": {
            "samples": ["sep1", 0], "upscale_model": ["upm", 0], "vae": ["vae", 0]}},
        "i2v2": {"class_type": "LTXVImgToVideoInplace", "inputs": {
            "vae": ["vae", 0], "image": ["pre", 0], "latent": ["up", 0], "strength": 1.0, "bypass": False}},
        "av2": {"class_type": "LTXVConcatAVLatent", "inputs": {"video_latent": ["i2v2", 0], "audio_latent": ["sep1", 1]}},
        "sig2": {"class_type": "ManualSigmas", "inputs": {"sigmas": _SIGMAS_2}},
        "noise2": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed + 1}},
        "s2": {"class_type": "SamplerCustomAdvanced", "inputs": {
            "noise": ["noise2", 0], "guider": ["guide", 0], "sampler": ["samp", 0], "sigmas": ["sig2", 0],
            "latent_image": ["av2", 0]}},
        "sep2": {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": ["s2", 0]}},
        "dec": {"class_type": "VAEDecodeTiled", "inputs": {
            "samples": ["sep2", 0], "vae": ["vae", 0], "tile_size": 512, "overlap": 64,
            "temporal_size": 64, "temporal_overlap": 16}},
        "vid": {"class_type": "CreateVideo", "inputs": {"images": ["dec", 0], "fps": float(fps)}},
        "save": {"class_type": "SaveVideo", "inputs": {
            "video": ["vid", 0], "filename_prefix": prefix, "format": "auto", "format.codec": "auto"}},
    }
    return g
