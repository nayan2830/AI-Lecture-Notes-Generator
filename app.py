# Modified: secure configuration and configurable OpenRouter integration.
import os
import re
import math
import secrets
import hmac
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import sqlite3
from contextlib import closing
import threading
import cv2
import uuid
import whisper
import markdown
import bleach
from flask import Flask, render_template, g, request, redirect, flash, session, abort, url_for
from bert_score import BERTScorer
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
from openrouter_client import call_openrouter, OPENROUTER_MODEL

# --- Configuration ---
app = Flask(__name__)
DATABASE = str(BASE_DIR / 'database.db')
UPLOAD_MAX_MB = int(os.getenv('UPLOAD_MAX_MB', '500'))
if UPLOAD_MAX_MB <= 0:
    raise ValueError('UPLOAD_MAX_MB must be positive')
app.config['MAX_CONTENT_LENGTH'] = UPLOAD_MAX_MB * 1024 * 1024
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_HTTPONLY'] = True
_executor = ThreadPoolExecutor(max_workers=1)
_scorer = None
_score_lock = threading.Lock()
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY')
if not app.config['SECRET_KEY']:
    raise RuntimeError('SECRET_KEY is missing from environment')
# Folders
app.config['UPLOAD_FOLDER_VIDEOS'] = str(BASE_DIR / 'static/videos')
app.config['UPLOAD_FOLDER_THUMBS'] = str(BASE_DIR / 'static/thumbs')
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
            return bool(cv2.imwrite(thumb_out_path, image))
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
    headings = ("NOTES", "CHEATSHEET", "INTERVIEW Q&A", "MCQS", "TAGS")
    pattern = r"\A\s*" + "".join(
        rf"^###\s*{i}[\ufe0f\u20e3]*[.)]?\s+{re.escape(heading)}[ \t]*\r?\n(.*?)"
        for i, heading in enumerate(headings, 1)
    ) + r"\Z"
    match = re.search(pattern, text, flags=re.DOTALL | re.MULTILINE | re.IGNORECASE)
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

### 1. NOTES
...content...

### 2. CHEATSHEET
...content...

### 3. INTERVIEW Q&A
...content...

### 4. MCQS
...content...

### 5. TAGS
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
        global _scorer
        with _score_lock:
            if _scorer is None:
                _scorer = BERTScorer(lang="en")
            _, _, f1 = _scorer.score([generated_text], [reference_text])
        value = f1.mean().item()
        return round(value, 4) if math.isfinite(value) else None
    except Exception as e:
        print(f"⚠️ BERTScore failed: {e}")
        return None

# --- Transcription ---
def generate_transcript(video_id, video_path):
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
        text = generate_transcript(video_id, video_path)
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

# --- Request protection and rendering ---
@app.context_processor
def form_context():
    if 'csrf_token' not in session:
        session['csrf_token'] = secrets.token_urlsafe(32)
    return {'csrf_token': session['csrf_token'], 'upload_max_mb': UPLOAD_MAX_MB}

@app.before_request
def protect_post():
    if request.method == 'POST':
        expected = session.get('csrf_token', '')
        supplied = request.form.get('csrf_token', '')
        if not expected or not hmac.compare_digest(expected.encode(), supplied.encode()):
            abort(400, 'Invalid or missing CSRF token')

@app.errorhandler(413)
def upload_too_large(error):
    return f'Upload exceeds the {UPLOAD_MAX_MB} MiB request limit.', 413


def sanitize_html(html):
    return bleach.clean(html, tags={'p','br','hr','h1','h2','h3','h4','h5','h6',
        'strong','em','b','i','ul','ol','li','pre','code','blockquote','table',
        'thead','tbody','tr','th','td','a','del','sup','sub'},
        attributes={'a':['href','title'], 'code':['class'], 'ol':['start']},
        protocols={'http','https','mailto'}, strip=True)


def remove_media(folder, filename):
    if not filename:
        return
    root = Path(folder).resolve()
    path = (root / filename).resolve()
    if path.parent != root:
        raise ValueError('Invalid media path')
    path.unlink(missing_ok=True)

# --- Routes ---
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
        rendered[f] = sanitize_html(markdown.markdown(prepared_md, extensions=["fenced_code","tables","sane_lists"], output_format="html5"))
    return render_template("video.html", video=video, notes_html=rendered["notes"], cheatsheet_html=rendered["cheatsheet"], interview_qas_html=rendered["interview_qas"], mcqs_html=rendered["mcqs"])

@app.route('/delete/<int:video_id>', methods=['POST'])
def delete_video(video_id):
    db = get_db()
    video = query_db("SELECT filename, poster, status FROM videos WHERE id=?", [video_id], one=True)
    if video:
        if video['status'] in ('queued', 'processing'):
            flash('Cannot delete a lecture while processing is pending.')
            return redirect(url_for('index'))
        try:
            db.execute("DELETE FROM videos WHERE id=?", (video_id,))
            db.commit()
        except sqlite3.Error:
            db.rollback()
            app.logger.exception('Database deletion failed')
            flash('Could not delete lecture.')
            return redirect(url_for('index'))
        try:
            remove_media(app.config['UPLOAD_FOLDER_VIDEOS'], video['filename'])
            remove_media(app.config['UPLOAD_FOLDER_THUMBS'], video['poster'])
            flash('Video deleted.')
        except (OSError, ValueError):
            app.logger.exception('Media cleanup failed')
            flash('Lecture deleted, but media cleanup requires attention.')
    return redirect(url_for('index'))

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
        title = request.form.get('title', '').strip()
        video_file = request.files.get('video')
        if not title or len(title) > 200 or not video_file or not video_file.filename:
            flash('A title of 1–200 characters and a video are required.')
            return redirect(url_for('upload_file'))
        if not allowed_file(video_file.filename):
            flash('Invalid file type.')
            return redirect(url_for('upload_file'))
        ext = '.' + video_file.filename.rsplit('.', 1)[1].lower()
        video_filename = f'{uuid.uuid4()}{ext}'
        thumb_filename = f'{uuid.uuid4()}.jpg'
        video_path = os.path.join(app.config['UPLOAD_FOLDER_VIDEOS'], video_filename)
        thumb_path = os.path.join(app.config['UPLOAD_FOLDER_THUMBS'], thumb_filename)
        db = get_db()
        try:
            video_file.save(video_path)
            if not generate_thumbnail(video_path, thumb_path):
                raise ValueError('Video cannot be decoded or thumbnail cannot be created.')
            cursor = db.execute("INSERT INTO videos (title, filename, poster) VALUES (?, ?, ?)",
                                (title, video_filename, thumb_filename))
            video_id = cursor.lastrowid
            db.commit()
        except Exception:
            db.rollback()
            app.logger.exception('Upload failed')
            for path in (video_path, thumb_path):
                try:
                    Path(path).unlink(missing_ok=True)
                except OSError:
                    app.logger.exception('Upload cleanup failed')
            flash('Upload failed. Check the video format and try again.')
            return redirect(url_for('upload_file'))
        try:
            _executor.submit(background_transcribe_and_summarize, video_id, video_path, title)
            flash('Lecture queued for processing.')
        except RuntimeError:
            set_processing_status(video_id, 'failed')
            flash('Processing could not start. Run the recovery utility.')
        return redirect(url_for('index'))
    return render_template("upload.html")

# --- Run App ---
if __name__ == '__main__':
    app.run(debug=False)
