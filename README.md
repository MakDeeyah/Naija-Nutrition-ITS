# Naija Nutrition Tutor (ITS prototype)

## Files
- `NaijaNutritionITS.owl` – the ontology (open it in Protégé; Reasoner → HermiT → Start reasoner)
- `its_engine.py` – reasoning and tutoring logic (Owlready2 + HermiT)
- `app.py` – the user interface (Streamlit)
- `test_its.py` – 19 automated tests

## How to run (Windows, macOS or Linux)
1. Install Python 3.10 or newer, and Java (HermiT needs Java; Protégé users usually already have it).
2. In this folder, run: `pip install -r requirements.txt`
3. Start the app: `streamlit run app.py` (it opens in your browser)
4. Run the tests: `python -m pytest -v`

If Java is not found, the app still works by using a Python version of the same rules, and the sidebar shows "Python fallback".

## Optional AI explanation
To turn on the "Explain it to me simply (AI)" button:
`pip install openai`, then set the environment variable `OPENAI_API_KEY` to your key.
Windows: `set OPENAI_API_KEY=sk-...`   macOS/Linux: `export OPENAI_API_KEY=sk-...`
Without a key, the button shows the ontology's own explanation.

This app is for learning only. It is not medical or diet advice.
