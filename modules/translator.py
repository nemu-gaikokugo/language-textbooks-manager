
from pathlib import Path
from functools import lru_cache

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer


# --------------------------------------------------
# Model configuration
# --------------------------------------------------

# ここは現在設定しているモデルのパスを維持してください
MODEL_PATH = (
    Path(__file__).resolve().parent.parent.parent
    / "plamo3-0.8b"
    / "plamo-3-translate-2b"
)


# --------------------------------------------------
# Model loading
# --------------------------------------------------

@lru_cache(maxsize=1)
def load_model():
    """Load PLaMo model and tokenizer."""

    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Model not found: {MODEL_PATH}"
        )

    print("Loading PLaMo model...")

    tokenizer = AutoTokenizer.from_pretrained(
        str(MODEL_PATH),
        trust_remote_code=True
    )

    model = AutoModelForCausalLM.from_pretrained(
        str(MODEL_PATH),
        trust_remote_code=True,
        torch_dtype=torch.bfloat16,
        device_map="auto"
    )

    print("Model loaded successfully.")

    return tokenizer, model


# --------------------------------------------------
# Translation
# --------------------------------------------------

def translate_to_japanese(text):
    """Translate text into Japanese."""

    if not text or not text.strip():
        return ""

    tokenizer, model = load_model()

    inputs = tokenizer.apply_chat_template(
        [{"role": "user", "content": text}],
        target_lang="ja",
        add_generation_prompt=True,
        return_dict=True,
        return_tensors="pt"
    ).to(model.device)

    with torch.inference_mode():
        output = model.generate(
            **inputs,
            do_sample=False,
            max_new_tokens=2048
        )

    result = tokenizer.decode(
        output[0, inputs["input_ids"].shape[1]:],
        skip_special_tokens=True
    )

    return result.strip()
