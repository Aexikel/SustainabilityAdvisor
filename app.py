import logging

import pandas as pd
import streamlit as st
from google import genai
from google.genai.errors import APIError
from supabase import create_client
from ultralytics import YOLO

from detector import detect, open_image, summarise

MAX_IMAGES = 5
DEFAULT_GEMINI_MODEL = "gemini-flash-latest"

log = logging.getLogger("ecosort")

st.set_page_config(page_title="EcoSort Advisor", page_icon="♻️", layout="wide")


def secret(name):
    """Sign-in and AI suggestions are optional, so a missing secret is not an error."""
    try:
        return st.secrets.get(name)
    except FileNotFoundError:
        return None


@st.cache_resource(show_spinner="Loading the detection model…")
def load_model():
    return YOLO("best.pt")


def database():
    """One client per visitor: it holds their login, so it must not be shared or recreated."""
    url, key = secret("SUPABASE_URL"), secret("SUPABASE_KEY")
    if not (url and key):
        return None
    if "database" not in st.session_state:
        st.session_state.database = create_client(url, key)
    return st.session_state.database


def load_history():
    user = st.session_state.user
    try:
        st.session_state.history = (
            database()
            .table("user_history")
            .select("rri_score, created_at")
            .eq("user_id", user.id)
            .order("created_at")
            .execute()
            .data
        )
    except Exception:
        log.exception("Loading history failed")
        st.session_state.history = None


def save_scan(points):
    user = st.session_state.user
    try:
        database().table("user_history").insert({"user_id": user.id, "rri_score": points}).execute()
    except Exception:
        log.exception("Saving a scan failed")
        st.warning("This scan could not be saved to your history.")
        return
    load_history()


def account_sidebar():
    if st.session_state.user:
        st.write(f"Signed in as **{st.session_state.user.email}**")
        if st.button("Sign out", width="stretch"):
            try:
                database().auth.sign_out()
            finally:
                st.session_state.clear()
            st.rerun()
        return

    st.write("Sign in to keep a history of your scans. You can scan without an account.")
    action = st.segmented_control(
        "Account", ["Sign in", "Create account"], default="Sign in", required=True, label_visibility="collapsed"
    )
    with st.form("account"):
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button(action, width="stretch")
    if not submitted:
        return
    credentials = {"email": email, "password": password}
    try:
        if action == "Create account":
            database().auth.sign_up(credentials)
            st.success("Check your email to confirm your account, then sign in.")
            return
        st.session_state.user = database().auth.sign_in_with_password(credentials).user
    except Exception as error:
        st.error(f"That did not work: {error}")
        return
    load_history()
    st.rerun()


def analyse(files):
    model = load_model()
    photos, names = [], []
    for file in files:
        try:
            image = open_image(file)
        except OSError:
            st.warning(f"{file.name} could not be read as an image, so it was skipped.")
            continue
        annotated, found = detect(model, image)
        photos.append(annotated)
        names += found
    st.session_state.answer = None
    st.session_state.scan = {"photos": photos, "items": summarise(names)} if photos else None
    points = sum(item["points"] for item in summarise(names))
    if st.session_state.user and points:
        save_scan(points)


def show_items(items):
    if not items:
        st.info("No waste items were recognised. Try a closer, well-lit photo.")
        return
    st.metric("Points for this scan", sum(item["points"] for item in items))
    for item in items:
        with st.container(border=True):
            count = f" × {item['count']}" if item["count"] > 1 else ""
            st.markdown(f"**{item['name']}{count}**")
            st.caption(f"{item['category']} · {item['points']} points")
            if item["category"].startswith("Hazardous"):
                st.error(item["advice"])
            else:
                st.write(item["advice"])


def ask_gemini(items, question):
    found = ", ".join(item["name"] for item in items)
    client = genai.Client(api_key=secret("GEMINI_API_KEY"))
    return client.models.generate_content(
        model=secret("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL,
        contents=f"Waste items found in a photo: {found}. "
        f"Suggest practical ways to avoid or reuse them. Question: {question}",
    ).text


def show_suggestions(items):
    if not items or not secret("GEMINI_API_KEY"):
        return
    st.subheader("Ask for alternatives")
    with st.form("question", enter_to_submit=False):
        question = st.text_area("Question", placeholder="How can I avoid this waste?", max_chars=300, height=80)
        asked = st.form_submit_button("Ask")
    if asked and question.strip():
        with st.spinner("Asking Gemini…"):
            try:
                st.session_state.answer = ask_gemini(items, question)
            except Exception as error:
                log.exception("Gemini request failed")
                st.session_state.answer = None
                # 4xx means the key, model or quota is wrong, so trying again will not help.
                reason = f" (error {error.code})" if isinstance(error, APIError) else ""
                st.error(f"Gemini did not answer{reason}.")
    if st.session_state.answer:
        st.markdown(st.session_state.answer)
        st.caption("Written by AI. Check your local recycling rules.")


def show_history():
    if not st.session_state.user:
        return
    st.subheader("Your history")
    if st.session_state.history is None:
        st.warning("Your history could not be loaded. Try signing in again.")
        return
    history = pd.DataFrame(st.session_state.history)
    if history.empty:
        st.info("Scans that earn points appear here.")
        return
    total, scans = st.columns(2)
    total.metric("Total points", int(history["rri_score"].sum()))
    scans.metric("Saved scans", len(history))
    history["created_at"] = pd.to_datetime(history["created_at"], format="ISO8601")
    st.line_chart(history, x="created_at", y="rri_score", x_label="Date", y_label="Points")


for key, value in {"user": None, "history": [], "scan": None, "answer": None}.items():
    st.session_state.setdefault(key, value)

if database():
    with st.sidebar:
        st.header("Your account")
        account_sidebar()

st.title("EcoSort Advisor")
st.write("Take a photo of your waste to find out what each item is and how to dispose of it.")

scanner, results = st.columns(2, gap="large")

with scanner:
    source = st.segmented_control(
        "Photo source", ["Upload", "Camera"], default="Upload", required=True, label_visibility="collapsed"
    )
    if source == "Camera":
        photo = st.camera_input("Take a photo")
        files = [photo] if photo else []
    else:
        files = st.file_uploader(
            f"Up to {MAX_IMAGES} photos", type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True
        )
        if len(files) > MAX_IMAGES:
            st.warning(f"Only the first {MAX_IMAGES} photos will be scanned.")
            files = files[:MAX_IMAGES]
    if st.button("Scan", type="primary", width="stretch", disabled=not files):
        with st.spinner("Looking for waste items…"):
            analyse(files)
    if st.session_state.scan:
        for photo in st.session_state.scan["photos"]:
            st.image(photo, width="stretch")

with results:
    if st.session_state.scan:
        st.subheader("What to do with it")
        show_items(st.session_state.scan["items"])
        show_suggestions(st.session_state.scan["items"])
    else:
        st.subheader("How it works")
        st.markdown(
            "1. Add a photo of one or more waste items.\n"
            "2. A YOLOv8 model looks for 18 kinds of litter, such as cans, bottles and cartons.\n"
            "3. You get disposal advice and recovery points for each item."
        )
        st.caption(
            "The model misses items and makes mistakes, and recycling rules differ by area. "
            "Points are set by hand for each item type; they are not a measurement."
        )
    show_history()
