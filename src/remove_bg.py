import os
import sys
import io
import time
import base64
import json
from PIL import Image
import curl_cffi
from curl_cffi import requests

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)


class BackgroundRemover:
    
    FIREBASE_API_KEY = "AIzaSyBEEHOLo47ucxzV2T1NLRoCAflGxTWb_sw"
    SIGNUP_URL = f"https://identitytoolkit.googleapis.com/v1/accounts:signUp?key={FIREBASE_API_KEY}"
    UPLOAD_URL = "https://segmentation-inference.photoroom.com/v1/upload"

    def __init__(self, session_file: str = None):
        self.session = requests.Session(impersonate="chrome124")
        self.id_token = None
        
        if session_file:
            self.session_file = session_file
        else:
            # Default to session.json in project root directory
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            self.session_file = os.path.join(base_dir, "session.json")
            
        self._init_session()

    def _init_session(self):
        if os.path.exists(self.session_file):
            try:
                with open(self.session_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.id_token = data.get("id_token")
                    expires_at = data.get("expires_at", 0)
                    
                    if self.id_token and time.time() < expires_at:
                        print("[INFO] Using existing cached guest session.")
                        return
            except Exception:
                pass

        self._get_anonymous_token()

    def _get_anonymous_token(self) -> bool:
        print("[INFO] Requesting new guest token via Firebase...")
        payload = {"returnSecureToken": True}
        headers = {
            "Content-Type": "application/json",
            "Origin": "https://app.photoroom.com",
            "Referer": "https://app.photoroom.com/"
        }

        try:
            res = self.session.post(self.SIGNUP_URL, json=payload, headers=headers, timeout=15)
            if res.status_code == 200:
                data = res.json()
                self.id_token = data.get("idToken")
                expires_in = int(data.get("expiresIn", 3600))
                local_id = data.get("localId", "unknown")

                # Ensure directory exists for session file
                os.makedirs(os.path.dirname(os.path.abspath(self.session_file)), exist_ok=True)
                with open(self.session_file, "w", encoding="utf-8") as f:
                    json.dump({
                        "id_token": self.id_token,
                        "expires_at": time.time() + expires_in - 120
                    }, f, indent=2)

                print(f"[SUCCESS] Guest token acquired successfully! (Guest ID: {local_id[:8]}...)")
                return True
            else:
                print(f"[ERROR] Failed to obtain token ({res.status_code}): {res.text}")
                return False
        except Exception as e:
            print(f"[ERROR] Connection error: {e}")
            return False

    def _get_headers(self) -> dict:
        headers = {
            "accept": "*/*",
            "accept-language": "en-US,en;q=0.9",
            "origin": "https://app.photoroom.com",
            "referer": "https://app.photoroom.com/",
            "sec-ch-ua": '"Not;A=Brand";v="8", "Chromium";v="124", "Google Chrome";v="124"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Windows"',
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-site",
            "pr-platform": "web",
            "pr-telemetry-enabled": "false",
            "pr-user-timezone": "UTC",
        }
        if self.id_token:
            headers["authorization"] = self.id_token
        return headers

    def _create_mime(self, input_image: str, model_type: str):
        mp = curl_cffi.CurlMime()
        mp.addpart(
            name="sourceImage",
            filename=os.path.basename(input_image),
            content_type="image/jpeg",
            local_path=os.path.abspath(input_image)
        )
        mp.addpart(name="model_type", data=model_type.encode("utf-8"))
        mp.addpart(name="resize_mask", data=b"false")
        return mp

    def _apply_mask(self, original_image_path: str, b64_mask: str, output_path: str) -> bool:
        try:
            orig_img = Image.open(original_image_path).convert("RGBA")
            mask_data = base64.b64decode(b64_mask)
            mask_img = Image.open(io.BytesIO(mask_data)).convert("L")

            if mask_img.size != orig_img.size:
                mask_img = mask_img.resize(orig_img.size, Image.Resampling.LANCZOS)

            orig_img.putalpha(mask_img)
            orig_img.save(output_path, format="PNG")
            return True
        except Exception as e:
            print(f"[ERROR] Failed to apply mask: {e}")
            return False

    def remove_background(
        self, 
        input_image: str, 
        output_image: str = "output_no_bg.png", 
        model_type: str = "autoPick"
    ) -> bool:
        """
        Removes the background from the given input image and saves it to output_image.
        """
        if not os.path.exists(input_image):
            print(f"[ERROR] File not found: {input_image}")
            return False

        if not self.id_token:
            if not self._get_anonymous_token():
                print("[ERROR] No valid authorization token available.")
                return False

        print(f"\n[INFO] Processing image '{input_image}'...")
        start_time = time.time()

        try:
            mime = self._create_mime(input_image, model_type)
            headers = self._get_headers()

            print("[INFO] Sending request to Photoroom API...")
            
            response = self.session.post(
                self.UPLOAD_URL,
                headers=headers,
                multipart=mime,
                timeout=30
            )

            if response.status_code == 401:
                print("[WARNING] Token expired, refreshing token...")
                self._get_anonymous_token()
                headers = self._get_headers()
                mime = self._create_mime(input_image, model_type)
                response = self.session.post(
                    self.UPLOAD_URL,
                    headers=headers,
                    multipart=mime,
                    timeout=30
                )

            if response.status_code != 200:
                print(f"[ERROR] Server responded with error status: {response.status_code}")
                print(f"[DETAILS] {response.text[:300]}")
                return False

            res_json = response.json()
            b64_mask = res_json.get("b64_mask")

            if not b64_mask:
                print("[ERROR] 'b64_mask' not found in server response.")
                return False

            label = res_json.get("label", "unknown")
            uncertainty = res_json.get("uncertainty_score", "N/A")
            print(f"[INFO] AI detected subject: '{label}' (Confidence score: {uncertainty})")

            if self._apply_mask(input_image, b64_mask, output_image):
                elapsed = round(time.time() - start_time, 2)
                size_kb = round(os.path.getsize(output_image) / 1024, 2)
                print(f"[SUCCESS] Background removed successfully! ({elapsed}s)")
                print(f"[SAVED] Saved to: {output_image} ({size_kb} KB)")
                print(f"[PATH] Full path: {os.path.abspath(output_image)}\n")
                return True

        except Exception as e:
            print(f"[ERROR] An unexpected error occurred: {e}")
            return False


if __name__ == "__main__":
    remover = BackgroundRemover()

    input_file = "test.jpg"
    output_file = "result_no_bg.png"

    if os.path.exists(input_file):
        remover.remove_background(input_image=input_file, output_image=output_file)
    else:
        print(f"\n[INFO] Please place a test image named '{input_file}' in this folder to run.")
