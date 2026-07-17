# config.py
import os

QWEN_API_KEY = os.environ["QWEN_API_KEY"]
QWEN_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
QWEN_MODEL = "qwen-max"           # or "qwen3-235b-a22b-instruct"
EMBED_MODEL = "text-embedding-v3"

ALCHEMY_API_KEY = os.environ["ALCHEMY_API_KEY"]
GOPLUS_API_KEY = os.environ.get("GOPLUS_API_KEY", "")