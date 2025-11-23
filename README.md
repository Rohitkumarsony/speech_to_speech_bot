# Speech-to-Speech Bot 🎤🤖🔊

A high-performance, real-time speech-to-speech conversational AI bot with ultra-low latency (~1.5 seconds). This system allows users to ask questions verbally and receive spoken responses, powered by document-based knowledge retrieval from a vector database.

## 🌟 Features

- **Real-time Speech Recognition** - Powered by Deepgram for accurate speech-to-text conversion
- **Document-Based Knowledge Retrieval** - Uses ChromaDB vector database for intelligent document search
- **Fast AI Responses** - Leverages Groq's Meta Llama model for rapid text generation
- **Natural Voice Synthesis** - ElevenLabs API for high-quality text-to-speech conversion
- **Ultra-Low Latency** - ~1.5 second end-to-end response time
- **Web Interface** - Simple HTML interface for easy interaction

## 📁 Project Structure

```
speech_to_speech_bot/
├── src/
│   ├── app/
│   │   ├── prompts.py          # System prompts and prompt templates
│   │   └── __pycache__/
│   ├── chroma_db/              # Vector database storage
│   ├── main.py                 # Main application logic
│   └── __pycache__/
├── index.html                  # Web interface
├── requirements.txt            # Python dependencies
├── .env                        # Environment configuration
└── README.md                   # This file
```

## 🚀 Quick Start

### Prerequisites

- Python 3.8+
- API Keys for:
  - Deepgram (Speech-to-Text)
  - Groq (LLM)
  - ElevenLabs (Text-to-Speech)

### Installation

1. **Clone the repository**
```bash
git clone https://github.com/Rohitkumarsony/speech_to_speech_bot.git
cd speech_to_speech_bot
```

2. **Install dependencies**
```bash
pip install -r requirements.txt
```

3. **Configure environment variables**

Edit the `.env` file with your API keys:
```env
DEEPGRAM_API_KEY=your_deepgram_api_key
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL_NAME=meta-llama/llama-4-scout-17b-16e-instruct
ELEVENLAB_API_KEY=your_elevenlabs_api_key
ELEVENLAB_VOICE_ID=21m00Tcm4TlvDq8ikWAM
```

4. **Run the application**
```bash
cd src
uvicorn main:app --reload
```

5. **Open the web interface**
```bash
# Open index.html in your browser
```

## 🔧 How It Works

### System Architecture

```
User Speech → Deepgram STT → Text Query → Vector DB Search → 
Context Retrieval → Groq LLM → Response Text → ElevenLabs TTS → Audio Response
```

### Workflow

1. **Speech Input**: User speaks into the microphone
2. **Transcription**: Deepgram converts speech to text in real-time
3. **Vector Search**: Query is embedded and searched in ChromaDB for relevant documents
4. **Context Retrieval**: Top relevant document chunks are retrieved
5. **AI Generation**: Groq's Llama model generates a response based on context
6. **Voice Synthesis**: ElevenLabs converts the text response to natural speech
7. **Audio Playback**: Generated audio is played back to the user

### Key Components

- **Deepgram API**: Provides real-time speech recognition with high accuracy
- **ChromaDB**: Vector database storing document embeddings for semantic search
- **Groq API**: Ultra-fast LLM inference for generating responses
- **ElevenLabs API**: Professional-quality text-to-speech synthesis
- **Prompts Module**: Custom system prompts for consistent bot behavior

## 📊 Performance

- **Latency**: ~1.5 seconds end-to-end
- **Speech Recognition**: Real-time transcription
- **Vector Search**: Sub-second document retrieval
- **LLM Inference**: <500ms response generation
- **Voice Synthesis**: High-quality, natural-sounding speech

## 🛠️ Configuration

### Model Selection

The system uses `meta-llama/llama-4-scout-17b-16e-instruct` for optimal speed and accuracy. You can change this in the `.env` file.

### Voice Customization

Change the `ELEVENLAB_VOICE_ID` in `.env` to use different voices from ElevenLabs:
- `21m00Tcm4TlvDq8ikWAM` - Rachel (default)
- Visit [ElevenLabs Voice Library](https://elevenlabs.io/voice-library) for more options

### Document Ingestion

Place your documents in the appropriate directory and run the ingestion script to populate the ChromaDB vector database with your knowledge base.

## 📝 Usage Tips

1. **Clear Speech**: Speak clearly and at a normal pace for best recognition
2. **Relevant Documents**: Ensure your vector database contains relevant documents
3. **Network Latency**: API response times depend on your internet connection
4. **Browser Compatibility**: Use modern browsers with microphone support

## 🔐 Security Notes

- Keep your `.env` file secure and never commit it to version control
- API keys should be rotated regularly
- Consider implementing rate limiting for production use

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## 📄 License

[Add your license here]

## 🐛 Troubleshooting

### Common Issues

**Microphone not working**
- Ensure browser has microphone permissions
- Check system microphone settings

**Slow responses**
- Verify API keys are correct
- Check internet connection speed
- Monitor API rate limits

**No audio output**
- Verify ElevenLabs API key and voice ID
- Check browser audio permissions
- Ensure speakers/headphones are connected



---

**Built with using Deepgram, Groq, ChromaDB, and ElevenLabs**