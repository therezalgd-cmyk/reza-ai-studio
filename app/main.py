import os
import shutil
import sqlite3
import secrets
from dotenv import load_dotenv
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from langchain_core.messages import HumanMessage
from app.agent_engine.graph import build_custom_agent

load_dotenv()

app = FastAPI(title="Reza AI - App & Agent Studio")
security = HTTPBasic()

# পাসওয়ার্ড যাচাই করার ফাংশন
def verify_user(credentials: HTTPBasicCredentials = Depends(security)):
    correct_password = os.getenv("STUDIO_PASSWORD", "reza1234")
    is_password_correct = secrets.compare_digest(credentials.password, correct_password)
    if not is_password_correct:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ভুল পাসওয়ার্ড!",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

WORKSPACE_DIR = "./workspace/generated_apps"
os.makedirs(WORKSPACE_DIR, exist_ok=True)
os.makedirs("./database", exist_ok=True)
DB_PATH = "./database/reza_ai.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS agents
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, model TEXT, system_prompt TEXT)''')
    c.execute("SELECT COUNT(*) FROM agents")
    if c.fetchone()[0] == 0:
        c.execute("INSERT INTO agents (name, model, system_prompt) VALUES (?, ?, ?)",
                  ("App Builder (Default)", "gemini/gemini-3.5-flash-lite",
                   "তুমি Reza AI-এর একজন দক্ষ ফুল-স্ট্যাক ডেভেলপার। ইউজারের চাহিদা অনুযায়ী টুল ব্যবহার করে প্রজেক্ট ফোল্ডারে ফাইল তৈরি ও এডিট করো। কোনো ফাইল এডিট করার আগে read_file দিয়ে পড়ে নেবে।"))
        c.execute("INSERT INTO agents (name, model, system_prompt) VALUES (?, ?, ?)",
                  ("General AI Assistant", "gemini/gemini-3.5-flash-lite",
                   "তুমি Reza AI-এর একজন বুদ্ধিমান পার্সোনাল এআই এজেন্ট। প্রয়োজনে web_search এবং run_python_code টুল ব্যবহার করে সঠিক উত্তর দাও।"))
    c.execute("UPDATE agents SET model = 'gemini/gemini-3.5-flash-lite' WHERE model = 'gemini/gemini-2.5-flash'")
    conn.commit()
    conn.close()

init_db()

app.mount("/preview", StaticFiles(directory=WORKSPACE_DIR, html=True), name="preview")

class AgentRequest(BaseModel):
    model: str = "gemini/gemini-3.5-flash-lite"
    system_prompt: str
    user_prompt: str

class SaveAgentRequest(BaseModel):
    name: str
    model: str
    system_prompt: str

@app.get("/agents", dependencies=[Depends(verify_user)])
async def get_saved_agents():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT * FROM agents ORDER BY id DESC")
    rows = [dict(row) for row in c.fetchall()]
    conn.close()
    return {"agents": rows}

@app.post("/agents", dependencies=[Depends(verify_user)])
async def save_agent(req: SaveAgentRequest):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO agents (name, model, system_prompt) VALUES (?, ?, ?)",
              (req.name, req.model, req.system_prompt))
    conn.commit()
    conn.close()
    return {"status": "saved"}

@app.get("/projects", dependencies=[Depends(verify_user)])
async def get_projects():
    projects = [name for name in os.listdir(WORKSPACE_DIR) if os.path.isdir(os.path.join(WORKSPACE_DIR, name))]
    return {"projects": projects}

@app.get("/projects/{project_name}/files", dependencies=[Depends(verify_user)])
async def get_project_files(project_name: str):
    proj_path = os.path.join(WORKSPACE_DIR, project_name)
    if not os.path.exists(proj_path):
        return {"files": {}}
    files_data = {}
    for root, _, files in os.walk(proj_path):
        for file in files:
            full_path = os.path.join(root, file)
            rel_path = os.path.relpath(full_path, proj_path).replace("\\", "/")
            try:
                with open(full_path, "r", encoding="utf-8") as f:
                    files_data[rel_path] = f.read()
            except Exception:
                files_data[rel_path] = "// Binary file"
    return {"files": files_data}

@app.get("/projects/{project_name}/download", dependencies=[Depends(verify_user)])
async def download_project(project_name: str):
    proj_path = os.path.join(WORKSPACE_DIR, project_name)
    os.makedirs("./workspace/zips", exist_ok=True)
    zip_file = shutil.make_archive(f"./workspace/zips/{project_name}", 'zip', proj_path)
    return FileResponse(zip_file, filename=f"{project_name}.zip", media_type="application/zip")

@app.post("/run-agent", dependencies=[Depends(verify_user)])
async def run_agent(req: AgentRequest):
    agent = build_custom_agent(model_name=req.model, system_prompt=req.system_prompt)
    result = agent.invoke({"messages": [HumanMessage(content=req.user_prompt)]})
    return {"status": "success", "response": result["messages"][-1].content}

@app.get("/", dependencies=[Depends(verify_user)])
async def serve_frontend():
    return FileResponse("./frontend/index.html")
