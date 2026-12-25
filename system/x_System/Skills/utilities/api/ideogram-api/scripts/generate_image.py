import argparse
import os
import requests
import json
import base64
from io import BytesIO
from PIL import Image

def crop_and_resize(raw_bytes, target_w, target_h, output_path):
    """Crop to target aspect ratio, then resize. Never distorts."""
    img = Image.open(BytesIO(raw_bytes))
    src_w, src_h = img.size
    target_ratio = target_w / target_h
    src_ratio = src_w / src_h

    if src_ratio > target_ratio:
        # Source is wider than target \u2014 crop left/right
        new_w = int(src_h * target_ratio)
        left = (src_w - new_w) // 2
        img = img.crop((left, 0, left + new_w, src_h))
    elif src_ratio < target_ratio:
        # Source is taller than target \u2014 crop top/bottom
        new_h = int(src_w / target_ratio)
        top = (src_h - new_h) // 2
        img = img.crop((0, top, src_w, top + new_h))

    img = img.resize((target_w, target_h), Image.LANCZOS)
    
    ext = os.path.splitext(output_path)[1].lower()
    if ext in (".jpg", ".jpeg"):
        img.save(output_path, "JPEG", quality=85)
    else:
        img.save(output_path, "PNG")

    print(f"Saved: {output_path} ({os.path.getsize(output_path)//1024}KB, {target_w}x{target_h})")

def main():
    parser = argparse.ArgumentParser(description="Generate image using Ideogram API.")
    parser.add_argument("--prompt", required=True, help="Text prompt for image generation.")
    parser.add_argument("--output", required=True, help="Output file path.")
    parser.add_argument("--width", type=int, default=1920, help="Target width.")
    parser.add_argument("--height", type=int, default=1080, help="Target height.")
    parser.add_argument("--aspect_ratio", default="16:9", help="Ideogram aspect ratio (1:1, 16:9, etc.).")
    parser.add_argument("--rendering_speed", default="BALANCED", choices=["TURBO", "BALANCED", "QUALITY"], help="Rendering speed.")
    parser.add_argument("--api_key_file", help="Path to API key file.")
    parser.add_argument("--api_key", help="Direct API key string.")

    args = parser.parse_args()

    api_key = args.api_key
    if not api_key:
        if args.api_key_file and os.path.exists(args.api_key_file):
            with open(args.api_key_file, "r") as f:
                api_key = f.read().strip()
        else:
            try:
                import subprocess
                api_key = subprocess.run(
                    ["__HARNESS_HOME__/x_System/Scripts/get-secret.sh", "ideogram-api-key"],
                    capture_output=True, text=True, check=True,
                ).stdout.strip()
            except (subprocess.CalledProcessError, FileNotFoundError):
                api_key = os.getenv("IDEOGRAM_API_KEY")

    if not api_key:
        print("Error: No API key found. Provide --api_key, --api_key_file, or set IDEOGRAM_API_KEY env var.")
        return

    url = "https://api.ideogram.ai/v1/ideogram-v3/generate"
    headers = {
        "Api-Key": api_key,
        "Content-Type": "application/json"
    }
    payload = {
        "prompt": args.prompt,
        "aspect_ratio": args.aspect_ratio,
        "rendering_speed": args.rendering_speed,
        "style_type": "GENERAL"
    }

    print(f"Generating image with prompt: {args.prompt[:100]}...")
    response = requests.post(url, headers=headers, json=payload)
    
    if response.status_code != 200:
        print(f"Error: {response.status_code}")
        print(response.text)
        return

    data = response.json()
    image_url = data["data"][0]["url"]
    
    print(f"Downloading image from: {image_url}")
    img_resp = requests.get(image_url)
    if img_resp.status_code == 200:
        raw_bytes = img_resp.content
        crop_and_resize(raw_bytes, args.width, args.height, args.output)
    else:
        print(f"Error downloading image: {img_resp.status_code}")

if __name__ == "__main__":
    main()
