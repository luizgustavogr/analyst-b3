"""multilingual-e5-base on ONNX Runtime, without PyTorch.

The model's repository publishes official ONNX exports, and onnxruntime is
already a dependency (pymupdf4llm's layout model), so embedding adds no new
library and keeps ~2 GB of PyTorch out of the image. Verified against the
reference implementation (sentence-transformers): cosine 1.0 on the same
texts, including ones truncated at 512 tokens.

e5 expects a prefix: "passage: " for indexed text, "query: " for questions.
The vector is the mean of the token vectors (ignoring padding), normalized,
so cosine similarity is a dot product.
"""

from functools import lru_cache

import numpy as np
import onnxruntime as ort
from huggingface_hub import hf_hub_download
from tokenizers import Padding, Tokenizer, Truncation

from app.core.config import get_settings

MAX_TOKENS = 512  # what the model reads; longer input is truncated


class Encoder:
    def __init__(self, model: str, onnx_file: str, threads: int = 0, batch_size: int = 16):
        self.model = model
        self.onnx_file = onnx_file
        self.batch_size = batch_size
        tokenizer = Tokenizer.from_file(hf_hub_download(model, "onnx/tokenizer.json"))
        tokenizer.truncation = Truncation(MAX_TOKENS)
        # Settings live on Tokenizer; encoding happens on the compiled one, which
        # is also where the vocabulary is looked up.
        pad_id = tokenizer.compile().token_to_id("<pad>")
        tokenizer.padding = Padding(pad_id=pad_id, pad_token="<pad>")
        self._tokenizer = tokenizer.compile()
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads  # 0 = one per core
        self._session = ort.InferenceSession(
            hf_hub_download(model, onnx_file), options, providers=["CPUExecutionProvider"]
        )

    def _embed(self, texts: list[str]) -> np.ndarray:
        vectors = []
        for start in range(0, len(texts), self.batch_size):
            encoded = self._tokenizer.encode_batch(texts[start : start + self.batch_size])
            ids = np.array([e.ids for e in encoded], dtype=np.int64)
            mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)
            hidden = self._session.run(None, {"input_ids": ids, "attention_mask": mask})[0]
            weights = mask[..., None].astype(np.float32)
            mean = (hidden * weights).sum(axis=1) / weights.sum(axis=1)
            vectors.append(mean / np.linalg.norm(mean, axis=1, keepdims=True))
        return np.vstack(vectors) if vectors else np.empty((0, 768), dtype=np.float32)

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        return self._embed([f"passage: {t}" for t in texts])

    def embed_queries(self, texts: list[str]) -> np.ndarray:
        return self._embed([f"query: {t}" for t in texts])


@lru_cache
def get_encoder() -> Encoder:
    s = get_settings()
    return Encoder(
        s.embedding_model, s.embedding_onnx_file, s.embedding_threads, s.embedding_batch_size
    )
