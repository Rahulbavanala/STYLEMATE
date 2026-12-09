
# STYLEMATE — Full Stack Flask Project

## Included modules
- Landing page, registration and login
- User profile and dashboard
- Digital wardrobe with image uploads and deletion
- Rule-based outfit recommendations using saved wardrobe items
- Full-photo outfit rating through Gemini Vision
- Fashion assistant endpoint with Gemini and a built-in fallback
- Admin dashboard

## Setup (Windows PowerShell)
1. Open this folder in VS Code.
2. Create and activate a virtual environment if needed:
   `python -m venv venv`
   `.\venv\Scripts\Activate.ps1`
3. Install dependencies:
   `python -m pip install -r requirements.txt`
4. Copy `.env.example` to `.env`.
5. Add your own Gemini API key to `.env`. Never share or commit this file.
6. Run:
   `python app.py`
7. Open `http://127.0.0.1:5000`.

The app creates `stylemate.db` on first run. The Gemini model setting is configurable through `GEMINI_MODEL`. If Google changes model availability for your API project, set this to a model currently enabled for your key.

## Important feature note
The current Stylist page builds outfit combinations from the user's saved wardrobe records. It does not yet render a photorealistic virtual try-on image. The Rate Outfit page analyses a complete uploaded outfit photograph and returns a score and feedback.
