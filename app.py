
import os, sqlite3, uuid, json, base64

from datetime import datetime

from functools import wraps

from pathlib import Path



import requests

from dotenv import load_dotenv

from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify

from werkzeug.security import generate_password_hash, check_password_hash

from werkzeug.utils import secure_filename



ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

DB_PATH = ROOT / "stylemate.db"

UPLOAD_DIR = ROOT / "static" / "uploads"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED = {"png", "jpg", "jpeg", "webp"}



app = Flask(__name__)

app.secret_key = os.getenv("SECRET_KEY", "stylemate-demo-secret-change-me")

app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024



def db():

    conn = sqlite3.connect(DB_PATH)

    conn.row_factory = sqlite3.Row

    return conn



def init_db():

    with db() as con:

        con.executescript("""

        CREATE TABLE IF NOT EXISTS users(

            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,

            email TEXT UNIQUE NOT NULL, password TEXT NOT NULL,

            role TEXT DEFAULT 'user', created_at TEXT DEFAULT CURRENT_TIMESTAMP

        );

        CREATE TABLE IF NOT EXISTS profiles(

            user_id INTEGER PRIMARY KEY, body_type TEXT DEFAULT '',

            skin_tone TEXT DEFAULT '', style_preference TEXT DEFAULT '',

            favorite_colors TEXT DEFAULT '', FOREIGN KEY(user_id) REFERENCES users(id)

        );

        CREATE TABLE IF NOT EXISTS wardrobe(

            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,

            item_name TEXT NOT NULL, category TEXT NOT NULL, color TEXT DEFAULT '',

            occasion TEXT DEFAULT 'Any', image TEXT DEFAULT '',

            created_at TEXT DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY(user_id) REFERENCES users(id)

        );

        CREATE TABLE IF NOT EXISTS ratings(

            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,

            outfit TEXT NOT NULL, score INTEGER NOT NULL, feedback TEXT DEFAULT '',

            created_at TEXT DEFAULT CURRENT_TIMESTAMP

        );

        CREATE TABLE IF NOT EXISTS saved_outfits(

            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,

            occasion TEXT NOT NULL, outfit_json TEXT NOT NULL,

            created_at TEXT DEFAULT CURRENT_TIMESTAMP

        );

        """)

        admin = con.execute("SELECT id FROM users WHERE email=?", ("admin@stylemate.demo",)).fetchone()

        if not admin:

            con.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)",

                        ("STYLEMATE Admin", "admin@stylemate.demo",

                         generate_password_hash("StyleMate@123"), "admin"))

        # Clear old geometric labels; they are not body-build descriptions.
        con.execute("UPDATE profiles SET body_type='' WHERE body_type IN ('Rectangle','Triangle','Inverted Triangle','Oval','Hourglass')")
        # Demo user is optional; safe to log in or register your own account.

        demo = con.execute("SELECT id FROM users WHERE email=?", ("demo@stylemate.demo",)).fetchone()

        if not demo:

            cur = con.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)",

                              ("Demo Stylist", "demo@stylemate.demo",

                               generate_password_hash("StyleMate@123"), "user"))

            con.execute("INSERT INTO profiles(user_id,body_type,skin_tone,style_preference,favorite_colors) VALUES(?,?,?,?,?)",

                        (cur.lastrowid, "Average", "Medium", "Smart Casual", "Black, White, Navy"))

            sample = [

                ("White Oxford Shirt","Tops","White","Formal"),

                ("Black T-shirt","Tops","Black","Casual"),

                ("Navy Blazer","Outerwear","Navy","Formal"),

                ("Beige Chinos","Bottoms","Beige","Smart Casual"),

                ("Black Trousers","Bottoms","Black","Formal"),

                ("White Sneakers","Footwear","White","Casual"),

                ("Black Loafers","Footwear","Black","Formal"),

                ("Silver Watch","Accessories","Silver","Any"),

                ("Black Belt","Accessories","Black","Any")

            ]

            con.executemany("INSERT INTO wardrobe(user_id,item_name,category,color,occasion) VALUES(?,?,?,?,?)",

                            [(cur.lastrowid,*x) for x in sample])



def current_user():

    if "user_id" not in session: return None

    with db() as con:

        return con.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()



