# -*- coding: utf-8 -*-
"""Runtime dense embedding encoders for Qwen3-Embedding-0.6B and Jina-Code v2."""

import logging
import os
import threading
from collections import OrderedDict
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger("DualDenseEncoder")

DEFAULT_QWEN_INSTRUCTION = (
    "Instruct: Given a programming tutoring question, retrieve relevant textbook explanations, "
    "syntax specifications, or debugging passages.\nQuery: "
)


def _should_use_local_only(local_files_only: bool) -> bool:
    """Resolve offline-only loading flag from settings and HF_HUB_OFFLINE env."""
    if local_files_only:
        return True
    return os.getenv("HF_HUB_OFFLINE", "").strip().lower() in {"1", "true", "yes"}


def _patch_jina_transformers_compat() -> None:
    """Apply runtime compatibility shims for JinaBert under transformers >= 5.x."""
    import torch
    import transformers.pytorch_utils
    from transformers import PretrainedConfig
    from transformers.modeling_utils import PreTrainedModel

    if not hasattr(transformers.pytorch_utils, "find_pruneable_heads_and_indices"):
        def find_pruneable_heads_and_indices(heads, n_heads, head_size, already_pruned_heads):
            mask = torch.ones(n_heads, head_size)
            kept = set(heads) - already_pruned_heads
            for head in kept:
                adjusted = head - sum(1 for h in already_pruned_heads if h < head)
                mask[adjusted] = 0
            flat_mask = mask.view(-1).contiguous().eq(1)
            return kept, torch.arange(len(flat_mask))[flat_mask].long()

        transformers.pytorch_utils.find_pruneable_heads_and_indices = find_pruneable_heads_and_indices

    for attr, default_val in [
        ("is_decoder", False),
        ("add_cross_attention", False),
        ("chunk_size_feed_forward", 0),
        ("pruned_heads", set()),
        ("use_return_dict", True),
    ]:
        if not hasattr(PretrainedConfig, attr):
            setattr(PretrainedConfig, attr, default_val)

    if not hasattr(PreTrainedModel, "get_head_mask"):
        PreTrainedModel.get_head_mask = (
            lambda self, head_mask, num_hidden_layers, is_attention_chunked=False: [None] * num_hidden_layers
        )

    if not hasattr(PreTrainedModel, "get_extended_attention_mask"):
        def get_extended_attention_mask(self, attention_mask, input_shape, dtype=None):
            resolved_dtype = dtype or getattr(self, "dtype", torch.float32)
            if attention_mask.dim() == 2:
                ext = attention_mask[:, None, None, :].to(dtype=resolved_dtype)
            elif attention_mask.dim() == 3:
                ext = attention_mask[:, None, :, :].to(dtype=resolved_dtype)
            else:
                ext = attention_mask.to(dtype=resolved_dtype)
            return (1.0 - ext) * -10000.0

        PreTrainedModel.get_extended_attention_mask = get_extended_attention_mask

    if not hasattr(PreTrainedModel, "invert_attention_mask"):
        PreTrainedModel.invert_attention_mask = PreTrainedModel.get_extended_attention_mask


def _last_token_pool(last_hidden_states, attention_mask):
    """Extract the final non-padding token representation for left-padded Qwen3."""
    import torch

    left_padding = attention_mask[:, -1].sum() == attention_mask.shape[0]
    if left_padding:
        return last_hidden_states[:, -1]
    sequence_lengths = attention_mask.sum(dim=1) - 1
    batch_indices = torch.arange(last_hidden_states.shape[0], device=last_hidden_states.device)
    return last_hidden_states[batch_indices, sequence_lengths]


def _mean_pool(token_embeddings, attention_mask):
    """Compute attention-masked mean pooling for Jina code embeddings."""
    import torch

    expanded_mask = attention_mask.unsqueeze(-1).expand(token_embeddings.size()).float()
    summed = torch.sum(token_embeddings * expanded_mask, dim=1)
    counts = torch.clamp(expanded_mask.sum(dim=1), min=1e-9)
    return summed / counts


