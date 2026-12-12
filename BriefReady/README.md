# BriefReady

**Tagline:** No Guesswork. Just Great Work.

BriefReady is a beginner-friendly Flask application for clarifying client requirements, collecting answers, approving project scope and checking new requests for possible scope changes.

## Technology
- HTML5, CSS3 and vanilla JavaScript
- Python and Flask
- SQLite (`sqlite3`)
- Groq API (optional)
- ReportLab for PDF export

## Setup (Windows / VS Code)

1. Install Python 3.10 or newer.
2. Open this folder in VS Code.
3. Open the terminal and create a virtual environment:

   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

4. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

5. Copy `.env.example` to `.env`.
6. Keep `AI_MODE=demo` to use clearly labelled rule-based demo mode.
7. Run:

   ```powershell
   python app.py
   ```

8. Open http://127.0.0.1:5000

The SQLite database is automatically created at `database/briefready.db`.

## Enable Groq AI

1. Create an API key in the Groq developer console.
2. Put it in `.env` as `GROQ_API_KEY=your_actual_key`.
3. Change `AI_MODE=demo` to `AI_MODE=groq`.
4. Restart the Flask server.

The key stays on the Python server and is never sent to the browser. If a Groq request fails, the application falls back to clearly labelled demo logic.

## Main workflow

1. Register and log in as a freelancer.
2. Create a project and paste the client's original request.
3. Run requirement analysis.
4. Edit the Confirmed / Unclear / Missing classifications.
5. Review the generated questionnaire and copy the unique client link.
6. Open the client link in a private/incognito window to submit answers without logging in.
7. Review responses, edit the project brief and approve it.
8. Download the approved brief as PDF.
9. Compare new client requests against the approved scope.

## Security notes

- Passwords are stored using Werkzeug password hashing.
- Private project routes check project ownership.
- Client forms use random URL-safe tokens and do not require client accounts.
- Use a strong `SECRET_KEY` and HTTPS before any public deployment.
- Demo analysis and demo scope comparison are heuristic examples, not AI-generated results.
- This is a college MVP; add CSRF protection, rate limiting, email verification and production deployment hardening before real commercial use.

## Database tables

`users`, `projects`, `requirements`, `questionnaires`, `questions`, `client_responses`, `approved_briefs`, `scope_change_requests`.
