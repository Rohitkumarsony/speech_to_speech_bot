import asyncio
import json
import time
import websockets
import aiohttp
import logging
from fastapi import FastAPI, WebSocket, UploadFile, HTTPException, File
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.websockets import WebSocketDisconnect, WebSocketState
from fastapi.middleware.cors import CORSMiddleware
import re
import chromadb
from sentence_transformers import SentenceTransformer
from typing import List
import uuid
import io
import PyPDF2
import nltk
import os
from dotenv import load_dotenv
from app.prompts import system_prompt

nltk.download('punkt')
from nltk.tokenize import sent_tokenize

load_dotenv()
app = FastAPI(title="Document Embedding and Query API")

DEEPGRAM_API_KEY = os.getenv('DEEPGRAM_API_KEYs')
GROQ_API_KEY = os.getenv('GROQ_API_KEYs')
GROQ_MODEL = os.getenv('GROQ_MODEL_NAME')
ELEVENLABS_API_KEY = os.getenv('ELEVENLAB_API_KEY')
ELEVENLABS_VOICE_ID = os.getenv('ELEVENLAB_VOICE_ID')

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Audio settings
SAMPLE_RATE = 16000
CHANNELS = 1
CHUNK_DURATION = 0.05
SILENCE_TIMEOUT = 1.05

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

# Initialize ChromaDB client and embedding model
chroma_client = chromadb.PersistentClient(path="./chroma_db")
embedding_model = SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')
collection = chroma_client.get_or_create_collection(name="document_embeddings")

# HTTP session for async requests
http_session = None

# Global variables
transcript_dict = {}
last_transcript_time = 0
is_processing = False
tts_playing = False
deepgram_ws = None
last_response = ""
last_response_time = 0
receive_task = None
active_websockets = set()

async def connect_deepgram():
    global deepgram_ws
    uri = (
        "wss://api.deepgram.com/v1/listen"
        "?encoding=linear16"
        "&sample_rate=16000"
        "&channels=1"
        "&model=nova-3"
        "&vad_events=true"
        "&interim_results=true"
        "&punctuate=true"
        "&endpointing=300"
        "&language=en-US"
    )
    if deepgram_ws and deepgram_ws.open:
        await deepgram_ws.close()
    if not DEEPGRAM_API_KEY:
        raise ValueError("DEEPGRAM_API_KEY is not set in .env file")
    headers = [("Authorization", f"Token {DEEPGRAM_API_KEY}")]
    try:
        deepgram_ws = await websockets.connect(uri, extra_headers=headers, ping_interval=5, ping_timeout=20)
        logger.info("Connected to Deepgram WebSocket")
    except Exception as e:
        logger.error(f"Failed to connect to Deepgram: {e}")
        raise

async def keep_connection_alive():
    global deepgram_ws
    while True:
        if deepgram_ws and deepgram_ws.open:
            await deepgram_ws.send(json.dumps({"type": "KeepAlive"}))
        await asyncio.sleep(5)

async def receive_transcripts():
    global last_transcript_time, deepgram_ws, transcript_dict
    while True:
        if deepgram_ws and deepgram_ws.open and not tts_playing:
            try:
                msg = await deepgram_ws.recv()
                data = json.loads(msg)
                current_time = time.time()
                if "channel" in data and "alternatives" in data["channel"]:
                    alternatives = data["channel"]["alternatives"]
                    if alternatives and isinstance(alternatives, list) and len(alternatives) > 0:
                        transcript = alternatives[0].get("transcript", "").strip()
                        if transcript:
                            transcript_dict[current_time] = transcript
                            last_transcript_time = current_time
                            for ws in list(active_websockets):
                                if ws.client_state == WebSocketState.CONNECTED:
                                    await ws.send_json({"type": "transcript", "text": transcript})
            except Exception as e:
                logger.error(f"Error receiving transcript: {e}")
                await asyncio.sleep(0.1)
        else:
            await asyncio.sleep(0.1)

def clean_transcript(transcript):
    clean_text = re.sub(r'\s+', ' ', transcript)
    words = clean_text.split()
    final_words = []
    i = 0
    while i < len(words):
        final_words.append(words[i])
        for pattern_length in range(3, 6):
            if i + pattern_length < len(words):
                pattern = words[i:i+pattern_length]
                if i + pattern_length*2 <= len(words) and words[i+pattern_length:i+pattern_length*2] == pattern:
                    i += pattern_length
                    break
        i += 1
    return ' '.join(final_words)

