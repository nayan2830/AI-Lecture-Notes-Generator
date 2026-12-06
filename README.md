# VideoLearn — AI Lecture Notes Generator

A Flask-based application that converts lecture videos into structured learning materials using local speech recognition and AI-assisted content generation.

Upload a lecture recording to generate a transcript, descriptive title, summary, detailed notes, cheatsheet, interview questions, multiple-choice questions and topic tags. Generated content is stored locally for later review.

![VideoLearn dashboard in light mode](img/screenshots/dashboard-light.png)

## Features

- Responsive, iOS-inspired Liquid Glass interface with light and dark themes.
- Drag-and-drop upload, searchable lecture cards, status badges and a tabbed study workspace.
- Upload and play lecture videos; automatically generate thumbnail previews.
- Transcribe speech locally using OpenAI Whisper Base.
- Generate summaries and descriptive titles using OpenRouter.
- Generate structured notes, cheatsheets, interview Q&A, MCQs and topic tags.
- Evaluate transcript-to-summary semantic similarity using BERTScore.
- Search the lecture library by title or topic tags.
- Process uploads through a single-worker executor and display processing status from SQLite.
- Enforce request-size and title limits, validate video decoding, protect POST forms with CSRF tokens and sanitize generated HTML.
- Recover incomplete lectures using a standalone repair utility, reusing saved transcripts where possible.
- Delete lectures together with their associated media files.

## Application screenshots

### Lecture library — dark mode

![Dark dashboard](img/screenshots/dashboard-dark.png)

### Upload interface

![Drag-and-drop upload](img/screenshots/upload-interface.png)

### Study workspace

**Summary**

![Summary](img/screenshots/study-summary.png)

**Study notes**

![Study notes](img/screenshots/study-notes.png)

**Cheatsheet**

![Cheatsheet](img/screenshots/study-cheatsheet.png)

**Interview Q&A**

![Interview Q&A](img/screenshots/study-interview-qa.png)

**MCQs**

![MCQs](img/screenshots/study-mcqs.png)

**Transcript**

![Transcript](img/screenshots/study-transcript.png)

### Mobile interface

| Lecture library | Study workspace (1) | Study workspace (2) |
| --- | --- | --- |
| ![Mobile dashboard](img/screenshots/mobile-dashboard.png) | ![Mobile workspace 1](img/screenshots/mobile-study-workspace1.png) | ![Mobile workspace 2](img/screenshots/mobile-study-workspace2.png) |

## Frontend architecture

The interface uses shared Jinja2 layouts, reusable component macros and local SVG icons. CSS custom properties define colors, spacing, radii, blur and motion. Vanilla JavaScript handles theme switching, dashboard dialogs, upload interactions and study tabs. Theme preference is stored in browser `localStorage` under `videolearn-theme`.

The dashboard supports title/tag search, status indicators and video previews. The upload page supports file browsing and drag-and-drop with client-side validation alongside server validation. The study workspace combines the video player with six content tabs. The redesign preserves existing Flask routes, database schema and AI processing logic.

MathJax 3.2.2 is loaded from jsDelivr on the study page; the former GitHub-markdown CSS CDN dependency has been removed. See [frontend integration notes](FRONTEND_REDESIGN_NOTES.md).

## System architecture

```mermaid
flowchart TD
    U[User browser] --> F[Flask application]
    F --> T[Jinja2 templates]
    T --> UI[Local CSS, JavaScript and SVG assets]
    F --> D[(SQLite database)]
    F --> M[Local video and thumbnail storage]
    F --> B[Single-worker executor]
    B --> W[Whisper Base]
    W --> D
    B --> O[Shared OpenRouter client]
    O --> L[OpenRouter API]
    B --> S[BERTScore]
    B --> D
    R[Standalone repair utility] --> B
    R --> D
```

The application uses a modular monolithic architecture. Flask handles requests, templates and database operations. The AI pipeline runs within the application process, while the standalone repair utility reuses the same processing functions when the server is stopped.

## Processing pipeline

