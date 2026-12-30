import os
import sqlite3
import zipfile
import secrets
from pathlib import Path
from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel
from dotenv import load_dotenv
from app.agent_engine.graph import run_agent as run_custom_agent

load_dotenv()

security = HTTPBasic()

def verify_user(credentials: HTTPBasicCredentials = Depends(security)):
    correct_password = os.getenv("STUDIO_PASSWORD", "reza1234")
    is_password_correct = secrets.compare_digest(
        credentials.password.encode("utf8"),
        correct_password.encode("utf8")
    )
    if not is_password_correct:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ভুল পাসওয়ার্ড! সঠিক পাসওয়ার্ড দিন।",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username

app = FastAPI(
    title="Reza AI - App & Agent Studio",
    dependencies=[Depends(verify_user)]
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

WORKSPACE_DIR = Path("workspace/generated_apps")
ZIP_DIR = Path("workspace/zips")
FRONTEND_DIR = Path("frontend")
DB_DIR = Path("database")
DB_PATH = DB_DIR / "reza_ai.db"

WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
ZIP_DIR.mkdir(parents=True, exist_ok=True)
FRONTEND_DIR.mkdir(parents=True, exist_ok=True)
DB_DIR.mkdir(parents=True, exist_ok=True)

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS agents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            model TEXT NOT NULL,
            system_prompt TEXT NOT NULL
        )
    ''')
    c.execute("SELECT COUNT(*) FROM agents")
    if c.fetchone()[0] == 0:
        default_agents = [
            (
                "App Builder (Default)",
                "gemini/gemini-3.5-flash-lite",
                "তুমি Reza AI-এর একজন সিনিয়র ফুল-স্ট্যাক অ্যাপ ডেভেলপার। ইউজার যা বানাতে বলবে, তার জন্য একটি প্রজেক্ট ফোল্ডারের ভেতরে সম্পূর্ণ কার্যকর HTML, CSS ও JS ফাইল তৈরি করে দেবে।"
            ),
            (
                "General AI Assistant",
                "gemini/gemini-3.5-flash-lite",
                "তুমি Reza AI-এর একজন বুদ্ধিমান পার্সোনাল এআই এজেন্ট। ইউজারের দেওয়া কাজগুলো ধাপে ধাপে বিশ্লেষণ করে বাংলায় স্পষ্ট ও কার্যকর সমাধান দাও।"
            )
        ]
        c.executemany("INSERT INTO agents (name, model, system_prompt) VALUES (?, ?, ?)", default_agents)
    c.execute("UPDATE agents SET model = 'gemini/gemini-3.5-flash-lite' WHERE model = 'gemini/gemini-2.5-flash'")
    conn.commit()
    conn.close()

init_db()

app.mount("/preview", StaticFiles(directory=WORKSPACE_DIR, html=True), name="preview")

class AgentRequest(BaseModel):
    model: str = "gemini/gemini-3.5-flash-lite"
    system_prompt: str
    user_prompt: str
    team_mode: bool = False

class SaveAgentRequest(BaseModel):
    name: str
    model: str
    system_prompt: str

@app.get("/")
def serve_home():
    index_file = FRONTEND_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "Reza AI Studio is running!"}

@app.get("/agents")
def list_agents():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT * FROM agents ORDER BY id ASC")
    rows = [dict(row) for row in c.fetchall()]
    conn.close()
    return {"agents": rows}

@app.post("/agents")
def save_agent(req: SaveAgentRequest):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO agents (name, model, system_prompt) VALUES (?, ?, ?)", (req.name, req.model, req.system_prompt))
    conn.commit()
    conn.close()
    return {"status": "saved", "name": req.name}

@app.get("/projects")
def list_projects():
    projects = [d.name for d in WORKSPACE_DIR.iterdir() if d.is_dir()]
    return {"projects": sorted(projects)}

@app.get("/projects/{project_name}/files")
def get_project_files(project_name: str):
    proj_path = (WORKSPACE_DIR / project_name).resolve()
    if not str(proj_path).startswith(str(WORKSPACE_DIR.resolve())) or not proj_path.exists():
        raise HTTPException(status_code=404, detail="প্রজেক্ট পাওয়া যায়নি")
    files_data = {}
    for file_path in proj_path.rglob("*"):
        if file_path.is_file():
            rel_path = str(file_path.relative_to(proj_path)).replace("\\", "/")
            try:
                files_data[rel_path] = file_path.read_text(encoding="utf-8")
            except Exception:
                files_data[rel_path] = "[Binary File]"
    return {"files": files_data}

@app.get("/projects/{project_name}/download")
def download_project_zip(project_name: str):
    proj_path = (WORKSPACE_DIR / project_name).resolve()
    if not str(proj_path).startswith(str(WORKSPACE_DIR.resolve())) or not proj_path.exists():
        raise HTTPException(status_code=404, detail="প্রজেক্ট পাওয়া যায়নি")
    zip_path = ZIP_DIR / f"{project_name}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zipf:
        for file_path in proj_path.rglob("*"):
            if file_path.is_file():
                zipf.write(file_path, arcname=file_path.relative_to(proj_path))
    return FileResponse(zip_path, media_type="application/zip", filename=f"{project_name}.zip")

@app.post("/run-agent")
def execute_agent(request: AgentRequest):
    if not request.team_mode:
        result = run_custom_agent(
            model_name=request.model,
            system_prompt=request.system_prompt,
            user_prompt=request.user_prompt
        )
        return {"status": "success", "response": result}

    # --- MULTI-AGENT TEAM WORKFLOW (Architect -> Developer -> QA Reviewer) ---
    # ধাপ ১: Architect Agent পরিকল্পনা তৈরি করবে
    architect_prompt = (
        "তুমি Reza AI টিমের প্রধান Software Architect। ইউজারের চাহিদা অনুযায়ী প্রজেক্টের ফোল্ডারের নাম, "
        "প্রয়োজনীয় ফাইল লিস্ট, UI/UX ডিজাইন এবং মূল ফিচারগুলোর একটি সংক্ষিপ্ত ও নিখুঁত ব্লু-প্রিন্ট তৈরি করো। "
        "কোনো ফাইল এখন তৈরি করবে না, শুধু পরিষ্কার পরিকল্পনা দাও।"
    )
    plan = run_custom_agent(
        model_name=request.model,
        system_prompt=architect_prompt,
        user_prompt=f"ইউজারের মূল চাহিদা: {request.user_prompt}"
    )

    # ধাপ ২: Developer Agent কোড লিখে ফাইল তৈরি করবে
    dev_prompt = (
        "তুমি Reza AI টিমের Senior Full-Stack Developer। Architect-এর দেওয়া পরিকল্পনা অনুযায়ী "
        "সম্পূর্ণ আধুনিক, রেসপন্সিভ ও কার্যকর কোড লিখে ফাইল তৈরি করো (অবশ্যই workspace/generated_apps ফোল্ডারের ভেতরে একটি নির্দিষ্ট প্রজেক্ট ফোল্ডারে রাখবে)।"
    )
    dev_result = run_custom_agent(
        model_name=request.model,
        system_prompt=dev_prompt,
        user_prompt=f"ইউজারের চাহিদা: {request.user_prompt}\n\nArchitect-এর পরিকল্পনা:\n{plan}"
    )

    # ধাপ ৩: QA Reviewer Agent কোড যাচাই করে বাগ ফিক্স করবে
    qa_prompt = (
        "তুমি Reza AI টিমের Senior QA Engineer & Code Reviewer। Developer যে প্রজেক্ট ফোল্ডার ও ফাইলগুলো তৈরি করেছে, "
        "list_files ও read_file টুল দিয়ে সেগুলো পরীক্ষা করো। কোনো সিনট্যাক্স এরর, ভাঙা বাটন, বা ডিজাইনের ত্রুটি থাকলে "
        "create_or_edit_file দিয়ে তা সংশোধন করো এবং সবশেষে বাংলায় ইউজারকে চূড়ান্ত রিপোর্ট দাও।"
    )
    qa_result = run_custom_agent(
        model_name=request.model,
        system_prompt=qa_prompt,
        user_prompt=f"ইউজারের চাহিদা: {request.user_prompt}\n\nDeveloper-এর রিপোর্ট:\n{dev_result}"
    )

    combined_report = (
        f"🧠 **১. Architect (পরিকল্পনা):**\n{plan}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💻 **২. Developer (ডেভেলপমেন্ট):**\n{dev_result}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🔍 **৩. QA Reviewer (চূড়ান্ত যাচাই ও ফলাফল):**\n{qa_result}"
    )
    return {"status": "success", "response": combined_report}