def chunk_text_semantic(text: str, max_chunk_size: int = 500, overlap: int = 50) -> List[str]:
    sentences = sent_tokenize(text)
    chunks = []
    current_chunk = ""
    for sentence in sentences:
        if len(current_chunk) + len(sentence) + 1 <= max_chunk_size:
            current_chunk += " " + sentence if current_chunk else sentence
        else:
            chunks.append(current_chunk.strip())
            overlap_sentences = []
            while chunks and len(" ".join(overlap_sentences)) < overlap:
                overlap_sentences.insert(0, sentences[sentences.index(sentence)-1])
            current_chunk = " ".join(overlap_sentences) + " " + sentence if overlap_sentences else sentence
    if current_chunk:
        chunks.append(current_chunk.strip())
    return chunks

def extract_text_from_pdf(file_bytes: bytes) -> str:
    pdf_reader = PyPDF2.PdfReader(io.BytesIO(file_bytes))
    text = ""
    for page in pdf_reader.pages:
        page_text = page.extract_text()
        if page_text:
            text += page_text + "\n"
    return text

def extract_text_from_txt(file_bytes: bytes) -> str:
    return file_bytes.decode("utf-8")

@app.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    if file.content_type not in ["application/pdf", "text/plain"]:
        raise HTTPException(status_code=400, detail="Only PDF or TXT files are supported")

    content = await file.read()
    
    if file.content_type == "application/pdf":
        text = extract_text_from_pdf(content)
    else:
        text = extract_text_from_txt(content)

    chunks = chunk_text_semantic(text, max_chunk_size=500, overlap=50)
    if not chunks:
        raise HTTPException(status_code=400, detail="No text extracted to embed")

    chunk_ids = [str(uuid.uuid4()) for _ in chunks]
    embeddings = embedding_model.encode(chunks, show_progress_bar=True).tolist()

    collection.add(
        documents=chunks,
        embeddings=embeddings,
        ids=chunk_ids
    )

    return JSONResponse(content={"message": f"Processed and stored {len(chunks)} chunks from {file.filename}"})

async def query_llm(transcript: str, context: str):
    global http_session
    
    if not transcript:
        return "I couldn't understand your query. Please try again."
    
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {GROQ_API_KEY}"
    }

    data = {
        "model": GROQ_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Question: {transcript}\nContext: {context}"}
        ]
    }
    async with http_session.post(url, headers=headers, json=data) as resp:
        result = await resp.json()
        answer = result["choices"][0]["message"]["content"]
        answer = re.sub(r'[\*\#\\_\~\>\-\+]', '', answer).strip()
        return answer

async def query_document(transcript):
    question = transcript
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    question_embedding = embedding_model.encode([question], show_progress_bar=False).tolist()[0]
    results = collection.query(
        query_embeddings=[question_embedding],
        n_results=5,
        include=["documents", "distances"]
    )

    documents = results.get("documents", [[]])[0]
    distances = results.get("distances", [[]])[0]

    if not documents:
        return {"answer": "I couldn't find relevant information in the documents."}

    threshold = 0.75
    filtered_docs = [doc for doc, dist in zip(documents, distances) if dist < threshold]
    context_docs = filtered_docs if filtered_docs else documents
    context = " ".join(context_docs)

    answer = await query_llm(question, context)
    plain_text_answer = re.sub(r'\s+', ' ', answer.replace('\n', ' ').replace('\r', ' ').strip())
    return plain_text_answer

async def text_to_speech(text, active_websockets):
    global tts_playing, last_response, last_response_time
    
    if not text.strip():
        return
    
    tts_playing = True
    try:
        async with websockets.connect(
            f"wss://api.elevenlabs.io/v1/text-to-speech/{ELEVENLABS_VOICE_ID}/stream-input?output_format=pcm_24000",
            extra_headers=[("xi-api-key", ELEVENLABS_API_KEY)],
            ping_interval=None
        ) as eleven_ws:
            await eleven_ws.send(json.dumps({
                "text": text,
                "voice_settings": {
                    "stability": 0.2,
                    "similarity_boost": 0.75,
                    "speed": 1.0,
                    "style": 0.0
                },
                "optimize_streaming_latency": 4,
                "try_trigger_generation": True,
                "xi_api_client": "python_streaming_client"
            }))
            await eleven_ws.send(json.dumps({"text": ""}))

            while True:
                message = await eleven_ws.recv()
                payload = json.loads(message)
                if "audio" in payload and payload["audio"]:
                    for ws in list(active_websockets):
                        if ws.client_state == WebSocketState.CONNECTED:
                            await ws.send_json({"type": "audio", "audio": payload["audio"]})
                if payload.get("isFinal"):
                    break
        last_response = text
        last_response_time = time.time()
    except Exception as e:
        logger.error(f"Error in text_to_speech: {e}")
    finally:
        tts_playing = False