```mermaid
flowchart TD
    A[Validate upload request] --> B[Save video and validate thumbnail]
    B --> C[Create queued database record]
    C --> Q[Single-worker queue]
    Q --> D[Set status to processing]
    D --> E[Whisper transcription]
    E --> F[Save transcript]
    F --> G[Generate title and summary]
    G --> H[Generate five study material sections]
    H --> I[Evaluate summary using BERTScore]
    I --> J[Save generated materials and set completed]
    E -. Error .-> K[Set failed]
    G -. Error .-> K
    H -. Error .-> K
    I -. Error .-> K
    K --> L[Manual repair utility]
    L --> M[Reuse saved transcript when available]
    M --> G
```

Long transcripts are split into chunks of up to 200,000 characters with a 300-character overlap. The generated summaries are combined before study material generation. The shared API client checks HTTP responses, completion status and nonempty content; the application validates the expected output sections.

## Technology stack

| Component | Technology |
| --- | --- |
| Language | Python 3.11 |
| Backend | Flask 3.1.2, Werkzeug |
| Frontend | HTML, CSS, vanilla JavaScript, Jinja2; Liquid Glass design |
| Formula rendering | MathJax 3.2.2 (CDN) |
| Database | SQLite |
| Speech recognition | OpenAI Whisper Base |
| Content generation | OpenRouter, `baidu/ernie-5.5-flash-preview:free` |
| Semantic evaluation | BERTScore, RoBERTa-large |
| Media processing | OpenCV, FFmpeg |
| ML runtime | PyTorch, Transformers |
| Content rendering | Markdown, Bleach 6.2.0 |
| Configuration | python-dotenv |
| Environment management | Conda |

## Project structure

```text
AI-Lecture-Notes-Generator/
├── app.py                       # Flask routes and AI processing pipeline
├── openrouter_client.py         # Shared API configuration and request handling
├── auto_update_transcripts.py   # Standalone repair utility
├── init_db.py                   # SQLite schema initialization
├── requirements.txt             # Pinned direct Python dependencies
├── environment.yml              # Conda environment definition
├── .env.example                 # Environment variable template
├── .gitignore                   # Excludes secrets and runtime artifacts
├── LICENSE                      # Apache 2.0 license
├── README.md                    # Project documentation
├── FRONTEND_REDESIGN_NOTES.md    # Frontend integration notes
├── img/
│   ├── processing_pipeline.png  # Original project diagram
│   ├── system_architecture.png   # Original project diagram
│   └── screenshots/             # 12 application screenshots
├── static/
│   ├── css/style.css             # Shared design system
│   ├── js/
│   │   ├── main.js               # Shared interactions and theme
│   │   ├── dashboard.js          # Library interactions
│   │   ├── upload.js             # Upload interactions
│   │   └── study.js              # Study workspace tabs
│   ├── images/
│   │   ├── logo.svg
│   │   └── favicon.svg
│   ├── thumbs/                  # Generated thumbnails
│   └── videos/                  # Uploaded videos
└── templates/
    ├── layout.html              # Base layout
    ├── index.html               # Lecture library and search
    ├── upload.html              # Lecture upload form
    ├── video.html               # Learning material viewer
    ├── _components.html         # Reusable macros
    └── _icons.html              # SVG icon sprite
```

The `.env` file, `database.db`, uploaded videos, generated thumbnails and model caches are local runtime artifacts and are not committed. The original diagrams are retained for reference; the Mermaid diagrams above describe the updated implementation.

## Getting started

### Prerequisites

- Git and Conda (Anaconda or Miniconda).
- FFmpeg installed separately and available on `PATH`.
- An OpenRouter API key and internet access for AI generation and initial model downloads.
- Sufficient disk space and memory for Whisper and BERTScore model weights.

The development environment was tested on Windows with Python 3.11.18 and CPU inference. Other platforms have not been independently verified.

### Installation

Clone the repository and open the project directory:

```powershell
git clone https://github.com/nayan2830/AI-Lecture-Notes-Generator.git
cd AI-Lecture-Notes-Generator
```

On Windows, FFmpeg can be installed with:

