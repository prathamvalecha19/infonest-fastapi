from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path
import os, re, requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
import google.generativeai as genai

try:
    from ddgs import DDGS
except ImportError:
    try:
        from duckduckgo_search import DDGS
    except ImportError:
        DDGS = None

load_dotenv()
app = FastAPI()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))

USER_DB = {}

# ── STRUCTURED DATA ──────────────────────────────────────────

UNIVERSITY_DATA = {
    "hod_socet":                    "Dr. Satvik Khara",
    "hod_cse":                      "Mr. Ankit Desai",
    "hod_it":                       "Dr. Vikas Tulshyan",
    "admission_contact":            "+91 9909002189",
    "ieee_head":                    "Dr. Satvik Khara",
    "ieee_sb_counselor":            "Prof. Digant Parmar",
    "ieee_sb_advisor":              "Dr. Satvik Khara",
    "ieee_student_chair_2025":      "Anurag Soliya",
    "ieee_student_vice_chair_2025": "Atharv Ambekar",
    "btech_eligibility":            "Passed 10+2 with Physics, Mathematics and Chemistry with required percentage as per university norms.",
}

FAQ_LIST = [
    "What are the eligibility criteria for B.Tech at Silver Oak University?",
    "What is the highest placement package at Silver Oak University?",
    "Tell me about hostel and campus facilities at Silver Oak University.",
    "How can I contact the admission cell of Silver Oak University?",
    "Who is the HOD of CSE at Silver Oak University?",
    "Who is the HOD of IT at Silver Oak University?",
    "Who is the HOD of SOCET at Silver Oak University?",
    "What are the fees for B.Tech at Silver Oak University?",
    "What courses are offered at Silver Oak University?",
    "What is the IEEE student branch at Silver Oak University?",
    "What is the address of Silver Oak University?",
    "Does Silver Oak University have a placement cell?",
    "What is the duration of B.Tech program?",
    "What are the scholarship options at Silver Oak University?",
]

# ── GEMINI SETUP ─────────────────────────────────────────────

GEMINI_API_KEY = os.getenv("GOOGLE_API_KEY")
model = None
if GEMINI_API_KEY:
    try:
        genai.configure(api_key=GEMINI_API_KEY)
        model = genai.GenerativeModel("models/gemini-2.5-flash")
    except Exception as e:
        print("Gemini error:", e)

# ── INTENT CLASSIFIERS ───────────────────────────────────────

GREETINGS = {"hi","hello","hey","hii","helo","sup","yo","howdy","greetings","good morning","good afternoon","good evening","what's up","whats up"}

CHITCHAT_PATTERNS = [
    r"^(hi+|hello+|hey+|hii+|helo+|sup|yo)\b",
    r"^how are you",
    r"^what('s| is) your name",
    r"^who are you",
    r"^what can you do",
    r"^help$",
    r"^thanks?(\s+you)?$",
    r"^thank you",
    r"^ok(ay)?$",
    r"^(good|great|nice|cool|awesome|wow)(\s|$)",
    r"^bye",
]

# Keywords that signal the user is asking for a person's name
PERSON_QUERY_KEYWORDS = ["who is","who's","name of","hod","head","director","dean","principal","chairman","vice chancellor","faculty","professor","dr","contact person","incharge","in charge"]

def is_greeting(text: str) -> bool:
    t = text.lower().strip().rstrip("!?.")
    if t in GREETINGS:
        return True
    for pat in CHITCHAT_PATTERNS:
        if re.match(pat, t, re.IGNORECASE):
            return True
    return False

def is_university_query(text: str) -> bool:
    """Returns True if the query is about the university (not just chit-chat)."""
    t = text.lower()
    uni_keywords = [
        "silver oak","university","college","admission","fee","placement","hostel",
        "campus","branch","course","btech","b.tech","mtech","mba","department",
        "faculty","hod","ieee","exam","result","scholarship","eligib","cutoff",
        "library","lab","canteen","sports","event","club","accreditation","naac"
    ]
    return any(kw in t for kw in uni_keywords)

def is_person_query(text: str) -> bool:
    """Returns True only if the user is actually asking for a person's name/identity."""
    t = text.lower()
    return any(kw in t for kw in PERSON_QUERY_KEYWORDS)

