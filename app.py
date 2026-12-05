import os
import sqlite3
import threading
import cv2
import uuid
import requests
import whisper
import markdown
from flask import Flask, render_template, g, request, redirect, flash
from werkzeug.utils import secure_filename
from bert_score import score as bert_score
from dotenv import load_dotenv

load_dotenv()

# --- Configuration ---
app = Flask(__name__)
DATABASE = 'database.db'

# Modified to require a securely configured session secret.
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY')

if not app.config['SECRET_KEY']:
    raise RuntimeError("SECRET_KEY is missing from environment")

API_KEY = os.getenv("API_KEY")
# Folders
app.config['UPLOAD_FOLDER_VIDEOS'] = 'static/videos'
app.config['UPLOAD_FOLDER_THUMBS'] = 'static/thumbs'
ALLOWED_EXTENSIONS = {'mp4', 'mov', 'avi', 'mkv', 'm4v'}

os.makedirs(app.config['UPLOAD_FOLDER_VIDEOS'], exist_ok=True)
os.makedirs(app.config['UPLOAD_FOLDER_THUMBS'], exist_ok=True)

# --- Whisper Model ---
_whisper_model = None
_whisper_lock = threading.Lock()

def get_whisper_model():
    global _whisper_model
    if _whisper_model is None:
        with _whisper_lock:
            if _whisper_model is None:
                print("Loading Whisper model...")
                _whisper_model = whisper.load_model("base")
    return _whisper_model

# --- Helpers ---
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def generate_thumbnail(video_in_path, thumb_out_path):
    try:
        vid_cap = cv2.VideoCapture(video_in_path)
        success, image = vid_cap.read()
        if success:
            cv2.imwrite(thumb_out_path, image)
            return True
        return False
    finally:
        if 'vid_cap' in locals():
            vid_cap.release()

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

def query_db(query, args=(), one=False):
    cursor = get_db().execute(query, args)
    results = cursor.fetchall()
    cursor.close()
    return (results[0] if results else None) if one else results

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db:
        db.close()

# --- Section splitting ---
def split_sections(text: str):
    import re
    # Use a slightly more flexible regex (handling optional spaces/newlines)
    pattern = (
        r"###\s*1️⃣.*?\n(.*?)"
        r"###\s*2️⃣.*?\n(.*?)"
        r"###\s*3️⃣.*?\n(.*?)"
        r"###\s*4️⃣.*?\n(.*?)"
        r"###\s*5️⃣.*?\n(.*)"
    )
    try:
        match = re.search(pattern, text, flags=re.DOTALL)
        if match:
            return tuple(group.strip() for group in match.groups())
        else:
            # Fallback: If regex fails, put everything in Notes and leave others empty
            # so the app doesn't crash
            print("⚠️ Regex match failed. Dumping text to notes.")
            return (text, "", "", "", "")
    except Exception as e:
        print(f"❌ Error splitting sections: {e}")
        return (text, "", "", "", "")