```powershell
winget install --id Gyan.FFmpeg --exact --source winget
```

Restart the terminal if needed and verify:

```powershell
ffmpeg -version
```

Create the environment using the same manual setup approach verified during development:

```powershell
conda create -n ai-lecture-notes --override-channels -c defaults python=3.11 pip -y
conda activate ai-lecture-notes
python -m pip install -r requirements.txt
python -m pip check
```

Alternatively, `conda env create -f environment.yml` defines the same intended direct dependencies. A fresh installation using the final YAML has not yet been independently tested. FFmpeg remains a separate prerequisite in either case.

### Environment configuration

Copy the example configuration (PowerShell):

```powershell
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
```

Open `.env` locally. Replace the secret placeholder with the generated value and the API key placeholder with a key obtained from [OpenRouter](https://openrouter.ai/keys).

| Variable | Purpose / default |
| --- | --- |
| `SECRET_KEY` | Required Flask session secret; generate a unique random value |
| `API_KEY` | Required OpenRouter API key for generation |
| `OPENROUTER_MODEL` | `baidu/ernie-5.5-flash-preview:free` |
| `OPENROUTER_FALLBACK_MODEL` | Optional alternative free model; empty by default |
| `OPENROUTER_MAX_TOKENS` | `8192` |
| `OPENROUTER_TIMEOUT` | `180` seconds (read timeout) |
| `UPLOAD_MAX_MB` | `500` MiB maximum HTTP request size, including multipart overhead |

The client rejects model IDs that do not end in `:free`. Model availability and provider limits can change; verify availability before selecting an alternative. A separate Hugging Face hosted inference API key is no longer required. Initial local model downloads may still use Hugging Face infrastructure.

Never commit or share your private `.env` file. Do not expose the Flask secret or API key in screenshots or logs.

### Initialize the database and start the application

```powershell
python init_db.py
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000).

The initialization script creates the expected schema for a fresh database. It is not a migration tool for older incompatible schemas. Back up existing databases before making schema changes.

## Usage

1. Open the upload page and enter a lecture title (1–200 characters after trimming).
2. Browse for a supported lecture video or drag it into the upload area, then submit the form.
3. Allow the background processing pipeline to finish; refresh the library as needed.
4. Open the lecture to review the video, summary, notes, cheatsheet, interview Q&A, MCQs and transcript using the study tabs.
5. Search by title or tags, or delete a completed or failed lecture when no longer needed. Queued and processing lectures cannot be deleted through the application.

Supported file extensions: `.mp4`, `.mov`, `.avi`, `.mkv`, `.m4v`. Actual decoding depends on available codecs and the media file's validity.

### Recover incomplete lectures

Stop Flask with `Ctrl+C` before running:

```powershell
python auto_update_transcripts.py
```

The utility scans for incomplete records and processes them sequentially. It reuses a saved transcript when available, regenerates missing learning materials, computes missing BERTScore values when necessary and updates processing status. If transcription is missing, the original video must still be available. Completed records with all required content are skipped.

A successful repair returns exit code 0; unsuccessful repairs return exit code 1. Recovery is manual, not an automatic retry or durable background job system.

## Database schema

The SQLite `videos` table contains 13 columns:

| Column | Type | Purpose |
| --- | --- | --- |
| `id` | INTEGER | Auto-incrementing primary key |
| `title` | TEXT | Lecture title |
| `filename` | TEXT | Stored video filename |
| `poster` | TEXT | Stored thumbnail filename |
| `description` | TEXT | Generated summary |
| `transcrib` | TEXT | Whisper transcript |
| `notes` | TEXT | Detailed notes |
| `cheatsheet` | TEXT | Revision material |
| `interview_qas` | TEXT | Interview questions and answers |
| `mcqs` | TEXT | Multiple-choice questions |
| `bertscore` | REAL | Transcript-to-summary semantic similarity F1 |
| `tags` | TEXT | Searchable topic tags |
| `status` | TEXT | Processing status; defaults to `queued` |

Processing states: `queued`, `processing`, `completed`, `failed`.

## Application routes and external API

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/` | Display lecture library; optional `q` search parameter |
| GET | `/upload` | Display upload form |
| POST | `/upload` | Accept title and video, start background processing |
| GET | `/video/<int:video_id>` | Display lecture and generated materials |
| POST | `/delete/<int:video_id>` | Delete lecture record and associated media |

Flask also provides its standard static-file route. These are server-rendered web routes, not a public JSON REST API.

The external generation endpoint is `POST https://openrouter.ai/api/v1/chat/completions`. Both the main application and repair utility use the shared OpenRouter client. Whisper and BERTScore inference run locally after their model weights are available.

## Testing and observed results

Manual development tests and temporary-database tests were performed on Windows. The following results were recorded during local development, not from a comprehensive benchmark dataset.

| Test | Observed result |
| --- | --- |
| Dependency verification | `pip check`: no broken requirements |
| Upload, playback, thumbnail, search and deletion | Passed in manual tests |
| Local Whisper and BERTScore inference | Passed |
| Original configured OpenRouter generation test | Successful |
| Processing lifecycle | Queued, processing, completed and failed states verified with simulated tests |
| Database connection cleanup | Temporary database deletion passed after explicit connection closure |
| Live API failure handling | Failed status recorded; transcript preserved |
| Manual recovery | 1 of 1 failed lecture recovered successfully |
| Completed lecture skipping | No incomplete records found after recovery |
| SQLite integrity | `ok` |
| Recovered lecture browser review | Passed in manual testing |

### Phase 12 regression verification

The following checks were executed locally after the security and reliability changes. Automated checks were run as PowerShell-fed Python scripts, not as a committed test suite.

| Category | Passed | Failed |
| --- | ---: | ---: |
| Security and HTML sanitization | 17 | 0 |
| Input validation and deletion | 13 | 0 |
| Simulated executor scheduling | 5 | 0 |
| AI section parsing | 4 | 0 |
| Mocked BERTScore reuse | 5 | 0 |
| Simulated failure and recovery | 12 | 0 |
| Manual browser regression | 20 | 0 |
| Total | 76 | 0 |

A new live upload completed with all seven text fields populated, a BERTScore F1 of 0.8072, and both media files present. The original recovered lecture remained intact; SQLite integrity was `ok` and the repair utility found no incomplete records. The new lecture generated 8,058 transcript characters, 2,095 summary characters, 2,301 notes characters, 447 cheatsheet characters, 827 interview Q&A characters, 771 MCQ characters and 54 tag characters. These are individual observations, not a quality benchmark.

### Phase 15 — Frontend integration and regression verification

The redesigned interface was tested locally with the existing backend and real AI pipeline. The following checks were reported as passed:

| Category | Passed | Failed |
| --- | ---: | ---: |
| Dashboard, theme, responsive layout, study workspace and upload validation | 32 | 0 |
| Live upload and AI generation | 20 | 0 |
| Rendered pages, CSRF, static assets, sanitization and database checks | 24 | 0 |
| Phase 15 subtotal | 76 | 0 |
| Final post-merge smoke testing | 7 | 0 |
| Cumulative Phase 12 and Phase 15 check executions | 159 | 0 |

These counts combine manual and scripted checks, including repeated regression checks; they are not a committed automated test suite or a measure of exhaustive coverage. The frontend redesign was assisted by Claude, which separately reported 69 Chromium browser checks using stubbed AI libraries and a sanitization stand-in. Those checks are excluded from the local total.

The final live upload generated the following results:

| Output | Recorded result |
| --- | ---: |
| Transcript | 7,345 characters |
| Summary | 2,099 characters |
| Notes | 1,550 characters |
| Cheatsheet | 382 characters |
| Interview Q&A | 788 characters |
| MCQs | 848 characters |
| Tags | 71 characters |
| BERTScore F1 | 0.8061 |
| Final status | Completed |

All three lecture records were completed with their videos and thumbnails present. SQLite integrity was `ok`, the repair utility found no incomplete records, and dependency and compilation checks passed. The same sample lecture was reused for these regression runs; results are not independent quality benchmarks.

### Example recovered lecture

**Array Basics: Definition, Properties, and Indexing**

| Output | Recorded result |
| --- | ---: |
| Transcript | 5,784 characters |
| Summary | 1,815 characters |
| Notes | 1,849 characters |
| Cheatsheet | 660 characters |
| Interview Q&A | 1,556 characters |
| MCQs | 1,267 characters |
| Tags | 76 characters |
| BERTScore F1 | 0.8135 |
| Final status | Completed |

An earlier application test recorded BERTScore F1 of 0.8066. These individual observations measure semantic similarity between transcript and summary, not factual accuracy, transcription accuracy or overall system accuracy. They do not establish an improvement in model quality. No controlled accuracy, throughput or concurrent-load benchmark has been completed for this revision.

## Privacy, security and limitations

- Whisper transcription runs locally, but transcript text and generated summaries are sent to OpenRouter for content generation. Only upload content you are authorized to process externally.
- Free-tier model availability, rate limits and response formatting can cause generation failures. One actual failure was recovered manually; its original cause was not established.
- The single-worker executor limits concurrent processing within one process; its queue is in memory and is not bounded or durable. Unexpected shutdown recovery has not been tested; run the repair utility with Flask stopped. BERTScore is initialized lazily and reused within the process.
- The application has no user authentication or per-user access control. Uploads are checked for extension and successful frame decoding/thumbnail creation, not full video or audio validity. Session-based CSRF checks and allowlist HTML sanitization passed selected tests, but do not constitute a comprehensive security audit. File cleanup after database deletion is best effort; filesystem errors may leave orphaned media.
- Long videos and model inference can require substantial memory, disk space and processing time. AI-generated content may contain errors and should be reviewed.
- BERTScore is a semantic similarity measure, not a guarantee of correctness. Evaluation uses English configuration.
- Status refresh is manual. Uploads use a normal form POST with an uploading indicator, not byte-level progress. MCQs are rendered learning materials, not an interactive scored quiz.
- Native Safari and Firefox compatibility, screen-reader accessibility and MathJax formula rendering have not been verified. Mobile layout was checked using browser emulation. If MathJax cannot load, formulas remain as plain text.
- The Flask development server is intended for local testing, not production deployment.

## Future improvements

- Automatic status refresh, improved recovery feedback and byte-level upload progress.
- Broader browser and accessibility testing, formula rendering verification and interactive quizzes.
- Durable job queue, controlled retries and restart recovery.
- Authentication, stronger media validation, bounded queue and additional browser security review for deployment.
- Timestamped transcripts, multilingual evaluation and slide/diagram extraction.
- Persist a repeatable automated regression suite and conduct systematic quality and performance evaluation.

## Attribution and License

This project was originally developed as a collaborative group project under the name **VideoLearn**. The original project source code was uploaded to the GitHub account of one of our team members, [08Omkarmagar](https://github.com/08Omkarmagar), and is available in the [original project repository](https://github.com/08Omkarmagar/P1).

This repository represents an updated and enhanced version of our original group project, developed using the original project source code as its foundation.

The updated version includes improvements in dependency management, database configuration, environment security, AI model integration, processing status management, error handling, failure recovery, application testing, frontend design, and project documentation. The Liquid Glass frontend redesign was implemented with assistance from Claude and integrated and tested locally.

Credit for the original implementation belongs to all members of the original project team. The original implementation, architecture diagrams, copyright notice, and license have been preserved with appropriate attribution.

**Copyright 2024** (original copyright notice retained).

This project is licensed under the **Apache License, Version 2.0**. See the [LICENSE](LICENSE) file for the full license terms.

## References

- [Flask](https://flask.palletsprojects.com/)
- [OpenAI Whisper](https://github.com/openai/whisper)
- [OpenRouter documentation](https://openrouter.ai/docs)
- [BERTScore](https://github.com/Tiiiger/bert_score)
- [FFmpeg](https://ffmpeg.org/)
- [SQLite](https://www.sqlite.org/)
