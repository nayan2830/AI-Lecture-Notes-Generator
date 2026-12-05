# Modified: reuse the main pipeline to repair incomplete lecture records.
# Run with the Flask server stopped to avoid competing processing jobs.
import sqlite3
import math
from contextlib import closing
from pathlib import Path
from app import (DATABASE, app, background_transcribe_and_summarize,
                 generate_summary, evaluate_semantic_similarity,
                 set_processing_status)


def process_video(video):
    video_id = video['id']
    try:
        set_processing_status(video_id, 'processing')
        text = video['transcrib']
        if not text or not text.strip():
            path = Path(app.config['UPLOAD_FOLDER_VIDEOS']) / video['filename']
            if not path.is_file():
                raise FileNotFoundError('Lecture video missing')
            background_transcribe_and_summarize(video_id, str(path), video['title'])
        elif any(not (video[f] or '').strip() for f in MATERIAL_FIELDS):
            generate_summary(video_id, video['title'], text)
        else:
            score = video['bertscore']
            if score is None or not math.isfinite(score):
                score = evaluate_semantic_similarity(text, video['description'])
            if score is None or not math.isfinite(score):
                raise RuntimeError('BERTScore evaluation failed')
            with closing(sqlite3.connect(DATABASE)) as db, db:
                db.execute("UPDATE videos SET bertscore=?, status='completed' WHERE id=?", (score, video_id))
        with closing(sqlite3.connect(DATABASE)) as db, db:
            row = db.execute('SELECT status FROM videos WHERE id=?', (video_id,)).fetchone()
        return bool(row and row[0] == 'completed')
    except Exception as error:
        print(f'Repair failed for video {video_id}: {error}')
        set_processing_status(video_id, 'failed')
        return False


MATERIAL_FIELDS = ('description', 'notes', 'cheatsheet', 'interview_qas', 'mcqs', 'tags')


def main():
    with closing(sqlite3.connect(DATABASE)) as db, db:
        db.row_factory = sqlite3.Row
        videos = db.execute('SELECT * FROM videos').fetchall()
    missing = [v for v in videos if not (v['transcrib'] or '').strip()
               or any(not (v[f] or '').strip() for f in MATERIAL_FIELDS)
               or v['bertscore'] is None or not math.isfinite(v['bertscore']) or v['status'] != 'completed']
    if not missing:
        print('No incomplete lecture records found.')
        return 0
    passed = sum(process_video(v) for v in missing)
    print(f'Repair completed: {passed}/{len(missing)} successful.')
    return 0 if passed == len(missing) else 1


if __name__ == '__main__':
    raise SystemExit(main())