def login_required(fn):

    @wraps(fn)

    def wrapper(*args, **kwargs):

        if not current_user():

            flash("Please log in to continue.", "warning")

            return redirect(url_for("login"))

        return fn(*args, **kwargs)

    return wrapper



def admin_required(fn):

    @wraps(fn)

    def wrapper(*args, **kwargs):

        user = current_user()

        if not user or user["role"] != "admin":

            flash("Administrator access required.", "warning")

            return redirect(url_for("dashboard"))

        return fn(*args, **kwargs)

    return wrapper



@app.context_processor

def inject_user():

    return {"logged_user": current_user()}



@app.route("/")

def index():

    return render_template("index.html")



@app.route("/register", methods=["GET","POST"])

def register():

    if request.method == "POST":

        name, email, password = request.form.get("name","").strip(), request.form.get("email","").strip().lower(), request.form.get("password","")

        if not name or not email or len(password) < 8:

            flash("Enter your name, a valid email and a password of at least 8 characters.", "danger")

            return redirect(url_for("register"))

        try:

            with db() as con:

                cur = con.execute("INSERT INTO users(name,email,password) VALUES(?,?,?)",

                                  (name,email,generate_password_hash(password)))

                con.execute("INSERT INTO profiles(user_id) VALUES(?)", (cur.lastrowid,))

            session["user_id"] = cur.lastrowid

            flash("Your STYLEMATE account is ready. Complete your style profile!", "success")

            return redirect(url_for("profile"))

        except sqlite3.IntegrityError:

            flash("That email is already registered.", "danger")

    return render_template("auth.html", mode="register")



@app.route("/login", methods=["GET","POST"])

def login():

    if request.method == "POST":

        email, password = request.form.get("email","").strip().lower(), request.form.get("password","")

        with db() as con:

            user = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()

        if user and check_password_hash(user["password"], password):

            session.clear()

            session["user_id"] = user["id"]

            flash(f"Welcome back, {user['name']}!", "success")

            return redirect(url_for("admin") if user["role"]=="admin" else url_for("dashboard"))

        flash("Email or password is incorrect.", "danger")

    return render_template("auth.html", mode="login")



@app.route("/logout")

def logout():

    session.clear()

    flash("You have been logged out.", "info")

    return redirect(url_for("index"))



@app.route("/dashboard")

@login_required

def dashboard():

    user = current_user()

    with db() as con:

        items = con.execute("SELECT * FROM wardrobe WHERE user_id=? ORDER BY created_at DESC", (user["id"],)).fetchall()

        profile = con.execute("SELECT * FROM profiles WHERE user_id=?", (user["id"],)).fetchone()

        ratings = con.execute("SELECT * FROM ratings WHERE user_id=? ORDER BY id DESC LIMIT 4", (user["id"],)).fetchall()

        saved = con.execute("SELECT COUNT(*) n FROM saved_outfits WHERE user_id=?", (user["id"],)).fetchone()["n"]

    return render_template("dashboard.html", items=items, profile=profile, ratings=ratings, saved=saved)



@app.route("/profile", methods=["GET","POST"])

@login_required

def profile():

    user=current_user()

    if request.method=="POST":

        values=(request.form.get("body_type",""),request.form.get("skin_tone",""),

                request.form.get("style_preference",""),request.form.get("favorite_colors",""),user["id"])

        with db() as con:

            con.execute("""INSERT INTO profiles(body_type,skin_tone,style_preference,favorite_colors,user_id)

            VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET body_type=excluded.body_type,

            skin_tone=excluded.skin_tone,style_preference=excluded.style_preference,

            favorite_colors=excluded.favorite_colors""", values)

        flash("Your style profile has been updated.", "success")

        return redirect(url_for("dashboard"))

    with db() as con:

        profile=con.execute("SELECT * FROM profiles WHERE user_id=?", (user["id"],)).fetchone()

    return render_template("profile.html", profile=profile)



@app.route("/wardrobe", methods=["GET","POST"])

@login_required