class DualDenseEncoder:
    """Lazy, thread-safe runtime encoder for Qwen3 (1024-d) and Jina-Code (768-d)."""

    def __init__(
        self,
        qwen_model_id: str = "Qwen/Qwen3-Embedding-0.6B",
        jina_model_id: str = "jinaai/jina-embeddings-v2-base-code",
        qwen_query_instruction: str = DEFAULT_QWEN_INSTRUCTION,
        max_length: int = 512,
        local_files_only: bool = True,
    ):
        self.qwen_model_id = qwen_model_id
        self.jina_model_id = jina_model_id
        self.qwen_query_instruction = qwen_query_instruction
        self.max_length = max_length
        self.local_files_only = local_files_only

        self._lock = threading.RLock()
        self._qwen_tokenizer = None
        self._qwen_model = None
        self._qwen_device: Optional[str] = None
        self._qwen_failed = False

        self._jina_tokenizer = None
        self._jina_model = None
        self._jina_device: Optional[str] = None
        self._jina_failed = False

        self._qwen_cache: "OrderedDict[str, List[float]]" = OrderedDict()
        self._jina_cache: "OrderedDict[str, List[float]]" = OrderedDict()
        self._cache_limit = 64

    def _ensure_qwen_loaded(self) -> bool:
        if self._qwen_model is not None and self._qwen_tokenizer is not None:
            return True
        if self._qwen_failed:
            return False

        with self._lock:
            if self._qwen_model is not None and self._qwen_tokenizer is not None:
                return True
            if self._qwen_failed:
                return False
            try:
                import torch
                from transformers import AutoModel, AutoTokenizer

                local_only = _should_use_local_only(self.local_files_only)
                device = "cuda" if torch.cuda.is_available() else "cpu"
                dtype = torch.float16 if device == "cuda" else torch.float32

                tokenizer = AutoTokenizer.from_pretrained(
                    self.qwen_model_id,
                    padding_side="left",
                    local_files_only=local_only,
                )
                model = AutoModel.from_pretrained(
                    self.qwen_model_id,
                    dtype=dtype,
                    local_files_only=local_only,
                ).to(device).eval()

                self._qwen_tokenizer = tokenizer
                self._qwen_model = model
                self._qwen_device = device
                logger.info("Loaded runtime Qwen3 dense encoder (%s) on %s.", self.qwen_model_id, device)
                return True
            except Exception as exc:
                self._qwen_failed = True
                logger.warning("Cannot load Qwen3 encoder (%s); fallback active: %s", self.qwen_model_id, exc)
                return False

    def _ensure_jina_loaded(self) -> bool:
        if self._jina_model is not None and self._jina_tokenizer is not None:
            return True
        if self._jina_failed:
            return False

        with self._lock:
            if self._jina_model is not None and self._jina_tokenizer is not None:
                return True
            if self._jina_failed:
                return False
            try:
                import torch
                from transformers import AutoModel, AutoTokenizer

                _patch_jina_transformers_compat()
                local_only = _should_use_local_only(self.local_files_only)
                device = "cuda" if torch.cuda.is_available() else "cpu"
                dtype = torch.float16 if device == "cuda" else torch.float32

                tokenizer = AutoTokenizer.from_pretrained(
                    self.jina_model_id,
                    trust_remote_code=True,
                    local_files_only=local_only,
                )
                model = AutoModel.from_pretrained(
                    self.jina_model_id,
                    trust_remote_code=True,
                    dtype=dtype,
                    attn_implementation="eager",
                    local_files_only=local_only,
                ).to(device).eval()

                self._jina_tokenizer = tokenizer
                self._jina_model = model
                self._jina_device = device
                logger.info("Loaded runtime Jina Code encoder (%s) on %s.", self.jina_model_id, device)
                return True
            except Exception as exc:
                self._jina_failed = True
                logger.warning("Cannot load Jina Code encoder (%s); fallback active: %s", self.jina_model_id, exc)
                return False

    def warmup(self) -> Tuple[bool, bool]:
        """Preload both Qwen3 and Jina Code encoders into memory."""
        return self._ensure_qwen_loaded(), self._ensure_jina_loaded()

    def _encode_qwen_raw(self, text: str) -> Optional[List[float]]:
        if not text or not text.strip() or not self._ensure_qwen_loaded():
            return None

        import torch
        import torch.nn.functional as F

        with self._lock, torch.no_grad():
            inputs = self._qwen_tokenizer(
                [text],
                padding=True,
                truncation=True,
                max_length=self.max_length,
                return_tensors="pt",
            )
            inputs = {k: v.to(self._qwen_device) for k, v in inputs.items()}
            outputs = self._qwen_model(**inputs)
            pooled = _last_token_pool(outputs.last_hidden_state, inputs["attention_mask"])
            normalized = F.normalize(pooled, p=2, dim=1)
            return normalized[0].detach().cpu().to(torch.float32).tolist()

    def _encode_jina_raw(self, text: str) -> Optional[List[float]]:
        if not text or not text.strip() or not self._ensure_jina_loaded():
            return None

        import torch
        import torch.nn.functional as F

        with self._lock, torch.no_grad():
            inputs = self._jina_tokenizer(
                [text],
                padding=True,
                truncation=True,
                max_length=self.max_length,
                return_tensors="pt",
            )
            # JinaBert's non-persistent token_type_ids buffer can be uninitialized under transformers v5.
            inputs["token_type_ids"] = torch.zeros_like(inputs["input_ids"])
            inputs = {k: v.to(self._jina_device) for k, v in inputs.items()}
            outputs = self._jina_model(**inputs)
            pooled = _mean_pool(outputs[0], inputs["attention_mask"])
            normalized = F.normalize(pooled, p=2, dim=1)
            return normalized[0].detach().cpu().to(torch.float32).tolist()

    def encode_qwen_query(self, query: str) -> Optional[List[float]]:
        """Encode a natural user query using Qwen3 with its retrieval task instruction."""
        if not query or not query.strip():
            return None
        key = query.strip()
        with self._lock:
            cached = self._qwen_cache.get(key)
            if cached is not None:
                self._qwen_cache.move_to_end(key)
                return list(cached)
        formatted = f"{self.qwen_query_instruction}{key}"
        vec = self._encode_qwen_raw(formatted)
        if vec is not None:
            with self._lock:
                self._qwen_cache[key] = vec
                self._qwen_cache.move_to_end(key)
                while len(self._qwen_cache) > self._cache_limit:
                    self._qwen_cache.popitem(last=False)
            return list(vec)
        return None

    def encode_jina_query(self, query: str) -> Optional[List[float]]:
        """Encode a query or code snippet using Jina-Code v2."""
        if not query or not query.strip():
            return None
        key = query.strip()
        with self._lock:
            cached = self._jina_cache.get(key)
            if cached is not None:
                self._jina_cache.move_to_end(key)
                return list(cached)
        vec = self._encode_jina_raw(key)
        if vec is not None:
            with self._lock:
                self._jina_cache[key] = vec
                self._jina_cache.move_to_end(key)
                while len(self._jina_cache) > self._cache_limit:
                    self._jina_cache.popitem(last=False)
            return list(vec)
        return None

    def encode_query_pair(
        self,
        query: str,
        code_query: Optional[str] = None,
    ) -> Optional[Dict[str, List[float]]]:
        """Encode both Qwen3 text vector and Jina code vector for hybrid retrieval."""
        vectors: Dict[str, List[float]] = {}
        q_vec = self.encode_qwen_query(query)
        if q_vec is not None:
            vectors["qwen3_vector"] = q_vec
        j_vec = self.encode_jina_query(code_query or query)
        if j_vec is not None:
            vectors["jina_vector"] = j_vec
        return vectors or None

    def encode_document(self, text: str, dim: int = 1024) -> Optional[List[float]]:
        """Encode a curriculum chunk without query instruction prefix."""
        if dim == 768:
            return self._encode_jina_raw(text)
        return self._encode_qwen_raw(text)
