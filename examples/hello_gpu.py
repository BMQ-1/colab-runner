"""Minimal Google Colab GPU smoke test for colab-runner.

Run with:
    colab-runner train examples/hello_gpu.py
"""
import platform
import time

print(f"Python: {platform.python_version()}", flush=True)

try:
    import torch

    print(f"PyTorch: {torch.__version__}", flush=True)
    if torch.cuda.is_available():
        name = torch.cuda.get_device_name(0)
        vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
        print(f"GPU: {name} ({vram_gb:.1f} GB VRAM)", flush=True)
        a = torch.randn(2048, 2048, device="cuda")
        b = torch.randn(2048, 2048, device="cuda")
        torch.cuda.synchronize()
        t0 = time.perf_counter()
        _ = a @ b
        torch.cuda.synchronize()
        print(f"2048x2048 CUDA matmul: {(time.perf_counter() - t0) * 1000:.2f} ms", flush=True)
    else:
        print("CUDA not available — running on CPU.", flush=True)
except ImportError:
    print("PyTorch not installed in this runtime.", flush=True)
