import os
import sqlite3
import threading
import time
import requests
import whisper
from bert_score import score as bert_score
from dotenv import load_dotenv

# Modified to load local environment configuration.
load_dotenv()

# --- Configuration ---
DATABASE = "database.db"
VIDEOS_FOLDER = "static/videos"

# --- Whisper model singleton ---
_whisper_model = None


def get_whisper_model():
    """Load Whisper model once and reuse it."""
    global _whisper_model
    if _whisper_model is None:
        print("🎧 Loading Whisper model (base)...")
        _whisper_model = whisper.load_model("base")
        print("✅ Whisper model loaded.")
    return _whisper_model


# --- Helper: Compute BERTScore ---
def compute_bertscore(reference_text, summary_text):
    """Compute BERTScore F1 similarity between transcript and summary."""
    try:
        if not reference_text or not summary_text:
            return None

        _, _, f1 = bert_score([summary_text], [reference_text], lang="en", verbose=False)
        bert_f1 = f1.mean().item()

        print(f"🔍 Semantic similarity (BERTScore F1): {bert_f1:.4f}")
        return bert_f1
    except Exception as e:
        print(f"⚠️ BERTScore computation failed: {e}")
        return None


# --- Core functions ---
def generate_transcript(video_id, video_path, title):
    """Generate a transcript for the given video."""
    try:
        print(f"🔊 Transcribing: {title}")
        model = get_whisper_model()
        result = model.transcribe(video_path)
        text = result.get("text", "").strip()
        if not text:
            print(f"⚠️ Empty transcript for {title}")
            return None

        db = sqlite3.connect(DATABASE, timeout=10.0)
        db.execute("UPDATE videos SET transcrib = ? WHERE id = ?", (text, video_id))
        db.commit()
        db.close()

        print(f"✅ Transcript saved for '{title}'")
        return text
    except Exception as e:
        print(f"❌ Error transcribing {title}: {e}")
        return None


def generate_summary(video_id, title, text):
    """Generate a summary using Hugging Face API and compute BERTScore."""
    HF_API_KEY = os.environ.get("HF_API_KEY")
    HF_API_URL = "https://router.huggingface.co/hf-inference/models/facebook/bart-large-cnn"

    if not HF_API_KEY:
        print("⚠️ No HF_API_KEY found. Skipping summarization.")
        return None

    if not text or len(text) < 50:
        print(f"⚠️ Transcript too short for summarization ({len(text)} chars). Skipping '{title}'.")
        return None

    headers = {"Authorization": f"Bearer {HF_API_KEY}"}
    print(f"🧠 Summarizing '{title}'...")

    chunk_size = 3500
    overlap = 200
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start = end - overlap

    summaries = []
    for i, chunk in enumerate(chunks, start=1):
        try:
            print(f"🧩 Sending chunk {i}/{len(chunks)} to Hugging Face API...")
            response = requests.post(
                HF_API_URL, headers=headers, json={"inputs": chunk}, timeout=60
            )
            if response.status_code != 200:
                print(f"⚠️ HF API error {response.status_code}: {response.text}")
                continue
            data = response.json()
            if isinstance(data, list) and len(data) > 0:
                summaries.append(data[0].get("summary_text", ""))
        except Exception as e:
            print(f"⚠️ Chunk {i} failed: {e}")

    summary_text = " ".join(summaries).strip() if summaries else None

    if summary_text:
        db = sqlite3.connect(DATABASE, timeout=10.0)
        db.execute("UPDATE videos SET description = ? WHERE id = ?", (summary_text, video_id))
        db.commit()

        # Compute and save BERTScore
        bert_f1 = compute_bertscore(text, summary_text)
        if bert_f1 is not None:
            db.execute("UPDATE videos SET bertscore = ? WHERE id = ?", (bert_f1, video_id))
            db.commit()

        db.close()

        print(f"✅ Summary saved for '{title}' (BERTScore={bert_f1:.4f})")
        return summary_text
    else:
        print(f"⚠️ No summary generated for '{title}'.")
        return None


def process_video(video):
    """Process a single video (transcribe, summarize, and/or compute BERTScore)."""
    video_id = video["id"]
    title = video["title"]
    filename = video["filename"]
    transcrib = video["transcrib"]
    description = video["description"]
    bertscore_value = video["bertscore"]

    video_path = os.path.join(VIDEOS_FOLDER, filename)
    if not os.path.exists(video_path):
        print(f"❌ Video file missing: {video_path}")
        return

    # Step 1: Transcribe if needed
    if not transcrib:
        transcrib = generate_transcript(video_id, video_path, title)

    # Step 2: Summarize if needed
    if transcrib and not description:
        description = generate_summary(video_id, title, transcrib)

    # Step 3: Compute BERTScore if missing
    if transcrib and description and bertscore_value is None:
        print(f"📈 Calculating BERTScore for '{title}'...")
        bert_f1 = compute_bertscore(transcrib, description)
        if bert_f1 is not None:
            db = sqlite3.connect(DATABASE, timeout=10.0)
            db.execute("UPDATE videos SET bertscore = ? WHERE id = ?", (bert_f1, video_id))
            db.commit()
            db.close()
            print(f"✅ BERTScore updated for '{title}': {bert_f1:.4f}")


# --- Main ---
def main():
    print("🔍 Checking for videos missing transcripts, descriptions, or BERTScore...")
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    videos = db.execute("SELECT id, title, filename, transcrib, description, bertscore FROM videos").fetchall()
    db.close()

    missing = [v for v in videos if not v["transcrib"] or not v["description"] or v["bertscore"] is None]

    if not missing:
        print("✅ All videos already have transcripts, summaries, and BERTScore.")
        return

    print(f"⚠️ Found {len(missing)} video(s) needing updates.")
    threads = []

    for v in missing:
        print(f"➡️  Queuing: {v['title']}")
        t = threading.Thread(target=process_video, args=(v,), daemon=True)
        t.start()
        threads.append(t)

    for t in threads:
        t.join()

    print("\n🎉 Done! All missing transcripts, summaries, and BERTScores have been processed.")


if __name__ == "__main__":
    main()
