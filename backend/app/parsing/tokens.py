"""Token counting with the embedding model's own tokenizer.

Chunk size limits must be measured the way the embedding model measures them:
characters are a poor proxy, especially for tables full of numbers. Only the
tokenizer is loaded (a small Rust library), not the model.
"""

from functools import lru_cache

from tokenizers import Tokenizer

from app.core.config import get_settings


@lru_cache
def _tokenizer() -> Tokenizer:
    # Downloaded from the Hugging Face Hub on first use, then cached (HF_HOME volume).
    return Tokenizer.from_pretrained(get_settings().embedding_model)


def count_tokens(text: str) -> int:
    return len(_tokenizer().encode(text, add_special_tokens=False).ids)
