"""Model backend abstraction for Jev-style decision engine.

Supports multiple backends with fallback chain:
1. cactus-mlx (Mac with mlx)
2. cactus-compute (pip installable)
3. ONNX runtime (local models)
4. Heuristic fallback
"""
from __future__ import annotations

import hashlib
import logging
import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Dict, Any, Protocol, runtime_checkable

from src.ai.types import Decision, DecisionType, ModelBackend

logger = logging.getLogger("jellyfish.ai.model_backend")


@runtime_checkable
class SupportsDecide(Protocol):
    """Protocol for model backends that can make decisions."""
    def decide(self, context: str, options: list[str], decision_type: DecisionType) -> tuple[Any, float]:
        ...


@dataclass
class ModelResult:
    """Result from a model decision."""
    output: Any
    confidence: float
    latency_ms: float
    backend: str


class ModelBackendBase(ABC):
    """Abstract base for model backends."""
    
    @property
    @abstractmethod
    def name(self) -> str:
        """Backend name."""
        ...
    
    @property
    @abstractmethod
    def available(self) -> bool:
        """Check if backend is available."""
        ...
    
    @abstractmethod
    def decide(self, context: str, options: list[str], decision_type: DecisionType) -> tuple[Any, float]:
        """Make a decision. Returns (output, confidence)."""
        ...


class HeuristicBackend(ModelBackendBase):
    """Hash-based deterministic heuristic fallback."""
    
    def __init__(self, seed: int = 0):
        self.seed = seed
    
    @property
    def name(self) -> str:
        return "heuristic"
    
    @property
    def available(self) -> bool:
        return True
    
    def decide(self, context: str, options: list[str], decision_type: DecisionType) -> tuple[Any, float]:
        """Deterministic hash-based decision."""
        start = time.time()
        
        seed_input = f"{context}:{'|'.join(options)}:{self.seed}"
        h = int.from_bytes(hashlib.sha256(seed_input.encode()).digest()[:8], "big")
        
        if decision_type == DecisionType.BOOL:
            output = (h & 1) == 0
            confidence = 0.6 + ((h >> 1) % 40) / 100
        elif decision_type == DecisionType.SCORE:
            output = (h % 1000) / 1000
            confidence = 0.5 + ((h >> 4) % 30) / 100
        elif decision_type == DecisionType.ENUM:
            enum_opts = ["option_a", "option_b", "option_c", "option_d"]
            output = enum_opts[h % len(enum_opts)]
            confidence = 0.5 + ((h >> 2) % 35) / 100
        else:  # CHOICE
            if not options:
                options = ["Stillness", "Flow", "Drift"]
            output = options[h % len(options)]
            confidence = 0.5 + ((h >> 8) % 40) / 100
        
        latency = (time.time() - start) * 1000
        logger.debug(f"[Heuristic] Decided: {output} ({confidence:.3f}) in {latency:.1f}ms")
        
        return output, confidence


class ONNXBackend(ModelBackendBase):
    """ONNX Runtime backend for local models."""
    
    def __init__(self, model_path: Optional[str] = None):
        self._model_path = model_path
        self._session = None
        self._tokenizer = None
        self._available = False
        self._check_availability()
    
    def _check_availability(self) -> None:
        """Check if ONNX Runtime is available."""
        try:
            import onnxruntime as ort
            self._available = True
            logger.info("ONNX Runtime backend available")
        except ImportError:
            logger.debug("ONNX Runtime not installed, falling back to heuristic")
            self._available = False
    
    @property
    def name(self) -> str:
        return "onnx"
    
    @property
    def available(self) -> bool:
        return self._available
    
    def decide(self, context: str, options: list[str], decision_type: DecisionType) -> tuple[Any, float]:
        """Run ONNX model for decision."""
        if not self.available:
            raise RuntimeError("ONNX backend not available")
        
        # Placeholder - actual implementation would load model and run inference
        # For now, fall back to heuristic if model not found
        logger.warning("ONNX model not yet configured, falling back to heuristic")
        return HeuristicBackend().decide(context, options, decision_type)