# --- Study materials ---
def generate_study_materials(summary_text):
    url = "https://openrouter.ai/api/v1/chat/completions"
    prompt = f"""
I am currently working on summarizing a specific topic. I want you to generate the following: 
1️⃣ structured notes in bullet, descreption format to cover all important aspects of the topic, 
2️⃣ a short exam revision cheat-sheet, 
3️⃣ Frequently asked interview questions with answers, 
4️⃣ Multiple-choice questions (MCQs) with answers,
5️⃣ a list of maximum 5 highly relevant topic tags or categories (comma-separated, no numbering).

Here is the required output structure:

### 1️⃣ NOTES
...content...

### 2️⃣ CHEATSHEET
...content...

### 3️⃣ INTERVIEW Q&A
...content...

### 4️⃣ MCQS
...content...

### 5️⃣ TAGS
tag1, tag2, tag3, ...

Analyze the summary carefully and generate all five sections.

----- Summary -----
{summary_text}
"""

    body = {"model": "x-ai/grok-4.1-fast:free", "messages": [{"role": "user", "content": prompt}]}
    
    try:
        response = requests.post(url, json=body, headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"})
        if response.status_code != 200:
            print("❌ Study material generation failed:", response.text)
            # FIX: Must return 5 Nones, not 4
            return None, None, None, None, None
        
        content = response.json()["choices"][0]["message"]["content"]
        return split_sections(content)
    except Exception as e:
        print(f"❌ Request failed: {e}")
        # FIX: Must return 5 Nones
        return None, None, None, None, None

# --- Semantic similarity ---
def evaluate_semantic_similarity(reference_text, generated_text):
    if not reference_text or not generated_text:
        return 0.0
    try:
        P, R, F1 = bert_score([generated_text], [reference_text], lang="en", verbose=False)
        return round(F1.mean().item(), 4)
    except Exception as e:
        print(f"⚠️ BERTScore failed: {e}")
        return 0.0

# --- Transcription ---
def generate_transcript(video_id, video_path, title):
    print("🎤 Transcribing using Whisper..." )
    try:
        model = get_whisper_model()
        result = model.transcribe(video_path)
        text = result.get("text", "").strip()
        db = sqlite3.connect(DATABASE)
        db.execute("UPDATE videos SET transcrib=? WHERE id=?", (text, video_id))
        db.commit()
        db.close()
        return text
    except Exception as e:
        print(f"❌ Whisper error: {e}")
        return None

# --- Grok summarization ---
def generate_summary(video_id, original_title, text):
    print(f"📑 Summarizing '{original_title}' using Grok...")
    url = "https://openrouter.ai/api/v1/chat/completions"

    chunk_size = 200000
    overlap = 300
    chunks, start = [], 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start = end - overlap

    summaries, final_title = [], None
    for idx, chunk in enumerate(chunks):
        prompt = f"""
You are a world-class summarization engine.

Task:
1. Generate a clear, concise summary of the transcript chunk.
2. Generate a short, accurate title for the content.
3. Keep summaries tight; remove filler speech.

Return format:

### TITLE:
<one-line title>

### SUMMARY:
<paragraph summary>

--- Transcript chunk {idx+1} ---
{chunk}
"""
        body = {"model": "x-ai/grok-4.1-fast:free", "messages": [{"role": "user", "content": prompt}]}
        try:
            response = requests.post(url, json=body, headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}, timeout=60)
            if response.status_code != 200:
                print(f"Grok summarization error (chunk {idx+1}):", response.text)
                continue
            content = response.json()["choices"][0]["message"]["content"]
            summaries.append(content)
            
            if final_title is None:
                import re
                match = re.search(r"### TITLE:\s*(.*)", content)
                if match:
                    final_title = match.group(1).strip()
        except Exception as e:
            print(f"❌ Error contacting Grok (chunk {idx+1}):", e)
            continue

    summary_text = "\n\n".join(summaries)
    title_to_save = final_title if final_title else original_title

    # --- FIX: Unpacking and DB Handling ---
    try:
        db = sqlite3.connect(DATABASE)
        
        # Update description first
        db.execute("UPDATE videos SET description=?, title=? WHERE id=?", (summary_text, title_to_save, video_id))
        
        # Generate materials
        notes, cheatsheet, interview_qas, mcqs, tags = generate_study_materials(summary_text)
        
        # Handle case where generation failed (None returned)
        if notes is None: 
            notes, cheatsheet, interview_qas, mcqs, tags = "", "", "", "", ""

        db.execute(
            "UPDATE videos SET notes=?, cheatsheet=?, interview_qas=?, mcqs=?, tags=? WHERE id=?",
            (notes, cheatsheet, interview_qas, mcqs, tags, video_id)
        )

        # Calculate Similarity
        similarity = evaluate_semantic_similarity(text, summary_text)
        db.execute("UPDATE videos SET bertscore=? WHERE id=?", (similarity, video_id))
        
        db.commit()
        print(f"📚 Grok summary + title + study materials saved for '{title_to_save}'.")
    except Exception as e:
        print(f"❌ Database update failed: {e}")
    finally:
        # Ensure DB closes even if an error happens
        if 'db' in locals():
            db.close()
    print(f"📚 Grok summary + title + study materials saved for '{title_to_save}'.")