def greeting_response(text: str) -> str:
    t = text.lower().strip().rstrip("!?.")
    if re.match(r"^(hi+|hello+|hey+|hii+|helo+)", t):
        return ("👋 Hello! I'm InfoNest, your AI assistant for Silver Oak University.\n\n"
                "I can help you with:\n"
                "• Admissions & eligibility\n"
                "• Fees & scholarships\n"
                "• Courses & departments\n"
                "• Placements & packages\n"
                "• Campus facilities & hostels\n"
                "• Faculty & HOD information\n\n"
                "What would you like to know?")
    if re.match(r"^how are you", t):
        return "I'm doing great, thanks for asking! 😊 How can I help you with Silver Oak University today?"
    if re.match(r"^what('s| is) your name|^who are you", t):
        return "I'm InfoNest 🤖 — an AI-powered helpdesk assistant for Silver Oak University. Ask me anything about admissions, courses, placements, faculty, and more!"
    if re.match(r"^what can you do|^help$", t):
        return ("Here's what I can help you with:\n\n"
                "🎓 Admissions — eligibility, process, deadlines\n"
                "💰 Fees — tuition, hostel, scholarships\n"
                "📚 Courses — B.Tech, M.Tech, MBA branches\n"
                "💼 Placements — packages, companies, cell\n"
                "🏫 Campus — hostels, labs, facilities\n"
                "👨‍🏫 Faculty — HODs, department heads\n"
                "📞 Contact — admission office, departments\n\n"
                "Just type your question!")
    if re.match(r"^thank", t) or re.match(r"^thanks", t):
        return "You're welcome! 😊 Feel free to ask if you have more questions about Silver Oak University."
    if re.match(r"^bye", t):
        return "Goodbye! 👋 Feel free to come back anytime you have questions about Silver Oak University."
    return "Hello! How can I help you with Silver Oak University today? 😊"

# ── WEB SEARCH & EXTRACTION ──────────────────────────────────

def web_search(query, n=3):
    if not DDGS:
        return []
    try:
        with DDGS() as d:
            return [r["href"] for r in d.text(query, max_results=n) if "href" in r]
    except:
        return []

def extract_text(url, keywords):
    try:
        soup = BeautifulSoup(
            requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=8).content,
            "html.parser"
        )
        for t in soup(["script", "style", "noscript"]):
            t.decompose()
        out = ""
        for el in soup.find_all(["p", "li", "td", "h1", "h2", "h3"]):
            t = el.get_text().strip()
            if any(k in t.lower() for k in keywords):
                out += t + "\n"
        return out[:6000]
    except:
        return ""

# ── AI HELPERS ───────────────────────────────────────────────

SYSTEM_PROMPT = """You are InfoNest, a helpful AI assistant for Silver Oak University, Ahmedabad, India.

You help students, parents, and staff with questions about:
- Admissions, eligibility, fees, scholarships
- Courses: B.Tech, M.Tech, MBA, MCA, BCA, etc.
- Placements, packages, companies
- Campus facilities, hostels, labs
- Faculty, HODs, departments
- Events, clubs, IEEE, NAAC

Tone: Friendly, concise, helpful. Use bullet points for lists.
If you don't know something specific, say so honestly and suggest visiting silveroak.edu.in or calling +91 9909002189.
Never fabricate specific numbers, names, or facts."""

def ai_chat(query, context=""):
    """Main AI call — handles both general chat and university queries."""
    if not model:
        return "I couldn't find that information. Please visit silveroak.edu.in or call +91 9909002189."
    try:
        if context:
            prompt = (
                f"{SYSTEM_PROMPT}\n\n"
                f"User question: {query}\n\n"
                f"Relevant web content found:\n{context}\n\n"
                f"Answer the question using the web content above. Be concise and factual."
            )
        else:
            prompt = f"{SYSTEM_PROMPT}\n\nUser: {query}"
        return (model.generate_content(prompt).text or "").strip()
    except Exception as e:
        print("AI error:", e)
        return "I couldn't process that right now. Please visit silveroak.edu.in or call +91 9909002189."

# ── STRUCTURED LOOKUP ────────────────────────────────────────

