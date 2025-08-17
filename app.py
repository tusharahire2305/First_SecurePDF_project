from flask import Flask, render_template, request, send_file, redirect, flash, url_for
from werkzeug.utils import secure_filename
import io, hashlib, os
import PyPDF2
import fitz  # PyMuPDF
from sumy.parsers.plaintext import PlaintextParser
from sumy.nlp.tokenizers import Tokenizer
from sumy.summarizers.lsa import LsaSummarizer
import nltk
import spacy
from collections import Counter

app = Flask(__name__)
app.secret_key = "change-this-to-a-long-random-secret"

# ---------- Helpers ----------
def make_key(password: str, lat: float | None = None, lon: float | None = None) -> str:
    """
    Derive a deterministic key from password and (optionally) location.
    This is a demo. For real security, use proper KDFs + salt + HTTPS.
    """
    if lat is not None and lon is not None:
        raw = f"{password}|{lat:.6f},{lon:.6f}"
    else:
        raw = password
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def read_pdf_to_writer(filelike) -> PyPDF2.PdfWriter:
    reader = PyPDF2.PdfReader(filelike)
    writer = PyPDF2.PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    return writer

def extract_text_from_pdf(file_bytes: bytes) -> str:
    reader = PyPDF2.PdfReader(io.BytesIO(file_bytes))
    chunks = []
    for p in reader.pages:
        t = p.extract_text()
        if t:
            chunks.append(t)
    return "\n".join(chunks)

def summarize_text(text: str, n_sentences: int = 5) -> str:
    if not text.strip():
        return "No extractable text found in the PDF."
    parser = PlaintextParser.from_string(text, Tokenizer("english"))
    summarizer = LsaSummarizer()
    summary = summarizer(parser.document, n_sentences)
    return "\n".join(str(s) for s in summary)

nlp = spacy.load("en_core_web_sm")

def summarize_text_spacy(text, num_sentences=3):
    doc = nlp(text)
    sentences = list(doc.sents)

    words = [token.text.lower() for token in doc if token.is_alpha and not token.is_stop]
    word_freq = Counter(words)

    sentence_scores = {}
    for sent in sentences:
        for word in sent:
            if word.text.lower() in word_freq:
                sentence_scores[sent] = sentence_scores.get(sent, 0) + word_freq[word.text.lower()]

    ranked_sentences = sorted(sentence_scores, key=sentence_scores.get, reverse=True)
    summary = " ".join([str(s) for s in ranked_sentences[:num_sentences]])

    return summary




# ---------- Routes ----------
@app.route("/")
def home():
    return render_template("index.html")

@app.route("/encrypt", methods=["GET", "POST"])
def encrypt():
    if request.method == "POST":
        f = request.files.get("pdf_file")
        password = (request.form.get("password") or "").strip()
        use_loc = request.form.get("use_location") == "on"
        lat_raw, lon_raw = request.form.get("lat"), request.form.get("lon")

        if not f or f.filename == "":
            flash("Please upload a PDF file.", "error")
            return redirect(request.url)
        if not password:
            flash("Please enter a password.", "error")
            return redirect(request.url)

        filename = secure_filename(f.filename)
        # Build encryption key
        try:
            if use_loc and lat_raw and lon_raw:
                key = make_key(password, float(lat_raw), float(lon_raw))
            else:
                key = make_key(password)
        except ValueError:
            flash("Invalid GPS coordinates.", "error")
            return redirect(request.url)

        try:
            writer = read_pdf_to_writer(f)
            out = io.BytesIO()
            writer.encrypt(key)
            writer.write(out)
            out.seek(0)
            return send_file(out, as_attachment=True,
                             download_name=f"encrypted_{filename}",
                             mimetype="application/pdf")
        except Exception as e:
            flash(f"Encryption failed: {e}", "error")
            return redirect(request.url)

    return render_template("encrypt.html")

@app.route("/decrypt", methods=["GET", "POST"])
def decrypt():
    if request.method == "POST":
        f = request.files.get("pdf_file")
        password = (request.form.get("password") or "").strip()
        use_loc = request.form.get("use_location") == "on"
        lat_raw, lon_raw = request.form.get("lat"), request.form.get("lon")

        if not f or f.filename == "":
            flash("Please upload a PDF file.", "error")
            return redirect(request.url)
        if not password:
            flash("Please enter a password.", "error")
            return redirect(request.url)

        file_bytes = f.read()
        keys_to_try = []
        try:
            if use_loc and lat_raw and lon_raw:
                keys_to_try.append(make_key(password, float(lat_raw), float(lon_raw)))
                # Fallback without location if user checked by mistake earlier
                keys_to_try.append(make_key(password))
            else:
                keys_to_try.append(make_key(password))
        except ValueError:
            flash("Invalid GPS coordinates.", "error")
            return redirect(request.url)

        last_error = None
        try:
            for key in keys_to_try:
                bio = io.BytesIO(file_bytes)
                reader = PyPDF2.PdfReader(bio)
                if reader.is_encrypted:
                    ok = reader.decrypt(key)
                    if ok == 0:
                        continue  # try next key
                writer = PyPDF2.PdfWriter()
                for p in reader.pages:
                    writer.add_page(p)
                out = io.BytesIO()
                writer.write(out)
                out.seek(0)
                return send_file(out, as_attachment=True,
                                 download_name=f"decrypted_{secure_filename(f.filename)}",
                                 mimetype="application/pdf")
            flash("Decryption failed. Check password/location.", "error")
            return redirect(request.url)
        except Exception as e:
            last_error = e
            flash(f"Decryption error: {last_error}", "error")
            return redirect(request.url)

    return render_template("decrypt.html")

@app.route("/watermark", methods=["GET", "POST"])
def watermark():
    if request.method == "POST":
        f = request.files.get("pdf_file")
        text = (request.form.get("watermark_text") or "Confidential")
        opacity = float(request.form.get("opacity") or 0.15)
        size = int(request.form.get("size") or 48)
        angle = float(request.form.get("angle") or 30)

        if not f or f.filename == "":
            flash("Please upload a PDF file.", "error")
            return redirect(request.url)

        try:
            doc = fitz.open(stream=f.read(), filetype="pdf")
            for page in doc:
                rect = page.rect
                # Use a semi-transparent text watermark across the page
                page.insert_textbox(
                    rect, text,
                    fontsize=size,
                    rotate=angle,
                    align=1,  # center
                    color=(0, 0, 0),
                    overlay=True,
                    fill_opacity=opacity
                )
            out = io.BytesIO()
            doc.save(out)
            out.seek(0)
            return send_file(out, as_attachment=True,
                             download_name=f"watermarked_{secure_filename(f.filename)}",
                             mimetype="application/pdf")
        except Exception as e:
            flash(f"Watermark error: {e}", "error")
            return redirect(request.url)

    return render_template("watermark.html")

@app.route("/summarize", methods=["GET", "POST"])
def summarize():
    if request.method == "POST":
        f = request.files.get("pdf_file")
        n = int(request.form.get("sentences") or 5)
        if not f or f.filename == "":
            flash("Please upload a PDF file.", "error")
            return redirect(request.url)
        try:
            text = extract_text_from_pdf(f.read())
            summary = summarize_text_spacy(text, n)
            return render_template("summarize.html", summary=summary, last_sentences=n)
        except Exception as e:
            flash(f"Summarization error: {e}", "error")
            return redirect(request.url)
    # GET
    return render_template("summarize.html", summary=None, last_sentences=5)

if __name__ == "__main__":
    # For dev only; use a WSGI server for prod
    app.run(debug=True)