class CactusComputeBackend(ModelBackendBase):
    """Cactus Compute backend (pip installable local inference)."""
    
    def __init__(self):
        self._available = False
        self._check_availability()
    
    def _check_availability(self) -> None:
        """Check if cactus-compute is available."""
        try:
            import cactus
            self._available = True
            logger.info("Cactus Compute backend available")
        except ImportError:
            logger.debug("cactus-compute not installed")
            self._available = False
    
    @property
    def name(self) -> str:
        return "cactus_compute"
    
    @property
    def available(self) -> bool:
        return self._available
    
    def decide(self, context: str, options: list[str], decision_type: DecisionType) -> tuple[Any, float]:
        raise NotImplementedError("Cactus Compute backend not yet implemented")


class CactusMLXBackend(ModelBackendBase):
    """Cactus MLX backend for Apple Silicon (Mac only)."""
    
    def __init__(self):
        self._available = False
        self._check_availability()
    
    def _check_availability(self) -> None:
        """Check if cactus-mlx is available on Mac."""
        if os.name != "posix":
            return
        try:
            import mlx
            self._available = True
            logger.info("Cactus MLX backend available (Apple Silicon)")
        except ImportError:
            logger.debug("cactus-mlx not installed or not on Mac")
    
    @property
    def name(self) -> str:
        return "cactus_mlx"
    
    @property
    def available(self) -> bool:
        return self._available
    
    def decide(self, context: str, options: list[str], decision_type: DecisionType) -> tuple[Any, float]:
        raise NotImplementedError("Cactus MLX backend not yet implemented")


class BackendRegistry:
    """Registry for model backends with automatic fallback."""
    
    def __init__(self, preferred_backend: str = "auto", seed: int = 0):
        self.preferred = ModelBackend(preferred_backend) if preferred_backend != "auto" else ModelBackend.AUTO
        self.seed = seed
        self._backends: Dict[ModelBackend, ModelBackendBase] = {}
        self._initialize_backends()
    
    def _initialize_backends(self) -> None:
        """Initialize all available backends in priority order."""
        self._backends = {
            ModelBackend.HEURISTIC: HeuristicBackend(seed=self.seed),
            ModelBackend.ONNX: ONNXBackend(),
            ModelBackend.CACTUS_MLX: CactusMLXBackend(),
            ModelBackend.CACTUS_COMPUTE: CactusComputeBackend(),
        }
    
    def get_backend(self, backend_type: Optional[str] = None) -> ModelBackendBase:
        """Get the best available backend."""
        # If explicitly specified, use that
        if backend_type and backend_type != "auto":
            try:
                requested = ModelBackend(backend_type)
                if requested in self._backends and self._backends[requested].available:
                    return self._backends[requested]
            except ValueError:
                pass
        
        # Auto-select: try ONNX, fall back to heuristic
        ordered = [
            ModelBackend.ONNX,
            ModelBackend.CACTUS_MLX,
            ModelBackend.CACTUS_COMPUTE,
            ModelBackend.HEURISTIC,
        ]
        
        for backend in ordered:
            if self._backends[backend].available:
                return self._backends[backend]
        
        # Should never happen since heuristic is always available
        return self._backends[ModelBackend.HEURISTIC]
    
    def decide(
        self,
        context: str,
        options: list[str],
        decision_type: DecisionType,
        backend: Optional[str] = None,
    ) -> ModelResult:
        """Make a decision using the available backend."""
        start = time.time()
        
        backend_instance = self.get_backend(backend)
        output, confidence = backend_instance.decide(context, options, decision_type)
        
        latency = (time.time() - start) * 1000
        
        return ModelResult(
            output=output,
            confidence=confidence,
            latency_ms=latency,
            backend=backend_instance.name,
        )


# Global registry instance
_registry: Optional[BackendRegistry] = None


def get_registry(seed: int = 0) -> BackendRegistry:
    """Get or create global backend registry."""
    global _registry
    if _registry is None:
        _registry = BackendRegistry(seed=seed)
    return _registry


def reset_registry() -> None:
    """Reset the global registry (useful for testing)."""
    global _registry
    _registry = None