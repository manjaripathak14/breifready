import json
import os
import secrets
from datetime import datetime
from functools import wraps
from io import BytesIO

from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort, send_file
from werkzeug.security import generate_password_hash, check_password_hash
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

import database
import ai_helper

load_dotenv()
app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "development-secret-change-me")
CATEGORIES = ["Website", "Mobile Application", "E-commerce", "AI/ML Project", "Software Development", "Other"]

database.init_db()


def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


def owned_project(project_id):
    with database.get_db() as db:
        project = db.execute(
            "SELECT * FROM projects WHERE id=? AND user_id=?",
            (project_id, session["user_id"])
        ).fetchone()
    if not project:
        abort(404)
    return project


def project_requirements(project_id):
    with database.get_db() as db:
        return db.execute(
            "SELECT * FROM requirements WHERE project_id=? ORDER BY id",
            (project_id,)
        ).fetchall()


def ensure_questionnaire(project_id):
    with database.get_db() as db:
        form = db.execute("SELECT * FROM questionnaires WHERE project_id=?", (project_id,)).fetchone()
        if not form:
            db.execute(
                "INSERT INTO questionnaires(project_id,introduction) VALUES(?,?)",
                (project_id, "Please answer these questions so we can finalize your project requirements.")
            )
            form = db.execute("SELECT * FROM questionnaires WHERE project_id=?", (project_id,)).fetchone()
        return form


@app.context_processor
def inject_globals():
    return {"current_user": session.get("user_name"), "categories": CATEGORIES}


@app.route("/")
def index():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 8:
            flash("Enter your name, a valid email and a password of at least 8 characters.", "danger")
        else:
            try:
                with database.get_db() as db:
                    cursor = db.execute(
                        "INSERT INTO users(name,email,password_hash) VALUES(?,?,?)",
                        (name, email, generate_password_hash(password))
                    )
                    session["user_id"] = cursor.lastrowid
                    session["user_name"] = name
                flash("Account created. Welcome to BriefReady!", "success")
                return redirect(url_for("dashboard"))
            except Exception:
                flash("That email address is already registered.", "danger")
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with database.get_db() as db:
            user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            return redirect(url_for("dashboard"))
        flash("Incorrect email or password.", "danger")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


@app.route("/dashboard")
@login_required
def dashboard():
    search = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    sql = "SELECT * FROM projects WHERE user_id=?"
    params = [session["user_id"]]
    if search:
        sql += " AND (name LIKE ? OR category LIKE ?)"
        params += [f"%{search}%", f"%{search}%"]
    if status:
        sql += " AND status=?"
        params.append(status)
    sql += " ORDER BY created_at DESC"
    with database.get_db() as db:
        projects = db.execute(sql, params).fetchall()
    return render_template("dashboard.html", projects=projects, search=search, selected_status=status)


@app.route("/project/new", methods=["GET", "POST"])
@login_required
def create_project():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        category = request.form.get("category", "")
        client_request = request.form.get("client_request", "").strip()
        if not name or category not in CATEGORIES or len(client_request) < 10:
            flash("Please complete all fields. The client request must contain at least 10 characters.", "danger")
            return render_template("create_project.html")
        token = secrets.token_urlsafe(24)
        with database.get_db() as db:
            cursor = db.execute(
                "INSERT INTO projects(user_id,name,category,client_request,client_token) VALUES(?,?,?,?,?)",
                (session["user_id"], name, category, client_request, token)
            )
            project_id = cursor.lastrowid
        return redirect(url_for("analyze_project", project_id=project_id))
    return render_template("create_project.html")


@app.route("/project/<int:project_id>/analyze", methods=["GET", "POST"])
@login_required
def analyze_project(project_id):
    project = owned_project(project_id)
    if request.method == "POST":
        analysis, mode = ai_helper.analyze_requirements(project["category"], project["client_request"])
        with database.get_db() as db:
            db.execute("DELETE FROM requirements WHERE project_id=?", (project_id,))
            for status in ["confirmed", "unclear", "missing"]:
                for item in analysis.get(status, []):
                    requirement = str(item.get("requirement", "")).strip()
                    if requirement:
                        db.execute(
                            "INSERT INTO requirements(project_id,requirement,status,source_text) VALUES(?,?,?,?)",
                            (project_id, requirement, status.title(), str(item.get("source_text", "")))
                        )
            db.execute("UPDATE projects SET status='Analysis complete' WHERE id=?", (project_id,))
        flash(f"Analysis complete using {mode}.", "success")
        return redirect(url_for("analyze_project", project_id=project_id))
    requirements = project_requirements(project_id)
    mode = "Saved analysis" if requirements else None
    return render_template("analysis.html", project=project, requirements=requirements, mode=mode)


