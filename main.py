from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pathlib import Path
from typing import Dict, List, Optional
import os
from dotenv import load_dotenv
import requests
from bs4 import BeautifulSoup
import google.generativeai as genai

load_dotenv()
app = FastAPI()
BASE_DIR = Path(__file__).resolve().parent
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
USER_DB = {}
GEMINI_API_KEY = os.getenv("GOOGLE_API_KEY")
model = None
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)
    model = genai.GenerativeModel('models/gemini-2.5-pro')

faqs = {
    "where is silver oak university": "Silver Oak University is at S. G. Highway, Gota, Ahmedabad, Gujarat. Pin: 382481."
}

import difflib

def get_best_faq_match(user_input: str, threshold: float = 0.6) -> dict:
    """
    Returns the best matching FAQ if similarity >= threshold.
    """
    user_input_clean = user_input.lower().strip()
    if not user_input_clean:
        return {"answer": None, "is_faq": False}

    faq_keys = list(faqs.keys())
    best_match = difflib.get_close_matches(user_input_clean, faq_keys, n=1, cutoff=threshold)

    if best_match:
        key = best_match[0]
        return {"answer": faqs[key], "is_faq": True, "matched_question": key}

    # simple substring-based fallback
    partial_matches = [q for q in faq_keys if user_input_clean in q]
    if partial_matches:
        key = partial_matches[0]
        return {"answer": faqs[key], "is_faq": True, "matched_question": key}

    return {"answer": None, "is_faq": False, "matched_question": None}

# ==============================
#  SCRAPING (OPTIONAL CONTEXT)
# ==============================

def search_silveroak_site(query: str, max_chars: int = 600):
    """
    Scrapes some public pages and returns the most relevant paragraph text.
    If scraping fails, returns None (safe fallback).
    """
    try:
        query_lower = query.lower()

        if any(t in query_lower for t in ["placement", "package", "company", "recruiter"]):
            url = "https://collegedunia.com/university/59895-silver-oak-university-ahmedabad/placement"
        elif any(t in query_lower for t in ["admission", "eligibility", "cutoff", "criteria", "fees"]):
            url = "https://www.shiksha.com/university/silver-oak-university-ahmedabad-145641/admission"
        else:
            url = "https://silveroakuni.ac.in/"

        page = requests.get(url, timeout=7)
        page.raise_for_status()
        soup = BeautifulSoup(page.content, "html.parser")

        words = [w for w in query_lower.split() if len(w) > 2]
        best_para, best_score = None, 0

        for p in soup.find_all("p"):
            text_raw = p.get_text(separator=" ").strip()
            if len(text_raw) < 40:
                continue

            score = sum(1 for w in words if w in text_raw.lower())
            if score > best_score:
                best_score = score
                best_para = text_raw

        if best_para:
            return best_para[:max_chars] + ("..." if len(best_para) > max_chars else "")

        return None
    except:
        return None


# ==============================
#  LLM RESPONSE
# ==============================

def get_llm_response(user_input: str, context_text: Optional[str] = None) -> str:
    """
    Uses Gemini. Gives best attempt + always adds disclaimer.
    """
    if not model:
        return "AI answer is currently unavailable (Gemini API key missing or invalid)."

    try:
        system_prompt = (
            "You are a helpful assistant for Silver Oak University. Use context if given. "
            "You may answer even if not fully certain, but DO NOT invent phone numbers or emails.\n\n"
            "Always end your answer with this line:\n"
            "\"Note: This information may change, so please verify it from the official Silver Oak University website or administration.\""
        )

        if context_text:
            full_prompt = (
                f"{system_prompt}\n\n"
                f"Context:\n\"\"\"\n{context_text}\n\"\"\"\n\n"
                f"User asked: {user_input}\n"
                "Answer in 2–5 sentences before the note."
            )
        else:
            full_prompt = (
                f"{system_prompt}\n\n"
                f"User asked: {user_input}\n"
                "Answer in 2–5 sentences before the note."
            )

        response = model.generate_content(full_prompt)
        text = (response.text or "").strip()

        if not text:
            return (
                "I couldn't generate a reliable answer.\n"
                "Note: This information may change, so please verify it from the official Silver Oak University website or administration."
            )

        return text

    except Exception as e:
        return (
            f"Sorry, I could not answer right now. ({str(e)})\n"
            "Note: This information may change, so please verify it from the official Silver Oak University website or administration."
        )


# ==============================
#  MAIN BOT LOGIC
# ==============================

def get_one_best_answer(user_input: str) -> str:
    """
    1. Check FAQ
    2. Scrape website
    3. Ask LLM
    """
    clean = (user_input or "").strip()
    if not clean:
        return "Please type a message."

    faq_hit = get_best_faq_match(clean)
    if faq_hit.get("is_faq"):
        return faq_hit["answer"]

    ctx = search_silveroak_site(clean)
    llm_answer = get_llm_response(clean, ctx)

    return llm_answer


# ==============================
#  FAQ SUGGESTIONS
# ==============================

@app.post("/faq_suggestions")
async def faq_suggestions(request: Request):
    data = await request.json()
    q = (data.get("user_input") or "").lower().strip()
    if len(q) < 2:
        return JSONResponse({"suggestions": []})

    suggestions = [k for k in faqs.keys() if q in k]
    return JSONResponse({"suggestions": suggestions})


# ==============================
#  CHAT RESPONSE
# ==============================

@app.post("/get_response")
async def get_response(request: Request):
    data = await request.json()
    user_input = data.get("user_input", "")
    answer = get_one_best_answer(user_input)   # <-- FIXED (NO await)
    return JSONResponse({"answer": answer})


# ==============================
#  LOGIN / REGISTER / HELP DESK
# ==============================

@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    return RedirectResponse("/login")


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})


@app.post("/login")
async def login(request: Request):
    form = await request.form()
    userid = form.get("userid")
    password = form.get("password")

    if userid in USER_DB and USER_DB[userid] == password:
        resp = RedirectResponse("/helpdesk", status_code=302)
        resp.set_cookie("username", userid)
        return resp

    return templates.TemplateResponse("login.html", {"request": request, "error": "Invalid login"})


@app.get("/register", response_class=HTMLResponse)
async def register_page(request: Request):
    return templates.TemplateResponse("register.html", {"request": request})


@app.post("/register")
async def register(request: Request):
    form = await request.form()
    userid = form.get("userid")
    password = form.get("password")

    if userid in USER_DB:
        return templates.TemplateResponse("register.html", {"request": request, "error": "User already exists"})

    USER_DB[userid] = password
    return RedirectResponse("/login", status_code=302)


@app.get("/helpdesk", response_class=HTMLResponse)
async def helpdesk(request: Request):
    user = request.cookies.get("username")
    if not user:
        return RedirectResponse("/login")
    return templates.TemplateResponse("index.html", {"request": request, "username": user})
