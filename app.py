# Modified: secure configuration and configurable OpenRouter integration.
import os
import sqlite3
from contextlib import closing
import threading
import cv2
import uuid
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
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY')
if not app.config['SECRET_KEY']:
    raise RuntimeError('SECRET_KEY is missing from environment')
from openrouter_client import call_openrouter, OPENROUTER_MODEL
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

# --- OpenRouter API integration ---
# --- Section splitting ---
def split_sections(text: str):
    import re
    pattern = (
        r"###\s*1️⃣.*?\n(.*?)"
        r"###\s*2️⃣.*?\n(.*?)"
        r"###\s*3️⃣.*?\n(.*?)"
        r"###\s*4️⃣.*?\n(.*?)"
        r"###\s*5️⃣.*?\n(.*)"
    )
    match = re.search(pattern, text, flags=re.DOTALL)
    if not match:
        raise ValueError("Generated material does not contain the required five sections")
    sections = tuple(group.strip() for group in match.groups())
    if not all(sections):
        raise ValueError("One or more learning material sections are empty")
    return sections

# --- Study materials ---
def generate_study_materials(summary_text):
    if not summary_text or not summary_text.strip():
        raise ValueError("Lecture summary is empty")
    prompt = f"""
You are an educational material generation assistant.
Based on the lecture summary, generate structured notes, a short exam
revision cheatsheet, interview questions with answers, multiple-choice
questions with four options and answers, and up to five comma-separated tags.
Use simple English and Markdown. Maintain factual accuracy. Do not invent
unsupported information. Complete all five sections using these exact headings:

### 1️⃣ NOTES
...content...

### 2️⃣ CHEATSHEET
...content...

### 3️⃣ INTERVIEW Q&A
...content...

### 4️⃣ MCQS
...content...

### 5️⃣ TAGS
tag1, tag2, tag3

----- Lecture Summary -----
{summary_text}
"""
    return split_sections(call_openrouter(prompt))

# --- Semantic similarity ---
def evaluate_semantic_similarity(reference_text, generated_text):
    if not reference_text or not generated_text:
        return None
    try:
        P, R, F1 = bert_score([generated_text], [reference_text], lang="en", verbose=False)
        return round(F1.mean().item(), 4)
    except Exception as e:
        print(f"⚠️ BERTScore failed: {e}")
        return None

# --- Transcription ---
def generate_transcript(video_id, video_path, title):
    print("🎤 Transcribing using Whisper..." )
    try:
        model = get_whisper_model()
        result = model.transcribe(video_path)
        text = result.get("text", "").strip()
        if not text:
            raise ValueError("Empty transcript")
        with closing(sqlite3.connect(DATABASE)) as db, db:
            db.execute("UPDATE videos SET transcrib=? WHERE id=?", (text, video_id))
        return text
    except Exception as e:
        print(f"❌ Whisper error: {e}")
        raise

# --- Lecture summarization ---
def generate_summary(video_id, original_title, text):
    import re
    print(f"Summarizing lecture: {original_title}")
    if not text or not text.strip():
        raise ValueError("Empty transcript")

    chunk_size = 200000
    overlap = 300
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        chunks.append(text[start:end])
        if end == len(text):
            break
        start = end - overlap

    summaries = []
    final_title = None
    try:
        for idx, chunk in enumerate(chunks):
            prompt = f"""
You are an educational summarization assistant.
Generate a clear, accurate summary and a short title.
Remove filler speech and repetition. Preserve definitions, formulas and
examples. Do not invent unsupported information.
Use this exact output format:

### TITLE:
<one-line title>

### SUMMARY:
<lecture summary>

--- Transcript chunk {idx + 1} ---
{chunk}
"""
            content = call_openrouter(prompt)
            match = re.search(r"### TITLE:\s*(.*?)\s*### SUMMARY:\s*(.*)",
                              content, flags=re.DOTALL)
            if not match:
                raise ValueError(f"Invalid summary format in chunk {idx + 1}")
            title, summary = (group.strip() for group in match.groups())
            if not title or not summary:
                raise ValueError(f"Incomplete summary in chunk {idx + 1}")
            if final_title is None:
                final_title = title
            summaries.append(summary)

        summary_text = "\n\n".join(summaries)
        title_to_save = final_title or original_title
        notes, cheatsheet, interview_qas, mcqs, tags = generate_study_materials(summary_text)
        similarity = evaluate_semantic_similarity(text, summary_text)
        if similarity is None:
            raise RuntimeError("BERTScore evaluation failed")

        db = sqlite3.connect(DATABASE)
        try:
            db.execute(
                """UPDATE videos SET description=?, title=?, notes=?,
                cheatsheet=?, interview_qas=?, mcqs=?, tags=?, bertscore=?, status='completed'
                WHERE id=?""",
                (summary_text, title_to_save, notes, cheatsheet,
                 interview_qas, mcqs, tags, similarity, video_id)
            )
            db.commit()
        finally:
            db.close()
        print(f"Summary and study materials saved for '{title_to_save}'.")
    except Exception as error:
        raise RuntimeError(
            f"Lecture summarization failed: {error}"
        ) from error

# --- Background processing ---
def set_processing_status(video_id, status):
    with closing(sqlite3.connect(DATABASE, timeout=10)) as db, db:
        db.execute("UPDATE videos SET status=? WHERE id=?", (status, video_id))


def background_transcribe_and_summarize(video_id, video_path, title):
    try:
        set_processing_status(video_id, "processing")
        text = generate_transcript(video_id, video_path, title)
        generate_summary(video_id, title, text)
    except Exception as error:
        print(f"Lecture processing failed: {type(error).__name__}: {error}")
        set_processing_status(video_id, "failed")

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