@app.route("/project/<int:project_id>/requirements/update", methods=["POST"])
@login_required
def update_requirements(project_id):
    owned_project(project_id)
    with database.get_db() as db:
        for req in db.execute("SELECT id FROM requirements WHERE project_id=?", (project_id,)).fetchall():
            new_text = request.form.get(f"text_{req['id']}", "").strip()
            new_status = request.form.get(f"status_{req['id']}", "")
            if new_text and new_status in ["Confirmed", "Unclear", "Missing"]:
                db.execute("UPDATE requirements SET requirement=?,status=? WHERE id=? AND project_id=?",
                           (new_text, new_status, req["id"], project_id))
    flash("Requirement analysis updated.", "success")
    return redirect(url_for("analyze_project", project_id=project_id))


@app.route("/project/<int:project_id>/questionnaire", methods=["GET", "POST"])
@login_required
def questionnaire(project_id):
    project = owned_project(project_id)
    form = ensure_questionnaire(project_id)
    if request.method == "POST":
        introduction = request.form.get("introduction", "").strip()
        questions = [q.strip() for q in request.form.getlist("questions") if q.strip()]
        with database.get_db() as db:
            db.execute("UPDATE questionnaires SET introduction=? WHERE id=?", (introduction, form["id"]))
            db.execute("DELETE FROM questions WHERE questionnaire_id=?", (form["id"],))
            for question in questions:
                db.execute("INSERT INTO questions(questionnaire_id,question_text) VALUES(?,?)",
                           (form["id"], question))
        flash("Questionnaire saved.", "success")
        return redirect(url_for("questionnaire", project_id=project_id))
    with database.get_db() as db:
        questions = db.execute("SELECT * FROM questions WHERE questionnaire_id=?", (form["id"],)).fetchall()
    if not questions:
        suggested = ai_helper.suggest_questions(project["category"], [dict(r) for r in project_requirements(project_id)])
        with database.get_db() as db:
            for question in suggested:
                db.execute("INSERT INTO questions(questionnaire_id,question_text) VALUES(?,?)", (form["id"], question))
        with database.get_db() as db:
            questions = db.execute("SELECT * FROM questions WHERE questionnaire_id=?", (form["id"],)).fetchall()
    return render_template("questionnaire.html", project=project, form=form, questions=questions)


@app.route("/client/<token>", methods=["GET", "POST"])
def client_form(token):
    with database.get_db() as db:
        project = db.execute("SELECT * FROM projects WHERE client_token=?", (token,)).fetchone()
        if not project:
            abort(404)
        form = db.execute("SELECT * FROM questionnaires WHERE project_id=?", (project["id"],)).fetchone()
        questions = db.execute("SELECT * FROM questions WHERE questionnaire_id=?", (form["id"],)).fetchall() if form else []
        existing = db.execute("SELECT * FROM client_responses WHERE project_id=?", (project["id"],)).fetchall()
    if request.method == "POST":
        if not questions:
            flash("This questionnaire does not have any questions yet.", "warning")
            return redirect(url_for("client_form", token=token))
        with database.get_db() as db:
            for question in questions:
                answer = request.form.get(f"answer_{question['id']}", "").strip()
                old = db.execute("SELECT id FROM client_responses WHERE project_id=? AND question_id=?",
                                 (project["id"], question["id"])).fetchone()
                if old:
                    db.execute("UPDATE client_responses SET answer=?,created_at=CURRENT_TIMESTAMP WHERE id=?",
                               (answer, old["id"]))
                else:
                    db.execute("INSERT INTO client_responses(project_id,question_id,answer) VALUES(?,?,?)",
                               (project["id"], question["id"], answer))
            db.execute("UPDATE projects SET status='Client responses received' WHERE id=?", (project["id"],))
        flash("Thank you! Your responses have been submitted.", "success")
        return redirect(url_for("client_form", token=token))
    response_map = {r["question_id"]: r["answer"] for r in existing}
    return render_template("client_form.html", project=project, form=form, questions=questions, response_map=response_map)