def wardrobe():

    user=current_user()

    if request.method=="POST":

        name=request.form.get("item_name","").strip()

        category=request.form.get("category","")

        color=request.form.get("color","").strip()

        occasion=request.form.get("occasion","Any")

        image_name=""

        file=request.files.get("image")

        if file and file.filename:

            ext=file.filename.rsplit(".",1)[-1].lower()

            if ext not in ALLOWED:

                flash("Use JPG, PNG or WEBP images only.", "danger")

                return redirect(url_for("wardrobe"))

            image_name=f"{uuid.uuid4().hex}.{ext}"

            file.save(UPLOAD_DIR/image_name)

        if name and category:

            with db() as con:

                con.execute("INSERT INTO wardrobe(user_id,item_name,category,color,occasion,image) VALUES(?,?,?,?,?,?)",

                            (user["id"],name,category,color,occasion,image_name))

            flash("Item added to your digital wardrobe.", "success")

        else: flash("Item name and category are required.", "danger")

        return redirect(url_for("wardrobe"))

    with db() as con:

        items=con.execute("SELECT * FROM wardrobe WHERE user_id=? ORDER BY category,item_name",(user["id"],)).fetchall()

    return render_template("wardrobe.html", items=items)



@app.post("/wardrobe/delete/<int:item_id>")

@login_required

def delete_item(item_id):

    with db() as con:

        item=con.execute("SELECT image FROM wardrobe WHERE id=? AND user_id=?",(item_id,session["user_id"])).fetchone()

        if item:

            con.execute("DELETE FROM wardrobe WHERE id=? AND user_id=?",(item_id,session["user_id"]))

            if item["image"]:

                try: (UPLOAD_DIR/item["image"]).unlink(missing_ok=True)

                except OSError: pass

    flash("Wardrobe item removed.", "info")

    return redirect(url_for("wardrobe"))



def build_recommendations(items, occasion, time_of_day, weather):

    # Transparent rule-based fallback: this works without paid AI credentials.

    groups={}

    for item in items: groups.setdefault(item["category"].lower(),[]).append(dict(item))

    tops=groups.get("tops",[]); bottoms=groups.get("bottoms",[])

    shoes=groups.get("footwear",[]); accessories=groups.get("accessories",[])

    outer=groups.get("outerwear",[])

    formal=occasion.lower() in ["wedding","office","interview","formal event","business meeting"]

    def choose(arr, preferred):

        return next((x for x in arr if any(p in (x.get("occasion","")+" "+x.get("color","")+" "+x.get("item_name","")).lower() for p in preferred)), arr[0] if arr else None)

    top=choose(tops, ["formal","white","shirt"] if formal else ["casual","black","t-shirt"])

    bottom=choose(bottoms, ["formal","black","trouser"] if formal else ["casual","denim","jean"])

    shoe=choose(shoes, ["formal","loafer","black"] if formal else ["sneaker","casual","white"])

    acc=choose(accessories, ["watch","belt"])

    layer=choose(outer, ["blazer","formal"]) if formal else None

    outfit=[x for x in [layer,top,bottom,shoe,acc] if x]

    missing=[]

    if not shoes: missing.append("Footwear")

    if not accessories: missing.append("Accessories (watch or belt)")

    if not top: missing.append("A suitable top")

    if not bottom: missing.append("A suitable bottom")

    score=65 + (10 if top else 0) + (10 if bottom else 0) + (10 if shoe else 0) + (5 if acc else 0)

    if weather.lower()=="rainy": score-=5

    if time_of_day=="Evening" and formal: score+=2

    score=min(98,max(40,score))

    reasons=[

        f"Selected for a {time_of_day.lower()} {occasion.lower()} setting.",

        "Prioritizes pieces already saved in your wardrobe.",

        "Balances occasion suitability and available footwear/accessories."

    ]

    return {"items":outfit,"missing":missing,"score":score,"reasons":reasons}



@app.route("/stylist", methods=["GET","POST"])

@login_required

def stylist():

    result=None

    if request.method=="POST":

        occasion=request.form.get("occasion","Casual outing")

        time_of_day=request.form.get("time_of_day","Daytime")

        weather=request.form.get("weather","Clear")

        with db() as con:

            items=con.execute("SELECT * FROM wardrobe WHERE user_id=?",(session["user_id"],)).fetchall()

        result=build_recommendations(items,occasion,time_of_day,weather)

        result.update({"occasion":occasion,"time_of_day":time_of_day,"weather":weather})

        with db() as con:

            con.execute("INSERT INTO saved_outfits(user_id,occasion,outfit_json) VALUES(?,?,?)",

                        (session["user_id"],occasion,json.dumps(result)))

    return render_template("stylist.html", result=result)



