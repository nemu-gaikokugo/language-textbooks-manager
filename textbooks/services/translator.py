from functools import lru_cache

from django.conf import settings


@lru_cache(maxsize=1)
def load_model():
    """Load PLaMo model and tokenizer."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    model_path = settings.PLAMO_MODEL_PATH
    if not model_path.exists():
        raise FileNotFoundError(f"Model not found: {model_path}")

    tokenizer = AutoTokenizer.from_pretrained(
        str(model_path),
        trust_remote_code=True,
    )
    model = AutoModelForCausalLM.from_pretrained(
        str(model_path),
        trust_remote_code=True,
        torch_dtype=torch.bfloat16,
        device_map="auto",
    )
    return tokenizer, model


def translate_to_japanese(text):
    """Translate text into Japanese using PLaMo."""
    if not text or not text.strip():
        return ""

    import torch

    tokenizer, model = load_model()
    inputs = tokenizer.apply_chat_template(
        [{"role": "user", "content": text}],
        target_lang="ja",
        add_generation_prompt=True,
        return_dict=True,
        return_tensors="pt",
    ).to(model.device)

    with torch.inference_mode():
        output = model.generate(
            **inputs,
            do_sample=False,
            max_new_tokens=2048,
        )

    result = tokenizer.decode(
        output[0, inputs["input_ids"].shape[1]:],
        skip_special_tokens=True,
    )
    return result.strip()


def translate_passage_by_paragraphs(body):
    """段落単位（\\n\\n区切り）で翻訳して結合する。"""
    paragraphs = [p.strip() for p in (body or "").split("\n\n") if p.strip()]
    translated = [translate_to_japanese(p) for p in paragraphs]
    return "\n\n".join(translated)
