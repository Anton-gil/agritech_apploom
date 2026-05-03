# config.py — Configuration for FarmerFinance Agent

# Paste your ngrok URL from the Colab notebook here (no trailing slash)
COLAB_URL = "https://concave-epilepsy-undrafted.ngrok-free.dev"

# Single farmer for MVP
FARMER_ID = "farmer_001"

# Ollama model served by the Colab server
MODEL = "qwen2.5:7b"

# Keep last N user↔assistant exchanges in the conversation buffer
MAX_HISTORY = 5