def analyze_outfit_image(image_file):

    """Send the uploaded outfit photograph to Gemini Vision and return feedback."""

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise ValueError(
            "GEMINI_API_KEY is missing. Create a .env file beside app.py and add your key."
        )

    image_bytes = image_file.read()
    if not image_bytes:
        raise ValueError("The selected image is empty. Please choose another photo.")
    if len(image_bytes) > app.config["MAX_CONTENT_LENGTH"]:
        raise ValueError("Image is too large. Maximum size is 5 MB.")

    extension = image_file.filename.rsplit(".", 1)[-1].lower()
    mime_types = {
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp",
    }
    mime_type = mime_types.get(extension)
    if extension not in ALLOWED or not mime_type:
        raise ValueError("Please upload a JPG, JPEG, PNG or WEBP image.")

    encoded_image = base64.b64encode(image_bytes).decode("utf-8")
    model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    prompt = """
You are STYLEMATE, a professional and constructive fashion stylist.
Analyse only the outfit and clothing that are actually visible in this uploaded photograph.
Evaluate colour coordination, fit and proportions, styling, visible footwear/accessories,
and suitability for common occasions. Do not judge attractiveness or infer personal traits.
Do not invent items that are not visible. If the photo is unclear or does not show enough
of the outfit, say so and make the score appropriately cautious.
Return ONLY valid JSON in exactly this structure:
{
  "score": 8,
  "title": "Smart casual outfit",
  "summary": "A short overall assessment.",
  "strengths": ["First strength", "Second strength"],
  "improvements": ["First improvement", "Second improvement"],
  "suggestion": "One practical styling suggestion."
}
The score must be an integer from 1 to 10.
"""

    try:
        response = requests.post(
            url,
            params={"key": api_key},
            json={
                "contents": [{
                    "parts": [
                        {"text": prompt},
                        {"inline_data": {"mime_type": mime_type, "data": encoded_image}}
                    ]
                }],
                "generationConfig": {
                    "temperature": 0.3,
                    "responseMimeType": "application/json"
                }
            },
            timeout=60
        )
    except requests.exceptions.Timeout as exc:
        raise RuntimeError("Gemini did not respond within 60 seconds. Please try again.") from exc
    except requests.exceptions.ConnectionError as exc:
        raise RuntimeError("Could not reach Google's Gemini service. Check your internet connection.") from exc
    except requests.exceptions.RequestException as exc:
        raise RuntimeError("A network error occurred while contacting Gemini.") from exc

    if not response.ok:
        try:
            error_data = response.json()
            message = error_data.get("error", {}).get("message", "No error details returned.")
        except ValueError:
            message = response.text[:500] or "No error details returned."
        raise RuntimeError(f"Gemini API returned HTTP {response.status_code}: {message}")

    try:
        payload = response.json()
        raw_text = payload["candidates"][0]["content"]["parts"][0]["text"]
        analysis = json.loads(raw_text)
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(
            "Gemini responded, but its answer could not be read. Check model availability and try again."
        ) from exc

    try:
        score = int(analysis.get("score", 0))
    except (TypeError, ValueError) as exc:
        raise RuntimeError("Gemini returned an invalid outfit score. Please try again.") from exc

    if not 1 <= score <= 10:
        raise RuntimeError("Gemini returned a score outside the expected 1–10 range.")

    analysis["score"] = score
    analysis.setdefault("title", "Your outfit analysis")
    analysis.setdefault("summary", "Your outfit has been analysed.")
    analysis.setdefault("strengths", [])
    analysis.setdefault("improvements", [])
    analysis.setdefault("suggestion", "Try one small styling adjustment and compare the result.")
    return analysis