# --- Background processing ---
def background_transcribe_and_summarize(video_id, video_path, title):
    text = generate_transcript(video_id, video_path, title)
    if text:
        generate_summary(video_id, title, text)

# --- Markdown + math ---
def _preserve_tex_delimiters(md_text: str) -> str:
    if not md_text:
        return ""
    md_text = md_text.replace("\\[", "$$").replace("\\]", "$$")
    md_text = md_text.replace("\\(", "$").replace("\\)", "$")
    return md_text

# --- Routes ---
# @app.route('/')
# def index():
#     videos = query_db("SELECT * FROM videos ORDER BY title")
#     return render_template("index.html", videos=videos)

@app.route('/video/<int:video_id>')
def video_page(video_id):
    video = query_db("SELECT * FROM videos WHERE id=?", [video_id], one=True)
    if not video:
        flash("Video not found")
        return redirect('/')
    md_fields = ["notes", "cheatsheet", "interview_qas", "mcqs"]
    rendered = {}
    for f in md_fields:
        raw_md = video[f] or ""
        prepared_md = _preserve_tex_delimiters(raw_md)
        rendered[f] = markdown.markdown(prepared_md, extensions=["fenced_code","tables","sane_lists"], output_format="html5")
    return render_template("video.html", video=video, notes_html=rendered["notes"], cheatsheet_html=rendered["cheatsheet"], interview_qas_html=rendered["interview_qas"], mcqs_html=rendered["mcqs"])

@app.route('/delete/<int:video_id>', methods=['POST'])
def delete_video(video_id):
    db = get_db()
    video = query_db("SELECT filename, poster FROM videos WHERE id=?", [video_id], one=True)
    if video:
        if video["filename"]:
            path = os.path.join(app.config['UPLOAD_FOLDER_VIDEOS'], video["filename"])
            if os.path.exists(path):
                os.remove(path)
        if video["poster"]:
            path = os.path.join(app.config['UPLOAD_FOLDER_THUMBS'], video["poster"])
            if os.path.exists(path):
                os.remove(path)
        db.execute("DELETE FROM videos WHERE id=?", (video_id,))
        db.commit()
        flash("Video deleted.")
    return redirect('/')

@app.route('/')
def index():
    q = request.args.get("q", "").strip()

    if q:
        videos = query_db(
            "SELECT * FROM videos WHERE title LIKE ? OR tags LIKE ? ORDER BY title",
            (f"%{q}%", f"%{q}%")
        )
    else:
        videos = query_db("SELECT * FROM videos ORDER BY title")

    return render_template("index.html", videos=videos, q=q)



@app.route('/upload', methods=['GET','POST'])
def upload_file():
    if request.method == 'POST':
        title = request.form.get("title")
        video_file = request.files.get("video")
        if not title or not video_file or not video_file.filename:
            flash("Title and video file are required.")
            return redirect(request.url)
        if not allowed_file(video_file.filename):
            flash("Invalid file type.")
            return redirect(request.url)
        original_filename = secure_filename(video_file.filename)
        ext = os.path.splitext(original_filename)[1]
        video_filename = f"{uuid.uuid4()}{ext}"
        video_path = os.path.join(app.config['UPLOAD_FOLDER_VIDEOS'], video_filename)
        video_file.save(video_path)
        thumb_filename = f"{uuid.uuid4()}.jpg"
        thumb_path = os.path.join(app.config['UPLOAD_FOLDER_THUMBS'], thumb_filename)
        generate_thumbnail(video_path, thumb_path)
        db = get_db()
        cursor = db.execute("INSERT INTO videos (title, filename, poster, description, transcrib) VALUES (?, ?, ?, ?, ?)", (title, video_filename, thumb_filename, None, None))
        db.commit()
        video_id = cursor.lastrowid
        threading.Thread(target=background_transcribe_and_summarize, args=(video_id, video_path, title), daemon=True).start()
        flash("Processing started.")
        return redirect('/')
    return render_template("upload.html")

# --- Run App ---
if __name__ == '__main__':
    app.run(debug=False)