@app.route("/project/<int:project_id>/brief", methods=["GET", "POST"])
@login_required
def project_brief(project_id):
    project = owned_project(project_id)
    requirements = [dict(r) for r in project_requirements(project_id)]
    with database.get_db() as db:
        responses = db.execute("""
            SELECT q.question_text AS question, cr.answer, cr.created_at
            FROM client_responses cr JOIN questions q ON q.id=cr.question_id
            WHERE cr.project_id=? ORDER BY cr.id
        """, (project_id,)).fetchall()
        brief = db.execute("SELECT * FROM approved_briefs WHERE project_id=?", (project_id,)).fetchone()
    if request.method == "POST":
        brief_text = request.form.get("brief_text", "").strip()
        action = request.form.get("action")
        if not brief_text:
            flash("The brief cannot be empty.", "danger")
        else:
            approved = 1 if action == "approve" else 0
            approved_at = datetime.now().isoformat(timespec="seconds") if approved else None
            with database.get_db() as db:
                db.execute("""
                    INSERT INTO approved_briefs(project_id,brief_text,approved,approved_at)
                    VALUES(?,?,?,?)
                    ON CONFLICT(project_id) DO UPDATE SET
                    brief_text=excluded.brief_text, approved=excluded.approved,
                    approved_at=excluded.approved_at, updated_at=CURRENT_TIMESTAMP
                """, (project_id, brief_text, approved, approved_at))
                db.execute("UPDATE projects SET status=? WHERE id=?",
                           ("Brief approved" if approved else "Brief draft", project_id))
            flash("Brief approved. This is now the reference scope." if approved else "Brief draft saved.", "success")
            return redirect(url_for("project_brief", project_id=project_id))
    if brief:
        brief_text = brief["brief_text"]
    else:
        brief_text = ai_helper.generate_brief(project, requirements, [dict(r) for r in responses])
    return render_template("project_brief.html", project=project, brief=brief, brief_text=brief_text,
                           responses=responses, requirements=requirements)


@app.route("/project/<int:project_id>/brief/pdf")
@login_required
def brief_pdf(project_id):
    project = owned_project(project_id)
    with database.get_db() as db:
        brief = db.execute("SELECT * FROM approved_briefs WHERE project_id=?", (project_id,)).fetchone()
    if not brief or not brief["approved"]:
        flash("Approve the brief before downloading the official PDF.", "warning")
        return redirect(url_for("project_brief", project_id=project_id))
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    y = height - 55
    pdf.setTitle(f"BriefReady - {project['name']}")
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(50, y, "BriefReady - Approved Project Brief")
    y -= 32
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(50, y, project["name"][:90])
    y -= 24
    pdf.setFont("Helvetica", 9)
    for line in brief["brief_text"].splitlines():
        if y < 55:
            pdf.showPage()
            y = height - 55
            pdf.setFont("Helvetica", 9)
        line = line.encode("latin-1", "replace").decode("latin-1")
        for start in range(0, len(line), 105):
            pdf.drawString(50, y, line[start:start+105])
            y -= 13
    pdf.save()
    buffer.seek(0)
    return send_file(buffer, as_attachment=True, download_name="BriefReady_Approved_Brief.pdf", mimetype="application/pdf")


@app.route("/project/<int:project_id>/scope", methods=["GET", "POST"])
@login_required
def scope_check(project_id):
    project = owned_project(project_id)
    with database.get_db() as db:
        brief = db.execute("SELECT * FROM approved_briefs WHERE project_id=? AND approved=1", (project_id,)).fetchone()
        history = db.execute("SELECT * FROM scope_change_requests WHERE project_id=? ORDER BY created_at DESC",
                             (project_id,)).fetchall()
    result = None
    mode = None
    new_request = ""
    if request.method == "POST":
        new_request = request.form.get("new_request", "").strip()
        if not brief:
            flash("Approve the project brief before checking scope changes.", "warning")
        elif len(new_request) < 5:
            flash("Please enter a more detailed client request.", "danger")
        else:
            result, mode = ai_helper.compare_scope(brief["brief_text"], new_request)
            with database.get_db() as db:
                db.execute("""
                    INSERT INTO scope_change_requests(project_id,new_request,classification,result_json)
                    VALUES(?,?,?,?)
                """, (project_id, new_request, result.get("classification", "NEEDS CLARIFICATION"), json.dumps(result)))
            flash(f"Comparison completed using {mode}.", "success")
            with database.get_db() as db:
                history = db.execute("SELECT * FROM scope_change_requests WHERE project_id=? ORDER BY created_at DESC",
                                     (project_id,)).fetchall()
    return render_template("scope_check.html", project=project, brief=brief, history=history,
                           result=result, mode=mode, new_request=new_request)


@app.errorhandler(404)
def not_found(error):
    return render_template("404.html"), 404


if __name__ == "__main__":
    app.run(debug=True)