@app.route("/rate", methods=["GET", "POST"])
@login_required
def rate():

    analysis = None
    uploaded_image = None

    if request.method == "POST":
        image = request.files.get("outfit_image")

        if not image or not image.filename:
            flash("Please upload a complete outfit photograph.", "danger")
            return redirect(url_for("rate"))

        extension = image.filename.rsplit(".", 1)[-1].lower()
        if extension not in ALLOWED:
            flash("Please upload a JPG, JPEG, PNG or WEBP image.", "danger")
            return redirect(url_for("rate"))

        try:
            analysis = analyze_outfit_image(image)

            # Save the photo only after Gemini successfully analyses it.
            image.seek(0)
            image_name = f"rating_{uuid.uuid4().hex}.{extension}"
            image.save(UPLOAD_DIR / image_name)
            uploaded_image = image_name

            # The existing ratings table and dashboard use a 0–100 score.
            database_score = analysis["score"] * 10
            feedback = json.dumps(analysis, ensure_ascii=False)
            with db() as con:
                con.execute(
                    "INSERT INTO ratings(user_id,outfit,score,feedback) VALUES(?,?,?,?)",
                    (session["user_id"], analysis.get("title", "Uploaded outfit"), database_score, feedback)
                )

            flash("Your outfit photo has been analysed and saved to your style history.", "success")

        except (ValueError, RuntimeError) as exc:
            flash(str(exc), "danger")
        except Exception:
            app.logger.exception("Unexpected error while rating outfit")
            flash("Something unexpected went wrong. Check the VS Code terminal for details.", "danger")

    return render_template("rate.html", analysis=analysis, uploaded_image=uploaded_image)


@app.route("/assistant", methods=["GET","POST"])

@login_required

def assistant():

    return render_template("assistant.html")



@app.post("/api/assistant")

@login_required

def assistant_api():

    data=request.get_json(silent=True) or {}

    question=(data.get("message") or "").strip()

    if not question: return jsonify({"reply":"Ask me a fashion question to get started."}),400

    user=current_user()

    with db() as con:

        profile=con.execute("SELECT * FROM profiles WHERE user_id=?",(user["id"],)).fetchone()

        items=con.execute("SELECT item_name,category,color FROM wardrobe WHERE user_id=?",(user["id"],)).fetchall()

    api_key=os.getenv("GEMINI_API_KEY")

    if api_key:

        prompt=f"""You are STYLEMATE, a practical and respectful fashion stylist.

User profile: {dict(profile) if profile else {}}

Wardrobe: {[dict(x) for x in items]}

Question: {question}

Give concise, specific advice. Prefer items already in the wardrobe. Never claim to see an image unless one was provided."""

        model=os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

        url=f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"

        try:

            response=requests.post(url,json={"contents":[{"parts":[{"text":prompt}]}]},timeout=25)

            response.raise_for_status()

            reply=response.json()["candidates"][0]["content"]["parts"][0]["text"]

            return jsonify({"reply":reply,"source":"Gemini API"})

        except Exception:

            pass

    reply=("I can help plan that look. Start with one main piece, keep the colour palette to two or three "

           "coordinated colours, and match footwear to the formality of the occasion. "

           "Add your wardrobe items and occasion in the Stylist page for a recommendation based on your saved clothes. "

           "For live AI answers, add a Gemini API key in your .env file.")

    return jsonify({"reply":reply,"source":"built-in styling guidance"})



@app.route("/admin")

@login_required

@admin_required

def admin():

    with db() as con:

        stats={

            "users":con.execute("SELECT COUNT(*) n FROM users WHERE role='user'").fetchone()["n"],

            "items":con.execute("SELECT COUNT(*) n FROM wardrobe").fetchone()["n"],

            "ratings":con.execute("SELECT COUNT(*) n FROM ratings").fetchone()["n"],

            "outfits":con.execute("SELECT COUNT(*) n FROM saved_outfits").fetchone()["n"]

        }

        users=con.execute("""SELECT u.id,u.name,u.email,u.created_at,

            (SELECT COUNT(*) FROM wardrobe w WHERE w.user_id=u.id) item_count

            FROM users u WHERE u.role='user' ORDER BY u.created_at DESC LIMIT 20""").fetchall()

    return render_template("admin.html", stats=stats, users=users)



@app.errorhandler(413)

def too_large(_):

    flash("Image is too large. Maximum upload size is 5 MB.", "danger")

    return redirect(request.referrer or url_for("wardrobe"))



if __name__=="__main__":

    init_db()

    app.run(debug=True)