def detect_structured(text):
    t = text.lower()
    if "hod" in t and "socet" in t:  return UNIVERSITY_DATA["hod_socet"]
    if "hod" in t and "cse" in t:    return UNIVERSITY_DATA["hod_cse"]
    if "hod" in t and "it" in t:     return UNIVERSITY_DATA["hod_it"]
    if "ieee" in t and "vice" in t:  return UNIVERSITY_DATA["ieee_student_vice_chair_2025"]
    if "ieee" in t and "chair" in t: return UNIVERSITY_DATA["ieee_student_chair_2025"]
    if "ieee" in t and ("head" in t or "counselor" in t or "advisor" in t):
        return UNIVERSITY_DATA["ieee_head"]
    if "admission" in t and "contact" in t: return UNIVERSITY_DATA["admission_contact"]
    if ("b.tech" in t or "btech" in t) and "eligib" in t:
        return UNIVERSITY_DATA["btech_eligibility"]
    return None

# ── MAIN PIPELINE ────────────────────────────────────────────

def get_answer(user_input):
    clean = (user_input or "").strip()
    if not clean:
        return "Please type a question."

    # Layer 1 — greetings & chitchat (before anything else)
    if is_greeting(clean):
        return greeting_response(clean)

    # Layer 2 — structured deterministic data
    structured = detect_structured(clean)
    if structured:
        return structured

    # Layer 3 — if it's not a university query at all, answer as general chatbot
    if not is_university_query(clean):
        return ai_chat(clean)

    # Layer 4 — RAG: web search + AI synthesis
    keywords = [w for w in clean.lower().split() if len(w) > 2]
    links = web_search(f"{clean} Silver Oak University", 3)

    if not links:
        return ai_chat(clean)

    combined = "".join(extract_text(l, keywords) for l in links)

    if not combined:
        return ai_chat(clean)

    # Layer 5 — only extract name via regex if it's actually a person query
    if is_person_query(clean):
        m = re.search(r"(Dr\.|Prof\.|Mr\.|Ms\.)\s+[A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)+", combined)
        if m:
            return m.group(0)

    # Layer 6 — AI synthesis with web context
    result = ai_chat(clean, combined)
    if result and "not found" not in result.lower():
        return result

    return ai_chat(clean)

# ── ROUTES ───────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def root(): return RedirectResponse("/login")

@app.get("/login", response_class=HTMLResponse)
async def login_get(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.post("/login")
async def login_post(request: Request):
    f = await request.form()
    uid, pwd = (f.get("userid") or "").strip(), f.get("password") or ""
    if uid in USER_DB and USER_DB[uid] == pwd:
        r = RedirectResponse("/helpdesk", status_code=302)
        r.set_cookie("username", uid)
        return r
    return templates.TemplateResponse("login.html", {"request": request, "error": "Invalid credentials."})

@app.get("/register", response_class=HTMLResponse)
async def register_get(request: Request):
    return templates.TemplateResponse("register.html", {"request": request})

@app.post("/register")
async def register_post(request: Request):
    f = await request.form()
    uid, pwd = (f.get("userid") or "").strip(), f.get("password") or ""
    if not uid or not pwd:
        return templates.TemplateResponse("register.html", {"request": request, "error": "All fields required."})
    if uid in USER_DB:
        return templates.TemplateResponse("register.html", {"request": request, "error": "User already exists."})
    USER_DB[uid] = pwd
    return RedirectResponse("/login", status_code=302)

@app.get("/helpdesk", response_class=HTMLResponse)
async def helpdesk(request: Request):
    user = request.cookies.get("username")
    if not user: return RedirectResponse("/login")
    return templates.TemplateResponse("index.html", {"request": request, "username": user})

@app.get("/logout")
async def logout():
    r = RedirectResponse("/login", status_code=302)
    r.delete_cookie("username")
    return r

@app.post("/faq_suggestions")
async def faq_suggestions(request: Request):
    d = await request.json()
    q = (d.get("user_input") or "").lower().strip()
    if len(q) < 2:
        return JSONResponse({"suggestions": []})
    return JSONResponse({"suggestions": [f for f in FAQ_LIST if q in f.lower()][:5]})

@app.post("/get_response")
async def get_response(request: Request):
    d = await request.json()
    return JSONResponse({"answer": get_answer(d.get("user_input", ""))})