def is_likely_echo(transcript):
    global last_response, last_response_time
    if not last_response:
        return False
    
    current_time = time.time()
    if last_response_time and (current_time - last_response_time) < 3:
        return True
    
    transcript = transcript.lower()
    last_resp = last_response.lower()
    words_in_last_response = set(last_resp.split())
    words_in_transcript = set(transcript.split())
    if len(words_in_last_response) == 0:
        return False
    common_words = words_in_last_response.intersection(words_in_transcript)
    similarity = len(common_words) / len(words_in_last_response)
    return similarity > 0.3

async def monitor_and_process():
    global last_transcript_time, is_processing, transcript_dict
    while True:
        if tts_playing or is_processing or not active_websockets:
            await asyncio.sleep(0.1)
            continue
        current_time = time.time()
        if (last_transcript_time and 
            (current_time - last_transcript_time > SILENCE_TIMEOUT) and 
            transcript_dict and not is_processing):
            current_transcripts = transcript_dict.copy()
            combined_transcript = " ".join(current_transcripts.values())
            if is_likely_echo(combined_transcript):
                transcript_dict.clear()
                last_transcript_time = 0
                await asyncio.sleep(0.1)
                continue
            if len(combined_transcript.split()) > 1:
                is_processing = True
                clean_transcript_text = clean_transcript(combined_transcript)
                transcript_dict.clear()
                last_transcript_time = 0
                answer = await query_document(clean_transcript_text)
                for ws in list(active_websockets):
                    if ws.client_state == WebSocketState.CONNECTED:
                        await ws.send_json({"type": "response", "text": answer})
                await text_to_speech(answer, active_websockets)
                is_processing = False
            else:
                transcript_dict.clear()
                last_transcript_time = 0
        await asyncio.sleep(0.1)

@app.on_event("startup")
async def startup_event():
    global http_session, receive_task
    http_session = aiohttp.ClientSession()
    max_retries = 3
    retry_delay = 5
    for attempt in range(max_retries):
        try:
            await connect_deepgram()
            receive_task = asyncio.create_task(receive_transcripts())
            asyncio.create_task(monitor_and_process())
            asyncio.create_task(keep_connection_alive())
            logger.info("Application startup successful")
            return
        except Exception as e:
            logger.error(f"Startup attempt {attempt + 1} failed: {e}")
            if attempt < max_retries - 1:
                logger.info(f"Retrying in {retry_delay} seconds...")
                await asyncio.sleep(retry_delay)
    logger.error("Failed to start application after all retries")
    if http_session and not http_session.closed:
        await http_session.close()
    raise Exception("Application startup failed")

@app.on_event("shutdown")
async def shutdown_event():
    global http_session, deepgram_ws, receive_task
    logger.info("Shutting down application...")
    
    if receive_task:
        receive_task.cancel()
        try:
            await receive_task
        except asyncio.CancelledError:
            pass
    
    for ws in list(active_websockets):
        try:
            if ws.client_state == WebSocketState.CONNECTED:
                await ws.close()
        except Exception as e:
            logger.error(f"Error closing WebSocket: {e}")
        active_websockets.discard(ws)
    
    if deepgram_ws and deepgram_ws.open:
        try:
            await deepgram_ws.close()
        except Exception as e:
            logger.error(f"Error closing Deepgram WebSocket: {e}")
    
    if http_session and not http_session.closed:
        try:
            await http_session.close()
        except Exception as e:
            logger.error(f"Error closing HTTP session: {e}")
    
    logger.info("Application shutdown complete")

@app.get("/")
async def serve_frontend():
    with open("index.html", "r") as f:
        return HTMLResponse(content=f.read())

@app.websocket("/ws/audio")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    if len(active_websockets) > 1:
        await websocket.close(code=1000, reason="Only one WebSocket connection allowed.")
        return
    active_websockets.add(websocket)
    logger.info(f"Active WebSocket connections: {len(active_websockets)}")
    try:
        if not deepgram_ws or not deepgram_ws.open:
            await connect_deepgram()
        while True:
            data = await websocket.receive_bytes()
            if deepgram_ws and deepgram_ws.open and not tts_playing:
                await deepgram_ws.send(data)
    except WebSocketDisconnect:
        logger.info("Client WebSocket disconnected")
    except Exception as e:
        logger.error(f"Error in WebSocket endpoint: {e}")
    finally:
        active_websockets.discard(websocket)
        logger.info(f"Active WebSocket connections: {len(active_websockets)}")
        if websocket.client_state == WebSocketState.CONNECTED:
            await websocket.close()