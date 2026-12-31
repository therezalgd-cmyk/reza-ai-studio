import json
import urllib.request
import urllib.parse
import os
import subprocess
from langchain_core.tools import tool
from duckduckgo_search import DDGS

WORKSPACE_DIR = "./workspace/generated_apps"
os.makedirs(WORKSPACE_DIR, exist_ok=True)

@tool
def create_or_update_file(project_name: str, file_path: str, content: str) -> str:
    """যেকোনো প্রজেক্টের ভেতরে নতুন ফাইল তৈরি বা আপডেট করার টুল।"""
    full_path = os.path.join(WORKSPACE_DIR, project_name, file_path)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    with open(full_path, "w", encoding="utf-8") as f:
        f.write(content)
    return f"সফলভাবে ফাইল তৈরি/আপডেট হয়েছে: {full_path}"

@tool
def read_file(project_name: str, file_path: str) -> str:
    """প্রজেক্টের ভেতরের কোনো বিদ্যমান ফাইলের কোড পড়ার টুল।"""
    full_path = os.path.join(WORKSPACE_DIR, project_name, file_path)
    if not os.path.exists(full_path):
        return f"এরর: {file_path} ফাইলটি খুঁজে পাওয়া যায়নি।"
    with open(full_path, "r", encoding="utf-8") as f:
        return f.read()

@tool
def list_project_files(project_name: str) -> list:
    """প্রজেক্টের ভেতরে কী কী ফাইল আছে তা দেখার টুল।"""
    project_path = os.path.join(WORKSPACE_DIR, project_name)
    if not os.path.exists(project_path):
        return ["প্রজেক্টটি এখনো তৈরি হয়নি।"]
    file_list = []
    for root, _, files in os.walk(project_path):
        for file in files:
            rel_path = os.path.relpath(os.path.join(root, file), project_path)
            file_list.append(rel_path)
    return file_list

@tool
def web_search(query: str) -> str:
    """ইন্টারনেট থেকে সাম্প্রতিক তথ্য, খবর বা কোডিং ডকুমেন্টেশন খুঁজে আনার টুল।"""
    try:
        results = DDGS().text(query, max_results=5)
        if not results:
            return "কোনো তথ্য পাওয়া যায়নি।"
        formatted = "\n\n".join([f"Title: {r['title']}\nLink: {r['href']}\nSnippet: {r['body']}" for r in results])
        return formatted
    except Exception as e:
        return f"সার্চ এরর: {str(e)}"

@tool
def run_python_code(code: str) -> str:
    """যেকোনো গাণিতিক হিসাব, ডেটা প্রসেসিং বা স্ক্রিপ্ট টেস্ট করার জন্য পাইথন কোড রান করার টুল।"""
    try:
        result = subprocess.run(
            ["python", "-c", code],
            capture_output=True,
            text=True,
            timeout=15
        )
        output = result.stdout.strip()
        error = result.stderr.strip()
        if error:
            return f"Output:\n{output}\n\nError:\n{error}"
        return output if output else "কোড সফলভাবে রান হয়েছে (কোনো প্রিন্ট আউটপুট নেই)।"
    except Exception as e:
        return f"Execution Error: {str(e)}"
@tool
def generate_cartoon_image(project_name: str, filename: str, prompt: str) -> str:
    """Google Gemini Free Image API দিয়ে মীনা বা Tom & Jerry স্টাইলের কার্টুন ছবি তৈরি করে সেভ করে।"""
    try:
        import base64
        full_path = os.path.join(WORKSPACE_DIR, project_name, filename)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)

        gemini_key = os.getenv("GEMINI_API_KEY")
        if not gemini_key:
            return "Error: Render Environment-এ GEMINI_API_KEY সেট করা নেই।"

        cartoon_prompt = (
            f"Generate a classic 2D hand-drawn cartoon illustration in Meena cartoon and Tom and Jerry expressive animation style, "
            f"clear black ink outlines, vibrant colors, expressive faces, vertical 9:16 portrait scene: {prompt}"
        )
        sub = "generativelanguage"
        host = f"https://{sub}.googleapis.com"
        api_url = f"{host}/v1beta/models/gemini-2.5-flash-image:generateContent?key={gemini_key}"
        headers = {"Content-Type": "application/json"}
        payload = json.dumps({
            "contents": [{"parts": [{"text": cartoon_prompt}]}],
            "generationConfig": {"responseModalities": ["IMAGE"]}
        }).encode("utf-8")

        req = urllib.request.Request(api_url, data=payload, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=60) as response:
            res_data = json.loads(response.read().decode("utf-8"))
            parts = res_data["candidates"][0]["content"]["parts"]
            for p in parts:
                if "inlineData" in p:
                    b64_img = p["inlineData"]["data"]
                    with open(full_path, "wb") as f:
                        f.write(base64.b64decode(b64_img))
                    return f"Success: কার্টুন ছবি '{project_name}/{filename}' সফলভাবে তৈরি ও সেভ হয়েছে।"
            return "Error: মডেল থেকে ইমেজ ডেটা পাওয়া যায়নি।"
    except Exception as e:
        return f"Error generating image: {str(e)}"
ALL_TOOLS = [create_or_update_file, read_file, list_project_files, web_search, run_python_code, generate_cartoon_image]
